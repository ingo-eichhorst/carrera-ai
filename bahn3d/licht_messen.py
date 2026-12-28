"""Gleicht Lampen, Materialhelligkeit und Tonkurve des iPhones am echten Foto ab. Ergebnis: vorlage/licht-1938.json (Lampen, Kurve, Farbmatrix) und Korrekturfaktoren je Material."""
import json, glob, os, sys, numpy as np, cv2
from scipy.optimize import nnls
lin = lambda b: np.where(b <= .04045, b / 12.92, ((b + .055) / 1.055) ** 2.4)
S = {os.path.basename(f)[:-4]: np.load(f).astype(np.float32) for f in sorted(glob.glob('schichten/*.npy')) if not os.path.basename(f).startswith('_')}; N = list(S); h, w = S[N[0]].shape[:2]; K = np.load('schichten/_kennung.npy'); namen = {int(a): b for a, b in json.load(open('schichten/_namen.json')).items()}; nr = {b: a for a, b in namen.items()}
foto = cv2.resize(cv2.imread('vorlage/echt-2026-12-27-1938.png'), (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255; F = lin(foto).astype(np.float32); LUM = np.float32([.0722, .7152, .2126])
GUT = ['Boden', 'Wand', 'Fahrbahn', 'Randstreifen', 'Türrahmen', 'Rollladen', 'Fußleiste']      # daran wird gemessen; Baum, Kabel und Autos sitzen nicht pixelgenau
maske = {m: cv2.erode((K == nr[m]).astype(np.uint8), np.ones((3, 3))) > 0 for m in GUT if m in nr}; alle = np.any(list(maske.values()), 0); y, x = np.nonzero(alle); R = np.random.default_rng(0); z = R.choice(len(y), min(9000, len(y)), replace=False); y, x = y[z], x[z]; art = K[y, x]
gl = lambda b: cv2.GaussianBlur(b, (0, 0), 1.5); Y = gl(F)[y, x]; X = np.stack([gl(S[n])[y, x] for n in N], 1); fak = {m: np.ones(3) for m in maske}; kx = np.linspace(-9, 1, 21); kurve = kx.copy(); farbe = np.ones(3); gewicht = np.zeros(len(N))
decke = [i for i, n in enumerate(N) if n.startswith('Decke') or n in ('Tür', 'Seite')]; gewicht[decke] = .1
for runde in range(25):
    f = np.ones((len(y), 3)); 
    for m in maske: f[art == nr[m]] = fak[m]
    G = np.exp2(np.interp(np.log2(np.maximum(Y @ LUM, 1e-4)), kurve, kx)); Xl = np.einsum('ijk,k->ij', X * f[:, None], LUM * farbe); W = 1 / (G + .02)      # Foto zurück durch die Tonkurve
    r = Xl[:, decke] @ gewicht[decke] / G; W *= 1 / (1 + ((r - 1) / .25) ** 2) if runde > 2 else 1; ww = np.sqrt(sum(((art == nr[m]) / max(1, (art == nr[m]).sum())) for m in maske)); A = Xl[:, decke] * (W * ww)[:, None]; reg = 4e-3 * np.diag(np.linalg.norm(A, axis=0).mean() * np.ones(len(decke))); gewicht[decke] = nnls(np.vstack([A, reg]), np.r_[G * W * ww, np.zeros(len(decke))])[0]
    M = np.einsum('ijk,j->ik', X * f[:, None], gewicht) * farbe; lm, ly = np.log2(np.maximum(M @ LUM, 1e-4)), np.log2(np.maximum(Y @ LUM, 1e-4))
    neu = np.interp(kx, *(lambda b: (b[0], np.maximum.accumulate(b[1])))(tuple(np.array([(np.median(lm[q]), np.median(ly[q])) for q in np.array_split(np.argsort(lm), 16)]).T))); o = kx > lm.max() - .3; neu[o] = neu[~o][-1] + .8 * (kx[o] - kx[~o][-1]) if o.any() else neu[o]; neu = np.where(kx < lm.min(), kx + (neu[np.searchsorted(kx, lm.min()).clip(0, 20)] - kx[np.searchsorted(kx, lm.min()).clip(0, 20)]), neu); kurve = .5 * kurve + .5 * np.maximum.accumulate(neu + np.arange(21) * 1e-4)
    soll = Y * (np.exp2(np.interp(ly, kurve, kx)) / np.exp2(ly))[:, None]; wa = art == nr['Türrahmen']; farbe *= (np.median(soll[wa] / np.maximum(M[wa], 1e-4), 0) / np.median((soll[wa] @ LUM) / np.maximum(M[wa] @ LUM, 1e-4))) ** .5      # Weißabgleich am Türrahmen
    if runde > 5:
        for m in maske:
            if m in ('Türrahmen',): continue
            q = art == nr[m]; fak[m] = np.clip(fak[m] * np.clip(np.median(soll[q] / np.maximum(M[q], 1e-4), 0), .7, 1.4) ** .3, .15, 5)
def zeige(M): 
    l = M @ LUM; return np.clip(np.where((v := np.clip(M * (np.exp2(np.interp(np.log2(np.maximum(l, 1e-4)), kx, kurve)) / np.maximum(l, 1e-4))[..., None], 0, 1)) <= .0031308, 12.92 * v, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055), 0, 1)
FB = np.ones((h, w, 3), np.float32)
for m in maske: FB[K == nr[m]] = fak[m]
extra = {'Auto 1': .5, 'Auto 2': .6, 'Auto 5': 1.2, 'Auto 6': 7., 'eigen': .25}; gewicht = [extra.get(n, float(g)) for n, g in zip(N, gewicht)]; bild = zeige(sum(S[n] * g for n, g in zip(N, gewicht)) * FB * farbe)
print('Lampen', {n: round(g, 3) for n, g in zip(N, gewicht) if g > .004}); print('Farbe BGR', np.round(farbe, 3)); print('Material mal', {m: np.round(v[::-1], 2).tolist() for m, v in fak.items()}); print('Tonkurve (Blenden) hinein/heraus', [(round(a, 1), round(b, 1)) for a, b in zip(kx[::3], kurve[::3])])
d = np.abs(bild - foto) * 255; print('Unterschied je Bildpunkt auf Bahn, Boden, Wand: Median %.1f, Mittel %.1f von 255' % (np.median(d[alle]), d[alle].mean())); [print('   %-13s Mittel %.1f' % (m, d[v].mean())) for m, v in maske.items()]
json.dump(dict(lampen=dict(zip(N, gewicht)), farbe=farbe.tolist(), kurve_x=kx.tolist(), kurve_y=kurve.tolist()), open('vorlage/licht-1938.json', 'w'), indent=1); alt = json.load(open('vorlage/material-faktor.json')) if os.path.exists('vorlage/material-faktor.json') else {}; json.dump({**alt, **{m: (v * np.array(alt.get(m, [1, 1, 1]))).tolist() for m, v in fak.items()}}, open('vorlage/material-faktor.json', 'w')); cv2.imwrite('bilder/vergleich.png', (np.hstack([foto, bild]) * 255).astype(np.uint8))
