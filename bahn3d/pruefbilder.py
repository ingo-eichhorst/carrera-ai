"""Wählt echte Prüfbilder aus dem Rennen vom 27.12., 19:43 (nie zum Lernen benutzt) und legt sie mit Bildlineal ab."""
import sys, os, json, numpy as np, cv2; sys.path.insert(0, '../rundenzaehler'); import aufnahme
B = '../rundenzaehler/aufnahmen/2026-12-27-'; os.makedirs('training/pruef', exist_ok=True); liste = []
for auf, zeiten in (('194358', (3, 14, 22, 33, 44)), ('194446', (5, 16, 27, 38, 45)), ('194534', (4, 13, 24, 35, 45)), ('194622', (6, 18, 29, 40)), ('194710', (5, 12, 21, 30, 42)), ('194758', (4, 11, 20, 29, 38, 46))):
    a = aufnahme.Aufnahme(B + auf + '-von-hand'); z = list(zeiten)
    for t, b in a.bilder():
        if z and t >= z[0]: n = '%s_%02d' % (auf, z.pop(0)); cv2.imwrite('training/pruef/%s.png' % n, b); liste.append(n)
print(len(liste)); json.dump(liste, open('training/pruef/liste.json', 'w'))
for k in range(0, len(liste), 6):
    Z = []
    for n in liste[k:k + 6]:
        b = cv2.resize(cv2.imread('training/pruef/%s.png' % n), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        for x in range(0, 480, 20): cv2.line(b, (2 * x, 0), (2 * x, 720), (90, 90, 90) if x % 100 else (0, 200, 255), 1) if x % 100 == 0 else cv2.line(b, (2 * x, 0), (2 * x, 6), (0, 200, 255), 1); x % 40 == 0 and cv2.putText(b, str(x), (2 * x + 2, 16), 0, .4, (0, 255, 255), 1)
        for y in range(0, 360, 20): y % 100 == 0 and cv2.line(b, (0, 2 * y), (960, 2 * y), (0, 200, 255), 1); y % 40 == 0 and cv2.putText(b, str(y), (2, 2 * y + 12), 0, .4, (0, 255, 255), 1)
        cv2.putText(b, n, (640, 704), 0, .9, (0, 255, 0), 2); Z.append(b)
    while len(Z) < 6: Z.append(Z[0] * 0)
    cv2.imwrite('/private/tmp/claude-501/s/714413053990/scratchpad/f/p%d.jpg' % (k // 6), np.vstack([np.hstack(Z[:2]), np.hstack(Z[2:4]), np.hstack(Z[4:])]))
