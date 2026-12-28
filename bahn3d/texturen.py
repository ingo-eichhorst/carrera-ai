"""Oberflächen: Fahrbahn (1 mm je Bildpunkt längs, .5 mm quer) gezeichnet nach Plan und Foto, Randstreifen, Boden aus dem Foto."""
import json, sys, os, math, numpy as np, cv2
H = os.path.dirname(os.path.abspath(__file__)); V = os.path.join(H, 'vorlage'); T = os.path.join(H, 'texturen'); os.makedirs(T, exist_ok=True); R_ = os.path.join(H, '..', 'rundenzaehler'); OBEN = .018
d = json.load(open(os.path.join(R_, 'strecke.json'))); g = json.load(open(os.path.join(V, 'gemessen.json'))); p, L, n = np.array(g['p']), d['L'], len(d['s'])
q = np.array(d['quer']); m = np.array(d['mitte']) + (0, OBEN, 0) + np.array(g['delta'])[:, None] * q; foto = cv2.imread(os.path.join(V, 'echt-2026-12-27-1938.png')); R = np.random.default_rng(3)
def pro(X):
    K = np.array([[p[0], 0, 480], [0, p[0], 360], [0, 0, 1.]]); return cv2.projectPoints(np.asarray(X, float).reshape(-1, 1, 3), p[1:4], p[4:7], K, np.array([p[7], p[8], 0, 0]))[0].reshape(-1, 2).astype(np.float32)
# ---------------- Fahrbahn: Spalte = längs, Zeile = quer von -.21 bis +.21
W, Q, QM = round(L * 1000), 840, .21; fx = lambda s: s * 1000.; fy = lambda o: (np.asarray(o) + QM) * 2000.
farbe = np.full((Q, W, 3), (37, 36, 35), np.float32); metall = np.zeros((Q, W), np.float32); tief = np.full((Q, W), 128, np.float32)
farbe += (cv2.GaussianBlur(R.normal(0, 1, (Q, W)).astype(np.float32), (0, 0), 1.2) * 4 + cv2.resize(R.normal(0, 1.6, (12, W // 60)).astype(np.float32), (W, Q), interpolation=cv2.INTER_CUBIC))[..., None]
def strich(bild, s, o, breite, wert):                                   # breite in m; quer und längs verschieden aufgelöst, deshalb als Flächenband
    s, o = np.asarray(s, float), np.asarray(o, float); a = np.stack([fx(s), fy(o - breite / 2)], 1); b = np.stack([fx(s), fy(o + breite / 2)], 1); poly = np.round(np.concatenate([a, b[::-1]]) * 16).astype(np.int32)
    for v in (-W, 0, W): cv2.fillPoly(bild, [poly + (v * 16, 0)], wert, cv2.LINE_AA, 4)
def spur(s, o):                                                        # zwei Schienen, dazwischen der Schlitz
    neig = np.hypot(1, np.gradient(o, s)); 
    strich(farbe, s, o, .0185 * neig.max() ** .0, (30, 29, 28))
    for r in (-.0065, .0065): strich(farbe, s, o + r * neig, .0024, (178, 186, 190)); strich(metall, s, o + r * neig, .0024, 255); strich(tief, s, o + r * neig, .0024, 150)
    strich(farbe, s, o, .0032, (4, 4, 4)); strich(tief, s, o, .0032, 0)
S = np.array(d['s']); weich = lambda u: u * u * (3 - 2 * u); box = np.array([np.nan if b is None else b for b in d['boxspur']], float); ib = np.flatnonzero(~np.isnan(box) & (np.nan_to_num(box) > .0501))
ganz = np.r_[S, L]
for w in d['weichen']: u = np.linspace(0, 1, 60); [spur(w + u * .46, a * (1 - 2 * weich(u))) for a in (.05, -.05)]
spur(S[ib[0]:ib[-1] + 1], box[ib[0]:ib[-1] + 1])
for o in (.05, -.05): spur(ganz, np.full(len(ganz), o))
# Mittelstriche: Takt aus dem Foto
band = cv2.imread(os.path.join(V, 'bahn-abgewickelt.png')).astype(np.float32).max(2); mitte = band[127:134].max(0); takt = min(np.arange(.050, .075, .0001), key=lambda t: -abs(np.sum((np.clip(mitte, 60, 200) - 120) * np.exp(2j * np.pi * S / t)))); phase = np.angle(np.sum((np.clip(mitte, 60, 200) - 120) * np.exp(2j * np.pi * S / takt)))
print('Mittelstrich alle %.1f mm' % (takt * 1000)); start = S[int(np.argmax(mitte[:120] > 0))]
for i in range(int(L / takt) + 1):
    c = (i * takt + phase / (2 * np.pi) * takt) % L; j = int(c / L * n) % n
    if mitte[max(0, j - 3):j + 4].max() > 95 or not .55 < c < 1.02: strich(farbe, [c - takt * .31, c + takt * .31], [0, 0], .0045, (196, 208, 206))
# Start-Ziel quer über die Bahn, wie auf dem Foto
z = .5139; mm = lambda s, o: (int(fx(s)), int(fy(o)))
for k in range(2):
    for a, b in ((-.098, -.052), (.052, .098)):
        for i, o in enumerate(np.arange(a, b, .0115)): cv2.rectangle(farbe, mm(z - .0115 + k * .0115, o), mm(z + k * .0115, o + .0115), (205, 212, 210) if (i + k) % 2 else (24, 24, 24), -1)
cv2.rectangle(farbe, mm(z - .014, -.036), mm(z + .014, .036), (205, 212, 210), -1)
t = np.full((168, 330, 3), (205, 212, 210), np.uint8); cv2.putText(t, 'START', (38, 74), 0, 2.4, (22, 22, 22), 11, cv2.LINE_AA); cv2.putText(t, 'FINISH', (30, 154), 0, 2.4, (22, 22, 22), 11, cv2.LINE_AA)
t = cv2.rotate(cv2.resize(t, (144, 28), interpolation=cv2.INTER_AREA), cv2.ROTATE_90_CLOCKWISE); x0, y0 = mm(z - .014, -.036); farbe[y0:y0 + 144, x0:x0 + 28] = t
for s0 in (z - .05, z + .02): cv2.rectangle(farbe, mm(s0, -.135), mm(s0 + .026, -.122), (40, 40, 200), -1); cv2.rectangle(farbe, mm(s0 + .004, -.131), mm(s0 + .022, -.126), (210, 215, 235), -1)
for a, b, c in (((z - .035, .172), (z - .035, .196), (z - .008, .184)), ((z + .035, .172), (z + .035, .196), (z + .008, .184))):      # Tankfeld
    cv2.fillPoly(farbe, [np.int32([mm(*a), mm(*b), mm(*c)])], (120, 126, 124), cv2.LINE_AA)
# Stöße der Bahnteile
sys.path.insert(0, os.path.join(H, '..', 'strecken', 'softyroyal'))
try:
    import sbp_sim; plan = json.load(open(os.path.join(H, '..', 'strecken', 'softyroyal', 'aktuelle_bahn_20261220.sbp'))); r = sbp_sim.runde(sbp_sim.teile(plan)); r = r[0] if isinstance(r, tuple) else r; laengen = [x[0]['L'] / 1000 for x in r]; print(len(laengen), 'Teile, Summe %.3f m' % sum(laengen)); stoss = np.cumsum(laengen) * L / sum(laengen)
except Exception as e: print('Stöße aus dem Plan nicht lesbar:', type(e).__name__, e); stoss = np.arange(.345, L, .345)
for s in stoss: strich(farbe, [s % L - .0006, s % L + .0006], [0, 0], .40, (12, 12, 12)); strich(tief, [s % L - .0006, s % L + .0006], [0, 0], .40, 60)
cv2.imwrite(os.path.join(T, 'bahn-farbe.png'), np.clip(farbe, 0, 255).astype(np.uint8)); cv2.imwrite(os.path.join(T, 'bahn-metall.png'), metall.astype(np.uint8)); cv2.imwrite(os.path.join(T, 'bahn-hoehe.png'), tief.astype(np.uint8))
# ---------------- Randstreifen: wo liegt gelb zwischen 16 und 19,5 cm neben der Mitte?
b = cv2.imread(os.path.join(V, 'bahn-abgewickelt.png')); off = np.arange(-.26, .2601, .002); hsv = cv2.cvtColor(b, cv2.COLOR_BGR2HSV).astype(int); gelb = (abs(hsv[..., 0] - 27) < 9) & (hsv[..., 1] > 110) & (hsv[..., 2] > 100); erg = {}
for name, a in (('minus', -1), ('plus', 1)):
    z_ = (off * a > .163) & (off * a < .192); v = gelb[z_].mean(0); v = np.convolve(np.r_[v[-9:], v, v[:9]], np.ones(19) / 19, 'valid') > .22; k = np.flatnonzero(np.diff(np.r_[0, v.astype(int), 0])); erg[name] = [(float(S[x]), float(S[min(y, n - 1)])) for x, y in zip(k[::2], k[1::2]) if y - x > 12]; print('Randstreifen', name, [(round(x, 2), round(y, 2)) for x, y in erg[name]])
json.dump(erg, open(os.path.join(V, 'rand.json'), 'w'))
r = np.full((200, 4600, 3), (34, 33, 32), np.uint8)                       # 100 mm quer (.5 mm), 4,6 m längs (1 mm): innen schwarz, dünne gelbe Linie, dann Schrägstreifen
cv2.rectangle(r, (0, 116), (4600, 119), (30, 200, 225), -1)
for x in range(-100, 4700, 46): cv2.fillPoly(r, [np.int32([(x, 126), (x + 25, 126), (x + 25 + 22, 199), (x + 22, 199)])], (28, 196, 224), cv2.LINE_AA)
cv2.imwrite(os.path.join(T, 'rand.png'), r)
# ---------------- Boden: entzerrtes Foto, verdeckte Stellen aus Nachbarstücken gefüllt
sch = .002; xs, zs = np.arange(-1.25, 1.75, sch), np.arange(-1.02, 1.6, sch); G = np.stack(np.meshgrid(xs, zs), -1); xy = pro(np.dstack([G[..., 0], np.zeros(G.shape[:2]), G[..., 1]])).reshape(*G.shape[:2], 2); bo = cv2.remap(foto, xy[..., 0], xy[..., 1], cv2.INTER_LANCZOS4, borderValue=(255, 0, 255))
cv2.imwrite(os.path.join(V, 'boden-entzerrt.png'), bo); print('Boden', bo.shape)
