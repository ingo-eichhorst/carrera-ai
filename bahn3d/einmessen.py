"""Gleicht Kamera (Lage, Brennweite, Linsenfehler) und wirkliche Lage der Bahn am Foto ab. Ergebnis: vorlage/gemessen.json"""
import json, sys, os, numpy as np, cv2
from scipy.optimize import least_squares
from scipy.ndimage import gaussian_filter1d
H = os.path.dirname(os.path.abspath(__file__)); R_ = os.path.join(H, '..', 'rundenzaehler'); OBEN = .018
d = json.load(open(os.path.join(R_, 'strecke.json'))); foto = cv2.imread(os.path.join(H, 'vorlage/echt-2026-12-27-1938.png')); grau = cv2.GaussianBlur(cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), .7)
m0, q = np.array(d['mitte']) + (0, OBEN, 0), np.array(d['quer']); n = len(m0); p0 = np.array(json.load(open(os.path.join(H, 'vorlage/kamera-1938.json')))['p'])
def pro(p, X):
    K = np.array([[p[0], 0, 480], [0, p[0], 360], [0, 0, 1.]]); return cv2.projectPoints(np.asarray(X, float).reshape(-1, 1, 3), p[1:4], p[4:7], K, np.array([p[7], p[8], 0, 0]))[0].reshape(-1, 2)
off = np.arange(-.13, .1301, .001); o = off[None]
muster = np.zeros(len(off))                                            # Querschnitt der Fahrbahn: je Spur zwei helle Schienen neben dem dunklen Schlitz, Mittelstrich
for c in (-.05, .05):
    for r in (-.0065, .0065): muster += np.exp(-.5 * ((off - c - r) / .0022) ** 2)
    muster -= .7 * np.exp(-.5 * ((off - c) / .0025) ** 2)
muster += .8 * np.exp(-.5 * (off / .003) ** 2)
sch = np.arange(-60, 61)                                               # mögliche Verschiebung in mm
def messen(p, m):
    """Seitliche Abweichung je Streckenpunkt in m, Güte je Punkt"""
    X = m[None] + off[:, None, None] * q[None]; xy = pro(p, X).astype(np.float32).reshape(len(off), n, 2); b = cv2.remap(grau, xy[..., 0], xy[..., 1], cv2.INTER_LINEAR, borderValue=0)
    b = b - gaussian_filter1d(b, 12, axis=0); b = np.clip(b, -25, 45); b = gaussian_filter1d(b, 2.0, axis=1, mode='wrap')
    K = np.stack([np.roll(muster, k) for k in sch]); K = K - K.mean(1, keepdims=True); S = K @ b / (np.linalg.norm(b, axis=0) + 40) / np.linalg.norm(K, axis=1)[:, None]
    # glatter Weg durch die Güte (dynamische Programmierung, ringförmig zweimal herum)
    C, w = -np.concatenate([S, S], 1), 3; D = C[:, 0].copy(); Z = np.zeros(C.shape, int)
    for j in range(1, C.shape[1]):
        A = np.stack([np.where((np.arange(len(sch)) + a >= 0) & (np.arange(len(sch)) + a < len(sch)), D[np.clip(np.arange(len(sch)) + a, 0, len(sch) - 1)], 9e9) + .05 * abs(a) for a in range(-w, w + 1)]); i = A.argmin(0); Z[:, j] = np.clip(np.arange(len(sch)) + i - w, 0, len(sch) - 1); D = A.min(0) + C[:, j]
    e = int(D.argmin()); weg = [e]
    for j in range(C.shape[1] - 1, 0, -1): e = Z[e, j]; weg.append(e)
    weg = np.array(weg[::-1]); weg = np.r_[weg[n:n + n // 2], weg[n // 2:n]]; return sch[weg] / 1000., S[weg, np.arange(n)]
p, delta = np.r_[p0, 0., 0.], np.zeros(n)
v, g = messen(p, m0); gut = g > .25; print('vorher: Abweichung Median %.1f mm, 90 %% unter %.1f mm, sichtbar %.0f %%' % (1000 * np.median(abs(v[gut])), 1000 * np.percentile(abs(v[gut]), 90), 100 * gut.mean()))
for runde in range(6):
    v, g = messen(p, m0); gut = g > .25; ziel = m0[gut] + v[gut, None] * q[gut]; ist = pro(p, ziel)      # hier liegt die Mittellinie im Bild
    f = lambda x: np.r_[(pro(x, m0[gut]) - ist).ravel() * np.repeat(np.minimum(1, g[gut] / .6), 2), (x[7:] / .05)]
    p = least_squares(f, p, loss='soft_l1', f_scale=1.5, x_scale=np.r_[50, .01, .01, .01, .01, .01, .01, .02, .02]).x
v, g = messen(p, m0); gut = g > .25; print('Kamera angepasst: Median %.1f mm, 90 %% unter %.1f mm' % (1000 * np.median(abs(v[gut])), 1000 * np.percentile(abs(v[gut]), 90)), 'Brennweite %.1f, Linse %.4f %.4f' % (p[0], p[7], p[8]))
w = np.where(gut, g, 1e-3); gl = lambda x: gaussian_filter1d(x, 9, mode='wrap'); delta = gl(v * w) / gl(w); m = m0 + delta[:, None] * q
v2, g2 = messen(p, m); gut = g2 > .25; print('Bahn wie gebaut: Rest Median %.1f mm, 90 %% unter %.1f mm; größte Abweichung vom Plan %.0f mm' % (1000 * np.median(abs(v2[gut])), 1000 * np.percentile(abs(v2[gut]), 90), 1000 * abs(delta).max()))
R = cv2.Rodrigues(p[1:4])[0]; print('Kamera steht bei', np.round(-R.T @ p[4:7], 3))
json.dump(dict(p=p.tolist(), delta=delta.tolist()), open(os.path.join(H, 'vorlage/gemessen.json'), 'w'))
X = m[None] + np.arange(-.26, .2601, .002)[:, None, None] * q[None]; xy = pro(p, X).astype(np.float32).reshape(-1, n, 2); cv2.imwrite(os.path.join(H, 'vorlage/bahn-abgewickelt.png'), cv2.remap(foto, xy[..., 0], xy[..., 1], cv2.INTER_LANCZOS4))
