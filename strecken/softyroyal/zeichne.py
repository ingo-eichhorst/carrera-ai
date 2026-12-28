import json, math, sys
from PIL import Image, ImageDraw
import acht
from acht import piece_points, evaluate, extents
import numpy as np

def merge(seq):
    out = []
    for t in seq:
        if out and t.startswith('K130') and out[-1] == t: out[-1] = 'K1' + t[-1]
        else: out.append(t)
    return out

def render(seq, rot, fn, title='', table=None, S=0.3):
    table = table or acht.TABLE
    pts, L, end = piece_points(seq, rot); res = evaluate(seq, rot, table)
    xy = pts[:, :2]; ph = np.radians(pts[:, 2]); idx = pts[:, 4].astype(int)
    nx, ny = -np.sin(ph), np.cos(ph)
    toks = [seq[i] for i in idx]
    rext, lext = extents(seq, pts)
    ex = np.concatenate([xy[:, 0] + nx * rext, xy[:, 0] - nx * lext]); ey = np.concatenate([xy[:, 1] + ny * rext, xy[:, 1] - ny * lext])
    cx, cy = (ex.max() + ex.min()) / 2, (ey.max() + ey.min()) / 2
    pad = 60; W, H = int(2500 * S) + 2 * pad, int(2100 * S) + 2 * pad
    img = Image.new('RGB', (W, H), (245, 245, 240)); d = ImageDraw.Draw(img)
    def P(x, y): return (W / 2 + (x - cx) * S, H / 2 + (y - cy) * S)
    tx0, ty0 = P(cx - table[0] / 2, cy - table[1] / 2); tx1, ty1 = P(cx + table[0] / 2, cy + table[1] / 2)
    d.rectangle([tx0, ty0, tx1, ty1], fill=(222, 205, 175), outline=(120, 90, 60), width=2)
    bx0, by0 = P(ex.min(), ey.min()); bx1, by1 = P(ex.max(), ey.max())
    d.rectangle([bx0, by0, bx1, by1], outline=(200, 0, 0), width=1)
    hu = res.get('upper_s', -1)
    order = np.argsort([-abs(((p[3] - hu) + L / 2) % L - L / 2) for p in pts]) if hu >= 0 else range(len(pts))
    lw = max(2, int(30 * S))
    col = {'WL': (210, 120, 20), 'WR': (210, 120, 20), 'CU': (30, 110, 220), 'PIT': (60, 60, 60), 'S4': (40, 150, 40), 'S3': (40, 150, 40)}
    for k in order:
        x, y = xy[k]; t = toks[k]
        def seg(a, b, c):
            d.line([P(x + nx[k] * a, y + ny[k] * a), P(x + nx[k] * b, y + ny[k] * b)], fill=c, width=lw)
        seg(-lext[k], rext[k], (236, 236, 236) if t != 'CU' or rext[k] < 200 else (236, 236, 236))
        if t == 'CU':   # eingebauter Seitenstreifen, in der Mitte der Kasten
            seg(99, 214, (170, 185, 215))
            if rext[k] > 240: seg(214, 248, (30, 110, 220))
        if t == 'PIT' and rext[k] > 200: seg(99, rext[k] - 99, (110, 140, 190))
        seg(-99, 99, col.get(t, (70, 70, 70)))
    for k in range(0, len(pts), 3):
        X, Y = P(*xy[k]); d.point((X, Y), fill=(255, 255, 255))
    X, Y = P(*xy[0]); d.ellipse([X - 5, Y - 5, X + 5, Y + 5], fill=(255, 0, 0))
    # Fahrtrichtung
    k = 6; X0, Y0 = P(*xy[0]); X1, Y1 = P(*xy[k]); d.line([X0, Y0, X1, Y1], fill=(255, 0, 0), width=3)
    d.text((8, 6), title, fill=(0, 0, 0))
    ox, oy = res.get('overhang', (0, 0))
    d.text((8, 20), f"L={L/1000:.2f} m  mit Rand {res['w']/10:.0f}x{res['h']/10:.0f} cm  Ueberstand je Seite {ox/10:.1f}/{oy/10:.1f} cm  "
                    f"Kreuzung {res.get('angle',0):.0f} Grad  eng {res.get('tight',0):.0f} mm  hart {res.get('clash',0):.0f} mm", fill=(0, 0, 0))
    img.save(fn)

if __name__ == '__main__':
    files = sys.argv[1:]
    k = 0
    for f in files:
        for sc, seq, rot, res in json.load(open(f))[:4]:
            seq = merge(seq); k += 1
            render(seq, rot, f'k{k}.png', f'k{k} {f} score {sc:.0f}')
            print(f'k{k}', ' '.join(seq))
