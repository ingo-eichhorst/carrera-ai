# Achter-Strecken (Gesamtdrehung 0 => Innen- und Außenspur gleich lang) für den Softy-Bahnplaner.
# Exakter Schluss: Richtungen sind Vielfache von 30°, Koordinaten liegen in Q(sqrt3).
# Kurvenanteil und Geradenanteil müssen getrennt aufgehen (99 mm und 28,75 mm sind praktisch inkommensurabel).
import math, random, sys, json
import numpy as np
from bahn import build, G, CUR

TABLE = (2200, 1800)   # Tisch in mm; mit set_table() änderbar
def set_table(w, h):
    global TABLE; TABLE = (w, h)

U = {'S': 12, 'S3': 4, 'S4': 3, 'CU': 12, 'WL': 24, 'WR': 24, 'PIT': 36}   # Einheiten 28,75 mm
RAD = {'K1': 3, 'K130': 3, 'K2': 5, 'K3': 7}                              # Einheiten 99 mm
STEP = {'K1': 2, 'K130': 1, 'K2': 1, 'K3': 1}                             # 30°-Schritte
C2 = [(2, 0), (0, 1), (1, 0), (0, 0), (-1, 0), (0, -1), (-2, 0), (0, -1), (-1, 0), (0, 0), (1, 0), (0, 1)]  # 2cos(30k)=p+q√3
NEEDS_STRAIGHT = ('WL', 'WR', 'PIT')   # davor muss eine Gerade liegen
SPECIAL = ('WL', 'WR', 'PIT', 'CU')    # nicht auf Rampe oder unter der Brücke

def u(k):  # (cos, sin) als 4 ganze Zahlen (2x)
    c = C2[k % 12]; s = C2[(k - 3) % 12]; return (c[0], c[1], s[0], s[1])
def v(k):  # (sin, -cos)
    s = C2[(k - 3) % 12]; c = C2[k % 12]; return (s[0], s[1], -c[0], -c[1])

def closure(seq, k0=0):
    """liefert (Kurvenrest, Geradenrest, Drehung) als ganze Zahlen; Strecke schließt exakt, wenn alles 0."""
    A = [0, 0, 0, 0]; B = [0, 0, 0, 0]; k = k0
    for t in seq:
        if t in U:
            w = u(k); n = U[t]
            for i in range(4): B[i] += n * w[i]
        else:
            name, sg = t[:-1], (1 if t[-1] == '+' else -1)
            r = RAD[name] * sg; k2 = k + sg * STEP[name]
            a, b = v(k), v(k2)
            for i in range(4): A[i] += r * (b[i] - a[i])
            k = k2
    return A, B, k - k0

def turning(seq):
    return sum((1 if t[-1] == '+' else -1) * STEP[t[:-1]] for t in seq if t[-1] in '+-')

def tok_len(t):
    return U[t] * 28.75 if t in U else CUR[t[:-1]][0] * math.radians(CUR[t[:-1]][1])

# ---------- Geometrie ----------
def piece_points(seq, rot=0.0):
    """Mittellinie mit Bogenlänge und Teilindex."""
    x, y, phi = 0.0, 0.0, 180.0 + rot
    pts = []; s = 0.0
    for idx, tok in enumerate(seq):
        if tok in U:
            L = U[tok] * 28.75; dx, dy = math.cos(math.radians(phi)), math.sin(math.radians(phi))
            n = max(2, int(L / 25))
            for i in range(n):
                pts.append((x + dx * L * i / n, y + dy * L * i / n, phi, s + L * i / n, idx))
            x += dx * L; y += dy * L; s += L
        else:
            name, sg = tok[:-1], (1 if tok[-1] == '+' else -1)
            R, th = CUR[name]
            cx, cy = x + R * math.cos(math.radians(phi + 90 * sg)), y + R * math.sin(math.radians(phi + 90 * sg))
            a0 = math.atan2(y - cy, x - cx); L = R * math.radians(th); n = max(2, int(L / 25))
            for i in range(n):
                a = a0 + sg * math.radians(th) * i / n
                pts.append((cx + R * math.cos(a), cy + R * math.sin(a), phi + sg * th * i / n, s + L * i / n, idx))
            a = a0 + sg * math.radians(th)
            x, y, phi = cx + R * math.cos(a), cy + R * math.sin(a), phi + sg * th; s += L
    return np.array(pts), s, (x, y, phi)

BORDER = 99.0
def extents(seq, pts):
    """Ausdehnung rechts/links der Mittellinie je Punkt, mit Randstreifen.
    Normal 99 Bahn + 99 Rand. Boxengasse rechts: Boxenspur bis 198, Rand bis 297 (Ein-/Ausfahrt laufen linear auf).
    Control Unit: rechts eingebauter Seitenstreifen bis 214, Kasten bis 248 (mittlere 120 mm)."""
    idx = pts[:, 4].astype(int); s = pts[:, 3]
    sstart = np.cumsum([0.0] + [tok_len(t) for t in seq])[:-1]
    loc = s - sstart[idx]
    rext = np.full(len(pts), 99 + BORDER); lext = np.full(len(pts), 99 + BORDER)
    for k, i in enumerate(idx):
        t = seq[i]
        if t == 'PIT':
            q = loc[k]; rext[k] = 198 + 99 * min(1.0, q / 345.0, (1035 - q) / 345.0)
        elif t == 'CU':
            rext[k] = 248.0 if abs(loc[k] - 172.5) <= 60 else 214.0
    return rext, lext

def evaluate(seq, rot=0.0, table=None, verbose=False):
    table = table or TABLE
    A, B, tr = closure(seq)
    if any(A) or any(B) or tr != 0:
        return None
    pts, L, end = piece_points(seq, rot)
    xy = pts[:, :2]; ph = np.radians(pts[:, 2]); s = pts[:, 3]; idx = pts[:, 4].astype(int)
    toks = [seq[i] for i in idx]
    nx, ny = -np.sin(ph), np.cos(ph)  # rechts der Fahrtrichtung (y nach unten)
    rext, lext = extents(seq, pts)
    ex = np.concatenate([xy[:, 0] + nx * rext, xy[:, 0] - nx * lext]); ey = np.concatenate([xy[:, 1] + ny * rext, xy[:, 1] - ny * lext])
    w, h = ex.max() - ex.min(), ey.max() - ey.min()
    dxm = xy[None, :, 0] - xy[:, None, 0]; dym = xy[None, :, 1] - xy[:, None, 1]
    D = np.hypot(dxm, dym)
    ds = np.abs(s[:, None] - s[None, :]); ds = np.minimum(ds, L - ds)
    far = ds > 500
    # Kreuzungen: Segmente schneiden sich
    P0 = xy; P1 = np.roll(xy, -1, axis=0)
    cross = []
    cand = np.argwhere((D < 60) & far)
    seen = []
    def orient(p, q, r): return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    for i, j in cand:
        if j <= i: continue
        a, b, c, d = P0[i], P1[i], P0[j], P1[j]
        if orient(a, b, c) * orient(a, b, d) <= 0 and orient(c, d, a) * orient(c, d, b) <= 0:
            if any(abs(s[i] - si) < 300 and abs(s[j] - sj) < 300 for si, sj in seen): continue
            seen.append((s[i], s[j])); ang = abs(((pts[i, 2] - pts[j, 2]) + 180) % 360 - 180)
            ang = min(ang, 180 - ang); cross.append((i, j, ang))
    res = dict(L=L, w=w, h=h, ncross=len(cross))
    if len(cross) != 1:
        return res
    i, j, ang = cross[0]; res['angle'] = ang
    cpt = (xy[i] + xy[j]) / 2
    zone = 99 / max(math.sin(math.radians(ang)), 0.2) + 220
    dc = np.hypot(xy[:, 0] - cpt[0], xy[:, 1] - cpt[1])
    inz = dc < zone
    # Abstand: Ausdehnung zur jeweils anderen Bahn hin (rechts/links), Randstreifen eingerechnet.
    side = dxm * nx[:, None] + dym * ny[:, None]          # >0: Punkt j liegt rechts von i
    H = np.where(side > 0, rext[:, None], lext[:, None])
    need = H + H.T
    mask = far & ~(inz[:, None] & inz[None, :])
    res['clash'] = float(max(0, (need - BORDER - D)[mask].max()))   # nicht mal ein Randstreifen dazwischen
    res['tight'] = float(max(0, (need - D)[mask].max()))            # Randstreifen beider Bahnen passen nicht
    # Brücke: welche Durchfahrt oben? die, bei der Weichen/Boxengasse/CU weit genug (Rampe) entfernt sind
    special = [k for k, t in enumerate(seq) if t in SPECIAL]
    sstart = {}; acc = 0.0
    for k, t in enumerate(seq):
        sstart[k] = acc; acc += tok_len(t)
    def mindist(su):
        m = 1e9
        for k in special:
            a0 = sstart[k]; a1 = a0 + U[seq[k]] * 28.75
            for q in np.linspace(a0, a1, 5):
                d = abs(q - su); m = min(m, d, L - d)
        return m
    up = max((i, j), key=lambda q: mindist(s[q]))
    lo = i if up == j else j
    res['upper_s'] = float(s[up]); res['lower_s'] = float(s[lo]); res['rampfree'] = mindist(s[up])
    d_ud = abs(s[i] - s[j]); res['halves'] = (min(d_ud, L - d_ud), max(d_ud, L - d_ud))
    # Stützen: Fugen der oberen Bahn im Band der unteren Bahn bleiben ohne Stütze; Spannweite zwischen gestützten Fugen
    band = 99 / max(math.sin(math.radians(ang)), 0.2) + 25
    joints = sorted(set([sstart[k] for k in range(len(seq))]))
    su = s[up]
    def wrap(d): return (d + L / 2) % L - L / 2
    rel = sorted(wrap(q - su) for q in joints)
    before = max([r for r in rel if r <= -band], default=-1e9); after = min([r for r in rel if r >= band], default=1e9)
    res['span'] = after - before
    res['overhang'] = (max(0, (w - table[0]) / 2), max(0, (h - table[1]) / 2))
    # Kasten der Control Unit über der Tischkante (Hülle wird mittig auf den Tisch gelegt)
    box = rext > 240
    if box.any():
        mx, my = (ex.max() + ex.min()) / 2, (ey.max() + ey.min()) / 2
        bx = xy[box, 0] + nx[box] * 248; by = xy[box, 1] + ny[box] * 248
        res['cubox'] = float(max(0, (np.abs(bx - mx) - table[0] / 2).max(), (np.abs(by - my) - table[1] / 2).max()))
    spec = np.array([t in SPECIAL for t in toks])
    res['xspecial'] = bool((spec & (dc < 99 / max(math.sin(math.radians(ang)), 0.2) + 150)).any())
    return res

def corners(seq):
    """Ecken = Läufe gleichsinniger Kurven; getrennt durch Richtungswechsel oder Gerade >= 230 mm.
    Liefert Liste (Drehung in Grad mit Vorzeichen, Menge der Radien)."""
    ev = []
    for t in seq:
        if t[-1] in '+-': ev.append(('c', 1 if t[-1] == '+' else -1, STEP[t[:-1]] * 30, RAD[t[:-1]]))
        else: ev.append(('s', U[t]))
    n = len(ev)
    def is_break(i):
        if ev[i][0] != 'c': return False
        j = i - 1; st = 0
        while ev[j % n][0] != 'c': st += ev[j % n][1]; j -= 1
        return ev[j % n][1] != ev[i][1] or st >= 8
    starts = [i for i in range(n) if is_break(i)]
    if not starts: return []
    out = []
    for a, b in zip(starts, starts[1:] + [starts[0] + n]):
        ang = 0; radii = set()
        for k in range(a, b):
            e = ev[k % n]
            if e[0] == 'c': ang += e[1] * e[2]; radii.add(e[3])
        out.append((ang, radii))
    return out

def variety(seq):
    cs = corners(seq)
    curves = [t for t in seq if t[-1] in '+-']
    changes = sum(1 for a, b in zip(curves, curves[1:] + curves[:1]) if a[-1] != b[-1])
    radii = len(set(RAD[t[:-1]] for t in curves))
    angles = len(set(abs(a) for a, _ in cs))
    mixed = sum(1 for _, r in cs if len(r) > 1)   # Ecken mit Radiuswechsel (z.B. K2 -> K1)
    return dict(corners=len(cs), changes=changes, radii=radii, angles=angles, mixed=mixed)

VMIN = {'changes': 0, 'radii': 0}   # Untergrenzen für Abwechslung (je fehlende Einheit 400 Punkte Abzug)
W = {'len': 0.12, 'oh': 40.0, 'ramp': 6.0, 'clash': 30.0}   # Gewichte: Länge (je mm), Überstand über 5 cm je Seite, Rampe unter 1,3 m, Engstelle
def score(seq, res, table=None):
    table = table or TABLE
    if res is None or res.get('ncross') != 1 or 'clash' not in res: return -1e9
    sc = 0.0
    sc -= 20 * res.get('cubox', 0)
    ox, oy = res['overhang']
    sc -= W['oh'] * (max(0, ox - 50) + max(0, oy - 50)) + 2 * (ox + oy)
    sc -= W['clash'] * res['clash'] + 3 * res['tight']
    sc -= 200 * max(0, 45 - res['angle'])
    sc -= W['ramp'] * max(0, 1300 - res['rampfree']) + 4 * max(0, 1500 - min(res['halves']))
    sc -= 3000 * res.get('xspecial', False)
    sc -= 3 * max(0, res['span'] - 700)
    vv = variety(seq)
    sc += 50 * min(vv['corners'], 12) + 30 * min(vv['changes'], 10) + 60 * vv['radii'] + 30 * min(vv['angles'], 5) + 40 * min(vv['mixed'], 3)
    sc -= sum(400 * max(0, VMIN[k] - vv[k]) for k in VMIN)
    sc += W['len'] * res['L']
    return sc

# ---------- Suche ----------
def seg_tokens(rho, steps, rng):
    sg = '+' if rho > 0 else '-'; r = abs(rho)
    if r == 3:
        toks = ['K1' + sg] * (steps // 2)
        if steps % 2: toks.insert(rng.randrange(len(toks) + 1), 'K130' + sg)
        return toks
    return [('K2' if r == 5 else 'K3') + sg] * steps

def skeleton(rng, nseg_range=(4, 9), radii=(3, 3, 3, 3, 5, 5, 7)):
    n = rng.randint(*nseg_range)
    segs = []
    tot = 0
    sign = rng.choice((1, -1))
    for q in range(n - 1):
        if q > 0 and rng.random() < 0.75: sign = -sign
        r = rng.choice(radii)
        st = rng.choice((1, 2, 2, 3, 3, 4, 4, 5, 6, 6, 7, 8, 9, 10)) if r == 3 else rng.choice((1, 2, 3, 3, 4, 6))
        segs.append((sign * r, st)); tot += sign * st
    need = -tot
    if need == 0 or abs(need) > 12: return None
    sg = 1 if need > 0 else -1
    for r in rng.sample((3, 5, 7), 3):
        if r != 3 and abs(need) > 6: continue
        sk = segs + [(sg * r, abs(need))]
        toks = []
        for rho, st in sk: toks += seg_tokens(rho, st, rng)
        A, _, tr = closure(toks)
        if tr == 0 and not any(A): return toks
    return None

ITEMS = ('PIT', 'CU', 'WL', 'WR')
def fill(curves, rng, need_items=ITEMS):
    """Geraden in die Fugen zwischen den Kurven legen, sodass der Geradenanteil exakt schließt."""
    m = len(curves)
    head = []; k = 0
    for t in curves:
        head.append(k % 12); k += (1 if t[-1] == '+' else -1) * STEP[t[:-1]]
    slots = [[] for _ in range(m)]
    used = set()
    for it in need_items:
        q = rng.choice([o for o in range(m) if o not in used] or list(range(m))); used.add(q)
        if it in NEEDS_STRAIGHT: slots[q] += ['S4', it] if rng.random() < 0.6 else ['S3', it]
        else: slots[q] += [it]
    for q in range(m):
        if rng.random() < 0.25: slots[q] += [rng.choice(['S', 'S', 'S3', 'S4'])]
    def net(h): return sum(U[t] for q in range(m) if head[q] == h for t in slots[q])
    for cls in (0, 1):
        hs = [cls, cls + 4, cls + 8]
        D = [net(h) - net((h + 6) % 12) for h in hs]
        tgt = max(D)
        for h, d in zip(hs, D):
            add = tgt - d
            if add == 0: continue
            cands = [q for q in range(m) if head[q] == h]
            if not cands: return None
            q = rng.choice(cands)
            parts = decompose(add)
            if parts is None: return None
            slots[q] = parts + slots[q] if rng.random() < 0.5 else slots[q] + parts
    seq = []
    for q in range(m):
        seq += slots[q] + [curves[q]]
    return seq if valid(seq) else None

def decompose(n):
    for s in range(n // 12, -1, -1):
        r = n - 12 * s
        for a in range(r // 4 + 1):
            if (r - 4 * a) % 3 == 0:
                return ['S'] * s + ['S3'] * a + ['S4'] * ((r - 4 * a) // 3)
    return None

# ---------- lokale Verbesserung mit exakt schließenden Zügen ----------
STR = ('S', 'S3', 'S4')
def headings(seq):
    k = 0; out = []
    for t in seq:
        out.append(k % 12)
        if t[-1] in '+-': k += (1 if t[-1] == '+' else -1) * STEP[t[:-1]]
    return out

def valid(seq):
    for i, t in enumerate(seq):
        if t in NEEDS_STRAIGHT and seq[i - 1] not in ('S', 'S3', 'S4', 'CU'): return False
    return True

def arc_part(toks, k, sg):
    A = np.zeros(4, dtype=int)
    for name in toks:
        r = RAD[name] * sg; k2 = k + sg * STEP[name]
        A += r * (np.array(v(k2)) - np.array(v(k))); k = k2
    return A

ALT = {1: [('K130',), ('K2',), ('K3',)], 2: [('K1',)] + [(a, b) for a in ('K130', 'K2', 'K3') for b in ('K130', 'K2', 'K3')],
       3: [('K1', a) for a in ('K130', 'K2', 'K3')] + [(a, 'K1') for a in ('K130', 'K2', 'K3')], 4: [('K1', 'K1')]}

def radius_swap(seq, rng):
    """Kurvenstück (1-2 Teile gleicher Richtung) durch anderes mit gleicher Drehung ersetzen; den Versatz
    gleicht ein zweites Ersetzen mit genau entgegengesetztem Versatz aus. Richtungen der Geraden bleiben gleich."""
    hd = headings(seq); n = len(seq); spans = []
    for i in range(n):
        if seq[i][-1] not in '+-': continue
        for ln in (1, 2):
            if i + ln > n: continue
            part = seq[i:i + ln]
            if any(t[-1] != seq[i][-1] for t in part): continue
            sg = 1 if seq[i][-1] == '+' else -1
            st = sum(STEP[t[:-1]] for t in part)
            old = arc_part([t[:-1] for t in part], hd[i], sg)
            for alt in ALT[st]:
                if list(alt) == [t[:-1] for t in part]: continue
                spans.append((i, ln, alt, sg, arc_part(alt, hd[i], sg) - old))
    if not spans: return None
    i, ln, alt, sg, d = rng.choice(spans)
    if not d.any():
        mates = [None]
    else:
        mates = [q for q in spans if (q[4] == -d).all() and (q[0] + q[1] <= i or q[0] >= i + ln)]
        if not mates: return None
    q = rng.choice(mates)
    reps = [(i, ln, alt, sg)] + ([q[:4]] if q else [])
    out = list(seq)
    for (a, l, al, g) in sorted(reps, key=lambda r: -r[0]):
        out[a:a + l] = [x + ('+' if g > 0 else '-') for x in al]
    return out

def chicane(seq, rng):
    """Schikane (Kurve hin, Kurve zurück) an zwei Stellen mit Gegenrichtung einfügen, oder ein solches Paar entfernen."""
    hd = headings(seq); n = len(seq)
    if rng.random() < 0.6:
        name = rng.choice(('K130', 'K130', 'K2', 'K1')); sg = rng.choice('+-'); og = '-' if sg == '+' else '+'
        c = [name + sg, name + og]
        h = rng.randrange(12)
        A = [j for j in range(n) if hd[j] == h]; B = [j for j in range(n) if hd[j] == (h + 6) % 12]
        if not A or not B: return None
        a, b = rng.choice(A), rng.choice(B)
        out = list(seq)
        for j in sorted((a, b), reverse=True): out[j:j] = c
    else:
        ch = [j for j in range(n - 1) if seq[j][-1] in '+-' and seq[j + 1][-1] in '+-' and seq[j][:-1] == seq[j + 1][:-1] and seq[j][-1] != seq[j + 1][-1]]
        if len(ch) < 2: return None
        a = rng.choice(ch)
        bs = [b for b in ch if abs(b - a) >= 2 and seq[b:b + 2] == seq[a:a + 2] and hd[b] == (hd[a] + 6) % 12]
        if not bs: return None
        b = rng.choice(bs); out = list(seq)
        for j in sorted((a, b), reverse=True): del out[j:j + 2]
    A_, B_, tr = closure(out)
    return out if not any(A_) and not any(B_) and tr == 0 else None

def mutate(seq, rng):
    seq = list(seq); hd = headings(seq); n = len(seq)
    m = rng.random()
    if m >= 0.80:
        out = radius_swap(seq, rng) if m < 0.90 else chicane(seq, rng)
        if out is None or not valid(out): return None
        A_, B_, tr = closure(out)
        return out if not any(A_) and not any(B_) and tr == 0 else None
    m = m / 0.80
    if m < 0.3:  # Gerade (oder Weiche/Box samt Vorgerade) an andere Stelle gleicher Richtung
        i = rng.randrange(n)
        if seq[i] not in U: return None
        grp = [i]
        if seq[i] in NEEDS_STRAIGHT and seq[i - 1] in STR and i > 0: grp = [i - 1, i]
        h = hd[i]; tok = [seq[g] for g in grp]
        targets = [j for j in range(n + 1) if hd[j % n] == h and j not in grp]
        if not targets: return None
        j = rng.choice(targets)
        for g in sorted(grp, reverse=True): del seq[g]
        j -= sum(1 for g in grp if g < j)
        seq[j:j] = tok
    elif m < 0.5:  # Paar gleicher Länge in Gegenrichtung hinzufügen
        t = rng.choice(STR); h = rng.randrange(12)
        A = [j for j in range(n) if hd[j] == h]; B = [j for j in range(n) if hd[j] == (h + 6) % 12]
        if not A or not B: return None
        a, b = rng.choice(A), rng.choice(B)
        for j in sorted((a, b), reverse=True): seq.insert(j, t)
    elif m < 0.75:  # Paar gleicher Länge in Gegenrichtung entfernen
        t = rng.choice(STR)
        idx = [j for j in range(n) if seq[j] == t]
        rng.shuffle(idx)
        for a in idx:
            opp = [b for b in idx if hd[b] == (hd[a] + 6) % 12]
            if opp:
                for j in sorted((a, rng.choice(opp)), reverse=True): del seq[j]
                break
        else: return None
    elif m < 0.85:  # Dreieck 0/120/240 hinzufügen oder entfernen
        t = rng.choice(STR); h = rng.randrange(12); hs = [h, (h + 4) % 12, (h + 8) % 12]
        if rng.random() < 0.5:
            pos = []
            for hh in hs:
                c = [j for j in range(n) if hd[j] == hh]
                if not c: return None
                pos.append(rng.choice(c))
            for j in sorted(pos, reverse=True): seq.insert(j, t)
        else:
            pos = []
            for hh in hs:
                c = [j for j in range(n) if hd[j] == hh and seq[j] == t]
                if not c: return None
                pos.append(rng.choice(c))
            if len(set(pos)) < 3: return None
            for j in sorted(pos, reverse=True): del seq[j]
    elif m < 0.93:  # Weiche (2 S) oder Boxengasse (3 S) gegen Geraden gleicher Richtung tauschen
        W = [j for j in range(n) if seq[j] in ('WL', 'WR', 'PIT')]
        if not W: return None
        w = rng.choice(W); k = U[seq[w]] // 12
        SS = [j for j in range(n - k + 1) if all(seq[j + q] == 'S' and hd[j + q] == hd[w] for q in range(k))]
        SS = [j for j in SS if j > w + 1 or j + k < w]
        if not SS: return None
        s2 = rng.choice(SS); tok = seq[w]
        if w < s2: seq[s2:s2 + k] = [tok]; seq[w:w + 1] = ['S'] * k
        else: seq[w:w + 1] = ['S'] * k; seq[s2:s2 + k] = [tok]
    else:  # zwei K1/30 gleicher Richtung nebeneinander <-> K1
        i = rng.randrange(n)
        if seq[i][:-1] == 'K1': seq[i:i + 1] = ['K130' + seq[i][-1]] * 2
        elif i + 1 < n and seq[i][:-1] == 'K130' and seq[i + 1] == seq[i]: seq[i:i + 2] = ['K1' + seq[i][-1]]
        else: return None
    if not valid(seq): return None
    return seq

def best_rot(seq):
    best = (-1e18, 0, None)
    for rot in (0, 30, 60, 90, 120, 150):
        res = evaluate(seq, rot); sc = score(seq, res)
        if sc > best[0]: best = (sc, rot, res)
    return best

def improve(seq, rng, iters=1500, T0=300.0):
    cur = list(seq); csc, crot, cres = best_rot(cur); best = (csc, cur, crot, cres)
    for it in range(iters):
        T = T0 * (1 - it / iters) + 1
        nxt = mutate(cur, rng)
        if not nxt: continue
        sc, rot, res = best_rot(nxt)
        if sc > csc or rng.random() < math.exp((sc - csc) / T):
            cur, csc, crot, cres = nxt, sc, rot, res
            if sc > best[0]: best = (sc, list(nxt), rot, res)
    return best
