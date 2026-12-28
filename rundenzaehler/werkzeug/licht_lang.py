"""licht.py PLATZ: Fahrlicht umschalten (Weichentaste im Stand, Gas immer 0), mit Bild davor und danach"""
import http.client, json, os, sys, time
nr, K = int(sys.argv[1]), 'licht-umschalten-mac'
def frage(art, pfad, **d):
    c = http.client.HTTPConnection('127.0.0.1', 8132, timeout=4); c.request(art, pfad, json.dumps(d) if d else None, {'Content-Type': 'application/json'} if d else {}); return c.getresponse().read()
post = lambda **d: frage('POST', '/api/befehl', **d).decode()[:120]
n = 0
def halte(sek, taste):
    global n; t = time.monotonic()
    while time.monotonic() - t < sek: n += 1; r = frage('POST', '/regler-draht', k=K, nr=nr, gas=0, taste=taste, n=n); time.sleep(.05)
    return r
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ablage', 'licht_vor.png'), 'wb').write(frage('GET', '/api/auge.png'))
print('Platz', post(befehl='regler_nimm', nr=nr, kennung=K))
try:
    t = time.monotonic()
    while time.monotonic() - t < 12:
        r = halte(.4, False); f = json.loads(frage('GET', '/api/stand'))['regler']['funk']
        if f == 'bereit': break
    print('Funk', f, r); halte(1.0, False)
    if f == 'bereit':
        halte(.7, True); print('Taste gedrückt', halte(1.2, False))
        open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ablage', 'licht_nach.png'), 'wb').write(frage('GET', '/api/auge.png'))
finally: print('frei', post(befehl='regler_frei', nr=nr))
