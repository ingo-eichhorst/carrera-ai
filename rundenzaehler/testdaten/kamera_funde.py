"""Schnelle Vorprüfung für bahnsim.py ohne Bilder: Statt des neuronalen Netzes liefert diese Kamera die Funde direkt aus den wahren Orten, mit Fehlern,
wie sie das Netz an echten Aufnahmen macht. So dauert ein Rennen über 40 Runden Minuten statt einer Stunde. Die Führung, die Plätze und die KI sind dieselben.
Gemessen am 27.12.2026 (19:43 bis 19:46): Rauschen im Stand 0,1 Bildpunkte, in Fahrt 0,8 (Dunkelblau 1,6); nicht gesehen: Rot und Weiß 2 %, Hellblau 9 %, Dunkelblau 20 %,
die Brücke eingerechnet. Hier: einzelne Aussetzer je Auto, dazu Lücken bis 0,6 s, hinterm Christbaum öfter; selten ein Fund am falschen Ort bis 0,25 s; unter der Brücke nichts."""
import os, json, numpy as np, cv2
import plan, netzauge
HIER = os.path.dirname(os.path.abspath(__file__)); BASIS = os.path.dirname(HIER)


class Kamera:
    def __init__(self, daten, saat=0, wechselweg=None, fehler=1.0):
        self.p = json.load(open(os.path.join(BASIS, 'bahn-gebaut.json')))['p']; self.l = plan.Lage(daten, self.p[:7]); self.wechselweg, self.fehler = wechselweg, fehler; self.R = np.random.default_rng(saat)
        self.beine, self.wahrheit = [None] * 34, None; self.b = netzauge.Bahn(self.p); self.b.unten = np.stack([self.l.unten[g][(self.b.s * len(self.l.s)).astype(int) % len(self.l.s)] for g in (0, 1, 2)])
        g = self.R.integers(60, 200, (45, 60, 3)).astype(np.uint8); self.leer = cv2.GaussianBlur(cv2.resize(g, (480, 360), interpolation=cv2.INTER_NEAREST), (0, 0), 1.5); self.funde, self.nr, self.luecke, self.falsch, self.t = {}, 0, {}, {}, 0.
        d = json.load(open(os.path.join(BASIS, 'strecke.json'))); e = json.load(open(os.path.join(BASIS, 'bahn-gebaut.json'))); S = (np.array(d['s']) - d['zaehler']) % d['L']; o = np.argsort(S); self.quer = np.array(d['quer'])[o]
        self.mitte = (np.array(d['mitte']) + (0, netzauge.OBEN, 0) + np.array(e['delta'])[:, None] * np.array(d['quer']))[o]; self.K = np.array([[self.p[0] / 2, 0, 240], [0, self.p[0] / 2, 180], [0, 0, 1.]])

    ZITTERN, FEHLT = {1: 1.6, 2: .9, 5: .75, 6: .75}, {1: .10, 2: .01, 5: .01, 6: .04}

    def bild(self, X):
        return cv2.projectPoints(np.float64(X).reshape(1, 1, 3), np.float64(self.p[1:4]), np.float64(self.p[4:7]), self.K, np.array([*self.p[7:9], 0, 0]))[0].reshape(2)

    def nimm(self, autos, bein=None):
        R, F, z, n = self.R, self.fehler, {n: (0., 0., .02) for n in netzauge.NR}, len(self.b.s); self.t += 1 / 24
        self.wahrheit = []
        for x in autos:
            delta, w = self.wechselweg(x['s'], x['spur'], x.get('weiche'), self.l.laenge); quer = float(self.l.spuren[x['spur'], int(x['s'] * len(self.l.s)) % len(self.l.s)]) + delta + (x['ab'][0] if x['ab'] else 0)
            self.wahrheit.append(dict(nr=x['nr'], s=float(x['s']), quer=quer, dreh=float(w), v=float(x['v']), licht=bool(x['licht'])))
            i, nr = int(x['s'] * n) % n, x['nr']; q = self.bild(self.mitte[i] + quer * self.quer[i]) + R.normal(0, (.1 if x['v'] < .03 else self.ZITTERN[nr]) * F, 2); baum = 345 < q[0] < 405 and 150 < q[1] < 215
            if R.random() < (.0012 + .012 * baum) * F * (2 if nr == 1 else 1): self.luecke[nr] = self.t + R.uniform(.1, .6)
            if R.random() < .0006 * F: self.falsch[nr] = self.t + R.uniform(.04, .25), self.b.spur[R.integers(2), R.integers(n)] + R.normal(0, 2, 2), R.uniform(.4, .8)
            if self.falsch.get(nr, (0,))[0] > self.t: z[nr] = (*self.falsch[nr][1], self.falsch[nr][2])
            elif not (self.b.unten[x['spur']][i] and not x['ab']) and self.luecke.get(nr, 0) < self.t and R.random() > self.FEHLT[nr] * F: z[nr] = (*q, float(R.uniform(.7, .99)))
        self.nr += 1; self.funde[self.nr] = z; self.funde.pop(self.nr - 200, None); b = self.leer.copy(); b[:8, :8] = [(self.nr // 200) % 200, self.nr % 200, 0]; return b

    def netz(self):
        """Ersatz für netzauge.NetzAuge: liest am Bild ab, welches es war"""
        k = self
        class Netz:
            mess = type('M', (), {'passe': staticmethod(lambda bild, p: (np.array(k.p[:7]), 1.0, .9))})()
            def erkenne(self, bild):
                a, b = int(round(float(bild[2:6, 2:6, 0].mean()))), int(round(float(bild[2:6, 2:6, 1].mean()))); return dict(k.funde.get(next((n for n in range(k.nr, k.nr - 200, -1) if (n // 200) % 200 == a and n % 200 == b), k.nr), {n: (0., 0., .02) for n in netzauge.NR}))
        return Netz()

    def schliesse(self): pass
