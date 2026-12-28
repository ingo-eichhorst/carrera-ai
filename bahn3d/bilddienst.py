"""Bilddienst für die Fahrsimulation: liest je Zeile einen Zustand (JSON), antwortet mit einem Kamerabild (480 × 360 × 3 Bytes, BGR).
Zustand: {"autos": [{"nr", "s" (Ort 0–1), "quer" (m, + innen), "dreh", "v", "licht"}], "mensch": [[was, x, z, Drehung, Höhe], …]}
Aufruf durch rundenzaehler/testdaten/kamera3d.py: bilddienst.py LICHT SAAT"""
import os, sys, json
raus = os.fdopen(os.dup(1), 'wb', 0); os.dup2(os.open(os.devnull, os.O_WRONLY), 1)      # Blender schreibt selbst auf die Ausgabe
import szene as S, numpy as np, kamerabild as C
licht, saat = sys.argv[1], int(sys.argv[2]); R = np.random.default_rng(saat); C.NORMAL = None; v = json.load(open(os.path.join(S.H, 'vorlage/licht-vier.json')))[licht]
A = S.baue(); mensch = S.mensch(); E_ = S.bpy.context.scene.eevee; E_.taa_render_samples = 4; E_.shadow_resolution_scale = .5; alle = {n: [A[n], *A[n].children] for n in A}; S.stelle_kamera(S.P[:7]); S.tageszeit(v['tag']); grund = {k: .45 * np.array(w) + .55 * np.mean(w) for k, w in v['lampen'].items()}; grund['eigen'] = .25
STARK = {1: 4., 2: 4., 5: 8., 6: 18.}; wo = {}; q = S.ort(1., .05)[0] - S.ort(1., -.05)[0]; f = S.ort(1., 0.)[1]; links = np.cross([0, 1, 0], f); SINN = 1. if q @ links > 0 else -1.; raus.write(b'fertig..')
for z in sys.stdin:
    z = json.loads(z); da = {a['nr'] for a in z['autos']}
    for n in A: n in da or wo.get(n) == 'weg' or (S.zeige_ding(alle[n], False), wo.__setitem__(n, 'weg'))
    L = dict(grund)
    for a in z['autos']:
        n = a['nr']; jetzt = (a['s'], a['quer'], a['dreh'], a['v']); L['Auto %d' % n] = STARK[n] if a['licht'] else 0.
        if wo.get(n) == 'weg': S.zeige_ding(alle[n], True)
        if wo.get(n) != jetzt: S.stelle(A[n], a['s'], a['quer'], SINN * a['dreh'], a['v'], 1 / 60); wo[n] = jetzt
    S.setze_licht(L); [setattr(o, 'hide_render', o.data.energy <= 1e-9) for o in S.bpy.data.objects if o.type == 'LIGHT']; mensch([tuple(m) for m in z.get('mensch') or []]); B = S.rendere(motor='BLENDER_EEVEE', massstab=.5, unscharf=True); raus.write(C.zeige(B, rauschen=1.1, R=R, belichtung=float((v['helligkeit'] - C.mittel(B)) * .8)).astype(np.uint8).tobytes())
