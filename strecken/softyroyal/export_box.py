# Schreibt Softy-Pläne (.sbp.json) aus Kürzelfolgen, mit Randstreifen nach den "autoConnect"-Andockpunkten
# des Planer-Katalogs (so setzt sie "Automatisch ergänzen"). Aufruf: python export_box.py entwuerfe.json ZIELORDNER [--ohne-rand]
import json, math, base64, io, sys, os
import numpy as np
from PIL import Image
from bahn import build, SYS
import acht
from acht import piece_points, extents
from zeichne import render

HERE = os.path.dirname(os.path.abspath(__file__))
# Teiledaten (Name, Bestellnummer, Mittelpunkt, Andockpunkte der Randstreifen) aus dem Katalog des Planers
KAT = json.load(open(os.path.join(HERE, 'teile.json'), encoding='utf-8'))['parts']

def R(r, x, y):
    c, s = math.cos(math.radians(r)), math.sin(math.radians(r)); return x * c - y * s, x * s + y * c

def borders(items):
    """items: (guid, x, y, rot, tok, gruppe). Randstreifen an jedem freien autoConnect-Andockpunkt.
    In der Boxengasse liegen Teile Seite an Seite: Andockpunkte, die auf Bahn der eigenen Gruppe fallen, entfallen."""
    out = []
    groups = {}
    for it in items:
        if it[5] is not None: groups.setdefault(it[5], []).append(it)
    for (g, px, py, r, tok, grp) in items:
        for ap in KAT[g]['attachPoints']:
            if not ap.get('autoConnect'): continue
            bc = KAT[ap['partId']]['center']
            ax, ay = R(r, ap['x'], ap['y']); cx, cy = R(r + ap['angle'], bc['x'], bc['y'])
            bx, by = px + ax - cx, py + ay - cy
            if grp is not None:
                gx, gy, grho = grp[1], grp[2], grp[3]
                lx, ly = R(-grho, bx - gx, by - gy)   # im Gruppenrahmen: Hauptbahn y 0..198, Boxenspur Mitte y -99..0
                if 0 < ly < 198 or (-99 < ly < 0 and abs(lx) < 172.5): continue
            out.append((ap['partId'], bx, by, r + ap['angle']))
    return out

def track_items(seq, rot):
    items, line, end = build(seq, 0.0, 0.0, 180.0 + rot)
    assert math.hypot(end[0], end[1]) < 1e-6 and abs(((end[2] - 180 - rot) + 180) % 360 - 180) < 1e-9
    # Gruppenrahmen der Boxengassen nachrechnen (wie in bahn.build)
    out = []; x, y, phi = 0.0, 0.0, 180.0 + rot; k = 0
    for tok in seq:
        n = 6 if tok == 'PIT' else (2 if tok in ('WL', 'WR') else 1)
        grp = None
        if tok == 'PIT':
            rho = phi + 180; ex, ey = R(rho, 517.5, 99); grp = (k, x - ex, y - ey, rho)
        for it in items[k:k + n]: out.append(tuple(it) + (grp,))
        k += n
        # Lage weiterschieben
        if tok in acht.U:
            L = acht.U[tok] * 28.75; x += math.cos(math.radians(phi)) * L; y += math.sin(math.radians(phi)) * L
        else:
            name, sg = tok[:-1], (1 if tok[-1] == '+' else -1); Rr, th = acht.CUR[name]
            ccx, ccy = x + Rr * math.cos(math.radians(phi + 90 * sg)), y + Rr * math.sin(math.radians(phi + 90 * sg))
            a = math.atan2(y - ccy, x - ccx) + sg * math.radians(th)
            x, y, phi = ccx + Rr * math.cos(a), ccy + Rr * math.sin(a), phi + sg * th
    assert k == len(items)
    return out

def export(name, seq, rot, outdir, stem, table, origin=(8000, 8000), with_borders=True, stamp='20.12.2026 12:00 Uhr'):
    items = track_items(seq, rot)
    pts, L, _ = piece_points(seq, rot); xy = pts[:, :2]; ph = np.radians(pts[:, 2])
    nx, ny = -np.sin(ph), np.cos(ph); rext, lext = extents(seq, pts)
    ex = np.concatenate([xy[:, 0] + nx * rext, xy[:, 0] - nx * lext]); ey = np.concatenate([xy[:, 1] + ny * rext, xy[:, 1] - ny * lext])
    cx, cy = (ex.max() + ex.min()) / 2, (ey.max() + ey.min()) / 2
    tx, ty = origin[0] + table[0] / 2 - cx, origin[1] + table[1] / 2 - cy
    norm = lambda r: ((r + 180) % 360) - 180
    its = [{'guid': g, 'position': {'x': round(px + tx, 6), 'y': round(py + ty, 6)}, 'rotation': norm(r)} for (g, px, py, r, tok, grp) in items]
    if with_borders:
        its += [{'guid': g, 'position': {'x': round(px + tx, 6), 'y': round(py + ty, 6)}, 'rotation': norm(r)} for (g, px, py, r) in borders(items)]
    floor = [{'x': origin[0], 'y': origin[1]}, {'x': origin[0] + table[0], 'y': origin[1]},
             {'x': origin[0] + table[0], 'y': origin[1] + table[1]}, {'x': origin[0], 'y': origin[1] + table[1]}]
    png = os.path.join(outdir, stem + '.png')
    render(seq, rot, png, name, table)
    im = Image.open(png); im.thumbnail((320, 240)); b = io.BytesIO(); im.save(b, 'PNG')
    plan = {'file': 'sbp', 'version': 1, 'name': name, 'items': its, 'floor': floor, 'systems': SYS,
            'size': {'width': round(ex.max() - ex.min()), 'height': round(ey.max() - ey.min())},
            'preview': base64.b64encode(b.getvalue()).decode(), 'last-change': stamp}
    json.dump(plan, open(os.path.join(outdir, stem + '.sbp.json'), 'w'))
    json.dump({'name': name, 'seq': seq, 'rot': rot, 'table': list(table)}, open(os.path.join(outdir, stem + '.folge.json'), 'w'))
    return its, L

def parts_list(its):
    cnt = {}
    for it in its:
        p = KAT[it['guid']]; key = (p['names'].get('de'), p.get('partNumber'))
        cnt[key] = cnt.get(key, 0) + 1
    return cnt

if __name__ == '__main__':
    # python export_box.py ZIELORDNER box1.folge.json [box2.folge.json ...] [--ohne-rand]
    # (auch möglich: python export_box.py liste.json ZIELORDNER, liste = [{stem, name, seq, rot, table}, ...])
    args = [a for a in sys.argv[1:] if not a.startswith('--')]; wb = '--ohne-rand' not in sys.argv
    if os.path.isdir(args[0]):
        outdir = args[0]; designs = []
        for f in args[1:]:
            d = json.load(open(f)); d.setdefault('stem', os.path.basename(f).split('.')[0]); designs.append(d)
    else:
        designs = json.load(open(args[0])); outdir = args[1]
    for d in designs:
        table = tuple(d.get('table', (2200, 1600))); acht.set_table(*table)   # ältere Dateien ohne Angabe: Tisch 2,20 x 1,60
        its, L = export(d['name'], d['seq'], d['rot'], outdir, d['stem'], table, with_borders=wb)
        print(d['stem'], d['name'], len(its), 'Teile', round(L), 'mm')
        for (n, pn), c in sorted(parts_list(its).items(), key=lambda kv: str(kv[0])):
            print(f'   {c:3d} x {n} ({pn})')
