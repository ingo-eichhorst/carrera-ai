"""Wirklichkeitsnahe Simulation: vier Autos auf dem echten Nachtbild der Bahn, durch Kameraauge, Plätze und KI, von der Initialisierung bis ins Rennen.

Alles stammt aus Aufnahmen vom 26.12.2026 (sim-nacht.npz): leere Bahn, Autos, Lichtmuster der Scheinwerfer auf Bahn und Wänden, Beine im Bild, Rauschen.
Dazu Fahrphysik: Stellen ohne Strom an Weichen und Box, Haftreibung, Steigung, Abflug, Zusammenstöße. Wer hängt, wird nach einer Weile angeschoben.

  .venv/bin/python testdaten/bahnsim.py SAAT [--hell 1.0] [--rennen 40 | --runden 40] [--film datei.jpg] [--code ORDNER] [-v]
--rennen: so viele Sekunden fahren. --runden: ein ganzes Rennen über so viele Runden, bis alle im Ziel sind.
--netz netz.onnx: Das neuronale Netz sagt, wo die Autos sind (netzauge.Fuehrung), ohne Antippen. Gehört zu --3d, die alten Bilder sind ihm fremd.
--3d abend|nacht|tag|daemmerung: Bilder aus der 3D-Szene in ../../bahn3d, langsamer (etwa 0,4 s je Bild).
--3d funde --netz ja: ohne Bilder, die Funde des Netzes kommen mit Fehlern aus den wahren Orten (kamera_funde.py), viel schneller.
--aussetzer 0: Weichen ohne lange Kontaktaussetzer, wie nach gründlichem Putzen. So zeigt sich, was am Programm liegt und was am Kontakt.
Viele Fälle: testdaten/viele.py
"""
import sys, os, json, random, threading, collections, types, math
HIER = os.path.dirname(os.path.abspath(__file__)); BASIS = os.path.dirname(HIER)
if '--code' in sys.argv: BASIS = sys.argv[sys.argv.index('--code') + 1]
sys.path[:0] = [BASIS, HIER]
import cv2, numpy as np
cv2.setNumThreads(1)
import auge, ki, plan, plaetze

FPS, DT = 24, .02
RA, ND, NU = .0035, 81, 61                                             # Raster der Autobilder (m, längs, quer)
TAKT, VON, BIS, SEITE, GRUND = .02, -.06, 1.1, .5, .012                # Lichtmuster: Raster in m, Glanz der schwarzen Bahn
BILD = {1: (1,), 2: (0, 4), 5: (0, 1), 6: (0,)}                        # die scharfen unter den ausgeschnittenen Autos
# Fahrverhalten: m/s je Gasstufe, Haftreibung (so viel m/s muss das Gas im Stand hergeben), Länge der stromlosen Stellen im Vergleich
AUTOS = {1: dict(kv=.305, haft=.22, kontakt=.8, grip=12), 2: dict(kv=.405, haft=.22, kontakt=.8, grip=12), 5: dict(kv=.258, haft=.25, kontakt=.8, grip=12), 6: dict(kv=.14, haft=.55, kontakt=1.35, grip=10)}
for n_, k_ in json.loads(os.environ.get('KV', '{}')).items(): AUTOS[int(n_)]['kv'] = float(k_)      # so kräftig sind die Autos wirklich, z. B. KV='{"2": .357}'
if os.environ.get('KV6'): AUTOS[6]['kv'] = float(os.environ['KV6'])        # Hellblau schwächer oder kräftiger: Am 27.12.2026 fiel es von .116 (15:20) auf .085 (abends), vermutlich verschmutzte Schleifer
WEICHE = ((.00, .045),)                                                # Meter hinter dem Anfang der Doppelweiche: hier fehlt der Strom kurz
# Dahinter setzt der Kontakt mal länger, mal kürzer aus. An der Bahn blieben Autos 18 bis 54 cm hinter dem Anfang liegen (341 Überfahrten am 26. und 27.12.2026):
# mit Gas 9 von 308, davon Hellblau 5 von 37; nahm die KI das Gas weg, 12 von 33. Danach sind diese Werte gewählt.
AUSSETZER_AB, AUSSETZER = .15, {1: .028, 2: .028, 5: .028, 6: .062}      # Beginn und mittlere Länge in m, exponentiell verteilt
TOT = (.15, .46)                                                       # wer hier ganz stehen bleibt, hat meist keinen Kontakt mehr und braucht Hilfe
TOT_ANTEIL, ROLLT_AUS = .8, .13                                        # Anteil davon; so schnell (s) bremst ein Auto auf der Weiche ohne Strom: Rot kam mit 1,7 m/s nur gut 20 cm weit
EIN, AUS = (.05, .17), (-.05, .03)                                     # innen: hinter der Boxeneinfahrt, um das Ende der Ausfahrt
SPIEGEL = [.20, .50]                                                    # Glanz der Bahn, abhängig von der Richtung zur Kamera
KANTE = 3.0                                                            # so viel Steigung kostet im Stand zusätzlich
DIAGONALE = .40                  # angenommener Weg vom Weichenanfang bis zur vollständigen Einordnung (m)


def wechselweg(s, spur, weiche, laenge):
    """Seitlicher Versatz zur Zielspur in m und Drehwinkel gegenüber der Fahrtrichtung."""
    if weiche is None:
        return 0., 0.
    u = ((s - weiche) % 1) * laenge / DIAGONALE
    if u >= 1:
        return 0., 0.
    quer = .10 if spur == 1 else -.10
    return quer * (1 - u * u * (3 - 2 * u)), math.atan(-quer * 6 * u * (1 - u) / DIAGONALE)


def querlage(x, laenge):
    versatz, _ = wechselweg(x['s'], x['spur'], x.get('weiche'), laenge)
    return (.05 if x['spur'] == 0 else -.05) + versatz


def seitentreffer(x, y, vorher, laenge):
    """Erster seitlicher Kontakt. Beide Positionen stammen aus demselben Zeitschritt."""
    return (abs(vorher[x['nr']] - vorher[y['nr']]) >= .06
            and abs(querlage(x, laenge) - querlage(y, laenge)) < .06
            and abs((x['s'] - y['s'] + .5) % 1 - .5) * laenge < .13)


lin = lambda b: (b.astype(np.float32) / 255) ** 2.2


class Kamera:
    def __init__(self, daten, hell, N, kegel=1.0):
        z = np.load(os.path.join(HIER, 'sim-nacht.npz')); self.N, self.hell = N, hell
        self.kurve = ((np.arange(4096) / 4095) ** (1 / 2.2) * 255).astype(np.float32); self.rauschen = N.normal(0, 1.1 * max(1, hell ** -.4), (6, 400, 520, 3)).astype(np.float32)
        self.l = l = plan.Lage(daten, z['pose']); self.BG = lin(z['nacht'])
        self.X, self.nn, self.art, self.zweig, self.beine = z['raum'], z['flaeche'], z['art'], z['zweig'].astype(np.float32)[..., None] / 255, z['beine']
        self.wand = dict(zip((1, 5, 6), z['wand'])); self.muster = {n: z['muster%d' % n] * kegel for n in (1, 5, 6)}; self.kegel = kegel
        self.bilder = {}
        ecke = np.zeros((NU, ND), np.float32); cv2.rectangle(ecke, (ND // 2 - 20, NU // 2 - 9), (ND // 2 + 18, NU // 2 + 9), 1, -1); ecke = cv2.GaussianBlur(cv2.dilate(ecke, np.ones((3, 3))), (0, 0), 1.0)
        for n, wahl in BILD.items():
            self.bilder[n] = [np.dstack([lin(z['auto%d' % n][i][..., :3]), ecke * np.clip(z['auto%d' % n][i][..., 3].astype(np.float32) / 255 + .4, 0, 1)]) for i in wahl]
        o, _ = self._kamera(z['pose']); self.o = o; self.h2 = self.X[::2, ::2], self.nn[::2, ::2], self.art[::2, ::2]; self.gemerkt = {}
        self.leer = self._zeige(self.BG * hell); self.schein_k, self.kasten = None, None
        self.fertig = {k: [np.dstack([s[..., :3] * s[..., 3:], s[..., 3]]).astype(np.float32) for s in v] for k, v in self.bilder.items()}

    @staticmethod
    def _kamera(p):
        R = cv2.Rodrigues(np.array(p[1:4], float))[0]; return -R.T @ np.array(p[4:7], float), R

    def _zeige(self, x):
        return self.kurve[np.minimum(x * (4095 * self.hell ** -.75), 4095).astype(np.uint16)]      # das iPhone regelt die Helligkeit fast ganz nach

    def quelle(self, s, spur, weiche=None):
        l = self.l; n = len(l.s); i = int(s * n) % n; ort = lambda i: l.mitte[i] + l.quer[i] * l.spuren[spur, i]
        versatz, winkel = wechselweg(s, spur, weiche, l.laenge)
        v = ort((i + 4) % n) - ort((i - 4) % n)
        return ort(i) + versatz * l.quer[i], math.cos(winkel) * v / np.linalg.norm(v) + math.sin(winkel) * l.quer[i]

    def schein(self, nr, s, spur, weiche=None):
        """[180, 240, 3]: Licht dieses Autos je Bildpunkt, bezogen auf das Zimmerlicht am 26.12.2026"""
        k = nr, spur, round(s, 3), weiche
        if k not in self.gemerkt:
            if len(self.gemerkt) > 60: self.gemerkt.clear()
            X, nn, art = self.h2; c, v = self.quelle(s, spur, weiche); D = X - c; q = np.cross(v, [0, 1, 0]); q /= np.linalg.norm(q)
            d, u = (D @ v).astype(np.float32), np.abs(D @ q).astype(np.float32)
            E = cv2.remap(self.muster[nr], u / TAKT, (d - VON) / TAKT, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            E *= ((X[..., 1] - c[1]) < .03)[..., None]                   # nicht auf die Brücke hinauf
            k_ = self.o - c; vorn = float(v @ k_) / np.linalg.norm(k_)
            if nr == 6: E *= SPIEGEL[0] + SPIEGEL[1] * max(0.0, vorn)     # gemessen dort, wo es zur Kamera zeigt; sonst spiegelt die glatte Bahn weg von ihr
            if nr == 6 or nr == 1:
                x = self.wand[nr]; D = X - (c + v * .066 + np.array([0, .02, 0])); r = np.sqrt((D ** 2).sum(-1)) + 1e-3; e = D / r[..., None]; o = np.cross(q, v); a = e @ v
                w, hoch = np.arctan2(e @ q, a), np.arctan2(e @ o, np.abs(a))
                g = np.exp(-.5 * (w / np.exp(x[8])) ** 2 - .5 * ((hoch - x[10]) / np.exp(x[9])) ** 2) * np.abs((D * nn).sum(-1)) / r / np.maximum(r, .1) ** 2 * (a > .05)
                E = np.where((art == 2)[..., None], (g[..., None] * np.exp(x[5:8]) * (1.0 if nr == 6 else .5) * self.kegel).astype(np.float32), E)
            self.gemerkt[k] = E.astype(np.float32)
        return self.gemerkt[k]

    def nimm(self, autos, bein=None):
        """Ein Bild. Gerechnet wird nur, wo sich gegenüber der leeren Bahn etwas ändert."""
        l, n, r = self.l, len(self.l.s), []
        k = tuple((x['nr'], x['spur'], x['s'] if x.get('weiche') is not None else round(x['s'], 3), x.get('weiche')) for x in autos if x['nr'] in self.muster and x['licht'] and not x['ab'])
        if k != self.schein_k:                                           # Lichtkegel aller Autos zusammen, nur neu, wenn sich eins bewegt hat
            self.schein_k, E = k, None
            for nr, spur, s, weiche in k: e = self.schein(nr, s, spur, weiche); E = e.copy() if E is None else E + e
            self.kasten = None
            if E is not None:
                m = E.max(2) > .02; y, x = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))
                if len(y):
                    y0, y1, x0, x1 = y[0], y[-1] + 1, x[0], x[-1] + 1; self.kasten = 2 * y0, 2 * y1, 2 * x0, 2 * x1
                    g = np.s_[2 * y0:2 * y1, 2 * x0:2 * x1]; self.b_hell = self.BG[g] * self.hell + cv2.resize(E[y0:y1, x0:x1], (2 * (x1 - x0), 2 * (y1 - y0)), interpolation=cv2.INTER_LINEAR) * (self.BG[g] + GRUND); self.f_hell = self._zeige(self.b_hell)
        b = self.leer.copy()
        if self.kasten: y0, y1, x0, x1 = self.kasten; b[y0:y1, x0:x1] = self.f_hell
        for x in sorted(autos, key=lambda x: (l.mitte[int(x['s'] * n) % n, 1] > .06, l.xy[int(x['s'] * n) % n, 1])):      # unten vor oben, hinten vor vorn
            i = int(x['s'] * n) % n; m, a, q = l.schlitze[x['spur'], i], l.px_laengs[i], l.px_quer[i]
            if x.get('weiche') is not None:
                delta, w = wechselweg(x['s'], x['spur'], x['weiche'], l.laenge)
                m = m + q * delta
                a, q = a * math.cos(w) + q * math.sin(w), q * math.cos(w) - a * math.sin(w)
            if x['ab']: m = m + q * x['ab'][0]; w = x['ab'][1]; a, q = a * math.cos(w) + q * math.sin(w), q * math.cos(w) - a * math.sin(w)
            c, v = self.quelle(x['s'], x['spur'], x.get('weiche')); k = self.o - c; vorn = float(v @ k) / np.linalg.norm(k)
            A = np.array([[a[0] * RA, q[0] * RA, m[0] - a[0] * RA * (ND // 2) - q[0] * RA * (NU // 2)], [a[1] * RA, q[1] * RA, m[1] - a[1] * RA * (ND // 2) - q[1] * RA * (NU // 2)]])
            r = int(max(12, .16 * np.hypot(*a) + 6)); x0, y0 = int(m[0]) - r, int(m[1]) - r; X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(480, x0 + 2 * r), min(360, y0 + 2 * r)
            if X1 <= X0 or Y1 <= Y0: continue
            A[:, 2] -= (X0, Y0); s = self.fertig[x['nr']]; s = s[int(x['s'] * 7) % len(s)]; z = cv2.warpAffine(s, A, (X1 - X0, Y1 - Y0), flags=cv2.INTER_AREA if np.hypot(*a) * RA < .5 else cv2.INTER_LINEAR)
            if np.hypot(*a) * RA < .8: z = cv2.GaussianBlur(z, (0, 0), .5)
            weg = x['v'] * .033 * np.hypot(*a)                          # Verwischen bei 1/30 s
            if weg > 1.2:
                g = int(weg) | 1; K = np.zeros((g + 2, g + 2), np.float32); e = a / np.hypot(*a) * weg / 2; cv2.line(K, tuple(int(round(t)) for t in ((g + 2) // 2 - e)), tuple(int(round(t)) for t in ((g + 2) // 2 + e)), 1); z = cv2.filter2D(z, -1, K / K.sum())
            hoch = l.mitte[i, 1]; g = np.s_[Y0:Y1, X0:X1]; frei = ~((self.art[g] == 1) & (self.X[g][..., 1] > hoch + .035)); z = z * frei[..., None]
            t = lin(b[g]) * self.hell ** .75; ohne = t                   # zurück in Licht umrechnen
            t = t * (1 - z[..., 3:]) + z[..., :3] * self.hell
            if x['licht'] and x['nr'] in (1, 5, 6) and vorn > -.1:       # die Lampen selbst blenden, wenn sie zur Kamera zeigen
                yy, xx = np.mgrid[Y0:Y1, X0:X1]; h = 0
                for u in (-.02, .02): p = m + a * .062 + q * u; h = h + np.exp(-((xx - p[0]) ** 2 + (yy - p[1]) ** 2) / (2 * (1.6 if x['nr'] == 1 else 2.0) ** 2))
                t = t + (h * frei)[..., None].astype(np.float32) * np.float32([.9, .55, .45] if x['nr'] != 6 else [1.2, 1.0, .5]) * min(1, .35 + vorn) * self.kegel
            w = self.zweig[g]; b[g] = self._zeige(t) * (1 - w) + b[g] * w
        if bein is not None: a = bein[..., 3:].astype(np.float32) / 255; b = b * (1 - a) + bein[..., :3] * a
        y, x = self.N.integers(0, 40), self.N.integers(0, 40); b += self.rauschen[self.N.integers(0, 6), y:y + 360, x:x + 480]
        return np.clip(b, 0, 255, out=b).astype(np.uint8)


def ohne_strom(x, l, breite):
    """Steht oder rollt das Auto gerade über eine Stelle ohne Strom?"""
    L = l.laenge; hinter = lambda w: ((x['s'] - w + .5) % 1 - .5) * L
    for w in l.weichen:
        if x.get('tot') and x['tot'][0] < hinter(w) < x['tot'][1]: return True
        if any(von < hinter(w) < von + (bis - von) * breite for von, bis in WEICHE): return True
    if x['spur'] == 0 and l.box:
        e, a = hinter(l.box[0]), hinter(l.box[3]); return EIN[0] < e < EIN[0] + (EIN[1] - EIN[0]) * min(1.1, breite) or AUS[0] < a < AUS[0] + (AUS[1] - AUS[0]) * breite
    return False


def motor(x, l, strom=True):
    """Ein Zeitschritt mit Haftreibung, Steigung und stromlosen Stellen."""
    x['licht'] = strom and not ohne_strom(x, l, x['kontakt'])
    berg = float(l.last[int(x['s'] * len(l.s)) % len(l.s)])
    zug = x['kv'] * x['stufe'] if x['licht'] else 0.
    if x['v'] < .02:
        schwelle = x['haft'] + max(0, berg) * (KANTE if x['haft'] > .4 else 1.3)
        ziel = zug - .05 - berg if zug > schwelle else 0.
    else:
        ziel = max(0., zug - .05 - berg) if zug else 0.
    auf = any(0 < ((x['s'] - w + .5) % 1 - .5) * l.laenge < .5 for w in l.weichen)
    x['v'] += DT / (.22 if zug else ROLLT_AUS if auf else .2) * (max(0., ziel) - x['v'])
    if x['v'] < .02 and ziel <= 0:
        x['v'] = 0.


def startorte(R, l, art):
    """Wo die Autos vor der Initialisierung stehen: verstreut, oder wie nach einem abgebrochenen Rennen dicht beieinander"""
    L, orte = l.laenge, {}
    nrn = [1, 2, 5, 6]; R.shuffle(nrn)
    for nr in nrn:
        for _ in range(500):
            if orte and (art == 'dicht' or art == 'gemischt' and R.random() < .3):
                s0, sp = R.choice(list(orte.values())); s = (s0 + R.choice((-1, 1)) * R.uniform(.145, .4) / L) % 1; spur = sp if R.random() < .6 else 1 - sp
            else: s, spur = R.random(), R.randrange(2)
            x = dict(s=s, spur=spur)
            if ohne_strom(x, l, 1.4) or any(TOT[0] < ((s - w + .5) % 1 - .5) * L < TOT[1] for w in l.weichen) or l.unten[spur, int(s * len(l.s)) % len(l.s)] and R.random() < .8: continue
            if all(min((s - q) % 1, (q - s) % 1) * L > (.142 if spur == p else 0) for q, p in orte.values()): break
        orte[nr] = s, spur
    return orte


def laufe(saat, hell=1.0, rennen=40, film=None, reden=False, kegel=1.0, mensch=True, hoechstens=130, runden=0, aussetzer=1.0, dreid=None, mitschnitt=None, netz=None):
    R, N = random.Random(saat), np.random.default_rng(saat)
    D = plan.lade(os.path.join(os.path.dirname(HIER), 'strecke.json')); K = Kamera(D, hell, N, kegel) if not dreid else __import__('kamera_funde').Kamera(D, saat, wechselweg) if dreid == 'funde' else __import__('kamera3d').Kamera(D, dreid, saat, wechselweg); l = K.l; L, n = l.laenge, len(l.s)
    T, meld = [0.0], []
    p = plaetze.Plaetze(threading.Condition(), lambda: None, lambda *x: meld.append((round(T[0], 1), x[1])), lambda *x: None, types.SimpleNamespace(anstoss=threading.Event()), lambda: T[0])
    globals()['P_'] = p                                                 # für Mitschnitte von außen
    a = auge.Auge(lambda: None, strecke=os.path.join(os.path.dirname(HIER), 'strecke.json')); a.an, a.zustand, a.v.strecke, a.naechste_suche = True, 'sieht', l, 1e9; p.auge, p.funk = a, 'aus'
    a.aussehen = plan.Aussehen(os.path.join(HIER, 'sim-aussehen.npz' if saat % 3 == 0 else 'sim-aussehen-sauber.npz'))      # jede dritte: verschmutzt wie am 26.12.2026, an der Boxenausfahrt stand beim Lernen ein Auto
    if netz: import netzauge; a.fuehrung = netzauge.Fuehrung(K.netz() if dreid == 'funde' else netzauge.NetzAuge(netz))      # das neuronale Netz führt, ohne Antippen
    a.aussehen.datei = None                                               # nie zurückschreiben, sonst verdirbt ein Fall den nächsten
    wissen = json.load(open(os.environ.get('WISSEN') or os.path.join(HIER, 'sim-ki-wissen.json')))
    for nr, f in wissen['farben'].items() if isinstance(wissen.get('farben'), dict) else ():
        try: a.farbe(int(nr), f)
        except Exception: pass
    p.wissen['bahn'] = [1, 2, 5, 6]
    orte = startorte(R, l, R.choice(('verstreut', 'gemischt', 'dicht'))); autos = []
    for nr, (s, spur) in orte.items():
        w = AUTOS[nr]; autos.append(dict(nr=nr, s=s, spur=spur, v=0.0, stufe=0, leitung=collections.deque(), taste=False, licht=True, ab=None, seit=0.0, kv=w['kv'] * R.uniform(.9, 1.1), haft=w['haft'] * R.uniform(.8, 1.2),
                                         kontakt=w['kontakt'] * R.uniform(.7, 1.25), grip=w['grip'] * R.uniform(.92, 1.08), hilfe=None, letzte=None, runden=[], ruht=0.0))
        p.p[nr].art = 'ki'; p.p[nr].ki = ki.Ki(8000, random.Random(saat * 10 + nr), wissen.get(str(nr))); p.p[nr].ki.tank = None
    je = {x['nr']: x for x in autos}
    e = dict(saat=saat, hell=hell, start={k: (round(v[0], 3), v[1]) for k, v in orte.items()}, erkannt=None, aufgestellt=None, sauber=False, stoss=0, unfall=0, abflug=0, geschoben=0, falsch_auf=0.0, falsch_rennen=0.0, irrtum=0, runden={}, warum=[])
    p.bahn(True); p.aufstellen('ampel'); p.bahn(False, strom=True)
    start, linien, bilder, nb, bein, nk, z_alt, proben, filmbilder = None, [], collections.deque(), 0.0, None, 0.0, {}, [0, 0], []
    lauf = R.uniform(8, 60) if mensch and R.random() < .35 else None                            # läuft einfach so durchs Bild
    schwelle = {nr: R.uniform(9, 18) for nr in je}
    ueber, gezaehlt, im_ziel, beruehrt = collections.Counter(), {}, {}, {}      # Weichenüberfahrten; Runden seit dem Start; Zeit der Zielankunft; letzte Berührung je Paar
    e.update(anstoesse=[], hilfe_rennen=0, haengt=0, ueberfahrten=0, im_ziel=im_ziel, rennzeit=None, weichen={})      # weichen je Auto: [mit Gas, davon liegen geblieben, Gas war 0, davon liegen geblieben]
    if runden: rennen = 60 + 25 * runden                                # mehr als doppelt so lang wie nötig: Dann ist es kein Rennen mehr
    while T[0] < (start + 3 + rennen if start else hoechstens) and not (runden and len(im_ziel) == 4 and T[0] > max(im_ziel.values()) + 3):
        t = T[0]
        if e['erkannt'] is None and any('Erkannt' in m[1] for m in meld):
            ist = {nr: x for nr, x in a.v.spuren.items()}; fehl = {nr: round(float(((ist[nr].s - x['s'] + .5) % 1 - .5) * L * 100)) if nr in ist else None for nr, x in je.items()}
            e['erkannt'] = all(d is not None and abs(d) < 16 for d in fehl.values())
            if not e['erkannt']: e['warum'].append(('Antippen, cm daneben', fehl))
        if not start and p.aufstellung and p.aufstellung['fertig']:
            start = t + 3
            for x in autos: x['letzte'] = None                          # die Zeit vor dem Start gehört zu keiner Runde
            m = {nr: (x['spur'], (-x['s']) % 1 * L) for nr, x in je.items()}; m = {nr: (sp, w - L if w > L - 1 else w) for nr, (sp, w) in m.items()}; e['aufgestellt'] = round(t, 1); e['wo'] = {nr: ('ia'[sp], round(w, 2)) for nr, (sp, w) in m.items()}
            frei = [(0 if g > 0 else 1, m) for g, m in plaetze.STARTPLAETZE[:4]]; e['sauber'] = all(any(sp == q and abs(w - g) < .24 for sp, w in m.values()) for q, g in frei)
        los = bool(start and t > start); p.funk = 'bereit' if t > 1.5 else 'aus'; p.bahn(los, fertig=tuple(im_ziel), strom=True if not start or t < start - 2 or los else False); strom = not start or t < start - 2 or los
        for nr, (gas, taste) in p.befehle(t).items():
            if nr in je: je[nr]['leitung'].append((t + .12 + R.uniform(0, .03), min(15, gas // 8), taste))
        for x in autos:
            while x['leitung'] and x['leitung'][0][0] <= t: _, x['stufe'], x['taste'] = x['leitung'].popleft()
            if x['ab']:
                x['v'] = 0.0
            else:
                motor(x, l, strom)
                if x['v'] ** 2 * abs(l.k[int(x['s'] * n) % n]) > x['grip']:
                    x['ab'], x['v'], x['seit'], x['licht'] = (R.choice((-1, 1)) * R.uniform(.10, .19), R.uniform(-1.2, 1.2)), 0.0, t, False; e['abflug'] += 1; e['warum'].append(('Abflug', x['nr'], round(t, 1), round(x['s'], 3)))
            # Hilfe von Hand: hängt ein Auto fest, das fahren soll, schiebt es jemand an; ein abgeflogenes wird wieder eingesetzt
            K_ = p.p[x['nr']].ki; soll = x['stufe'] > 0 or (K_.zustand == ki.STEHT or strom and not x['licht']) and (p.aufstellung or los)      # ohne Licht sieht man ihm an, dass es hängt
            x['ruht'] = x['ruht'] + DT if x['v'] < .02 and (soll or x['ab']) else 0.0
            if mensch and x['ruht'] > schwelle[x['nr']] and not x['hilfe']:
                x['hilfe'] = t + 1.6; bein = bein or [t, R.randrange(3)]; schwelle[x['nr']] = R.uniform(3, 9) if los else R.uniform(9, 18)      # im Rennen greift schnell jemand ein (27.12.2026, 17:52)
            if mensch and not x['hilfe'] and any('finde ich nicht' in m[1] and 'Auto %d' % x['nr'] in m[1] for m in meld[x.setdefault('gelesen', 0):]):      # das Programm bittet darum
                x['hilfe'] = t + R.uniform(4, 8); bein = bein or [x['hilfe'] - 1.6, R.randrange(3)]
            x['gelesen'] = len(meld)
            if x['hilfe'] and t > x['hilfe']:
                if x['ab']: x['ab'] = None; x['licht'] = True
                x['s'] = (x['s'] + .35 * DT / L) % 1
                x['tot'] = None                                         # angefasst: hat wieder Kontakt
                if t > x['hilfe'] + .45: x['hilfe'], x['ruht'] = None, 0.0; e['geschoben'] += 1; e['hilfe_rennen'] += los; e['warum'].append(('geschoben', x['nr'], round(t, 1), round(x['s'], 3), K_.lage(t)['tut']))
        vorher = {x['nr']: querlage(x, L) for x in autos}
        for x in autos:
            for y in autos:
                if y is x or x['ab'] or y['ab']: continue
                d = (y['s'] - x['s']) % 1 * L
                if d < .14 and abs(vorher[x['nr']] - vorher[y['nr']]) < .06 and x['v'] > y['v']:
                    hart = x['v'] - y['v'] > .25; e['stoss'] += hart
                    if x['v'] - y['v'] > .1 and t - beruehrt.get((x['nr'], y['nr']), -9) > 1: e['anstoesse'].append((round(t, 1), x['nr'], y['nr'], round(x['v'] - y['v'], 2), round(x['s'], 3), 'rennen' if los else 'auf'))
                    beruehrt[x['nr'], y['nr']] = t
                    y['v'] = min(x['v'], y['v'] + .3 * (x['v'] - y['v'])); x['v'] = y['v'] * .95
        for x in autos:
            if x['ab']: continue
            neu = (x['s'] + x['v'] * DT / L) % 1
            quert = next((i for i, w in enumerate(l.weichen) if (w - x['s']) % 1 < (neu - x['s']) % 1), None)
            if quert is not None:                                       # der wievielte Kontakt wie lange aussetzt, hängt nur vom Fall ab, nicht vom Programm
                ueber[x['nr'], quert] += 1; e['ueberfahrten'] += los
                x['tot'] = AUSSETZER_AB, AUSSETZER_AB + random.Random('%d/%d/%d/%d' % (saat, x['nr'], quert, ueber[x['nr'], quert])).expovariate(1 / (AUSSETZER[x['nr']] * x['kontakt'] / AUTOS[x['nr']]['kontakt'])) * aussetzer
                x['fahrt'] = [x['stufe'], False]                        # kleinstes Gas auf dieser Weiche; blieb liegen
            if x.get('fahrt') is not None:
                da = min(((neu - w) % 1) * L for w in l.weichen)
                if not x['fahrt'][1] and da < .6: x['fahrt'][0] = min(x['fahrt'][0], x['stufe'])
                x['fahrt'][1] |= .1 < da < .6 and x['v'] < .02
                if da >= .6:
                    z = e['weichen'].setdefault(x['nr'], [0, 0, 0, 0]); k = 0 if x['fahrt'][0] else 2; z[k] += 1; z[k + 1] += x['fahrt'][1]; x['fahrt'] = None
            hier = next((i for i, w in enumerate(l.weichen) if TOT[0] < ((x['s'] - w + .5) % 1 - .5) * L < TOT[1]), None)
            if x['v'] >= .1: x['stand'] = False
            elif x['v'] < .02 and hier is not None and not x.get('stand'):       # bleibt dort stehen
                x['stand'] = True
                if aussetzer and x.get('tot') and x['hilfe'] is None and random.Random('%d/%d/%d/%d/steht' % (saat, x['nr'], hier, ueber[x['nr'], hier])).random() < TOT_ANTEIL: x['tot'] = -.02, .6; e['haengt'] += los
            if x.get('weiche') is not None and (neu - x['weiche']) % 1 * L >= DIAGONALE:
                x['weiche'] = None
            weiche = next((w for w in l.weichen if (w - x['s']) % 1 < (neu - x['s']) % 1), None) if x['taste'] else None
            if weiche is not None:
                x['weiche'] = weiche
                x['spur'] = 1 - x['spur']
            if neu < x['s'] - .5: linien.append((t + .05, x['nr'], t))
            x['s'] = neu
        for x in autos:
            if x['ab'] or x.get('weiche') is None:
                continue
            for y in autos:
                if y is not x and not y['ab'] and seitentreffer(x, y, vorher, L):
                    e['unfall'] += 1
                    e['warum'].append(('Unfall beim Wechseln', x['nr'], y['nr'], round(t, 1)))
                    x['ab'], x['v'], x['licht'] = (.13, .8), 0.0, False
                    break
        for q in [q for q in linien if q[0] <= t]:
            linien.remove(q); wann, nr, echt = q; p.linie(nr, round(echt * 1000)); x = je[nr]
            if los and x['letzte'] and echt - x['letzte'] > 3: x['runden'].append(round(echt - x['letzte'], 1))
            x['letzte'] = echt
            if los and nr not in im_ziel:
                gezaehlt[nr] = gezaehlt.get(nr, -1) + 1                 # die erste Überfahrt nach dem Start ist noch keine Runde
                if runden and gezaehlt[nr] and (im_ziel or gezaehlt[nr] >= runden): im_ziel[nr] = round(t, 1)
        if lauf and t > lauf: bein, lauf = bein or [t, 0], None
        if t >= nb:
            nb += 1 / FPS; nb += R.uniform(.25, .5) if R.random() < .001 else 0; f = None
            if bein:
                i = int((t - bein[0]) * 12) + 0
                if i < len(K.beine): f = K.beine[i]
                else: bein = None
            b = K.nimm(autos, f); bilder.append((t + .07, t, b))
            if mitschnitt: mitschnitt(t, b, K.wahrheit, a, start)
        while bilder and bilder[0][0] <= t:
            _, wann, b = bilder.popleft(); a.genau = wann; a.nimm(wann, cv2.resize(b, (960, 720), interpolation=cv2.INTER_NEAREST))
            if a.rechner: a.rechner.join()
            if film and wann >= film[1] and len(filmbilder) < film[3]:
                film[1] += film[2]; g = cv2.imdecode(np.frombuffer(a.jpeg(), np.uint8), 1); cv2.putText(g, '%.1f' % wann, (400, 50), 0, 1.1, (0, 255, 0), 2); filmbilder.append(cv2.resize(g, (640, 480)))
        if t >= nk and e['erkannt'] is not None:
            nk = t + .1; k = {x['nr']: x for x in a.karte(t)['autos']}
            for nr, x in je.items():
                q = k.get(nr); falsch = bool(q and q['art'] != 'daneben' and not x['ab'] and abs((q['s'] - x['s'] + .5) % 1 - .5) * L > .35); e['falsch_rennen' if los else 'falsch_auf'] += falsch * .1
                z = p.p[nr].ki.zustand
                if z != z_alt.get(nr):
                    if z == ki.STEHT and not x['ab'] and not ohne_strom(x, l, x['kontakt']): e['irrtum'] += 1; e['warum'].append(('gibt auf', nr, round(t, 1), round(x['s'], 3), q and q['s']))
                    z_alt[nr] = z
        if getattr(p, 'gelb', None): e['gelb'] = round(e.get('gelb', 0) + DT, 2)
        T[0] = round(t + DT, 4)
    e['runden'] = {nr: x['runden'] for nr, x in je.items()}; e['dauer'] = round(T[0], 1)
    e['gezaehlt'], e['rennzeit'] = gezaehlt, start and round(T[0] - start, 1)
    e['bestanden'] = bool(runden and len(im_ziel) == 4 and not e['hilfe_rennen'] and not e['abflug'] and not e['unfall'] and not any(a[5] == 'rennen' for a in e['anstoesse']))
    e['abgebrochen'] = bool(getattr(p, 'tippfehler', None)) and not start      # nach drei Tippversuchen sicher angehalten
    if not start: e['ende'] = {nr: (round(x['s'], 3), 'ia'[x['spur']], p.p[nr].ki.lage(T[0])['tut'], bool(x['ab'])) for nr, x in je.items()}
    if film and filmbilder:
        z = [np.hstack(filmbilder[i:i + 4]) for i in range(0, len(filmbilder) // 4 * 4, 4)]; cv2.imwrite(film[0], np.vstack(z))
    if reden: e['meldungen'] = meld
    if dreid: K.schliesse()
    return e


if __name__ == '__main__':
    o = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
    f = o('--film', ''); ab, takt, anzahl = o('--ab', 0.0), o('--takt', 2.0), o('--bilder', 16)
    print(json.dumps(laufe(int(sys.argv[1]), o('--hell', 1.0), o('--rennen', 40.0), [f, ab, takt, anzahl] if f else None, '-v' in sys.argv, o('--kegel', 1.0), runden=o('--runden', 0), aussetzer=o('--aussetzer', 1.0), dreid=o('--3d', '') or None, netz=o('--netz', '') or None), ensure_ascii=False, default=float))
