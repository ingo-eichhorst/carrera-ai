"""Gleicht Kamera (Lage, Brennweite, Linsenfehler) und wirkliche Lage der Bahn am Foto ab. Fassung zum Einbinden: passe(bild, p0)"""
import json, sys, os, numpy as np, cv2
from scipy.optimize import least_squares
from scipy.ndimage import gaussian_filter1d
H = os.path.dirname(os.path.abspath(__file__)); R_ = os.path.join(H, '..', 'rundenzaehler'); OBEN = .018
d = json.load(open(os.path.join(R_, 'strecke.json')))
m0, q = np.array(d['mitte']) + (0, OBEN, 0), np.array(d['quer']); n = len(m0); _g = json.load(open(os.path.join(H, 'vorlage/gemessen.json'))); LINSE = _g['p'][7:]; mb = m0 + np.array(_g['delta'])[:, None] * q; grau = None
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
def passe(bild, p0, runden=4):
    global grau
    b = cv2.resize(bild, (960, 720), interpolation=cv2.INTER_CUBIC) if bild.shape[1] != 960 else bild; grau = cv2.GaussianBlur(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), .7); p = np.array(p0[:7], float); voll = lambda x: np.r_[x, LINSE]
    for _ in range(runden):
        v, g = messen(voll(p), mb); gut = g > .25; ist = pro(voll(p), mb[gut] + v[gut, None] * q[gut]); f = lambda x: (pro(voll(x), mb[gut]) - ist).ravel() * np.repeat(np.minimum(1, g[gut] / .6), 2); p = least_squares(f, p, loss='soft_l1', f_scale=1.5, x_scale=np.r_[50, .01, .01, .01, .01, .01, .01]).x
    v, g = messen(voll(p), mb); gut = g > .25; return voll(p), 1000 * float(np.median(abs(v[gut])))
