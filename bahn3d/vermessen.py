"""Holt aus dem Foto, was im Streckenplan fehlt: Randstreifen je Seite, Wände, entzerrte Texturen von Bahn und Boden."""
import json, sys, os, numpy as np, cv2
H = os.path.dirname(os.path.abspath(__file__)); R_ = os.path.join(H, '..', 'rundenzaehler'); sys.path.insert(0, R_)
import plan
OBEN = .018                                                            # Fahrbahn liegt 18 mm über dem Boden
d = json.load(open(os.path.join(R_, 'strecke.json'))); p = np.array(json.load(open(os.path.join(H, 'vorlage/kamera-1938.json')))['p']); foto = cv2.imread(os.path.join(H, 'vorlage/echt-2026-12-27-1938.png'))
m, q = np.array(d['mitte']) + (0, OBEN, 0), np.array(d['quer']); n = len(m); pro = lambda X: plan.projiziere(p, np.asarray(X, float), 960).astype(np.float32)
hole = lambda X, f=foto: cv2.remap(f, *[pro(X.reshape(-1, 3))[:, i].reshape(X.shape[:2]) for i in (0, 1)], cv2.INTER_LINEAR, borderValue=(255, 0, 255))
# Bahn abgewickelt: Zeile = quer (2 mm), Spalte = längs (8 mm)
off = np.arange(-.26, .2601, .002); X = m[None] + off[:, None, None] * q[None]; band = hole(X); cv2.imwrite(os.path.join(H, 'vorlage/bahn-abgewickelt.png'), band)
# Randstreifen: gelb neben der Fahrbahn
hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV); gelb = (abs(hsv[..., 0].astype(int) - 27) < 9) & (hsv[..., 1] > 110) & (hsv[..., 2] > 110); rand = {}
for name, von, bis in (('minus', -.150, -.105), ('plus', .105, .150)):
    z = (off >= von) & (off <= bis); g = gelb[z].mean(0); g = np.convolve(np.r_[g[-8:], g, g[:8]], np.ones(17) / 17, 'valid'); r = g > .16; rand[name] = r
    k = np.flatnonzero(np.diff(np.r_[0, r.astype(int), 0])); print(name, [(round(d['s'][a], 2), round(d['s'][min(b, n - 1)], 2)) for a, b in zip(k[::2], k[1::2]) if (b - a) > 6])
json.dump({k: v.astype(int).tolist() for k, v in rand.items()}, open(os.path.join(H, 'vorlage/rand.json'), 'w'))
# Boden entzerrt, 4 mm je Bildpunkt
xs, zs = np.arange(-1.3, 1.5, .004), np.arange(-1.05, 1.35, .004); G = np.stack([*np.meshgrid(xs, zs)], -1); B = np.dstack([G[..., 0], np.zeros(G.shape[:2]), G[..., 1]]); cv2.imwrite(os.path.join(H, 'vorlage/boden-entzerrt.png'), hole(B))
z = np.load(os.path.join(R_, 'testdaten/sim-nacht.npz')); a = z['art'] == 2; X, N = z['raum'][a], z['flaeche'][a]
u = np.round(N, 2); w, c = np.unique(u, axis=0, return_counts=True)
for v, k in sorted(zip(map(tuple, w), c), key=lambda t: -t[1])[:5]: s = (u == v).all(1); print('Wand Normale', v, k, 'Abstand', float(np.median(X[s] @ np.array(v))))
