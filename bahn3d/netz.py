"""Kleines Netz: Bild 480 × 360 -> je Auto (1, 2, 5, 6) eine Karte „hier ist seine Mitte“ (120 × 90) und der Feinversatz. Jedes Bild wird für sich erkannt, es gibt kein Bild der leeren Bahn."""
import torch, torch.nn as nn, torch.nn.functional as F
NR = (1, 2, 5, 6)
def block(a, b, s=1, d=1): return nn.Sequential(nn.Conv2d(a, b, 3, s, d, d, bias=False), nn.BatchNorm2d(b), nn.ReLU(True))      # volle Faltungen: auf dem M4 schneller als getrennte
class Rest(nn.Module):
    def __init__(s, c, d=1): super().__init__(); s.a = nn.Sequential(block(c, c, d=d), block(c, c, d=d))
    def forward(s, x): return x + s.a(x)
class Netz(nn.Module):
    def __init__(s, c=(16, 32, 64, 96, 128), n=5):
        super().__init__(); s.ein = nn.Sequential(nn.Conv2d(3, c[0], 5, 2, 2, bias=False), nn.BatchNorm2d(c[0]), nn.ReLU(True), Rest(c[0]))
        s.ab = nn.ModuleList([nn.Sequential(block(a, b, 2), Rest(b), Rest(b, 2 if i > 1 else 1)) for i, (a, b) in enumerate(zip(c, c[1:]))]); s.seit = nn.ModuleList([nn.Conv2d(b, 48, 1) for b in c[1:]]); s.misch = nn.ModuleList([Rest(48) for _ in range(3)])
        s.karte = nn.Sequential(Rest(48), nn.Conv2d(48, 48, 3, 1, 1), nn.ReLU(True), nn.Conv2d(48, n, 1)); s.fein = nn.Sequential(nn.Conv2d(48, 32, 3, 1, 1), nn.ReLU(True), nn.Conv2d(32, 2 * n, 1)); nn.init.constant_(s.karte[-1].bias, -4.)
    def forward(s, x):
        x = s.ein(x); f = []
        for a in s.ab: x = a(x); f.append(x)
        y = s.seit[3](f[3])
        for i in (2, 1, 0): y = s.misch[i](F.interpolate(y, size=f[i].shape[-2:], mode='bilinear', align_corners=False) + s.seit[i](f[i]))
        return s.karte(y), s.fein(y)
def lade(datei, n=5):
    """Netz aus einer Datei; ein altes mit vier Karten bekommt die fünfte („irgendein Auto“) dazu, anfangs das Mittel der anderen"""
    w = torch.load(datei, map_location='cpu'); m = w['karte.3.weight'].shape[0] if 'karte.3.weight' in w else w['karte.%d.weight' % max(int(k.split('.')[1]) for k in w if k.startswith('karte.') and k.endswith('.weight') and w[k].dim() == 4)].shape[0]
    if m < n:
        for k in list(w):
            if k.startswith('karte.') and w[k].dim() in (1, 4) and w[k].shape[0] == m and k.split('.')[1] == str(max(int(q.split('.')[1]) for q in w if q.startswith('karte.'))): w[k] = torch.cat([w[k], w[k].mean(0, keepdim=True).repeat(n - m, *[1] * (w[k].dim() - 1))])
            if k.startswith('fein.') and w[k].dim() in (1, 4) and w[k].shape[0] == 2 * m: w[k] = torch.cat([w[k], w[k].view(m, 2, *w[k].shape[1:]).mean(0).repeat(n - m, *[1] * (w[k].dim() - 1))])
    N = Netz(n=n); N.load_state_dict(w); return N
def ziele(autos, h=90, w=120, sig=1.3):
    """autos: {Nr: [x, y, sichtbar, …]} bei 480 × 360 -> Karte, Versatz, wo er gilt"""
    K, V, M = torch.zeros(4, h, w), torch.zeros(8, h, w), torch.zeros(4, h, w); yy, xx = torch.meshgrid(torch.arange(h) + .5, torch.arange(w) + .5, indexing='ij')
    for i, n in enumerate(NR):
        a = autos.get(str(n))
        if a is None or a[2] < .2: continue
        x, y = a[0] / 4, a[1] / 4
        if not (0 <= x < w and 0 <= y < h): continue
        g = torch.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sig ** 2)); g[int(y), int(x)] = 1.; K[i] = g * (1. if a[2] >= .35 else .6); nah = ((xx - x).abs() < 1.6) & ((yy - y).abs() < 1.6); M[i][nah] = 1.; V[2 * i][nah] = (x - xx)[nah]; V[2 * i + 1][nah] = (y - yy)[nah]
    return K, V, M
def verlust(k, v, K, V, M):
    p = torch.sigmoid(k).clamp(1e-5, 1 - 1e-5); ist = K > .99; n = ist.sum().clamp(min=1); v1 = -((1 - p) ** 2 * torch.log(p))[ist].sum() / n; v0 = -(((1 - K) ** 4) * p ** 2 * torch.log(1 - p))[~ist].sum() / n; m = M.repeat_interleave(2, 1); return v1 + v0 + .5 * ((v - V).abs() * m).sum() / m.sum().clamp(min=1)
def lies(k, v):
    """Karten -> [Bild][Nr] = (x, y, Sicherheit) bei 480 × 360"""
    k, v = k[:, :4], v[:, :8]; p = torch.sigmoid(k); b, c, h, w = p.shape; s, i = p.flatten(2).max(2); y, x = i // w, i % w; vx = v[:, 0::2].flatten(2).gather(2, i[..., None])[..., 0]; vy = v[:, 1::2].flatten(2).gather(2, i[..., None])[..., 0]; X, Y = (x + .5 + vx) * 4, (y + .5 + vy) * 4
    return [{n: (float(X[a, j]), float(Y[a, j]), float(s[a, j])) for j, n in enumerate(NR)} for a in range(b)]
