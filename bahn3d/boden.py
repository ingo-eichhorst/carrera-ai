"""Bodentextur: echtes Laminat aus dem Foto; wo etwas darauf liegt, aus sauberen Stücken derselben Diele ergänzt (Maserung läuft in z-Richtung)."""
import cv2, numpy as np, os
H = os.path.dirname(os.path.abspath(__file__)); b = cv2.imread(H + '/vorlage/boden-entzerrt.png').astype(np.float32); h = cv2.cvtColor(b.astype(np.uint8), cv2.COLOR_BGR2HSV).astype(int)
holz = ((h[..., 0] > 7) & (h[..., 0] < 21) & (h[..., 1] > 55) & (h[..., 1] < 165) & (h[..., 2] > 85) & (h[..., 2] < 225)).astype(np.uint8)
holz = cv2.morphologyEx(cv2.morphologyEx(holz, cv2.MORPH_CLOSE, np.ones((5, 5))), cv2.MORPH_OPEN, np.ones((23, 23))); holz[1000:] *= (np.arange(b.shape[1]) < 1000)[None]; holz = cv2.erode(holz, np.ones((13, 13)))
holz[:75] = 0; holz[:, :80] = 0; holz[:, 1010:] = 0                      # Fußleisten, Baum
w = holz.astype(np.float32)[..., None]; bl = lambda x: cv2.GaussianBlur(x, (0, 0), 45); licht = bl(b * w) / (bl(w)[..., None] + 1e-3) if bl(w).ndim == 2 else bl(b * w) / (bl(w) + 1e-3)
ton = np.median(b[holz > 0], 0); eben = np.clip(b / np.maximum(licht, 40) * ton, 0, 255)             # Lichtverlauf heraus: übrig bleibt das Holz
S, Z = b.shape[1], b.shape[0]; aus, da = eben * w, holz.astype(bool).copy(); R = np.random.default_rng(1)
stuecke = [(x, y) for y in range(0, Z - 120, 20) for x in range(0, S - 60, 20) if holz[y:y + 120, x:x + 60].all()]; print(len(stuecke), 'saubere Stücke von 12 × 24 cm')
fuell = np.zeros_like(b); gew = np.zeros(b.shape[:2], np.float32); fen = np.outer(np.hanning(122)[1:-1], np.hanning(62)[1:-1]).astype(np.float32) + 1e-3
for y in range(-60, Z, 60):
    for x in range(-30, S, 30):
        sx, sy = stuecke[R.integers(len(stuecke))]; t = eben[sy:sy + 120, sx:sx + 60][::R.choice((-1, 1)), ::R.choice((-1, 1))]; y0, x0, y1, x1 = max(0, y), max(0, x), min(Z, y + 120), min(S, x + 60); a = np.s_[y0 - y:y1 - y, x0 - x:x1 - x]
        fuell[y0:y1, x0:x1] += t[a] * fen[a][..., None]; gew[y0:y1, x0:x1] += fen[a]
fuell /= gew[..., None]; fuell = ton + (fuell - ton) * 1.5
for k, x in enumerate(range(28, S, 96)):                                # Fugen alle 19 cm
    fuell[:, x:x + 1] *= .55; [fuell.__setitem__(np.s_[y:y + 1, x:x + 96], fuell[y:y + 1, x:x + 96] * .55) for y in range((k * 233) % 640, Z, 640)]
a = cv2.GaussianBlur(holz.astype(np.float32), (0, 0), 4)[..., None]; cv2.imwrite(H + '/texturen/boden.png', np.clip(eben * a + fuell * (1 - a), 0, 255).astype(np.uint8))
