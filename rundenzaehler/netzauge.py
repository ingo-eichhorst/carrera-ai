"""Erkennt Autos mit einem kleinen neuronalen Netz, gelernt aus Bildern der 3D-Szene (../bahn3d) und echten Aufnahmen. Braucht nur OpenCV und numpy.

Jedes Bild wird für sich erkannt. Das Netz sagt zweierlei: Wo ist irgendein Auto, gleich welcher Farbe? Und wo sind die vier bekannten (1 Cheetah dunkelblau, 2 Cheetah rot,
5 Porsche weiß, 6 Morgan hellblau)? Es braucht kein Bild der leeren Bahn und kein Antippen.
Fuehrung macht daraus Ort, Spur und Tempo auf der Bahn, wie sie wirklich gebaut ist, samt Linsenfehler (bahn-gebaut.json). Fremde Autos bekommen ihre Nummer an der Zähllinie."""
import json, os, threading
import cv2, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); OBEN = .018 + .012; NR = (1, 2, 5, 6)


def lies(k, v):
    """Ausgaben des Netzes [4 oder 5, 90, 120] und [8 oder 10, 90, 120] -> {Nr: [(x, y, Sicherheit), …], 'alle': […]} in Bildpunkten bei 480 × 360, das Sicherste zuerst"""
    p = 1 / (1 + np.exp(-np.clip(k, -50, 50))); erg = {}
    for j in range(len(k)):
        spitzen = np.argwhere((p[j] > .12) & (p[j] >= cv2.dilate(p[j], np.ones((3, 3), np.uint8)))); z = []
        for y, x in spitzen:
            z.append((float((x + .5 + v[2 * j, y, x]) * 4), float((y + .5 + v[2 * j + 1, y, x]) * 4), float(p[j, y, x])))
        erg[NR[j] if j < 4 else 'alle'] = sorted(z, key=lambda q: -q[2])[:3 if j < 4 else 14]
    return erg


class Bahn:
    """Bahn wie gebaut, im Bild einer bestimmten Kamera (480 × 360), mit Linsenfehler"""
    def __init__(s, p):
        d = json.load(open(os.path.join(H, 'strecke.json'))); g = json.load(open(os.path.join(H, 'bahn-gebaut.json'))); s.L = d['L']; S = (np.array(d['s']) - d['zaehler']) % s.L; o = np.argsort(S); s.s = S[o] / s.L; q = np.array(d['quer'])[o]; m = (np.array(d['mitte']) + (0, OBEN, 0) + np.array(g['delta'])[:, None] * np.array(d['quer']))[o]
        box = np.array([np.nan if b is None else b for b in d['boxspur']], float)[o]; box[np.nan_to_num(box) <= .0501] = np.nan; k = p[7:] if len(p) > 7 else g['p'][7:]; f = .5; K = np.array([[p[0] * f, 0, 240], [0, p[0] * f, 180], [0, 0, 1.]]); pro = lambda X: cv2.projectPoints(X.reshape(-1, 1, 3), np.float64(p[1:4]), np.float64(p[4:7]), K, np.array([k[0], k[1], 0, 0]))[0].reshape(-1, 2)
        s.spur = np.stack([pro(m + .05 * q), pro(m - .05 * q), np.where(np.isnan(box)[:, None], 1e6, pro(m + np.nan_to_num(box)[:, None] * q))]); s.weichen = [((w - d['zaehler']) % s.L) / s.L for w in d['weichen']]; s.massstab = np.linalg.norm(np.roll(s.spur[0], -3, 0) - np.roll(s.spur[0], 3, 0), axis=1) / (6 * s.L / len(o))      # Bildpunkte je Meter
    def orte(s, x, y, weit=14.):
        """Mögliche Orte zu einem Bildpunkt: [(Spur, Ort, Abstand in Bildpunkten)], je Spur und Ebene der nächste"""
        erg = []
        for g in (0, 1, 2):
            d = np.hypot(*(s.spur[g] - (x, y)).T); n = len(d); c = np.flatnonzero((d < weit) & (d <= np.roll(d, 1)) & (d < np.roll(d, -1)))
            for i in c:
                a, b, e = d[(i - 1) % n], d[i], d[(i + 1) % n]; t = np.clip(.5 * (a - e) / max(1e-6, a - 2 * b + e), -.5, .5); erg.append((g, (s.s[i] + t / n) % 1, float(b)))
        return erg

class Einmessen:
    """Gleicht die Kameralage auf etwa 1 mm genau ab: sucht den Querschnitt der Fahrbahn (Schienen, Schlitze, Mittelstrich) im Bild"""
    def __init__(s):
        d = json.load(open(os.path.join(H, 'strecke.json'))); g = json.load(open(os.path.join(H, 'bahn-gebaut.json'))); s.q = np.array(d['quer']); s.m = np.array(d['mitte']) + (0, .018, 0) + np.array(g['delta'])[:, None] * s.q; s.linse = np.array([*g['p'][7:9], 0, 0]); s.off = np.arange(-.13, .1301, .001); o = s.off
        m = sum(np.exp(-.5 * ((o - c - r) / .0022) ** 2) for c in (-.05, .05) for r in (-.0065, .0065)) - .7 * sum(np.exp(-.5 * ((o - c) / .0025) ** 2) for c in (-.05, .05)) + .8 * np.exp(-.5 * (o / .003) ** 2); s.sch = np.arange(-40, 41)
        s.schablonen = np.stack([np.roll(m, j) for j in s.sch])[:, 45:-45]; s.schablonen -= s.schablonen.mean(1, keepdims=True); s.schablonen /= np.linalg.norm(s.schablonen, axis=1, keepdims=True)
    def pro(s, p, X, jac=False):
        K = np.array([[p[0], 0, 480], [0, p[0], 360], [0, 0, 1.]]); x, J = cv2.projectPoints(np.asarray(X, float).reshape(-1, 1, 3), np.float64(p[1:4]), np.float64(p[4:7]), K, s.linse); x = x.reshape(-1, 2)
        return (x, np.hstack([(J[:, 6] + 0)[:, None] * 0 + np.where(np.arange(len(J)) % 2 == 0, J[:, 6], J[:, 7])[:, None], J[:, :6]])) if jac else x
    def messen(s, grau, p):
        X = s.m[:, None] + s.off[None, :, None] * s.q[:, None]; P = s.pro(p, X.reshape(-1, 3)).reshape(len(s.m), -1, 2).astype(np.float32); Z = np.stack([cv2.remap(grau, P[..., 0], P[..., 1], cv2.INTER_LINEAR, borderValue=0) for _ in (0,)])[0]
        Z = cv2.GaussianBlur(cv2.copyMakeBorder(Z, 6, 6, 0, 0, cv2.BORDER_WRAP), (1, 13), 3)[6:-6][:, 45:-45]; Z = Z - cv2.blur(Z, (41, 1)); Z -= Z.mean(1, keepdims=True); Z /= np.linalg.norm(Z, axis=1, keepdims=True) + 1e-3; g = Z @ s.schablonen.T; i = g.argmax(1); return s.sch[i] * .001, g[np.arange(len(g)), i]
    def passe(s, bild, p0, runden=5):
        """bild 960 × 720, p0: ungefähre Lage. Liefert (Lage, Rest in mm im Median, Anteil gut erkannter Querschnitte)"""
        grau = cv2.GaussianBlur(cv2.cvtColor(bild, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), .7); p = np.array(p0[:7], float)
        for r in range(runden):
            v, g = s.messen(grau, p); gut = (g > .35) & (abs(v) < .038); 
            if gut.sum() < 60: return np.array(p0[:7], float), 99., float(gut.mean())
            ziel = s.pro(p, s.m[gut] + v[gut, None] * s.q[gut])
            for _ in range(4):
                x, J = s.pro(p, s.m[gut], True); e = (ziel - x).ravel(); w = np.repeat(np.minimum(1, g[gut] / .6), 2) / np.sqrt(1 + (e / 1.5) ** 2); A = J * w[:, None]; p = p + np.linalg.solve(A.T @ A + 1e-6 * np.diag(np.diag(A.T @ A)), A.T @ (w * e))
        v, g = s.messen(grau, p); gut = g > .35; return p, 1000 * float(np.median(abs(v[gut]))) if gut.any() else 99., float(gut.mean())


class NetzAuge:
    def __init__(s, datei=os.path.join(H, 'netz.onnx')):
        s.netz, s.mess = cv2.dnn.readNetFromONNX(datei), Einmessen()

    def erkenne(s, bild):
        s.netz.setInput(cv2.dnn.blobFromImage(bild, 1 / 127.5, (480, 360), (127.5,) * 3)); k, v = s.netz.forward(['karte', 'fein'])
        return lies(k[0], v[0])


class Stand:
    """Was die Führung über ein Auto weiß"""
    __slots__ = 'h', 'wechsel', 'fremd', 'neben', 'p', 'spur', 'q', 'ab', 'aus', 'v', 'xy', 'schub', 'taste'

    def __init__(self, h, t):
        self.h, self.wechsel, self.fremd, self.neben, self.p = h, 0, None, None, 0.0      # h: schiene.Annahme; fremd: (seit, Ort) deutlich woanders; neben: seit wann neben dem Schlitz
        self.taste = False                                              # drückte die KI die Weichentaste, als es zuletzt fuhr?
        self.schub = 0.0                                                # so weit (m) liegen die Funde im Mittel vor dem Ort, an dem es steht
        self.v, self.xy = 0.0, None                                     # Tempo bei der letzten Sicht; Bildpunkt eines liegenden Autos
        self.spur, self.q, self.ab, self.aus = None, 0.0, t, {}         # spur: auge.Spur für Plätze und KI; q: wirkliche Querlage (m); ab: seit wann bekannt; aus: {Aussehen: wie sehr}


class Fuehrung:
    """Das Netz führt: Aus seinen Funden entstehen in jedem Bild Ort, Spur und Tempo aller Autos (auge.Spur). Dafür braucht es kein Bild der leeren Bahn und kein Antippen.
    a: {Nummer: Stand}, fremde: Autos, deren Nummer noch niemand kennt. Wie ein Auto mit dieser Nummer aussieht, steht in aussehen: Anfangs gilt 1, 2, 5, 6 wie gelernt. Zählt die
    Control Unit etwas anderes, etwa weil der Porsche als Ghostcar 7 fährt, gilt nach zwei Überfahrten das.
    Verdeckt sind Autos nur unter der Brücke und hinter Menschen, dort hilft das Tempo, das die KI gerade steuert."""
    FEST = {n: n for n in NR}                                           # so sehen die bekannten Autos aus
    SICHER, KLAR, EINS = .35, .6, 7.0                                   # ab hier zählt ein Fund; ab hier auch gegen die Erwartung; so nah (Bildpunkte) meinen zwei Funde dasselbe Auto
    NEBEN = .042, .06                                                   # so weit (m) darf es neben dem Schlitz liegen: sonst, an einer Weiche beim Spurwechsel

    def __init__(self, netz):
        self.netz, self.lage, self.bahn, self.rechnet, self.a, self.fremde, self.anwaerter, self.dauer = netz, None, None, None, {}, [], [], 0.0
        self.schief = np.zeros(64)                                      # um so viel (m) liegen Funde hier neben dem Schlitz, obwohl das Auto darin fährt: gelernt an fahrenden Autos
        self.reihe = {}                                                 # id(Stand) → Fund, wo die Reihenfolge auf der Spur entscheidet
        self.maske, self.tempo = None, {}                               # wo Menschen im Bild sind; id(Stand) → so schnell fährt es laut KI
        self.lieger = []                                                # [seit, Ort, zuletzt] was neben den Schlitzen liegt und noch kein Auto ist
        self.vermutet = set()                                           # diese Nummern bekam ein Auto nur, weil es als einziges übrig war
        self.gegen = {}                                                 # Nummer → seit wann ihr Auto steht, obwohl die KI Gas gibt
        self.gezaehlt = set()                                           # diese Nummern hat die Control Unit schon gesehen
        self.aussehen, self.widerspruch, self.linien, self.t = {n: n for n in NR}, {}, [0, 0], None      # linien: Überfahrten laut Control Unit: davon sah das Netz das Auto dort; alle

    def _richte_ein(self, lage, gross):
        """Neue Kameralage: selbst genau nachmessen. Beim ersten Mal gleich, später nebenher"""
        def miss():
            p, rest, gut = self.netz.mess.passe(gross, lage.p)
            b = Bahn(p); n = len(b.s); i = (b.s * len(lage.s)).astype(int) % len(lage.s)
            b.unten = np.stack([lage.unten[g][i] for g in (0, 1, 2)]); b.jem = np.maximum(20., np.linalg.norm(b.spur[0] - b.spur[1], axis=1) / .1)      # Bildpunkte je Meter quer
            self.bahn, self.rest = b, (rest, gut)
        self.lage = lage
        if self.bahn is None:
            miss()
        elif not (self.rechnet and self.rechnet.is_alive()):
            self.rechnet = threading.Thread(target=miss, daemon=True); self.rechnet.start()
        else:
            self.lage = None                                            # gleich noch einmal

    def weit(self, von, bis):
        return ((bis - von + .5) % 1 - .5) * self.bahn.L

    def _an_weiche(self, ort):
        return any(-.12 < self.weit(w, ort) < .55 for w in self.bahn.weichen)

    def _verdeckt(self, g, ort, maske, rand=3):
        """None, 'bruecke' oder 'mensch': Kann die Kamera ein Auto hier gerade nicht sehen?"""
        b = self.bahn; n = len(b.s); k = (int(ort * n) + np.arange(-rand, rand + 1)) % n
        if b.unten[g][k].any():
            return 'bruecke'
        if maske is not None:
            p = np.clip((b.spur[g][k] / 4).astype(int), 0, (119, 89))
            if maske[p[:, 1], p[:, 0]].any():
                return 'mensch'
        return None

    def _quer(self, x, y, ort):
        """Querlage (m, + innen) eines Bildpunkts am Ort"""
        b = self.bahn; n = len(b.s); i = int(ort * n) % n; mitte = lambda j: (b.spur[0][j % n] + b.spur[1][j % n]) / 2
        quer, laengs = (b.spur[0][i] - b.spur[1][i]) / .1, (mitte(i + 3) - mitte(i - 3)) / (6 * b.L / n)      # Bildpunkte je Meter. Im Bild stehen beide Richtungen nicht senkrecht aufeinander
        det = laengs[0] * quer[1] - laengs[1] * quer[0]; d = (x, y) - mitte(i)
        return float((laengs[0] * d[1] - laengs[1] * d[0]) / det) if abs(det) > 1e-6 else 0.0

    def _funde(self, roh):
        """Alle Autos im Bild: [{'x', 'y', 'p', 'aus': {Aussehen: Sicherheit}, 'orte': [(Spur, Ort, m quer, Bildpunkte)]}]"""
        liste = lambda k: [f for f in (roh.get(k) or ()) if f[2] > .12] if isinstance(roh.get(k), (list, type(None))) else [roh[k]]
        d = [dict(x=x, y=y, p=p, aus={}) for x, y, p in liste('alle') if p > self.SICHER]
        nah = lambda x, y: min((f for f in d if np.hypot(f['x'] - x, f['y'] - y) < self.EINS), key=lambda f: np.hypot(f['x'] - x, f['y'] - y), default=None)
        for n in NR:
            for x, y, p in liste(n):
                f = nah(x, y)
                if f is None and p > self.SICHER:
                    f = dict(x=x, y=y, p=p, aus={}); d.append(f)
                if f is not None:
                    if p > max(f['aus'].values(), default=0) and p > .5:      # genauer als „irgendein Auto“
                        f['x'], f['y'] = x, y
                    f['aus'][n] = max(p, f['aus'].get(n, 0)); f['p'] = max(f['p'], p)
        b = self.bahn
        for f in d:
            f['orte'], f['frei'] = [], True
            for g, o, px in b.orte(f['x'], f['y'], 40.):
                i = int(o * len(b.s)) % len(b.s)
                if not (b.unten[g][i] and b.unten[g][(i + 6) % len(b.s)] and b.unten[g][i - 6]):
                    f['orte'].append((g, o, px / b.jem[i], px))
        return d

    def _passt(self, f, box):
        return [q for q in f['orte'] if (q[0] < 2 or box) and (q[2] < self.NEBEN[self._an_weiche(q[1])] or q[3] < 4)]

    def nimm(self, t, bild, gross, lage, v, maske=None):
        """Ein Bild (480 × 360). v: auge.Verfolger, dessen spuren und namenlos gesetzt werden"""
        a0 = cv2.getTickCount()
        if lage is not self.lage:
            self._richte_ein(lage, gross)
        self.t, self.maske, self.tempo = t, maske, {id(z): v.modell[nr] for nr, z in self.a.items() if nr in v.modell}
        d, fest = self._funde(self.netz.erkenne(bild)), bool(v.fest and v.dabei)
        for nr in [nr for nr in self.a if fest and nr in range(1, 7) and nr not in v.dabei]:      # fährt nicht mehr mit: bleibt ein Auto, aber ohne Namen
            self.fremde.append(self.a.pop(nr))
        nrn = [nr for nr in (sorted(v.dabei) if fest else NR) if self.aussehen.get(nr) is not None]
        nrn += [nr for nr in self.a if nr not in nrn]
        alle = [*self.a.values(), *self.fremde]
        for z in alle:
            ohne = self._ohne(z, v)
            z.h.weiter(t, ohne, self.bahn.L)
            z.h.pss = max(z.h.pss, 1e-5); grenz = .95 * (z.h.pss * z.h.pvv) ** .5; z.h.psv = min(grenz, max(-grenz, z.h.psv))      # sonst wird die Unsicherheit negativ, und jeder Fund gilt
        wer = lambda f, a: f['aus'].get(a, 0) > self.SICHER and f['aus'][a] >= .6 * max(f['aus'].values())
        self._der_reihe_nach(d)
        gesehen = set()
        for nr in sorted(nrn, key=lambda nr: self.a[nr].h.gemessen if nr in self.a else -1, reverse=True):      # wer eben noch zu sehen war, wählt zuerst
            z, a, box = self.a.get(nr), self.aussehen.get(nr), nr not in v.gas or nr in v.zur_box
            meine = [f for f in d if f['frei'] and a is not None and wer(f, a)]
            if z is None:
                z = self._finde(nr, meine, t)
            elif not self._folge(z, meine, box, t):
                if a is not None and any(f['aus'][a] > self.KLAR for f in meine):      # ist anderswo klar zu erkennen: Dann ist das Auto hier ein anderes
                    self._woanders(z, [f for f in meine if not self._ist_das_fremde(f, z, t)], a, box, t, maske)
                else:                                                   # irgendein Auto dort, wo es sein müsste. Nicht, wenn es besser zu einem anderen passt: Dunkelblau galt sonst als
                    andere = [self.aussehen[n] for n in nrn if n != nr and self.aussehen.get(n) is not None]      # das fremde Auto neben der Boxengasse und fuhr blind los (Simulation 28.12.2026)
                    rest = [f for f in d if f['frei'] and (not any(f['aus'].get(o, 0) > self.KLAR for o in andere) or a is None and self._ist_das_fremde(f, None, t, z)) and self._gehoert(f, z)]
                    if not self._folge(z, rest, box, t, eng=a is not None) and a is None:
                        self._woanders(z, [f for f in rest if f['orte'] and min(abs(self.weit(z.h.ms, q[1])) for q in f['orte']) < .4 + .7 * z.v], None, box, t, maske)
            if z is not None and z.h.gemessen == t:
                gesehen.add(id(z))
                self._setze(z, t, self._ohne(z, v))
                if z.h.v > .3 and any(ja for wann, ja in v.tasten.get(nr, ()) if t - .7 < wann):
                    z.taste = True
                elif not self._an_weiche(z.h.s):                        # erst hinter der Weiche ist der Spurwechsel vorbei. Ein kurzes Wackeln im Stand löschte es sonst, und Dunkel fuhr hinein (Rennen 127 und 132)
                    z.taste = False
                z.spur.quert = z.taste and z.h.v < .3 and z.h.gleis < 2 and self._an_weiche(z.h.s)      # blieb mitten im Spurwechsel stehen: Schiebt es jemand an, führt die Weiche es auf die andere Spur
        for z in sorted(self.fremde, key=lambda z: z.ab):
            if self._folge(z, [f for f in d if f['frei'] and self._gehoert(f, z)], True, t) or self._woanders(z, [f for f in d if f['frei'] and f['orte'] and self._gehoert(f, z) and min(abs(self.weit(z.h.ms, q[1])) for q in f['orte']) < .4 + .7 * z.v], None, True, t, maske):
                gesehen.add(id(z))
                self._setze(z, t, None)
        for f in d:
            if f['frei']:
                self._neuer_fremder(f, t)
        self.anwaerter = [w for w in self.anwaerter if t - w[-1][0] < .4]
        for z in [*self.a.values(), *self.fremde]:
            if id(z) not in gesehen and z.h.gemessen != t and z.spur is not None:
                self._vermute(z, t, v, maske)
        hier = [q for q in [*self.a.values(), *self.fremde] if q.h.gemessen == t]      # wo eins wirklich zu sehen ist, steht kein zweites: Hellblau wartete 33 s auf einen Geist an seiner eigenen Stelle (Fall 717)
        self.fremde = [z for z in self.fremde if t - z.h.gemessen < .3 or not any(q.h.gleis == z.h.gleis and abs(self.weit(q.h.s, z.h.s)) < .10 for q in hier)]
        self._nach_dem_gas(t, v); self._bleibt_uebrig(t, v, fest); self._wieder_da(t)
        weg = lambda z, grenze: z.spur is None or t - z.h.gemessen > (max(grenze, 2.6) if z.neben else grenze) and t - z.spur.t > (.05 if z.neben else .5)
        for nr in [nr for nr, z in self.a.items() if weg(z, 3)]:
            z = self.a.pop(nr); v.verloren[nr] = z.h.ms, z.h.gemessen, z.h.gleis, True
        self.fremde = [z for z in self.fremde if not weg(z, 1.5)]
        v.netz, v.spuren, v.namenlos = True, {nr: z.spur for nr, z in self.a.items()}, [z.spur for z in self.fremde]
        self.dauer += .1 * ((cv2.getTickCount() - a0) / cv2.getTickFrequency() - self.dauer)
        return d

    def _ohne(self, z, v):
        """Seit wann bekommt es kein Gas? None: bekommt welches, oder niemand weiß es"""
        return next((v.gas.get(nr) for nr, q in self.a.items() if q is z), None)

    def _anders(self, f, z):
        """0 bis 1: So verschieden sieht der Fund vom Auto z aus, wie es bisher aussah"""
        return max(abs(f['aus'].get(n, 0) - z.aus.get(n, 0)) for n in NR) if self.t - z.ab > 1 else 0.0

    def _der_reihe_nach(self, d):
        """Zwei Autos, die das Netz nicht unterscheiden kann, dicht hintereinander auf einer Spur: Sie können nicht durcheinander hindurch, also behält das vordere den vorderen Fund.
        Ein Ghostcar schob das KI-Auto an, beide tauschten die Namen, und die KI wartete auf sich selbst (Simulation 28.12.2026, Fall 454)."""
        fremd = [z for nr, z in self.a.items() if self.aussehen.get(nr) is None] + self.fremde; self.reihe = {}
        fremd = [z for z in fremd if z.spur is not None and not z.neben and z.h.gleis < 2 and self.t - z.h.gemessen < .3]
        klar = [a for nr, a in self.aussehen.items() if a is not None and nr in self.a]
        for z in fremd:
            y = min((y for y in fremd if y is not z and y.h.gleis == z.h.gleis and 0 < self.weit(z.h.ms, y.h.ms) < .35), key=lambda y: self.weit(z.h.ms, y.h.ms), default=None)
            if y is None or id(z) in self.reihe or id(y) in self.reihe:
                continue
            k = [(self.weit(z.h.ms, q[1]), f) for f in d if not any(f['aus'].get(a, 0) > self.KLAR for a in klar) for q in self._passt(f, True) if q[0] == z.h.gleis and -.12 < self.weit(z.h.ms, q[1]) < self.weit(z.h.ms, y.h.ms) + .25]
            if len(k) == 2 and abs(k[0][0] - k[1][0]) > .08:
                k.sort(key=lambda q: q[0]); self.reihe[id(z)], self.reihe[id(y)] = k[0][1], k[1][1]

    def _ist_das_fremde(self, f, wer, t, nur=None):
        """Liegt dieser Fund da, wo gerade ein Auto in fremder Farbe fahren muss, und das bekannte Auto, nach dem er aussieht, ist anderswo? Der blaue Opel des Nutzers sieht in Fahrt oft
        aus wie Dunkelblau. War das unter der Brücke, wanderte sein Name zwei Meter weit zum Opel, und alle bremsten vor Phantomen (Mensch gegen KI, 28.12.2026)."""
        def fern(y):
            return min((abs(self.weit(y.h.s, o)) + (.0 if g == y.h.gleis or self._an_weiche(o) else .2) for g, o, m, px in f['orte'] if m < .06 or px < 4), default=9)
        fremd = [z for nr, z in self.a.items() if self.aussehen.get(nr) is None and z is not wer and z.spur is not None and not z.neben and t - z.h.gemessen < 1.0]
        if nur is not None:
            fremd = [z for z in fremd if z is nur]
        fremd = [z for z in fremd if fern(z) < .30]
        if not fremd:
            return False
        for nr, y in self.a.items():                                    # sieht das fremde deutlich mehr danach aus als das, was gerade so heißt? Dann sind die Namen vertauscht (Simulation 1325)
            art = self.aussehen.get(nr)
            if art is not None and f['aus'].get(art, 0) > self.KLAR and any(z.aus.get(art, 0) > max(self.KLAR, y.aus.get(art, 0) + .2) for z in fremd):
                return False
        nah = [z for nr, z in self.a.items() if self.aussehen.get(nr) is not None and f['aus'].get(self.aussehen[nr], 0) > self.KLAR and fern(z) < .6]
        return not nah

    def _gehoert(self, f, z):
        """Passt dieser Fund zu keinem anderen verfolgten Auto besser als zu z?"""
        if id(z) in self.reihe or any(q is f for q in self.reihe.values()):
            return self.reihe.get(id(z)) is f

        def fern(y):
            return .15 * self._anders(f, y) + min((abs(self.weit(y.h.s, o)) + (.0 if g == y.h.gleis else .1) for g, o, m, px in f['orte'] if m < .06 or px < 4), default=9)
        for y in [*self.a.values(), *self.fremde]:                      # genau da liegt schon ein anderes: Als jemand nach einem Auto griff, hielt es die Führung für das daneben (Fall 225)
            if y is not z and y.neben and y.xy is not None and np.hypot(f['x'] - y.xy[0], f['y'] - y.xy[1]) < 5 and (z.xy is None or not z.neben or np.hypot(f['x'] - z.xy[0], f['y'] - z.xy[1]) > 5):
                return False
        eigen = fern(z)
        return all(y is z or y.spur is None or y.neben or fern(y) >= eigen for y in [*self.a.values(), *self.fremde])

    def _folge(self, z, funde, box, t, eng=False):
        """Der Fund, der am besten zur Erwartung passt. eng: Es sieht dort zwar nach einem Auto aus, aber nicht nach diesem"""
        import schiene
        h, best, dt = z.h, None, t - z.h.gemessen; streut = (h.pss + .02 ** 2) ** .5
        for f in funde:
            a, m, hoch = (.08, 2., .30) if eng else (.12, 3., 9.) if f['p'] > self.KLAR else (.08, 2., .35)      # ein schwacher Fund zählt nur nah an der Erwartung
            for g, o, quer, px in self._passt(f, box):
                w = self.weit(h.s, o)
                if eng and g != h.gleis and not self._an_weiche(o) and 2 not in (g, h.gleis):
                    continue
                if abs(w) > min(hoch, a + m * streut) or not -.25 < self.weit(h.ms, o) < schiene.SPITZE * dt + .25:
                    continue
                if not self._kann_dort_sein(z, f, o, w, dt):
                    continue
                kosten = 6 * self._anders(f, z) + (px / 3) ** 2 + (w / streut) ** 2 / 2 + (0 if g == h.gleis else 1. if self._an_weiche(o) or 2 in (g, h.gleis) else 5.)
                if best is None or kosten < best[0]:
                    best = kosten, g, o, f
        if best is None:
            return False
        _, g, o, f = best
        z.wechsel = z.wechsel + 1 if g != h.gleis else 0
        if z.wechsel >= 3 or z.neben:
            h.gleis, z.wechsel = g, 0
        h.miss(t, o, self.bahn.L, f['p'] * (.6 if eng else 1)); z.fremd = z.neben = None; z.p = f['p']; f['frei'] = False
        q, i = self._quer(f['x'], f['y'], o), int(o * 64) % 64
        if h.v > .4 and h.gleis < 2 and not self._an_weiche(o) and not eng:      # wer fährt, sitzt im Schlitz: Der Rest ist Messfehler, hinten im Bild bis 2 cm
            for j, w in ((-1, .02), (0, .05), (1, .02)):
                self.schief[(i + j) % 64] += w * (max(-.03, min(.03, q - (.05, -.05)[h.gleis])) - self.schief[(i + j) % 64])
        z.schub += .15 * ((self.weit(z.spur.s, o) if z.spur is not None else 0.0) - z.schub)
        z.v = h.v
        z.q += (1. if dt > .5 else .4 if h.v > .3 else .12) * (q - self.schief[i] - z.q)      # nach einer Lücke kann es umgesetzt sein: Dann gilt, was jetzt zu sehen ist
        for n in NR:
            z.aus[n] = z.aus.get(n, 0) + .1 * (f['aus'].get(n, 0) - z.aus.get(n, 0))
        return True

    def _am_brueckenrand(self, z, f, t):
        """Fuhr es eben unter die Brücke und schaut dort noch halb hervor? Derselbe Bildpunkt gehört auch zur Fahrbahn oben: Das Auto galt als dort stehend, und das nächste fuhr unten mit
        2 m/s auf (Simulation 28.12.2026, Rennen 1062). Liefert den Ort unten oder None."""
        h, n = z.h, len(self.bahn.s)
        if h.gleis > 1 or t - h.gemessen > 6 or self._verdeckt(h.gleis, h.ms, None) and not self.bahn.unten[h.gleis][int(h.ms * n) % n]:
            return None
        j = (int(h.ms * n) + np.arange(int(-.15 / self.bahn.L * n), int(1.1 / self.bahn.L * n))) % n; j = j[self.bahn.unten[h.gleis][j]]
        if not len(j):
            return None
        weg = np.hypot(*(self.bahn.spur[h.gleis][j] - (f['x'], f['y'])).T); i = int(np.argmin(weg))
        return float(self.bahn.s[j[i]]) if weg[i] < 18 else None

    def _kann_dort_sein(self, z, f, o, w, dt):
        """War es eben verdeckt, taucht es nur auf, wohin es fahren konnte, und nicht auf einem Menschen: Beim Anschieben von Hellblau verdeckte jemand Dunkelblau und Rot, die Hand sah
        aus wie ein rotes Auto, und beide sprangen bis zu zwei Meter weit dorthin (echtes Rennen vom 28.12.2026)."""
        if dt < .12:
            return True
        if self.weit(z.h.ms, o) > (max(z.v, self.tempo.get(id(z), 0.0)) + .6) * dt + .3:
            return False
        nr = next((nr for nr, q in self.a.items() if q is z), None); a = self.aussehen.get(nr)
        return abs(w) < .12 or (f['aus'].get(a, 0) if a else f['p']) > .8 or not self._auf_mensch(f)      # klar erkannt gilt es auch am Rand eines Menschen: So kommt es wieder hervor

    def _auf_mensch(self, f):
        x, y = int(f['x'] / 4), int(f['y'] / 4)
        return self.maske is not None and bool(self.maske[max(0, y - 1):y + 2, max(0, x - 1):x + 2].any())

    def _woanders(self, z, funde, a, box, t, maske=None):
        """Klar zu sehen, aber nicht dort, wo es sein müsste: abgeflogen, umgesetzt, oder die Verfolgung irrte. a: Aussehen oder None bei fremden Autos"""
        import schiene
        funde = [f for f in funde if (f['aus'].get(a, 0) if a else f['p']) > self.KLAR]
        for f in sorted(funde, key=lambda f: -f['p']):
            o = self._am_brueckenrand(z, f, t)
            if o is not None:
                z.h.miss(t, o, self.bahn.L, f['p'] * .6); z.fremd = z.neben = None; z.p = f['p']; f['frei'] = False; z.v = z.h.v
                return True
            passt = self._passt(f, box)
            if passt:
                g, o, quer, px = min(passt, key=lambda q: q[3]); z.neben = z.neben if z.neben and a is None else None
                z.fremd = (z.fremd[0] if z.fremd and abs(self.weit(z.fremd[1], o)) < .30 else t, o)
                if t - z.fremd[0] > (1.5 if self._verdeckt(z.h.gleis, z.h.s, maske) else .25):      # ist es gerade verdeckt, sieht vielleicht nur ein anderes so ähnlich aus
                    z.h = schiene.Annahme(g, o, 0.0, t); z.fremd = z.neben = None; z.spur = None; f['frei'] = False
                    self.fremde = [y for y in self.fremde if y is z or abs(self.weit(y.h.ms, o)) > .1 or y.h.gleis != g]
                    return True
                return False
            if f['orte']:                                               # auf keiner Spur, also daneben. Eine Lücke zwischen beiden Schwellen ließ ein liegendes Auto verschwinden (Simulation 28.12.2026, Fall 225)
                g, o, quer, px = min(f['orte'], key=lambda q: .3 * abs(self.weit(z.h.ms, q[1])) + 3 * q[2])      # vor allem die nächste Spur: Es rutscht oft weiter, als das Auge es zuletzt sah (Fälle 553 und 554)
                if a is None and (abs(self.weit(z.h.ms, o)) > .5 or abs(self._quer(f['x'], f['y'], o)) > .20):      # zu weit weg, vielleicht parkt dort eins
                    continue
                z.neben, z.xy = z.neben or t, (f['x'], f['y']); f['frei'] = False
                if z.spur is not None and t - z.neben > (1.5 if z.v < .15 and z.spur.daneben is None and t - z.spur.hand < .5 else .25):            # liegt neben dem Schlitz, vielleicht halb auf der anderen Spur
                    z.h.v, z.h.s, z.h.ms, z.h.t = 0.0, o, o, t; z.q = self._quer(f['x'], f['y'], o) - self.schief[int(o * 64) % 64]
                    s = z.spur; s.daneben, s.t, s.gesehen, s.vs, s.s, s.ms, s.q = s.daneben or z.neben, t, t, 0.0, o, o, z.q
                    z.h.gemessen = t - 1e-6                             # gesehen, aber nicht auf der Spur
                    return False
        return False

    def _finde(self, nr, funde, t):
        """Auto nr zum ersten Mal: nach drei Bildern an derselben Stelle. Fuhr dort schon eins ohne Namen, ist es das"""
        for f in funde:
            passt = self._passt(f, True)
            if not passt or f['aus'][self.aussehen[nr]] < .5:
                continue
            z = self._neuer(f, passt, t, nr)
            if z is not None:
                self.a[nr] = z; self.fremde = [y for y in self.fremde if y is not z]
                return z
        return None

    def _neuer_fremder(self, f, t):
        passt = self._passt(f, True)
        if f['p'] < (.8 if self._auf_mensch(f) else .5):                # eine Hand ist kein Auto
            return
        if not passt:
            return self._neuer_lieger(f, t)
        g, o, _, _ = min(passt, key=lambda q: q[3])
        q = self._quer(f['x'], f['y'], o) if g < 2 else 9.0             # genau neben einem anderen am Start: Das Ghostcar neben dem Porsche galt als dessen Bug, und die KI fuhr hinein (Fall 321)
        if any(z.spur is not None and abs(self.weit(z.h.s, o)) < (.11 if z.h.gleis == g else .05) and (z.h.gleis == g or abs(q - z.q) < .07) for z in [*self.a.values(), *self.fremde]):      # Bug oder Heck eines bekannten
            return
        z = self._neuer(f, passt, t, None)
        if z is not None:
            self.fremde.append(z); self._setze(z, t, None)

    def _neuer_lieger(self, f, t):
        """Liegt eine Sekunde lang neben den Schlitzen, aber auf der Fahrbahn: ein Hindernis, auch wenn es noch nie gefahren ist, etwa weil die Kamera eben erst angeht"""
        import schiene
        wo = [(abs(q), o, g, q) for g, o, _, _ in f['orte'] if g < 2 for q in [self._quer(f['x'], f['y'], o)] if abs(q) < .125]
        self.lieger = [w for w in self.lieger if t - w[2] < .4]
        if not wo:
            return
        _, o, g, q = min(wo)
        if any(z.spur is not None and abs(self.weit(z.h.s, o)) < .15 for z in [*self.a.values(), *self.fremde]):
            return
        w = next((w for w in self.lieger if abs(self.weit(w[1], o)) < .06), None)
        if w is None:
            self.lieger.append([t, o, t]); return
        w[2] = t
        if t - w[0] > 1:
            self.lieger.remove(w); z = Stand(schiene.Annahme(g, o, 0.0, t), t); z.q, z.neben, z.xy = q, w[0], (f['x'], f['y'])
            self.fremde.append(z); self._setze(z, t, None); z.spur.daneben, z.spur.q = w[0], q

    def _neuer(self, f, passt, t, nr):
        import schiene
        g, o, _, _ = min(passt, key=lambda q: q[3]); f['frei'] = nr is None
        for z in self.fremde:
            if nr is not None and abs(self.weit(z.h.s, o)) < .15 and t - z.ab > .1:
                f['frei'] = False; self._folge(z, [f], True, t); f['frei'] = False
                return z
        if nr is None:                                                  # taucht hinter der Brücke oder hinter jemandem wieder auf: Es ist das Auto, das dort verschwand. Sonst blieb ein Geist liegen (Fall 455)
            weg = [z for z in [*self.fremde, *(z for n, z in self.a.items() if self.aussehen.get(n) is None)] if z.spur is not None and not z.neben and t - z.h.gemessen > .25 and z.h.gleis == g and
                   (z.v > .15 or z.spur.hand > z.h.gemessen) and -.1 < self.weit(z.h.ms, o) < 2.2 * (t - z.h.gemessen) + .1 and self.weit(z.h.ms, o) < 2.5]
            if len(weg) == 1:
                z = weg[0]; tempo = z.v; z.h = schiene.Annahme(g, o, tempo, t); z.q = self._quer(f['x'], f['y'], o); z.spur, z.fremd = None, None; f['frei'] = False
                self._setze(z, t, None); return None
        w = next((w for w in self.anwaerter if w[0][3] == nr and -.15 < self.weit(w[-1][1], o) < .5 and t > w[-1][0]), None)
        if w is None:
            self.anwaerter.append([(t, o, g, nr)]); return None
        w.append((t, o, g, nr)); f['frei'] = False
        if len(w) < 3 or t - w[0][0] < .08:
            return None
        self.anwaerter = [x for x in self.anwaerter if x is not w]; tempo = max(0.0, self.weit(w[0][1], o) / (t - w[0][0]))
        return Stand(schiene.Annahme(g, o, tempo if tempo > .1 else 0.0, t), t)

    def _setze(self, z, t, ohne):
        """Den gemessenen Ort in die Spur übernehmen, die Plätze und KI benutzen"""
        import auge, schiene
        h, l, a = z.h, self.lage or self.alte_lage, z.spur
        self.alte_lage = l
        ruht = ohne is not None and t - ohne > .8
        if a is not None and ruht and h.gleis == a.gleis and abs(self.weit(a.s, h.s)) < .035 and t - a.gesehen < .5:      # steht: nicht mit dem Bildrauschen zittern
            if abs(z.schub) < .025:
                h.s = a.s
            else:                                                       # jemand hat es ein paar Zentimeter geschoben. Es blieb sonst am alten Ort, und die KI merkte nicht, dass ihr geholfen wurde (Fall 344)
                h.s = h.ms = (a.s + z.schub / self.bahn.L) % 1; z.schub = 0.0
        k = int(h.s * len(l.s)) % len(l.s); x, y = (float(q) for q in l.schlitze[h.gleis, k]); quer = float(l.spuren[h.gleis, k])
        if a is None:
            a = z.spur = schiene.ruest_aus(auge.Spur(t, x, y, h.s), h.gleis, t)
            a.quer, a.gross, a.echt, a.sah, a.frei, a.bewiesen, a.q = quer, 1.0, 1.0, 3.0, True, True, None
        a.folge(t, x, y, h.s, quer)
        a.gleis, a.spur, a.ms, a.gesehen, a.fehlt, a.daneben, a.q = h.gleis, (1, -1, 1)[h.gleis], h.s, t, 0.0, None, None
        a.vs = max(0.0, h.v) / self.bahn.L
        if ruht and a.vs * self.bahn.L < .08:
            a.vs = h.v = 0.0
        if ruht and a.vs and t - ohne > 1.2:                            # ohne Gas und seit 0,6 s auf der Stelle
            alt = next((w for w in reversed(a.weg) if t - w[0] > .6), None)
            if alt and abs(self.weit(alt[3], h.s)) < .06:
                a.vs = h.v = 0.0
        a.vs_gemessen = a.vs * self.bahn.L
        a.q = z.q if h.gleis < 2 and (self._an_weiche(h.s) or h.v < .1 or h.v < .4 and abs(z.q - (.05, -.05)[h.gleis]) > .02) else None      # steht es quer oder zwischen den Spuren, versperrt es vielleicht beide

    def _vermute(self, z, t, v, maske):
        """Gerade nicht zu sehen. Unter der Brücke und hinter Menschen gilt der hochgerechnete Ort, sonst wird die Spur alt und das Auto gilt bald als weg."""
        h, a, b, dt, ohne = z.h, z.spur, self.bahn, t - z.h.gemessen, self._ohne(z, v)
        nah = z.neben is None or abs(z.q) < .25 and any(q is z for q in self.a.values())      # auf der Bahn oder gleich daneben, nicht das geparkte Auto
        if a.daneben is not None:                                       # liegt neben dem Schlitz. Steht jemand davor, etwa um es aufzuheben, liegt es dort noch: Die KI fuhr sonst los und hinein
            if maske is not None and z.xy is not None and dt < 25:      # (Simulation 28.12.2026, Fall 105)
                x, y = int(z.xy[0] / 4), int(z.xy[1] / 4)
                if maske[max(0, y - 2):y + 3, max(0, x - 2):x + 3].any():
                    a.t, z.h.gemessen = t, max(z.h.gemessen, t - 1.0); a.hand = t if nah else a.hand
            if dt < 2.5:
                a.t = t
            return
        nr = next((nr for nr, q in self.a.items() if q is z), None)
        if z.v < .12 and dt < 3 and not self._verdeckt(h.gleis, h.ms, None):      # stand eben noch und ist plötzlich nicht zu sehen: Dann ist wohl ein Arm davor, und es steht noch
            h.v, h.s, a.t, a.vs = 0.0, h.ms, t, 0.0
            return
        if nr in v.modell and dt > .05:                                 # die KI weiß, ob sie gerade bremst: Dunkelblau galt sonst nach 0,5 s 25 cm zu weit vorn, und Weiß fuhr auf
            h.v += .3 * (min(v.modell[nr], h.v + .3) - h.v)
        if ohne is not None and t - ohne > 1.2:
            h.v = 0.0
        soll, schritt = max(0.0, self.weit(h.ms, h.s)), b.L / len(b.s)
        i0 = int(h.ms * len(b.s)); weg = None
        for j in range(-4, int(min(soll, 2.0) / schritt) + 5):
            weg = self._verdeckt(h.gleis, ((i0 + j) % len(b.s)) / len(b.s), maske, 0)
            if weg:
                break
        if weg:
            ende = j                                                    # weiter als bis zum Ende der verdeckten Stelle wäre es zu sehen
            while ende < j + 200 and self._verdeckt(h.gleis, ((i0 + ende + 1) % len(b.s)) / len(b.s), maske, 0):
                ende += 1
            ort = min(soll, max(0.0, (ende + 2) * schritt))
            for q in [*self.a.values(), *self.fremde]:                  # auch unsichtbar fährt es nicht durch ein anderes hindurch
                if q is not z and q.h.gleis == h.gleis and .04 < self.weit(h.ms, q.h.s) < 2:
                    ort = min(ort, max(0.0, self.weit(h.ms, q.h.s) - .13))
            if weg == 'mensch' and z.v < .15:                           # stand, als jemand davortrat: steht wohl noch, auch wenn die KI Gas gibt. Fährt es doch, taucht es gleich wieder auf
                ort, h.v = 0.0, 0.0
                if dt > .4:
                    a.hand = t
            # Müsste längst wieder zu sehen sein: Dann liegt es dort, unter der Brücke oder hinter jemandem. Es galt sonst als fahrend, und das nächste fuhr hinein (Simulation 28.12.2026, Fall 123).
            # Für die anderen gilt das sofort. Das Auto selbst rechnet erst noch weiter: Hellblau war nur kurz nicht zu erkennen, glaubte zu stehen, gab Gas und flog ab (Rennen 111).
            steckt = ohne is None and z.v > .15 and z.v * dt > ort + .6
            if steckt:
                a.hinten = t, (h.ms + max(0.0, j * schritt) / b.L) % 1
            if steckt and dt > 1.6:
                ort, soll, h.v, a.hand = max(0.0, j * schritt), 9.0, 0.0, t
            if weg != 'mensch' and dt > .8 and (steckt or h.v < .1):
                a.quert = True                                          # steht unter der Brücke: Auf welcher Spur, ist am Rand nicht sicher zu sehen, also sperrt es beide (Rennen 1071)
            if dt < 6 or steckt and dt < 25 or weg == 'mensch' and dt < 20 or ohne is not None and t - ohne > 1 and dt < 240:
                h.s = a.s = (h.ms + ort / b.L) % 1
                l = self.lage or self.alte_lage; k = int(a.s * len(l.s)) % len(l.s)
                a.t, a.x, a.y, a.vs = t, *(float(q) for q in l.schlitze[h.gleis, k]), 0.0 if ort < soll - .3 else max(0.0, h.v) / b.L
                a.weg.append((t, a.x, a.y, a.s))
                return
        if dt > .05 and a.gleis == h.gleis:                             # auge.blick rechnet von der letzten Sicht aus weiter
            a.vs = max(0.0, soll) / min(dt, 1.0) / b.L
        if dt > 1.5:
            h.s = h.ms                                                  # an einer freien Stelle nicht zu sehen: nicht weiter raten

    # ---- Nummern -------------------------------------------------------------------------------

    def linie(self, nr, t):
        """Die Control Unit hat Auto nr gezählt. True, wenn das Netz es auch dort sah. Sonst bekommt das Auto, das dort wirklich fuhr, die Nummer"""
        if self.bahn is None:
            return False
        dort = lambda z: z.spur is not None and z.neben is None and t - z.spur.t < .4 and -.55 < self.weit(0.0, z.h.s) < .8 and z.h.gleis < 2
        z = self.a.get(nr); gut = z is not None and t - z.h.gemessen < .6 and abs(self.weit(0.0, z.h.s)) < .8
        self.linien = [self.linien[0] + gut, self.linien[1] + 1]; self.gezaehlt.add(nr)
        if gut:
            self.vermutet.discard(nr)
        if gut:
            self.widerspruch = {k: w for k, w in self.widerspruch.items() if k[0] != nr}
            return True
        k = [z for z in self.fremde if dort(z) and z.h.v > .1]
        if len(k) == 1 and (nr not in self.a or t - self.a[nr].h.gemessen > 1):      # ein Auto ohne Namen fuhr dort: Das ist es
            self.benenne(nr, k[0])
            return True
        falsch = [(m, z) for m, z in self.a.items() if m != nr and dort(z) and z.h.v > .1]
        if len(falsch) == 1 and not k:                                  # ein anderes sah so aus: beim zweiten Mal gilt die Control Unit
            m, z = falsch[0]; w = self.widerspruch[nr, m] = self.widerspruch.get((nr, m), 0) + 1
            if w >= 2 or m not in self.gezaehlt and self.aussehen.get(m) != self.FEST.get(m):      # die andere Nummer war nur vermutet
                self.widerspruch = {}
                self.aussehen[nr], self.aussehen[m] = self.aussehen.get(m), self.aussehen.get(nr) if nr in self.a else None
                alt = self.a.get(nr); self.a[nr] = z
                if alt is not None: self.a[m] = alt
                else: del self.a[m]
        return False

    def _nach_dem_gas(self, t, v):
        """Die KI gibt Gas, „ihr“ Auto steht, und gleich daneben fährt ein anderes so schnell, wie ihr Gas es verlangt, und sieht mehr nach ihr aus: Dann ist das andere ihres. Lag der Opel
        nach einem Abflug an der Bahn, blieb der Name von Dunkelblau beim Vorbeifahren an ihm kleben, und Dunkelblau fuhr bis zu einer Runde lang blind (Simulation 28.12.2026, 1322 und 1343)."""
        self.gegen = {nr: ab for nr, ab in self.gegen.items() if nr in v.vom_gas}
        for nr, soll in v.vom_gas.items():
            z, art = self.a.get(nr), self.aussehen.get(nr)
            if z is None or art is None or soll < .4 or z.h.v > max(.25, .35 * soll):
                self.gegen.pop(nr, None)
                continue
            if soll < .8:                                               # nimmt vor einer Kurve kurz Gas weg: Die Uhr läuft weiter (Rennen 1374)
                continue
            seit = t - self.gegen.setdefault(nr, t)
            if seit < .4:
                continue
            k = [(m, y) for m, y in [*((m, y) for m, y in self.a.items() if m not in v.gas), *((None, y) for y in self.fremde)] if y.spur is not None and not y.neben and t - y.h.gemessen < .15
                 and .6 * soll < y.h.v < 1.4 * soll + .2 and y.aus.get(art, 0) > max(.55, z.aus.get(art, 0) + .15) and (seit > .8 or -.3 < self.weit(z.h.s, y.h.s) < 1.0 + 1.5 * soll * seit)]      # nach einer Weile auch weiter weg: Es war schon 3 m voraus (Rennen 1383)
            if len(k) == 1:
                m, y = k[0]; self.gegen.pop(nr); self.a[nr] = y
                if m is None: self.fremde = [q for q in self.fremde if q is not y] + [z]
                else: self.a[m] = z

    def _bleibt_uebrig(self, t, v, fest):
        """Fehlt genau ein Teilnehmer und fährt oder steht genau ein Auto ohne Nummer auf der Bahn, ist es das. So kommt auch ein Auto in fremder Farbe nach einem Abflug wieder zu seinem Namen"""
        da = [z for z in self.fremde if z.spur is not None and not z.neben and z.h.gemessen > t - .3]
        for nr in [nr for nr in self.vermutet if nr in self.a and nr in self.FEST]:      # war nur geraten, und jetzt ist das richtige Auto klar zu sehen: Der blaue Opel galt als Hellblau,
            richtig = [z for z in da if z.aus.get(self.FEST[nr], 0) > .6 and t - z.ab > .5]      # und Hellblau selbst blieb ohne Namen (echte Bahn, 28.12.2026)
            if len(richtig) == 1 and self.a[nr].aus.get(self.FEST[nr], 0) < .5:
                self.benenne(nr, richtig[0]); self.vermutet.discard(nr); da.remove(richtig[0])
        fehlt = [nr for nr in {*(v.dabei or ()), *self.aussehen} if nr not in self.a and (nr > 6 or not fest or nr in v.dabei) and nr in self.gezaehlt]      # nur wer schon einmal sicher erkannt war: Auto 3 stand unter der Brücke, und das Ghostcar bekam seine Nummer (Fall 454)
        if len(da) == 1 and len(fehlt) == 1 and t - da[0].ab > 1.0 and (self.aussehen.get(fehlt[0]) is None or da[0].aus.get(self.aussehen[fehlt[0]], 0) > .5):
            self.benenne(fehlt[0], da[0]); self.vermutet.add(fehlt[0])

    def _wieder_da(self, t):
        """Ein Auto in fremder Farbe ist seit über 1 s verdeckt, und seitdem ist genau ein neues ohne Nummer aufgetaucht: Das ist es, es steht nicht mehr dort, wo es verschwand (Fall 504)"""
        weg = [nr for nr, z in self.a.items() if self.aussehen.get(nr) is None and nr in self.gezaehlt and t - z.h.gemessen > 1
               and not z.neben and z.h.gleis < 2 and abs(z.q - (.05, -.05)[z.h.gleis]) < .02]      # stand richtig im Schlitz. Eins, das liegt, fährt nicht weg (Fall 648)
        neu = [z for z in self.fremde if z.spur is not None and t - z.spur.t < .3 and t - z.ab > .5 and max(z.aus.values(), default=0) < .5]
        if any(t - z.h.gemessen > .5 for nr, z in self.a.items() if nr not in weg):      # fehlt noch ein anderes, könnte es auch das sein (Fall 646)
            return
        if len(weg) == 1 and len(neu) == 1 and neu[0].ab > self.a[weg[0]].h.gemessen:
            del self.a[weg[0]]; self.benenne(weg[0], neu[0])

    def benenne(self, nr, z):
        """Dieses Auto hat die Nummer nr, wie es auch aussieht"""
        alt = self.a.pop(nr, None)
        if alt is not None and alt is not z:
            self.fremde.append(alt)
        self.fremde = [y for y in self.fremde if y is not z]; self.a[nr] = z
        art = max(z.aus, key=z.aus.get, default=None)
        self.aussehen[nr] = art if art is not None and z.aus[art] > .5 else None      # keins der bekannten: Dann hilft nur die Verfolgung

    def wer_rollt(self, vorher):
        """vorher: {id: Ort} der fremden Autos. Genau eins hat sich seitdem bewegt? Das bekam gerade Gas"""
        k = [z for z in self.fremde if z.spur is not None and (id(z) not in vorher or self.weit(vorher[id(z)], z.h.s) > .045)]
        return k[0] if len(k) == 1 else None

    def orte_fremder(self):
        return {id(z): z.h.s for z in self.fremde}
