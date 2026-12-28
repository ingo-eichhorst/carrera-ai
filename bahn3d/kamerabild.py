"""Macht aus dem linearen Bild ein iPhone-Bild: Belichtungsautomatik, Weißabgleich, Tonkurve, Rauschen."""
import json, os, numpy as np, cv2
H = os.path.dirname(os.path.abspath(__file__)); K = json.load(open(os.path.join(H, 'vorlage/licht-1938.json'))); LUM = np.float32([.0722, .7152, .2126]); FARBE = np.float32(K['farbe']); KX, KY = np.array(K['kurve_x']), np.array(K['kurve_y'])
NORMAL = K.get('normal')                                               # mittlere Helligkeit (log2) der Abendszene, darauf regelt das iPhone hin
mittel = lambda M: float(np.mean(np.log2(np.maximum(M @ LUM, 1e-5))))
def zeige(M, automatik=.85, weiss=1., rauschen=1., R=None, belichtung=0.):
    """automatik: 0 feste Belichtung, 1 regelt ganz nach; weiss: 1 gleicht die Farbe des Lichts ganz aus"""
    M = M * FARBE; b = belichtung + ((NORMAL - mittel(M)) * automatik if NORMAL is not None else 0.); M = M * 2. ** b
    if weiss < 1 or NORMAL is not None: g = np.exp(np.mean(np.log(np.maximum(M, 1e-5)), (0, 1))); z = np.float32(K.get('grau', g)); f = (z / g) / np.mean(z / g); M = M * f ** (.6 * weiss)
    l = np.maximum(M @ LUM, 1e-5); v = np.clip(M * (np.exp2(np.interp(np.log2(l), KX, KY)) / l)[..., None], 0, 1); v = np.where(v <= .0031308, 12.92 * v, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055) * 255; v = v + .55 * (v - cv2.GaussianBlur(v.astype(np.float32), (0, 0), 1.1))      # das iPhone schärft nach
    if rauschen: R = R or np.random.default_rng(); s = rauschen * (1.3 + .55 * max(0., b)); n = R.normal(0, 1, v.shape).astype(np.float32); v = v + s * (.75 * cv2.GaussianBlur(n, (0, 0), .7) * 1.9 + .25 * n)
    return np.clip(v, 0, 255).astype(np.uint8)
