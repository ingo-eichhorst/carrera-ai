"""Rechnet die Szene vom 27.12., 19:38 je Lampe einzeln (linear) und legt sie in schichten/ ab. licht_rechnen.py [PROBEN] [MASSSTAB]"""
import sys, os, time, numpy as np, szene as S
proben, k = int(sys.argv[1]) if len(sys.argv) > 1 else 32, float(sys.argv[2]) if len(sys.argv) > 2 else .5
os.makedirs('schichten', exist_ok=True); A = S.baue(); [S.stelle(A[n], s, q) for n, s, q in ((1, .063, .05), (2, .755, -.05), (5, .496, -.05), (6, .769, .05))]
for name in [*S.LAMPEN, 'Auto 1', 'Auto 2', 'Auto 5', 'Auto 6', 'eigen']:
    t = time.time(); S.nur(name); b = S.rendere(proben, k); np.save('schichten/%s.npy' % name, b.astype(np.float16)); print(name, '%.1f s' % (time.time() - t), 'mittel %.4f' % b.mean(), flush=True)
