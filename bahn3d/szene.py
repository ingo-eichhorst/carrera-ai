"""3D-Abbild der Carrera-Bahn in Blender: Zimmerecke, Bahn wie gebaut, Autos, Christbaum. Maße in m, x rechts, y hoch, z zur Kamera (wie im Streckenplan).
Jede Lampe ist einzeln schaltbar; rendere() liefert ein lineares Bild, die Mischung der Lampen und die Kamera-Tonkurve kommen danach (kamerabild.py)."""
import bpy, json, math, os, sys, numpy as np
os.environ['OPENCV_IO_ENABLE_OPENEXR'] = '1'
import cv2
H = os.path.dirname(os.path.abspath(__file__)); T = lambda n: os.path.join(H, 'texturen', n); V = lambda n: os.path.join(H, 'vorlage', n); OBEN = .018
D = json.load(open(os.path.join(H, '..', 'rundenzaehler', 'strecke.json'))); G = json.load(open(V('gemessen.json'))); L, N = D['L'], len(D['s'])
QUER = np.array(D['quer']); MITTE = np.array(D['mitte']) + (0, OBEN, 0) + np.array(G['delta'])[:, None] * QUER; BOX = np.array([.05 if b is None else b for b in D['boxspur']]); FAKTOR = json.load(open(V('material-faktor.json'))) if os.path.exists(V('material-faktor.json')) else {}; ZAEHLER = D['zaehler']; WEICHEN = D['weichen']
P = np.array(G['p']); B, HO = 960, 720; RAND = 1.12                      # RAND: etwas größer rechnen, die Linsenverzeichnung schneidet danach zu
bl = lambda X: np.asarray(X, float)[..., [0, 2, 1]] * (1, -1, 1)         # Plan -> Blender

# ------------------------------------------------------------------ Werkzeuge
def stoff(name, farbe=(.5, .5, .5), rau=.5, metall=0., bild=None, metallbild=None, hoehe=None, buckel=0., leuchtet=0., klar=0., wiederholen=False, rauschen=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True; k, l = m.node_tree.nodes, m.node_tree.links; b = next(x for x in k if x.type == 'BSDF_PRINCIPLED')
    fk = np.array(FAKTOR.get(name, [1, 1, 1]))[::-1]; farbe = tuple(np.clip(np.array(farbe) * fk, 0, .92)); b.inputs['Base Color'].default_value = (*farbe, 1); b.inputs['Roughness'].default_value = rau; b.inputs['Metallic'].default_value = metall
    if klar: b.inputs['Coat Weight'].default_value = klar; b.inputs['Coat Roughness'].default_value = .06
    if leuchtet: b.inputs['Emission Color'].default_value = (*farbe, 1); b.inputs['Emission Strength'].default_value = leuchtet
    def lade(datei, roh):
        t = k.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(datei, check_existing=True); t.image.colorspace_settings.name = 'Non-Color' if roh else 'sRGB'; t.extension = 'REPEAT' if wiederholen else 'EXTEND'; t.interpolation = 'Cubic'; return t
    if bild:
        t = lade(bild, False).outputs['Color']
        if name in FAKTOR: v = k.new('ShaderNodeVectorMath'); v.operation = 'MULTIPLY'; v.inputs[1].default_value = tuple(fk); l.new(t, v.inputs[0]); t = v.outputs[0]
        l.new(t, b.inputs['Base Color'])
    if metallbild:
        t = lade(metallbild, True); l.new(t.outputs['Color'], b.inputs['Metallic']); r = k.new('ShaderNodeMapRange'); r.inputs['To Min'].default_value = rau; r.inputs['To Max'].default_value = .28; l.new(t.outputs['Color'], r.inputs['Value']); l.new(r.outputs['Result'], b.inputs['Roughness'])
    if hoehe or rauschen:
        u = k.new('ShaderNodeBump'); u.inputs['Strength'].default_value = buckel or .25; u.inputs['Distance'].default_value = .002
        if hoehe: l.new(lade(hoehe, True).outputs['Color'], u.inputs['Height'])
        else: q = k.new('ShaderNodeTexNoise'); q.inputs['Scale'].default_value = rauschen; q.inputs['Detail'].default_value = 6; l.new(q.outputs[0], u.inputs['Height'])
        l.new(u.outputs['Normal'], b.inputs['Normal'])
    return m

def netz(name, ecken, flaechen, stoffe, uv=None, index=None, glatt=False, plan=True):
    me = bpy.data.meshes.new(name); me.from_pydata((bl(ecken) if plan else np.asarray(ecken, float)).tolist(), [], [list(map(int, f)) for f in flaechen]); 
    for s in stoffe if isinstance(stoffe, (list, tuple)) else [stoffe]: me.materials.append(s)
    if uv is not None:
        u = me.uv_layers.new(name='uv'); u.data.foreach_set('uv', np.asarray(uv, float)[[i for f in flaechen for i in f]].ravel())
    if index is not None: me.polygons.foreach_set('material_index', np.asarray(index, int))
    if glatt: me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.validate(); me.update(); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o

def band(name, i, innen, aussen, stoffe, uv, dicke=True, hoch=0.):
    """Streifen entlang der Bahn: Punkte i, quer von innen bis aussen (m, je Punkt oder fest). uv(i, k): Texturort. Seiten bis zum Boden, auf der Brücke 14 mm dick"""
    i = np.asarray(i); a, b = np.broadcast_to(innen, len(i)), np.broadcast_to(aussen, len(i)); m, q = MITTE[i % N], QUER[i % N]; n = len(i); o1, o2 = m + a[:, None] * q + (0, hoch, 0), m + b[:, None] * q + (0, hoch, 0)
    tief = np.where(m[:, 1] < .034, 0., m[:, 1] - .014); u1, u2 = o1.copy(), o2.copy(); u1[:, 1] = tief; u2[:, 1] = tief; E = np.concatenate([o1, o2, u1, u2]); F, M = [], []; auf = np.sign(np.mean(b - a))
    for j in range(n - 1):
        f = [(j, j + 1, n + j + 1, n + j), (2 * n + j, j, n and j + 1 - 0, 2 * n + j + 1) if False else (2 * n + j, 2 * n + j + 1, j + 1, j), (n + j, n + j + 1, 3 * n + j + 1, 3 * n + j), (2 * n + j + 1, 2 * n + j, 3 * n + j, 3 * n + j + 1)]
        F += f if dicke else f[:1]; M += [0, 1, 1, 1] if dicke else [0]
    if dicke: F += [(0, n, 3 * n, 2 * n), (n - 1, 2 * n - 1 + 0 * n, 4 * n - 1, 3 * n - 1)]; M += [1, 1]
    uvs = np.concatenate([uv(i, a), uv(i, b), uv(i, a), uv(i, b)]); o = netz(name, E, F, stoffe, uvs, M); o.data.update(); bpy.context.view_layer.objects.active = o
    import bmesh; q_ = bmesh.new(); q_.from_mesh(o.data); bmesh.ops.recalc_face_normals(q_, faces=q_.faces) if dicke else None; q_.to_mesh(o.data); q_.free(); return o

def kasten(name, mitte, mass, s, dreh=0., fase=.002):
    bpy.ops.mesh.primitive_cube_add(size=1, location=bl(mitte)); o = bpy.context.object; o.name = name; o.scale = (mass[0], mass[2], mass[1]); o.rotation_euler = (0, 0, dreh); o.data.materials.append(s)
    if fase: bpy.ops.object.transform_apply(location=False, rotation=False, scale=True); m = o.modifiers.new('f', 'BEVEL'); m.width = fase; m.segments = 2
    return o

def walze(name, mitte, r, h, s, achse='y', ecken=40, glatt=True):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, vertices=ecken, location=bl(mitte)); o = bpy.context.object; o.name = name; o.data.materials.append(s)
    if achse == 'quer': o.rotation_euler = (math.pi / 2, 0, 0)
    if glatt: bpy.ops.object.shade_auto_smooth()
    return o

def kugel(name, mitte, r, s, stauchung=1.):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=64, ring_count=32, location=bl(mitte)); o = bpy.context.object; o.name = name; o.scale = (1, 1, stauchung); o.data.materials.append(s); bpy.ops.object.shade_smooth(); return o

def leitung(name, punkte, r, s):
    c = bpy.data.curves.new(name, 'CURVE'); c.dimensions = '3D'; c.bevel_depth = r; c.bevel_resolution = 3; z = c.splines.new('BEZIER'); z.bezier_points.add(len(punkte) - 1)
    for a, b in zip(z.bezier_points, bl(punkte)): a.co = b; a.handle_left_type = a.handle_right_type = 'AUTO'
    c.materials.append(s); o = bpy.data.objects.new(name, c); bpy.context.scene.collection.objects.link(o); return o

def strahl(x, y):
    R = cv2.Rodrigues(P[1:4])[0]; K = np.array([[P[0], 0, 480], [0, P[0], 360], [0, 0, 1.]]); u = cv2.undistortPoints(np.float64([[[x, y]]]), K, np.array([P[7], P[8], 0, 0]))[0, 0]; v = R.T @ np.array([u[0], u[1], 1.]); return -R.T @ P[4:7], v / np.linalg.norm(v)
im_bild = lambda x, y, d: (lambda o, v: o + v * d)(*strahl(x, y))          # Punkt im Abstand d hinter Bildpunkt x, y
am_boden = lambda x, y, h=0.: (lambda o, v: o + v * (h - o[1]) / v[1])(*strahl(x, y))

# ------------------------------------------------------------------ Teile der Szene
def zimmer():
    S = bpy.context.scene; boden = stoff('Boden', bild=T('boden.png'), rau=.42, wiederholen=True); wand = stoff('Wand', (.60, .585, .56), .9, rauschen=180., buckel=.12); leiste = stoff('Fußleiste', (.20, .115, .06), .5, rauschen=60.); weiss = stoff('Türrahmen', (.72, .71, .69), .35); grau = stoff('Rollladen', (.36, .40, .37), .6)
    x0, z0, bx, bz = -1.25, -1.02, 1500 * .002, 1310 * .002; E = [(-1.6, 0, -1.02), (4., 0, -1.02), (4., 0, 4.), (-1.6, 0, 4.)]; netz('Boden', E, [(0, 3, 2, 1)], boden, [((x - x0) / bx, 1 - (z - z0) / bz) for x, _, z in E])
    netz('Rückwand', [(-1.143, 0, -.95), (4, 0, -.965), (4, 2.5, -.965), (-1.143, 2.5, -.95)], [(0, 1, 2, 3)], wand); netz('linke Wand', [(-1.143, 0, .363), (-1.143, 0, -.95), (-1.143, 2.5, -.95), (-1.143, 2.5, .363)], [(0, 1, 2, 3)], wand); netz('Laibung', [(-1.143, 0, .363), (-1.143, 2.5, .363), (-1.4, 2.5, .363), (-1.4, 0, .363)], [(0, 1, 2, 3)], wand)
    netz('Zimmer hinten', [(4, 0, -1), (4, 0, 4), (4, 2.5, 4), (4, 2.5, -1), (-1.6, 0, 4), (-1.6, 2.5, 4)], [(0, 1, 2, 3), (1, 4, 5, 2)], wand); netz('Decke', [(-1.6, 2.5, -1), (4, 2.5, -1), (4, 2.5, 4), (-1.6, 2.5, 4)], [(0, 1, 2, 3)], stoff('Decke', (.75, .74, .72), .95))
    kasten('Leiste hinten', (1.4, .031, -.9435), (5.1, .062, .015), leiste); kasten('Leiste links', (-1.1355, .031, -.29), (.015, .062, 1.305), leiste)
    a, e = np.array([-1.165, 0, .385]), np.array([-1.40, 0, 1.52]); r = (e - a) / np.linalg.norm(e - a); w = math.atan2(-r[2], r[0]); n_ = np.array([-r[2], 0, r[0]])       # Balkontür, leicht schräg
    for t, y, l, h in ((.58, .055, 1.16, .11), (.58, .185, 1.16, .10), (.04, 1.1, .08, 2.1), (.115, 1.12, .075, 1.95)): kasten('Tür', a + r * t + (0, y, 0) + n_ * (.02 if h > 1 and t < .1 else 0), (l, h, .06), weiss, w, .006)
    for i in range(36): kasten('Lamelle', a + r * .66 + (0, .25 + i * .052, 0) + n_ * .05, (1.05, .049, .010), grau, w, .006)
    for o in [x for x in bpy.context.scene.collection.objects if x.name.startswith('Lamelle')]: o['nur'] = 'Nacht'
    q = a + r * .66 + n_ * .06; e1, e2 = q - r * .52, q + r * .52; g = netz('Garten', [(*e1[[0]], .24, e1[2]), (*e2[[0]], .24, e2[2]), (e2[0], 2.05, e2[2]), (e1[0], 2.05, e1[2])], [(0, 1, 2, 3)], stoff('Garten', (.42, .37, .31), .9, rauschen=9., buckel=1.)); g['nur'] = 'Tag'; g.hide_render = True
    kasten('Griffleiste', a + r * .0 + (0, .32, 0) - n_ * .02, (.02, .10, .03), weiss, w)
    return S

def bahn():
    strasse = stoff('Fahrbahn', rau=.55, bild=T('bahn-farbe.png'), metallbild=T('bahn-metall.png'), hoehe=T('bahn-hoehe.png'), buckel=.6); seite = stoff('Kunststoff', (.012, .012, .012), .6); randst = stoff('Randstreifen', rau=.5, bild=T('rand.png'), wiederholen=True); i = np.arange(N + 1)
    uv = lambda k, o: np.stack([np.where(k == N, 1., np.array(D['s'])[k % N] / L), 1 - (np.broadcast_to(o, len(k)) + .21) / .42], 1); breit = np.where(BOX > .0501, BOX + .049, .099); band('Fahrbahn', i, -.099, breit[i % N], [strasse, seite], uv)
    R = json.load(open(V('rand.json'))); R['minus'] = [r for r in R['minus'] if not 4.4 < r[0] < 5 and not 7.4 < r[0]] + [(7.44, L)]; ind = lambda s: int(round(s / L * N))
    for sg, liste in ((-1, R['minus']), (1, R['plus'])):
        for a, b in liste: k = np.arange(ind(a), ind(b) + 1); band('Rand', k, sg * .0992, sg * .1965, [randst, seite], lambda k, o: np.stack([np.array(D['s'])[k % N] / 4.6, 1 - (abs(np.broadcast_to(o, len(k))) - .0992) / .0973], 1))
    for a, b in ((1.51, 1.63), (2.97, 3.27)): band('Rand schwarz', np.arange(ind(a), ind(b) + 1), -.0992, -.19, [seite, seite], lambda k, o: np.zeros((len(k), 2)))
    # Control Unit neben Start-Ziel
    k = ind(.50); m, q = MITTE[k], QUER[k]; v = np.array([-q[2], 0, q[0]]) * -1; w = math.atan2(-v[2], v[0]); cu = stoff('Control Unit', (.025, .024, .023), .35); c = m - q * .152; h = .02
    E = [m - q * o + v * l + (0, y, 0) for l in (-.15, .15) for o, y in ((.10, .001), (.125, .012), (.20, .020), (.205, -.017), (.10, -.017))]; netz('Control Unit', E, [(0, 1, 6, 5), (1, 2, 7, 6), (2, 3, 8, 7), (0, 4, 3, 2, 1), (5, 6, 7, 8, 9)], cu)
    kugel('LED', m - q * .165 + (0, .019, 0) - v * .01, .0025, stoff('rotes LED', (1., .02, .02), leuchtet=14.)); kasten('Anschlusskasten', m - q * .235 + (0, -.006, 0), (.075, .022, .055), stoff('Gehäuse', (.05, .05, .05), .4), w)
    st = stoff('Stützen', (.014, .014, .014), .55)
    for s in (2.62, 3.08, 3.98, 4.36):                                  # Brückenpfeiler
        k = ind(s); m, q = MITTE[k], QUER[k]
        for o in (-.075, .075): x = m + q * o; kasten('Pfeiler', (x[0], (x[1] - .014) / 2, x[2]), (.028, x[1] - .014, .028), st, 0, .003)
    k = ind(3.13); m, q = MITTE[k], QUER[k]; kasten('Rückmelder', m - q * .19 + (0, .012, 0), (.07, .024, .05), st, .6); k = ind(3.22); m, q = MITTE[k], QUER[k]; kasten('Schild', m - q * .165 + (0, .004, 0), (.075, .010, .045), stoff('rotweiß', (.62, .16, .16), .4), 1.05)

def kram():
    schw, rot, gelb = stoff('schwarz', (.015, .015, .017), .45), stoff('rot', (.55, .02, .02), .35), stoff('gelb', (.75, .55, .03), .4)
    f = cv2.imread(V('echt-2026-12-27-1938.png')); K = np.array([[P[0], 0, 480], [0, P[0], 360], [0, 0, 1.]]); pro = lambda X: cv2.projectPoints(np.asarray(X, float).reshape(-1, 1, 3), P[1:4], P[4:7], K, np.array([P[7], P[8], 0, 0]))[0].reshape(-1, 2).astype(np.float32)
    def aus_foto(name, E, y=.001, w=400, h=400):                       # flaches Ding: Form und Aufdruck aus dem Foto
        E = np.array([(x, y, z) for x, z in E]); u, v = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h)); X = (1 - u)[..., None] * (1 - v)[..., None] * E[0] + u[..., None] * (1 - v)[..., None] * E[1] + u[..., None] * v[..., None] * E[2] + (1 - u)[..., None] * v[..., None] * E[3]
        q = pro(X.reshape(-1, 3)).reshape(h, w, 2); b = cv2.remap(f, q[..., 0], q[..., 1], cv2.INTER_CUBIC); cv2.imwrite(T(name + '.png'), b); netz(name, E, [(0, 3, 2, 1)], stoff(name, rau=.6, bild=T(name + '.png')), [(0, 1), (1, 1), (1, 0), (0, 0)])
    aus_foto('papier', [(.353, .368), (.526, .314), (.624, .557), (.426, .605)]); netz('Matte', [(-.93, .006, .80), (-.655, .006, .925), (-.75, .006, 1.35), (-1.05, .006, 1.3)], [(0, 3, 2, 1)], stoff('Matte', (.055, .03, .02), .95, rauschen=300.))
    o = walze('Klebeband', (-1.075, .025, .60), .052, .050, stoff('Band', (.03, .035, .03), .4)); walze('Kern', (-1.075, .0505, .60), .037, .002, stoff('Kern', (.35, .06, .03), .6)); kasten('Netzteil', (-1.075, .035, .475), (.075, .07, .085), schw, .25, .004)
    for (x, z, w, s, y) in ((-.31, 1.00, 1.9, rot, .02), (-.17, 1.09, .5, rot, .02), (.07, .985, .55, schw, .02), (.20, 1.035, -.95, rot, .02), (.318, .487, .35, rot, .02)):
        kasten('Regler', (x, y, z), (.115, .034, .030), schw, w, .012); kasten('Regler Griff', (x, y + .010, z), (.085, .026, .031), s, w, .011); e = np.array([math.cos(w), 0, -math.sin(w)]); kasten('Drücker', (x - e[0] * .066, y + .014, z - e[2] * .066), (.022, .010, .020), gelb if s is rot and w == .35 else s, w, .003)
    for pk in (((-.25, .01, 1.0), (-.10, .012, 1.05), (.0, .01, 1.0), (-.07, .02, .93)), ((-.12, .01, 1.12), (.0, .012, 1.13), (.03, .01, 1.05), (.0, .02, .95)), ((.13, .01, 1.02), (.10, .012, 1.12), (.02, .01, 1.12), (.02, .02, .97))): leitung('Kabel', pk, .0032, schw)
    kasten('weiße Kiste', (.955, .02, .90), (.13, .04, .16), stoff('Karton', (.7, .69, .67), .6), .25); pk = stoff('Paket', (.74, .75, .77), .5); kasten('Paket', (1.33, .055, -.52), (.50, .11, .75), pk, -.05, .004)
    kasten('Decke grün', (1.30, .004, .62), (.75, .008, .80), stoff('grün', (.02, .09, .045), .95, rauschen=200.), .2)

def tageszeit(tag):
    for o in bpy.data.objects:
        if 'nur' in o: o.hide_render = o.hide_viewport = (o['nur'] == 'Tag') != tag

def beiwerk():
    """Dinge, die auf älteren Aufnahmen herumlagen; einzeln ein- und ausblendbar"""
    a = kugel('rote Kugel', im_bild(690, 575, .42), .021, stoff('Rot matt', (.55, .02, .02), .32, .3)); b = walze('Flasche', am_boden(365, 385) + (0, .045, 0), .016, .09, stoff('Flasche', (.03, .02, .02), .3)); c = auto(1); c.name = 'Ersatzauto'
    from mathutils import Matrix; x = am_boden(362, 408, .012); c.matrix_world = Matrix.Translation((*bl(x)[:2], 0)) @ Matrix.Rotation(2.2, 4, 'Z'); [l.__setitem__('aus', 1) for l in c.children if l.type == 'LIGHT']
    return dict(rot=[a], flasche=[b], ersatz=[c, *c.children])

def zeige_ding(liste, an):
    for o in liste: o.hide_render = o.hide_viewport = not an

def mensch():
    """Beine mit Schuhen und ein Arm. Liefert eine Funktion, die sie hinstellt: stelle(art, ort) oder stelle(None)"""
    from mathutils import Matrix; hose, schuh, haut = stoff('Hose', (.018, .022, .032), .9, rauschen=500.), stoff('Schuh', (.012, .012, .013), .85, rauschen=700.), stoff('Haut', (.55, .33, .24), .5); teile = {}
    for k in (0, 1):
        o = leitung('Bein', [(0, .04, 0), (0, .42, .015), (0, .95, -.01), (0, 1.5, 0)], .001, hose); c = o.data; c.bevel_depth = .062; c.splines[0].bezier_points[0].radius = .78; c.splines[0].bezier_points[1].radius = 1.; c.splines[0].bezier_points[2].radius = 1.45; c.splines[0].bezier_points[3].radius = 1.7
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=32, ring_count=20); f = bpy.context.object; f.scale = (.138, .050, .042); f.location = (.055, 0, .040); f.data.materials.append(schuh); bpy.ops.object.shade_smooth(); f.parent = o; teile[k] = o
    arm = leitung('Arm', [(0, .02, 0), (-.10, .14, .04), (-.30, .42, .12), (-.55, .85, .25)], .001, hose); arm.data.bevel_depth = .036; arm.data.splines[0].bezier_points[0].radius = .55; bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=28, ring_count=16); h = bpy.context.object; h.scale = (.055, .036, .017); h.location = (.02, 0, .035); h.data.materials.append(haut); bpy.ops.object.shade_smooth(); h.parent = arm
    alles = [teile[0], teile[1], *teile[0].children, *teile[1].children, arm, h]
    def stelle_mensch(orte):                                            # [(was, x, z, Drehung, Höhe)], was: 0, 1 Bein, 'arm'
        zeige_ding(alles, False)
        for was, x, z, w, y in orte: o = arm if was == 'arm' else teile[was]; o.matrix_world = Matrix.Translation((x, -z, y)) @ Matrix.Rotation(w, 4, 'Z'); zeige_ding([o, *o.children], True)
    stelle_mensch([]); return stelle_mensch

def baum(lage=(0, 0, 0)):
    gold, silber = stoff('Gold', (.58, .41, .18), .09, 1.), stoff('Silber', (.50, .50, .51), .42, 1.); nadel = [stoff('Nadel', (.075, .155, .070), .55), stoff('Nadel hell', (.13, .21, .095), .55), stoff('Nadel braun', (.30, .15, .05), .65)]; holz = stoff('Zweig', (.13, .075, .035), .8); R = np.random.default_rng(5); v = np.array(lage, float)
    kugel('Goldkugel', im_bild(685, 635, .263) + v, .04, gold); walze('Kappe', im_bild(691, 548, .262) + v, .007, .010, gold); kugel('Silberkugel', im_bild(738, 401, .74) + v, .030, silber); walze('Kappe', im_bild(745, 374, .74) + v, .005, .008, silber)
    a, e = im_bild(808, 467, .56) + v, im_bild(884, 453, .54) + v; leitung('Kerze', [a, (a + e) / 2, e], .0062, stoff('Kerze', (.80, .74, .60), .45)); kugel('Flamme', e + (e - a) * .10, .005, stoff('Flamme', (1., .72, .35), leuchtet=5.), 1.5)
    E, F, M = [], [], []
    def zweig(punkte, dichte=900, lang=.017, art=(.6, .4, .0), dick=.0022):
        X = np.array([im_bild(*p) + v for p in punkte]); leitung('Ast', X, dick, holz); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))]; n = int(l[-1] * dichte * 2.6); t = R.uniform(0, l[-1], n); c = np.stack([np.interp(t, l, X[:, k]) for k in range(3)], 1); r = np.stack([np.interp(t, l, np.gradient(X[:, k], l)) for k in range(3)], 1); r /= np.linalg.norm(r, axis=1)[:, None]
        q = np.cross(r, R.normal(size=(n, 3))); q /= np.linalg.norm(q, axis=1)[:, None]; w = R.uniform(.7, 1.15, n)[:, None]; s = r * np.cos(w) + q * np.sin(w); g = lang * R.uniform(.7, 1.2, n)[:, None]; b = np.cross(s, q); b /= np.linalg.norm(b, axis=1)[:, None]; d = .00055; z = R.choice(3, n, p=art)
        for j in range(n): k = len(E); E.extend([c[j] - b[j] * d, c[j] + b[j] * d, c[j] + s[j] * g[j] * .75 + b[j] * d, c[j] + s[j] * g[j], c[j] + s[j] * g[j] * .75 - b[j] * d, c[j] + q[j] * d]); F.extend([(k, k + 1, k + 2, k + 3, k + 4), (k, k + 5, k + 3, k + 4), (k + 5, k + 1, k + 2, k + 3)]); M.extend([z[j]] * 3)
    zweig([(762, 300, .74), (785, 380, .72), (806, 455, .68), (850, 520, .60), (905, 590, .52)], 1500); zweig([(806, 455, .68), (880, 500, .62), (965, 545, .55)], 1500); zweig([(715, 455, .60), (770, 480, .58), (850, 500, .54), (960, 490, .48)], 1500); zweig([(710, 512, .56), (800, 535, .5), (965, 570, .42)], 1500)
    zweig([(540, 608, .36), (575, 650, .34), (620, 690, .31), (690, 740, .28)], 1700); zweig([(680, 525, .30), (740, 545, .30), (820, 560, .30), (965, 600, .29)], 2300, .016, (.35, .25, .4), .003); zweig([(775, 655, .33), (850, 640, .31), (965, 650, .28)], 2000); zweig([(790, 700, .34), (870, 690, .31), (965, 720, .28)], 2000)
    zweig([(905, 455, .62), (940, 500, .58), (970, 560, .5)], 1500); zweig([(860, 580, .36), (900, 620, .34), (965, 690, .3)], 2000); netz('Nadeln', E, F, nadel, index=M); leitung('Faden', [im_bild(691, 542, .262) + v, im_bild(715, 500, .275) + v], .0004, silber); leitung('Faden', [im_bild(745, 372, .74) + v, im_bild(772, 340, .74) + v], .0005, silber)

# ------------------------------------------------------------------ Autos: Querschnitte von hinten nach vorn (x, halbe Breite, unten, Schulter, oben, halbe Breite oben)
FORM = {
    2: dict(farbe=(.62, .018, .012), lang=.135, raeder=((-.040, .0245, .0118), (.043, .0235, .0105)), glas=(-.046, .006, .024), lampen=(.0635, .017, .0135), schnitte=((-.0670, .021, .010, .019, .021, .015), (-.0600, .0270, .007, .024, .0255, .019), (-.0450, .0290, .006, .0255, .0300, .0175), (-.0300, .0288, .006, .0245, .0345, .0155), (-.0130, .0270, .006, .0225, .0345, .0150), (.0040, .0262, .006, .0215, .0250, .0180), (.0230, .0262, .006, .0205, .0225, .0190), (.0450, .0275, .006, .0190, .0202, .0185), (.0590, .0245, .006, .0150, .0162, .0150), (.0670, .0165, .008, .0115, .0125, .0100))),
    5: dict(farbe=(.80, .79, .77), lang=.146, raeder=((-.041, .0265, .0122), (.044, .0255, .0116)), offen=(-.012, .022), lampen=(.0640, .021, .0170), streifen=((.62, .02, .03), .0185, .0225), schnitte=((-.0725, .0230, .011, .0200, .0215, .0180), (-.0640, .0290, .007, .0245, .0262, .0200), (-.0450, .0310, .006, .0265, .0300, .0180), (-.0250, .0300, .006, .0245, .0320, .0165), (-.0100, .0285, .006, .0225, .0270, .0190), (.0080, .0282, .006, .0220, .0245, .0200), (.0260, .0290, .006, .0225, .0238, .0200), (.0450, .0300, .006, .0210, .0212, .0190), (.0620, .0270, .006, .0160, .0168, .0170), (.0725, .0180, .008, .0115, .0125, .0110))),
    6: dict(farbe=(.10, .60, .70), heck=(.74, .47, .47), lang=.126, raeder=((-.039, .0240, .0118), (.043, .0235, .0115)), offen=(-.034, .010), lampen=(.0560, .0165, .0190), morgan=True, schnitte=((-.0600, .0150, .010, .0170, .0185, .0120), (-.0500, .0190, .007, .0215, .0225, .0150), (-.0330, .0200, .006, .0225, .0235, .0160), (-.0100, .0195, .006, .0220, .0240, .0155), (.0060, .0175, .006, .0230, .0265, .0120), (.0250, .0145, .006, .0225, .0268, .0085), (.0450, .0120, .006, .0215, .0255, .0065), (.0550, .0095, .007, .0190, .0225, .0050))),
    9: dict(farbe=(.80, .80, .78), lang=.140, raeder=((-.041, .0250, .0115), (.044, .0245, .0112)), glas=(-.040, .014, .0245), dunkel=True, schnitte=((-.0700, .0200, .010, .0190, .0205, .0150), (-.0600, .0265, .007, .0235, .0245, .0190), (-.0420, .0285, .006, .0250, .0300, .0190), (-.0200, .0280, .006, .0240, .0355, .0185), (.0000, .0275, .006, .0235, .0345, .0180), (.0180, .0275, .006, .0230, .0260, .0195), (.0380, .0280, .006, .0220, .0232, .0195), (.0560, .0255, .006, .0175, .0185, .0170), (.0690, .0170, .008, .0120, .0130, .0110)))}

FORM[1] = {**FORM[2], 'farbe': (.006, .009, .026), 'nummern': True}      # Dunkelblau ist ebenfalls ein Cheetah (Angabe des Nutzers)

def auto(nr):
    """Auto im eigenen Achsenkreuz: vorn = +x, hoch = +z, Mitte über dem Schlitz. Liefert das Leerobjekt, an dem alles hängt."""
    f = FORM[nr]; leer = bpy.data.objects.new('Auto %d' % nr, None); bpy.context.scene.collection.objects.link(leer); teile = []; lack = stoff('Lack %d' % nr, f['farbe'], .28, klar=1.); dunkel = stoff('Scheibe %d' % nr, (.012, .013, .015), .08, klar=1.); innen = stoff('Innenraum %d' % nr, (.018, .016, .015), .7); streif = stoff('Streifen %d' % nr, f['heck'] if 'heck' in f else f.get('streifen', ((.5, .02, .02),))[0], .3, klar=1.); q = np.array(f['schnitte'])
    xs = np.linspace(q[0, 0], q[-1, 0], 61); from scipy.interpolate import PchipInterpolator as I; w, u, s, o, wo = (I(q[:, 0], q[:, k])(xs) for k in range(1, 6)); prof = 15; E = []
    for i, x in enumerate(xs):                                          # halber Querschnitt: Schweller, Flanke, Schulter, Dach
        a = np.linspace(0, 1, 6); fl = np.stack([w[i] * (.93 + .07 * np.sin(a * np.pi)), u[i] + (s[i] - u[i]) * a], 1); b = np.linspace(0, 1, 10)[1:]; k = np.stack([w[i] * .93 + (wo[i] - w[i] * .93) * np.sin(b * np.pi / 2) ** 1.0 * 1., s[i] + (o[i] - s[i]) * np.sin(b * np.pi / 2)], 1); k[:, 0] = np.where(b > .55, wo[i] * (1 - ((b - .55) / .45)), w[i] * .93 + (wo[i] - w[i] * .93) * (b / .55)); k[:, 1] = np.where(b > .55, o[i] + .0006 * np.sin((b - .55) / .45 * np.pi / 2), s[i] + (o[i] - s[i]) * np.sin(b / .55 * np.pi / 2)); c = np.concatenate([fl, k]); E += [(x, y, z) for y, z in c] + [(x, -y, z) for y, z in c[-2::-1]]
    m = 2 * prof - 1; F, M = [], []
    for i in range(len(xs) - 1):
        for j in range(m - 1):
            F.append((i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1)); x = (xs[i] + xs[i + 1]) / 2; jj = min(j, m - 2 - j); z = np.mean([E[t][2] for t in F[-1]]); g = 0
            if 'glas' in f and f['glas'][0] < x < f['glas'][1] and jj >= 6 and z > f['glas'][2] and not (jj >= 11 and f['glas'][0] + .013 < x < f['glas'][1] - .017 and not f.get('dunkel')): g = 1
            if 'offen' in f and f['offen'][0] < x < f['offen'][1] and jj >= 8: g = 2
            if 'streifen' in f and jj in (2, 3) and -.05 < x < .06: g = 3
            if nr == 5 and -.052 < x < -.014 and jj >= 12: g = 2
            if 'heck' in f and x < f['offen'][0]: g = 3
            if nr == 1 and -.052 < x < -.004 and jj >= 9: g = 2                 # offener Motorraum
            M.append(g)
    F += [tuple(range(m))[::-1], tuple(range((len(xs) - 1) * m, len(xs) * m)), ]; M += [0, 0]; k = netz('Karosserie %d' % nr, E, F, [lack, dunkel, innen, streif], index=M, glatt=True, plan=False); teile.append(k)
    reifen, felge = stoff('Reifen', (.012, .012, .012), .8), stoff('Felge', (.55, .55, .57), .25, 1.)
    for x, y, r in f['raeder']:
        for v in (-1, 1):
            for rr, h, st, dy in ((r, .0095, reifen, 0), (r * .62, .0100, felge, .0003)): bpy.ops.mesh.primitive_cylinder_add(radius=rr, depth=h, vertices=28, location=(x, v * (y + dy), r), rotation=(math.pi / 2, 0, 0)); c = bpy.context.object; c.data.materials.append(st); bpy.ops.object.shade_auto_smooth(); teile.append(c)
    def ei(ort, mass, st): bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=24, ring_count=14, location=ort); c = bpy.context.object; c.scale = mass; c.data.materials.append(st); bpy.ops.object.shade_smooth(); teile.append(c); return c
    if f.get('morgan'):
        for v in (-1, 1): ei((.043, v * .0225, .0135), (.0165, .0058, .0098), lack); ei((-.039, v * .0215, .0140), (.0170, .0062, .0105), streif); ei((.003, v * .0225, .0065), (.030, .0045, .0020), lack)
        ei((-.062, 0, .0190), (.0040, .0110, .0110), reifen); ei((-.0655, 0, .0190), (.0015, .0060, .0060), felge); ei((-.055, .012, .012), (.004, .004, .003), stoff('Rücklicht', (.6, .02, .01), .3)); ei((-.055, -.012, .012), (.004, .004, .003), stoff('Rücklicht', (.6, .02, .01), .3)); ei((-.012, .007, .027), (.0050, .0050, .0060), stoff('Fahrer', (.5, .45, .35), .6))
    if nr == 5:
        for v in (-1, 1): ei((-.026, v * .0115, .0290), (.017, .0050, .0052), lack)
        ei((.004, .008, .026), (.005, .0045, .0060), stoff('Helm', (.55, .5, .42), .4)); ei((.021, 0, .0265), (.0040, .0165, .0045), dunkel)
    if nr == 1:
        weiss = stoff('Startnummer', (.72, .70, .66), .5); chrom = stoff('Chrom', (.6, .58, .55), .2, 1.); motor = stoff('Motor', (.36, .31, .26), .45, .3)
        for x, y in ((-.030, .008), (-.030, -.008), (-.022, .008), (-.022, -.008), (-.038, .006), (-.038, -.006)): ei((x, y, .0335), (.0030, .0036, .0034), motor)
        ei((-.009, .008, .034), (.0055, .0050, .0060), stoff('Fahrer 1', (.55, .42, .32), .6)); ei((-.009, .008, .0385), (.0045, .0042, .0032), stoff('Helm 1', (.60, .20, .10), .4))
        for x, z, n_ in ((.047, .0200, .20), (-.053, .0282, -.18)): bpy.ops.mesh.primitive_cylinder_add(radius=.0066, depth=.0007, vertices=30, location=(x, 0, z), rotation=(0, n_, 0)); c = bpy.context.object; c.data.materials.append(weiss); teile.append(c)
        ei((-.0405, 0, .0315), (.0022, .0185, .0014), stoff('orange', (.7, .13, .02), .4)); [ei((x, v * .0262, .0120), (.0130, .0022, .0024), chrom) for x in (.004,) for v in (-1, 1)]; [ei((x, 0, .0225), (.0030, .011, .0006), stoff('Lufteinlass', (.02, .02, .02), .5)) for x in (.018, .027)]
    if nr == 2: weiss = stoff('Startnummer', (.72, .70, .66), .5); bpy.ops.mesh.primitive_cylinder_add(radius=.0062, depth=.0006, vertices=30, location=(.050, 0, .0195), rotation=(0, .22, 0)); c = bpy.context.object; c.data.materials.append(weiss); teile.append(c); [ei((x, 0, .0225), (.0030, .011, .0006), stoff('Lufteinlass', (.02, .02, .02), .5)) for x in (.018, .027)]
    if 'lampen' in f:                                                   # vorn weiß-blaue LED, hinten rot; Kegel als Spot
        x, y, z = f['lampen']; an = stoff('LED vorn %d' % nr, (.10, .42, 1.) if nr != 6 else (.22, .72, 1.), leuchtet=1.); hinten = stoff('LED hinten %d' % nr, (1., .03, .02), leuchtet=1.); leer['led'] = [an.name, hinten.name]
        for v in (-1, 1):
            ei((x, v * y, z), (.0022, .0026, .0022), an); ei((q[0, 0] + .001, v * y * .9, .0165), (.0016, .0036, .0022), hinten) if nr != 6 else None
            lp = bpy.data.lights.new('Kegel %d' % nr, 'SPOT'); lp.energy = 0; lp.color = (.16, .46, 1.) if nr != 6 else (.20, .62, 1.); lp.spot_size = math.radians(75); lp.spot_blend = .8; lp.shadow_soft_size = .0022; so = bpy.data.objects.new('Kegel %d %d' % (nr, v), lp); so.location = (x + .0045, v * y, z); so.rotation_euler = (0, -math.pi / 2 + .10, 0); bpy.context.scene.collection.objects.link(so); teile.append(so)
    for t in teile: t.parent = leer
    return leer

def ort(s, quer, h=0.):
    """Punkt und Fahrtrichtung bei s (m im Plan), quer (m)"""
    i = s / L * N; a, b = int(i) % N, (int(i) + 1) % N; t = i % 1; f = lambda k: MITTE[k % N] + quer * QUER[k % N]; x = f(a) * (1 - t) + f(b) * t; v = f(a + 5) - f(a - 4); return x + (0, h, 0), v / np.linalg.norm(v)

def stelle(leer, anteil, quer, dreh=0., tempo=0., belichtung=1 / 40):
    """anteil: Ort 0 bis 1 ab Zähllinie, wie im Cockpit; quer: +.05 innen, -.05 außen"""
    from mathutils import Matrix, Vector
    x, v = ort((anteil * L + ZAEHLER) % L, quer); v = Vector(bl(v)); hoch = Vector((0, 0, 1)); links = hoch.cross(v).normalized(); hoch = v.cross(links); M = Matrix((v, links, hoch)).transposed().to_4x4(); M.translation = Vector(bl(x)); M = M @ Matrix.Rotation(dreh, 4, 'Z'); leer.rotation_mode = 'QUATERNION'; leer.animation_data_clear(); leer.matrix_world = M
    if tempo > .1:                                                      # fährt: Lage kurz davor und danach festhalten, dazwischen verwischt Blender
        for bildnr, d in ((0, -1), (2, 1)): leer.location = M.translation + v * d * tempo * belichtung; leer.keyframe_insert('location', frame=bildnr)
        for k in linien(leer): k.interpolation = 'LINEAR'

def linien(o):
    a = o.animation_data.action; b = getattr(a, 'fcurves', None)
    if b is None: b = [c for l in a.layers for st in l.strips for bag in st.channelbags for c in bag.fcurves]
    return [p for c in b for p in c.keyframe_points]

# ------------------------------------------------------------------ Licht und Kamera
LAMPEN = {}
def lampe(name, ort_, groesse, farbe=(1, 1, 1), watt=40., ziel=None):
    l = bpy.data.lights.new(name, 'AREA'); l.shape = 'DISK'; l.size = groesse; l.color = farbe; l.energy = watt; o = bpy.data.objects.new(name, l); o.location = bl(ort_); bpy.context.scene.collection.objects.link(o)
    if ziel is not None: from mathutils import Vector; o.rotation_euler = (Vector(bl(ziel)) - o.location).to_track_quat('-Z', 'Y').to_euler()
    LAMPEN[name] = dict(obj=o, watt=watt); return o

def lichter():
    for i, x in enumerate((-.6, .8, 2.4)):
        for j, z in enumerate((-.3, 1.2, 2.8)): lampe('Decke %d%d' % (i, j), (x, 2.38, z), .35, watt=40.)
    lampe('Tür', (-1.0, 1.1, 1.0), 1.4, watt=40., ziel=(1., 0, .3)); lampe('Seite', (3.6, 1.4, 1.5), 1.6, watt=40., ziel=(0, 0, 0))
    w = bpy.data.worlds.new('Welt'); bpy.context.scene.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0

def nur(name):
    """Schaltet genau eine Lichtquelle ein: Name aus LAMPEN, 'Auto 1/2/5/6' (Scheinwerfer) oder 'eigen' (Kerze, LEDs der Control Unit)"""
    for k, l in LAMPEN.items(): l['obj'].data.energy = l['watt'] if k == name else 0.
    for m in bpy.data.materials:
        b = next((x for x in m.node_tree.nodes if x.type == 'BSDF_PRINCIPLED'), None) if m.node_tree else None
        if b is None: continue
        if m.name.startswith('LED vorn') or m.name.startswith('LED hinten'): b.inputs['Emission Strength'].default_value = (60. if 'vorn' in m.name else 6.) if name == 'Auto ' + m.name.split()[-1] else 0.
        elif m.name in ('Flamme', 'rotes LED'): b.inputs['Emission Strength'].default_value = (6. if m.name == 'Flamme' else 14.) if name == 'eigen' else 0.
    for l in bpy.data.lights:
        if l.name.startswith('Kegel'): l.energy = .05 if name == 'Auto ' + l.name.split()[1].split('.')[0] else 0.

def setze_licht(lampen):
    """Alle Lampen zugleich, Stärke wie in vorlage/licht-1938.json; 'Auto n' = Scheinwerfer und Rücklichter, 'eigen' = Kerze und LEDs"""
    for k, l in LAMPEN.items():                                         # Zahl: weißes Licht; drei Zahlen: Stärke je Farbe (B, G, R)
        w = np.atleast_1d(np.asarray(lampen.get(k, 0.), float)); w = np.repeat(w, 3) if len(w) == 1 else w; g = max(w.max(), 1e-9); l['obj'].data.energy = l['watt'] * float(w.max()); l['obj'].data.color = tuple(w[::-1] / g)
    w = np.atleast_1d(np.asarray(lampen.get('Welt', 0.), float)); w = np.repeat(w, 3) if len(w) == 1 else w; h = bpy.context.scene.world.node_tree.nodes['Background'].inputs; h['Color'].default_value = (*w[::-1], 1.); h['Strength'].default_value = 1.
    for m in bpy.data.materials:
        b = next((x for x in m.node_tree.nodes if x.type == 'BSDF_PRINCIPLED'), None) if m.node_tree else None
        if b is None: continue
        if m.name.startswith('LED '): b.inputs['Emission Strength'].default_value = (1.1 if 'vorn' in m.name else .30) * lampen.get('Auto ' + m.name.split()[-1].split('.')[0], 0.)
        elif m.name in ('Flamme', 'rotes LED'): b.inputs['Emission Strength'].default_value = (6. if m.name == 'Flamme' else 14.) * lampen.get('eigen', 0.)
    for l in bpy.data.lights:
        if l.name.startswith('Kegel'): l.energy = .05 * lampen.get('Auto ' + l.name.split()[1].split('.')[0], 0.)

def kamera():
    c = bpy.data.cameras.new('iPhone'); o = bpy.data.objects.new('iPhone', c); bpy.context.scene.collection.objects.link(o); bpy.context.scene.camera = o; from mathutils import Matrix
    c.sensor_width = 36.; c.lens = P[0] / (B * RAND) * 36.; c.clip_start = .02; stelle_kamera(P); return o

AKT = P.copy()
def stelle_kamera(p):
    from mathutils import Matrix
    AKT[:7] = np.asarray(p, float)[:7]
    R = cv2.Rodrigues(np.array(p[1:4], float))[0]; o = bl(-R.T @ np.array(p[4:7], float)); A = np.stack([bl(R[0]), bl(-R[1]), bl(-R[2])], 1); M = Matrix(A.tolist()).to_4x4(); M.translation = o.tolist(); bpy.context.scene.camera.matrix_world = M; bpy.context.scene.camera.data.lens = p[0] / (B * RAND) * 36.

def rendere(proben=48, massstab=1.0, motor='CYCLES', unscharf=False):
    """Lineares Bild [HO, B, 3] (BGR), Linsenfehler wie am iPhone"""
    S = bpy.context.scene; r = S.render; r.engine = motor; r.resolution_x, r.resolution_y = round(B * RAND * massstab), round(HO * RAND * massstab); r.resolution_percentage = 100
    r.use_motion_blur = unscharf; r.motion_blur_shutter = 1.; S.frame_set(1)
    if motor == 'CYCLES': S.cycles.device = os.environ.get('GERAET', 'GPU'); S.cycles.samples = proben; S.cycles.use_denoising = True; S.cycles.max_bounces = 6; S.cycles.caustics_reflective = False
    d = os.path.join(bpy.app.tempdir or '/tmp', 'bild_%d.exr' % os.getpid()); r.image_settings.file_format = 'OPEN_EXR'; r.image_settings.color_depth = '32'; r.filepath = d; bpy.ops.render.render(write_still=True)
    return verzeichne(lies(d), massstab)

def projiziere(X, breite=480):
    """Punkte im Plan -> Bildpunkte, mit der zuletzt gestellten Kamera und Linsenfehler"""
    f = breite / B; K = np.array([[AKT[0] * f, 0, breite / 2], [0, AKT[0] * f, breite * .375], [0, 0, 1.]]); return cv2.projectPoints(np.asarray(X, float).reshape(-1, 1, 3), AKT[1:4], AKT[4:7], K, np.array([AKT[7], AKT[8], 0, 0]))[0].reshape(-1, 2)

MESSPUNKTE = [(x, y, z) for x, z in ((-.055, .022), (-.03, .034), (0., .028), (.03, .024), (.055, .017)) for y in (-.018, 0., .018)]
def sichtbar(leer):
    """Anteil des Autos, den die Kamera sieht (15 Sehstrahlen)"""
    from mathutils import Vector
    g = bpy.context.evaluated_depsgraph_get(); S = bpy.context.scene; o = S.camera.matrix_world.translation; n = 0
    for q in MESSPUNKTE:
        z = leer.matrix_world @ Vector(q); v = z - o; ok, wo, _, _, obj, _ = S.ray_cast(g, o + v.normalized() * .05, v.normalized()); n += not ok or (wo - o).length > v.length - .02 or (obj.parent is not None and obj.parent.name == leer.name)
    return n / len(MESSPUNKTE)

def kennung(massstab=1.0):
    """Welches Material ist wo zu sehen? Liefert (Bild mit Nummern, {Nummer: Name}). Daraus entstehen auch die Beschriftungen für das Training."""
    S = bpy.context.scene; alt, namen = [], {}; liste = [m for m in bpy.data.materials if m.node_tree]
    for i, m in enumerate(liste, 1):
        k, l = m.node_tree.nodes, m.node_tree.links; aus = next(x for x in k if x.type == 'OUTPUT_MATERIAL'); alt.append((m, aus.inputs['Surface'].links[0].from_socket)); e = k.new('ShaderNodeEmission'); e.name = 'kennung'; e.inputs['Color'].default_value = (i / 255, 0, 0, 1); l.new(e.outputs[0], aus.inputs['Surface']); namen[i] = m.name
    r = S.render; r.engine = 'CYCLES'; S.cycles.device = os.environ.get('GERAET', 'GPU'); c = S.cycles; vor = c.samples, c.use_denoising, c.max_bounces, c.pixel_filter_type; c.samples, c.use_denoising, c.max_bounces, c.pixel_filter_type = 1, False, 0, 'BOX'; fw = c.filter_width; c.filter_width = .01
    r.resolution_x, r.resolution_y = round(B * RAND * massstab), round(HO * RAND * massstab); d = os.path.join(bpy.app.tempdir or '/tmp', 'k_%d.exr' % os.getpid()); r.image_settings.file_format = 'OPEN_EXR'; r.image_settings.color_depth = '32'; r.filepath = d; bpy.ops.render.render(write_still=True); b = lies(d)
    c.samples, c.use_denoising, c.max_bounces, c.pixel_filter_type = vor; c.filter_width = fw
    for m, q in alt: k = m.node_tree.nodes; m.node_tree.links.new(q, next(x for x in k if x.type == 'OUTPUT_MATERIAL').inputs['Surface']); k.remove(k['kennung'])
    return np.round(verzeichne(b[..., 2], massstab, cv2.INTER_NEAREST) * 255).astype(np.uint8), namen

def lies(d):
    i = bpy.data.images.load(d, check_existing=False); i.colorspace_settings.name = 'Non-Color'; w, h = i.size; x = np.empty(w * h * i.channels, np.float32); i.pixels.foreach_get(x); b = x.reshape(h, w, -1)[::-1, :, 2::-1].copy(); bpy.data.images.remove(i); os.remove(d); return b

def verzeichne(b, massstab=1.0, art=cv2.INTER_LINEAR):
    k = massstab; K = np.array([[AKT[0] * k, 0, B * k / 2], [0, AKT[0] * k, HO * k / 2], [0, 0, 1.]]); w, h = round(B * k), round(HO * k); xy = np.stack(np.meshgrid(np.arange(w), np.arange(h)), -1).astype(np.float64).reshape(-1, 1, 2)
    u = cv2.undistortPoints(xy, K, np.array([P[7], P[8], 0, 0])).reshape(h, w, 2); f = AKT[0] * k; m = (u * f + (b.shape[1] / 2, b.shape[0] / 2)).astype(np.float32); return cv2.remap(b, m[..., 0], m[..., 1], art, borderMode=cv2.BORDER_REPLICATE)

def baue(autos=(1, 2, 5, 6), mit_baum=True):
    bpy.ops.wm.read_factory_settings(use_empty=True); p = bpy.context.preferences.addons['cycles'].preferences if 'cycles' in bpy.context.preferences.addons else None
    if p is None: bpy.ops.preferences.addon_enable(module='cycles'); p = bpy.context.preferences.addons['cycles'].preferences
    p.compute_device_type = 'METAL'; p.get_devices(); [setattr(d, 'use', d.type == 'METAL') for d in p.devices]
    LAMPEN.clear(); zimmer(); bahn(); kram(); baum() if mit_baum else None; lichter(); kamera(); A = {n: auto(n) for n in autos}; w = auto(9); from mathutils import Matrix; a, e = am_boden(349, 349, .012), am_boden(388, 376, .012); m = (a + e) / 2; v = bl(e - a); w.matrix_world = Matrix.Translation((*bl(m)[:2], 0)) @ Matrix.Rotation(math.atan2(v[1], v[0]), 4, 'Z'); return A
