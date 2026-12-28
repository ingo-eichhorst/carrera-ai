"""echt.py NETZ.pt AUS [JE_AUFNAHME]: beschriftet echte Bilder selbst. Ein Auto zählt nur, wenn die damalige Erkennung und das Netz es unabhängig am selben Ort sehen;
was unsicher ist, wird beim Lernen nicht gewertet ("gilt": nur diese Autos). Die Prüfrennen vom 27.12. (ab 17:49) bleiben ausgeschlossen."""
import sys, os, json, glob, time, numpy as np, cv2, torch; sys.path.insert(0, '../rundenzaehler'); import aufnahme, verfolgen as V; from netz import *
netz, aus, je = sys.argv[1], 'training/' + sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 40; os.makedirs(aus, exist_ok=True); G = 'mps'; N = lade(netz).to(G).eval(); B = '../rundenzaehler/'; n = 0; je_auto = {k: 0 for k in NR}; offen = dict(je_auto); t0 = time.time(); gesehen = set(); lab = open(aus + '/labels.jsonl', 'w'); quellen = {}
for o in sorted(glob.glob(B + 'aufnahmen/2026-12-2*') + glob.glob(B + 'testdaten/aufnahmen/2026-12-2*')):
    name = os.path.basename(o)
    if name >= '2026-12-27-17' and not name.startswith('2026-12-27-170') or name.startswith(('2026-12-27-1307', '2026-12-27-1233', '2026-12-26-1249')): continue      # Prüfrennen vom Abend; dazu drei Aufnahmen bei Tageslicht
    try: a = aufnahme.Aufnahme(o); d = a.daten; bi = d['bilder']; ev = [e for e in d['ereignisse'] if e[1] == 'autos']
    except Exception: continue
    if len(bi) < 60 or not d.get('kamera') or len(ev) < 20: continue
    et = np.array([e[0] for e in ev]); wahl = set(int(i) for i in np.linspace(8, len(bi) - 4, je)); X, T = [], []
    with open(o + '/bilder.bin', 'rb') as f:                            # nur die gewählten Bilder lesen
        for i in sorted(wahl): t, stelle, laenge = bi[i]; f.seek(stelle); b = cv2.imdecode(np.frombuffer(f.read(laenge), np.uint8), 1); X.append(b if b.shape[1] == 480 else cv2.resize(b, (480, 360), interpolation=cv2.INTER_AREA)); T.append(t)
    P, VV = [], []
    for k in range(0, len(X), 32):
        with torch.no_grad(): q = N(torch.from_numpy(np.stack(X[k:k + 32])).to(G).permute(0, 3, 1, 2).float() / 127.5 - 1); P.append(torch.sigmoid(q[0][:, :4]).float().cpu().numpy()); VV.append(q[1].float().cpu().numpy())
    P, VV = np.concatenate(P), np.concatenate(VV); bahn = V.Bahn(np.array(d['kamera']['p'])); m = len(bahn.s)
    for x, t, p, v in zip(X, T, P, VV):
        j = int(abs(et - t).argmin())
        if abs(et[j] - t) > .15: continue
        autos, da = {}, set()
        for nr, s, quer, tempo, alter in ev[j][2]:
            if nr not in NR: continue
            da.add(nr); c = NR.index(nr)
            if alter > .15: offen[nr] += 1; continue
            i = int(((s + tempo * (t - et[j] + .03) / bahn.L) % 1) * m) % m; ort = bahn.spur[2 if quer > .09 else 0 if quer > 0 else 1][i]
            if not (8 < ort[0] < 472 and 8 < ort[1] < 352): continue
            gx, gy = int(ort[0] / 4), int(ort[1] / 4); y0, x0 = max(0, gy - 4), max(0, gx - 4); f = p[c, y0:gy + 5, x0:gx + 5]; yy, xx = np.unravel_index(f.argmax(), f.shape); yy, xx = yy + y0, xx + x0; s_ = p[c, yy, xx]
            q = p[c].copy(); q[max(0, yy - 5):yy + 6, max(0, xx - 5):xx + 6] = 0; q[36:47, 29:40] = 0 if s_ < .5 else q[36:47, 29:40]; fremd = np.delete(p[:, max(0, yy - 1):yy + 2, max(0, xx - 1):xx + 2].max((1, 2)), c).max()      # Karomuster am Ziel täuscht das erste Netz
            if s_ < .30 or fremd > .5 * s_ or q.max() > .8 * s_: offen[nr] += 1; continue          # das Netz sieht dort nicht genau dieses Auto
            autos[str(nr)] = [round(float((xx + .5 + v[2 * c, yy, xx]) * 4), 1), round(float((yy + .5 + v[2 * c + 1, yy, xx]) * 4), 1), 1., 0, 0, 0]
        z = list(autos.values()); kurz = cv2.resize(x, (16, 12)).tobytes()
        if not autos or kurz in gesehen or any(np.hypot(z[a_][0] - z[b_][0], z[a_][1] - z[b_][1]) < 7 for a_ in range(len(z)) for b_ in range(a_)): continue
        gesehen.add(kurz); cv2.imwrite('%s/%05d.jpg' % (aus, n), x, [cv2.IMWRITE_JPEG_QUALITY, 95]); lab.write(json.dumps(dict(bild='%05d.jpg' % n, quelle=name, autos=autos, gilt=[int(k) for k in autos], alle=bool(d.get('dabei')) and set(d['dabei']) <= {int(k) for k in autos})) + '\n'); n += 1; quellen[name[5:15]] = quellen.get(name[5:15], 0) + 1
        for k in autos: je_auto[int(k)] += 1
lab.close(); print('%d echte Bilder, sicher %s, offen gelassen %s, %.0f s' % (n, je_auto, offen, time.time() - t0)); print(quellen)
R = np.random.default_rng(0); L = [json.loads(z) for z in open(aus + '/labels.jsonl')]; Z = []; F = {'1': (255, 90, 40), '2': (40, 40, 255), '5': (255, 255, 255), '6': (255, 230, 60)}
for i in sorted(R.choice(len(L), 20, replace=False)):
    b = cv2.imread(aus + '/' + L[i]['bild']); [cv2.circle(b, (int(q[0]), int(q[1])), 12, F[k], 2) for k, q in L[i]['autos'].items()]; cv2.putText(b, L[i]['quelle'][5:17], (4, 350), 0, .5, (0, 255, 0), 1); Z.append(b)
cv2.imwrite(sys.argv[4] if len(sys.argv) > 4 else 'training/echt.jpg', np.vstack([np.hstack(Z[i:i + 5]) for i in range(0, 20, 5)]))
