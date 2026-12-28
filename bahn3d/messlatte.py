"""Was die alte Erkennung im Rennen zu denselben 30 Bildern gemeldet hatte, gegen die von Hand abgelesenen Orte."""
import sys, json; P = 'training/pruef2' if '--zwei' in sys.argv else 'training/pruef'; import bisect, numpy as np; sys.path.insert(0, '../rundenzaehler'); import aufnahme, plan
B = '../rundenzaehler/'; S = json.load(open(P + '/soll.json')); gut = weit = fehlt = falsch = 0; D = []; je = {}
C = {}
for n, soll in S.items():
    auf, t = n.split('_'); t = int(t)
    if auf not in C: a = aufnahme.Aufnahme(B + 'aufnahmen/2026-12-27-%s-von-hand' % auf); C[auf] = a, plan.Lage(plan.lade(B + 'strecke.json'), a.daten['kamera']['p']), [e for e in a.daten['ereignisse'] if e[1] == 'autos'], [x[0] for x in a.daten['bilder']]
    a, l, ev, tb = C[auf]; tt = next(x for x in tb if x >= t); e = min(ev, key=lambda e: abs(e[0] - tt - .10)); da = {str(x[0]): l.schlitze[2 if x[2] > .09 else 0 if x[2] > 0 else 1][int(x[1] * len(l.s)) % len(l.s)] for x in e[2] if x[4] < .6}
    for nr, p in soll.items():
        q = da.get(nr)
        if p is None: falsch += q is not None; continue
        if q is None: fehlt += 1; je.setdefault(auf, []).append(0); continue
        d = float(np.hypot(*(np.array(p) - q))); D.append(d); ok = d < 18; gut += ok; weit += not ok; je.setdefault(auf, []).append(int(ok))
n = gut + weit + fehlt; print('Alte Erkennung: %d von %d richtig (%.0f %%), falscher Ort %d, nicht gemeldet %d' % (gut, n, 100 * gut / n, weit, fehlt)); print('je Aufnahme', {k: '%d/%d' % (sum(v), len(v)) for k, v in je.items()})
