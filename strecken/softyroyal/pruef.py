# Wo liegen die engsten Stellen? Für jeden Entwurf die schlimmsten Punktpaare (Randstreifen passen nicht beide)
import json, sys, math
import numpy as np
import acht
from acht import piece_points, extents, evaluate, tok_len
def engstellen(seq, rot, top=4):
    res = evaluate(seq, rot)
    pts, L, _ = piece_points(seq, rot); xy = pts[:, :2]; ph = np.radians(pts[:, 2]); s = pts[:, 3]; idx = pts[:, 4].astype(int)
    nx, ny = -np.sin(ph), np.cos(ph); rext, lext = extents(seq, pts)
    dxm = xy[None, :, 0] - xy[:, None, 0]; dym = xy[None, :, 1] - xy[:, None, 1]; D = np.hypot(dxm, dym)
    ds = np.abs(s[:, None] - s[None, :]); ds = np.minimum(ds, L - ds)
    side = dxm * nx[:, None] + dym * ny[:, None]; H = np.where(side > 0, rext[:, None], lext[:, None]); need = H + H.T
    up = np.argmin(np.abs(s - res['upper_s'])); lo = np.argmin(np.abs(s - res['lower_s'])); c = (xy[up] + xy[lo]) / 2
    dc = np.hypot(xy[:, 0] - c[0], xy[:, 1] - c[1])
    ov = np.where(ds > 500, need - D, -1e9)
    out = []; used = []
    for flat in np.argsort(-ov, axis=None):
        i, j = np.unravel_index(flat, ov.shape)
        if ov[i, j] <= 0 or len(out) >= top: break
        if j < i or any(abs(s[i] - a) < 400 and abs(s[j] - b) < 400 for a, b in used): continue
        used.append((s[i], s[j]))
        out.append(dict(ueberlappung_mm=round(float(ov[i, j])), teile=(seq[idx[i]], seq[idx[j]]), abstand_bruecke_mm=(round(float(dc[i])), round(float(dc[j])))))
    return res, out
if __name__ == '__main__':
    for f in sys.argv[1:]:
        d = json.load(open(f)); seq, rot = (d[1], d[2]) if isinstance(d, list) else (d['seq'], d['rot'])
        res, out = engstellen(seq, rot)
        print(f, 'tight', round(res['tight']), 'clash', round(res['clash']))
        for o in out: print('   ', o)
