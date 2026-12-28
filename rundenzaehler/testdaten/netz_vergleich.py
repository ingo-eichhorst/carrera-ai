"""Echte Rennaufnahmen durch das ganze Kameraauge, wie im Cockpit: netz_vergleich.py AUFNAHME … [--netz netz.onnx] [--echtzeit] [--ab 0] [--bis 48]
Wahrheit: die Zähllinie der Control Unit (Auto muss auf 60 cm dort sein, kurz bevor sie es meldet) und, wo vorhanden, die von Hand abgelesenen Orte (../bahn3d/training/pruef*/soll.json)."""
import sys, os, json, glob; HIER = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HIER)); import time, cv2, numpy as np; import aufnahme, auge, plan
cv2.setNumThreads(3); o = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
netz = o('--netz', ''); BASIS = os.path.dirname(HIER); HAND = {}
for f in glob.glob(BASIS + '/../bahn3d/training/pruef*/soll.json'): HAND.update(json.load(open(f)))
gut = n = hg = hn = 0
for name in [x for x in sys.argv[1:] if x[:1].isdigit() and len(x) == 6]:
    a = aufnahme.Aufnahme(BASIS + '/aufnahmen/2026-12-27-%s-von-hand' % name); d = a.daten; e = auge.Auge(lambda: None, strecke=BASIS + '/strecke.json'); e.aussehen = plan.Aussehen(BASIS + '/testdaten/bahn-aussehen.npz'); e.aussehen.datei, e.an, e.zustand = None, True, 'sieht'; e.v.strecke = plan.Lage(e.daten, d['kamera']['p']); e.daten = None
    for nr, f in d.get('farben', {}).items(): e.farbe(int(nr), f)
    e.setze_autos(d.get('dabei') or [1, 2, 5, 6], True)
    if netz: import netzauge; e.fuehrung = netzauge.Fuehrung(netzauge.NetzAuge(netz))
    ev = [x for x in d['ereignisse'] if x[1] in ('ki', 'linie')]; g = m = 0; schlecht = []; hand = {int(k.split('_')[1]): v for k, v in HAND.items() if k.startswith(name)}
    t0, spaet = time.time() - o('--ab', 0.), 0
    for t, b in a.bilder(o('--ab', 0.), o('--bis', 1e9)):
        if '--echtzeit' in sys.argv:                                    # wie im Cockpit: Wer nicht nachkommt, lässt Bilder aus
            if time.time() - t0 > t + .08: spaet += 1; continue
            time.sleep(max(0, t - (time.time() - t0)))
        while ev and ev[0][0] <= t:
            tz, was, x = ev.pop(0)[:3]
            if was == 'ki': e.gas(tz, {int(k): q.get('gas') or 0 for k, q in x.items()}); e.setze_absicht([], [int(k) for k, q in x.items() if q.get('taste')], tz); continue
            s = e.v.spuren.get(x)
            if tz > 3:
                w = None if s is None or t - s.t > .5 else abs((s.s + .5) % 1 - .5) * e.v.strecke.laenge; ok = w is not None and w < .6; g += ok; m += 1; ok or schlecht.append((x, round(tz, 1), w and round(w, 1)))
            e.linie(x, t)
        e.nimm(t, cv2.resize(b, (960, 720), interpolation=cv2.INTER_CUBIC)); e.rechner and e.rechner.join()
        for z in [z for z in hand if z <= t]:
            for nr, p in hand.pop(z).items():
                if p is None or z < 3: continue
                s = e.v.spuren.get(int(nr)); l = e.v.strecke; q = None if s is None or not hasattr(s, 'gleis') else l.schlitze[s.gleis][int(s.s * len(l.s)) % len(l.s)]; hn += 1; w = 999. if q is None else float(np.hypot(*(np.array(p) - q))); hg += w < 18
                if w >= 18: schlecht.append(('Hand', int(nr), z, round(w), round(e.fuehrung.a[int(nr)].p, 2) if e.fuehrung and int(nr) in e.fuehrung.a else None))
    gut += g; n += m; print(name, 'Zähllinie %d von %d' % (g, m), 'in Echtzeit, %d Bilder ausgelassen' % spaet if spaet or '--echtzeit' in sys.argv else '', '%.0f ms je Bild' % (1000 * e.fuehrung.dauer) if netz else '', schlecht[:8], flush=True)
print('GESAMT', 'mit Netz' if netz else 'ohne Netz', json.dumps(dict(linie=[int(gut), n], hand=[int(hg), hn])))
