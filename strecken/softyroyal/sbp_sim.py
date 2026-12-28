# Softy-Streckenplan (.sbp) -> Strecke für die KI-Simulation (sim/kern.js, TRACKS).
# Kettet die Fahrbahnteile über ihre Enden zu einer Runde, in Fahrtrichtung durch die Boxengasse (Einfahrt vor Ausfahrt),
# fasst gleiche Teile zu Abschnitten zusammen und findet die Kreuzung (oben liegt das Teil, das der Planer später zeichnet).
#   python3 sbp_sim.py PLAN.sbp            Teilefolge, Längen, Kreuzungen
#   python3 sbp_sim.py PLAN.sbp --js       zusätzlich das layout für kern.js
import json, math, sys

# Mittellinie je Teil: Gerade (Länge, Querversatz der Hauptbahn im Teil) oder Kurve (Radius, Winkel), Maße in mm
GERADE = {
    '4187668d-ee71-440a-9bb2-6e400e017416': ('S', 345, 0), '2d86d309-db83-4b6d-ab38-70bdb245a332': ('S3', 115, 0),
    '13cc008b-a72f-457d-b9cb-a7fee76c2b1e': ('S4', 86.25, 0), '6e7e4f2a-a8c6-40ed-b70c-a5441b257fc0': ('CU', 345, 0),
    '54affb79-55c4-4b44-9212-6065b266d74f': ('S', 345, 0),     # Platzhalter in der Boxengasse
    '114086b8-5cc0-431f-b965-f5c4b560e922': ('DW1', 345, 0),   # Doppelweiche 30347, Teil 1/2
    '3ace141b-8a0e-4b6a-a6e8-e0126d80904f': ('DW2', 345, 0),   # Teil 2/2
    'd33c5415-691d-4941-9f6c-2dc1095279d6': ('PE', 345, 99),   # Boxengasse Einfahrt (Hauptbahn 99 mm neben dem Ursprung)
    '3c1bd7b4-8587-4ac6-959d-e281c144718c': ('PA', 345, 99),   # Boxengasse Ausfahrt
}
KURVE = {
    'cc253612-a0cb-4b17-b940-18460c337acb': ('K1', 297, 60), 'e8ef2ee8-0e6b-4c09-93ef-81c3720daa97': ('K1/30', 297, 30),
    '14ad43ad-002c-4499-b5c4-56076614499d': ('K2', 495, 30), '21e4eb5b-c300-445b-b25f-7d57bd7465f3': ('K3', 693, 30),
    'c8ab5e58-e87f-4fb9-a71e-45687f44596e': ('K4', 891, 15),
}


def rot(r, x, y):
    c, s = math.cos(math.radians(r)), math.sin(math.radians(r))
    return x * c - y * s, x * s + y * c


def teile(plan):
    """Fahrbahnteile mit beiden Enden (x, y, Richtung beim Hinausfahren) und Zeichenreihenfolge."""
    out = []
    for i, it in enumerate(plan['items']):
        g, (px, py), r = it['guid'], (it['position']['x'], it['position']['y']), it['rotation']
        if g in GERADE:
            name, L, off = GERADE[g]
            ox, oy = rot(r, 0, off)
            cx, cy = px + ox, py + oy
            dx, dy = rot(r, L / 2, 0)
            ends = [(cx - dx, cy - dy, r + 180), (cx + dx, cy + dy, r)]
            out.append(dict(i=i, name=name, L=L, R=None, th=0, c=(cx, cy), r=r, ends=ends))
        elif g in KURVE:
            name, R, th = KURVE[g]
            ends = []
            for sgn in (-1, 1):  # Bogen um den Mittelpunkt von r-90-th/2 bis r-90+th/2
                a = math.radians(r - 90 + sgn * th / 2)
                ends.append((px + R * math.cos(a), py + R * math.sin(a), r + sgn * th / 2 + (0 if sgn > 0 else 180)))
            out.append(dict(i=i, name=name, L=R * math.radians(th), R=R, th=th, c=(px, py), r=r, ends=ends))
    return out


def runde(tl, tol=8.0):
    """Teile in Fahrtrichtung: Start an der Boxeneinfahrt, Richtung zur Ausfahrt. Liefert (Teil, Ende rein, Ende raus)."""
    pe = next(t for t in tl if t['name'] == 'PE')
    pa = next(t for t in tl if t['name'] == 'PA')
    # Einfahrt vor Ausfahrt: das Ende der Einfahrt, das zur Ausfahrt zeigt, ist ihr Ausgang
    d = [math.hypot(e[0] - pa['c'][0], e[1] - pa['c'][1]) for e in pe['ends']]
    aus = 0 if d[0] < d[1] else 1
    folge, t, ein, gaps = [], pe, 1 - aus, []
    while True:
        folge.append((t, ein, 1 - ein))
        x, y, _ = t['ends'][1 - ein]
        best = None
        for u in tl:
            if u is t:
                continue
            for k, e in enumerate(u['ends']):
                dd = math.hypot(e[0] - x, e[1] - y)
                if best is None or dd < best[0]:
                    best = (dd, u, k)
        dd, u, k = best
        if dd > tol:
            raise SystemExit('Lücke von %.1f mm nach Teil %s (#%d)' % (dd, t['name'], t['i']))
        gaps.append(dd)
        if u is pe:
            break
        t, ein = u, k
    if len(folge) != len(tl):
        frei = [t['name'] for t in tl if all(t is not f[0] for f in folge)]
        raise SystemExit('Nicht in der Runde: %s' % frei)
    return folge, gaps


def richtung(t, ein):
    """Bei Kurven: +1 dreht im Uhrzeigersinn (Planer-Bild, y nach unten) = positiver Winkel in der Simulation."""
    if t['R'] is None:
        return 0
    return 1 if ein == 0 else -1


def mittellinie(folge, schritt=5.0):
    """Punkte (x, y, s, Teil-Index in der Folge) entlang der Mittellinie in Fahrtrichtung."""
    pts, s = [], 0.0
    for n, (t, ein, aus) in enumerate(folge):
        m = max(2, int(t['L'] / schritt))
        for j in range(m):
            u = j / m
            if t['R'] is None:
                (x0, y0, _), (x1, y1, _) = t['ends'][ein], t['ends'][aus]
                p = (x0 + (x1 - x0) * u, y0 + (y1 - y0) * u)
            else:
                sg = richtung(t, ein)
                a = math.radians(t['r'] - 90 - sg * t['th'] / 2 + sg * t['th'] * u)
                p = (t['c'][0] + t['R'] * math.cos(a), t['c'][1] + t['R'] * math.sin(a))
            pts.append((p[0], p[1], s + t['L'] * u, n))
        s += t['L']
    return pts, s


def kreuzungen(pts, L, abstand=600):
    """Schnittpunkte der Mittellinie mit sich selbst (Abschnitte, die auf der Strecke weit auseinander liegen)."""
    res = []
    n = len(pts)
    for a in range(n):
        p0, p1 = pts[a], pts[(a + 1) % n]
        for b in range(a + 2, n):
            q0, q1 = pts[b], pts[(b + 1) % n]
            ds = abs(q0[2] - p0[2])
            if min(ds, L - ds) < abstand:
                continue
            d1 = (p1[0] - p0[0], p1[1] - p0[1]); d2 = (q1[0] - q0[0], q1[1] - q0[1])
            den = d1[0] * d2[1] - d1[1] * d2[0]
            if abs(den) < 1e-9:
                continue
            w = (q0[0] - p0[0], q0[1] - p0[1])
            u = (w[0] * d2[1] - w[1] * d2[0]) / den; v = (w[0] * d1[1] - w[1] * d1[0]) / den
            if 0 <= u < 1 and 0 <= v < 1:
                ang = abs(math.degrees(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1])))
                res.append((p0[2] + u * (p1[2] - p0[2]), q0[2] + v * (q1[2] - q0[2]), p0[3], q0[3],
                            p0[0] + u * d1[0], p0[1] + u * d1[1], min(ang, 180 - ang)))
    return res


def abschnitte(folge):
    """Gleiche aufeinanderfolgende Teile zusammenfassen: Geraden addieren, Kurven gleichen Radius und Drehsinns auch."""
    segs = []
    for n, (t, ein, _) in enumerate(folge):
        sg = richtung(t, ein)
        if t['R'] is None:
            if segs and segs[-1]['R'] is None:
                segs[-1]['L'] += t['L']; segs[-1]['teile'].append(n)
            else:
                segs.append(dict(R=None, L=t['L'], teile=[n]))
        else:
            if segs and segs[-1]['R'] == t['R'] and segs[-1]['sg'] == sg:
                segs[-1]['deg'] += t['th']; segs[-1]['teile'].append(n)
            else:
                segs.append(dict(R=t['R'], sg=sg, deg=t['th'], teile=[n]))
    return segs


def main():
    plan = json.load(open(sys.argv[1]))
    tl = teile(plan)
    folge, gaps = runde(tl)
    pts, L = mittellinie(folge)
    print('%d Fahrbahnteile, Mittellinie %.3f m, größte Lücke an einer Verbindung %.2f mm' % (len(folge), L / 1000, max(gaps)))
    turn = sum(richtung(t, e) * t['th'] for t, e, _ in folge)
    print('Drehung gesamt %+d°' % turn)
    print('Folge:', ' '.join(t['name'] + ('+' if richtung(t, e) > 0 else '-' if richtung(t, e) < 0 else '')
                             for t, e, _ in folge))
    segs = abschnitte(folge)
    s = 0.0
    for k, g in enumerate(segs):
        L_g = g['L'] if g['R'] is None else g['R'] * math.radians(g['deg'])
        names = ' '.join(folge[n][0]['name'] for n in g['teile'])
        print('  Abschnitt %2d  s=%6.3f  %s  %s' % (k, s / 1000, ('Gerade %.4f m' % (g['L'] / 1000)) if g['R'] is None
              else ('Kurve r=%.3f %+d°' % (g['R'] / 1000, g['sg'] * g['deg'])), names))
        g['s0'], g['len'] = s, L_g
        s += L_g
    for sa, sb, na, nb, x, y, ang in kreuzungen(pts, L):
        ta, tb = folge[na][0], folge[nb][0]
        oben = 'a' if ta['i'] > tb['i'] else 'b'
        print('Kreuzung bei (%.0f, %.0f), Winkel %.0f°: s=%.3f m (%s #%d) und s=%.3f m (%s #%d); oben liegt %s' % (
            x, y, ang, sa / 1000, ta['name'], ta['i'], sb / 1000, tb['name'], tb['i'], ta['name'] if oben == 'a' else tb['name']))
    if '--js' in sys.argv:
        for g in segs:
            if g['R'] is None:
                print('        { len: %.5f },' % (g['L'] / 1000))
            else:
                print('        { r: %.3f, deg: %d },' % (g['R'] / 1000, g['sg'] * g['deg']))
    return folge, segs


if __name__ == '__main__':
    main()
