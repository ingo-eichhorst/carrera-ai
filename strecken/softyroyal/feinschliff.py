# Feinschliff eines Entwurfs. Aufruf: python feinschliff.py DATEI INDEX NAME SEKUNDEN ['{"oh":80}'] [SEED]
# Feinschliff eines Entwurfs: mehrere Abkühlläufe, Charakter (Richtungswechsel, Radien) bleibt als Untergrenze erhalten
import json, sys, random, time
import acht
from acht import *
from zeichne import merge, render
f, k, tag, secs = sys.argv[1], int(sys.argv[2]), sys.argv[3], float(sys.argv[4])
d = json.load(open(f)); sc, seq, rot, res = d if isinstance(d[0], (int, float)) else d[k]
vv = variety(seq); acht.VMIN.update(changes=vv['changes'], radii=vv['radii'])
if len(sys.argv) > 5: acht.W.update(json.loads(sys.argv[5]))
t = time.time(); best = None; r = 0
while time.time() - t < secs:
    cur = improve(seq if best is None or r % 2 == 0 else best[1], random.Random(r * 31 + k + (int(sys.argv[6]) if len(sys.argv) > 6 else 0)), 1200, T0=150 if r % 2 == 0 else 60)
    if best is None or cur[0] > best[0]: best = cur
    r += 1
sc, sq, rot, res = best; sq = merge(sq)
clean = lambda r: {a: (float(b) if not isinstance(b, (tuple, list)) else [float(x) for x in b]) for a, b in r.items()}
res = evaluate(sq, rot); sc = score(sq, res)
json.dump((sc, sq, rot, clean(res)), open(f'nach4_{tag}.json', 'w'))
render(sq, rot, f'nach4_{tag}.png', f'{tag} {sc:.0f}')
print(tag, round(sc), rot, r, 'Läufe', ' '.join(sq))
print('  ', {a: (round(b) if isinstance(b, float) else b) for a, b in res.items() if a not in ('upper_s', 'lower_s')}, variety(sq))
