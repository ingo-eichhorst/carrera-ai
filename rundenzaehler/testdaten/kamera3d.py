"""Kamerabilder für bahnsim.py aus der 3D-Szene (../../bahn3d) statt aus dem Nachtfoto. Gleiche Schnittstelle wie bahnsim.Kamera.
Blender läuft in seiner eigenen Umgebung als zweites Programm (bahn3d/bilddienst.py), etwa 0,3 bis 0,5 s je Bild."""
import os, json, subprocess, math, numpy as np
import plan
DREID = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'bahn3d')

def beine():
    """Jemand kommt von links, greift auf die Bahn und geht wieder: 12 Bilder je Sekunde"""
    for i in range(34):
        u = min(1, i / 8) if i < 24 else max(0, 1 - (i - 24) / 9); x = -1.9 + 1.25 * u; arm = [['arm', x + .55, .25, .3, .04]] if 9 < i < 23 else []
        yield [[0, x, .55 + .03 * math.sin(i), .2, 0.], [1, x - .35, .95, -.2, .05 * abs(math.sin(i / 2))]] + arm

class Kamera:
    def __init__(self, daten, licht='abend', saat=0, wechselweg=None):
        p = json.load(open(os.path.join(DREID, 'vorlage', 'gemessen.json')))['p']; self.l = plan.Lage(daten, p[:7]); self.wechselweg, self.beine, self.wahrheit = wechselweg, list(beine()), None
        self.dienst = subprocess.Popen([os.path.join(DREID, '.venv/bin/python'), 'bilddienst.py', licht, str(saat)], cwd=DREID, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if self._lies(8) != b'fertig..': raise RuntimeError('3D-Szene startet nicht: bahn3d/bilddienst.py einzeln aufrufen')

    def _lies(self, n):
        b = b''
        while len(b) < n:
            x = self.dienst.stdout.read(n - len(b))
            if not x: raise RuntimeError('3D-Szene hat aufgehört')
            b += x
        return b

    def nimm(self, autos, bein=None):
        z = []
        for x in autos:
            delta, w = self.wechselweg(x['s'], x['spur'], x.get('weiche'), self.l.laenge); quer = float(self.l.spuren[x['spur'], int(x['s'] * len(self.l.s)) % len(self.l.s)]) + delta
            if x['ab']: quer, w = quer + x['ab'][0], x['ab'][1]
            z.append(dict(nr=x['nr'], s=round(float(x['s']), 6), quer=round(quer, 4), dreh=round(float(w), 4), v=round(float(x['v']), 2), licht=bool(x['licht'])))
        self.wahrheit = z; self.dienst.stdin.write((json.dumps(dict(autos=z, mensch=bein)) + '\n').encode()); self.dienst.stdin.flush(); return np.frombuffer(self._lies(480 * 360 * 3), np.uint8).reshape(360, 480, 3).copy()

    def schliesse(self): self.dienst.stdin.close(); self.dienst.wait(20)


class Kamera2(Kamera):
    """Für spielsim.py: beliebige Besetzung, wer = [(Nummer, Aussehen 1, 2, 5, 6 oder 'x')], und bis zu zwei Leute im Bild"""
    def __init__(self, daten, licht, saat, wer):
        import bahnsim
        p = json.load(open(os.path.join(DREID, 'vorlage', 'gemessen.json')))['p']; self.l = plan.Lage(daten, p[:7]); self.wechselweg = bahnsim.wechselweg
        self.dienst = subprocess.Popen([os.path.join(DREID, '.venv/bin/python'), 'bilddienst2.py', licht, str(saat), json.dumps(wer)], cwd=DREID, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if self._lies(8) != b'fertig..': raise RuntimeError('3D-Szene startet nicht: bahn3d/bilddienst2.py einzeln aufrufen')

    def lage(self, x):
        """(Punkt der Strecke, wirkliche Querlage, Drehung)"""
        n = len(self.l.s); i = int(x['s'] * n) % n; delta, w = self.wechselweg(x['s'], x['spur'], x.get('weiche'), self.l.laenge) if x['spur'] < 2 else (0., 0.)
        return i, float(self.l.spuren[x['spur'], i]) + delta + (x['ab'][0] if x['ab'] else 0), w + (x['ab'][1] if x['ab'] else 0)

    def nimm(self, autos, leute=()):
        z = []
        for x in autos: _, quer, w = self.lage(x); z.append(dict(nr=x['nr'], s=round(float(x['s']), 6), quer=round(quer, 4), dreh=round(float(w), 4), v=round(float(x['v']), 2), licht=bool(x['licht'])))
        self.dienst.stdin.write((json.dumps(dict(autos=z, leute=[p.beine() for p in list(leute)[:2]])) + '\n').encode()); self.dienst.stdin.flush(); return np.frombuffer(self._lies(480 * 360 * 3), np.uint8).reshape(360, 480, 3).copy()
