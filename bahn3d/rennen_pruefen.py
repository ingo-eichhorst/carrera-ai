"""rennen_pruefen.py NETZ.pt AUFNAHME …: ganze Aufnahmen durch Netz und Verfolgung. Wahrheit: die Zähllinie der Control Unit. Zum Vergleich, was die alte Erkennung damals meldete."""
import sys, os, json, bisect, time, numpy as np, cv2, torch; sys.path.insert(0, '../rundenzaehler'); import aufnahme, einmessen_kern as E, verfolgen as V; from netz import *
G = 'mps'; N = Netz(); N.load_state_dict(torch.load(sys.argv[1], map_location='cpu')); N.to(G).eval(); ges = dict(neu=[0, 0], alt=[0, 0]); os.makedirs('training/funde', exist_ok=True); marke = os.path.basename(sys.argv[1])[:-3]
for auf in sys.argv[2:]:
    a = aufnahme.Aufnahme('../rundenzaehler/aufnahmen/2026-12-27-%s-von-hand' % auf); d = a.daten; F, T, p = [], [], None; t0 = time.time(); X = []
    def los():
        x = torch.from_numpy(np.stack(X)).to(G).permute(0, 3, 1, 2).float() / 127.5 - 1
        with torch.no_grad(): F.extend(lies(*[q.float().cpu() for q in N(x)]))
        X.clear()
    for t, b in a.bilder():
        b = b if b.shape[1] == 480 else cv2.resize(b, (480, 360), interpolation=cv2.INTER_AREA)
        if p is None: p, rest = E.passe(b, d['kamera']['p'])
        X.append(b); T.append(t); len(X) == 32 and los()
    if X: los()
    np.save('training/funde/%s_%s.npy' % (marke, auf), np.array([[t, *[z for n in NR for z in f[n]]] for t, f in zip(T, F)])); v = V.Verfolger(V.Bahn(p)); st = [v.nimm(t, f) for t, f in zip(T, F)]; alt = [e for e in d['ereignisse'] if e[1] == 'autos']; at = [e[0] for e in alt]; z = []
    for e in d['ereignisse']:
        if e[1] != 'linie' or e[2] not in NR or e[0] < T[0] + 1.: continue
        i = min(range(len(T)), key=lambda i: abs(T[i] - e[0] + .03)); s = st[i].get(e[2]); neu = s is not None and s[3] < .5 and abs((s[0] + .5) % 1 - .5) * V.Bahn(p).L < .45; j = max(0, bisect.bisect_right(at, e[0]) - 1); q = next((x for x in alt[j][2] if x[0] == e[2]), None); al = q is not None and abs((q[1] + .5) % 1 - .5) * 8.8485 < .45; ges['neu'][0] += neu; ges['neu'][1] += 1; ges['alt'][0] += al; ges['alt'][1] += 1; z.append((e[2], round(e[0], 1), 'neu ' + ('ja' if neu else 'NEIN ' + str(None if s is None else (round(float(s[0]), 2), round(float(s[3]), 1)))), 'alt ' + ('ja' if al else 'nein')))
    print(auf, len(T), 'Bilder, %.0f s, Netz sieht im Mittel %.2f Autos je Bild' % (time.time() - t0, np.mean([[f[n][2] > .35 for n in NR] for f in F]) * 4), flush=True); [print('    ', *q) for q in z if 'NEIN' in q[2]]
print('Zähllinie: neu %d von %d richtig, alt %d von %d' % (*ges['neu'], *ges['alt']))
