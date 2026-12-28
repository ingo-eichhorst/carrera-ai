"""rennen3d_auswerten.py AUS …: wie gut sah das Auge in einem 3D-Rennen, was geschah"""
import sys, json, os, numpy as np
for n in sys.argv[1:]:
    Z = []
    for z in open('training/fahrt/%s/wahrheit.jsonl' % n):
        try: Z.append(json.loads(z))
        except ValueError: pass
    print('==', n, '%.0f s, %d Bilder, Start %s' % (Z[-1]['t'], len(Z), Z[-1]['start']))
    for nr in '1256':
        E, V, fehlt, weit, sp, k = [], [], 0, [], 0, 0
        for z in Z:
            if z['t'] < 3: continue
            s, q, v, licht = z['wahr'][nr]; a = z['auge'].get(nr); k += 1
            if a is None: fehlt += 1; continue
            e = ((a[0] - s + .5) % 1 - .5) * 885; E.append(e); V.append(a[2] - v); sp += (q < 0) != (a[1] == 1) and abs(abs(q) - .05) < .01
            if abs(e) > 30: weit.append(z['t'])
        g = [[weit[0], weit[0]]] if weit else []
        for t in weit[1:]:
            if t - g[-1][1] < .3: g[-1][1] = t
            else: g.append([t, t])
        print('  Auto', nr, 'Ort Median %.1f cm, 95 %% %.1f cm | über 30 cm falsch %.1f %%, fehlt %.1f %%, falsche Spur %.1f %% | Zeiten' % (np.median(np.abs(E)), np.percentile(np.abs(E), 95), 100 * len(weit) / k, 100 * fehlt / k, 100 * sp / k), [(round(a, 1), round(b - a, 1)) for a, b in g if b - a > .15][:8])
    fahrt = [z for z in Z if z['start'] and z['t'] > z['start']]; print('  gelb %.1f %% der Rennzeit' % (100 * np.mean([z['gelb'] for z in fahrt])) if fahrt else '', os.path.exists('training/fahrt/%s/ergebnis.json' % n) and 'ERGEBNIS da' or '')
