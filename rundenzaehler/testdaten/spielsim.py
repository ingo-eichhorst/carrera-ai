"""Simuliert ganze Spiele in beliebiger Besetzung: KI-Autos, Menschen am Handregler oder Handy, Ghostcar, fremde Farben, Boxengasse mit Tank, hängende und abgeflogene Autos und Leute,
die am Rand herumlaufen, durchs Bild gehen und Autos wieder aufsetzen. Kameraauge (Netz), Plätze und KI sind die echten.

  .venv/bin/python -B testdaten/spielsim.py SAAT --besetzung kkkk [--runden 20] [--tank] [--leute 0|1|2] [--aussetzer 1.0] [--abfluege 1.0] [--licht funde|abend|nacht|tag|daemmerung] [--netz datei.onnx] [--film datei.jpg [--alle 5]]
besetzung, je Auto ein Zeichen: k KI, r Mensch am Handregler, h Mensch am Handy, g Ghostcar (Nummer 7). Dahinter wahlweise das Aussehen: 1 2 5 6 (die bekannten) oder x (fremde Farbe),
  z. B. "k1 k2 r5 gx": KI auf Dunkelblau und Rot, ein Mensch mit dem Porsche, das Ghostcar in fremder Farbe. "k3x": KI auf Platz 3 mit fremder Farbe.
licht funde: ohne Bilder, die Funde des Netzes kommen mit gemessenen Fehlern aus den wahren Orten; sonst Bilder aus der 3D-Szene (../bahn3d), etwa 0,4 s je Bild."""
import sys, os, json, random, threading, collections, types, math
HIER = os.path.dirname(os.path.abspath(__file__)); BASIS = os.path.dirname(HIER); sys.path[:0] = [BASIS, HIER]
import cv2, numpy as np
cv2.setNumThreads(1)
import auge, ki, plan, plaetze, netzauge, bahnsim as B

DT, FPS = .02, 24
AUTO = {1: dict(kv=.305, haft=.22, kontakt=.8, grip=12), 2: dict(kv=.405, haft=.22, kontakt=.8, grip=12), 5: dict(kv=.258, haft=.25, kontakt=.8, grip=12), 6: dict(kv=.14, haft=.55, kontakt=1.35, grip=10)}
for n_, k_ in json.loads(os.environ.get('KV', '{}')).items(): AUTO[int(n_)]['kv'] = float(k_)      # so kräftig sind die Autos wirklich, z. B. KV='{"2": .357}'
HALB, LANG = .05, .13                                                   # Schlitz neben der Mitte; Autolänge (m)
TANKSENSOR, FUELLT = .015, 4.0                                          # Ort des Tanksensors; Tankstufen je Sekunde beim Tanken


def lies_besetzung(text, R):
    """'k1 k2 r5 gx' -> [dict(art, nr, aus)]"""
    if ' ' not in text and text.isalpha() and set(text) <= set('krhg'):
        looks = R.sample([1, 2, 5, 6], 4); text = ' '.join(c + (str(looks[i]) if i < 4 else 'x') for i, c in enumerate(text))
    erg, frei = [], [3, 4]
    for w in text.split():
        art, aus = {'k': 'ki', 'r': 'regler', 'h': 'handy', 'g': 'ghost'}[w[0]], w[-1]
        aus = 'x' if aus == 'x' else int(aus); nr = 7 if art == 'ghost' else int(w[1]) if len(w) == 3 else aus if aus != 'x' else None
        erg.append(dict(art=art, nr=nr, aus=aus))
    belegt = {e['nr'] for e in erg}
    for e in erg:
        if e['nr'] is None: e['nr'] = next(n for n in (3, 4, 1, 2, 5, 6) if n not in belegt); belegt.add(e['nr'])
    return erg


class Mensch:
    """Fährt nach Gefühl: sieht alles eine Reaktionszeit später, bremst vor Kurven, manchmal zu spät, tippt gern die Weichentaste und macht auch mal Pause"""
    def __init__(s, R, l, x):
        s.R, s.l, s.x = R, l, x; s.koennen, s.reaktion, s.laune, s.wild, s.pause, s.weiche, s.box = R.uniform(.62, .80), R.uniform(.20, .34), 0., 0., 0., None, None; s.sicht = collections.deque(); s.naechste = 0.

    def gib(s, t, autos, los):
        """(Gasstufe 0–15, Taste)"""
        x, l, R = s.x, s.l, s.R; L, n = l.laenge, len(l.s)
        s.sicht.append((t, x['s'], x['v'], x['spur'], [(y['s'], y['v'], y['spur'], y['ab']) for y in autos if y is not x], x['tank'], x['ab']))
        while len(s.sicht) > 1 and s.sicht[1][0] <= t - s.reaktion: s.sicht.popleft()
        _, ort, v, spur, andere, tank, ab = s.sicht[0]
        if not los or ab or t < s.pause: return 0, False
        if R.random() < DT / 90: s.pause = t + R.uniform(1.5, 6)          # redet gerade
        if R.random() < DT / 70: s.wild = t + R.uniform(.3, .8)           # zu schnell in die Kurve
        if t > s.naechste: s.laune, s.naechste = R.uniform(-.08, .08), t + R.uniform(1, 4)
        i = int((ort + v * s.reaktion / L) * n); k = np.abs(l.k[(i + np.arange(0, int((.30 + v * .55) / L * n) + 2)) % n]).max()
        soll = min(2.0, (s.koennen + s.laune + (.55 if t < s.wild else 0)) * math.sqrt(x['grip'] / max(k, 2.5)))
        vorn = min(((q - ort) % 1 * L - max(0, v - u) * s.reaktion, u) for q, u, g, a in andere if g == spur or a) if any(g == spur or a for _, _, g, a in andere) else (9, 0)
        if vorn[0] < .25 + .5 * v: soll = min(soll, max(0., vorn[1] + (vorn[0] - .30) / .5))
        taste = False
        nah = lambda ziel, ab_, bis: -ab_ < ((ort - ziel + .5) % 1 - .5) * L < bis
        for j, w in enumerate(l.weichen):
            if nah(w, .5, .05):
                if s.weiche is None or s.weiche[0] != j: s.weiche = j, (vorn[0] < 1.0 and R.random() < .7) or R.random() < .12 or (tank is not None and tank <= 4 and spur == 1)
                taste = s.weiche[1]
        if tank is not None and spur != 2 and tank <= 4 and spur == 0 and nah(l.box[0], .5, .05): taste = True
        if spur == 2:
            soll = .55; rest = -((ort - TANKSENSOR - .008 + .5) % 1 - .5) * L
            if rest < .02 and tank is not None and tank < 14: return 0, True
            if tank is not None and tank < 14: soll = max(.35, min(.55, rest / .5))
            else: soll = 1.0
        stufe = (soll + .05 + float(l.last[int(ort * n) % n]) + 1.2 * (soll - v)) / x['kv']
        return (0 if soll < .05 else max(0, min(15, int(stufe + R.random())))), taste


class Person:
    """Beine und Arm. Läuft am Rand entlang, steigt auch mal über die Bahn oder setzt ein Auto wieder auf"""
    def __init__(s, R, weg, tempo=.9, ziel=None): s.R, s.weg, s.tempo, s.ziel, s.i, s.x, s.z, s.dreh, s.phase, s.arm, s.fertig, s.greift = R, weg, tempo, ziel, 1, *weg[0], 0., 0., None, False, None

    def schritt(s, t):
        if s.fertig: return
        if s.greift is not None:
            if t > s.greift: s.arm, s.greift = None, None; s.i += 1
            return
        if s.i >= len(s.weg): s.fertig = True; return
        zx, zz = s.weg[s.i]; dx, dz = zx - s.x, zz - s.z; d = math.hypot(dx, dz)
        if d < .04:
            if s.ziel and s.i == s.ziel[0]: s.arm, s.greift = s.ziel[1], t + s.ziel[2]; return
            s.i += 1; return
        s.dreh = math.atan2(-dz, dx); s.x += dx / d * s.tempo * DT; s.z += dz / d * s.tempo * DT; s.phase += DT * 7

    def beine(s):
        """[(was, x, z, Drehung, Höhe)] wie szene.mensch"""
        q = .11; c, w = math.cos(s.dreh), math.sin(s.dreh); laeuft = s.greift is None; a = .16 * math.sin(s.phase) if laeuft else 0.
        erg = [(0, s.x + c * a + w * q, s.z - w * a + c * q, s.dreh, max(0, .05 * math.cos(s.phase)) if laeuft else 0.), (1, s.x - c * a - w * q, s.z + w * a - c * q, s.dreh, max(0, -.05 * math.cos(s.phase)) if laeuft else 0.)]
        if s.arm: erg.append(('arm', s.arm[0], s.arm[1], math.atan2(-(s.arm[1] - s.z), s.arm[0] - s.x), .03))
        return erg


class Kamera:
    """Funde des Netzes aus den wahren Orten, mit Fehlern wie gemessen. Menschen verdecken, was hinter ihnen ist, und sind auch im Bild zu sehen"""
    ZITTERN, FEHLT = {1: 1.6, 2: .9, 5: .75, 6: .75, 'x': 1.1}, {1: .10, 2: .01, 5: .01, 6: .04, 'x': .05}

    def __init__(k, daten, saat, fehler=1.0):
        import kamera_funde as F
        k.g = F.Kamera(daten, saat, B.wechselweg, fehler); k.l, k.R, k.F, k.t, k.nr, k.funde = k.g.l, np.random.default_rng(saat + 9), fehler, 0., 0, {}; k.luecke, k.falsch, k.maske, k.klebt, k.hand = {}, None, None, {}, float(os.environ.get('HAND', .3))      # hand: so oft hängt der gemeldete Ort eines Autos zurück, das an einem Helfer vorbeifährt (echtes Rennen vom 28.12.2026)
        k.K = k.g.K; k.rv, k.tv, k.lin = np.float64(k.g.p[1:4]), np.float64(k.g.p[4:7]), np.array([*k.g.p[7:9], 0, 0]); k.auge = -cv2.Rodrigues(k.rv)[0].T @ k.tv; k.parkt = (183., 181.)

    def bild(k, X): return cv2.projectPoints(np.float64(X).reshape(-1, 1, 3), k.rv, k.tv, k.K, k.lin)[0].reshape(-1, 2)

    def lage(k, x):
        n = len(k.l.s); delta, w = B.wechselweg(x['s'], x['spur'], x.get('weiche'), k.l.laenge) if x['spur'] < 2 else (0., 0.); i = int(x['s'] * n) % n
        return i, float(k.l.spuren[x['spur'], i]) + delta + (x['ab'][0] if x['ab'] else 0), w + (x['ab'][1] if x['ab'] else 0)

    def nimm(k, autos, leute):
        R, F, l, b = k.R, k.F, k.l, k.g.leer.copy(); k.t += 1 / FPS; k.maske = np.zeros((360, 480), np.uint8)
        for p in leute:
            for was, x, z, dreh, y in p.beine():
                X = [(x, y, z), (x, y + .45, z), (x, .92, z)] if was != 'arm' else [(x, y, z), (x - .3 * math.cos(dreh), .4, z + .3 * math.sin(dreh)), (x - .5 * math.cos(dreh), .8, z + .5 * math.sin(dreh))]
                if np.linalg.norm(np.array(X[-1]) - k.auge) < .25: continue
                P = k.bild(X); d = [np.linalg.norm(np.array(q) - k.auge) for q in X]
                for (u, du), (w, dw) in zip(zip(P, d), zip(P[1:], d[1:])): cv2.line(k.maske, tuple(int(np.clip(c, -900, 1400)) for c in u), tuple(int(np.clip(c, -900, 1400)) for c in w), 1, max(2, int((.13 if was != 'arm' else .07) * k.g.p[0] / 2 / max(.3, (du + dw) / 2))))
                if was != 'arm': q = P[0]; cv2.ellipse(k.maske, (int(q[0]), int(q[1])), (max(3, int(.13 * k.g.p[0] / 2 / d[0])), max(2, int(.05 * k.g.p[0] / 2 / d[0]))), 0, 0, 360, 1, -1)
        b[k.maske > 0] = (38, 30, 28)
        roh = {n: [] for n in netzauge.NR}; roh['alle'] = [(*(np.array(k.parkt) + R.normal(0, .1, 2)), .9)] if not k.maske[181, 183] else []
        frei = lambda q: 2 < q[0] < 478 and 2 < q[1] < 358 and not k.maske[int(q[1]), int(q[0])]
        arme = [k.bild([(x, y, z)])[0] for p in leute for was, x, z, _, y in p.beine() if was == 'arm']
        for x in autos:
            h = k.klebt.setdefault(x['nr'], dict(bis=0., sperre=0., s=0., anteil=0.))
            if arme and k.t > h['sperre'] and x['v'] > .5 and x['spur'] < 2:
                i, quer, _ = k.lage(x); w = k.bild(k.g.mitte[i] + quer * k.g.quer[i])[0]
                if min(np.hypot(*(w - a)) for a in arme) < 45:          # je Vorbeifahrt einmal würfeln: Der gemeldete Ort bleibt dann 0,3 bis 0,7 s lang auf halbem Weg zurück
                    h['sperre'] = k.t + 1.5
                    if R.random() < k.hand: h.update(bis=k.t + R.uniform(.3, .7), s=x['s'], anteil=R.uniform(.3, .6)); k.geklebt = getattr(k, 'geklebt', 0) + 1
            if h['bis'] > k.t: x = {**x, 's': (h['s'] + h['anteil'] * ((x['s'] - h['s'] + .5) % 1 - .5)) % 1}
            i, quer, _ = k.lage(x); q = k.bild(k.g.mitte[i] + quer * k.g.quer[i])[0] + R.normal(0, (.1 if x['v'] < .03 else k.ZITTERN[x['aus']]) * F, 2); baum = 345 < q[0] < 405 and 150 < q[1] < 215; id_ = x['nr']
            if R.random() < (.0012 + .012 * baum) * F * (2 if x['aus'] == 1 else 1): k.luecke[id_] = k.t + R.uniform(.1, .6)
            unter = l.unten[x['spur'] if not x['ab'] else 0][i] and not (x['ab'] and abs(quer) > .12)
            if unter or not frei(q) or k.luecke.get(id_, 0) > k.t: continue
            if R.random() > .4 * k.FEHLT[x['aus']] * F: roh['alle'].append((*q, float(R.uniform(.6, .98))))
            if x['aus'] != 'x' and R.random() > k.FEHLT[x['aus']] * F: roh[x['aus']].append((*(q + R.normal(0, .3, 2)), float(R.uniform(.65, .98))))
            if x['aus'] == 'x' and os.environ.get('XWIE') and R.random() < .65: roh[int(os.environ['XWIE'])].append((*(q + R.normal(0, .3, 2)), float(R.uniform(.3, .98))))      # fremde Farbe, die oft wie ein bekanntes Auto aussieht: der blaue Opel wie Dunkelblau
        if R.random() < .001 * F: k.falsch = k.t + R.uniform(.04, .25), R.choice([1, 2, 5, 6]), k.g.b.spur[R.integers(2), R.integers(len(k.g.b.s))] + R.normal(0, 2, 2), R.uniform(.4, .8)
        if k.falsch and k.falsch[0] > k.t: roh[k.falsch[1] if R.random() < .5 else 'alle'].append((*k.falsch[2], float(k.falsch[3])))
        k.nr += 1; k.funde[k.nr] = roh; k.funde.pop(k.nr - 200, None); b[:8, :8] = [(k.nr // 200) % 200, k.nr % 200, 0]; return b

    def netz(k):
        class Netz:
            mess = type('M', (), {'passe': staticmethod(lambda bild, p: (np.array(k.g.p[:7]), 1.0, .9))})()
            def erkenne(self, bild):
                a, b = int(round(float(bild[2:6, 2:6, 0].mean()))), int(round(float(bild[2:6, 2:6, 1].mean()))); return {n: list(v) for n, v in k.funde.get(next((n for n in range(k.nr, k.nr - 200, -1) if (n // 200) % 200 == a and n % 200 == b), k.nr), {}).items()}
        return Netz()

    def schliesse(k): pass


def spiele(saat, besetzung='kkkk', runden=20, tank=False, leute=0, aussetzer=1.0, abfluege=1.0, licht='funde', netz=None, mitschnitt=None, hoechstens=None, code=None):
    R = random.Random(saat); T, meld = [0.0], []; D = plan.lade(os.path.join(BASIS, 'strecke.json')); wer = lies_besetzung(besetzung, R)
    if licht == 'funde': K = Kamera(D, saat)
    else: import kamera3d; K = kamera3d.Kamera2(D, licht, saat, [(w['nr'], w['aus']) for w in wer])
    l = K.l; L, n = l.laenge, len(l.s); wissen = json.load(open(os.environ.get('WISSEN') or os.path.join(HIER, 'sim-ki-wissen.json')))
    p = plaetze.Plaetze(threading.Condition(), lambda: None, lambda *x: meld.append((round(T[0], 1), x[1])), lambda *x: None, types.SimpleNamespace(anstoss=threading.Event()), lambda: T[0])
    a = auge.Auge(lambda: None, strecke=os.path.join(BASIS, 'strecke.json')); a.an, a.zustand, a.v.strecke, a.naechste_suche = True, 'sieht', l, 1e9; p.auge, p.funk = a, 'aus'; a.fuehrung = netzauge.Fuehrung(K.netz() if licht == 'funde' else netzauge.NetzAuge(netz or os.path.join(BASIS, 'netz.onnx')))
    for w in wer:                                                       # wie im Cockpit: Die vier bekannten Autos sind gespeichert
        if w['nr'] == w['aus'] and str(w['nr']) in wissen: p.wissen[str(w['nr'])] = json.loads(json.dumps(wissen[str(w['nr'])]))
    if R.random() < .6: p.wissen['bahn'] = [w['nr'] for w in wer if w['nr'] < 7]      # im Cockpit angegeben, sonst merkt es das Programm selbst
    autos, orte, menschen = [], [], {}
    vorn = [(1, .22), (0, .22), (1, 1.0), (0, 1.0), (1, 1.35), (0, 1.35)]
    for j, w in enumerate(sorted(wer, key=lambda w: w['art'] == 'ki')):   # wer nicht von der KI gefahren wird, steht schon am Start
        c = AUTO[w['aus']] if w['aus'] != 'x' else dict(kv=R.uniform(.2, .4), haft=.25, kontakt=.8, grip=R.uniform(10, 13))
        for _ in range(900):
            if w['art'] != 'ki': spur, m = vorn[j]; s = (-m / L) % 1
            else: s, spur = R.random(), R.randrange(2)
            if w['art'] == 'ki' and (B.ohne_strom(dict(s=s, spur=spur), l, 1.4) or any(B.TOT[0] < ((s - q + .5) % 1 - .5) * L < B.TOT[1] for q in l.weichen) or l.unten[spur, int(s * n) % n] and R.random() < .8 or s > .8): continue
            if all(abs((s - q + .5) % 1 - .5) * L > (.17 if spur == g else 0) for q, g in orte): break
        orte.append((s, spur)); x = dict(nr=w['nr'], art=w['art'], aus=w['aus'], s=s, spur=spur, v=0., stufe=0, leitung=collections.deque(), taste=False, licht=True, ab=None, kv=c['kv'] * R.uniform(.92, 1.08), haft=c['haft'] * R.uniform(.8, 1.2), kontakt=c['kontakt'] * R.uniform(.7, 1.25), grip=c['grip'] * float(os.environ.get('GRIP', 1)) * R.uniform(.94, 1.06), tot=None, hilfe=None, ruht=0., runden=0, zeiten=[], letzte=None, tank=15.0 if tank and w['nr'] < 7 else None, durst=R.uniform(.9, 1.5), box=False, stand=False, stopps=0, warte=0., schub=None, frei_ab=-9., gedulden=6., rutscht=0., flog=-9.)
        autos.append(x)
        if w['art'] == 'ki': q = p.p[w['nr']]; q.art, q.ki = 'ki', ki.Ki(int(json.loads(os.environ.get('ZIELE', '{}')).get(str(w['nr']), 8000)), random.Random(saat * 10 + w['nr']), wissen.get(str(w['aus']))); q.ki.tank = None
        elif w['art'] in ('regler', 'handy'): menschen[w['nr']] = Mensch(R, l, x)
        if w['art'] == 'handy': p.befehl('regler_nimm', dict(nr=w['nr'], kennung='simhandy%d' % w['nr']))
    ghost = next((x for x in autos if x['art'] == 'ghost'), None); gstufe = 0; nah_, ZIEL = {}, {int(k): v for k, v in json.loads(os.environ.get('ZIELE', '{}')).items()}
    if ghost: gstufe = max(1, round((R.uniform(.85, 1.25) + .15) / ghost['kv']))      # so stellt man es ein, dass es sicher herumkommt
    je = {x['nr']: x for x in autos}; e = dict(saat=saat, besetzung=' '.join('%s%d%s' % (w['art'][0], w['nr'], w['aus']) for w in wer), runden=runden, tank=tank, leute=leute, licht=licht, aufgestellt=None, anstoesse=[], abfluege=[], haengt=[], hilfe=0, im_ziel={}, stopps={}, leer={}, steht_grundlos={}, grundlos=[], falsch={}, unbekannt={}, dauer=0, personen=0, durchs_bild=0.)
    p.bahn(True); p.aufstellen('ampel'); p.bahn(False, strom=True)
    start, linien, bilder, nb, personen, beruehrt, ueber, nh, naechster = None, [], collections.deque(), 0., [], {}, collections.Counter(), 0., R.uniform(5, 15); hoechstens = hoechstens or 160 + runden * 22
    rand = lambda: R.choice([(-1.45, R.uniform(-.8, 1.2)), (R.uniform(-1.2, .3), 1.35), (-1.5, R.uniform(.6, 1.3))])
    def helfer(x):
        i, quer, _ = (K.lage(x) if hasattr(K, 'lage') else B_lage(K, x)); m = l.mitte[i]; ort = m + l.quer[i] * quer; auss = (m[0], m[2]); d = math.hypot(*auss) or 1; st = (auss[0] * (1 + .45 / d), auss[1] * (1 + .45 / d)); h = rand()
        return Person(R, [h, st, h], R.uniform(.9, 1.5), (1, (float(ort[0]), float(ort[2])), R.uniform(.8, 1.8)))
    while T[0] < hoechstens and not (len(e['im_ziel']) == len(autos) and T[0] > max(e['im_ziel'].values()) + 2):
        t = T[0]
        if not start and p.aufstellung and p.aufstellung['fertig']: start = t + 3; e['aufgestellt'] = round(t, 1)
        if not start and getattr(p, 'tippfehler', None) and not any(q.ziel and q.arm for q in personen): break
        los = bool(start and t > start); strom = not start or t < start - 2 or los; p.funk = 'bereit' if t > 1.5 else 'aus'
        p.bahn(los, fertig=tuple(nr for nr in e['im_ziel']), leer=tuple(x['nr'] for x in autos if x['tank'] is not None and x['tank'] < 1), tank={x['nr']: (int(x['tank']) if x['tank'] is not None else None, x['box']) for x in autos if x['nr'] < 7} if tank else None, strom=strom, noch={x['nr']: max(0, min(runden - x['runden'], runden - max(y['runden'] for y in autos) + 1)) for x in autos} if los else None)
        for nr, m in menschen.items():
            if t >= m.x.get('denkt', 0):
                m.x['denkt'] = t + .05; g, ta = m.gib(t, autos, los)
                if m.x['art'] == 'handy': p.fahre('simhandy%d' % nr, nr, min(1., g * 8 / 60.) if g else 0., ta)
                else: m.x['leitung'].append((t + .06, g, ta))
        for nr, (gas, taste) in p.befehle(t).items():
            if nr in je and je[nr]['art'] in ('ki', 'handy'): je[nr]['leitung'].append((t + .12 + R.uniform(0, .03), min(15, gas // 8), taste))
        if ghost: ghost['stufe'] = gstufe if los else 0
        for x in autos:
            while x['leitung'] and x['leitung'][0][0] <= t: _, x['stufe'], x['taste'] = x['leitung'].popleft()
            if x['tank'] is not None and x['tank'] < 1: x['stufe'] = min(x['stufe'], 3)      # leer: Die Control Unit lässt es nur noch kriechen
            if x['ab']: x['s'] = (x['s'] + x['rutscht'] * DT / L) % 1; x['rutscht'] *= math.exp(-DT / .14); x['v'] = 0.      # rutscht noch ein Stück
            else:
                if x['spur'] == 2: hin = max(0., x['stufe'] * x['kv'] - x['haft'] * (x['v'] < .02) - .2) if strom else 0.; x['v'] += DT / .22 * (hin - x['v']); x['licht'] = strom; x['v'] = 0. if x['v'] < .02 and hin <= 0 else x['v']
                else: B.motor(x, l, strom)
                if x['v'] ** 2 * abs(l.k[int(x['s'] * n) % n]) > x['grip'] or los and x['v'] > .6 and x['spur'] < 2 and R.random() < DT / 400 * abfluege * (1 if x['art'] != 'ki' else .35):
                    quer_ = x['v'] ** 2 * abs(l.k[int(x['s'] * n) % n]); tempo_ = x['v']      # vor dem Nullsetzen: Bis zum 28.12.2026 hieß deshalb jeder Abflug „zufällig“
                    q = R.choice((-1, 1)) * R.uniform(.05, .20); x['ab'], x['rutscht'], x['flog'], x['v'], x['licht'], x['weiche'] = (q, R.uniform(-2.5, 2.5)), x['v'], t, 0., False, None; e['abfluege'].append((round(t, 1), x['nr'], x['art'], round(x['s'], 3), 'zu schnell' if quer_ > x['grip'] else 'zufällig', round(tempo_, 2)))
            # wer liegt oder ohne Kontakt steht, dem hilft jemand
            lotse = getattr(p.p.get(x['nr']), 'lotse', None); soll = x['stufe'] > 0 or x['art'] == 'ki' and p.p[x['nr']].ki.zustand == ki.STEHT or bool(lotse and lotse.zustand == ki.STEHT)
            x['ruht'] = x['ruht'] + DT if x['v'] < .02 and (x['ab'] or soll and strom and not x['licht'] or soll and strom and x['spur'] < 2 and x['stufe'] * x['kv'] > .6) else 0.
            if x['ruht'] > x['warte'] + 2.5 and not x['hilfe'] and (los or p.aufstellung or p.probe):
                x['hilfe'] = helfer(x); personen.append(x['hilfe']); x['warte'] = R.uniform(0, 5); e['personen'] += 1
            if x['hilfe']:
                if x['hilfe'].arm:
                    x['ruht'] = 0.
                    if x['ab'] and x['hilfe'].greift - t < .45 and x['gedulden'] > 0 and any((x['s'] - y['s']) % 1 * L < .35 + .9 * y['v'] and y['v'] > .1 for y in autos if y is not x):      # da kommt gerade eins: wartet einen Augenblick
                        x['hilfe'].greift += DT; x['gedulden'] -= DT
                    elif x['ab'] and x['hilfe'].greift - t < .4: x['gedulden'] = 6.; x['ab'], x['licht'], x['tot'] = None, True, None; e['hilfe'] += 1; x['frei_ab'] = t + .4
                    elif not x['ab']: x['s'] = (x['s'] + .35 * DT / L) % 1 if x['hilfe'].greift - t < .5 else x['s']; x['tot'] = None
                elif x['hilfe'].fertig or x['hilfe'].i > 1: e['hilfe'] += not x['ab']; x['hilfe'] = None; x['frei_ab'] = t
        querlage = lambda x: (float(l.spuren[x['spur'], int(x['s'] * n) % n]) + (B.wechselweg(x['s'], x['spur'], x.get('weiche'), L)[0] if x['spur'] < 2 else 0) + (x['ab'][0] if x['ab'] else 0))
        q0 = {x['nr']: querlage(x) for x in autos}
        for x in autos:                                                 # auffahren; Schuld hat, wer von hinten kommt, oder wer knapp davor die Spur wechselt
            if x['ab']: continue
            for y in autos:
                if y is x: continue
                d = (y['s'] - x['s']) % 1 * L
                if d < LANG + (.01 if y['ab'] else 0) and abs(q0[x['nr']] - q0[y['nr']]) < (.055 if y['ab'] else .05) and x['v'] > y['v']:
                    dv = x['v'] - y['v']
                    if dv > .1 and t - beruehrt.get((x['nr'], y['nr']), -9) > 1:
                        schuld = y if y.get('weiche') is not None and ((y['s'] - y['weiche']) % 1) * L < .45 and y['v'] > .1 else x
                        schuld = next((z for z in autos if z is not x and z is not y and t - beruehrt.get((z['nr'], x['nr']), -9) < .4), schuld)      # wurde von hinten hineingeschoben
                        e['anstoesse'].append((round(t, 1), x['nr'], x['art'], y['nr'], y['art'], round(dv, 2), round(x['s'], 3), 'eben' if y['ab'] and t - y['flog'] < 1.2 else 'liegt' if y['ab'] else 'steht' if y['v'] < .05 else 'fährt', schuld['art'], 'rennen' if los else 'auf'))
                    beruehrt[x['nr'], y['nr']] = t
                    if y['ab']: x['v'] = 0.
                    else: y['v'] = min(x['v'], y['v'] + .3 * dv); x['v'] = y['v'] * .95
        for x in autos:
            if x['ab']: continue
            neu = (x['s'] + x['v'] * DT / L) % 1; hin = lambda ziel: (ziel - x['s']) % 1 < (neu - x['s']) % 1 and neu != x['s']
            if x['spur'] < 2:
                j = next((j for j, w in enumerate(l.weichen) if hin(w)), None)
                if j is not None:
                    ueber[x['nr'], j] += 1; x['tot'] = B.AUSSETZER_AB, B.AUSSETZER_AB + random.Random('%d/%d/%d/%d' % (saat, x['nr'], j, ueber[x['nr'], j])).expovariate(1 / ((B.AUSSETZER[x['aus']] if x['aus'] != 'x' else .028) * x['kontakt'] / .8)) * aussetzer
                    if x['taste']: x['weiche'], x['spur'] = l.weichen[j], 1 - x['spur']
                wo = next((j for j, w in enumerate(l.weichen) if B.TOT[0] < ((x['s'] - w + .5) % 1 - .5) * L < B.TOT[1]), None)
                if x['v'] >= .1: x['stand'] = False
                elif x['v'] < .02 and wo is not None and not x['stand']:
                    x['stand'] = True
                    if aussetzer and x['tot'] and random.Random('%d/%d/%d/%d/s' % (saat, x['nr'], wo, ueber[x['nr'], wo])).random() < B.TOT_ANTEIL: x['tot'] = -.02, .6; e['haengt'].append((round(t, 1), x['nr'], x['art']))
                if x.get('weiche') is not None and (neu - x['weiche']) % 1 * L >= B.DIAGONALE: x['weiche'] = None
                if x['spur'] == 0 and hin(l.box[0]) and x['taste']: x['spur'] = 2
            elif hin(l.box[3]): x['spur'] = 0; x['box'] = False
            if hin(TANKSENSOR) and x['spur'] == 2: x['box'] = True; x['stopps'] += 1
            if hin(0.) :
                linien.append((t + .05, x['nr'], t, x['spur']))
            if x['tank'] is not None:
                if x['spur'] == 2 and x['box'] and x['v'] < .03 and x['taste']: x['tank'] = min(15., x['tank'] + FUELLT * DT)
                elif los: x['tank'] = max(0., x['tank'] - x['durst'] * x['v'] * DT / L)
                if x['tank'] < 1: e['leer'][x['nr']] = round(e['leer'].get(x['nr'], 0) + DT, 2)
            x['s'] = neu
        for q in [q for q in linien if q[0] <= t]:
            linien.remove(q); _, nr, echt, spur = q; x = je[nr]; p.linie(nr, round(echt * 1000)) if spur < 2 or True else None
            if los and nr not in e['im_ziel']:
                if x['letzte'] is not None: x['runden'] += 1; x['zeiten'].append(round(echt - x['letzte'], 1))
                x['letzte'] = echt
                if x['runden'] >= runden or e['im_ziel']and x['runden']: e['im_ziel'][nr] = round(t, 1)
        if leute and t > naechster:                                     # jemand läuft am Rand entlang, geht durchs Bild oder beugt sich hinein
            naechster = t + R.uniform(10, 35) / leute; h, z = rand(), rand(); mitte = [(R.uniform(-.7, .5), R.uniform(-.2, .5))] if leute > 1 and R.random() < .35 else []
            personen.append(Person(R, [h, *mitte, z, h] if R.random() < .5 else [h, z], R.uniform(.5, 1.3), (1, (h[0] * .55, h[1] * .5), R.uniform(1, 4)) if R.random() < .3 else None)); e['personen'] += 1
        for q in personen: q.schritt(t)
        personen = [q for q in personen if not q.fertig]
        if t >= nb: nb += 1 / FPS; b = K.nimm(autos, personen); bilder.append((t + .07, t, b)); e['durchs_bild'] += (1 / FPS) * bool(personen); mitschnitt and mitschnitt(t, b, autos, a, p, personen, start)
        while bilder and bilder[0][0] <= t:
            _, wann, b = bilder.popleft(); a.genau = wann; a.nimm(wann, cv2.resize(b, (960, 720), interpolation=cv2.INTER_NEAREST))
            if a.rechner: a.rechner.join()
        if t >= nh and t > 3:                                           # einmal je Zehntelsekunde: Stimmt das Bild der KI, steht eine ohne Grund?
            nh = t + .1
            for x in autos:                                             # wer zieht an wem vorbei, und wie lange hängt ein schnelleres Auto hinter einem langsameren?
                for y in autos:
                    if x is y or not los or t < start + 5 or x['art'] != 'ki' or x['ab'] or y['ab'] or x['spur'] > 1 or y['spur'] > 1: continue
                    d = ((y['s'] - x['s'] + .5) % 1 - .5) * L; alt = nah_.get((x['nr'], y['nr'])); nah_[x['nr'], y['nr']] = d
                    if alt is not None and 0 < alt < .8 and -.8 < d <= 0 and x['v'] > .2: e['vorbei'] = e.get('vorbei', 0) + 1; e['vorbei_fahrend'] = e.get('vorbei_fahrend', 0) + (y['v'] > .2)
                    if ZIEL.get(x['nr'], 8000) < ZIEL.get(y['nr'], 8000) and .1 < d < 1.3 and x['spur'] == y['spur'] and y['v'] > .2: e['aufgehalten'] = round(e.get('aufgehalten', 0) + .1, 1)
            for x in autos:
                if x['nr'] > 6 or x['ab']: continue
                s = a.v.spuren.get(x['nr']); falsch = s is not None and s.daneben is None and abs((s.s + s.vs * min(t - s.t, 1) - x['s'] + .5) % 1 - .5) * L > .35
                if falsch: e['falsch'][x['nr']] = round(e['falsch'].get(x['nr'], 0) + .1, 1)
                if s is None and los: e['unbekannt'][x['nr']] = round(e['unbekannt'].get(x['nr'], 0) + .1, 1)
                if x['art'] == 'ki' and los and t > start + 2 and x['nr'] not in e['im_ziel'] and x['v'] < .05 and x['licht'] and x['spur'] < 2 and not x['hilfe'] and t > x['frei_ab'] + 3:
                    luft = min(((y['s'] - x['s']) % 1 * L for y in autos if y is not x and abs(querlage(y) - querlage(x)) < (.085 if y['ab'] else .06)), default=9)
                    vor_weiche = any(-1.2 < ((x['s'] - w + .5) % 1 - .5) * L < .1 for w in l.weichen) and luft < 2.2
                    if luft > .9 and not vor_weiche: e['steht_grundlos'][x['nr']] = round(e['steht_grundlos'].get(x['nr'], 0) + .1, 1); e['grundlos'].append((round(t, 1), x['nr'], round(x['s'], 3), p.p[x['nr']].ki.lage(t)['tut']))
        T[0] = round(t + DT, 4)
    ki_nr = [x['nr'] for x in autos if x['art'] == 'ki']; g = []
    for w in e['grundlos']:
        if g and g[-1][1] == w[1] and w[0] - g[-1][4] < 1: g[-1][4] = w[0]
        else: g.append([*w, w[0]])
    e['grundlos'] = [(z[0], z[1], z[2], z[3], round(z[4] - z[0], 1)) for z in g if z[4] - z[0] > .5]
    e.update(dauer=round(T[0], 1), rennzeit=start and round(T[0] - start, 1), gefahren={x['nr']: x['runden'] for x in autos}, schnitt={x['nr']: round(float(np.median(x['zeiten'])), 1) if x['zeiten'] else None for x in autos}, stopps={x['nr']: x['stopps'] for x in autos}, arten={x['nr']: x['art'] for x in autos}, linien=a.fuehrung.linien, aussehen={k: v for k, v in a.fuehrung.aussehen.items()}, abgebrochen=bool(getattr(p, 'tippfehler', None)) and not start)
    r = [z for z in e['anstoesse'] if z[9] == 'rennen']; e['ki_schuld'] = [z for z in r if z[8] == 'ki' and z[5] > .1 and z[7] != 'eben']; e['ki_abfluege'] = [z for z in e['abfluege'] if z[2] == 'ki' and z[4] == 'zu schnell']
    e['bestanden'] = bool(start and all(nr in e['im_ziel'] for nr in ki_nr) and not [z for z in e['ki_schuld'] if z[5] > .3] and not e['ki_abfluege'] and sum(e['steht_grundlos'].values()) < .02 * max(1, e['rennzeit']) * max(1, len(ki_nr)) and all(v < 2 for k, v in e['leer'].items() if k in ki_nr))
    e['meldungen'] = meld; e['geklebt'] = getattr(K, 'geklebt', 0); K.schliesse(); return e


def zeile(e):
    r = e['ki_schuld']; f = lambda d: ' '.join('%s:%s' % kv for kv in d.items())
    return ('%s %d %s R%d%s%s | %s | KI fährt auf %s | KI-Abflug %s | andere Anstöße %d, Abflüge %d, Hänger %d | Ziel %d/%d in %s s | grundlos %s %s | Stopps %s leer %s | falsch %s unbekannt %s | Runden %s' % (
        'GUT ' if e['bestanden'] else 'NEIN', e['saat'], e['besetzung'], e['runden'], ' Tank' if e['tank'] else '', ' Leute%d' % e['leute'] if e['leute'] else '', 'abgebrochen' if e['abgebrochen'] else 'Start %s' % e['aufgestellt'], [(z[0], z[1], z[3], z[5], z[7]) for z in r], [(z[0], z[1], z[3]) for z in e['ki_abfluege']],
        len([z for z in e['anstoesse'] if z[9] == 'rennen']) - len(r), len(e['abfluege']) - len(e['ki_abfluege']), len(e['haengt']), len(e['im_ziel']), len(e['arten']), e['rennzeit'], f(e['steht_grundlos']), e['grundlos'][:4], f(e['stopps']) if e['tank'] else '-', f(e['leer']) if e['tank'] else '-', f(e['falsch']), f(e['unbekannt']), f(e['schnitt'])))


class Film:
    """Alle paar Sekunden ein Bild mit den Orten, die das Auge glaubt (Kreis: Nummer), und eine Zeile je Sekunde über den Stand. Immer dabei: wie weit das Auge danebenliegt"""
    def __init__(s, ziel, alle): s.ziel, s.alle, s.naechst, s.b, s.zeile, s.weit, s.fehlt, s.nr = ziel, alle, 0., [], 0., collections.defaultdict(list), collections.Counter(), 0

    def __call__(s, t, b, autos, a, p, leute, start):
        s.nr += 1; l = a.v.strecke
        for x in autos:
            z = a.v.spuren.get(x['nr'])
            if z is None: s.fehlt[x['nr']] += 1
            elif not x['ab']: s.weit[x['nr']].append(abs((z.s + z.vs * min(t - z.t, 1) - x['s'] + .5) % 1 - .5) * l.laenge)
        if t >= s.zeile: s.zeile = t + 10; print('%.0f s, %d Bilder' % (t, s.nr), ' '.join('%d:%d' % (x['nr'], x['runden']) for x in autos), flush=True)
        if t >= s.naechst:
            s.naechst = t + s.alle; g = cv2.resize(b, (640, 480), interpolation=cv2.INTER_CUBIC)
            for nr, z in a.v.spuren.items():
                k = int(((z.s + z.vs * min(t - z.t, 1)) % 1) * len(l.s)) % len(l.s); q = l.schlitze[z.gleis, k] * 640 / 480; cv2.circle(g, (int(q[0]), int(q[1])), 13, (0, 255, 255), 1); cv2.putText(g, str(nr), (int(q[0]) + 12, int(q[1]) - 8), 0, .5, (0, 255, 255), 1)
            for z in a.v.namenlos: k = int(z.s * len(l.s)) % len(l.s); q = l.schlitze[z.gleis, k] * 640 / 480; cv2.circle(g, (int(q[0]), int(q[1])), 13, (255, 0, 255), 1)
            cv2.putText(g, '%.0f s  %s' % (t, ' '.join('%d:%d' % (x['nr'], x['runden']) for x in autos)), (8, 470), 0, .5, (255, 255, 255), 1); s.b.append(g)
            if len(s.b) % 4 == 0: s.schreibe()

    def schreibe(s):
        b = s.b[-24:]; b += [np.zeros_like(b[0])] * (-len(b) % 4); cv2.imwrite(s.ziel, np.vstack([np.hstack(b[i:i + 4]) for i in range(0, len(b), 4)]), [cv2.IMWRITE_JPEG_QUALITY, 82])

    def fazit(s): return ' | '.join('%d: Mitte %.0f cm, 95%% unter %.0f cm, mehr als 35 cm %.1f %%, unbekannt %.1f %%' % (nr, 100 * np.median(w), 100 * np.percentile(w, 95), 100 * np.mean(np.array(w) > .35), 100 * s.fehlt[nr] / s.nr) for nr, w in sorted(s.weit.items()))


if __name__ == '__main__':
    o = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
    e = spiele(int(sys.argv[1]), o('--besetzung', 'kkkk'), o('--runden', 20), '--tank' in sys.argv, o('--leute', 0), o('--aussetzer', 1.0), o('--abfluege', 1.0), o('--licht', 'funde'), o('--netz', '') or None, (film := Film(o('--film', ''), o('--alle', 5.0)) if '--film' in sys.argv else None))
    if film: film.schreibe(); print('Auge:', film.fazit())
    print(json.dumps(e, ensure_ascii=False, default=float) if '--json' in sys.argv else zeile(e))
