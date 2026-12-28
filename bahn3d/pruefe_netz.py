"""pruefe_netz.py NETZ.pt [TAFEL.jpg]: echte Prüfbilder aus dem Rennen von 19:43, je Bild einzeln erkannt, ohne Gedächtnis."""
import sys, json, time, numpy as np, cv2, torch; from netz import *; P = 'training/pruef2' if '--zwei' in sys.argv else 'training/pruef'; sys.argv = [a for a in sys.argv if a != '--zwei']
N = lade(sys.argv[1]); N.eval(); S = json.load(open(P + '/soll.json')); n = list(S); X = np.stack([cv2.imread(P + '/%s.png' % a) for a in n]); x = torch.from_numpy(X).permute(0, 3, 1, 2).float() / 127.5 - 1
with torch.no_grad(): E = lies(*N(x))
g = f = fern = geist = 0; D, je = [], {i: [0, 0] for i in NR}; fehler = []
for a, e in zip(n, E):
    for nr in NR:
        s = S[a][str(nr)]; X_, Y_, p = e[nr]; da = p > .35
        if s is None: geist += da; continue
        d = np.hypot(X_ - s[0], Y_ - s[1]); je[nr][1] += 1; ok = da and d < 18; je[nr][0] += ok; g += ok; fern += da and not ok; f += not da
        if ok: D.append(d)
        else: fehler.append((a, nr, 'nicht gesehen (%.2f)' % p if not da else '%d px daneben (%.2f)' % (d, p)))
m = g + f + fern; print('Netz: %d von %d richtig (%.0f %%), falscher Ort %d, nicht gesehen %d, Geister %d; Abstand im Median %.1f px' % (g, m, 100 * g / m, fern, f, geist, np.median(D) if D else -1)); print('je Auto', {k: '%d/%d' % tuple(v) for k, v in je.items()}); [print('  ', *z) for z in fehler[:24]]
if len(sys.argv) > 2:
    F_ = {1: (255, 90, 40), 2: (40, 40, 255), 5: (255, 255, 255), 6: (255, 230, 60)}; Z = []
    for b, e, a in zip(X, E, n):
        b = b.copy()
        for nr in NR:
            x_, y_, p = e[nr]
            if p > .35: cv2.circle(b, (int(x_), int(y_)), 12, F_[nr], 2)
        cv2.putText(b, a, (300, 350), 0, .5, (0, 255, 0), 1); Z.append(b)
    cv2.imwrite(sys.argv[2], np.vstack([np.hstack(Z[i:i + 6]) for i in range(0, len(Z) // 6 * 6, 6)]))
