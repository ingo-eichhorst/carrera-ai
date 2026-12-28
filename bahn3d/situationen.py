"""Rechnet einzelne Situationen in voller Auflösung: situationen.py NAME …"""
import sys, time, json; import szene as S; import numpy as np, cv2; import kamerabild as C
L = dict(C.K['lampen']); decke = {k: v for k, v in L.items() if k.startswith('Decke')}; auto = {'Auto 1': 3., 'Auto 2': 3., 'Auto 5': 9., 'Auto 6': 16., 'eigen': .25}
L.update(auto)
start = {1: (.063, .05), 2: (.755, -.05), 5: (.496, -.05), 6: (.769, .05)}
FALL = dict(
    abend=dict(licht=L, autos=start), dunkel=dict(licht={**{k: v * .012 for k, v in decke.items()}, **auto}, autos=start),
    tag=dict(licht={'Tür': .9, 'Seite': .5, **{k: v * .10 for k, v in decke.items()}, **{k: v * .8 for k, v in auto.items()}}, farbe={'Tür': (.78, .90, 1.), 'Seite': (.80, .91, 1.)}, autos=start),
    unfall=dict(licht=L, autos={1: (.40, .05), 2: (.372, .05, 1.1, .06), 5: (.335, .05), 6: (.415, -.05, -.5, -.05)}), seitlich=dict(licht=L, autos={1: (.975, .05), 2: (.985, -.05), 5: (.93, -.05), 6: (.945, .05)}, blick=((-.55, .42, 1.25), (.15, 0, .45), 640)))
A = S.baue(); 
for name in sys.argv[1:]:
    f = FALL[name]; t = time.time(); S.setze_licht(f['licht']); [setattr(l['obj'].data, 'color', f.get('farbe', {}).get(k, (1, 1, 1))) for k, l in S.LAMPEN.items()]
    for n, x in f['autos'].items(): S.stelle(A[n], x[0], x[1] + (x[3] if len(x) > 3 else 0), x[2] if len(x) > 2 else 0.)
    if 'blick' in f:                                                    # andere Kamera: Standort, Zielpunkt, Brennweite
        o, z, br = f['blick']; o, z = np.array(o, float), np.array(z, float); v = (z - o) / np.linalg.norm(z - o); r = np.cross(v, (0, 1, 0)); r /= np.linalg.norm(r); R = np.stack([r, np.cross(v, r), v]); S.stelle_kamera(np.r_[br, cv2.Rodrigues(R)[0].ravel(), -R @ o])
    else: S.stelle_kamera(S.P)
    M = S.rendere(64, 1.0); np.save('schichten/_%s.npy' % name, M.astype(np.float16))
    if name == 'abend': K = C.K; K['normal'] = C.NORMAL = C.mittel(M * C.FARBE); K['grau'] = np.exp(np.mean(np.log(np.maximum(M * C.FARBE, 1e-5)), (0, 1))).tolist(); json.dump(K, open('vorlage/licht-1938.json', 'w'), indent=1)
    cv2.imwrite('bilder/%s.png' % name, C.zeige(M, R=np.random.default_rng(1))); print(name, '%.1f s' % (time.time() - t), flush=True)
