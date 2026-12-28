"""fahrt_pruefen.py NETZ.pt FAHRT …: Netz und Verfolgung auf einer 3D-Fahrt, gegen die wahren Orte. Kein Lernbild stammt aus diesen Fahrten."""
import sys, json, numpy as np, cv2, torch, verfolgen as V; from netz import *
N = lade(sys.argv[1]); N.to('mps').eval(); P = json.load(open('vorlage/gemessen.json'))['p']
for fahrt in sys.argv[2:]:
    Z = [json.loads(z) for z in open('training/fahrt/%s/wahrheit.jsonl' % fahrt)]; F = []; bahn = V.Bahn(P); v = V.Verfolger(bahn)
    for i in range(0, len(Z), 32):
        x = torch.from_numpy(np.stack([cv2.imread('training/fahrt/%s/%05d.jpg' % (fahrt, j)) for j in range(i, min(len(Z), i + 32))])).to('mps').permute(0, 3, 1, 2).float() / 127.5 - 1
        with torch.no_grad(): F += lies(*[q.float().cpu() for q in N(x)])
    z = dict(neu=[0, 0, []], alt=[0, 0, []])
    for d, f in zip(Z, F):
        s = v.nimm(d['t'], f)
        for a in d['autos']:
            if abs(a['quer']) > .06 and abs(a['dreh']) > .3 or d['t'] < 3: continue
            for wer, ort in (('neu', s[a['nr']][0] if a['nr'] in s else None), ('alt', d['alt'].get(str(a['nr'])))):
                e = 9. if ort is None else abs((ort - a['s'] + .5) % 1 - .5) * bahn.L; z[wer][1] += 1; z[wer][0] += e < .15; e < .15 and z[wer][2].append(e)
    print(fahrt, len(Z), 'Bilder |', ' | '.join('%s: %.1f %% auf 15 cm richtig, sonst im Median %.0f mm genau' % (k, 100 * g / max(1, n), 1000 * np.median(e) if e else -1) for k, (g, n, e) in z.items()))
