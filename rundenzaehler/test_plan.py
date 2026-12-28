"""Tests für Streckenplan, Tempoprofil und Fahren nach Plan. Braucht numpy und opencv.

  .venv/bin/python -m unittest -v test_plan
"""
import collections
import json
import os
import random
import threading
import tempfile
import unittest

import cv2
import numpy as np

import auge
import ki
import plan

DATEN = plan.lade(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'strecke.json'))
KAMERA = plan.blickwinkel(.70, .65, 1.78, 784., (.3, 0, .21))


def male(p, saat=1):
    """Bahn mit weißen Strichen auf Holzboden, dazu ein paar weiße Gegenstände, die nicht dazugehören"""
    r = np.random.default_rng(saat)
    b = np.full((plan.BH, plan.BB, 3), (90, 130, 165), np.uint8)
    m, q, s = np.array(DATEN['mitte']), np.array(DATEN['quer']), np.array(DATEN['s'])
    aussen, innen = plan.projiziere(p, m + .1 * q), plan.projiziere(p, m - .1 * q)
    for i in range(len(s)):
        j = (i + 1) % len(s)
        cv2.fillConvexPoly(b, np.array([aussen[i], aussen[j], innen[j], innen[i]]).round().astype(np.int32), (45, 42, 40))
    links, rechts = plan.projiziere(p, m + .003 * q), plan.projiziere(p, m - .003 * q)
    for i in range(len(s) - 1):
        if s[i] % .07 < .035:
            cv2.fillConvexPoly(b, (16 * np.array([links[i], links[i + 1], rechts[i + 1], rechts[i]])).round().astype(np.int32), (235, 235, 235), cv2.LINE_AA, 4)
    cv2.rectangle(b, (400, 420), (520, 500), (240, 240, 240), -1)
    for x, y in r.integers(50, 700, (25, 2)):
        cv2.rectangle(b, (int(x), int(y)), (int(x) + 9, int(y) + 3), (230, 230, 230), -1)
    return np.clip(cv2.GaussianBlur(b, (0, 0), .7).astype(int) + r.integers(-5, 6, b.shape), 0, 255).astype(np.uint8)


class Suche(unittest.TestCase):
    def pruefe(self, wahr, e):
        self.assertIsNotNone(e)
        m = np.array(DATEN['mitte'])
        self.assertLess(np.median(np.hypot(*(plan.projiziere(wahr, m) - plan.projiziere(e[0], m)).T)), 2)

    def test_findet_die_strecke_ohne_vorwissen(self):
        self.pruefe(KAMERA, plan.suche(DATEN, male(KAMERA)))

    def test_aus_einer_ganz_anderen_ecke(self):
        p = plan.blickwinkel(3.9, .85, 2.0, 770., (-.1, 0, .1))
        self.pruefe(p, plan.suche(DATEN, male(p, 2)))

    def test_alte_lage_hilft_nach_dem_anstossen(self):
        p = KAMERA + (0, .02, -.02, .01, .03, -.02, .03)
        self.pruefe(p, plan.suche(DATEN, male(p), [KAMERA], 0.0))

    def test_kein_winziger_plan(self):
        """Am 25.12.2026 schrumpfte der Plan auf einen Strich von 7 cm, der genau auf der Bahn lag, und das Cockpit merkte sich das."""
        winzig = np.array([85.73, -2.681, -.417, -.0178, -.5448, -.9467, 1.588])
        self.assertEqual(plan.Deckung(DATEN, male(KAMERA)).guete(winzig)[1], 0.0)
        self.pruefe(KAMERA, plan.suche(DATEN, male(KAMERA), [winzig]))

    def test_falsches_bild(self):
        self.assertIsNone(plan.suche(DATEN, np.full((plan.BH, plan.BB, 3), 120, np.uint8)))
        r = np.random.default_rng(3)
        b = np.full((plan.BH, plan.BB, 3), 50, np.uint8)
        for x, y in r.integers(20, 700, (300, 2)):
            cv2.rectangle(b, (int(x * 1.3), int(y)), (int(x * 1.3) + 12, int(y) + 4), (235, 235, 235), -1)
        self.assertIsNone(plan.suche(DATEN, b, frist=5))

    def test_kamera_merken(self):
        with tempfile.TemporaryDirectory() as o:
            pfad = os.path.join(o, 'kamera.json')
            self.assertEqual(plan.lade_kamera(pfad), [])
            plan.merke_kamera(pfad, KAMERA)
            self.assertTrue(np.allclose(plan.lade_kamera(pfad)[0], KAMERA))
            for quatsch in ('{', '{"p": [1, 2]}', '[]'):
                with open(pfad, 'w') as f:
                    f.write(quatsch)
                self.assertEqual(plan.lade_kamera(pfad), [])


class LageUndProfil(unittest.TestCase):
    def setUp(self):
        self.l = plan.Lage(DATEN, KAMERA)

    def test_ort_und_spur(self):
        for i in range(0, len(self.l.s), 37):
            for spur, quer in ((0, .05), (1, -.05)):
                s, d, q = self.l.ort(*self.l.schlitze[spur, i], self.l.s[i])
                self.assertLess(abs((s - self.l.s[i] + .5) % 1 - .5) * self.l.laenge, .01)
                self.assertLess(d, .004)
                self.assertAlmostEqual(q, quer, delta=.004)

    def test_weichen_und_berg(self):
        self.assertAlmostEqual(self.l.weichen[0], .145, delta=.005)
        self.assertAlmostEqual(self.l.weichen[1], .332, delta=.005)
        self.assertGreater(self.l.steigung(.25), .2)                            # Auffahrt zur Brücke
        self.assertEqual(self.l.steigung(.8), 0)

    def test_profil(self):
        for zeit in (12, 8, 6):
            p = plan.Profil(self.l, zeit)
            self.assertAlmostEqual(p.zeit, zeit, delta=.02)
            self.assertFalse(p.am_limit)
            for spur, o in enumerate((.05, -.05)):
                a = p.v[spur] ** 2 * np.abs(self.l.k / (1 - self.l.k * o))
                self.assertLess(a.max(), p.a * 1.01)                            # nirgends schneller, als die Kurve erlaubt
                self.assertGreater(p.dv[spur].min(), -4.5)
                if zeit >= 8:
                    self.assertLess(p.v[spur].max(), 1.1 * p.v[spur].min())     # gleichmäßig wie ein Mensch, kein Stop-and-go (Wunsch vom 27.12.2026)
        self.assertTrue(plan.Profil(self.l, 3).am_limit)
        vorsicht = np.ones(len(self.l.s))
        vorsicht[400:480] = .5
        self.assertLess(plan.Profil(self.l, 7, vorsicht=vorsicht).v[0, 440], plan.Profil(self.l, 7).v[0, 440] * .9)


class LeereBahn(unittest.TestCase):
    def test_findet_stehende_autos_auch_dunkle(self):
        l, r = plan.Lage(DATEN, KAMERA), np.random.default_rng(3)
        grund = np.full((360, 480, 3), (38, 36, 36), np.uint8)
        for p in l.schlitze:
            cv2.polylines(grund, [np.nan_to_num(p).round().astype(np.int32)], True, (110, 115, 120), 1)
        rausch = lambda b: np.clip(b.astype(int) + r.integers(-5, 6, b.shape), 0, 255).astype(np.uint8)
        a = plan.Aussehen()
        self.assertEqual(a.autos(l, grund), [])                                 # kennt die leere Bahn noch nicht: sagt lieber nichts
        for _ in range(8):
            a.lerne(l, rausch(grund), np.ones((3, int(l.laenge / a.TAKT)), bool))
        self.assertEqual(a.autos(l, rausch(grund)), [])
        self.assertEqual(a.autos(l, rausch(np.clip(grund.astype(int) + 25, 0, 255))), [])         # jemand macht Licht an
        b = grund.copy()
        for s, spur, farbe in ((.45, 0, (40, 40, 190)), (.8, 1, (110, 55, 30)), (.01, 2, (205, 210, 215))):
            x, y = l.schlitze[spur, int(s * len(l.s))]
            i = int(s * len(l.s))
            u, v = l.px_laengs[i] * .065, l.px_quer[i] * .027
            cv2.fillPoly(b, [np.array([(x, y) + u + v, (x, y) + u - v, (x, y) - u - v, (x, y) - u + v]).round().astype(np.int32)], farbe)
        for _ in range(30):                                                     # auch wer lange dasteht, wird nie zur leeren Bahn
            a.lerne(l, rausch(b), np.ones((3, int(l.laenge / a.TAKT)), bool))
        gefunden = sorted(a.autos(l, rausch(b)), key=lambda x: x[0])
        self.assertEqual([(round(s, 2), spur) for s, spur, _ in gefunden], [(.01, 2), (.45, 0), (.8, 1)])                 # das weiße steht in der Box
        self.assertGreater(gefunden[1][2][1], 25)                               # rot
        self.assertLess(gefunden[2][2][2], -10)                                 # dunkelblau


class Bruecke(unittest.TestCase):
    def test_auf_der_bruecke_ist_nicht_darunter(self):
        l = plan.Lage(DATEN, KAMERA)
        for spur in (0, 1):
            verdeckt = np.where(l.unten[spur])[0] / len(l.s)
            self.assertTrue(.55 < verdeckt.min() < verdeckt.max() < .64, (verdeckt.min(), verdeckt.max()))
            for s in np.linspace(.30, .42, 25):
                self.assertAlmostEqual(l.ort(*l.schlitze[spur, int(s * len(l.s))])[0], s, delta=.01)


class NachPlan(unittest.TestCase):
    """Ganze Kette ohne Bahn: Auto nach einfachem Modell, Kamera mit Verzug und Zittern, Verfolger, KI, Gasstufe mit Verzug"""

    def fahre(self, ziel, sekunden, kv=.45, traege=.22, haftung=99.0, wissen=None, start=.97, haft_los=0.0):
        """haft_los: so viel Tempo (m/s) müsste das Gas bringen, damit das Auto überhaupt weiterrollt"""
        l, r, v = plan.Lage(DATEN, KAMERA), random.Random(1), auge.Verfolger()
        v.strecke, k, n = l, ki.Ki(int(ziel * 1000), r, wissen), len(l.s)
        s, tempo, t, stufe, letzte, raus, stand, n_bild, n_befehl = start, 0.0, 0.0, 0, None, False, None, 0.0, 0.0
        leitung, bilder, linien, runden, abfluege, querb = collections.deque(), collections.deque(), collections.deque(), [], [], 0.0
        while t < sekunden:
            while leitung and leitung[0][0] <= t:
                stufe = leitung.popleft()[1]
            vorher, i = s, int(s * n)
            wunsch = max(0.0, kv * stufe - .1 - l.last[i]) if stufe else 0.0
            wunsch *= wunsch > haft_los or tempo > .8 * haft_los
            tempo = 0.0 if raus else tempo + .01 / (traege if stufe else .2) * (wunsch - tempo)
            s = (s + tempo * .01 / l.laenge) % 1
            a = tempo ** 2 * abs(l.k[i] / (1 - .05 * l.k[i]))
            querb = max(querb, a)
            if a > haftung and not raus:
                raus = True
                abfluege.append(round(t, 1))
            if k.zustand == ki.STEHT:                                           # der Mensch stellt das Auto nach 3 s zurück und tippt dann auf „Weiter“
                stand = t if stand is None else stand
                if raus and t - stand > 3:
                    raus, letzte, s, vorher = False, None, .97, .97
                if t - stand > 5.5:
                    stand = None
                    k.weiter()
            if s < vorher:
                linien.append((t + .1, t))
            while linien and linien[0][0] <= t:
                _, wann = linien.popleft()
                v.linie(3, t)
                k.linie(t, round(wann * 1000))
                if letzte:
                    runden.append(wann - letzte)
                letzte = wann
            if t >= n_bild:
                n_bild += 1 / 30
                x, y = l.schlitze[0, i] + (l.px_quer[i] * .22 if raus else 0) + (r.gauss(0, 1), r.gauss(0, 1)) + ((r.gauss(0, .06) * l.px_laengs[i]) if .27 < s < .32 else 0)
                bilder.append((t + .08, t, [] if .575 < s < .595 and not raus else [(x, y, 150)]))
            while bilder and bilder[0][0] <= t:
                _, wann, f = bilder.popleft()
                v.bild(wann, f)
            if t >= n_befehl:
                n_befehl += .02
                a = v.spuren.get(3)
                alter = t - a.t if a else 0
                a = a if alter < auge.VERSCHOLLEN else None
                if not a and v.namenlos:
                    v.erkenne(3, v.namenlos[-1].t)
                blick = a and auge.Blick((a.s + a.vs * min(alter, 1)) % 1, alter < .3 and a.steht(), alter > .3, a.vs, a.quer,
                                         a.daneben is not None and a.t - a.daneben > .3, l, a.s, a.t)
                leitung.append((t + .2, k.schritt(t, True, blick)[0] // 8))
            t += .01
        return k, runden, abfluege, querb

    def test_trifft_die_rundenzeit_mit_verschiedenen_autos(self):
        for kv, traege in ((.45, .22), (.6, .3)):
            k, runden, _, querb = self.fahre(7, 50, kv, traege)
            self.assertAlmostEqual(runden[-1], 7, delta=.2)
            self.assertGreater(runden[0], 7.7)                                  # beginnt ruhig
            self.assertLess(querb, 9)
            self.assertEqual(k.zustand, ki.FAEHRT)
            self.assertTrue(k.stand()['plan'])
            json.dumps(k.stand())

    def test_findet_nach_einem_abflug_die_grenze(self):
        k, runden, abfluege, _ = self.fahre(4.5, 130, haftung=8)
        self.assertTrue(1 <= len(abfluege) <= 3, abfluege)
        self.assertLess(max(abfluege), 100)                                     # danach ist Ruhe
        self.assertLess(runden[-1], 7.8)                                        # bis zum 28.12.2026 7,3: Seitdem gibt sie erst 25 cm hinter der Kurve wieder Gas (Schnell)
        self.assertLess(k.haftung, 8.5)
        self.assertTrue(k.stand()['am_limit'])

    def test_abflug_weit_weg_von_der_bahn(self):
        """Am 26.12.2026 flog Auto 2 aus der großen Kurve, lag außerhalb des Bildes der Bahn, und die KI gab weiter Gas."""
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(6000, random.Random(1), {'kv': .45, 'anspruch': 6})
        k.kennt, k.kamera, t = 9.0, True, 0.0
        blick = lambda s, v, steht=False: auge.Blick(s, steht, False, v / l.laenge, .05, False, l, s, t)
        while t < 3:
            k.schritt(t, True, blick(.9 + .002 * t, 1.6))
            t += .02
        gas = []
        while t < 7:                                                            # weg
            gas.append(k.schritt(t, True, None)[0])
            t += .02
        self.assertTrue(gas[10] > 0 and max(gas[70:]) == 0)
        self.assertEqual((k.zustand, k.verschwunden), (ki.STEHT, True))
        self.assertLess(k.haftung, plan.Profil.A_MAX)
        self.assertLess(k.vorsicht[int(.88 * len(l.s))], 1)
        import copy
        irrtum = copy.deepcopy(k)
        irrtum.linie(t, 7000)                                                   # die Zähllinie meldet es: war gar nicht weg
        self.assertEqual((irrtum.zustand, irrtum.haftung), (ki.FAEHRT, None))
        self.assertEqual(min(irrtum.vorsicht), 1)
        ende, v = t + 6, 0
        while t < ende:                                                         # der Mensch setzt es wieder ein
            v = max(v, k.schritt(t, True, blick(.6, 0.0, True))[0])
            if t < ende - 4:
                self.assertEqual(v, 0)
            t += .02
        self.assertEqual(k.zustand, ki.FAEHRT)
        self.assertGreater(v, 0)

    def test_los_waehrend_sie_noch_rollt(self):
        """Am 26.12.2026 kam „los“, als Auto 2 gerade auf die Weiche rollte: Das Gas begann wieder bei null, und es blieb stromlos liegen."""
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(6500, random.Random(1), {'kv': .4, 'anspruch': 6})
        k.kennt, t, s, v, stufe, leitung, langsamste = 9.0, 0.0, .10, 0.0, 0, collections.deque(), 9.0
        k.stelle_auf(.98, -1)
        while t < 6 and s < .2:
            while leitung and leitung[0][0] <= t:
                stufe = leitung.popleft()[1]
            wunsch = max(0.0, .4 * stufe - .05 - l.last[int(s * len(l.s))]) if stufe else 0.0
            v += .02 / (.22 if stufe else .2) * (wunsch - v)
            s += v * .02 / l.laenge
            if s > .13 and k.start_ziel:
                k.starte()
            if .147 < s < .168:
                langsamste = min(langsamste, v)
            leitung.append((t + .12, k.schritt(t, True, auge.Blick(s, v < .02, False, v / l.laenge, -.05, False, l, s, t))[0] // 8))
            t += .02
        self.assertGreater(s, .2)
        self.assertGreater(langsamste, .7)

    def test_im_stand_keine_weichentaste(self):
        """Im Stand schaltet sie am Auto das Licht aus und an. Zum Tanken muss sie trotzdem gehalten werden."""
        l = plan.Lage(DATEN, KAMERA)
        for tempo, taste in ((0.0, False), (.9, True)):
            k = ki.Ki(6500, random.Random(1), {'kv': .4, 'anspruch': 6})
            k.kennt, k.tank = 9.0, 2                                            # will an die Box und steht außen vor der Weiche
            self.assertEqual([k.schritt(t * .02, True, auge.Blick(.1, tempo == 0, False, tempo / l.laenge, -.05, False, l, .1, t * .02))[1] for t in range(70)][-20:], [taste] * 20)       # erst wenn sie selbst Gas gibt
        k.box, k.box_seit, k.box_tank, k.box_alt, k.in_box = 'drin', .4, 2, False, True
        s = ki.TANKSENSOR + .005
        self.assertTrue(k.schritt(.5, True, auge.Blick(s, True, False, 0.0, .15, False, l, s, .5))[1])

    def test_im_pulk_verloren_und_gleich_wieder_da(self):
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(6500, random.Random(1), {'kv': .4, 'anspruch': 6})
        k.kennt, k.zustand, k.verschwunden = 9.0, ki.STEHT, True
        for i in range(60):                                                     # rollt, von hinten geschoben, sichtbar auf der Bahn weiter
            k.schritt(i * .02, True, auge.Blick(.6 + .001 * i, False, False, .4 / l.laenge, .05, False, l, .6, i * .02))
        self.assertEqual((k.zustand, k.verschwunden), (ki.FAEHRT, False))

    def test_ohne_kamera_wird_nichts_vermisst(self):
        k, t = ki.Ki(9000, random.Random(1)), 0.0
        while t < 8:
            gas = k.schritt(t, True, None)[0]
            t += .02
        self.assertGreater(gas, 0)

    def test_merkt_sich_das_auto(self):
        k, runden, _, _ = self.fahre(7, 50, .3)
        w = json.loads(json.dumps(k.wissen()))
        neu, runden2, _, _ = self.fahre(7, 24, .3, wissen=w)
        self.assertLess(runden2[0], runden[0] - 1)                              # weiß schon, wie es fährt
        self.assertIsNone(neu.bekannt)
        self.assertAlmostEqual(neu.kv, k.kv, delta=.04)
        w['haftung'] = 3.0
        anderes, _, _, _ = self.fahre(7, 24, .6, wissen=w)                       # ein anderes Auto auf demselben Platz
        self.assertIsNone(anderes.haftung)
        self.assertIsNone(ki.Ki(9000).wissen())
        self.assertEqual(ki.Ki(9000, wissen={'kv': 'x', 'last': 5}).kv, .45)
        self.assertEqual(ki.Ki(9000, wissen={'kv': .3, 'anspruch': 6}).anspruch, 9)

    def test_schwaches_auto_bleibt_beim_kennenlernen_nicht_stehen(self):
        """Am 25.12.2026 fuhr Auto 5 blind mit Stufe 3, bekam nach dem Erkennen nur Stufe 2 und blieb stehen: kein Abflug."""
        for start in (.97, .05):
            k, runden, _, _ = self.fahre(9, 40, .3, haft_los=.62, start=start)
            self.assertEqual(k.zustand, ki.FAEHRT)
            self.assertGreater(len(runden), 1)
            self.assertIsNone(k.haftung)

    def test_ohne_kamera_geht_es_ruhig_weiter(self):
        k, _, _, _ = self.fahre(7, 30)
        t, gas = 30.0, []
        for _ in range(100):
            gas.append(k.schritt(t, True, None)[0])
            t += .02
        self.assertTrue(8 <= np.mean(gas[10:]) <= 40, np.mean(gas))



class Verkehr(unittest.TestCase):
    """Ein Auto voraus: abstand in m, tempo in m/s, quer der Spur. Das eigene fährt innen (quer .05)."""

    def fahre(self, andere, s=.4, sekunden=20, halt=1e9):
        self.weg = []
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(8000, random.Random(4))
        k.kennt, k.probe, k.wechsel = 9.0, None, None
        v, t, leitung, stufe, tasten, orte = .8, 0.0, collections.deque(), 0, [], [(s, tempo, quer) for s, tempo, quer in andere]
        abstand = 9.0
        while t < sekunden:
            while leitung and leitung[0][0] <= t:
                stufe = leitung.popleft()[1]
            v += .02 / (.22 if stufe else .2) * (.45 * stufe - v)
            s = (s + v * .02 / l.laenge) % 1
            orte = [((o + tempo * .02 / l.laenge) % 1, tempo, quer) for o, tempo, quer in orte]
            liste = [(((o - s) % 1) * l.laenge, quer, tempo) for o, tempo, quer in orte]
            vorn = min(((w, tempo) for w, quer, tempo in liste if quer > 0), default=None)
            abstand = min(abstand, vorn[0] if vorn else 9.0)
            if t > halt:
                k.halt()
            self.s = s
            self.weg.append((s, v))
            gas, taste = k.schritt(t, True, auge.Blick(s, v < .02, False, v / l.laenge, .05, False, l, s, t, vorn, liste))
            leitung.append((t + .2, gas // 8))
            tasten += [round(s, 2)] if taste else []
            t += .02
        return k, v, abstand, tasten

    def test_licht_bleibt_an_wenn_jemand_das_auto_schiebt(self):
        """Am 26.12.2026 schob der Nutzer ein hängendes Auto über die Weiche, und die KI schaltete ihm dabei das Licht aus."""
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(8000, random.Random(4))
        k.kennt, k.probe, k.wechsel = 9.0, None, (0.0, 1.0)
        for i in range(100):                                                    # steht dicht hinter einem anderen: kein Gas, wird aber bewegt
            s, t = l.weichen[1] - .05 + i * .0004, i * .02
            gas, taste = k.schritt(t, True, auge.Blick(s, False, False, .5 / l.laenge, .05, False, l, s, t, (.10, 0.0), ()))
            self.assertFalse(taste)

    def test_wechselt_nie_wenn_eins_daneben_faehrt(self):
        """Am 26.12.2026 fuhren beide nebeneinander, die Kamera verwechselte hinten ihre Spuren, und beide drückten zugleich: Unfall."""
        l = plan.Lage(DATEN, KAMERA)
        for tank in (15, 2):                                                    # aus Laune oder auf dem Weg in die Box
            for eigene, andere in ((.06, .05), (-.04, -.05), (.05, -.05), (-.05, .05)):
                k = ki.Ki(8000, random.Random(4))
                k.kennt, k.probe, k.wechsel = 9.0, None, (0.0, 1.0)
                k.betanke(tank, False)
                for i in range(300):
                    s, t = l.weichen[1] - .10 + i * .0005, i * .02
                    _, taste = k.schritt(t, True, auge.Blick(s, False, False, 1.0 / l.laenge, eigene, False, l, s, t, None, ((l.laenge - .05, andere, 1.0),)))
                    self.assertFalse(taste, (tank, eigene, andere, s))

    def test_wartet_hinter_einem_stehenden_auto(self):
        k, v, abstand, _ = self.fahre([(.7, 0.0, .05)])
        self.assertEqual(k.zustand, ki.FAEHRT)
        self.assertLess(v, .03)
        self.assertTrue(.16 < abstand < .35, abstand)

    def test_faehrt_hinter_einem_langsamen_her(self):
        k, v, abstand, _ = self.fahre([(.5, .4, .05)], s=.42, sekunden=6)
        self.assertGreater(abstand, .16)
        self.assertAlmostEqual(v, .4, delta=.15)

    def test_ohne_kontakt_auf_der_weiche_nicht_immer_mehr_gas(self):
        """Simulation 27.12.2026: Hellblau lag ohne Kontakt auf der ersten Weiche, die KI gab bis Stufe 15, und beim Anschieben flog es in der Kurve dahinter ab."""
        l = plan.Lage(DATEN, KAMERA); s = l.weichen[0] + .27 / l.laenge
        k = ki.Ki(8000, random.Random(3)); k.kennt, k.kv, k.kamera = 9.0, .14, True; gas = []
        for i in range(125):                                            # 2,5 s: danach gibt sie ohnehin auf
            t = i * .02; g, _ = k.schritt(t, True, auge.Blick(s, t > 1, False, 0.0, -.05, False, l, s, t)); gas.append((t, g // 8))
        self.assertGreater(max(g for t, g in gas if t < .9), 0)
        self.assertLessEqual(max(g for t, g in gas if t > 1.2), 12)

    def test_kolonne_bremst_mit_dem_uebernaechsten(self):
        """Steht zwei Autos weiter vorn eins, wird sie langsamer, auch wenn das Auto direkt davor noch fährt"""
        l = plan.Lage(DATEN, KAMERA); s = .5
        def tempo(andere):
            k = ki.Ki(8000, random.Random(3)); k.kennt, k.kv, k.kamera = 9.0, .3, True
            for i in range(100):
                t = i * .02; k.schritt(t, True, auge.Blick(s, False, False, 1.1 / l.laenge, .05, False, l, s, t, (.95, 1.1), andere))
            k._stufe(t, k.blick); return k.grund
        self.assertFalse(tempo([(.95, .05, 1.1)]))
        self.assertEqual(tempo([(.95, .05, 1.1), (1.35, .05, 0.0)]), 'folgt')
        self.assertFalse(tempo([(.95, .05, 1.1), (1.35, -.05, 0.0)]))    # auf der anderen Spur stört es nicht

    def test_zu_dicht_dran_oeffnet_den_abstand(self):
        """Simulation 27.12.2026, Fall 34: Rot war Dunkelblau auf 35 cm nah gekommen, fuhr dann genauso schnell weiter und fuhr beim nächsten Bremsen auf."""
        l = plan.Lage(DATEN, KAMERA); s = .5
        k = ki.Ki(8000, random.Random(3)); k.kennt, k.kv, k.kamera = 9.0, .3, True
        for i in range(100):
            t = i * .02; k.schritt(t, True, auge.Blick(s, False, False, .9 / l.laenge, .05, False, l, s, t, (.35, .9), [(.35, .05, .9)]))
        k.tempo = .9
        nah = k._stufe(t, k.blick)
        k.blick = k.blick._replace(vorn=(.8, .9), andere=[(.8, .05, .9)]); k.tempo = .9
        self.assertLess(nah, .8 * k._stufe(t, k.blick))

    def test_schnell_genug_auf_der_weiche(self):
        """Fall 35: Auf der Weiche gilt ein Mindestgas. Fährt das Auto gemessen schon 1,6 m/s, darf es kleiner sein, aber nie null."""
        l = plan.Lage(DATEN, KAMERA); s = l.weichen[0] + .1 / l.laenge
        def gas(gemessen):
            k = ki.Ki(8000, random.Random(3)); k.kennt, k.kv, k.kamera, k.ort, k.tempo = 9.0, .26, True, s, .9
            b = auge.Blick(s, False, False, gemessen / l.laenge, .05, False, l, s, 0.0); k.blick = b; k._plane(l); k.stufe = 4
            return k._stufe(0.0, b)
        self.assertGreater(gas(1.0), 0)
        self.assertGreater(gas(1.6), 0)
        self.assertLess(gas(1.6), gas(1.0))

    def test_mit_netz_ist_es_dasselbe_auto(self):
        """Fall 35: Rot rollte über die stromlose Boxenausfahrt, wirkte träge und galt als fremdes Auto. Das Netz erkennt es am Aussehen: Was sie über das Auto weiß, bleibt.
        Das gemessene Tempo je Stufe gilt aber: Nach dem Rennen vom 27.12.2026 war bei Dunkelblau .144 statt .30 gespeichert."""
        for netz, haftung in ((False, None), (True, 5.0)):
            k = ki.Ki(8000); k.kv, k.bekannt, k.gesehen_als, k.haftung = .40, .40, netz, 5.0
            k._pruefe_auto(.26)
            self.assertAlmostEqual(k.kv, .26); self.assertEqual(k.haftung, haftung)
        k = ki.Ki(8000); k.kv, k.bekannt, k.gesehen_als = .40, .40, True
        k._pruefe_auto(.38); self.assertAlmostEqual(k.kv, .40)          # kleine Unterschiede lernt sie wie bisher nach und nach

    def test_angeschoben_ist_nicht_kraeftiger(self):
        """Echte Bahn, 28.12.2026: Dunkelblau schob Hellblau mit 1,3 m/s um die Bahn. Die KI hielt Hellblau danach für dreieinhalbmal so kräftig (.15 → .53), gab fast kein Gas mehr, und es blieb hängen."""
        l = plan.Lage(DATEN, KAMERA)
        for dahinter, hoechstens in (((l.laenge - .12, .05, 1.3),), .16), ((), .24):      # auch wenn das andere nicht zu sehen ist, bleibt es glaubhaft
            k, s = ki.Ki(9300, random.Random(2), {'kv': .154}), .40; k.gesehen_als, k.kamera = True, True
            if not dahinter:
                k.bekannt, k.probe, k.kennt = None, None, 9.0           # der gespeicherte Wert ist schon geprüft
            for i in range(1500):
                s = (s + 1.3 * .02 / l.laenge) % 1; k.schritt(i * .02, True, auge.Blick(s, False, False, 1.3 / l.laenge, .05, False, l, s, i * .02, None, dahinter))
            self.assertLess(k.kv, hoechstens); self.assertGreater(k.kv, .09)

    def test_ein_bekanntes_auto_wird_nicht_schwaecher_weil_es_steht(self):
        """Simulation 1343: Nach jedem Abflug kannte die KI Dunkelblau „noch nicht“, hielt es für 20 % schwächer (.33 → .17), gab mehr Gas, und es flog wieder ab."""
        l = plan.Lage(DATEN, KAMERA)
        for vertraut in (True, False):
            k = ki.Ki(6000, random.Random(2), {'kv': .33}) if vertraut else ki.Ki(6000, random.Random(2)); k.gesehen_als, k.bekannt, k.kennt, k.kamera = True, None, 1.0, True
            k.kv = .33
            for i in range(900):                                        # 18 s: steht auf freier Strecke und rührt sich trotz Gas nicht
                k.schritt(i * .02, True, auge.Blick(.6, True, False, 0.0, .05, False, l, .6, i * .02))
            if vertraut:
                self.assertAlmostEqual(k.kv, .33)
            else:                                                       # ein unbekanntes darf sie weiter so kennenlernen
                self.assertLess(k.kv, .30)

    def test_haelt_nie_auf_einer_weiche(self):
        """Am 25.12.2026 blieben dort dreimal Autos ohne Strom liegen."""
        l = plan.Lage(DATEN, KAMERA)
        auf = lambda s: any(ki.WEICHE[0] < ((s - w + .5) % 1 - .5) * l.laenge < ki.WEICHE[1] for w in l.weichen)
        for hindernis in (.34, .36, .39, .42):                                  # steht auf der Weiche oder dicht dahinter, daneben ist auch besetzt
            self.fahre([(hindernis, 0.0, .05), (hindernis, 0.0, -.05)], s=.2, sekunden=14)
            self.assertFalse(auf(self.s), (hindernis, self.s))
        for wann in np.arange(.5, 4.5, .25):                                    # der Mensch tippt irgendwann auf „Anhalten“
            k, v, _, _ = self.fahre([], s=.03, sekunden=8, halt=wann)
            self.assertEqual((k.zustand, round(v, 1)), (ki.HALT, 0))
            self.assertFalse(auf(self.s), (wann, self.s))

    def test_nimmt_auf_der_weiche_nie_das_gas_weg(self):
        """27.12.2026, 17:52: Weiß fuhr 16 cm hinter dem Anfang der zweiten Weiche mit gut 1 m/s, als alle halten sollten. Der Schutz glaubte, es rolle noch
        40 cm weit und käme darüber hinaus. Es blieb nach 12 cm ohne Strom liegen. Rot bremste dort aus 1,7 m/s für die Kurve dahinter."""
        l = plan.Lage(DATEN, KAMERA)
        k, w = ki.Ki(8000), l.weichen[1]
        for cm, tempo, schutz in ((-100, 1.1, False), (-70, 1.1, True), (0, 1.1, True), (16, 1.06, True), (30, 1.0, True), (45, 1.4, True), (30, .2, True), (75, 1.0, False), (30, 0.0, False)):
            s = w + cm / 100 / l.laenge
            k.blick, k.profil, k.ort, k.tempo = auge.Blick(s, tempo < .1, False, tempo / l.laenge, -.05, False, l, s, 0.0), object(), s, tempo
            self.assertEqual(k._halt_auf_weiche(), schutz, (cm, tempo))
            k.profil = None                                             # an der Zähllinie plant sie es gerade neu
            self.assertEqual(k._halt_auf_weiche(), schutz, (cm, tempo))
        for kv, ziel in ((.40, 8000), (.40, 5500), (.26, 6000), (.14, 8000)):
            k, s, v, t, leitung, stufe, schlecht, schnell = ki.Ki(ziel, random.Random(3)), .1, 1.0, 0.0, collections.deque(), 0, [], []
            k.kennt, k.kv, k.kamera = 9.0, kv, True
            while t < 40:
                while leitung and leitung[0][0] <= t: stufe = leitung.popleft()[1]
                v = max(0.0, v + .02 / (.22 if stufe else .2) * (kv * stufe - v)); s = (s + v * .02 / l.laenge) % 1
                gas, _ = k.schritt(t, True, auge.Blick(s, v < .02, False, v / l.laenge, .05, False, l, s, t))
                leitung.append((t + .14, gas // 8))
                da = min((s - x) % 1 * l.laenge for x in l.weichen)
                if t > 5 and da < .5:
                    schlecht += [(round(t, 1), round(da, 2))] if not stufe else []
                    schnell.append(v)
                t += .02
            self.assertEqual(schlecht, [], (kv, ziel))
            self.assertGreater(min(schnell), .95, (kv, ziel))
            self.assertLess(max(schnell), 1.6, (kv, ziel))

    def test_folgt_niemandem_dicht_auf_die_weiche(self):
        """Simulation 27.12.2026, Fall 900: Hellblau verlor auf der zweiten Weiche den Strom, Rot war 60 cm dahinter und konnte nicht mehr halten."""
        l = plan.Lage(DATEN, KAMERA)
        for liegt in (.18, .28, .40):                                   # so weit hinter dem Anfang bleibt das vordere liegen
            for luecke in (.6, .8, 1.0, 1.3):
                k, w = ki.Ki(8000, random.Random(4)), l.weichen[1]
                k.kennt, k.probe, k.wechsel, k.kamera = 9.0, None, None, True
                s, v, vorn, vv, t, leitung, stufe, naechstes, sicht = w - 1.6 / l.laenge, 1.1, w - (1.6 - luecke) / l.laenge, 1.1, 0.0, collections.deque(), 4, 9.0, collections.deque()
                while t < 6:
                    while leitung and leitung[0][0] <= t: stufe = leitung.popleft()[1]
                    v += .02 / (.22 if stufe else .2) * (.30 * stufe - v)
                    vv = 0.0 if ((vorn - w + .5) % 1 - .5) * l.laenge > liegt else vv      # bleibt plötzlich stehen
                    s, vorn = (s + v * .02 / l.laenge) % 1, (vorn + vv * .02 / l.laenge) % 1
                    naechstes = min(naechstes, (vorn - s) % 1 * l.laenge)
                    sicht.append((s, v, vorn, vv))
                    a, b, c, d = sicht[0] if len(sicht) < 8 else sicht.popleft()      # die Kamera hinkt 0,14 s hinterher
                    gas, _ = k.schritt(t, True, auge.Blick(a, b < .02, False, b / l.laenge, .05, False, l, a, t, ((c - a) % 1 * l.laenge, d), (((c - a) % 1 * l.laenge, .05, d),)))
                    leitung.append((t + .14, gas // 8))
                    t += .02
                self.assertGreater(naechstes, .14, (liegt, luecke))

    def test_staut_beim_warten_kein_gas_auf(self):
        """Simulation 27.12.2026, Fall 903: Hellblau wartete vor der besetzten Weiche, bekam dabei immer mehr Gas, schoss bei freier Bahn heraus und flog ab."""
        l = plan.Lage(DATEN, KAMERA)
        k, w = ki.Ki(8000, random.Random(4)), l.weichen[1]
        k.kennt, k.probe, k.wechsel, k.kv, k.kamera = 9.0, None, None, .14, True
        s, gase = w - .50 / l.laenge, []
        for i in range(600):                                            # auf der anderen Spur liegt eins ohne Strom
            gas, _ = k.schritt(i * .02, True, auge.Blick(s, True, False, 0.0, .05, False, l, s, i * .02, None, ((.8, -.05, 0.0),)))
            gase.append(gas // 8)
        self.assertEqual((k.hilfe, k.zustand), (0, ki.FAEHRT))
        self.assertLess(max(gase[100:]), 4)

    def test_faehrt_mit_schwung_ueber_weichen(self):
        self.fahre([], s=.03, sekunden=5)
        l = plan.Lage(DATEN, KAMERA)
        v = [v for s, v in self.weg if any(0 < ((s - w + .5) % 1 - .5) * l.laenge < .45 for w in l.weichen)]
        self.assertGreater(min(v), .75)

    def test_ueberholt_an_der_weiche_nur_wenn_frei_ist(self):
        langsam = (.13, .4, .05)
        self.assertTrue(self.fahre([langsam], s=.03, sekunden=4)[3])
        self.assertFalse(self.fahre([langsam, (.06, .4, -.05)], s=.03, sekunden=2.6)[3])
        self.assertFalse(self.fahre([], s=.03, sekunden=4)[3])


class Aufstellen(unittest.TestCase):
    """Mehrere Autos fahren an die Startlinie. autos: {Platz: [Ort, Spur, m/s je Stufe]}, steht: [(Ort, Spur)] fremde Autos."""

    def test_anhalten_bleibt_angehalten(self):
        """27.12.2026: Nach „Alle anhalten“ war die Bahn kurz aus, danach fuhren die Autos von selbst wieder los."""
        self.halt_um = 4.0
        self.fahre({2: (.4, 1, .4), 5: (.2, -1, .26)}, sekunden=20)
        self.assertLess(self.zuletzt_gas, 5.5)

    def test_kurze_bildluecke_nimmt_auf_der_weiche_kein_gas_weg(self):
        """Simulation 27.12.2026, Fall 906: Das Bild stockte eine halbe Sekunde, und Dunkel blieb beim Aufstellen auf der Weiche liegen."""
        import types
        import plaetze
        l, uhr, sieht = plan.Lage(DATEN, KAMERA), [0.0], [True]

        class Auge:
            fuehrung = None

            def sieht(_, t): return sieht[0]
            def blick(_, nr, t): return auge.Blick(ort, False, False, 1 / l.laenge, .05, False, l, ort, t, None, ()) if sieht[0] else None
            def karte(_, t): return {'plan': True, 'laenge': l.laenge, 'weichen': l.weichen, 'fremd': [], 'autos': []}
            def __getattr__(_, name): return lambda *a, **k: None
        for cm, weiter in ((10, True), (120, False)):
            p = plaetze.Plaetze(threading.Condition(), lambda: None, lambda *x: None, lambda *x: None, types.SimpleNamespace(anstoss=threading.Event()), lambda: uhr[0])
            ort, sieht[0] = l.weichen[1] + cm / 100 / l.laenge, True
            p.auge, p.funk, p.strom, p._stelle_auf, p.wissen['bahn'] = Auge(), 'bereit', True, lambda t: None, [2]
            p.p[2].art, p.p[2].ki = 'ki', ki.Ki(8000, random.Random(3))
            p.p[2].ki.kennt = 9.0
            p.aufstellung = {'dran': {2}, 'vor': {}, 'fertig': False, 'dann': 'warte'}
            p.p[2].ki.stelle_auf(.98, 1)
            gas = []
            for i in range(100):
                uhr[0] = i * .02
                p.bahn_zeit, sieht[0] = uhr[0], i < 50
                gas.append(p.befehle(uhr[0])[2][0])
            self.assertGreater(min(gas[40:50]), 0)
            self.assertEqual(min(gas[52:70]) > 0, weiter, cm)
            self.assertEqual(max(gas[80:]), 0)                          # länger fährt sie nicht blind

    def test_ohne_kamera_faehrt_keins_an_den_start(self):
        self.kamera_bis = 4.0
        self.fahre({2: (.4, 1, .4), 5: (.2, -1, .26)}, sekunden=20)
        self.assertLess(self.zuletzt_gas, 4.5)

    def fahre(self, autos, steht=(), sekunden=40, dann='warte', handy=(), ampel=None, tank={}, im_ziel=()):
        import types
        import plaetze
        l, self.t = plan.Lage(DATEN, KAMERA), 0.0
        L, a = l.laenge, {nr: dict(s=s, spur=spur, kv=kv, v=0.0, stufe=0, leitung=collections.deque()) for nr, (s, spur, kv) in autos.items()}
        fremd = [{'s': s, 'quer': .05 * spur, 'v': 0.0} for s, spur in steht]

        class Auge:
            def karte(_, t):
                return {'plan': True, 'laenge': L, 'weichen': l.weichen, 'fremd': fremd,
                        'autos': [{'nr': nr, 's': x['s'], 'quer': .05 * x['spur'], 'v': x['v'], 'art': 'steht' if x['v'] < .02 else 'sieht'} for nr, x in a.items()]}

            def blick(_, nr, t):
                x = a[nr]
                k = [((y['s'] - x['s']) % 1 * L, .05 * y['spur'], y['v']) for n, y in a.items() if n != nr] + [((f['s'] - x['s']) % 1 * L, f['quer'], 0.0) for f in fremd]
                vorn = min(((w, v) for w, q, v in k if q * x['spur'] > 0), default=None)
                return auge.Blick(x['s'], x['v'] < .02, False, x['v'] / L, .05 * x['spur'], False, l, x['s'], t, vorn, k)

            def erkenne(*_):
                pass

            def farbe(*_):
                pass

            def sieht(_, t):
                return t < getattr(self, 'kamera_bis', 9e9)

            gas = merke = in_der_box = zweifle = im_pulk = setze_autos = pruefe_namen = farbe
        p = plaetze.Plaetze(threading.Condition(), lambda: None, lambda *x: None, lambda *x: None, types.SimpleNamespace(anstoss=threading.Event()), lambda: self.t)
        p.auge, p.funk = Auge(), 'bereit'
        p.eingemessen = True
        for nr in a:
            p.p[nr].art, p.p[nr].hoechst = ('handy', 'voll') if nr in handy else ('ki', 'sanft')
            if nr not in handy:
                p.p[nr].ki = ki.Ki(8000, random.Random(nr), {'kv': a[nr]['kv']})
                p.p[nr].ki.kennt, p.p[nr].ki.tank = 9.0, tank.get(nr)
        if getattr(self, 'alle_dabei', False):
            p.wissen['bahn'] = sorted(a)
        self.zugleich = 0
        p.bahn(True)
        if ampel:
            p.bahn(False, strom=True)
        p.aufstellen(dann)
        self.naechste, self.fertig = 9.0, None
        while self.t < sekunden:
            p.funk = 'bereit' if self.t >= getattr(self, 'funk_ab', 0) else 'verbindet'
            p.bahn(not im_ziel and (ampel is None or self.t > ampel), im_ziel, strom=ampel is None or self.t < ampel - 2 or self.t > ampel)
            if self.t >= getattr(self, 'halt_um', 9e9):
                self.halt_um = 9e9
                p.befehl('regler_halt', {})
            if getattr(self, 'springt', None) and self.fertig and self.t > self.fertig + 2:      # die Kamera glaubt plötzlich, ein Auto sei woanders
                nr, s = self.springt
                a[nr]['s'], self.springt, self.gesprungen = s, None, self.t
            for nr, (gas, taste) in p.befehle(self.t).items():
                self.zuletzt_gas = self.t if gas else getattr(self, 'zuletzt_gas', 0)
                a[nr]['leitung'].append((self.t + .2, gas // 8, taste))
            for x in a.values():
                taste = False
                while x['leitung'] and x['leitung'][0][0] <= self.t:
                    _, x['stufe'], taste = x['leitung'].popleft()
                last = l.last[int(x['s'] * len(l.last)) % len(l.last)]
                wunsch = max(0.0, x['kv'] * x['stufe'] - .05 - last) if x['stufe'] else 0.0
                x['v'] += .02 / (.22 if x['stufe'] else .2) * (wunsch - x['v'])
                x['v'] *= x['v'] > .012
                neu = (x['s'] + x['v'] * .02 / L) % 1
                if taste and any((w - x['s']) % 1 < (neu - x['s']) % 1 for w in l.weichen):
                    x['spur'] = -x['spur']
                x['s'] = neu
            self.zugleich = max(self.zugleich, sum(x['v'] > .1 for x in a.values()))
            orte = [(x['s'], x['spur']) for x in a.values()] + list(steht)
            self.naechste = min([self.naechste] + [min((q - r) % 1, (r - q) % 1) * L for i, (q, sp) in enumerate(orte) for r, sq in orte[:i] if sp == sq])
            if p.aufstellung and p.aufstellung['fertig'] and self.fertig is None:
                self.fertig = self.t
            self.t += .02
        self.p, self.a = p, a
        return {nr: (x['spur'], round((-x['s']) % 1 * L, 2)) for nr, x in a.items()}

    def pruefe(self, wo, erwartet):
        self.assertIsNotNone(self.fertig)
        for nr, (spur, m) in erwartet.items():
            self.assertEqual(wo[nr][0], spur, wo)
            self.assertAlmostEqual(wo[nr][1], m, delta=.10, msg=str(wo))
        self.assertGreater(self.naechste, .2)

    def test_an_die_linie(self):
        """Immer zwei nebeneinander. In der Boxeneinfahrt steht innen niemand: Dort blieb Auto 2 am 26.12.2026 stromlos liegen."""
        for s2, s5 in ((.45, .68), (.05, .6), (.9, .2)):
            wo = self.fahre({2: (s2, -1, .46), 5: (s5, 1, .28)})
            self.pruefe(wo, {2: (-1, .13), 5: (1, .13)})

    def nebeneinander(self, wo, reihen):
        self.assertIsNotNone(self.fertig)
        self.assertEqual(sorted(spur for spur, _ in wo.values()), sorted([1, -1] * len(reihen)), wo)
        for m, (spur, weg) in zip(sorted(reihen * 2), sorted(wo.values(), key=lambda x: x[1])):
            self.assertAlmostEqual(weg, m, delta=.12, msg=str(wo))
        self.assertGreater(self.naechste, .17)                                  # manche stehen von Anfang an so dicht

    def test_vier_autos_stehen_in_zwei_reihen(self):
        """Wer ungünstig steht, dreht erst eine Einführungsrunde. Zuletzt so gestanden am 26.12.2026: zwei hintereinander kurz vor der Linie."""
        kv = {1: .30, 2: .40, 5: .26, 6: .2}
        for orte in ({1: (.13, 1), 2: (.979, -1), 5: (.0, -1), 6: (.825, 1)}, {1: (.4, -1), 2: (.5, -1), 5: (.6, -1), 6: (.7, -1)},
                     {1: (.92, 1), 2: (.087, -1), 5: (.063, -1), 6: (.995, 1)}, {1: (.985, 1), 2: (.985, -1), 5: (.887, 1), 6: (.887, -1)}):
            wo = self.fahre({nr: (s, spur, kv[nr]) for nr, (s, spur) in orte.items()}, sekunden=75)
            self.nebeneinander(wo, [.13, 1.0])

    def test_eins_nach_dem_anderen(self):
        """Wunsch vom 27.12.2026 nach dem Unfall: Der Weg steht vorher fest, und es fährt immer nur eins. Zuerst die Lage kurz vor dem Unfall."""
        self.alle_dabei, kv = True, {1: .30, 2: .40, 5: .26, 6: .2}
        for orte in ({1: (.015, -1), 2: (.024, 1), 5: (.904, -1), 6: (.399, 1)}, {1: (.884, -1), 2: (.987, -1), 5: (.020, 1), 6: (.939, -1)},
                     {1: (.936, 1), 2: (.178, -1), 5: (.966, -1), 6: (.904, -1)}):
            wo = self.fahre({nr: (s, spur, kv[nr]) for nr, (s, spur) in orte.items()}, sekunden=95)
            self.nebeneinander(wo, [.22, 1.0])
            self.assertEqual(self.zugleich, 1, orte)

    def test_wer_steht_bleibt_stehen(self):
        """27.12.2026, 13:03: Alle standen am Start. Minuten später hielt die Kamera Dunkel für verrutscht, das Aufstellen begann von vorn, Dunkel fuhr in Hellblau."""
        self.alle_dabei, self.springt = True, (1, .34)
        self.fahre({1: (.6, -1, .30), 2: (.7, 1, .40), 5: (.5, -1, .26), 6: (.4, 1, .2)}, sekunden=110)
        self.assertIsNotNone(self.fertig)
        self.assertGreater(self.t, self.gesprungen + 15)
        self.assertLess(self.zuletzt_gas, self.gesprungen)

    def test_beide_auf_derselben_spur(self):
        wo = self.fahre({2: (.45, -1, .46), 5: (.68, -1, .28)})                 # hinter der letzten Weiche: Eins dreht noch eine Runde
        self.nebeneinander(wo, [.13])
        wo = self.fahre({2: (.08, 1, .46), 5: (.68, -1, .28)})
        self.nebeneinander(wo, [.13])

    def test_hinter_das_auto_des_menschen(self):
        wo = self.fahre({2: (.45, -1, .46), 5: (.68, 1, .28)}, steht=[((-.12 / 8.85) % 1, -1)])
        self.pruefe(wo, {5: (1, .13), 2: (-1, 1.0)})
        wo = self.fahre({2: (.45, -1, .46)}, steht=[((-.4 / 8.85) % 1, -1)])    # steht nicht ganz vorn: trotzdem dahinter
        self.pruefe(wo, {2: (-1, 1.0)})
        wo = self.fahre({2: (.45, 1, .46), 5: (.68, 1, .28)}, steht=[((-.12 / 8.85) % 1, 1)])      # nie in der Boxeneinfahrt stehen
        self.pruefe(wo, {5: (1, 1.0), 2: (1, 1.35)})

    def test_will_tanken_und_kommt_nicht_vorbei(self):
        """Am 26.12.2026 stand Auto 2 am Start, und Auto 5 mit leerem Tank wartete dahinter ewig auf den Weg zur Box."""
        self.fahre({2: (.6, -1, .46), 5: (.5, 1, .28)}, steht=[((-.12 / 8.85) % 1, 1)], sekunden=40, tank={2: 9, 5: 2})
        self.assertIsNotNone(self.fertig)
        self.assertTrue(self.p.p[5].ki.box == 'hin' and self.p.p[5].ki.aufgestellt)

    def test_dicht_hintereinander_und_der_funk_braucht_lange(self):
        """Am 26.12.2026 galt Auto 2 schon 2 m vor der Linie als aufgestellt, weil Auto 5 direkt davor noch auf den Funk wartete."""
        self.funk_ab = 9
        wo = self.fahre({2: (.775, -1, .46), 5: (.795, -1, .28)})
        self.nebeneinander(wo, [.13])

    def test_nach_dem_rennen_wieder_an_den_start(self):
        """Am 26.12.2026 rührten sich die Autos nach dem Zieleinlauf nicht mehr, weil Autos im Ziel gesperrt sind."""
        self.pruefe(self.fahre({2: (.07, -1, .46), 5: (.04, -1, .28)}, im_ziel=(2, 5)), {2: (-1, .13), 5: (1, .13)})
        self.assertGreater(self.p.p[5].ki.kv, .23)                              # hält sein Auto nicht für ein anderes, nur weil es noch beschleunigt

    def test_wartet_auf_die_ampel_und_faehrt_dann_los(self):
        wo = self.fahre({2: (.6, -1, .46), 5: (.68, 1, .28)}, dann='ampel', ampel=24, sekunden=23.9)
        self.pruefe(wo, {2: (-1, .13), 5: (1, .13)})
        self.fahre({2: (.6, -1, .46), 5: (.68, 1, .28)}, dann='ampel', ampel=24, sekunden=26)
        self.assertIsNone(self.p.aufstellung)
        self.assertTrue(all(x['v'] > .3 for x in self.a.values()))

    def test_training_ohne_mensch_faehrt_von_selbst_los(self):
        self.fahre({2: (.6, -1, .46)}, dann='los', sekunden=30)
        self.assertIsNone(self.p.aufstellung)

    def test_training_wartet_auf_den_menschen(self):
        self.fahre({2: (.6, -1, .46)}, steht=[((-.12 / 8.85) % 1, 1)], dann='los', sekunden=30)
        self.assertTrue(self.p.aufstellung['fertig'])

    def test_kurz_hinter_der_linie_in_der_box_ist_nicht_am_start(self):
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(8000)
        k.stelle_auf(.984, 1)
        blick = lambda s, quer: auge.Blick(s, True, False, 0.0, quer, False, l, s, 0.0)
        self.assertGreater(k._rest(.014, blick(.014, .15)), 8)
        self.assertLess(k._rest(.996, blick(.996, .05)), 0)             # ein paar Zentimeter zu weit gerollt
        self.assertGreater(k._rest(.014, blick(.014, .05)), 8)          # über die Linie: Da zählte schon eine Runde (27.12.2026)

    def test_auto_vom_handy_wird_auch_geholt(self):
        wo = self.fahre({2: (.6, -1, .46), 3: (.7, 1, .4)}, handy=(3,))
        self.pruefe(wo, {2: (-1, .13), 3: (1, .13)})


class GelbeFlagge(unittest.TestCase):
    """Simulation 27.12.2026: Ein Auto war im Rennen nicht mehr zu sehen und blieb stehen, das nächste fuhr auf."""

    def aufbau(self, meter=lambda: 0.0):
        """Zwei KI-Autos im Rennen. weg: wer nicht zu sehen ist; getippt: wen sie antippen wollte"""
        import types
        import plaetze
        l, uhr, weg, gesagt, getippt = plan.Lage(DATEN, KAMERA), [0.0], set(), [], []

        class Auge:
            def sieht(_, t): return True
            def verdeckte_meter(_): return meter()

            def blick(_, nr, t):
                return None if nr in weg else auge.Blick(.2 * nr % 1, False, False, 1 / l.laenge, .05, False, l, .2 * nr % 1, t, None, [])
        p = plaetze.Plaetze(threading.Condition(), lambda: None, lambda *x: gesagt.append(x[1]), lambda *x: None, types.SimpleNamespace(anstoss=threading.Event()), lambda: uhr[0])
        p.auge, p.los, p.wissen['bahn'], p.erkennen = Auge(), True, [1, 2], getippt.append
        for nr in (1, 2):
            p.p[nr].art, p.p[nr].ki = 'ki', ki.Ki(8000, random.Random(nr))
            p.p[nr].ki.gesehen = 0.0
        return p, weg, gesagt, getippt, lambda t: set(p._gelbe_flagge(t, True))

    def test_alle_halten_bis_es_wiedergefunden_ist(self):
        p, weg, gesagt, getippt, frage = self.aufbau()
        self.assertEqual(frage(1.0), set())
        weg.add(2)
        p.p[2].ki.gesehen = 1.0
        self.assertEqual(frage(1.5), set())                             # ein kurzer Aussetzer, etwa hinter dem Tannenzweig
        self.assertEqual(frage(2.1), {1, 2})
        self.assertEqual((frage(5.0), getippt), ({1, 2}, []))
        self.assertEqual((frage(5.2), getippt), ({1, 2}, [[2]]))        # alle stehen: Es wird angetippt, daran erkennt sie es
        self.assertEqual((frage(11.3), getippt), ({1, 2}, [[2], [2]]))
        self.assertEqual((frage(17.4), getippt, len(gesagt)), ({1, 2}, [[2], [2]], 1))      # jetzt muss jemand helfen
        self.assertIn('Auto 2 sehe ich nicht mehr', gesagt[0])
        self.assertEqual((frage(200.0), len(gesagt)), ({1, 2}, 1))      # und so lange wartet sie, statt blind weiterzufahren
        weg.clear()
        self.assertEqual(frage(201.0), set())

    def test_im_ziel_rollt_es_aus_und_macht_die_linie_frei(self):
        """Simulation 27.12.2026, Fall 912: Die ersten beiden hielten im Ziel direkt hinter der Linie, die anderen warteten für immer davor.
        Fall 913: Auf der Innenspur liegt dahinter die Boxenausfahrt, dort hatte nur eins Platz."""
        p, _, _, _, _ = self.aufbau()
        l = plan.Lage(DATEN, KAMERA)
        ort, uhr = [0.0], p.uhr
        p.auge.blick = lambda nr, t: auge.Blick(ort[0], False, False, 1 / l.laenge, .05, False, l, ort[0], t, None, ()) if nr == 1 else auge.Blick(.6, False, False, .1, .05, False, l, .6, t, None, ())
        for name in ('erkenne', 'farbe', 'setze_autos', 'gas', 'im_pulk', 'zweifle', 'merke', 'karte'):
            setattr(p.auge, name, lambda *a, **k: None)
        p.karte, p.funk, p.fertig = lambda: {}, 'bereit', frozenset({1})
        for meter, faehrt in ((-.1, True), (.1, True), (.7, True), (3.0, True), (5.0, True), (5.7, False), (8.0, False)):
            p.p[1].ki, ort[0] = ki.Ki(8000, random.Random(1)), meter / l.laenge % 1
            p.p[1].ki.kennt = 9.0
            gas = []
            for i in range(60):
                p.bahn_zeit = i * .02
                gas.append(p.befehle(i * .02)[1][0])
            self.assertEqual(max(gas) > 0, faehrt, meter)

    def test_auch_ein_abgeflogenes_haelt_alle_an(self):
        """27.12.2026, 17:52: Hellblau stand unerkannt hinter der zweiten Weiche. Als es für abgeflogen galt, endete der Halt, und Rot fuhr auf."""
        p, weg, _, _, frage = self.aufbau()
        weg.add(2)
        p.p[2].ki.zustand, p.p[2].ki.verschwunden, p.p[2].ki.gesehen = ki.STEHT, True, 1.0
        self.assertEqual(frage(2.0), {1})
        self.assertEqual(frage(60.0), {1})
        p.fertig = frozenset({2})                                       # im Ziel wartet niemand mehr auf es
        self.assertEqual(frage(60.1), set())
        p.fertig = frozenset()
        self.assertEqual(frage(63.0), {1})
        weg.clear()                                                     # steht wieder sichtbar da: Die anderen wissen, wo
        self.assertEqual(frage(64.0), set())

    def test_ein_fuss_neben_der_bahn_haelt_niemanden_an(self):
        """27.12.2026, 17:52: Ein Fuß am Bildrand verdeckte 0,4 s lang bis zu 1 m, wer hineingriff, 6 bis 14 m."""
        meter = [0.0]
        p, _, gesagt, _, frage = self.aufbau(lambda: meter[0])
        self.assertEqual(frage(1.0), set())
        for i, meter[0] in enumerate((.3, .5, 1.0, 1.0, .5, .3, .1)):
            self.assertEqual(frage(1.1 + i * .08), set())
        meter[0] = 0.0
        self.assertEqual(frage(4.0), set())
        meter[0] = 6.0
        self.assertEqual(frage(5.0), set())                             # ein einzelnes falsches Bild
        self.assertEqual(frage(5.3), {1, 2})
        meter[0] = 0.0
        self.assertEqual(frage(6.0), set())
        meter[0] = .8                                                   # eine Hand, die bleibt
        self.assertEqual(frage(10.0), set())
        self.assertEqual(frage(11.1), {1, 2})

    def test_alle_halten_solange_jemand_im_bild_steht(self):
        import types
        import plaetze
        l, uhr, beine, gesagt = plan.Lage(DATEN, KAMERA), [0.0], [False], []

        class Auge:
            def sieht(_, t): return True
            def jemand_davor(_): return beine[0]
            def blick(_, nr, t): return auge.Blick(.2 * nr % 1, False, False, 1 / l.laenge, .05, False, l, .2 * nr % 1, t, None, [])
        p = plaetze.Plaetze(threading.Condition(), lambda: None, lambda *x: gesagt.append(x[1]), lambda *x: None, types.SimpleNamespace(anstoss=threading.Event()), lambda: uhr[0])
        p.auge, p.los, p.wissen['bahn'] = Auge(), True, [1, 2]
        for nr in (1, 2):
            p.p[nr].art, p.p[nr].ki = 'ki', ki.Ki(8000, random.Random(nr))
            p.p[nr].ki.gesehen = 0.0
        frage = lambda t: set(p._gelbe_flagge(t, True))
        self.assertEqual(frage(1.0), set())
        beine[0] = True
        self.assertEqual(frage(1.1), set())                             # ein einzelnes falsches Bild hält niemanden auf
        self.assertEqual(frage(1.5), {1, 2})
        self.assertEqual(frage(40.0), {1, 2})                           # so lange es eben dauert
        beine[0] = False
        self.assertEqual(frage(40.2), {1, 2})
        self.assertEqual(frage(40.7), set())
        self.assertEqual(len(gesagt), 1)


class Kontakt(unittest.TestCase):
    def test_kontaktaussetzer_machen_das_auto_nicht_schwaecher(self):
        """Simulation 28.12.2026, Rennen 89: Nach jedem Hänger hielt die KI Hellblau für schwächer, gab immer mehr Gas, und es flog in der Kurve ab."""
        l, k, kv = plan.Lage(DATEN, KAMERA), ki.Ki(8000, random.Random(3)), .14
        k.kennt, k.kv, k.gesehen_als = 9.0, kv, True; s, v, t, stufe, leitung, bis, runde, bilder, sieht = .3, 0.0, 0.0, 0, collections.deque(), 0.0, 0, collections.deque([(0.0, .3)]), 0.0
        while t < 150:
            while leitung and leitung[0][0] <= t:
                stufe = leitung.popleft()[1]
            nah = any(0 < ((s - w + .5) % 1 - .5) * l.laenge < .25 for w in l.weichen)      # an beiden Weichen reißt jede Runde kurz der Kontakt ab, das Auto wird langsamer und fährt weiter
            if nah and bis < t - 1:
                bis = t + .3
            v = max(0.0, v + .02 / (.10 if t < bis else .22) * ((0.0 if t < bis else kv * stufe) - v)); neu = (s + v * .02 / l.laenge) % 1
            if neu < s - .5:
                k.linie(t, round(t * 1000)); runde += 1
            s, i = neu, int(neu * len(l.s))
            if t >= bilder[-1][0] + .04:                                # Bilder kommen 0,1 s später an, und das gemessene Tempo hinkt noch etwas mehr
                bilder.append((t, s))
            while len(bilder) > 1 and bilder[1][0] <= t - .1:
                bilder.popleft()
            sieht += .02 / .15 * (v - sieht)
            gas, _ = k.schritt(t, True, auge.Blick((bilder[0][1] + sieht * (t - bilder[0][0]) / l.laenge) % 1, v < .02 and t > 3, False, sieht / l.laenge, .05, False, l, bilder[0][1], bilder[0][0], None, ()))
            if k.zustand == ki.STEHT and t > bis:
                k.weiter()
            leitung.append((t + .1, gas // 8)); t += .02
        self.assertGreater(runde, 6); self.assertGreater(k.kv, .93 * kv)


class Schnell(unittest.TestCase):
    """5,5 s je Runde: In den Kurven fehlen nur 10 % bis zum Abflug. Auto nach einfachem Modell mit der Steigung der Brücke, Bilder 0,1 s alt."""
    def fahre(self, haengt_ab=None, sekunden=50):
        """haengt_ab: Ab diesem Ort bleibt der gemeldete Ort jede zweite Runde 0,57 s lang zurück. Liefert [(Ort, Querbeschleunigung, geplante, kurz nach so einem Fehler)]"""
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(5500, random.Random(2)); L, n = l.laenge, len(l.s)
        k.kennt, k.kv, k.anspruch, k.haftung, k.gesehen_als = 9.0, .35, 5.5, 8.6, True
        s, v, t, stufe, runde, bis, s0, letzter = .97, 0.0, 0.0, 0, 0, -9.0, 0.0, -9.0
        leitung, bilder, erg = collections.deque(), collections.deque([(-.1, .97, 0.0)]), []
        while t < sekunden:
            while leitung and leitung[0][0] <= t:
                stufe = leitung.popleft()[1]
            v += .02 / (.22 if stufe else .2) * (max(0.0, .35 * stufe - l.steigung(s) * (stufe > 0)) - v); neu = (s + v * .02 / L) % 1
            if neu < s:
                runde += 1; k.linie(t, round(t * 1000))
            s = neu; i = int(s * n)
            if haengt_ab is not None and runde > 3 and runde % 2 and 0 <= (s - haengt_ab) % 1 < .02 and t > bis + 2:
                bis, s0, letzter = t + .57, s, t
            bilder.append((t, (s0 + .45 * ((s - s0 + .5) % 1 - .5)) % 1 if t < bis else s, .45 * v if t < bis else v))
            while len(bilder) > 1 and bilder[1][0] <= t - .1:
                bilder.popleft()
            wann, ort, tempo = bilder[0]
            gas, _ = k.schritt(t, True, auge.Blick(ort, v < .02 and t > 3, False, tempo / L, .05, False, l, ort, wann, None, []))
            leitung.append((t + .1, gas // 8)); t += .02
            if runde > 3 and k.profil:
                erg.append((s, v * v * abs(l.k[i] / (1 - .05 * l.k[i])), k.profil.a, t - letzter < 2))
        return erg

    def runden(self, last, haftung=8.6, kv=.30, anzahl=16, karte=True):
        """Auto mit Verlusten je Streckenteil, wie am 28.12.2026 an der echten Bahn gemessen. karte: kennt die KI sie schon? Liefert (KI, Rundenzeiten, höchste Querbeschleunigung geteilt durch den Plan)"""
        l = plan.Lage(DATEN, KAMERA); L, n = l.laenge, len(l.s); w = {'kv': kv, 'anspruch': 5.0, 'ausgleich': .9, 'haftung': haftung, 'last': list(last) if karte else [max(-.25, min(.25, x)) for x in last]}
        k = ki.Ki(4500, random.Random(3), w); k.kennt, k.gesehen_als, k.kamera, k.bekannt, k.probe = 9.0, True, True, None, None
        s, v, t, stufe, z, leitung, bilder, mehr = .97, 0.0, 0.0, 0, [], collections.deque(), collections.deque([(-.1, .97, 0.0)]), 0.0
        while len(z) <= anzahl and t < 200:
            while leitung and leitung[0][0] <= t:
                stufe = leitung.popleft()[1]
            v += .02 / (.22 if stufe else .2) * ((max(0.0, kv * stufe - np.interp(s * ki.TEILE - .5, np.arange(-1, ki.TEILE + 1), [last[-1], *last, last[0]]) - l.steigung(s)) if stufe else 0.0) - v); neu = (s + v * .02 / L) % 1
            if neu < s:
                z.append(t); k.linie(t, round(t * 1000))
            s = neu; bilder.append((t, s, v))
            while len(bilder) > 1 and bilder[1][0] <= t - .1:
                bilder.popleft()
            wann, ort, tempo = bilder[0]
            gas, _ = k.schritt(t, True, auge.Blick(ort, v < .02 and t > 3, False, tempo / L, .05, False, l, ort, wann, None, []))
            leitung.append((t + .1, gas // 8)); t += .02
            if len(z) > 3 and k.profil:
                i = int(s * n) % n; mehr = max(mehr, v * v * abs(l.k[i] / (1 - .05 * l.k[i])) / k.profil.a)
        return k, [b - a for a, b in zip(z, z[1:])], mehr

    VERLUST = [-.8, -.8, -.4, -.2, -.3, -.3, -.4, -.3, -.1, .3, .2, .1, -.5, 0, .1, .4, .4, .3, .3, .4, .1, .3, .3, .3, -.2, -.2, 0, .1, .2, .2, 0, -.5]

    def test_die_karte_der_verluste_macht_genau(self):
        """Echte Rennen vom 28.12.2026: Rot kam hinten auf der Bahn .3 m/s langsamer und an der Linie .3 schneller an als geplant, weil die KI höchstens .25 m/s je Stelle ausgleichen durfte"""
        _, _, grob = self.runden(self.VERLUST, karte=False, anzahl=7); _, zeiten, genau = self.runden(self.VERLUST, anzahl=7)
        self.assertGreater(grob, 1.4); self.assertLess(genau, 1 + .6 * (grob - 1)); self.assertLess(max(zeiten[2:]), 6.0)      # gemessen 1,47 und 1,24

    def test_karte_haelt_das_auto_beim_aufstellen_nicht_fest(self):
        """„Schiebt mit 1 m/s“ gilt nur bei flotter Fahrt. Sonst gäbe sie beim langsamen Aufstellen gar kein Gas"""
        k = ki.Ki(5000, random.Random(1), {'kv': .30, 'last': [-1.0] * ki.TEILE}); k.tempo = k.soll_tempo = .4
        self.assertGreater(k._kraft(.5), -.35)
        k.soll_tempo = 1.6
        self.assertLess(k._kraft(.5), -.9)

    def test_findet_selbst_wie_schnell_es_geht(self):
        k, zeiten, _ = self.runden(self.VERLUST, haftung=9.0, anzahl=24)
        self.assertGreater(k.haftung, 9.9); self.assertLess(np.mean(zeiten[-4:]), np.mean(zeiten[2:6]) - .1)
        k.blick = auge.Blick(.5, False, True, 0.0, .05, False, k.profil.lage, .5, 0.0); vorher = k.profil.a; k._merke_abflug(); oben = k.haft_deckel
        self.assertLess(k.haftung, .93 * vorher); self.assertLess(oben, .96 * vorher)      # nach einem Abflug bleibt sie darunter

    def test_achtet_auf_die_gemessene_belastung(self):
        """Nach dem Plan allein schaukelte sie sich in der Simulation hoch: acht statt zwei Abflüge in sieben Rennen"""
        k, _, _ = self.runden(self.VERLUST, haftung=10.0, anzahl=3)
        def runde(a):
            k.anspruch = 4.5; k._plane(k.profil.lage if k.profil else plan.Lage(DATEN, KAMERA)); k.genau = [a] * 100; vorher = k.haftung; k._traut_sich_mehr(); return k.haftung / vorher
        k.sauber = 0; self.assertEqual([round(runde(10.0), 3) for _ in range(3)], [1, 1, 1.02])      # Reserve: nach drei Runden mehr
        self.assertAlmostEqual(runde(12.5), .97)                        # zu viel: gleich weniger
        self.assertEqual([round(runde(11.2), 3) for _ in range(4)], [1] * 4)      # genau richtig: bleibt
        k.karte = [0.0] * ki.TEILE; self.assertEqual([round(runde(9.0), 3) for _ in range(4)], [1] * 4)      # Bahn nicht vermessen: bleibt

    def test_gibt_erst_hinter_der_kurve_wieder_gas(self):
        """Sie beschleunigte schon am Kurvenausgang und war dort .15 m/s zu schnell (Simulation 28.12.2026: 17 Abflüge in acht Rennen, danach 4)"""
        self.assertLess(max(a / plan_a for _, a, plan_a, _ in self.fahre()), 1.3)      # ohne: 1,40

    def test_bild_haengt_zurueck(self):
        """Echtes Rennen vom 28.12.2026: Neben einem Helfer meldete die Kamera Rot 0,57 s lang zu weit hinten und zu langsam. Sie gab mehr Gas, und Rot flog ab."""
        for ort in (.90, .68):                                          # bei .90 begann es im Rennen; ohne Vorsicht dort 1,68 und 1,51
            nach = [a / plan_a for _, a, plan_a, da in self.fahre(ort, 90) if da]
            self.assertGreater(len(nach), 300)
            self.assertLess(max(nach), 1.25, ort)

    def test_tankt_nicht_mehr_wenn_es_bis_ins_ziel_reicht(self):
        """Rot führte in der letzten Runde, tankte bei Stand 5 und verlor (echtes Rennen vom 28.12.2026)"""
        k = ki.Ki(8000, random.Random(1))
        for runde in range(11):                                         # verbraucht eine Stufe je Runde
            k.betanke(15 - runde, False, 40 - runde); k.linie(8.0 * runde, 8000 * runde)
        self.assertAlmostEqual(k.verbrauch, 1.1)
        for noch, tankt in ((None, True), (8, True), (4, True), (3, False), (1, False)):
            k.betanke(5, False, noch)
            self.assertEqual(k._will_tanken(), tankt, noch)
        k.betanke(0, False, 1)
        self.assertTrue(k._will_tanken())


class Boxenstopp(unittest.TestCase):
    def fahre(self, spur, tank, sekunden=60, trifft=True, leer=1e9, start=None, klebt=0, andere=lambda t: (), kv=.45, zaeh=0.0, hinkt=0.0):
        """leer: Zeit, zu der der Tank noch einmal fast leer ist; klebt: so viele Stufen braucht es, um in der Gasse vor dem Sensor weiterzukommen;
        andere: Zeit -> [(Ort, Querlage, Tempo)]; kv: m/s je Stufe; zaeh: so viele m/s kostet die Boxengasse hinter dem Sensor; hinkt: Sekunden,
        um die das gemessene Tempo nachhinkt"""
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(8000, random.Random(2))
        k.kennt, k.kv, alt = 9.0, kv, collections.deque()
        if start:
            k.stelle_auf(*start)
        s, v, t, box, leitung, stufe, spuren, uhr, in_box = .1, 0.0, 0.0, False, collections.deque(), 0, [], 0.0, False
        ueber = lambda alt, neu, ziel: (ziel - alt) % 1 < (neu - alt) % 1
        while t < sekunden:
            while leitung and leitung[0][0] <= t:
                _, stufe, taste = leitung.popleft()
            v = max(0.0, v + .02 / .22 * (kv * stufe - (zaeh if box and .008 < s < .5 else 0.0) - v))
            if box and .010 < s < .015 and stufe < klebt:
                v = 0.0
            neu = (s + v * .02 / l.laenge) % 1
            if v > .01:
                if any(ueber(s, neu, w) for w in l.weichen) and taste:
                    spur = 1 - spur
                if ueber(s, neu, l.box[0]) and taste and spur == 0 and trifft:
                    box = True
                if ueber(s, neu, l.box[3]):
                    box = False
                if ueber(s, neu, 0) and not box:
                    k.linie(t, round(t * 1000))
            s, i = neu, int(neu * len(l.s))
            in_box = in_box or box and .015 < s < .5                            # bleibt gemeldet, auch wenn das Auto längst weiter ist
            if t > leer:
                tank, leer = 2, sekunden
            if box and .015 < s < .5 and v < .02 and taste:
                uhr += .02
                if uhr > .25 and tank < 15:
                    tank, uhr = tank + 1, 0.0
            k.betanke(tank, in_box)
            quer = l.spuren[2, i] if box else (.05, -.05)[spur]
            alt.append((t, v))
            while len(alt) > 1 and alt[1][0] <= t - hinkt:
                alt.popleft()
            gas, taste_neu = k.schritt(t, True, auge.Blick(s, v < .02 and t > 3, False, alt[0][1] / l.laenge, quer, False, l, s, t, None, [((o - s) % 1 * l.laenge, q, x) for o, q, x in andere(t)]))
            leitung.append((t + .1, gas // 8, taste_neu))
            spuren.append((t, s, v, box, in_box, k.box))
            t += .02
        return k, tank, spuren

    def test_tankt_von_beiden_spuren_aus(self):
        for spur in (0, 1):
            k, tank, spuren = self.fahre(spur, 2)
            self.assertGreaterEqual(tank, ki.TANK_VOLL)
            self.assertEqual((k.box, k.zustand), (None, ki.FAEHRT))
            drin = [x for x in spuren if x[3]]
            self.assertLess(max(x[2] for x in drin if x[5] == 'drin' and x[1] < .5), .8)      # fährt langsam an die Tankstelle
            self.assertGreater(np.mean([x[2] for x in spuren[-200:]]), .6)                    # danach geht es weiter

    def test_zweiter_boxenstopp(self):
        """Die Control Unit meldet noch „in der Box“ vom ersten Mal: Die KI darf deshalb nicht auf der Strecke anhalten."""
        k, tank, spuren = self.fahre(1, 2, 100, leer=55)
        self.assertGreaterEqual(tank, ki.TANK_VOLL)
        self.assertEqual((k.box, k.zustand), (None, ki.FAEHRT))
        steht = [round(x[1], 2) for x in spuren if x[2] < .02 and x[0] > 3]
        self.assertGreater(len(steht), 100)
        self.assertTrue(all(.015 < s < .06 for s in steht), set(steht))
        zustaende = [b[5] for a, b in zip(spuren, spuren[1:]) if a[5] != b[5]]
        self.assertEqual(zustaende, ['drin', 'raus', None, 'hin', 'drin', 'raus', None])

    def test_besetzte_box_laesst_sie_aus(self):
        """Simulation 28.12.2026, Fall 100: In der Gasse stand noch ein Auto ohne Kontakt, das nächste fuhr hinein."""
        k, tank, spuren = self.fahre(0, 4, 70, andere=lambda t: [(.01, .15, 0.0)] if t < 30 else ())
        self.assertFalse(any(x[3] for x in spuren if x[0] < 30))
        self.assertGreaterEqual(tank, ki.TANK_VOLL)                     # danach holt sie es nach

    def test_wechselt_nicht_vor_ein_haengendes_auto(self):
        """Simulation 28.12.2026, Fall 353: Auf dem Weg zur Box wechselte Weiß die Spur, und gleich hinter der Weiche steckte Hellblau. Ein Auto dicht dahinter auf der eigenen Spur stört dagegen nicht (Fall 346)."""
        l = plan.Lage(DATEN, KAMERA); steht = (l.weichen[0] + .3 / l.laenge) % 1
        for hindernis, wechselt in (((steht, .05, 0.0), False), ((steht, -.05, 1.0), True)):
            spuren = []; echt = ki.Ki.schritt

            def schritt(k, t, darf, blick=None):
                k.gesehen_als = True; erg = echt(k, t, darf, blick)
                if blick and blick.quer < 0 and -.6 < ((blick.s - l.weichen[0] + .5) % 1 - .5) * l.laenge < 0: spuren.append(erg[1])
                return erg
            ki.Ki.schritt = schritt
            try: self.fahre(1, 2, 8, andere=lambda t: [hindernis])
            finally: ki.Ki.schritt = echt
            self.assertEqual(any(spuren), wechselt, hindernis)

    def test_laesst_sich_fuer_die_box_zurueckfallen(self):
        """Simulation 28.12.2026, Fall 529: Neben ihr fuhr ständig ein Auto gleich schnell auf der Innenspur, und der Tank wurde leer"""
        L, echt, nachbar = plan.Lage(DATEN, KAMERA).laenge, ki.Ki.schritt, {'s': .1, 't': 0.0, 'v': 0.0}

        def schritt(k, t, darf, blick=None):
            k.gesehen_als = True
            if blick and (nachbar['v'] or blick.tempo * L > .5):         # fährt genau so schnell wie sie. Wird sie von sich aus langsam, fährt er mit 1 m/s weiter
                nachbar['v'] = blick.tempo * L if blick.tempo * L > .8 else 1.0
            return echt(k, t, darf, blick)

        def andere(t):
            nachbar['s'], nachbar['t'] = (nachbar['s'] + nachbar['v'] * (t - nachbar['t']) / L) % 1, t
            return [(nachbar['s'], .05, nachbar['v'])]
        ki.Ki.schritt = schritt
        try: k, tank, spuren = self.fahre(1, 4, 45, andere=andere)
        finally: ki.Ki.schritt = echt
        self.assertGreaterEqual(tank, ki.TANK_VOLL)

    def test_tankt_auf_dem_weg_an_die_startlinie(self):
        for spur in (0, 1):
            k, tank, spuren = self.fahre(spur, 0, start=(.984, (1, -1)[spur]))
            self.assertGreaterEqual(tank, ki.TANK_VOLL)
            self.assertTrue(k.aufgestellt)
            self.assertAlmostEqual(spuren[-1][1], .984, delta=.01)

    def test_voller_tank_und_ohne_tankmodus(self):
        for tank in (15, None):
            _, _, spuren = self.fahre(0, tank, 25)
            self.assertFalse(any(x[3] or x[5] for x in spuren))

    def test_faehrt_mit_schwung_aus_der_box(self):
        """Am 25.12.2026 blieb Auto 5 nach dem Tanken beim Einfädeln ohne Strom liegen."""
        l = plan.Lage(DATEN, KAMERA)
        _, _, spuren = self.fahre(0, 2)
        halt = [x[1] for x in spuren if x[5] == 'drin' and x[2] < .02 and x[1] < .5]
        self.assertLess(max(halt), .034)                                        # knapp hinter dem Sensor, damit Anlauf bleibt
        v = [x[2] for x in spuren if x[3] and x[5] != 'drin' and -.1 < (x[1] - l.box[3]) * l.laenge < .1]
        self.assertGreater(min(v), .65)

    def test_kriecht_nicht_aus_der_box(self):
        """Am 26.12.2026 im Rennen über 40 Runden: Die Gasse bremst stark. Auto 5 (.26 m/s je Stufe) kroch mit .2 m/s in die Ausfahrt und blieb
        dort 13 s ohne Strom liegen. Mit mehr Gas darf ein leichtgängiges Auto trotzdem nicht herausschießen."""
        l = plan.Lage(DATEN, KAMERA)
        for kv, zaeh in ((.26, .8), (.26, .4), (.40, .8), (.40, 0.0), (.45, 0.0)):
            k, tank, spuren = self.fahre(0, 2, kv=kv, zaeh=zaeh, hinkt=.15)
            self.assertGreaterEqual(tank, ki.TANK_VOLL)
            v = [x[2] for x in spuren if x[3] and x[5] == 'raus' and -.1 < (x[1] - l.box[3]) * l.laenge < .1]
            self.assertGreater(min(v), .7, (kv, zaeh))
            v = [x[2] for x in spuren if x[5] == 'raus']
            self.assertLess(max(v), 1.70, (kv, zaeh))                       # schwankt je nach Autowert zwischen 1,63 und 1,66

    def test_schiebt_beim_ausfahren_niemanden(self):
        """Dicht davor steht einer: Beim Warten darf das Gas nicht immer mehr werden."""
        l, k = plan.Lage(DATEN, KAMERA), ki.Ki(8000, random.Random(2))
        k.kennt, k.box = 9.0, 'raus'
        k.betanke(15, True)
        gas = [k.schritt(t, True, auge.Blick(.03, t > 1, False, 0.0, .12, False, l, .03, t, (.24, 0.0), ((.24, .1, 0.0),)))[0] for t in np.arange(0, 5, .02)]
        self.assertEqual((max(gas), k.hilfe), (0, 0))

    def test_klebt_vor_dem_sensor(self):
        """Am 26.12.2026 blieb Auto 5 drei Zentimeter vor dem Tanksensor stehen und fuhr mit leerem Tank weiter."""
        k, tank, spuren = self.fahre(0, 2, klebt=3)
        self.assertGreaterEqual(tank, ki.TANK_VOLL)
        self.assertEqual([b[5] for a, b in zip(spuren, spuren[1:]) if a[5] != b[5]].count('drin'), 1)

    def test_wer_aus_der_box_kommt_wartet(self):
        """Am 26.12.2026 fuhr Auto 2 aus der Box, als Auto 5 mit vollem Tempo auf der Innenspur ankam: Unfall."""
        l = plan.Lage(DATEN, KAMERA)
        for beginn in np.arange(0, 1, .1):                                      # das andere fährt dauernd im Kreis, 1,4 m/s
            ort = lambda t: (beginn + 1.4 * t / l.laenge) % 1
            k, tank, spuren = self.fahre(0, 2, 40, andere=lambda t: [(ort(t), .05, 1.4)])
            self.assertGreaterEqual(tank, ki.TANK_VOLL)
            t, s = next((x[0], x[1]) for a, x in zip(spuren, spuren[1:]) if a[3] and not x[3])     # hier fädelt es ein
            self.assertGreater(min((ort(t) - s) % 1, (s - ort(t)) % 1) * l.laenge, .5, beginn)

    def test_einfahrt_klemmt(self):
        """Die Taste wirkt nicht: Die KI fährt weiter und versucht es jede Runde neu, statt stehen zu bleiben."""
        k, _, spuren = self.fahre(0, 1, 40, trifft=False)
        self.assertEqual((k.zustand, k.box), (ki.FAEHRT, 'hin'))
        self.assertGreater(sum(b[1] < a[1] - .5 for a, b in zip(spuren, spuren[1:])), 2)

if __name__ == '__main__':
    unittest.main()
