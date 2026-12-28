# Suche nach Achten: Zufallsskelette, exakt schließend gefüllt, dann Verbesserung. Aufruf: python suche.py SEED SEKUNDEN k1|gross MIN_RICHTUNGSWECHSEL MIN_RADIEN
import sys, time, json, random, glob
import acht
from acht import *
seed = int(sys.argv[1]); secs = float(sys.argv[2]); mix = sys.argv[3]; ch = int(sys.argv[4]); ra = int(sys.argv[5])
acht.VMIN.update(changes=ch, radii=ra)
radii = {'k1': (3, 3, 3, 3, 5, 5, 7), 'gross': (3, 3, 5, 5, 5, 7, 7), 'alt': (3, 3, 3, 3, 5, 5, 7)}[mix]
rng = random.Random(seed); t = time.time(); starts = []
if mix == 'alt':   # von den bisherigen besten Entwürfen aus weiter variieren
    for f in sorted(glob.glob('opt3_*.json')):
        starts += [seq for sc, seq, rot, res in json.load(open(f))[:5]]
    rng.shuffle(starts)
else:
    pool = []
    while time.time() - t < secs * 0.3:
        sk = skeleton(rng, (4, 9), radii)
        if not sk or len(sk) > 30: continue
        for _ in range(12):
            seq = fill(sk, rng)
            if not seq: continue
            sc, rot, res = best_rot(seq)
            if sc > -1e8: pool.append((sc, seq))
    pool.sort(key=lambda b: -b[0]); seen = set()
    for sc, seq in pool:
        key = tuple(t for t in seq if t[-1] in '+-')
        if key in seen: continue
        seen.add(key); starts.append(seq)
out = []
for seq in starts:
    if time.time() - t > secs: break
    out.append(improve(seq, rng, 900 if mix == 'alt' else 700))
out.sort(key=lambda b: -b[0])
clean = lambda r: {k: (float(v) if not isinstance(v, (tuple, list)) else [float(x) for x in v]) for k, v in r.items()}
json.dump([(sc, seq, rot, clean(res)) for sc, seq, rot, res in out], open(f'opt4_{mix}_{seed}.json', 'w'))
print(seed, mix, len(starts), len(out), round(out[0][0]) if out else None)
