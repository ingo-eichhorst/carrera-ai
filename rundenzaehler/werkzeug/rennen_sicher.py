"""Aufstellen und Rennen mit Wächter: rennen_sicher.py PLÄTZE RUNDEN [ZIEL_MS]. Egal wie es endet: Zuletzt sitzt auf keinem Platz mehr eine KI."""
import http.client, json, os, sys, time
L, PORT = 8.8485, 8132
MENSCH = '--mensch' in sys.argv; sys.argv = [x for x in sys.argv if x != '--mensch']      # jemand fährt mit eigenem Regler mit: Was sein Auto tut, bricht das Rennen nicht ab
runden, ziel = int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 8000
ziele = {int(x.split(':')[0]): int(x.split(':')[1]) if ':' in x else ziel for x in sys.argv[1].split(',')}; nrn = list(ziele)      # PLÄTZE auch mit eigener Zielzeit: 1:8000,2:7400
def frage(art, pfad, **d):
    for _ in range(3):
        try:
            c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=4); c.request(art, pfad, json.dumps(d) if d else None, {'Content-Type': 'application/json'} if d else {}); return c.getresponse().read()
        except OSError as e: fehler = e; time.sleep(.2)
    raise fehler
post = lambda **d: frage('POST', '/api/befehl', **d).decode()[:160]
stand = lambda: json.loads(frage('GET', '/api/stand'))
gesagt = {m['id'] for m in stand()['meldungen']}
t0 = time.monotonic(); jetzt = lambda: time.monotonic() - t0
def neues(s):
    for m in s['meldungen']:
        if m['id'] not in gesagt: gesagt.add(m['id']); print('%6.1f   » %s' % (jetzt(), m['text']), flush=True)
def karte():
    k = http.client.HTTPConnection('127.0.0.1', PORT, timeout=5); k.request('GET', '/karte'); r = k.getresponse()
    while True:
        z = r.readline()
        if not z: raise OSError('Karte zu Ende')
        if z.startswith(b'data: '): yield json.loads(z[6:])
class Halt(Exception): pass
import signal
def _ende(*_): raise Halt('Programm beendet')
for _s in (signal.SIGTERM, signal.SIGHUP): signal.signal(_s, _ende)
log, warum = [], 'fertig'
spur = lambda a: 2 if a['quer'] > .09 else a['quer'] > 0
def wache(d, z, aufstellen):
    """z: Zähler je Gefahr"""
    t, autos = jetzt(), d['autos']; ort = {a['nr'] for a in autos if a.get('alter', 0) < 1.5}
    fahrend = [a for a in autos if a['v'] > .25 and a.get('alter', 0) < .5 and a['nr'] in nrn]
    if aufstellen:
        z['zwei'] = z.get('zwei', 0) + 1 if len(fahrend) > 1 else 0
        if z['zwei'] > 12 and not MENSCH: raise Halt('beim Aufstellen fahren zwei zugleich: %s' % [(a['nr'], a['s']) for a in fahrend])
    eng = [(a['nr'], b['nr']) for a in autos if a['nr'] in nrn for b in autos if a is not b and spur(a) == spur(b) and 0 < (b['s'] - a['s']) % 1 * L < .135 and a['v'] > b['v'] + .15 and a['v'] > .3 and a.get('alter', 0) < .3 and b.get('alter', 0) < .3]
    z['eng'] = z.get('eng', 0) + 1 if eng else 0
    if z['eng'] == 6: print('%6.1f   Auto %d ist dicht an Auto %d' % (t, *eng[0]), flush=True)
    if z['eng'] > (60 if MENSCH else 15): raise Halt('Auto %d schiebt Auto %d' % eng[0])
    if not aufstellen:                                                  # 27.12.2026: Rot fuhr auf, der Wächter merkte nichts, weil die Namen nicht stimmten
        z['fremd'] = z.get('fremd', 0) + 1 if any(a['v'] > .3 for a in d['fremd']) else 0
        if z['fremd'] > 60 and not MENSCH: raise Halt('Es fährt ein Auto, das keinen Namen hat')
        for a in autos:
            p, k = d['plaetze'].get(str(a['nr']), {}), ('schiebt', a['nr'])
            vor = [b for b in [*autos, *d['fremd']] if b is not a and spur(b) == spur(a) and 0 < (b['s'] - a['s']) % 1 * L < .22]
            z[k] = z.get(k, 0) + 1 if vor and (p.get('gas') or 0) > 1 and a['v'] < .15 and a.get('alter', 0) < .3 else 0
            if z[k] > (120 if MENSCH else 25) and a['nr'] in nrn: raise Halt('Auto %d gibt Gas und steht direkt hinter einem anderen' % a['nr'])
    for n in nrn:
        if n in ort: z.pop(('weg', n), None)
        elif t - z.setdefault(('weg', n), t) > (6 if aufstellen else 60): raise Halt('Auto %d ist seit %d s nicht zu sehen' % (n, 6 if aufstellen else 60))      # im Rennen stehen so lange alle, und jemand kann helfen
try:
    for n in nrn: print('KI', n, post(befehl='regler_ki', nr=n, ziel_ms=ziele[n]))
    print('Runden', post(befehl='einstellungen', werte={'runden': runden})); print('aufstellen', post(befehl='regler_aufstellen'), flush=True)
    z, erkannt, tz, tm = {}, False, 0, 0
    for d in karte():
        t = jetzt(); log.append((round(t, 2), d))
        if t > tm:
            tm = t + .4; s = stand(); neues(s); x = s['regler'].get('aufstellung')
            if s['regler'].get('tippfehler'): raise Halt('Antippen abgebrochen, Auto %d nicht sicher erkannt' % s['regler']['tippfehler'])
            erkannt = erkannt or x and any(m['text'].startswith('Erkannt') for m in s['meldungen'][-6:]) and t > 6
            erkannt = erkannt or bool(x) and t > 8                        # das Netz kennt alle schon, dann kommt keine Meldung
            if s['auge']['art'] != 'sieht': raise Halt('Kamera: %s' % s['auge'])
            if x and x.get('fertig') and t > 5: break
        if t - tz > 4: tz = t; print('%6.1f' % t, [(a['nr'], a['s'], 'ab'[a['quer'] > 0] if 0 else ('i' if a['quer'] > 0 else 'a'), a['v']) for a in d['autos']], flush=True)
        if erkannt and {a['nr'] for a in d['autos']} >= set(nrn): z['los'] = True
        if z.get('los'): wache(d, z, True)
        if t > 240: raise Halt('Aufstellen dauert zu lange')
    platz = sorted((round(-a['s'] % 1 * L, 2), a['nr'], 'innen' if a['quer'] > 0 else 'außen') for a in d['autos'] if a['nr'] in nrn); print('AM START', platz, flush=True)
    if len(platz) != len(nrn) or any(min(abs(m - q) for q in ((.22, 1.0, 1.35, 1.7) if MENSCH else (.22, 1.0))) > .3 for m, _, _ in platz): raise Halt('Aufstellung stimmt nicht')
    print('Rennen', post(befehl='rennen', modus='rennen'), flush=True); start = jetzt(); lief = 0; z, tz, tut, stehen = {}, 0, {}, {}; gez = {}
    for d in karte():
        t = jetzt(); log.append((round(t, 2), d))
        if t > tm:
            tm = t + .4; s = stand(); neues(s)
            if s['auge']['art'] != 'sieht': raise Halt('Kamera: %s' % s['auge'])
            for q in s['zeilen']:
                if q['runden'] != gez.get(q['nr']): gez[q['nr']] = q['runden']; print('%6.1f   Runde %2d Auto %d Platz %d %s Tank %s' % (t, q['runden'], q['nr'], q['platz'], q.get('letzte_ms') and '%.2f s' % (q['letzte_ms'] / 1000), q.get('tank')), flush=True)
            if s['phase'] == 'laeuft' and any(q['runden'] for q in s['zeilen']): lief = t
            if s['phase'] not in ('laeuft', 'pause', 'ampel') and t - start > 30 and (lief or t - start > 240): break      # noch nicht gestartet oder gleich wieder angehalten: vier Minuten auf START warten. Am 28.12.2026 um 17:46 hörte er nach 30 s auf
        for n, p in d['plaetze'].items():
            if p.get('tut') != tut.get(n) and p.get('tut') in ('ohne_strom', 'abgeflogen', 'steht', 'blind', 'verschwunden'): print('%6.1f   Auto %s: %s' % (t, n, p.get('tut')), flush=True)
            tut[n] = p.get('tut')
        if t - start > 8: wache(d, z, False)
        if t - start > runden * 22 + 360: raise Halt('dauert zu lange')
    print('ENDE', [{k: q.get(k) for k in ('platz', 'nr', 'runden', 'beste_ms', 'boxen')} for q in stand()['zeilen']], flush=True)
except (Halt, OSError, KeyboardInterrupt) as e:
    warum = str(e); print('ICH HALTE AN:', warum, flush=True)
finally:
    print('Halt', post(befehl='regler_halt'))
    time.sleep(1.5)
    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ablage', time.strftime('ende-%m%d-%H%M.jpg')), 'wb').write(frage('GET', '/api/auge.jpg')); post(befehl='auge_merken')
    for n in nrn: post(befehl='regler_frei', nr=n)
    json.dump(log, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ablage', time.strftime('rennen-%m%d-%H%M.json')), 'w')); print('KI von allen Plätzen genommen:', [p['nr'] for p in stand()['regler']['plaetze'] if p.get('art')], '|', warum)
