"""Vier echte Lichtlagen (Abend, Nacht, Tag, Dämmerung) im schnellen Verfahren nachstellen: je Lampe Stärke und Farbe aus der Aufnahme. Ergebnis: vorlage/licht-vier.json"""
import sys, json, time; import szene as S; import numpy as np, cv2; import kamerabild as C; from scipy.optimize import nnls
sys.path.insert(0, S.H + '/../rundenzaehler'); import aufnahme
AUF = S.H + '/../rundenzaehler/'; REF = dict(abend=('aufnahmen/2026-12-27-193910-von-hand', 6, False), nacht=('testdaten/aufnahmen/2026-12-26-2256-dunkel-auf-der-bruecke-hellblau-darunter', 3, False), tag=('aufnahmen/2026-12-27-123358-von-hand', 3, True), daemmerung=('aufnahmen/2026-12-27-153910-von-hand', 3, True))
lin = lambda b: np.where(b <= .04045, b / 12.92, ((b + .055) / 1.055) ** 2.4); A = S.baue(); LUM = C.LUM; erg, Z = {}, []; S.bpy.context.scene.eevee.taa_render_samples = 8
for n in A: S.stelle(A[n], .3 + n * .01, .05); [setattr(o, 'hide_render', True) for o in [A[n], *A[n].children]]
GUT = ['Boden', 'Wand', 'Fahrbahn', 'Randstreifen', 'Türrahmen', 'Fußleiste']
for name, (datei, wann, tag) in REF.items():
    import glob; a = aufnahme.Aufnahme(glob.glob(AUF + datei + '*')[0]); b = next(x for t, x in a.bilder() if t > wann); b = cv2.resize(b, (480, 360)); p = np.r_[a.daten['kamera']['p'], S.P[7:]]; S.stelle_kamera(p); S.tageszeit(tag); K, namen = S.kennung(.5); nr = {v: k for k, v in namen.items()}
    N, X = [*S.LAMPEN, 'Welt'], []; gl = lambda b: cv2.GaussianBlur(b, (0, 0), 2)
    for l in N: S.setze_licht({l: 1.}); X.append(gl(S.rendere(motor='BLENDER_EEVEE', massstab=.5)))
    X = np.stack(X, 2); F = lin(b.astype(np.float32) / 255); y = np.log2(np.maximum(F @ LUM, 1e-4)); G = gl((F * (np.exp2(np.interp(y, C.KY + np.arange(21) * 1e-6, C.KX)) / np.exp2(y))[..., None]).astype(np.float32))
    m = np.isin(K, [nr[g] for g in GUT]); m = cv2.erode(m.astype(np.uint8), np.ones((3, 3))) > 0; w = np.zeros(K.shape); [w.__setitem__(K == nr[g], 1 / max(1, (K == nr[g]).sum())) for g in GUT]; q = np.flatnonzero(m.ravel()); W = np.zeros((len(N), 3)); r = np.ones(len(q))
    for _ in range(8):
        for c in range(3): V = np.sqrt(w.ravel()[q] * r) / (G[..., c].ravel()[q] + .03); M = X[..., c].reshape(-1, len(N))[q] * V[:, None]; W[:, c] = nnls(np.vstack([M, .02 * np.linalg.norm(M, axis=0).mean() * np.eye(len(N))]), np.r_[G[..., c].ravel()[q] * V, np.zeros(len(N))])[0]
        e = (np.einsum('ijkc,kc->ijc', X, W) @ LUM).ravel()[q] / ((G @ LUM).ravel()[q] + .01); r = 1 / (1 + ((e - 1) / .35) ** 2)
    M = np.einsum('ijkc,kc->ijc', X, W).astype(np.float32); alt = C.NORMAL; C.NORMAL = None; f = C.FARBE.copy(); C.FARBE = np.float32([1, 1, 1]); bild = C.zeige(M, weiss=1., rauschen=0); C.NORMAL, C.FARBE = alt, f; d = np.abs(bild.astype(float) - b)[m]; print('%-10s Unterschied Median %.0f, Mittel %.0f von 255 | stärkste Lampen %s' % (name, np.median(d), d.mean(), [(N[i], np.round(W[i][::-1], 2).tolist()) for i in np.argsort(-W.sum(1))[:3]]), flush=True)
    erg[name] = dict(lampen={n: (W[i] / C.FARBE).tolist() for i, n in enumerate(N) if W[i].sum() > 1e-4}, tag=tag, helligkeit=float(C.mittel(M))); Z.append(np.hstack([b, bild]))
json.dump(erg, open('vorlage/licht-vier.json', 'w'), indent=1); cv2.imwrite('bilder/licht-vier.png', np.vstack([np.hstack(Z[:2]), np.hstack(Z[2:])]))
