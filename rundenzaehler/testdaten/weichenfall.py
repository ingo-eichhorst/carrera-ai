"""Vier Autos vom 27.12., 17:52. Ab dem Wiederanfahren bremst Rot selbst.

    .venv/bin/python testdaten/weichenfall.py [--hell 1] [--fps 24] [--saat 1] [-v]

Die Zeiten beziehen sich auf den letzten Originalclip. Die Stützpunkte sind
Näherungen aus den Bildern. Die Steuerung sieht nur simulierte Kamerabilder,
Tasten, Gas und anfangs die bekannten Namen. Kein Zugriff auf die echte Bahn.
"""
import argparse
import collections
import json
import os
import random

import cv2
import numpy as np

import bahnsim as sim

# Zurückgelegte Runden seit der letzten Zähllinie. Rot ist noch vor der Linie.
WEGE = {
    1: [(45.63, .375), (47.26, .543), (49.63, .813), (51.2, .982), (55.0, .982),
        (55.32, 1.), (58.94, 1.), (59.57, 1.055), (61.74, 1.362),
        (63.43, 1.546), (64.96, 1.710), (66.6, 1.927)],
    5: [(45.63, .109), (47.26, .327), (48.87, .524), (51.2, .758), (58.94, .758),
        (60.06, .850), (61.19, 1.), (63.43, 1.296), (64.96, 1.489), (66.6, 1.496)],
    6: [(45.63, .009), (46.70, .145), (47.53, .232), (48.33, .332),
        (48.82, .374), (49.27, .374), (49.7, .419), (50.41, .505), (50.96, .546)],
    2: [(45.63, -.109), (46.59, 0), (47.5, .145), (48.1, .201),
        (49.13, .327), (49.51, .370)]
}
START = 45.63
FREIGABE = 58.6633              # erster Gasbefehl der Wiederanfahrt von Rot


def szene(saat=1, hell=1., fps=24, namenlos=False, reden=False, je_bild=None):
    if not 0 < fps <= 1 / sim.DT or hell <= 0:
        raise ValueError("Bildrate muss zwischen 1 und 50 liegen. Helligkeit muss positiv sein.")
    pfad = os.path.join(os.path.dirname(sim.HIER), 'strecke.json')
    kamera = sim.Kamera(sim.plan.lade(pfad), hell, np.random.default_rng(saat))
    lage = kamera.l
    L, w = lage.laenge, lage.weichen[0]
    auge = sim.auge.Auge(strecke=pfad)
    auge.an, auge.zustand, auge.v.strecke, auge.naechste_suche = True, 'sieht', lage, 1e9
    auge.aussehen = sim.plan.Aussehen(os.path.join(sim.HIER, 'sim-aussehen-sauber.npz'))
    auge.aussehen.datei = None
    auge.setze_autos(list(WEGE), True)
    rot = sim.ki.Ki(8000, random.Random(saat), {'kv': sim.AUTOS[2]['kv']})
    rot.kamera = True
    autos = {n: dict(nr=n, s=weg[0][1] % 1, spur=int(n == 5), v=0., licht=True, ab=None, **sim.AUTOS[n]) for n, weg in WEGE.items()}
    kurven = {n: tuple(zip(*weg)) for n, weg in WEGE.items()}
    leitung, bilder = collections.deque(), collections.deque()
    naechstes = START - 1
    stufe, gas, benannt, entfernt = 0, 0, False, False
    abstand, vorlauf, pruefungen, fehler = L, L, [], []
    ohne_nummer_gesehen = False
    zeiten = collections.deque([47.55, 48.9, 49.22, 50.55, 51.45, 58.66, 59.66, 60.66, 61.66, 66.55])
    tempo_letzte_sekunde = 0.
    ende = FREIGABE + 8
    for schritt in range(round((ende - START + 1) / sim.DT)):
        t = round(START - 1 + schritt * sim.DT, 4)
        while leitung and leitung[0][0] <= t:
            _, stufe = leitung.popleft()
        for n, x in autos.items():
            if n == 2 and t >= FREIGABE:
                x['stufe'] = stufe
                sim.motor(x, lage)
                if t >= ende - 1:
                    tempo_letzte_sekunde = max(tempo_letzte_sekunde, x['v'])
                x['s'] += x['v'] * sim.DT / L
                abstand = min(abstand, (autos[6]['s'] - x['s']) * L)
            else:
                s = float(np.interp(t, *kurven[n]))
                x['v'] = ((s - x['s'] + .5) % 1 - .5) * L / sim.DT
                x['s'] = s % 1
                if n in (2, 6) and s >= w:
                    x['spur'] = 1
                    x['weiche'] = w if (s - w) * L < sim.DIAGONALE else None
        if t < FREIGABE and autos[2]['spur'] == 1:
            vorlauf = min(vorlauf, (autos[6]['s'] - autos[2]['s']) * L)
        if t >= naechstes:
            bilder.append((t, kamera.nimm(list(autos.values()))))
            if je_bild and t >= START:
                je_bild(t, bilder[-1][1], autos, gas)
            naechstes += 1 / fps
        while bilder and bilder[0][0] + .07 <= t:
            zeit, bild = bilder.popleft()
            auge.genau = zeit
            auge.nimm(zeit, cv2.resize(bild, (960, 720), interpolation=cv2.INTER_NEAREST))
            if auge.rechner:
                auge.rechner.join()
        if not benannt and t >= START - .2:
            auge.setze_namen({n: dict(alt=x['s'], neu=x['s'], spur=x['spur'], farbe=None) for n, x in autos.items()}, t)
            benannt = True
        if namenlos and not entfernt and t >= FREIGABE - .1:
            # Fehler gezielt einspeisen: Das stehende Hindernis verliert seine Nummer.
            a = auge.v.spuren.pop(6, None)
            if a is not None:
                auge.v.namenlos.append(a)
                entfernt = True
        if t >= FREIGABE:
            blick = auge.blick(2, t)
            if entfernt and 6 not in auge.v.spuren and blick and blick.vorn:
                d, tempo = blick.vorn
                if d < .8 and abs(tempo) < .15 and abs(d - (autos[6]['s'] - autos[2]['s']) * L) < .15:
                    ohne_nummer_gesehen = True
            befehl, _ = rot.schritt(t, True, blick)
            gas = befehl // 8
            leitung.append((t + .14, gas))
        stufen = {n: int(x['v'] > .02) for n, x in autos.items()}
        if 48.7 < t < 50.5:
            stufen[6] = 12             # Hellblau stockt trotz Gas
        if t >= FREIGABE:
            stufen[2] = gas
        auge.gas(t, stufen)
        auge.setze_absicht([], [6] if 46.3 <= t < 46.53 else [2] if 47 <= t < 47.59 else [], t)
        if zeiten and t >= zeiten[0]:
            zeiten.popleft()
            for n in (2, 6):
                x = autos[n]
                b = auge.blick(n, t)
                if n == 6 and namenlos and entfernt:
                    continue
                if x.get('weiche') is not None:
                    continue
                ok = bool(b and not b.verdeckt and not b.daneben and (b.quer < 0) == bool(x['spur'])
                          and abs((b.s - x['s'] + .5) % 1 - .5) * L < .25)
                pruefungen.append(ok)
                if not ok:
                    fehler.append((t, n, round(x['s'], 3), None if not b else (round(float(b.s), 3), float(b.quer))))
            if reden:
                print(t, 'Rot', round(autos[2]['s'], 3), 'Gas', gas, 'Hellblau', round(autos[6]['s'], 3),
                      'Kamera', {n: ('ia'[a.gleis], round(float(a.s), 3)) for n, a in auge.v.spuren.items()})
    return dict(saat=saat, hell=hell, fps=fps, namenlos=entfernt, richtig=sum(pruefungen), geprueft=len(pruefungen),
                fehler=fehler, ohne_nummer_gesehen=ohne_nummer_gesehen,
                vorlauf_m=round(vorlauf, 3), ab_freigabe_m=round(abstand, 3), kontakt=min(vorlauf, abstand) < .14,
                rot_gefahren_m=round((autos[2]['s'] - .37) * L, 3), letzte_sekunde_max_m_s=round(tempo_letzte_sekunde, 3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hell', type=float, default=1.)
    parser.add_argument('--fps', type=int, default=24)
    parser.add_argument('--saat', type=int, default=1)
    parser.add_argument('--namenlos', action='store_true')
    parser.add_argument('-v', dest='reden', action='store_true')
    print(json.dumps(szene(**vars(parser.parse_args()))))
