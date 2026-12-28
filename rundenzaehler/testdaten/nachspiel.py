"""Prüft nur die Verfolgung, immer an denselben Bildern.
  nachspiel.py auf SAAT DATEI [--hell 1.0] [--rennen 20] [--code ORDNER]    simulierte Fahrt aufzeichnen: Bilder, Gas, Zähllinie und wo die Autos wirklich waren
  nachspiel.py spiele DATEI … [--code ORDNER] [-v]                          der Verfolgung vorspielen; sie bekommt die richtigen Namen beim Antippen, danach muss sie allein klarkommen"""
import json, os, pickle, sys, time
import cv2, numpy as np
HIER = os.path.dirname(os.path.abspath(__file__))
o = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d


def auf(saat, datei, hell, rennen):
    import bahnsim as B
    log, wahr = [], [None]
    for name in ('gas', 'linie', 'setze_absicht', 'setze_autos', 'setze_namen'):
        def neu(self, *x, _alt=getattr(B.auge.Auge, name), _n=name, **k):
            if _n == 'setze_namen': log.append((_n, x[1], None))
            elif _n in ('gas',): log.append((_n, x[0], (dict(x[1]),)))
            elif _n == 'linie': log.append((_n, x[1], (x[0],)))
            elif _n == 'setze_absicht': log.append((_n, x[2], (list(x[0]), list(x[1]))))
            else: log.append((_n, None, (list(x[0]), x[1])))
            return _alt(self, *x, **k)
        setattr(B.auge.Auge, name, neu)
    alt = B.Kamera.nimm
    def nimm(self, autos, bein=None):
        b = alt(self, autos, bein); wahr[0] = b
        log.append(('bild', None, (cv2.imencode('.jpg', b, [1, 92])[1].tobytes(), {x['nr']: (x['s'], x['spur'], x['v'], bool(x['ab'])) for x in autos}))); return b
    B.Kamera.nimm = nimm
    alt_nimm = B.auge.Auge.nimm
    def zeit(self, t, bild): log.append(('zeit', t, None)); return alt_nimm(self, t, bild)
    B.auge.Auge.nimm = zeit
    e = B.laufe(saat, hell, rennen); bilder, erg = [], []
    for x in log:                                                        # Bild und Zeit zusammenbringen: Die Kamera sieht es .07 s später
        if x[0] == 'bild': bilder.append(x[2])
        elif x[0] == 'zeit': erg.append(('bild', x[1], bilder.pop(0)))
        else: erg.append(x)
    pickle.dump(dict(saat=saat, hell=hell, vorlage='sim-aussehen.npz' if saat % 3 == 0 else 'sim-aussehen-sauber.npz', log=erg, erg=e), open(datei, 'wb'))
    print(datei, len(erg), 'Einträge', round(os.path.getsize(datei) / 1e6), 'MB', e['aufgestellt'], e['sauber'])


def spiele(datei, reden=False):
    import auge, plan
    d = pickle.load(open(datei, 'rb')); strecke = os.path.join(os.path.dirname(HIER), 'strecke.json'); D = plan.lade(strecke)
    a = auge.Auge(lambda: None, strecke=strecke); l = plan.Lage(D, np.load(os.path.join(HIER, 'sim-nacht.npz'))['pose']); a.an, a.zustand, a.v.strecke, a.naechste_suche = True, 'sieht', l, 1e9
    a.aussehen = plan.Aussehen(os.path.join(HIER, d['vorlage'])); a.aussehen.datei = None; L = l.laenge
    gesetzt, z, fehler, war, cpu = False, dict(richtig=0.0, spur=0.0, falsch=0.0, weg=0.0, ort=[]), [], {}, 0.0; vorher = None
    for was, t, x in d['log']:
        if was == 'bild':
            b = cv2.resize(cv2.imdecode(np.frombuffer(x[0], np.uint8), 1), (960, 720), interpolation=cv2.INTER_NEAREST); a.genau = t; c = time.process_time(); a.nimm(t, b); cpu += time.process_time() - c
            if a.rechner: a.rechner.join()
            if gesetzt == 'gleich':
                v = a.v; alle = [*v.spuren.values(), *v.namenlos]; neu = {}
                for nr, (s, g, _, ab) in x[1].items():
                    k = [q for q in alle if q.gleis == g and abs((q.s - s + .5) % 1 - .5) * L < .16 and not any(q is y for y in neu.values())]
                    if k: neu[nr] = min(k, key=lambda q: abs((q.s - s + .5) % 1 - .5)); neu[nr].bewiesen = neu[nr].getippt = True
                v.spuren = neu; v.namenlos = [q for q in alle if not any(q is y for y in neu.values())]; v.verloren = {}; gesetzt = True
            elif gesetzt:
                dt = min(.2, t - vorher)
                for nr, (s, g, vv, ab) in x[1].items():
                    if ab: continue
                    q = a.v.spuren.get(nr)
                    if q is None or q.daneben: art = 'weg'
                    else: w = ((q.s - s + .5) % 1 - .5) * L; art = 'falsch' if abs(w) > .3 else 'spur' if (q.gleis == 1) != (g == 1) else 'richtig'; art == 'richtig' and z['ort'].append(abs(w))
                    z[art] += dt
                    if art != war.get(nr) and reden and (art != 'richtig' or nr in war):
                        fehler.append('%.1f %d %s wahr %s%.3f v%.1f gesehen %s namenlos %s%s' % (t, nr, art, 'ia'[g], s, vv, q and '%s%.3f(%.1f)' % ('iab'[q.gleis], q.s, t - q.gesehen), ['%s%.3f' % ('iab'[n.gleis], n.s) for n in a.v.namenlos], ' ' + str(a.v.berichtigt[1]) if a.v.berichtigt and a.v.berichtigt[0] == t else ''))
                    war[nr] = art
            vorher = t
        elif was == 'setze_namen': gesetzt = gesetzt or 'gleich'
        elif was == 'linie': a.linie(x[0], t)
        elif was == 'gas': a.gas(t, x[0])
        elif was == 'setze_absicht': getattr(a, 'setze_absicht', lambda *q: None)(*x, t)
        elif was == 'setze_autos': a.setze_autos(*x)
    s = max(1e-6, z['richtig'] + z['spur'] + z['falsch'] + z['weg'])
    return dict(datei=os.path.basename(datei), hell=d['hell'], richtig=z['richtig'] / s, spur=z['spur'], falsch=z['falsch'], weg=z['weg'], ort=float(np.mean(z['ort'])) * 100 if z['ort'] else 0, dauer=s / 4, cpu=cpu), fehler


if __name__ == '__main__':
    sys.path.insert(0, os.path.abspath(o('--code', os.path.dirname(HIER)))); sys.path.insert(1, HIER)
    if sys.argv[1] == 'auf': auf(int(sys.argv[2]), sys.argv[3], o('--hell', 1.0), o('--rennen', 20.0))
    else:
        import concurrent.futures as F
        namen = [x for x in sys.argv[2:] if x.endswith('.pkl')]; reden = '-v' in sys.argv
        with F.ProcessPoolExecutor(o('--kerne', 4)) as p: erg = list(p.map(spiele, namen, [reden] * len(namen)))
        for e, f in erg:
            print('%-10s hell %.2f  richtig %5.1f %%  Spur falsch %4.1f s  Ort falsch %5.1f s  weg %5.1f s  Ort ±%.1f cm  (%.0f s Fahrt)' % (e['datei'], e['hell'], 100 * e['richtig'], e['spur'], e['falsch'], e['weg'], e['ort'], e['dauer']))
            for x in f: print('     ', x)
        g = sum(e['dauer'] for e, _ in erg); print('ZUSAMMEN richtig %.1f %%, Spur falsch %.1f s, Ort falsch %.1f s, weg %.1f s von %.0f Autosekunden' % (100 * sum(e['richtig'] * e['dauer'] for e, _ in erg) / g, sum(e['spur'] for e, _ in erg), sum(e['falsch'] for e, _ in erg), sum(e['weg'] for e, _ in erg), 4 * g))
