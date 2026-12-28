"""Lernbilder für das zweite Netz: daten2.py ORDNER START ANZAHL. Wie daten.py, dazu fremde Autos in beliebigen Farben (gleiche und veränderte Karosserien), mehr Abflüge
und Leute in wechselnder Kleidung. Je Bild eine Zeile in labels.jsonl:
autos: {Nr: [x, y, sichtbar, Ort, quer, abgeflogen]} für die vier bekannten; fremde: [[x, y, sichtbar, Ort, quer, abgeflogen], …] für alle anderen Autos im Bild, auch das geparkte."""
import sys, os, json, time, colorsys; import szene as S; import numpy as np, cv2; import kamerabild as C
aus, start, anzahl = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); os.makedirs(aus, exist_ok=True); C.NORMAL = None; V4 = json.load(open('vorlage/licht-vier.json')); LAGEN = np.array(json.load(open('vorlage/kameralagen.json')))
A = S.baue(); PARKT = next(o for o in S.bpy.data.objects if o.name.startswith('Auto 9') and o.type == 'EMPTY'); D = S.beiwerk(); m1 = S.mensch(); m2 = S.mensch(); bpy = S.bpy; bpy.context.scene.eevee.taa_render_samples = 6; bpy.context.scene.eevee.shadow_resolution_scale = .5; box = S.BOX; t0 = time.time()
def grund(m): return next(k for k in m.node_tree.nodes if k.type == 'BSDF_PRINCIPLED').inputs['Base Color']
LACK = {m.name: (m, tuple(grund(m).default_value)) for m in bpy.data.materials if m.node_tree and m.name.split(' ')[0] in ('Lack', 'Streifen')}
F = []                                                                  # fremde Autos: Kopien mit eigenem Lack
for vorlage in (1, 2, 5, 6, 9, 5):
    o = S.auto(vorlage); eigen = {}
    for c in o.children:
        if c.type == 'MESH':
            for sl in c.material_slots:
                if sl.material and sl.material.name.split(' ')[0] in ('Lack', 'Streifen'): eigen.setdefault(sl.material.name, sl.material.copy()); sl.material = eigen[sl.material.name]
        elif c.type == 'LIGHT': c.data = c.data.copy(); c.data.name = 'Fremd'
    F.append((o, [o, *o.children], list(eigen.values()), vorlage))
alle = {n: [A[n], *A[n].children] for n in (1, 2, 5, 6)}; KLEID = {n: grund(bpy.data.materials[n]) for n in ('Hose', 'Schuh', 'Haut') if n in bpy.data.materials}
lab = lambda c: cv2.cvtColor(np.float32([[c]]), cv2.COLOR_RGB2LAB)[0, 0]; srgb = lambda c: np.clip(np.array(c, float), 0, 1) ** (1 / 2.2)
BEKANNT = {1: [(.006, .009, .026), (.62, .018, .012)], 2: [(.006, .009, .026), (.62, .018, .012)], 5: [(.80, .79, .77)], 6: [(.10, .60, .70)], 9: [(.80, .79, .77)]}
def farbe(R, form):
    """Irgendeine Lackfarbe, die nicht aussieht wie das bekannte Auto mit derselben Karosserie"""
    while True:
        k = R.random(); f = np.array(colorsys.hsv_to_rgb(R.random(), R.uniform(.55, 1), R.uniform(.25, .95))) if k < .72 else np.full(3, R.choice([.02, .08, .25, .5, .8])) * R.uniform(.8, 1.2, 3)
        f = np.clip(f, 0, 1) ** 2.2 if k < .72 else np.clip(f, 0, 1)
        if all(np.linalg.norm(lab(srgb(f).astype(np.float32)) - lab(srgb(b).astype(np.float32))) > 32 for b in BEKANNT[form]): return f
for nummer in range(start, start + anzahl):
    R = np.random.default_rng(nummer); name = R.choice(['abend', 'nacht', 'tag', 'daemmerung'], p=[.33, .2, .32, .15]); v = V4[name]; S.tageszeit(v['tag'])
    p = LAGEN[R.integers(len(LAGEN))].copy(); p[0] *= 1 + R.normal(0, .008); p[1:4] += R.normal(0, .004, 3); p[4:7] += R.normal(0, .006, 3); S.stelle_kamera(p)
    L = {k: (.45 * np.array(w) + .55 * np.mean(w)) * np.exp(R.normal(0, .35)) * np.exp(R.normal(0, .08, 3)) for k, w in v['lampen'].items()}
    if R.random() < .3: L['Decke %d%d' % tuple(R.integers(0, 3, 2))] = np.exp(R.normal(-1.5, .7)) * np.exp(R.normal(0, .12, 3))
    for n, g in ((1, 4.), (2, 4.), (5, 8.), (6, 18.)): L['Auto %d' % n] = 0. if R.random() < .15 else g * np.exp(R.normal(0, .5)) * (1.4 if name == 'nacht' else 1.)
    for m, c in LACK.values(): g = np.exp(R.normal(0, .22)) * np.exp(R.normal(0, .10, 3)); grund(m).default_value = (*np.clip(np.array(c[:3]) * g, 0, 1), 1.)
    L['eigen'] = .25; S.setze_licht(L); S.zeige_ding(D['rot'], R.random() < .35); S.zeige_ding(D['flasche'], R.random() < .3); S.zeige_ding(D['ersatz'], False)
    for o, teile, lacke, form in F:
        for m in lacke: grund(m).default_value = (*farbe(R, form), 1.)
        for c in teile:
            if c.type == 'LIGHT': c.data.energy = 0. if name != 'nacht' and R.random() < .5 else float(.05 * R.uniform(2, 14)); c.data.color = (.2, .5, 1.) if R.random() < .5 else (1., .9, .7)
        o.scale = (R.uniform(.88, 1.12), R.uniform(.92, 1.08), R.uniform(.85, 1.2))
    orte, bek, fre = [], {}, []; wer = [('b', n, alle[n], A[n]) for n in (1, 2, 5, 6) if R.random() < .72] + [('f', i, F[i][1], F[i][0]) for i in range(len(F)) if R.random() < R.choice([.0, .25, .5])]
    for n in alle: S.zeige_ding(alle[n], False)
    for f in F: S.zeige_ding(f[1], False)
    for i in R.permutation(len(wer)):
        art, n, teile, o = wer[i]
        for _ in range(40):
            quer, dreh, ab = float(R.choice([.05, -.05])), 0., 0
            if orte and R.random() < .45: s0, q0 = orte[R.integers(len(orte))]; s = (s0 + (R.choice([-1, 1]) * R.uniform(.145, .40) if R.random() < .7 else R.uniform(-.10, .10)) / S.L) % 1; quer = q0 if abs((s - s0 + .5) % 1 - .5) * S.L > .14 else -q0
            else: s = R.random()
            if R.random() < .08: w = S.WEICHEN[R.integers(2)]; u = R.random(); s = ((w + u * .46 - S.ZAEHLER) / S.L) % 1; quer *= 1 - 2 * u * u * (3 - 2 * u); dreh = R.normal(0, .1)
            elif R.random() < .09: j = R.integers(20, 110); s = ((S.D['s'][j] - S.ZAEHLER) / S.L) % 1; quer = float(box[j])
            elif R.random() < .12: ab = 1; quer += R.choice([-1, 1]) * R.uniform(.05, .20); dreh = R.uniform(-3, 3)
            if all(abs((s - a + .5) % 1 - .5) * S.L > .14 or abs(quer - b) > .075 for a, b in orte): break
        else: continue
        S.zeige_ding(teile, True); orte.append((s, quer)); v_ = 0. if ab or R.random() < .3 else R.uniform(.3, 1.9); S.stelle(o, s, quer, dreh, v_, R.uniform(1 / 80, 1 / 30)); (bek if art == 'b' else fre).__setitem__(n, [s, quer, ab, o]) if art == 'b' else fre.append([s, quer, ab, o])
    for n, inp in KLEID.items(): inp.default_value = (*(np.clip(np.array([.55, .33, .24]) * R.uniform(.25, 1.3), 0, 1) if n == 'Haut' or n == 'Schuh' and R.random() < .15 else np.array(colorsys.hsv_to_rgb(R.random(), R.uniform(0, .7), R.uniform(.02, .9))) ** 2.2 if R.random() < .6 else np.full(3, R.uniform(.01, .06))), 1.)
    zahl = 0
    for m in (m1, m2):                                                  # am Rand, auf und neben der Bahn, mit und ohne Arm
        M = []
        if R.random() < .28:
            x, z = (R.uniform(-1.5, 1.6), R.uniform(-.9, 1.5)) if R.random() < .5 else (R.choice([-1.35, 1.35]) + R.normal(0, .15), R.uniform(-.6, 1.3)); w = R.uniform(-3.1, 3.1); M = [(0, x, z, w, 0), (1, x + R.uniform(-.5, .5), z + R.uniform(-.4, .4), w + R.normal(0, .4), R.choice([0, 0, .08]))][:R.integers(1, 3)]
            if R.random() < .45: M.append(('arm', R.uniform(-.8, 1.), R.uniform(-.7, .8), R.uniform(-3.1, 3.1), R.uniform(.02, .10)))
        m(M); zahl += len(M)
    bpy.context.scene.frame_set(1); bpy.context.view_layer.update(); erg = {}
    def zeile(s, quer, ab, o): X, _ = S.ort((s * S.L + S.ZAEHLER) % S.L, quer, .012); x, y = S.projiziere([X])[0]; return [round(float(x), 2), round(float(y), 2), round(S.sichtbar(o), 2), round(float(s), 5), round(float(quer), 4), ab]
    for n, z in bek.items(): erg[n] = zeile(*z)
    rest = [zeile(*z) for z in fre]; q = PARKT.matrix_world.translation; x, y = S.projiziere([(q[0], q[2] + .012, -q[1])])[0]; rest.append([round(float(x), 2), round(float(y), 2), round(S.sichtbar(PARKT), 2), -1, 0, 2])
    B = S.rendere(motor='BLENDER_EEVEE', massstab=.5, unscharf=True); b = C.zeige(B, rauschen=R.uniform(.5, 2.2), R=R, belichtung=float((v['helligkeit'] - C.mittel(B)) * .8 + R.normal(0, .25))); cv2.imwrite('%s/%06d.jpg' % (aus, nummer), b, [cv2.IMWRITE_JPEG_QUALITY, int(R.integers(80, 96))])
    open(aus + '/labels.jsonl', 'a').write(json.dumps(dict(bild='%06d.jpg' % nummer, licht=name, mensch=zahl, p=S.AKT.tolist(), autos=erg, fremde=rest)) + '\n')
    if (nummer - start) % 100 == 9: print(nummer, '%.2f s je Bild' % ((time.time() - t0) / (nummer - start + 1)), flush=True)
