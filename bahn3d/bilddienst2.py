"""Bilddienst für testdaten/spielsim.py: bilddienst2.py LICHT SAAT '[[Nr, Aussehen], …]'. Aussehen 1, 2, 5, 6 oder "x" (fremde Farbe und Karosserie, aus der Saat gewürfelt).
Liest je Zeile {"autos": [{"nr", "s", "quer", "dreh", "v", "licht"}], "leute": [[[was, x, z, Drehung, Höhe], …], …]}, antwortet mit einem Bild (480 × 360 × 3 Bytes, BGR)."""
import os, sys, json, colorsys
raus = os.fdopen(os.dup(1), 'wb', 0); os.dup2(os.open(os.devnull, os.O_WRONLY), 1)      # Blender schreibt selbst auf die Ausgabe
import szene as S, numpy as np, kamerabild as C, cv2
licht, saat, wer = sys.argv[1], int(sys.argv[2]), json.loads(sys.argv[3]); R = np.random.default_rng(saat); C.NORMAL = None; v = json.load(open(os.path.join(S.H, 'vorlage/licht-vier.json')))[licht]; bpy = S.bpy
S.baue(autos=()); M = [S.mensch(), S.mensch()]; E_ = bpy.context.scene.eevee; E_.taa_render_samples = 4; E_.shadow_resolution_scale = .5
grund = lambda m: next(k for k in m.node_tree.nodes if k.type == 'BSDF_PRINCIPLED').inputs['Base Color']; lab = lambda c: cv2.cvtColor(np.float32([[np.clip(c, 0, 1) ** (1 / 2.2)]]), cv2.COLOR_RGB2LAB)[0, 0]
BEKANNT = {1: [(.006, .009, .026), (.62, .018, .012)], 2: [(.006, .009, .026), (.62, .018, .012)], 5: [(.80, .79, .77)], 6: [(.10, .60, .70)], 9: [(.80, .79, .77)]}; A = {}
for nr, aus in wer:
    form = aus if aus != 'x' else int(R.choice([1, 2, 5, 6, 9])); o = S.auto(form); teile = [o, *o.children]; lichter = [c for c in o.children if c.type == 'LIGHT']
    for c in lichter: c.data = c.data.copy(); c.data.name = 'Eigen %d' % nr; c.data.energy = 0.
    if aus == 'x':
        while True:
            f = np.array(colorsys.hsv_to_rgb(R.random(), R.uniform(.6, 1), R.uniform(.35, .95))) ** 2.2
            if all(np.linalg.norm(lab(f.astype(np.float32)) - lab(np.float32(b))) > 38 for b in BEKANNT[form]): break
        neu = {}
        for c in o.children:
            for sl in (c.material_slots if c.type == 'MESH' else ()):
                if sl.material and sl.material.name.split(' ')[0] in ('Lack', 'Streifen'):
                    if sl.material.name not in neu: neu[sl.material.name] = sl.material.copy(); grund(neu[sl.material.name]).default_value = (*np.clip(f, 0, 1), 1.)
                    sl.material = neu[sl.material.name]
    A[nr] = o, teile, lichter, {1: .2, 2: .2, 5: .4, 6: .9}.get(aus, .3)
S.stelle_kamera(S.P[:7]); S.tageszeit(v['tag']); L = {k: .45 * np.array(w) + .55 * np.mean(w) for k, w in v['lampen'].items()}; L['eigen'] = .25
for n in (1, 2, 5, 6): L['Auto %d' % n] = 3.                                  # Leuchten an den Autos; ob sie strahlen, stellt jede Lampe selbst
S.setze_licht(L); [setattr(o, 'hide_render', o.data.energy <= 1e-9) for o in bpy.data.objects if o.type == 'LIGHT' and not o.data.name.startswith('Eigen')]; wo = {}
q = S.ort(1., .05)[0] - S.ort(1., -.05)[0]; links = np.cross([0, 1, 0], S.ort(1., 0.)[1]); SINN = 1. if q @ links > 0 else -1.; raus.write(b'fertig..')
for z in sys.stdin:
    z = json.loads(z)
    for a in z['autos']:
        o, teile, lichter, stark = A[a['nr']]; jetzt = (a['s'], a['quer'], a['dreh'], a['v'], a['licht'])
        if wo.get(a['nr']) != jetzt:
            S.stelle(o, a['s'], a['quer'], SINN * a['dreh'], a['v'], 1 / 60); wo[a['nr']] = jetzt
            for c in lichter: c.data.energy = stark if a['licht'] else 0.; c.hide_render = not a['licht']
    for i, m in enumerate(M): m([tuple(t) for t in z['leute'][i]] if i < len(z['leute']) else [])
    B = S.rendere(motor='BLENDER_EEVEE', massstab=.5, unscharf=True); raus.write(C.zeige(B, rauschen=1.1, R=R, belichtung=float((v['helligkeit'] - C.mittel(B)) * .8)).astype(np.uint8).tobytes())
