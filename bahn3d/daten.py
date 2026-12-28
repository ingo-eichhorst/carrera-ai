"""Trainingsbilder mit Beschriftung: daten.py ORDNER START ANZAHL. Je Bild ein JPG (480 × 360) und eine Zeile in labels.jsonl:
autos: {Nr: [x, y, sichtbarer Anteil, Ort 0–1, quer m, abgeflogen]}, x und y in Bildpunkten, Mitte des Autos 12 mm über der Fahrbahn."""
import sys, os, json, time; import szene as S; import numpy as np, cv2; import kamerabild as C
aus, start, anzahl = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); os.makedirs(aus, exist_ok=True); C.NORMAL = None; V4 = json.load(open('vorlage/licht-vier.json')); LAGEN = np.array(json.load(open('vorlage/kameralagen.json')))
A = S.baue(); D = S.beiwerk(); mensch = S.mensch(); LACK = {m.name: (m, tuple(next(k for k in m.node_tree.nodes if k.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value)) for m in S.bpy.data.materials if m.node_tree and m.name.split(' ')[0] in ('Lack', 'Streifen')}; S.bpy.context.scene.eevee.taa_render_samples = 8; alle = {n: [A[n], *A[n].children] for n in A}; box = S.BOX; t0 = time.time()
for nummer in range(start, start + anzahl):
    R = np.random.default_rng(nummer); name = R.choice(['abend', 'nacht', 'tag', 'daemmerung'], p=[.4, .25, .2, .15]); v = V4[name]; S.tageszeit(v['tag'])
    p = LAGEN[R.integers(len(LAGEN))].copy(); p[0] *= 1 + R.normal(0, .008); p[1:4] += R.normal(0, .004, 3); p[4:7] += R.normal(0, .006, 3); S.stelle_kamera(p)
    L = {k: (.45 * np.array(w) + .55 * np.mean(w)) * np.exp(R.normal(0, .35)) * np.exp(R.normal(0, .08, 3)) for k, w in v['lampen'].items()}
    if R.random() < .3: L['Decke %d%d' % tuple(R.integers(0, 3, 2))] = np.exp(R.normal(-1.5, .7)) * np.exp(R.normal(0, .12, 3))
    for n, g in ((1, 4.), (2, 4.), (5, 8.), (6, 18.)): L['Auto %d' % n] = 0. if R.random() < .15 else g * np.exp(R.normal(0, .5)) * (1.4 if name == 'nacht' else 1.)
    for m, c in LACK.values(): g = np.exp(R.normal(0, .22)) * np.exp(R.normal(0, .10, 3)); next(k for k in m.node_tree.nodes if k.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value = (*np.clip(np.array(c[:3]) * g, 0, 1), 1.)      # Lackton schwankt
    L['eigen'] = .25; S.setze_licht(L); S.zeige_ding(D['rot'], R.random() < .35); S.zeige_ding(D['flasche'], R.random() < .3); S.zeige_ding(D['ersatz'], R.random() < .35)
    # Autos: frei verteilt, dicht hintereinander, nebeneinander, beim Spurwechsel, in der Box, abgeflogen, gar nicht da
    orte, lab = [], {}
    for n in R.permutation([1, 2, 5, 6]):
        n = int(n); da = R.random() > .10; S.zeige_ding(alle[n], bool(da))
        if not da: continue
        for _ in range(40):
            quer, dreh, ab = float(R.choice([.05, -.05])), 0., 0
            if orte and R.random() < .45: s0, q0 = orte[R.integers(len(orte))]; s = (s0 + (R.choice([-1, 1]) * R.uniform(.145, .40) if R.random() < .7 else R.uniform(-.10, .10)) / S.L) % 1; quer = q0 if abs((s - s0 + .5) % 1 - .5) * S.L > .14 else -q0
            else: s = R.random()
            if R.random() < .08: w = S.WEICHEN[R.integers(2)]; u = R.random(); s = ((w + u * .46 - S.ZAEHLER) / S.L) % 1; quer *= 1 - 2 * u * u * (3 - 2 * u); dreh = R.normal(0, .1)
            elif R.random() < .05: i = R.integers(20, 110); s = ((S.D['s'][i] - S.ZAEHLER) / S.L) % 1; quer = float(box[i])
            elif R.random() < .07: ab = 1; quer += R.choice([-1, 1]) * R.uniform(.05, .13); dreh = R.uniform(-2.5, 2.5)
            if all(abs((s - a + .5) % 1 - .5) * S.L > .14 or abs(quer - b) > .075 for a, b in orte): break
        else: S.zeige_ding(alle[n], False); continue
        orte.append((s, quer)); v_ = 0. if ab or R.random() < .3 else R.uniform(.3, 1.9); S.stelle(A[n], s, quer, dreh, v_, R.uniform(1 / 80, 1 / 30)); lab[n] = [s, quer, ab]
    k = R.random(); M = []
    if k < .30:                                                         # Fuß am Rand, Beine auf oder neben der Bahn, Arm über der Bahn
        x, z = R.uniform(-1., 1.2), R.uniform(-.7, 1.25); w = R.uniform(-3.1, 3.1); M = [(0, x, z, w, 0), (1, x + R.uniform(-.5, .5), z + R.uniform(-.4, .4), w + R.normal(0, .4), 0)][:R.integers(1, 3)]
        if R.random() < .4: M.append(('arm', R.uniform(-.7, .9), R.uniform(-.6, .7), R.uniform(-3.1, 3.1), R.uniform(.02, .08)))
    mensch(M); S.bpy.context.scene.frame_set(1); S.bpy.context.view_layer.update(); erg = {}
    for n, (s, quer, ab) in lab.items(): X, _ = S.ort((s * S.L + S.ZAEHLER) % S.L, quer, .012); x, y = S.projiziere([X])[0]; erg[n] = [round(float(x), 2), round(float(y), 2), round(S.sichtbar(A[n]), 2), round(float(s), 5), round(float(quer), 4), ab]
    B = S.rendere(motor='BLENDER_EEVEE', massstab=.5, unscharf=True); b = C.zeige(B, rauschen=R.uniform(.5, 2.2), R=R, belichtung=float((v['helligkeit'] - C.mittel(B)) * .8 + R.normal(0, .25))); cv2.imwrite('%s/%06d.jpg' % (aus, nummer), b, [cv2.IMWRITE_JPEG_QUALITY, int(R.integers(80, 96))])
    open(aus + '/labels.jsonl', 'a').write(json.dumps(dict(bild='%06d.jpg' % nummer, licht=name, mensch=len(M), p=S.AKT.tolist(), autos=erg)) + '\n')
    if (nummer - start) % 100 == 9: print(nummer, '%.2f s je Bild' % ((time.time() - t0) / (nummer - start + 1)), flush=True)
