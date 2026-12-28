"""Kurzer Film in der 3D-Bahn: Startaufstellung, Flug über Rot, Cockpit, Unfall auf der Brücke. Für den Artikel, hat mit der Fahrsimulation nichts zu tun.
film.py ORDNER [--bilder 0,60,120] [--breite 1280] [--von 0] [--bis 999] [--motor CYCLES] [--marken: statt Bildern Zeichenlisten für Fahrspuren und Autos]
Wege, Kamera und Cockpit sind gestellt. Nur der Sturz von Rot ist gerechnet: ein starrer Körper mit Schwerkraft, Stößen und Reibung (sturz())."""
import sys, os, json, math; import numpy as np, szene as S; from scipy.interpolate import PchipInterpolator as Pch; from scipy.spatial import cKDTree
from mathutils import Matrix, Vector, Quaternion
bpy, L = S.bpy, S.L; o_ = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
TAKT = 24; T0, TS, TE = 2.7, 10.2, 16.8; DAUER = int(TE * TAKT)           # Losfahren, Stoß, Ende (Filmsekunden)
HELL = .362 * L; STOSS = HELL - .1275                                      # Mitte von Hellblau auf Weiche 2, Mitte von Rot beim Stoß (m ab Zähllinie)

# ------------------------------------------------------------------ Fahrt: Weg in m ab Zähllinie über der Filmzeit
def weg(start, stuetzen):
    t, x = zip(*[(0., start), (T0, start), *stuetzen]); f = Pch(t, x); return lambda u: float(f(min(max(u, 0), t[-1])))
ROT = weg(-.055 * L, [(3.3, -.40), (4.2, .02), (5.4, .72), (6.6, 1.47), (7.8, 2.22), (8.6, 2.60), (9.5, 2.86), (TS, STOSS)])
WEGE = {2: (ROT, .05), 6: (weg(-.015 * L, [(3.1, -.04), (4.0, .46), (5.2, 1.36), (6.6, 2.45), (7.5, 3.06), (7.9, HELL)]), .05),
        5: (weg(-.025 * L, [(3.3, -.15), (4.3, .22), (6., .95), (8., 1.75), (9.7, 2.25), (10.6, 2.42), (11.2, 2.45)]), -.05),
        1: (weg(-.070 * L, [(3.5, -.55), (4.6, -.15), (6.5, .62), (8.5, 1.35), (10.2, 1.85), (11.2, 1.98)]), -.05)}

def lage(m, quer, h=0.):
    """Auto auf der Bahn als Matrix in Blender-Maßen"""
    x, v = S.ort((m + S.ZAEHLER) % L, quer, h); v = Vector(S.bl(v)); hoch = Vector((0, 0, 1)); links = hoch.cross(v).normalized(); hoch = v.cross(links); M = Matrix((v, links, hoch)).transposed().to_4x4(); M.translation = Vector(S.bl(x)); return M

# ------------------------------------------------------------------ Sturz: Punkte auf der Karosserie gegen Fahrbahn und Boden
def flaechen():
    M = np.array([S.bl(p) for p in S.MITTE]); hoch = M[:, 2] > .034; return [(cKDTree(M[w][:, :2]), M[w][:, 2]) for w in (~hoch, hoch)]
FL = flaechen()
def sturz(nr, M, v, w, dauer, dt=1 / 12000, masse=.07):
    """Startlage, Tempo (m/s) und Drehung (1/s) in Blender-Achsen -> Zeiten, Orte, Drehungen in Weltzeit"""
    q = np.array(S.FORM[nr]['schnitte']); K = [(x, s * b * f, z) for x, b, u, sch, ob, wo in q[[0, 2, 4, 6, 8, len(q) - 1] if len(q) > 8 else slice(None)] for s in (-1, 1) for f, z in ((1., u if abs(x) > .05 else 0.), (1., sch), (.6, ob))]
    K = np.array(K); sp = np.array([0, 0, .012]); K = K - sp; a, b, c = .134, .058, .030; I = masse / 12 * np.array([b * b + c * c, a * a + c * c, a * a + b * b]); x = np.array(M @ Vector(sp)); R = np.array(M.to_3x3()); v, w = np.array(v, float), np.array(w, float); aus = []
    for i in range(int(dauer / dt)):
        r = K @ R.T; p = r + x; u = v + np.cross(w, r); F = np.zeros_like(p); boden = np.zeros(len(p))
        for baum, h in FL:
            d, j = baum.query(p[:, :2]); auf = (d < .115) & (p[:, 2] < h[j]) & (p[:, 2] > h[j] - .012); boden = np.where(auf, h[j], boden)
        tief = boden - p[:, 2]; k = tief > 0
        if k.any():
            n = np.maximum(900. * tief[k] - 1.1 * u[k, 2], 0.); F[k, 2] = n; tang = u[k, :2]; g = np.linalg.norm(tang, axis=1)[:, None]; F[k, :2] = -.42 * n[:, None] * tang / np.maximum(g, .02)
        v = v + (F.sum(0) / masse + (0, 0, -9.81)) * dt; m = np.cross(r, F).sum(0); wl = R.T @ w; w = w + R @ ((R.T @ m - np.cross(wl, I * wl)) / I) * dt; w *= 1 - .35 * dt; x = x + v * dt
        W = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]]); R = R + W @ R * dt
        if i % 20 == 0: U, _, Vt = np.linalg.svd(R); R = U @ Vt
        if i % 12 == 0: aus.append((i * dt, x - R @ sp, R.copy()))
    return aus

def lies_bahn(A):
    t = np.array([a[0] for a in A]); X = np.array([a[1] for a in A]); Q = [Matrix(a[2].tolist()).to_quaternion() for a in A]
    def f(u):
        u = min(max(u, 0), t[-1]); i = min(int(np.searchsorted(t, u, 'right')) - 1, len(t) - 2); k = (u - t[i]) / (t[i + 1] - t[i]); M = Q[i].slerp(Q[i + 1], k).to_matrix().to_4x4(); M.translation = Vector(X[i] * (1 - k) + X[i + 1] * k); return M
    return f

# Weltzeit nach dem Stoß: erst Zeitlupe, dann allmählich schneller
WELT = Pch([0, .25, 1.6, 3.2, 4.6, 7.], [0, .020, .185, .47, 1.10, 2.6])
def rechne_sturz():
    M = lage(STOSS, .05); vor, links = np.array(M.to_3x3().col[0]), np.array(M.to_3x3().col[1]); hoch = np.array([0, 0, 1.])
    rot = sturz(2, M, .62 * vor - .62 * links + 1.05 * hoch, 13. * links - 9. * vor - 4. * hoch, 2.7)
    H = lage(HELL, .05); hell = sturz(6, H, .80 * vor + .10 * links + .15 * hoch, 2.5 * links + 5.5 * hoch, 2.7, masse=.065); return lies_bahn(rot), lies_bahn(hell)

# ------------------------------------------------------------------ Cockpit für Rot (Auto-Achsen: x vorn, y links, z hoch)
AUGE = np.array([-.0225, .0070, .0303])
def cockpit(leer):
    lp = lambda x, y, z: (x, z, -y); teile = []; dunkel = S.stoff('Armaturenbrett', (.02, .02, .022), .6); rot = S.stoff('Innenrot', (.35, .012, .01), .45); chrom = S.stoff('Chrom innen', (.6, .6, .6), .2, 1.); leder = S.stoff('Handschuh', (.52, .40, .25), .7); weiss = S.stoff('Helmweiß', (.75, .73, .70), .3, klar=1.); schwarz = S.stoff('Lenkrad', (.012, .012, .012), .5)
    def dazu(o): o.parent = leer; teile.append(o); return o
    dazu(S.kasten('Brett', lp(.0005, 0, .0225), (.007, .0030, .034), dunkel, 0, .0006)); dazu(S.kasten('Rücken', lp(-.0335, .007, .021), (.003, .013, .011), rot, 0, .001)); dazu(S.kasten('Kabinenboden', lp(-.014, 0, .0105), (.040, .001, .046), dunkel, 0, 0))
    for v in (-1, 1): dazu(S.leitung('A-Säule', [lp(.0050, v * .0180, .0240), lp(-.0030, v * .0168, .0292), lp(-.0118, v * .0148, .0337)], .00042, rot))
    dazu(S.leitung('Dachholm', [lp(-.0118, y, z) for y, z in ((-.0150, .0335), (-.0110, .0346), (-.0050, .0352), (.0050, .0352), (.0110, .0346), (.0150, .0335))], .00045, rot))
    dazu(S.kasten('Spiegel', lp(-.0085, -.001, .0322), (.0005, .0013, .0056), S.stoff('Spiegelglas', (.8, .8, .8), .03, 1.), 0, .0002)); dazu(S.leitung('Spiegelfuß', [lp(-.0083, -.001, .0326), lp(-.0095, -.001, .0338), lp(-.0116, -.001, .0349)], .00016, dunkel)); ziffer = S.stoff('Anzeige', (.9, .75, .45), leuchtet=1.3)
    for y in (.0105, .0068, .0031):
        bpy.ops.mesh.primitive_cylinder_add(radius=.00125, depth=.0004, vertices=28, location=(-.0032, y, .0229), rotation=(0, math.pi / 2, 0)); o = bpy.context.object; o.data.materials.append(dunkel); dazu(o)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(-.0036, y + .0003, .0231), rotation=(.7 + 90 * y, 0, 0)); o = bpy.context.object; o.scale = (.0002, .00018, .0015); o.data.materials.append(ziffer); dazu(o)
    rad = bpy.data.objects.new('Lenkung', None); bpy.context.scene.collection.objects.link(rad); rad.location = (-.0080, .0070, .0236); rad.rotation_mode = 'QUATERNION'; dazu(rad)
    bpy.ops.mesh.primitive_torus_add(major_radius=.0046, minor_radius=.00042, major_segments=48, minor_segments=12, location=(0, 0, 0)); o = bpy.context.object; o.data.materials.append(schwarz); bpy.ops.object.shade_smooth(); o.parent = rad; teile.append(o)
    for w in (0., math.pi / 2, math.pi): bpy.ops.mesh.primitive_cube_add(size=1, location=(-.0022 * math.sin(w), .0022 * math.cos(w), 0), rotation=(0, 0, w)); o = bpy.context.object; o.scale = (.0009, .0044, .0003); o.data.materials.append(chrom); o.parent = rad; teile.append(o)
    anzug = S.stoff('Rennanzug', (.05, .10, .32), .8)
    def ei(ort, mass, st, dreh=(0, 0, 0)): bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=18, ring_count=12, location=ort, rotation=dreh); o = bpy.context.object; o.scale = mass; o.data.materials.append(st); bpy.ops.object.shade_smooth(); o.parent = rad; teile.append(o)
    for v in (-1, 1):                                                       # Kranz liegt in der Ebene x, y; z zeigt zum Fahrer
        for j in range(4): w = v * (math.radians(72) - .20 * (j - 1.5)); ei((.0047 * math.cos(w), .0047 * math.sin(w), .00015), (.00042, .00095, .00062), leder, (0, 0, w + math.pi / 2 * 0))
        w = v * math.radians(74); ei((.0052 * math.cos(w), .0054 * math.sin(w), .0007), (.0013, .0009, .0007), leder, (0, 0, w * .2)); ei((.0036 * math.cos(w * .8), .0040 * math.sin(w * .8), .0007), (.0008, .0004, .0004), leder, (0, 0, w))
        o = S.leitung('Arm', [lp(.0014, v * .0054, .0009), lp(-.0030, v * .0068, .0032), lp(-.0095, v * .0075, .0075)], .0012, anzug); o.parent = rad; teile.append(o)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=32, ring_count=20, location=AUGE.tolist()); helm = bpy.context.object; helm.name = 'Helm Rot'; helm.scale = (.0052, .0045, .0047); helm.data.materials.append(weiss); bpy.ops.object.shade_smooth(); dazu(helm)
    m = bpy.data.materials['Scheibe 2']; m.surface_render_method = 'BLENDED'; b = next(x for x in m.node_tree.nodes if x.type == 'BSDF_PRINCIPLED'); return helm, rad, b

def funken(M, zahl=34):
    R = np.random.default_rng(8); st = S.stoff('Funke', (1., .62, .22), leuchtet=30.); vor, links = np.array(M.to_3x3().col[0]), np.array(M.to_3x3().col[1]); ort0 = np.array(M @ Vector((.068, 0, .010))); L_ = []
    for i in range(zahl): bpy.ops.mesh.primitive_uv_sphere_add(radius=float(R.uniform(.0004, .0009)), segments=8, ring_count=6); o = bpy.context.object; o.name = 'Funke'; o.data.materials.append(st); L_.append((o, R.uniform(-.3, 1.3) * vor + R.normal(0, .75) * links + np.array([0, 0, R.uniform(.2, 1.5)]), R.uniform(.08, .26)))
    def wo(w):
        for o, v, lang in L_: o.location = (ort0 + v * w + (0, 0, -4.9 * w * w)).tolist(); yield o, 0 < w < lang
    return L_, wo
def abschluss():
    """Wand links neben der Balkontür und Nacht dahinter: Dorthin schaut das iPhone nie"""
    wand = bpy.data.materials['Wand']; S.netz('Wand links vorn', [(-1.40, 0, 1.53), (-1.40, 0, 4), (-1.40, 2.5, 4), (-1.40, 2.5, 1.53)], [(0, 1, 2, 3)], wand); S.netz('Sturz', [(-1.15, 2.08, .36), (-1.40, 2.08, 1.53), (-1.40, 2.5, 1.53), (-1.15, 2.5, .36)], [(0, 1, 2, 3)], wand)
    S.netz('Nacht', [(-1.72, -.1, -.2), (-1.72, -.1, 1.9), (-1.72, 2.6, 1.9), (-1.72, 2.6, -.2)], [(0, 1, 2, 3)], S.stoff('Nacht', (.10, .14, .24), .9, leuchtet=.02)); S.kasten('Fußleiste vorn', (-1.392, .031, 2.76), (.015, .062, 2.46), bpy.data.materials['Fußleiste'])

# ------------------------------------------------------------------ Christbaum als Ganzes: die Zweige der Szene sind nur für den Blick des iPhones gebaut
def tanne(fuss, hoehe=1.75, breit=.52, zahl=150):
    R = np.random.default_rng(3); E, F, M = [], [], []; nadel = [S.stoff('Tanne', (.045, .11, .045), .6), S.stoff('Tanne hell', (.08, .16, .06), .6)]; holz = S.stoff('Stamm', (.10, .055, .03), .8); fuss = np.array(fuss, float); teile = [S.walze('Stamm', fuss + (0, hoehe / 2, 0), .016, hoehe, holz)]
    kugeln = [S.stoff('Kugel rot', (.5, .015, .015), .12, 1.), S.stoff('Kugel gold', (.62, .42, .16), .10, 1.), S.stoff('Kugel silber', (.6, .6, .62), .12, 1.)]; licht = S.stoff('Lichterkette', (1., .70, .34), leuchtet=9.)
    for i in range(zahl):
        k = (i + .5) / zahl; y = .22 + (hoehe - .24) * k; l = breit * (1 - k) ** .85 * R.uniform(.82, 1.08) + .03; w = i * 2.39996 + R.uniform(-.2, .2); r = np.array([math.cos(w), 0, math.sin(w)]); spitze = fuss + (0, y, 0) + r * l + (0, -.20 * l, 0); wurzel = fuss + (0, y + .03, 0); q = np.cross(r, (0, 1, 0))
        for ast in range(5):
            if ast == 0: a, e = wurzel, spitze
            else: a = wurzel + (spitze - wurzel) * (.30 + .14 * ast); e = a + (r * .5 + q * (1 if ast % 2 else -1) * .8) * l * (.42 - .06 * ast)
            m = int(np.linalg.norm(e - a) * 620) + 4; t = R.uniform(0, 1, m); c = a + (e - a) * t[:, None]; d = (e - a) / np.linalg.norm(e - a); s_ = np.cross(d, R.normal(size=(m, 3))); s_ /= np.linalg.norm(s_, axis=1)[:, None]; g = (d * .55 + s_) * R.uniform(.016, .026, m)[:, None]; b = np.cross(g, s_); b = b / np.maximum(np.linalg.norm(b, axis=1), 1e-9)[:, None] * .0011
            for j in range(m): z = len(E); E.extend([c[j] - b[j], c[j] + b[j], c[j] + g[j]]); F.append((z, z + 1, z + 2)); M.append(int(R.random() < .3))
        if i % 3 == 0 and k < .93: teile.append(S.kugel('Schmuck', spitze - (0, .028, 0), .021 * R.uniform(.8, 1.1), kugeln[i // 3 % 3]))
        if i % 2 == 0: teile.append(S.kugel('Licht', wurzel + (spitze - wurzel) * R.uniform(.7, .95) + (0, .012, 0), .0050, licht))
    teile.append(S.netz('Tannennadeln', E, F, nadel, index=M)); return teile
NAH = ('Ast', 'Nadeln', 'Goldkugel', 'Kappe', 'Silberkugel', 'Faden', 'Kerze', 'Flamme')

# ------------------------------------------------------------------ Kamera
def weich(t, a, b): k = min(max((t - a) / (b - a), 0), 1); return k * k * (3 - 2 * k)
def misch(p, q, k): return np.asarray(p, float) * (1 - k) + np.asarray(q, float) * k
def blick(o, z, rolle=0.):
    v = Vector(z) - Vector(o); M = v.to_track_quat('-Z', 'Y').to_matrix().to_4x4() @ Matrix.Rotation(rolle, 4, 'Z'); M.translation = Vector(o); return M
def iphone(): S.stelle_kamera(S.P); bpy.context.view_layer.update(); M = bpy.context.scene.camera.matrix_world.copy(); return M, S.P[0] / S.B * 36.

def kamera(t, rot, IP):
    """Filmzeit -> Matrix, Brennweite (36 mm breit), Blende, Schärfepunkt"""
    if t < TS:
        m = ROT(t); M = lage(m, .05); wo = lambda *p: np.array(M @ Vector(p)); a = math.radians(38 + 142 * weich(t, .0, 3.6)); r = .185 - .02 * weich(t, 0, 2) + .025 * weich(t, 3, 4.6); h = .030 + .062 * weich(t, .4, 3.4) + .055 * weich(t, 4.2, 5.6) - .062 * weich(t, 6.0, 7.2)
        nah = wo(r * math.cos(a), r * math.sin(a), h); folgt = np.array(lage(m - .19 - .03 * weich(t, 4.5, 5.6), .05 - .035 * weich(t, 4.6, 6.), h).translation); k1 = weich(t, 2.9, 4.0); o = misch(nah, folgt, k1); ziel = misch(wo(.0, 0, .016), np.array(lage(m + .13, .03, .012).translation), k1); brenn = 27 - 5 * weich(t, 2.8, 4.4)
        k2 = weich(t, 7.05, 8.05)                                            # von hinten durch die Heckscheibe auf den Fahrersitz
        if k2 > 0:
            innen = wo(*AUGE); tor = wo(-.075, .004, .043); b1 = misch(o, tor, weich(k2, 0, .72)); o = misch(b1, innen, weich(k2, .5, 1.)); vorn = np.array(lage(m + .30, .045, .020).translation); ziel = misch(ziel, vorn, weich(k2, .1, .9)); brenn = brenn - 4.5 * k2
            if t > 8: o = o + np.array(M.to_3x3() @ Vector((0, .0002 * math.sin(t * 31), .00022 * math.sin(t * 43))))
        d = float(np.linalg.norm(wo(.0, 0, .016) - o)); return blick(o, ziel), brenn, (5.6 if k2 < .3 else 0), d
    u = t - TS; M = rot(float(WELT(u))); P_ = np.array(M @ Vector((0, 0, .012))); a = np.array([.43, .015, .172]); b = np.array([.335, -.185, .105]); o = misch(a, b, weich(u, .5, 3.0)); ziel = P_ * .8 + np.array(lage(HELL, .05, .01).translation) * .2 * (1 - weich(u, .3, 1.6)) + P_ * .2 * weich(u, .3, 1.6); K = blick(o, ziel, .05 * math.sin(u * 60) * math.exp(-6 * u)); f = 25.
    k = weich(u, 3.4, 5.3)
    if k > 0:                                                               # hinauf zu dem Platz, an dem das iPhone hängt
        E, fe = IP; q = K.to_quaternion().slerp(E.to_quaternion(), k); p = misch(o, np.array(E.translation), k) + np.array([0, 0, .12 * math.sin(k * math.pi)]); K = q.to_matrix().to_4x4(); K.translation = Vector(p); f = f + (fe - f) * k
    return K, f, (4. if k < .05 else 0), float(np.linalg.norm(P_ - np.array(K.translation)))

# ------------------------------------------------------------------ Einblendungen: Fahrspuren und Autos als Zeichenliste. Sie kommen aus dem Modell, nicht vom Netz: Das kennt nur den Blick des iPhones
NAMEN = {1: ('Dunkelblau', 'dunkelblau'), 2: ('Rot', 'rot'), 5: ('Weiß', 'weiss'), 6: ('Hellblau', 'hellblau')}
def marken(t, A, breite):
    Sz = bpy.context.scene; g = bpy.context.evaluated_depsgraph_get(); c = Sz.camera.evaluated_get(g); C_ = c.matrix_world.copy(); inv = C_.inverted(); auge = C_.translation; f = c.data.lens / 36. * breite; h = breite * 9 / 16; Z = []
    def pro(p): q = inv @ Vector(p); return (breite / 2 + f * q.x / -q.z, h / 2 - f * q.y / -q.z, -q.z) if q.z < -.004 else None
    def frei(p, tol=.004):                                                  # sieht die Kamera den Punkt? Durch Scheiben geht der Blick hindurch
        v = Vector(p) - auge; d = v.length; v = v / d; o = auge + v * .002; rest = d - .002; tol = tol + .008 * d
        for _ in range(8):
            ok, wo, _, i, obj, _ = Sz.ray_cast(g, o, v)
            if not ok or (wo - o).length > rest - tol: return True
            m = obj.data.materials[obj.data.polygons[i].material_index].name if obj.type == 'MESH' and i < len(obj.data.polygons) and obj.data.materials else ''
            if not (m.startswith('Scheibe') or m.startswith('Funke') or m.startswith('Helm')): return False
            rest -= (wo - o).length + .0006; o = wo + v * .0006
        return False
    def streifen(orte, farbe, deck, halb, mind):                            # Band auf der Fahrbahn, in der Ferne als dünne Linie
        zug = []; vor = None
        def fertig():
            if len(zug) > 1: Z.append(['linie', farbe, deck, mind, [q[:2] for q in zug]])
            zug.clear()
        for m, quer in orte:
            x, v = S.ort((m + S.ZAEHLER) % L, quer, .0012); p = S.bl(x); a = pro(p); ok = a is not None and -200 < a[0] < breite + 200 and -200 < a[1] < h + 200 and frei(p)
            if not ok: fertig(); vor = None; continue
            b = 2 * halb * f / a[2]; q = (round(a[0], 1), round(a[1], 1))
            if b > mind * 1.3:
                k = np.cross(v, (0, 1, 0)); k = S.bl(k / np.linalg.norm(k)) * halb * min(1., 13. / b); e = (pro(p + k), pro(p - k))
                if vor and vor[1] and all(e) and all(vor[1]): Z.append(['flaeche', farbe, deck, [[round(w, 1) for w in z[:2]] for z in (vor[1][0], e[0], e[1], vor[1][1])]])
                if zug: zug.append(q); fertig()
                vor = (q, e)
            else:
                if vor and not zug: zug.append(vor[0])
                zug.append(q); vor = (q, None)
        fertig()
    n = 700
    for quer, farbe in ((-.05, 'aussen'), (.05, 'innen')): streifen([(j * L / n, quer) for j in range(n + 1)], farbe, .60, .0016, 1.8)
    for nr in (5, 1, 6, 2):
        M = A[nr].evaluated_get(g).matrix_world; name, farbe = NAMEN[nr]; ab = nr == 2 and t >= TS; drin = nr == 2 and 7.6 < t < TS; steht = nr == 6 and t > 7.9; m = WEGE[nr][0](t)
        if not ab and not steht: streifen([(m + (.004 if not drin else .10) + j * .010, .05 if nr in (2, 6) else -.05) for j in range(48)], farbe, .95, .0021, 3.4)
        if drin: continue
        mitte = M @ Vector((0, 0, .015)); a = pro(mitte)
        if a is None or not (30 < a[0] < breite - 30 and 20 < a[1] < h - 20) or S.sichtbar(A[nr]) < .2: continue
        if ab: Z.append(['kreis', farbe, a[0], a[1], max(.080 * f / a[2], 15.)])
        else:
            zug = []
            for j in range(73):
                w = j / 72 * 2 * math.pi; p = M @ Vector((.088 * math.cos(w), .060 * math.sin(w), .0015)); q = pro(p)
                if q and frei(p, .006): zug.append((round(q[0], 1), round(q[1], 1)))
                else:
                    if len(zug) > 1: Z.append(['ring', farbe, 3.2, zug])
                    zug = []
            if len(zug) > 1: Z.append(['ring', farbe, 3.2, zug])
        o = pro(M @ Vector((0, 0, .044))) if not ab else (a[0], a[1] - max(.080 * f / a[2], 15.)); Z.append(['schild', farbe, o[0], o[1], '%d %s' % (nr, name) + (', abgeflogen' if ab and t > TS + .5 else ', ohne Strom' if steht else '')])
    return Z

# ------------------------------------------------------------------ Bild: feste Belichtung mit weichen Übergängen, Tonkurve wie das iPhone
import kamerabild as C, cv2
def entwickle(M, bel, rausch, R):
    M = np.maximum(M * C.FARBE, 0) * 2. ** bel; glanz = np.maximum(M - 1.2, 0); M = M + .10 * cv2.GaussianBlur(np.minimum(glanz, 12), (0, 0), M.shape[1] / 160) + .05 * cv2.GaussianBlur(np.minimum(glanz, 12), (0, 0), M.shape[1] / 45); l = np.maximum(M @ C.LUM, 1e-5); v = np.clip(M * (np.exp2(np.interp(np.log2(l), C.KX, C.KY)) / l)[..., None], 0, 1)
    v = np.where(v <= .0031308, 12.92 * v, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055) * 255; h, w = v.shape[:2]; y, x = np.mgrid[-1:1:h * 1j, -1:1:w * 1j]; v = v * (1 - .20 * np.clip(x * x * .7 + y * y * .5, 0, 1))[..., None]; return np.clip(v + R.normal(0, rausch, v.shape), 0, 255).astype(np.uint8)

if __name__ == '__main__':
    ziel = sys.argv[1]; os.makedirs(ziel, exist_ok=True); breite = o_('--breite', 1280); motor = o_('--motor', 'CYCLES'); A = S.baue(); helm, rad, glas = cockpit(A[2]); rot, hell = rechne_sturz(); IP = iphone(); baum = tanne((1.42, 0, 1.02)); abschluss(); FU, funke_wo = funken(lage(STOSS, .05)); nahe = [o for o in bpy.data.objects if o.name.split('.')[0] in NAH]; Sz = bpy.context.scene; cam = Sz.camera; cam.rotation_mode = 'QUATERNION'; cam.data.sensor_fit = 'HORIZONTAL'; cam.data.clip_start = .0012; cam.data.clip_end = 20
    decke = o_('--decke', .60); LI = {k: (v * decke if k.startswith('Decke') else v) for k, v in C.K['lampen'].items()}; LI.update({'Auto 1': 3., 'Auto 2': 3.5, 'Auto 5': 8., 'Auto 6': 14., 'eigen': .3})
    def pose(n, t):
        if n == 2 and t >= TS: return rot(float(WELT(t - TS)))
        if n == 6 and t >= TS: return hell(float(WELT(t - TS)))
        f, q = WEGE[n]; return lage(f(t), q)
    def setze(o, M, bild): o.location = M.translation; o.keyframe_insert('location', frame=bild); q = M.to_quaternion(); q = -q if bild and q.dot(o.rotation_quaternion) < 0 else q; o.rotation_quaternion = q; o.keyframe_insert('rotation_quaternion', frame=bild)
    for x in A.values(): x.rotation_mode = 'QUATERNION'
    schnitt = math.ceil(TS * TAKT); n = DAUER
    for i in range(n):                                                      # Schlüsselbilder für alles, was sich bewegt; dazwischen verwischt Blender
        t = i / TAKT; [setze(A[k], pose(k, t), i) for k in A]; K, f, bl_, d = kamera(t, rot, IP); setze(cam, K, i); cam.data.lens = f; cam.data.keyframe_insert('lens', frame=i)
        m = ROT(t); v1, v2 = lage(m, .05).to_3x3().col[0], lage(m + .12, .05).to_3x3().col[0]; kr = math.atan2(v1.x * v2.y - v1.y * v2.x, v1.dot(v2)); rad.rotation_quaternion = Quaternion((0, 1, 0), math.radians(-62)) @ Quaternion((0, 0, 1), 1.5 * kr if t < TS else 1.2); rad.keyframe_insert('rotation_quaternion', frame=i)
        if -2 / TAKT < t - TS < 3.4: [o.keyframe_insert('location', frame=i) for o, an in funke_wo(float(WELT(max(t - TS, 0))))]
    for o in [*A.values(), cam, rad]: [setattr(p, 'interpolation', 'LINEAR') for p in S.linien(o)]
    for p in S.linien(cam):                                                 # am Schnitt kein Verwischen zwischen zwei Standorten
        if p.co.x == schnitt - 1: p.interpolation = 'CONSTANT'
    r = Sz.render; r.engine = motor; r.resolution_x, r.resolution_y, r.resolution_percentage = breite, breite * 9 // 16, 100; r.use_motion_blur = True; r.motion_blur_shutter = .45; r.motion_blur_position = 'START'; r.use_persistent_data = True; r.image_settings.file_format = 'OPEN_EXR'; r.image_settings.color_depth = '16'
    if motor == 'CYCLES': c = Sz.cycles; c.device = 'GPU'; c.samples = o_('--proben', 24); c.use_denoising = True; c.denoising_use_gpu = '--cpu' not in sys.argv; c.denoising_prefilter = 'FAST'; c.use_adaptive_sampling = True; c.adaptive_threshold = .04; c.max_bounces = 4; c.caustics_reflective = False
    else: e = Sz.eevee; e.taa_render_samples = o_('--proben', 24); e.use_raytracing = True; e.use_shadows = True; e.shadow_ray_count = 2
    liste = [int(x) for x in o_('--bilder', '').split(',') if x] or range(o_('--von', 0), min(o_('--bis', 9999), n)); print('Bilder', n, 'Schnitt', schnitt, flush=True); import time
    for i in liste:
        t = i / TAKT; aus = os.path.join(ziel, '%04d' % i); z0 = time.time()
        if os.path.exists(aus + ('.json' if '--marken' in sys.argv else '.png')) and '--neu' not in sys.argv: continue
        L_ = dict(LI)
        if t > 7.75: L_['Auto 6'] = 14. * (.0 if t > 8.0 else .35)           # auf der Weiche ohne Strom geht das Licht aus
        if t >= TS + .15: L_['Auto 2'] = 0.
        S.setze_licht(L_); K, f, blende, d = kamera(t, rot, IP); hinein = 1 - weich(t, 7.2, 7.85) if t < TS else 1.; glas.inputs['Alpha'].default_value = .05 + .50 * hinein; helm.hide_render = 7.72 < t < TS; innen_ = t < TS + 3.4; [setattr(o, 'hide_render', innen_) for o in nahe]; sicht = {o.name: 0 < float(WELT(max(t - TS, 0))) < lang and t > TS for o, v, lang in FU}; [setattr(o, 'hide_render', not sicht[o.name]) for o, v, lang in FU]
        cam.data.dof.use_dof = blende > 0; cam.data.dof.focus_distance = d; cam.data.dof.aperture_fstop = blende * 14 or 8
        if '--marken' in sys.argv:
            for o in Sz.objects: o.hide_viewport = o.hide_render
            Sz.frame_set(i, subframe=.22); json.dump(marken(t + .22 / TAKT, A, breite), open(aus + '.json', 'w')); continue
        r.filepath = aus + '.exr'; Sz.frame_set(i); bpy.ops.render.render(write_still=True); M = S.lies(aus + '.exr'); cv2.imwrite(aus + '.png', entwickle(M, o_('--bel', .55), .8, np.random.default_rng(i))); print(i, '%.1f s' % (time.time() - z0), flush=True)
