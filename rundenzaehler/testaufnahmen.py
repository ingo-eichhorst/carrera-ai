"""Spielt echte Aufnahmen und Fotos durch die aktuelle Fassung und prüft, ob alte Fehler gelöst bleiben.

  .venv/bin/python testaufnahmen.py                 # alles
  .venv/bin/python testaufnahmen.py ueberholen      # nur Aufnahmen, deren Name das enthält
  .venv/bin/python testaufnahmen.py --film NAME     # Aufnahme als film.mp4 mit eingezeichneter Erkennung ablegen

Die Wahrheit liefert die Zähllinie: Meldet die Control Unit Auto 2, muss die Kamera Auto 2 genau dort sehen. Fotos haben eine soll.json.
In daten.json darf stehen: "mindestens": 0.8 (Anteil richtiger Namen, sonst gilt der Test als nicht bestanden),
"soll": [[Zeit, Platz, Ort], …] (da muss das Auto sein) und "leer": [[Zeit, Ort], …] (da darf keins sein).
"soll" erlaubt auch [Zeit, Platz, Ort, Spur, Auto_davor]. Dieses Auto muss
auf derselben Spur in der nächsten halben Runde vor dem geprüften Auto liegen.
"toleranz_m" begrenzt den Ortsfehler (Vorgabe 0,6 m).
"""
import concurrent.futures
import json
import os
import subprocess
import sys
import threading

import cv2
import numpy as np

import aufnahme
import auge
import plaetze
import plan

HIER = os.path.dirname(os.path.abspath(__file__))
ORDNER = [os.path.join(HIER, 'testdaten', 'aufnahmen'), os.path.join(HIER, 'aufnahmen')]
FOTOS = os.path.join(HIER, 'testdaten', 'fotos')
AUSSEHEN = os.path.join(HIER, 'testdaten', 'bahn-aussehen.npz')
# Nur Ausschnitte mit überprüftem Einzelimpuls. Zeiten ab dem ersten Kamerabild.
# Vorlauf, Beginn der Suche (inkl. 1 s Ruhe), Ende, Regler, Zielort, Spur
ANTIPPEN = {'2026-12-27-170247-von-hand': (14., 15.69, 18.65, 2, .045, 1)}


def aussehen(d):
    """Bei Tageslicht sieht die leere Bahn anders aus: dann steht in den Daten "aussehen": "bahn-aussehen-tag.npz"."""
    datei = os.path.join(HIER, 'testdaten', d['aussehen']) if d.get('aussehen') else AUSSEHEN
    return datei if os.path.exists(datei) else None


def spiele(a, je_bild=None):
    """Liefert {richtig, faelle: [(Zeit, Platz, Meter daneben oder None)], …}. Vor jeder Überfahrt wird geprüft, was das Auge bis dahin glaubt."""
    d = a.daten
    e = auge.Auge(lambda: None, strecke=os.path.join(HIER, 'strecke.json'))
    e.aussehen = plan.Aussehen(aussehen(d))
    e.aussehen.datei, e.an, e.zustand = None, True, 'sieht'
    e.v.strecke = plan.Lage(e.daten, d['kamera']['p'])
    e.daten = None                                                      # die Lage ist bekannt, nicht nebenher neu suchen
    for nr, f in d.get('farben', {}).items():
        e.farbe(int(nr), f)
    if d.get('dabei'):
        e.setze_autos(d['dabei'], True)
    soll = sorted([*(tuple(x) for x in d.get('soll', [])), *((t, 0, s) for t, s in d.get('leer', []))])
    offen, faelle, zuvor = [x for x in d['ereignisse'] if x[1] == 'linie'], [], {}
    namen = d.get('namen')                                              # [Zeit, {Platz: [Ort, Spur]}]: vorher angetippt, die Namen stehen fest; dann zählt auch, welches Auto Gas bekam
    befehle = [x for x in d['ereignisse'] if x[1] == 'ki'] if namen else []
    for t, bild in a.bilder():
        if t > d.get('bis', 1e9):
            break
        while befehle and befehle[0][0] <= t:
            tz, _, ki = befehle.pop(0)[:3]
            e.gas(tz, {int(n): k.get('gas') or 0 for n, k in ki.items()})
            e.setze_absicht([], [int(n) for n, k in ki.items() if k.get('taste')], tz)
        while offen and offen[0][0] <= t:
            tz, _, nr = offen.pop(0)[:3]
            s = e.v.spuren.get(nr)
            weit = None if s is None or t - s.t > .5 else abs((s.s + .5) % 1 - .5) * e.v.strecke.laenge if e.v.strecke else None
            if nr in zuvor and not namen:                                             # beim ersten Mal kann das Auge den Namen noch nicht wissen
                faelle.append((round(tz, 1), nr, None if weit is None else round(weit, 2)))
            zuvor[nr] = tz
            e.linie(nr, t)
        e.nimm(t, cv2.resize(bild, (2 * auge.B, 2 * auge.H), interpolation=cv2.INTER_NEAREST))
        if e.rechner:
            e.rechner.join()
        if namen and t >= namen[0]:
            alle, neu = [*e.v.spuren.values(), *e.v.namenlos], {}
            for nr, (ort, gleis) in namen[1].items():
                x = min((x for x in alle if x.gleis == gleis), key=lambda x: abs((x.s - ort + .5) % 1 - .5), default=None)
                if x is not None and abs((x.s - ort + .5) % 1 - .5) < .03:
                    x.bewiesen = x.getippt = True
                    neu[int(nr)] = x
            e.v.spuren, e.v.namenlos, e.v.verloren, namen = neu, [x for x in alle if not any(x is y for y in neu.values())], {}, None
        while soll and soll[0][0] <= t:
            tz, nr, ort, *spur = soll.pop(0)                            # spur: 0 innen, 1 außen, 2 Box; steht sie dabei, muss auch sie stimmen
            fern = lambda x: abs((x.s - ort + .5) % 1 - .5) * e.v.strecke.laenge
            if nr:
                s = e.v.spuren.get(nr)
                passt = s is not None and t - s.t <= .5 and (not spur or s.gleis == spur[0])
                if passt and len(spur) > 1:
                    vorn = e.v.spuren.get(spur[1])
                    passt = (vorn is not None and t - vorn.t <= .5 and vorn.gleis == s.gleis
                             and 0 < (vorn.s - s.s) % 1 < .5)
                faelle.append((tz, nr, round(float(fern(s)), 2) if passt else None))
            else:                                                       # hier steht nichts: Glaubt sie trotzdem an ein Auto?
                faelle.append((tz, 'leer', None if any(t - x.t < .5 and fern(x) < .15 and (x.gross > .5 or n) for n, x in [*e.v.spuren.items(), *((0, x) for x in e.v.namenlos)]) else 0))
        if je_bild:
            je_bild(t, e)
    faelle.extend((tz, nr or 'leer', None) for tz, nr, *_ in soll)
    gut = [f for f in faelle if f[2] is not None and f[2] < d.get('toleranz_m', .6)]
    return {'faelle': faelle, 'richtig': len(gut) / len(faelle) if faelle else None, 'schlecht': [f for f in faelle if f not in gut], 'autos': sorted(e.v.spuren)}


def pruefe_antippen(a, von, start, bis, nr, ort, spur):
    """Einzelimpuls mit gespeicherten Bildern, ohne Funk oder vorgegebene Namen.
    Die Linie dient als unabhängiger Beleg. Sie darf die Zuordnung nicht liefern.
    """
    d = a.daten
    e = auge.Auge(strecke=os.path.join(HIER, 'strecke.json'))
    e.aussehen = plan.Aussehen(aussehen(d))
    e.aussehen.datei, e.an, e.zustand = None, True, 'sieht'
    e.v.strecke, e.daten = plan.Lage(e.daten, d['kamera']['p']), None
    e.setze_autos(d['dabei'], True)
    p = plaetze.Plaetze(threading.Condition(), lambda: None, lambda *args: None, lambda *args: None, uhr=lambda: t)
    p.auge, p.funk, p.strom = e, 'bereit', True
    begonnen, ende = False, None
    for t, bild in a.bilder(von, bis):
        e.genau = t
        e.nimm(t, cv2.resize(bild, (2 * auge.B, 2 * auge.H), interpolation=cv2.INTER_NEAREST))
        if t >= start and not begonnen:
            p.erkennen([nr])
            begonnen = True
        if p.probe:
            e.v.tippt = True
            p._tippe_an(t)
        ende = t
    s = e.v.spuren.get(nr)
    abstand = None
    if s and s.gleis == spur and ende >= bis - .15 and ende - s.t < .2 and not p.probe and p.tippversuche.get(nr) == 1:
        abstand = round(float(abs((s.s - ort + .5) % 1 - .5) * e.v.strecke.laenge), 3)
    linie = any(x[1:3] == ['linie', nr] and start < x[0] < bis for x in d['ereignisse'])
    damals = any(any(auto[0] == nr for auto in x[2]) for x in d['ereignisse'] if x[1] == 'autos' and start < x[0] < bis)
    gut = linie and abstand is not None and abstand < .15
    fall = (bis, nr, abstand)
    return dict(faelle=[fall], schlecht=[] if gut else [fall], richtig=float(gut), damals=damals)


def pruefe_aufnahme(a):
    name = os.path.basename(a.ordner)
    e = spiele(a)
    if name in ANTIPPEN:
        tipp = pruefe_antippen(a, *ANTIPPEN[name])
        e['faelle'] += tipp['faelle']
        e['schlecht'] += tipp['schlecht']
        e['damals'] = tipp['damals']
        e['richtig'] = 1 - len(e['schlecht']) / len(e['faelle'])
        if tipp['schlecht']:
            return name, False, e
    return name, None if e['richtig'] is None else e['richtig'] >= a.daten.get('mindestens', .75), e


def pruefe_foto(name, soll):
    """soll: {"autos": [[Ort, Spur], …], "schwer": [[Ort, Spur]], "plan": true}: Findet sie die Strecke (ohne Vorwissen oder ab "start") und jedes stehende Auto, und nichts anderes?"""
    bild = cv2.resize(cv2.imread(os.path.join(FOTOS, name)), (plan.BB, plan.BH), interpolation=cv2.INTER_AREA)
    daten = plan.lade(os.path.join(HIER, 'strecke.json'))
    e = plan.suche(daten, bild, [np.array(soll['start'])] if 'start' in soll else [], frist=60)    # start: die Lage, die sie damals von vorher noch kannte
    if not e:
        return name, not soll.get('plan', True), 'Strecke nicht gefunden'
    if 'autos' not in soll:
        return name, True, 'Strecke gefunden, %.2f' % e[2]
    genau = plan.suche(daten, bild, [np.array(soll['kamera'])]) if soll.get('kamera') else e
    lage = plan.Lage(daten, (genau or e)[0])
    if soll.get('nachstellen'):                                         # mit dieser etwas falschen Lage beginnen, wie damals
        lage = plan.stelle_nach(daten, bild, plan.Lage(daten, soll['nachstellen']))[0] or plan.Lage(daten, soll['nachstellen'])
    blick = plan.Aussehen(aussehen(soll))
    da = [(s, p) for s, p, _ in blick.autos(lage, cv2.resize(bild, (auge.B, auge.H), interpolation=cv2.INTER_AREA))]
    da = [(s, p) for s, p in da if (blick.wert_bei(s, (.05, -.05, .15)[p]) or 9) >= soll.get('ab_wert', 0)]     # anderes Licht als beim Lernen: Schwaches zählt nicht
    nah = lambda a, b: a[1] == b[1] and abs((a[0] - b[0] + .5) % 1 - .5) < .012
    schwer = soll.get('schwer', [])                                     # bekannte Grenze: darf fehlen, wird aber genannt
    fehlt = [x for x in soll['autos'] if not any(nah(x, y) for y in da)]
    offen = [x for x in schwer if not any(nah(x, y) for y in da)]
    zuviel = [(round(float(y[0]), 3), y[1]) for y in da if not any(nah(x, y) for x in soll['autos'] + schwer)]
    return name, not fehlt and not zuviel, ('alle %d Autos gefunden' % len(soll['autos'] + schwer) if not offen else '%d Autos gefunden, bekannte Grenze: %s übersehen' % (len(soll['autos'] + schwer) - len(offen), offen)) if not fehlt and not zuviel else 'fehlt %s, zu viel %s' % (fehlt, zuviel)


def film(a):
    """film.mp4 neben die Aufnahme legen: zum Anschauen, mit dem, was die aktuelle Fassung erkennt."""
    ziel = os.path.join(a.ordner, 'film.mp4')
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'mjpeg', '-r', '30', '-i', '-', '-pix_fmt', 'yuv420p', ziel], stdin=subprocess.PIPE)
    spiele(a, lambda t, e: p.stdin.write(e.jpeg()))
    p.stdin.close()
    p.wait()
    return ziel


def main(wahl):
    if wahl[:1] == ['--film']:
        for a in aufnahme.alle(*ORDNER):
            if wahl[1] in a.ordner:
                print(film(a))
        return 0
    passt = lambda n: not wahl or any(w in n for w in wahl)
    schlecht = geprueft = ohne = 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=5) as pool:
        soll = json.load(open(os.path.join(FOTOS, 'soll.json'), encoding='utf-8')) if os.path.exists(os.path.join(FOTOS, 'soll.json')) else {}
        fotos = [pool.submit(pruefe_foto, n, s) for n, s in soll.items() if passt(n)]
        filme = [pool.submit(pruefe_aufnahme, a) for a in aufnahme.alle(*ORDNER) if passt(os.path.basename(a.ordner))]
        for f in fotos:
            name, ok, text = f.result()
            geprueft += 1
            schlecht += not ok
            print('%-7s Foto      %-52s %s' % ('ok' if ok else 'FEHLER', name, text))
        for f in filme:
            name, ok, e = f.result()
            if ok is None:
                ohne += 1
                print('OFFEN   Aufnahme  %-52s ohne Prüfpunkt, nur abgespielt' % name)
                continue
            geprueft += 1
            schlecht += not ok
            print('%-7s Aufnahme  %-52s %d von %d Stellen richtig%s' % ('ok' if ok else 'FEHLER', name,
                  len(e['faelle']) - len(e['schlecht']), len(e['faelle']), ', falsch: %s' % e['schlecht'] if e['schlecht'] else ''))
            if 'damals' in e:
                print('        Antippen einzeln geprüft. Nummer im damaligen Protokoll %s.' % ('vorhanden' if e['damals'] else 'nicht vorhanden'))
    print('%d geprüft, %d nicht bestanden, %d ohne Prüfpunkt.' % (geprueft, schlecht, ohne))
    return 1 if schlecht else 0 if geprueft else 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
