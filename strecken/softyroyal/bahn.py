# Carrera-Evolution/Digital-Strecken für den Softy-Bahnplaner berechnen (Format "sbp").
# Strecke = Hälfte H (dreht genau +180°) + um 180° gedrehte Kopie: schließt immer exakt.
import math, json, sys
from PIL import Image, ImageDraw

G = {  # Teile-IDs aus dem Katalog des Planers
    'S': '4187668d-ee71-440a-9bb2-6e400e017416', 'S3': '2d86d309-db83-4b6d-ab38-70bdb245a332',
    'S4': '13cc008b-a72f-457d-b9cb-a7fee76c2b1e', 'K130': 'e8ef2ee8-0e6b-4c09-93ef-81c3720daa97',
    'K1': 'cc253612-a0cb-4b17-b940-18460c337acb', 'K2': '14ad43ad-002c-4499-b5c4-56076614499d',
    'K3': '21e4eb5b-c300-445b-b25f-7d57bd7465f3', 'K4': 'c8ab5e58-e87f-4fb9-a71e-45687f44596e',
    'WL1': '90d9246f-5810-40b8-931c-cefc64ea5e52', 'WL2': 'b0bb4b7f-8ead-4c0f-9f95-13d023b8de78',
    'WR1': 'ec739659-be97-4a2e-b88b-e424d611a204', 'WR2': 'ea0e0253-433c-42a7-bf49-cb2016129d4e',
    'PV': '5030736a-881d-45cc-b549-c765d5d66f10', 'PE': 'd33c5415-691d-4941-9f6c-2dc1095279d6',
    'PA': '3c1bd7b4-8587-4ac6-959d-e281c144718c', 'S0': '54affb79-55c4-4b44-9212-6065b266d74f',
    'CU': '6e7e4f2a-a8c6-40ed-b70c-a5441b257fc0',
}
SYS = [{'guid': '4af99ff1-11cd-4969-bb2d-d6ddb5f1c8aa', 'names': {'de': 'Carrera Evolution'}},
       {'guid': '17958795-f05e-4791-8614-50c67d1ed4e2', 'names': {'de': 'Carrera Digital'}}]
LEN = {'S': 345, 'S3': 115, 'S4': 86.25, 'CU': 345}
CUR = {'K1': (297, 60), 'K130': (297, 30), 'K2': (495, 30), 'K3': (693, 30), 'K4': (891, 15)}
NAME = {'S': 'Gerade', 'S3': '1/3', 'S4': '1/4', 'CU': 'Control Unit', 'K1': 'K1/60', 'K130': 'K1/30',
        'K2': 'K2/30', 'K3': 'K3/30', 'K4': 'K4/15', 'WL': 'Weiche links', 'WR': 'Weiche rechts', 'PIT': 'Boxengasse'}

def rot(r, x, y):
    c, s = math.cos(math.radians(r)), math.sin(math.radians(r))
    return x * c - y * s, x * s + y * c

def build(seq, x=0.0, y=0.0, phi=180.0):
    """seq: Liste von Kürzeln; Kurven mit '+' (rechts, im Uhrzeigersinn) oder '-' (links), z.B. 'K2+'.
    Liefert Teile (für den Planer), Mittellinie (Punkte mit Richtung) und Endlage."""
    items, line = [], []
    for tok in seq:
        if tok in LEN or tok in ('WL', 'WR', 'PIT'):
            L = {'WL': 690, 'WR': 690, 'PIT': 1035}.get(tok, LEN.get(tok))
            dx, dy = math.cos(math.radians(phi)), math.sin(math.radians(phi))
            if tok in LEN:
                items.append((G[tok], x + dx * L / 2, y + dy * L / 2, phi, tok))
            elif tok in ('WL', 'WR'):
                gx, gy = x + dx * 345, y + dy * 345
                for part, px in ((tok + '1', -172.5), (tok + '2', 172.5)):
                    ox, oy = rot(phi, px, 0)
                    items.append((G[part], gx + ox, gy + oy, phi, tok))
            else:  # Boxengasse wie im Katalog (Gruppe 30356): im Gruppenrahmen fährt man nach -x,
                # Hauptbahn bei y=99, Boxenspur (99 breit) bei y=-49.5, also rechts; Außenkante 198 neben der Mittellinie
                rho = phi + 180
                ex, ey = rot(rho, 517.5, 99)
                gx, gy = x - ex, y - ey
                parts = [('PE', 345, 0, 0), ('PA', -345, 0, 0), ('PV', -345, 148.5, 0), ('PV', 345, 148.5, 0)]
                parts += [('PV', 0, -49.5, 0), ('S0', 0, 99, 0)]
                for part, px, py, a in parts:
                    ox, oy = rot(rho, px, py)
                    items.append((G[part], gx + ox, gy + oy, rho + a, tok))
            n = max(2, int(L / 20))
            for i in range(n + 1):
                line.append((x + dx * L * i / n, y + dy * L * i / n, phi, tok))
            x, y = x + dx * L, y + dy * L
        else:
            name, sgn = tok[:-1], (1 if tok[-1] == '+' else -1)
            R, th = CUR[name]
            cx, cy = x + R * math.cos(math.radians(phi + 90 * sgn)), y + R * math.sin(math.radians(phi + 90 * sgn))
            rho = phi + th / 2 if sgn > 0 else phi - 180 - th / 2
            items.append((G[name], cx, cy, rho, tok))
            n = max(2, int(R * math.radians(th) / 20))
            a0 = math.atan2(y - cy, x - cx)
            for i in range(n + 1):
                a = a0 + sgn * math.radians(th) * i / n
                line.append((cx + R * math.cos(a), cy + R * math.sin(a), phi + sgn * th * i / n, tok))
            a = a0 + sgn * math.radians(th)
            x, y, phi = cx + R * math.cos(a), cy + R * math.sin(a), phi + sgn * th
    return items, line, (x, y, phi)

def full(half, swap=None):
    """Hälfte + gedrehte Kopie. swap ersetzt in der Kopie Kürzel (z.B. WL->WR, PIT->S,S,S)."""
    turn = sum((1 if t[-1] == '+' else -1) * CUR[t[:-1]][1] for t in half if t[-1] in '+-')
    assert abs(turn - 180) < 1e-9, f'Hälfte dreht {turn}°, nicht 180°'
    copy = []
    for t in half:
        copy += (swap or {}).get(t, [t])
    seq = half + copy
    items, line, end = build(seq)
    return seq, items, line, end

def check(seq, items, line, end, table=(2200, 1600), name='x', png=None):
    err = math.hypot(end[0], end[1]); herr = (end[2] - 180) % 360
    # Abstand nicht benachbarter Mittellinienpunkte (Spurbreite 198, Boxenspur extra)
    pts = line; n = len(pts)
    L = [0.0]
    for i in range(1, n): L.append(L[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    tot = L[-1]; mind = 1e9; where = None
    for i in range(0, n, 2):
        for j in range(i + 1, n, 2):
            d_s = abs(L[j] - L[i]); d_s = min(d_s, tot - d_s)
            if d_s < 600: continue
            d = math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])
            need = 198 + (99 if (pts[i][3].startswith('PIT') or pts[j][3].startswith('PIT')) else 0)
            if d - need < mind: mind, where = d - need, (pts[i][:2], pts[j][:2])
    # Außenkanten: Mittellinie ± 99 (Boxengasse: rechts bis 198+49.5)
    xs, ys = [], []
    for (px, py, ph, tok) in pts:
        nx, ny = -math.sin(math.radians(ph)), math.cos(math.radians(ph))  # rechts von der Fahrtrichtung
        for o in ((-99, 99, 198) if tok.startswith('PIT') else (-99, 99)):
            xs.append(px + nx * o); ys.append(py + ny * o)
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    lanes = tot
    cnt = {}
    for t in seq:
        k = t.rstrip('+-'); cnt[k] = cnt.get(k, 0) + 1
    res = dict(name=name, closeErr=round(err, 3), headErr=round(min(herr, 360 - herr), 6), length_m=round(tot / 1000, 2),
               size_cm=(round(w / 10, 1), round(h / 10, 1)), fits=w <= table[0] and h <= table[1],
               minGap_mm=round(mind, 1), gapAt=where, parts=cnt)
    if png:
        S = 0.4; pad = 20
        img = Image.new('RGB', (int(table[0] * S) + 2 * pad, int(table[1] * S) + 2 * pad), (240, 240, 235))
        d = ImageDraw.Draw(img)
        ox, oy = (table[0] - w) / 2 - min(xs), (table[1] - h) / 2 - min(ys)
        d.rectangle([pad, pad, pad + table[0] * S, pad + table[1] * S], outline=(120, 90, 60), width=2)
        col = {'WL': (220, 120, 0), 'WR': (220, 120, 0), 'PIT': (0, 120, 220), 'S4': (0, 160, 0), 'S3': (0, 160, 0)}
        for (px, py, ph, tok) in pts:
            X, Y = pad + (px + ox) * S, pad + (py + oy) * S
            c = col.get(tok, (60, 60, 60))
            d.ellipse([X - 99 * S, Y - 99 * S, X + 99 * S, Y + 99 * S], fill=(c[0] // 2 + 100, c[1] // 2 + 100, c[2] // 2 + 100))
        for (px, py, ph, tok) in pts:
            X, Y = pad + (px + ox) * S, pad + (py + oy) * S
            d.point((X, Y), fill=(0, 0, 0))
        x0, y0 = pad + ox * S, pad + oy * S
        d.ellipse([x0 - 6, y0 - 6, x0 + 6, y0 + 6], fill=(255, 0, 0))
        img.save(png)
    return res

def sbp(name, items, line, table=(2200, 1600), origin=(8000, 8000)):
    xs = [p[0] for p in line]; ys = [p[1] for p in line]
    # Mitte der Außenkanten auf die Tischmitte legen
    ex, ey = [], []
    for (px, py, ph, tok) in line:
        nx, ny = -math.sin(math.radians(ph)), math.cos(math.radians(ph))
        for o in ((-99, 99, 198) if tok.startswith('PIT') else (-99, 99)):
            ex.append(px + nx * o); ey.append(py + ny * o)
    cx, cy = (max(ex) + min(ex)) / 2, (max(ey) + min(ey)) / 2
    tx, ty = origin[0] + table[0] / 2 - cx, origin[1] + table[1] / 2 - cy
    its = [{'guid': g, 'position': {'x': px + tx, 'y': py + ty}, 'rotation': ((r + 180) % 360) - 180} for (g, px, py, r, tok) in items]
    floor = [{'x': origin[0], 'y': origin[1]}, {'x': origin[0] + table[0], 'y': origin[1]},
             {'x': origin[0] + table[0], 'y': origin[1] + table[1]}, {'x': origin[0], 'y': origin[1] + table[1]}]
    return {'file': 'sbp', 'version': 1, 'name': name, 'items': its, 'floor': floor, 'systems': SYS,
            'size': {'width': round(max(ex) - min(ex)), 'height': round(max(ey) - min(ey))}}
