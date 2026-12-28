# Nachbau des Softy-Plans aus dem Bild softyroyal-20261219-1821.png (nachbau1912_vorlage.png) als .sbp.json.
# Aufruf: python nachbau1912.py ZIEL.sbp.json [Planname] [Vorschaubild.png]
# Die Strecke schließt nicht exakt: zwischen 1/4-Gerade und Boxengasse bleiben wie im Original 4,4 mm (3,1 mm Versatz, 3,1 mm Überlappung).
import sys, os, json, math, base64, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
from bahn import build, SYS
import acht
acht.U['WD'] = 24   # Doppelweiche, 2 x 34,5 cm
SEQ = ['PIT', 'K1+', 'K130+', 'S3', 'WD', 'K1+', 'K1+', 'S', 'S', 'S',
       'K1-', 'K1-', 'K1-', 'K1-', 'K130-', 'S', 'K1+', 'K130+', 'K1-', 'K1-', 'K1-', 'K130-',
       'K2-', 'S', 'K2+', 'S3', 'K1+', 'K1+', 'K1+', 'S4']
from export_box import KAT, R

DW1, DW2 = '114086b8-5cc0-431f-b965-f5c4b560e922', '3ace141b-8a0e-4b6a-a6e8-e0126d80904f'   # Doppelweiche 30347 1/2, 2/2
CU = '6e7e4f2a-a8c6-40ed-b70c-a5441b257fc0'
CAP_PLUS, CAP_MINUS = 'b3fdc4cb-cef4-4b36-bbda-82875d6ee69d', '3c887064-3041-4759-9205-39bf6ff34827'  # Endstück Kurvenaußenrand 20598
for g, n in ((DW1, 'Doppelweiche 1/2'), (DW2, 'Doppelweiche 2/2')):
    KAT[g] = {'names': {'de': n}, 'partNumber': '30347', 'center': {'x': 0, 'y': 0, 'angle': 0},
              'attachPoints': [{'x': 0, 'y': -148.5, 'angle': 0, 'partId': '572355ed-e23f-4ab4-949b-ba507dab1da9', 'autoConnect': True},
                               {'x': 0, 'y': 148.5, 'angle': 180, 'partId': '572355ed-e23f-4ab4-949b-ba507dab1da9', 'autoConnect': True}]}
KAT[CAP_PLUS] = {'names': {'de': 'Endstück Kurvenaußenrand'}, 'partNumber': '20598', 'attachPoints': []}
KAT[CAP_MINUS] = {'names': {'de': 'Endstück Kurvenaußenrand'}, 'partNumber': '20598', 'attachPoints': []}

# Randstreifen wie im Bild: Teilindex in SEQ -> Seite (L = links, R = rechts der Fahrtrichtung)
RAND = {0: 'L', 1: 'L', 2: 'L', 3: 'L', 4: 'L', 5: 'L', 6: 'L', 7: 'L',
        10: 'R', 11: 'R', 12: 'R', 13: 'R', 14: 'R', 26: 'L', 27: 'L', 28: 'L', 29: 'L'}

bseq = ['WL' if t == 'WD' else t for t in SEQ]
items, line, end = build(bseq, 0.0, 0.0, 180.0)
print('Schlussfehler (mm):', round(end[0], 2), round(end[1], 2), 'Winkel', round(end[2] % 360, 6))

# Lagen am Teilanfang, Teilmitte
pts, L, _ = acht.piece_points(SEQ, 0)
starts = np.cumsum([0.0] + [acht.tok_len(t) for t in SEQ])
def pose_at(sv):
    i = int(np.argmin(np.abs(pts[:, 3] - sv)))
    return pts[i, 0], pts[i, 1], pts[i, 2]
def pose_start(k):  # exakt aus build nachrechnen
    _, _, e = build(bseq[:k], 0.0, 0.0, 180.0) if k else (None, None, (0.0, 0.0, 180.0))
    return e

# Teile mit Index und Gruppe
out = []; j = 0
for k, t in enumerate(SEQ):
    n = 6 if t == 'PIT' else (2 if t == 'WD' else 1)
    x, y, phi = pose_start(k)
    grp = None
    if t == 'PIT':
        rho = phi + 180; ex, ey = R(rho, 517.5, 99); grp = (x - ex, y - ey, rho)
    for (g, px, py, r, tok) in items[j:j + n]:
        if t == 'WD': g = {'90d9246f-5810-40b8-931c-cefc64ea5e52': DW1, 'b0bb4b7f-8ead-4c0f-9f95-13d023b8de78': DW2}[g]
        if t == 'PIT' and g == '54affb79-55c4-4b44-9212-6065b266d74f': g = CU   # Control Unit statt Gerade in der Boxengasse
        out.append((g, px, py, r, k, grp))
    j += n
assert j == len(items)

# Randstreifen an den autoConnect-Punkten, nur die Seiten aus RAND
borders = []
for (g, px, py, r, k, grp) in out:
    if k not in RAND: continue
    mx, my, mh = pose_at(starts[k] + acht.tok_len(SEQ[k]) / 2)
    nx, ny = -math.sin(math.radians(mh)), math.cos(math.radians(mh))
    for ap in KAT[g]['attachPoints']:
        if not ap.get('autoConnect'): continue
        bc = KAT[ap['partId']]['center']
        ax, ay = R(r, ap['x'], ap['y']); cx, cy = R(r + ap['angle'], bc['x'], bc['y'])
        if grp is not None:
            lx, ly = R(-grp[2], px + ax - grp[0], py + ay - grp[1])
            if 0 < ly < 198 or (-99 < ly < 0 and abs(lx) < 172.5): continue
        side = 'R' if ((px + ax - mx) * nx + (py + ay - my) * ny) > 0 else 'L'
        if side != RAND[k]: continue
        borders.append((ap['partId'], px + ax - cx, py + ay - cy, r + ap['angle'], k))

# Endstücke: (Fuge vor Teil k, Seite, Richtung des Endstücks: +1 nach vorn, -1 nach hinten)
caps = []
for (k, side, d) in ((8, 'L', +1), (10, 'R', -1), (15, 'R', +1)):
    x, y, phi = pose_start(k)
    nx, ny = -math.sin(math.radians(phi)), math.cos(math.radians(phi))
    sg = 1 if side == 'R' else -1
    ox, oy = x + sg * nx * 99, y + sg * ny * 99           # Ecke an der Fahrbahnkante
    # Endstück-Rahmen: +y zeigt zur Fahrbahn; CAP_PLUS reicht nach +x, CAP_MINUS nach -x
    if side == 'L': rot = phi; guid = CAP_PLUS if d > 0 else CAP_MINUS
    else: rot = phi + 180; guid = CAP_MINUS if d > 0 else CAP_PLUS
    caps.append((guid, ox, oy, rot, k))

# Boden wie im Bild gemessen (Weltkoordinaten in mm, Ursprung = Boxengasse Ostende, Fahrbahnmitte)
FLOOR = [(-1538.3, -1618.0), (663.2, -1607.3), (678.6, 193.6), (-1540.0, 179.6)]
TX, TY = 8000 - FLOOR[0][0], 8000 - FLOOR[0][1]
norm = lambda r: ((r + 180) % 360) - 180
# Zeichenreihenfolge wie im Bild (der Planer zeichnet in Dateireihenfolge): Rand der unteren rechten Schleife (26-29)
# liegt unter Bahn und Rand der oberen rechten Schleife, deren Rand über der 1/3-Geraden (25); Steilstück (15) über der Diagonale (9)
P = lambda g, px, py, r: {'guid': g, 'position': {'x': round(px + TX, 6), 'y': round(py + TY, 6)}, 'rotation': norm(r)}
its = [P(g, px, py, r) for (g, px, py, r, k) in borders if k >= 26]
its += [P(g, px, py, r) for (g, px, py, r, k, grp) in out]
its += [P(g, px, py, r) for (g, px, py, r, k) in borders + caps if k < 26]
floor = [{'x': round(x + TX, 1), 'y': round(y + TY, 1)} for (x, y) in FLOOR]

# Ausdehnung grob über Mittellinie +-198 (CU-Kasten 248)
xs = pts[:, 0]; ys = pts[:, 1]
size = {'width': round(xs.max() - xs.min() + 2 * 198), 'height': round(ys.max() - ys.min() + 198 + 248)}
bild = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'nachbau1912_vorlage.png')
b = io.BytesIO()
if os.path.exists(bild):
    im = Image.open(bild).convert('RGB'); im.thumbnail((320, 240)); im.save(b, 'PNG')
name = sys.argv[2] if len(sys.argv) > 2 else 'Acht mit Doppelweiche (Plan 19.12.)'
plan = {'file': 'sbp', 'version': 1, 'name': name, 'items': its, 'floor': floor, 'systems': SYS, 'size': size,
        **({'preview': base64.b64encode(b.getvalue()).decode()} if b.getvalue() else {}), 'last-change': '20.12.2026 18:00 Uhr'}
json.dump(plan, open(sys.argv[1], 'w'))
cnt = {}
for it in its:
    p = KAT[it['guid']]; key = (p['names'].get('de'), p.get('partNumber')); cnt[key] = cnt.get(key, 0) + 1
print(len(its), 'Teile, Spurlänge je', round(L / 1000, 2), 'm')
for (n, pn), c in sorted(cnt.items(), key=lambda kv: str(kv[0])): print(f'  {c:3d} x {n} ({pn})')
