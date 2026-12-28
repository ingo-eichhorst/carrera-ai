"""trainiere.py AUS EPOCHEN [--weiter DATEI] [--echt] SATZ …: lernt aus gerechneten Bildern (und mit --echt aus selbst beschrifteten echten)."""
import sys, json, time, os, glob, numpy as np, cv2, torch; from netz import *
arg = [a for a in sys.argv[1:] if not a.startswith('--')]; aus, epochen = arg[0], int(arg[1]); weiter = None
if '--weiter' in sys.argv: weiter = arg.pop(2)
G = 'mps'; BB, AA, GG, EE, RR = [], [], [], [], []       # GG: welche Autos in diesem Bild gewertet werden; EE: echtes Bild
for satz in arg[2:]:
    for z in open('training/%s/labels.jsonl' % satz):
        d = json.loads(z); b = np.fromfile('training/%s/%s' % (satz, d['bild']), np.uint8)
        if len(b): BB.append(b); AA.append(d['autos']); GG.append([1. if nr in d.get('gilt', NR) else 0. for nr in NR] + [1.]); RR.append((d.get('fremde', []), 'gilt' in d and not d.get('alle'), 'gilt' in d));      # fremde Autos; unvollständig beschriftet; echt
        if len(b):  EE.append('gilt' in d)      # als JPG im Speicher, sonst sind es mehrere GB
n = len(BB); bild = lambda j: cv2.imdecode(BB[j], 1); R = np.random.default_rng(0); o = R.permutation(n); nv = min(200, n // 10); EE = np.array(EE); val = o[~EE[o]][:nv]; tr = np.setdiff1d(o, val); ne = int(EE.sum()); tr = np.r_[tr[~EE[tr]], np.repeat(tr[EE[tr]], max(1, round((~EE).sum() / max(1, ne))) if ne else 1)]; print(n, 'Bilder,', len(tr), 'zum Lernen', flush=True)
CW, CH = 256, 192
def ausschnitte(i):
    """Je Bild ein Ausschnitt, meist mit einem Auto darin; Lage auf 4 Bildpunkte genau, damit die Karten passen"""
    B_, P_ = [], np.full((len(i), 4 + 14, 3), np.nan, np.float32); W5 = np.ones((len(i), CH // 4, CW // 4), np.float32)
    for z, j in enumerate(i):
        a = [q for q in [*AA[j].values(), *RR[j][0]] if q[2] >= .2]; x0, y0 = R.integers(0, 480 - CW + 1), R.integers(0, 360 - CH + 1)
        if a and R.random() < .85: q = a[R.integers(len(a))]; x0, y0 = q[0] - R.uniform(20, CW - 20), q[1] - R.uniform(20, CH - 20)
        x0, y0 = int(np.clip(x0, 0, 480 - CW)) // 4 * 4, int(np.clip(y0, 0, 360 - CH)) // 4 * 4; B_.append(bild(j)[y0:y0 + CH, x0:x0 + CW])
        for c, nr in enumerate(NR):
            q = AA[j].get(str(nr))
            if q and q[2] >= .2 and 0 <= q[0] - x0 < CW and 0 <= q[1] - y0 < CH: P_[z, c] = (q[0] - x0) / 4, (q[1] - y0) / 4, 1. if q[2] >= .35 else .6
        for c, q in enumerate([*AA[j].values(), *RR[j][0]][:14]):       # fünfte Karte: jedes Auto
            if q[2] >= .2 and 0 <= q[0] - x0 < CW and 0 <= q[1] - y0 < CH: P_[z, 4 + c] = (q[0] - x0) / 4, (q[1] - y0) / 4, 1. if q[2] >= .35 else .6
        if RR[j][1]: W5[z] = 0; [W5.__setitem__((z, slice(max(0, int(q[1] - y0) // 4 - 3), max(0, int(q[1] - y0) // 4 + 4)), slice(max(0, int(q[0] - x0) // 4 - 3), max(0, int(q[0] - x0) // 4 + 4))), 1) for q in AA[j].values()]
        if RR[j][2]: W5[z, max(0, (156 - y0) // 4):max(0, (216 - y0) // 4), max(0, (158 - x0) // 4):max(0, (218 - x0) // 4)] = 0      # dort parken echte Autos ohne Beschriftung
        for c, stark in ((3, .22), (0, .05), (1, .05), (2, .05), (4, .04)):       # Scheinwerfer blendet genau in die Kamera: Vom Auto bleibt ein heller Fleck mit blauem Schein
            if P_[z, c, 2] > .9 and R.random() < stark:
                yy, xx = np.mgrid[0:CH, 0:CW]; r = (xx - P_[z, c, 0] * 4 - R.normal(0, 1.5)) ** 2 + (yy - P_[z, c, 1] * 4 - R.normal(0, 1.5)) ** 2; hell = np.exp(-r / (2 * R.uniform(3, 6) ** 2))[..., None] * R.uniform(1, 2.2) * np.array([255, 235, 205]) + np.exp(-r / (2 * R.uniform(9, 20) ** 2))[..., None] * R.uniform(.1, .5) * np.array([255, 150, 60])
                B_[z] = np.clip(B_[z] + hell, 0, 255).astype(np.uint8)
    p = torch.from_numpy(P_).to(G); da = ~torch.isnan(p[..., 0]); p = torch.nan_to_num(p, nan=-99.); h, w = CH // 4, CW // 4; yy, xx = torch.meshgrid(torch.arange(h, device=G) + .5, torch.arange(w, device=G) + .5, indexing='ij')
    dx, dy = p[..., 0, None, None] - xx, p[..., 1, None, None] - yy; K = torch.exp(-(dx ** 2 + dy ** 2) / (2 * 1.3 ** 2)); K = torch.where((dx > -.5) & (dx <= .5) & (dy > -.5) & (dy <= .5), torch.ones_like(K), K * .985) * torch.where(da, p[..., 2], 0. * p[..., 2])[..., None, None]
    M = ((dx.abs() < 1.6) & (dy.abs() < 1.6) & da[..., None, None]).float(); naechstes = (dx ** 2 + dy ** 2 + 1e4 * (1 - M))[:, 4:].argmin(1, keepdim=True); nimm = lambda q: torch.cat([q[:, :4], q[:, 4:].gather(1, naechstes)], 1); K5 = torch.cat([K[:, :4], K[:, 4:].amax(1, keepdim=True)], 1); w5 = torch.from_numpy(W5).to(G)[:, None]
    K, dx, dy, M = K5, nimm(dx), nimm(dy), torch.cat([M[:, :4], M[:, 4:].amax(1, keepdim=True)], 1); V = torch.stack([dx, dy], 2).flatten(1, 2) * M.repeat_interleave(2, 1); W = torch.cat([torch.ones_like(K[:, :4]), w5], 1); return np.stack(B_), K, V, M, W, torch.tensor([GG[j] for j in i], device=G)
def bilder(i, stoer, roh=None):
    x = torch.from_numpy(np.stack([bild(j) for j in i]) if roh is None else roh).to(G).permute(0, 3, 1, 2).float() / 255; k = len(i)
    if stoer:                                                           # Farbe, Kontrast, Helligkeit, Unschärfe, Rauschen, abgedeckte Flecken
        z = lambda a, b, c=1: torch.rand(k, c, 1, 1, device=G) * (b - a) + a; x = x.clamp(1e-4, 1) ** z(.65, 1.5); x = x * z(.75, 1.3) * z(.88, 1.12, 3); g = x.mean(1, keepdim=True); x = g + (x - g) * z(.6, 1.7); m = x.mean((1, 2, 3), keepdim=True); x = m + (x - m) * z(.75, 1.4)
        if R.random() < .4: s = float(R.uniform(.4, 1.1)); w = torch.exp(-torch.arange(-2, 3, device=G).float() ** 2 / (2 * s * s)); w = (w / w.sum()).view(1, 1, 1, 5).repeat(3, 1, 1, 1); x = F.conv2d(F.conv2d(x, w, padding=(0, 2), groups=3), w.transpose(2, 3), padding=(2, 0), groups=3)
        x = x + torch.randn_like(x) * z(0, .035)
        for j in range(k):
            for _ in range(R.integers(0, 4)): h, b = R.integers(6, 40, 2); y0, x0 = R.integers(0, CH - 10), R.integers(0, CW - 10); x[j, :, y0:y0 + h, x0:x0 + b] = torch.rand(3, 1, 1, device=G) * (1 if R.random() < .5 else .2)
    return x.clamp(0, 1) * 2 - 1
N = (lade(weiter) if weiter else Netz()).to(G); print('%.2f Mio. Werte' % (sum(p.numel() for p in N.parameters()) / 1e6)); bs = 16; schritte = epochen * (len(tr) // bs); opt = torch.optim.AdamW(N.parameters(), 1.5e-3 if not weiter else 5e-4, weight_decay=1e-2); plan_ = torch.optim.lr_scheduler.OneCycleLR(opt, 2.5e-3 if not weiter else 8e-4, total_steps=schritte + 1, pct_start=.15); t0 = time.time()
def pruefe(i):
    N.eval(); g = f = v = 0
    with torch.no_grad():
        for a in range(0, len(i), 32):
            j = i[a:a + 32]; e = lies(*[q.float().cpu() for q in N(bilder(j, False))])
            for jj, r in zip(j, e):
                for nr in NR:
                    s = AA[jj].get(str(nr)); da = s is not None and s[2] >= .35 and 0 < s[0] < 480 and 0 < s[1] < 360; x, y, p = r[nr]
                    if da: ok = p > .35 and np.hypot(x - s[0], y - s[1]) < 8; g += ok; v += not ok
                    elif s is None: f += p > .35
    N.train(); return g / max(1, g + v), f
for ep in range(epochen):
    R.shuffle(tr); l = 0.
    for a in range(0, len(tr) - bs + 1, bs):
        i = tr[a:a + bs]; q, Kc, Vc, Mc, Wc, Gc = ausschnitte(i); k, v = N(bilder(i, True, q)); k = torch.where((Gc[..., None, None] > 0) & (Wc > 0), k, torch.where(Kc > .99, 20., -20.)); L = verlust(k, v, Kc, Vc, Mc); opt.zero_grad(); L.backward(); torch.nn.utils.clip_grad_norm_(N.parameters(), 5.); opt.step(); plan_.step(); l += L.detach()
    print('Runde %2d Verlust %.3f' % (ep + 1, float(l) / (len(tr) // bs)), 'gerechnete Prüfbilder: %.1f %% richtig, %d Geister' % (100 * (p := pruefe(val))[0], p[1]) if ep % 3 == 2 or ep == epochen - 1 else '', '%.0f s' % (time.time() - t0), flush=True); torch.save(N.state_dict(), aus)
