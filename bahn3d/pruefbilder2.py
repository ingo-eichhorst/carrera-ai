"""Zweiter Prüfsatz, Rennen vom 27.12., 17:52: nur für die Schlussprüfung, daran wird nichts eingestellt."""
import sys, os, json, numpy as np, cv2; sys.path.insert(0, '../rundenzaehler'); import aufnahme
B = '../rundenzaehler/aufnahmen/2026-12-27-'; os.makedirs('training/pruef2', exist_ok=True); liste = []
for auf, zeiten in (('175130', (52, 56, 60, 64, 68)), ('175216', (4, 11, 18, 26, 34, 47, 49))):
    a = aufnahme.Aufnahme(B + auf + '-von-hand'); z = list(zeiten)
    for t, b in a.bilder():
        if z and t >= z[0]: n = '%s_%02d' % (auf, z.pop(0)); cv2.imwrite('training/pruef2/%s.png' % n, b if b.shape[1] == 480 else cv2.resize(b, (480, 360))); liste.append(n)
json.dump(liste, open('training/pruef2/liste.json', 'w')); print(len(liste))
for k in range(0, 12, 6):
    Z = []
    for n in liste[k:k + 6]: b = cv2.resize(cv2.imread('training/pruef2/%s.png' % n), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC); [cv2.line(b, (2 * x, 0), (2 * x, 720), (0, 200, 255), 1) for x in range(100, 480, 100)]; [cv2.line(b, (0, 2 * y), (960, 2 * y), (0, 200, 255), 1) for y in range(100, 360, 100)]; cv2.putText(b, n, (640, 704), 0, .9, (0, 255, 0), 2); Z.append(b)
    cv2.imwrite('/private/tmp/claude-501/s/714413053990/scratchpad/f/q%d.jpg' % (k // 6), np.vstack([np.hstack(Z[:2]), np.hstack(Z[2:4]), np.hstack(Z[4:])]))
