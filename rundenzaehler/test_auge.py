"""Tests für die Kamera, mit gemalter Bahn statt echter Bilder. Braucht numpy und opencv.

  .venv/bin/python -m unittest -v test_auge
"""
import io
import json
import random
import threading
import time
import unittest

import cv2
import numpy as np

import auge
import ki

DT = 1 / 30


def weg(s, spur=0):
    """Liegende Acht mit Brücke in der Mitte; spur verschiebt nach außen."""
    w = 2 * np.pi * s
    x, y = 240 + 190 * np.sin(w), 180 + 120 * np.sin(2 * w) * .9
    dx, dy = 190 * np.cos(w), 216 * np.cos(2 * w)
    n = np.hypot(dx, dy)
    return x - spur * dy / n, y + spur * dx / n


class Bahn:
    def __init__(self, saat=1):
        r = np.random.default_rng(saat)
        self.grund = np.full((auge.H, auge.B, 3), (90, 130, 160), np.uint8)
        p = np.array([weg(s) for s in np.linspace(0, 1, 300)], np.int32)
        cv2.polylines(self.grund, [p], True, (45, 45, 45), 50)
        self.rausch = r

    def bild(self, *autos, wackeln=0):
        b = self.grund.copy()
        for x, y, farbe in autos:
            cv2.rectangle(b, (int(x) - 9, int(y) - 5), (int(x) + 9, int(y) + 5), farbe, -1)
        if wackeln:
            b = np.roll(b, wackeln, axis=1)
        return np.clip(b.astype(np.int16) + self.rausch.integers(-6, 7, b.shape), 0, 255).astype(np.uint8)


ROT = (30, 30, 220)


def gross(b):
    return cv2.resize(b, (2 * auge.B, 2 * auge.H), interpolation=cv2.INTER_NEAREST)


class HintergrundTest(unittest.TestCase):
    def setUp(self):
        self.bahn, self.h = Bahn(), auge.Hintergrund()
        for i in range(12):
            self.h.nimm(i * .8, self.bahn.bild((*weg(i / 12), ROT)))
        self.h.rechne()

    def test_findet_das_auto_auf_den_pixel(self):
        for s in (.1, .37, .8):
            f = self.h.flecken(self.bahn.bild((*weg(s), ROT), wackeln=1))
            self.assertLess(np.hypot(f[0][0] - weg(s)[0], f[0][1] - weg(s)[1]), 2.5)

    def test_iphone_regelt_die_belichtung_nach(self):
        x, y = weg(.37)
        b = self.bahn.bild((x, y, ROT)).astype(np.int16) + 45                   # alles heller
        b[:, 300:] -= 80                                                        # rechts ein Schatten
        f = self.h.flecken(np.clip(b, 0, 255).astype(np.uint8))
        self.assertTrue(any(np.hypot(a - x, c - y) < 4 for a, c, _ in f), f)

    def test_teilt_zwei_autos_nebeneinander(self):
        f = self.h.flecken(self.bahn.bild((200, 100, ROT), (203, 111, (240, 240, 240))))
        self.assertEqual(len(f), 1)
        teile = sorted(self.h.teile(f[0], [(198, 98), (205, 112)]), key=lambda t: t[1])
        self.assertLess(np.hypot(teile[0][0] - 200, teile[0][1] - 100), 3)
        self.assertLess(np.hypot(teile[1][0] - 203, teile[1][1] - 111), 3)
        self.assertIsNone(self.h.teile(f[0], [(200, 100), (260, 100)]))         # das zweite ist gar nicht dort

    def test_stehendes_auto_wird_nicht_zum_hintergrund(self):
        x, y = weg(.37)
        for i in range(20):
            self.h.nimm(20 + i * .8, self.h.ohne_autos(self.bahn.bild((x, y, ROT)), [(x, y, 22)]))
        self.h.rechne()
        f = self.h.flecken(self.bahn.bild((x, y, ROT)))
        self.assertLess(np.hypot(f[0][0] - x, f[0][1] - y), 2.5)

    def test_leere_bahn(self):
        self.assertEqual(self.h.flecken(self.bahn.bild()), [])


class VerfolgerTest(unittest.TestCase):
    def fahre(self, v, dauer, ab, *autos, verdeckt=()):
        """autos: (nr, Rundenzeit, Start, Spur). Meldet Überfahrten wie die Control Unit 0,1 s später. Liefert Zeit am Ende."""
        t, fehler, offen = ab, [], []
        while t < ab + dauer:
            flecken = []
            for nr, runde, start, spur in autos:
                s, vorher = (start + (t - ab) / runde) % 1, (start + (t - ab - DT) / runde) % 1
                if s < vorher:
                    offen.append((t + .1, nr))
                if not any(a <= s <= b for a, b in verdeckt):
                    x, y = weg(s, spur)
                    flecken.append((x + random.uniform(-1, 1), y + random.uniform(-1, 1), 150))
                if v.strecke is not None and nr in v.spuren:
                    fehler.append(((v.spuren[nr].s + .1 / runde * 0 - s + .5) % 1 - .5, nr, s))
            v.bild(t, flecken)
            for wann, nr in [o for o in offen if o[0] <= t]:
                v.linie(nr, wann)
                offen.remove((wann, nr))
            t += DT
        self.fehler = fehler
        return t

    def gelernt(self, verdeckt=((.48, .52),)):
        random.seed(1)
        v = auge.Verfolger()
        t = self.fahre(v, 17, 0, (3, 8.0, .9, 0), verdeckt=verdeckt)
        self.assertIsNotNone(v.strecke)
        return v, t

    def test_lernt_die_strecke_in_einer_runde(self):
        v, t = self.gelernt()
        self.fahre(v, 16, t, (3, 8.0, (.9 + t / 8) % 1, 0), verdeckt=((.48, .52),))
        self.assertLess(max(abs(f) for f, _, s in self.fehler if not .47 < s < .56), .035)

    def test_andere_spur_und_anderes_tempo(self):
        v, t = self.gelernt()
        self.fahre(v, 20, t, (3, 5.0, (.9 + t / 8) % 1, 14), verdeckt=((.48, .52),))
        self.assertLess(max(abs(f) for f, _, s in self.fehler if not .47 < s < .58), .05)

    def test_zwei_autos_begegnen_sich_an_der_bruecke(self):
        v, t = self.gelernt()
        self.fahre(v, 30, t, (3, 6.0, .3, 9), (5, 7.0, .8, -9))
        self.assertEqual(set(v.spuren), {3, 5})
        falsch = [f for f, _, _ in self.fehler[len(self.fehler) // 3:] if abs(f) > .08]
        self.assertLess(len(falsch) / len(self.fehler), .03)

    def neues_licht(self):
        """Zwei Autos stehen da. Die Farben stammen vom Abend davor, echte Werte vom 26.12.2026: Für sich genommen passt Rot bei Tag eher zu 5."""
        import plan
        import test_plan
        v = auge.Verfolger()
        v.strecke = plan.Lage(test_plan.DATEN, test_plan.KAMERA)
        v.farben = {2: np.array((18.0, 40.1, 24.1)), 5: np.array((30.2, 9.5, 8.6))}
        v.dabei, v.fest = frozenset((2, 5)), True
        return v, (.98, 1, np.array((20.0, 19.4, 0.0))), (.90, 0, np.array((21.0, 7.0, -.8)))

    def stehe(self, v, autos, ab=0.0, deutlich=4.0):
        for i in range(6):
            v.parke(ab + .3 * i, autos)
            for a in [*v.spuren.values(), *v.namenlos]:
                a.sah = deutlich
        return ab + 1.5

    def test_namen_bei_anderem_licht(self):
        """Am 26.12.2026 hieß das rote Auto mittags „5“, weil die Farben noch von Lampenlicht stammten."""
        v, rot, weiss = self.neues_licht()
        self.stehe(v, [rot, weiss])
        self.assertEqual((round(v.spuren[2].s, 2), round(v.spuren[5].s, 2)), (.98, .90))
        self.assertFalse(v.namenlos)
        self.assertEqual(v.farben[2][0], 18.0)                                  # am Fenster sieht es anders aus als unter der Lampe: nichts daraus lernen
        v.spuren[2].sieht_aus = np.array((17.0, 24.0, 5.0))
        v._lerne_farbe(2, v.spuren[2])                                          # von der Zähllinie bestätigt: gilt sofort
        self.assertEqual(v.farben[2][0], 17.0)

    def test_namen_bei_anderem_licht_mit_geist(self):
        v, rot, weiss = self.neues_licht()
        geist = (.65, 1, np.array((15.0, 10.0, 15.0)))
        for i in range(8):
            v.parke(.3 * i, [rot, weiss, geist])
            for a in [*v.spuren.values(), *v.namenlos]:
                a.sah = 2.5 if abs(a.s - .65) < .01 else 4.5
        self.assertEqual((round(v.spuren[2].s, 2), round(v.spuren[5].s, 2)), (.98, .90))

    def test_wer_wartet_behaelt_seinen_namen(self):
        """Beim Aufstellen fährt eins nach dem anderen los, an den wartenden vorbei: Die geben ihren Namen nicht her."""
        v, _, _ = self.neues_licht()
        l, L = v.strecke, v.strecke.laenge
        punkt = lambda s, spur: (*(float(x) for x in l.schlitze[spur, int(s % 1 * len(l.s))]), 1.2 * l.autoflaeche(s % 1))
        for nr, s, spur in ((2, .40, 0), (5, .60, 1)):
            x, y, _ = punkt(s, spur)
            v.spuren[nr] = a = auge.Spur(0.0, x, y, s)
            a.quer, a.spur, a.gross, a.echt, a.frei, a.bewiesen = (.05, -.05)[spur], (1, -1)[spur], 1.0, 1.0, True, True
        v.gas, s, t = {2: None, 5: -5.0}, .40, 0.0
        while s < .8:                                                           # Auto 2 fährt innen vorbei, der Fleck des wartenden fehlt oder verschmilzt
            v.bild(t, [punkt(s, 0)])
            s, t = s + 1.0 * DT / L, t + DT
        self.assertLess(abs(v.spuren[2].s - s), .02)
        self.assertAlmostEqual(v.spuren[5].s, .60, places=4)

    def test_undeutliches_bekommt_keinen_namen(self):
        """Am 26.12.2026 im Abendlicht: Ein schwacher Geist in der Boxeneinfahrt hieß „5“, das weiße Auto daneben hatte keinen Namen."""
        v, rot, weiss = self.neues_licht()
        v.farben = {2: np.array((17.1, 23.8, 5.1)), 5: np.array((26.5, 2.4, -1.0))}
        geist = (.966, 2, np.array((25.0, 4.0, -8.0)))
        for i in range(8):
            v.parke(.3 * i, [geist, rot], [1.2, 5.0])
        self.assertEqual(sorted(v.spuren), [2])
        for i in range(8):
            v.parke(3 + .3 * i, [geist, rot, weiss], [1.2, 5.0, 4.1])
        self.assertEqual((round(v.spuren[2].s, 2), round(v.spuren[5].s, 2)), (.98, .90))

    def test_namen_nach_dem_umsetzen_nur_noch_durch_losfahren(self):
        v, rot, weiss = self.neues_licht()
        t = self.stehe(v, [rot, weiss])
        v.spuren[2].bewiesen = True                                             # steht seit der Zähllinie unberührt da
        self.assertEqual(v.pruefe_namen(t), [5])
        for i in range(8):                                                      # die Farbe allein genügt jetzt nicht mehr
            v.parke(t + .3 * i, [rot, weiss])
        self.assertEqual((sorted(v.spuren), len(v.namenlos)), ([2], 1))
        self.assertFalse(v._wartet_auf_bewegung(t + 61))                        # klappt es gar nicht, zählt nach einer Minute wieder die Farbe

    def test_neues_auto_bekommt_keinen_fremden_namen(self):
        """Am 26.12.2026 kam ein dunkles Auto auf Platz 1 dazu und hieß erst einmal „5“ wie das weiße."""
        v, _, _ = self.neues_licht()
        v.farben, v.dabei = {2: np.array((17.1, 27.8, 3.7)), 5: np.array((27.4, 11.4, .4))}, frozenset((1, 2, 5))
        self.stehe(v, [(.972, 0, np.array((13.5, 4.5, 2.0))), (.0644, 1, np.array((20.0, 24.0, 0.0)))])
        self.assertEqual(sorted(v.spuren), [2])
        self.assertEqual(len(v.namenlos), 1)

    def test_erste_ueberfahrt_schlaegt_die_farbe(self):
        """Nur ein Auto ist zu sehen und trägt den falschen Namen: Die Zähllinie weiß es besser."""
        v, rot, _ = self.neues_licht()
        l, s, t = v.strecke, .97, 0.0
        punkt = lambda s: (*l.schlitze[1, int(s % 1 * len(l.s))], 1.2 * l.autoflaeche(s % 1))
        v.spuren[5] = a = auge.Spur(t, *punkt(s)[:2], s)
        a.gross, a.echt, a.ab, a.sieht_aus, a.farbe = 1.0, 1.0, -9, rot[2], rot[2]
        while (s + .5) % 1 < .5 + .012:
            v.bild(t, [punkt(s)])
            s, t = s + .8 * DT / l.laenge, t + DT
        self.assertEqual(sorted(v.spuren), [5])
        v.linie(2, t)
        self.assertEqual(sorted(v.spuren), [2])
        self.assertEqual(sorted(v.farben), [2])                                 # die Farbe von 5 gilt bei diesem Licht auch nicht mehr
        v.linien[5] = t + 5                                                     # hat die Zähllinie einen Namen schon bestätigt, bleibt er
        v.licht_neu = True
        v._erste_ueberfahrt(5, t)
        self.assertEqual(sorted(v.spuren), [2])

    def test_erkennt_ein_auto_am_losfahren(self):
        import plan
        import test_plan
        v = auge.Verfolger()
        v.strecke = l = plan.Lage(test_plan.DATEN, test_plan.KAMERA)
        punkt = lambda s, spur=1, teil=1.2: (*l.schlitze[spur, int(s % 1 * len(l.s))], teil * l.autoflaeche(s % 1))
        steht, s, t = punkt(.7, 0), .2, 0.0
        for i in range(60):
            v.bild(t, [punkt(s), steht, punkt(s + .04, 1, .2), (5, 5, 400)])     # Auto, parkendes Auto, Scheinwerferlicht, Fremdes
            if i == 15:
                self.assertFalse(v.erkenne(5, t))                               # noch zu kurz
            s, t = s + .5 * DT / l.laenge, t + DT
        self.assertIs(v.erkenne(5, t - DT), True)
        self.assertLess(abs(v.spuren[5].s - s), .01)
        self.assertLess(v.spuren[5].quer, -.03)
        self.assertFalse(v.erkenne(2, t - DT))                                  # das andere steht
        v.linie(2, t)
        v.spuren[2] = auge.Spur(t, *punkt(s + .1)[:2], (s + .1) % 1)
        v.spuren[2].quer = -.05
        self.assertAlmostEqual(v.vorn(5, t)[0], .1 * l.laenge, delta=.1)
        self.assertGreater(v.vorn(2, t)[0], 7)
        licht = auge.Spur(t, *punkt(s + .03)[:2], (s + .03) % 1)                # Scheinwerferlicht 27 cm voraus ist kein Hindernis
        licht.quer, licht.gefahren = -.05, .1
        v.namenlos.append(licht)
        self.assertAlmostEqual(v.vorn(5, t)[0], .1 * l.laenge, delta=.1)

    def test_karte_zeigt_autos_und_hindernisse(self):
        v, l, punkt = self.nach_plan()
        a, farben, s, t = auge.Auge(), {}, .1, 0.0
        a.v, a.an, a.zustand, a.letztes, a.takt = v, True, 'sieht', (0, None, []), 1 / 60
        self.bunt(v, farben)
        v.spuren = {2: auge.Spur(0, *punkt(s, 0)[:2], s)}
        for i in range(60):
            b, c = punkt(s, 0), punkt(.7, 1)
            farben.update({b: (19, 38, 25), c: (31, 6, 18)})
            v.bild(t, [b, c])
            a.letztes = (t, None, [])
            t, s = t + DT, s + .8 * DT / l.laenge
        k = a.karte(t - DT)
        self.assertEqual([(x['nr'], x['art']) for x in k['autos']], [(2, 'sieht')])
        self.assertAlmostEqual(k['autos'][0]['s'], s, delta=.01)
        self.assertAlmostEqual(k['autos'][0]['v'], .8, delta=.1)
        self.assertEqual(len(k['fremd']), 1)
        self.assertAlmostEqual(k['fremd'][0]['s'], .7, delta=.01)
        self.assertEqual(a.karte(t + 2)['autos'], [])                           # keine neuen Bilder
        json.dumps(k)

    def test_ein_fleck_ist_nicht_zwei_autos(self):
        """Auto 2 bekommt an der Linie seinen Namen; Auto 5 bekommt Gas, steht aber fest und darf nicht mit ihm verwechselt werden."""
        import plan
        import test_plan
        v = auge.Verfolger()
        v.strecke = l = plan.Lage(test_plan.DATEN, test_plan.KAMERA)
        s, t, gemeldet = .85, 0.0, False
        for _ in range(150):
            v.bild(t, [(*l.schlitze[0, int(s % 1 * len(l.s))], 1.2 * l.autoflaeche(s % 1))])
            if s > 1.01 and not gemeldet:
                gemeldet = True
                v.linie(2, t)
            if gemeldet:
                self.assertFalse(v.erkenne(5, t))
            s, t = s + .8 * DT / l.laenge, t + DT
        self.assertEqual(set(v.spuren), {2})
        self.assertIsNone(v.vorn(2, t))

    def nach_plan(self):
        import plan
        import test_plan
        v = auge.Verfolger()
        v.strecke = l = plan.Lage(test_plan.DATEN, test_plan.KAMERA)
        return v, l, lambda s, spur: (*l.schlitze[spur, int(s % 1 * len(l.s))], 1.2 * l.autoflaeche(s % 1))

    def test_ueberholen_vertauscht_keine_namen(self):
        """Am 25.12.2026 stand Auto 5 so lange, dass es im Hintergrund verschwand; als Auto 2 vorbeifuhr, hieß es plötzlich 5."""
        v, l, punkt = self.nach_plan()
        for weg_ab in (None, 1.5):                                              # bleibt sichtbar; verschwindet im Hintergrund
            v.spuren, t, s = {}, 0.0, .45
            for nr, wo, spur in ((5, .63, 0), (2, s, 1)):
                v.spuren[nr] = auge.Spur(t, *punkt(wo, spur)[:2], wo)
            for _ in range(130):
                t, s = t + DT, s + .9 * DT / l.laenge
                v.bild(t, [punkt(s, 1)] + ([] if weg_ab and t > weg_ab else [punkt(.63, 0)]))
                self.assertLess(abs(v.spuren[2].s - s), .02)
                self.assertLess(abs(v.spuren[5].s - .63), .02)

    def test_zaehllinie_berichtigt_falsche_namen(self):
        v, l, punkt = self.nach_plan()
        v.spuren = {5: auge.Spur(0, *punkt(.95, 0)[:2], .95), 2: auge.Spur(0, *punkt(.63, 1)[:2], .63)}
        t, s = 0.0, .95
        while s < 1.015:
            t, s = t + DT, s + .9 * DT / l.laenge
            v.bild(t, [punkt(s, 0), punkt(.63, 1)])
        v.linie(2, t)                                                           # die Control Unit weiß es besser
        self.assertLess(abs(v.spuren[2].s - s % 1), .02)
        self.assertLess(abs(v.spuren[5].s - .63), .02)

    def bunt(self, v, farben):
        """Bilder ohne Bilder: Der Hintergrund kennt nur die Farbe je Fleck."""
        class Bunt:
            def farbe(self, f):
                return np.array(farben[f])

            def teile(self, f, punkte):
                return None

            def echt(self, f):
                return True
        v.h = Bunt()

    def test_farbe_deckt_eine_verwechslung_auf(self):
        """Am 25.12.2026 fuhr Auto 2 auf Auto 5 auf: 2 blieb liegen, 5 rollte weiter, und die Kamera hielt 5 für 2."""
        v, l, punkt = self.nach_plan()
        farben = {}
        self.bunt(v, farben)
        v.farben = {2: np.array([19, 40, 26.0]), 5: np.array([30, 5, 17.0])}
        s2, s5, t = .5, .3, 0.0
        v.spuren = {5: auge.Spur(0, *punkt(s2, 0)[:2], s2), 2: auge.Spur(0, *punkt(s5, 1)[:2], s5)}     # falsch herum
        for i in range(60):
            a, b = punkt(s2, 0), punkt(s5, 1)
            farben.clear()
            farben.update({a: (19, 38, 25), b: (31, 6, 18)})
            v.bild(t, [a, b])
            t, s2 = t + DT, s2 + .8 * DT / l.laenge
        self.assertLess(abs(v.spuren[2].s - s2), .02)
        self.assertLess(abs(v.spuren[5].s - s5), .02)

    def test_lichtkegel_an_der_wand_ist_nicht_das_auto(self):
        v, l, punkt = self.nach_plan()
        farben = {}
        self.bunt(v, farben)
        v.spuren = {2: auge.Spur(0, *punkt(.04, 0)[:2], .04)}
        v.spuren[2].farbe = np.array([19, 40, 26.0])
        x, y, f = punkt(.04, 0)
        for i in range(30):
            wand = (x - 4 - 3 * i, y - 5 - 3 * i, 90)
            farben[wand] = (40, 5, -25)
            v.bild((i + 1) * DT, [wand])
        self.assertLess(np.hypot(v.spuren[2].x - x, v.spuren[2].y - y), 55)     # über die Bahn folgt es ihm noch, die Wand hinauf nicht
        self.assertIsNone(v.spuren[2].daneben)

    def test_stossstange_an_stossstange(self):
        """Am 25.12.2026 standen Rot und Weiß dicht hintereinander und waren für die Kamera ein einziges Auto."""
        grund = np.full((auge.H, auge.B, 3), 40, np.uint8)
        h = auge.Hintergrund()
        h.setze(grund.copy())
        cv2.rectangle(grund, (100, 100), (117, 110), (40, 40, 190), -1)
        cv2.rectangle(grund, (118, 100), (135, 110), (200, 210, 215), -1)
        f = h.flecken(grund)
        self.assertEqual(len(f), 1)
        rot, weiss = h.farbe((0, 0, 0)), None
        self.assertIsNone(rot)
        lab = lambda b, g, r: cv2.cvtColor(np.float32([[[b, g, r]]]) / 255, cv2.COLOR_BGR2LAB)[0, 0] * (.5, 1, 1)
        farben = [lab(40, 40, 190), lab(200, 210, 215)]
        a, b = h.nach_farbe(f[0], farben, 190)
        self.assertLess(np.hypot(a[0] - 108.5, a[1] - 105), 3)
        self.assertLess(np.hypot(b[0] - 126.5, b[1] - 105), 3)
        self.assertIsNone(h.nach_farbe(f[0], farben[:1], 190))

    def test_verwechslung_mit_einem_unbekannten_dunklen_auto(self):
        """Am 25.12.2026 ging der Name von Weiß auf das dunkelblaue Auto des Menschen über, dessen Farbe noch niemand kannte."""
        v, l, punkt = self.nach_plan()
        farben, s, t = {}, .8, 0.0
        self.bunt(v, farben)
        v.farben = {5: np.array([28.5, 9, 6.7])}
        v.spuren = {5: auge.Spur(0, *punkt(.78, 1)[:2], .78)}                   # sitzt auf dem falschen
        for i in range(60):
            weiss, blau = punkt(s, 0), punkt(.78 + (s - .8) * .3, 1)
            farben.clear()
            farben.update({weiss: (30, 7, 3), blau: (14, 4, 2)})
            v.bild(t, [weiss, blau])
            t, s = t + DT, s + .5 * DT / l.laenge
        self.assertLess(abs(v.spuren[5].s - s), .02)

    def test_erkennt_bekannte_farbe_beim_losfahren(self):
        v, l, punkt = self.nach_plan()
        farben, s, t = {}, .5, 0.0
        self.bunt(v, farben)
        v.farben = {2: np.array([19, 40, 26.0]), 5: np.array([30, 5, 17.0])}
        for i in range(50):
            a = punkt(s, 0)
            farben[a] = (31, 6, 18)
            v.bild(t, [a])
            t, s = t + DT, s + .8 * DT / l.laenge
        self.assertEqual(set(v.spuren), {5})

    def test_auto_dicht_vor_einem_anderen_ist_kein_licht(self):
        """Am 25.12.2026 fuhr Weiß direkt vor Rot her und galt die ganze Zeit als dessen Scheinwerferlicht."""
        v, l, punkt = self.nach_plan()
        farben, s, t = {}, .5, 0.0
        self.bunt(v, farben)
        v.farben = {2: np.array([19, 40, 26.0]), 5: np.array([30, 10, 9.0])}
        for i in range(60):
            a, b = punkt(s, 0), punkt(s + .025, 0)
            farben.update({a: (19, 38, 25), b: (29, 7, 0)})                     # vom eigenen Licht etwas bläulich
            v.bild(t, [a, b])
            t, s = t + DT, s + .8 * DT / l.laenge
        self.assertEqual(set(v.spuren), {2, 5})
        self.assertAlmostEqual(v.vorn(2, t)[0], .22, delta=.06)

    def test_stehendes_unbekanntes_auto_ist_ein_hindernis(self):
        v, l, punkt = self.nach_plan()
        farben, s, t = {}, .1, 0.0
        self.bunt(v, farben)
        v.spuren = {2: auge.Spur(0, *punkt(s, 0)[:2], s)}
        v.spuren[2].quer = .05
        for i in range(60):
            a, b = punkt(s, 0), punkt(.33, 0)
            farben.update({a: (19, 38, 25), b: (31, 6, 18)})
            v.bild(t, [a, b])
            t, s = t + DT, s + .8 * DT / l.laenge
        self.assertAlmostEqual(v.vorn(2, t)[0], (.33 - s) * l.laenge, delta=.12)

    def test_losfahrendes_auto_laesst_nur_einen_geist_zurueck(self):
        """Am 25.12.2026 fuhr Rot los, sein Name blieb am leeren Platz hängen, und Rot hieß dann wie das Auto an der Linie."""
        v, l, punkt = self.nach_plan()
        farben, s, t = {}, .8, 0.0
        self.bunt(v, farben)
        v.h.echt = lambda f: farben[f][0] > 11
        v.farben = {2: np.array([19, 40, 26.0]), 5: np.array([30, 10, 9.0])}
        for i in range(3):
            v.parke(-.9 + .3 * i, [(.8, 1, np.array([18, 38, 24.0])), (.98, 0, np.array([29, 9, 5.0]))])
        for i in range(65):
            if i % 9 == 0:
                v.parke(t, [(.98, 0, np.array([29, 9, 5.0]))])
            a, b = punkt(s, 1), punkt(.8, 1)
            farben.clear()
            farben.update({b: (10, 0, 11), a: (18, 39, 25)})
            v.bild(t, [a] if s < .8 + .02 else [a, b])
            self.assertFalse(v.erkenne(5, t))
            t, s = t + DT, s + min(.8, i * .02) * DT / l.laenge
        self.assertEqual(set(v.spuren), {2, 5})
        self.assertLess(abs(v.spuren[2].s - s), .02)
        self.assertLess(abs(v.spuren[5].s - .98), .01)

    def test_parkende_autos_sind_sofort_bekannt(self):
        """Autos, die schon beim Einschalten dastehen: Hindernis, und bei klarer Farbe gleich mit Namen"""
        v, l, punkt = self.nach_plan()
        v.farben = {2: np.array([19, 40, 26.0]), 5: np.array([30, 10, 9.0])}
        for i in range(10):
            v.parke(i * .3, [(.985, 1, np.array([18, 38, 24.0])), (.968, 1, np.array([15, 7, -25.0]))])
            v.bild(i * .3 + .05, [])
        self.assertEqual(set(v.spuren), {2})
        self.assertEqual(len(v.namenlos), 1)
        self.assertTrue(v.spuren[2].steht())
        self.assertAlmostEqual(v.spuren[2].s, .985, delta=.003)
        self.assertAlmostEqual(v.andere(2, 2.75)[0][0], .983 * l.laenge, delta=.1)
        self.assertAlmostEqual(v.namenlos[0].s, .968, delta=.003)
        v.farben[1] = np.array([16, 7, -24.0])                                  # Farbe erst später bekannt: dann auch der Name
        v.parke(3.0, [(.985, 1, np.array([18, 38, 24.0])), (.968, 1, np.array([15, 7, -25.0]))])
        self.assertEqual(set(v.spuren), {1, 2})

    def test_faehrt_ohne_gas_also_falscher_name(self):
        """Der Mac gibt Auto 5 kein Gas. Dann kann das fahrende Auto nicht Auto 5 sein."""
        v, l, punkt = self.nach_plan()
        s, t = .5, 0.0
        v.spuren, v.gas = {5: auge.Spur(0, *punkt(s, 0)[:2], s), 2: auge.Spur(0, *punkt(s + .2, 1)[:2], s + .2)}, {5: -2.0, 2: None}
        for i in range(60):
            v.bild(t, [punkt(s, 0), punkt(s + .2, 1)])
            t, s = t + DT, s + .8 * DT / l.laenge
        self.assertEqual(set(v.spuren), {2})
        self.assertEqual(v.berichtigt[1], 'ohne Gas')

    def test_geist_gibt_den_namen_weiter(self):
        """Am 26.12.2026 fuhr Auto 2 vom Parkplatz los, sein Name blieb dort am Fleck im Hintergrund hängen."""
        v, l, punkt = self.nach_plan()
        geist, weg = auge.Spur(1.0, *punkt(.9, 1)[:2], .9), auge.Spur(1.0, *punkt(.93, 1)[:2], .93)
        weg.vs, weg.gross = .6 / l.laenge, .8
        v.spuren, v.namenlos = {2: geist}, [weg]
        v.vergiss([geist])
        self.assertIs(v.spuren[2], weg)
        self.assertEqual(v.namenlos, [])
        weg.sieht_aus, v.farben = np.array([30.0, 8, 0]), {2: np.array([17.0, 37, 20])}
        v.spuren, v.namenlos = {2: geist}, [weg]                                # ein weißes Auto fuhr dort weg: Das war nicht das rote
        v.vergiss([geist])
        self.assertEqual(v.spuren, {})

    def test_bremst_nicht_vor_der_eigenen_nase(self):
        v, l, punkt = self.nach_plan()
        for weg, da in ((.08, 0), (.16, 1)):                                    # 8 cm: sein eigener vorderer Teil; 16 cm: ein Auto direkt davor
            ich, a = auge.Spur(1.0, *punkt(.25, 1)[:2], .25), auge.Spur(1.0, *punkt(.25 + weg / l.laenge, 1)[:2], .25 + weg / l.laenge)
            ich.quer, a.quer, a.gross, a.echt, a.frei = -.05, -.05, .8, 1.0, True
            v.spuren, v.namenlos = {2: ich}, [a]
            self.assertEqual(len(v.andere(2, 1.0)), da)

    def test_im_stand_zaehlt_die_gruendliche_farbe(self):
        """Im simulierten Rennen trug das stehende rote Auto 8 s lang den Namen des weißen, weil sein Licht die Farbe verfälschte."""
        v, l, punkt = self.nach_plan()
        rot, weiss = np.array([17.4, 36.9, 19.9]), np.array([28.5, 9.1, 6.7])
        v.farben = {2: rot, 5: weiss}
        a = auge.Spur(0.0, *punkt(.2, 1)[:2], .2)
        a.quer, a.sieht_aus, a.gross, a.echt = -.05, np.array([20.0, 25, -1]), 1.6, 1.0
        v.spuren = {5: a}
        for i in range(3):
            a.t = .3 * i
            v.parke(.3 * i, [(.2, 1, rot + 3)])
        self.assertEqual(set(v.spuren), {2})

    def test_mehr_autos_als_eingesetzt_gibt_es_nicht(self):
        """Am 26.12.2026 warteten beide KI-Autos eine Minute lang vor zwei Geistern auf dem Zielkaro."""
        v, l, punkt = self.nach_plan()

        def auto(s, spur, sah, farbe):
            a = auge.Spur(1.0, *punkt(s, spur)[:2], s)
            a.quer, a.gross, a.echt, a.frei, a.sah, a.sieht_aus = (.05, -.05, .15)[spur], 1.0, 1.0, True, sah, np.array(farbe, float)
            return a
        rot, weiss, geister = auto(.88, 0, 5, (20, 43, 30)), auto(.95, 1, 4, (28, 7, 14)), [auto(.998, 0, 1.8, (21, 0, 14)), auto(.998, 1, 3.0, (22, 0, 14))]
        v.farben, v.spuren, v.namenlos = {2: np.array([17.4, 37, 20]), 5: np.array([28.5, 9, 7])}, {2: rot, 5: weiss}, list(geister)
        self.assertIsNotNone(v.vorn(5, 1.0))                                    # ohne Teilnehmerliste ein Hindernis
        v.dabei, v.fest = {2, 5}, True
        self.assertEqual((v.vorn(5, 1.0), len(v.andere(5, 1.0))), (None, 1))
        v.dabei = {1, 2, 5}                                                     # eins fehlt noch: Das Glaubwürdigste zählt
        self.assertEqual([round(q, 2) for _, q, _ in v.andere(5, 1.0)], [.05, -.05])
        v.dabei, v.fest = {2, 5}, False                                         # nicht festgelegt: was klar wie ein Auto aussieht, bleibt eins
        self.assertEqual(len(v.andere(5, 1.0)), 2)
        v.dabei, v.fest, v.spuren, v.namenlos = {2, 5}, True, {2: rot, 5: geister[0]}, [weiss]      # der Name klebt am Geist
        self.assertEqual(v.glaubwuerdiger(1.0), [geister[0]])
        self.assertIs(v.spuren[5], weiss)

    def test_sieht_wer_aus_der_box_kommt(self):
        v, l, punkt = self.nach_plan()

        def auto(s, quer, tempo):
            a = auge.Spur(1.0, *punkt(s, 0)[:2], s)
            a.quer, a.vs = quer, tempo / l.laenge
            return a
        for tempo, sieht in ((.7, True), (0.0, False)):                         # fährt gerade aus; tankt noch
            v.spuren = {5: auto(.995, .05, 1.5), 2: auto(.04, .13, tempo)}
            self.assertEqual(v.vorn(5, 1.0) is not None, sieht)
        v.spuren = {5: auto(.995, -.05, 1.5), 2: auto(.04, .13, .7)}            # außen stört es nicht
        self.assertIsNone(v.vorn(5, 1.0))
        v.spuren = {5: auto(.09, .05, 0.0), 2: auto(.03, .15, .7)}              # steht gleich hinter der Ausfahrt
        self.assertIsNotNone(v.vorn(2, 1.0))

    def test_die_box_verraet_den_namen(self):
        v, l, punkt = self.nach_plan()
        v.spuren = {2: auge.Spur(0, *punkt(.015, 2)[:2], .015), 5: auge.Spur(0, *punkt(.4, 1)[:2], .4)}
        v.spuren[2].quer = .15
        v.in_der_box(5, .1)                                                     # die Control Unit sagt: 5 tankt gerade
        self.assertAlmostEqual(v.spuren[5].s, .015)
        self.assertNotIn(2, v.spuren)

    def test_anzeigefarbe(self):
        for gemessen, name in (((17, 37, 20), '#D92B1F'), ((28, 9, 7), '#F4F1EA'), ((30, 9, -12), '#F4F1EA'), ((17, 7, -25), '#1B3C8C'), ((9, 1, 3), '#2B2B30')):
            self.assertEqual(auge.anzeigefarbe(gemessen), name)

    def test_lernt_nicht_wenn_zwei_fahren(self):
        v = auge.Verfolger()
        self.fahre(v, 20, 0, (3, 8.0, .9, 0), (5, 7.0, .5, 0))
        self.assertIsNone(v.strecke)

    def test_stillstand(self):
        v, t = self.gelernt()
        a = v.spuren[3]
        self.assertFalse(a.steht())
        x, y, s = a.x, a.y, a.s
        for i in range(45):
            v.bild(t + i * DT, [(x + random.uniform(-.5, .5), y, 150)])
        self.assertTrue(v.spuren[3].steht())
        self.assertAlmostEqual(v.spuren[3].s, s, delta=.02)
        v.bild(t + 9, [])                                                       # steht so lange, dass es zum Hintergrund gehört
        self.assertIn(3, v.spuren)
        v.bild(t + 45, [])
        self.assertEqual(v.spuren, {})

    def test_schlechte_runden(self):
        gut = [(i * DT, *weg(i * DT / 8)) for i in range(241)]
        self.assertIsNotNone(auge.Strecke.aus_runde(0, 8, gut))
        hand = gut[:100] + [(t, 60, 340) for t, _, _ in gut[100:105]] + gut[105:]
        self.assertLess(np.abs(auge.Strecke.aus_runde(0, 8, hand).xy - auge.Strecke.aus_runde(0, 8, gut).xy).max(), 6)     # Hand im Bild
        self.assertIsNone(auge.Strecke.aus_runde(0, 8, gut[:200]))              # schließt sich nicht
        self.assertIsNone(auge.Strecke.aus_runde(0, 8, gut[:60] + gut[120:]))   # zu lange weg
        self.assertIsNone(auge.Strecke.aus_runde(0, 8, [(t, 100, 100) for t, _, _ in gut]))


    def test_auto_das_nicht_mitfaehrt_stoert_nicht(self):
        """Weiß war als „nicht auf der Bahn“ gemeldet, seine Farbe aber bekannt: Beim Einschalten der Kamera stürzte sie ab (echte Bahn, 28.12.2026)."""
        v, _, _ = self.nach_plan(); v.farben = {1: np.array([19., 1., 0.]), 5: np.array([32., -8., -2.])}; v.fest, v.dabei = True, frozenset({1, 2})
        v._pruefe_farben(1.0)


class AugeTest(unittest.TestCase):
    """Ganze Kette mit gemalten Bildern aus einer falschen Kamera."""
    def test_iphone_verschwindet_mittendrin(self):
        """Am 26.12.2026 kam kein Bild mehr, und die Kamera ließ sich 40 Minuten lang nicht einmal ausschalten."""
        import subprocess
        import sys
        starts = []

        def starte():                                                           # ein Bild, dann Stille
            starts.append(1)
            return subprocess.Popen([sys.executable, '-c', 'import sys,time;sys.stdout.buffer.write(bytes(960*720*3));sys.stdout.flush();time.sleep(60)'], stdout=subprocess.PIPE)

        def warte(was, sekunden=6):
            ende = time.monotonic() + sekunden
            while time.monotonic() < ende and not was():
                time.sleep(.05)
            self.assertTrue(was())
        alt, auge.STUMM = auge.STUMM, .5
        self.addCleanup(setattr, auge, 'STUMM', alt)
        a = auge.Auge(starte=starte)
        a.start()
        self.addCleanup(a.beende)
        a.schalte(True)
        warte(lambda: a.zustand == 'fehler')                                    # bemerkt es
        warte(lambda: len(starts) == 2)                                         # und versucht es von selbst wieder
        auge.STUMM = 60
        a.schalte(False)
        warte(lambda: a.zustand == 'aus', 5)                                    # ausschalten geht immer


    def test_kamera_wahl(self):
        namen = ['Kamera von „MacBook Air“', 'Schreibtischansicht-Kamera von „Ingos iPhone“', 'Kamera von „Ingos iPhone“']
        self.assertEqual(auge.waehle_kamera(namen), namen[2])
        self.assertIsNone(auge.waehle_kamera(namen[:2]))

    def test_bild_blick_und_umgestellte_kamera(self):
        a, bahn, t = auge.Auge(), Bahn(), 0.0
        a.an, naechste = True, []
        while t < 26:
            s = (.9 + t / 8) % 1
            a.nimm(t, gross(bahn.bild((*weg(s), ROT))))
            if (s - DT / 8) % 1 > s:
                a.linie(3, t)
            t += DT
        time.sleep(.2)
        self.assertEqual((a.zustand, a.stand()['autos']), ('sieht', [3]))
        b = a.blick(3, t)
        self.assertFalse(b.steht or b.verdeckt)
        self.assertAlmostEqual(b.s, s, delta=.04)
        self.assertAlmostEqual(b.tempo, 1 / 8, delta=.03)
        self.assertIsNone(a.blick(5, t))
        self.assertIsNone(a.blick(3, t + 1))                                    # keine neuen Bilder
        self.assertEqual(a.jpeg()[:2], b'\xff\xd8')
        self.assertEqual((a.karte(t)['plan'], a.karte(t)['autos']), (False, []))        # gelernte Linie: Die Karte braucht den Plan
        punkt = a.v.strecke.xy[50].copy()

        def stehe(dauer):
            nonlocal t
            for _ in range(int(dauer / .35)):
                a.nimm(t, gross(bahn.bild()))
                if a.rechner:
                    a.rechner.join()
                t += .35
        bahn.grund[100:330, 170:300] = (60, 80, 150)                            # jemand setzt sich davor
        stehe(14)
        self.assertEqual(a.zustand, 'sieht')
        self.assertTrue(np.allclose(a.v.strecke.xy[50], punkt))
        bahn = Bahn()
        bahn.grund = np.roll(np.roll(bahn.grund, 12, axis=0), 3, axis=1)        # angestoßen: Strecke wandert mit
        stehe(14)
        self.assertEqual(a.zustand, 'sieht')
        self.assertLess(np.abs(a.v.strecke.xy[50] - punkt - (3, 12)).max(), 1.5)
        bahn.grund = cv2.resize(bahn.grund[60:300, 60:380], (auge.B, auge.H))[::-1].copy()      # ganz anders aufgestellt
        stehe(14)
        self.assertEqual((a.zustand, a.stand()['autos']), ('lernt', []))

    def test_faden_startet_stoppt_und_meldet_fehler(self):
        gemeldet = []
        bild = gross(Bahn().bild()).tobytes()

        class Prozess:
            def __init__(self):
                self.stdout, self.stderr, self.tot = self, io.BytesIO(b'kaputt\n'), False

            def read(self, n=-1):
                time.sleep(.005)
                return b'' if self.tot else bild[:n]

            def kill(self):
                self.tot = True

            def wait(self):
                pass
        a = auge.Auge(lambda: gemeldet.append(a.zustand), starte=Prozess)
        self.addCleanup(a.beende)
        a.start()

        def warte(z):
            ende = time.monotonic() + 5
            while a.zustand != z:
                self.assertLess(time.monotonic(), ende, (z, a.zustand, a.text))
                time.sleep(.01)
        a.schalte(True)
        warte('lernt')
        a.schalte(False)
        warte('aus')

        def keine():
            raise OSError('Keine Kamera')
        a.starte = keine
        a.schalte(True)
        warte('fehler')
        self.assertEqual(a.stand()['text'], 'Keine Kamera')
        self.assertIn('sucht', gemeldet)

    def test_nimmt_immer_das_neueste_bild(self):
        """Braucht die Auswertung länger als die Kamera für ein Bild, darf kein Rückstand entstehen: Am 28.12.2026 sah die KI die Bahn fast eine Sekunde zu spät."""
        groesse, da = 12 * auge.B * auge.H, []

        class Prozess:
            def __init__(self):
                self.stdout, self.stderr, self.n, self.rest, self.tot, self.ab = self, io.BytesIO(b''), 0, b'', False, time.monotonic()

            def read(self, n=-1):
                if not self.rest:                                       # wie ffmpeg: alle 10 ms ein Bild, und keins geht verloren
                    self.n += 1; time.sleep(max(0, self.ab + .01 * self.n - time.monotonic())); self.rest = bytes([self.n % 251]) * groesse
                teil, self.rest = self.rest[:n], self.rest[n:]
                return b'' if self.tot else teil

            def kill(self):
                self.tot = True

            def wait(self):
                pass
        p = Prozess(); a = auge.Auge(starte=lambda: p); a.an = True

        def nimm(t, bild):
            da.append(time.monotonic() - p.ab - .01 * int(bild[0, 0, 0])); time.sleep(.05); a.an = len(da) < 12
        a.nimm = nimm
        a._sieh()
        self.assertLess(max(da[2:]), .1, da)                            # so alt (s) war jedes Bild


class KiMitKamera(unittest.TestCase):
    def blick(self, s=.5, steht=False, verdeckt=False, tempo=.1):
        return auge.Blick(s, steht, verdeckt, 0.0 if steht else tempo)

    def laufe(self, k, von, bis, blick):
        t = von
        while t < bis:
            gas = k.schritt(t, True, blick)
            t += .02
        return gas[0]

    def fahrend(self):
        k = ki.Ki(9000, random.Random(1))
        self.laufe(k, 0, 2, self.blick())
        for i in range(4):
            k.linie(2 + 9 * i, 2000 + 9000 * i)
            self.laufe(k, 2 + 9 * i, 11 + 9 * i, self.blick())
        return k, 38.0

    def test_abflug_nach_gut_einer_sekunde(self):
        k, t = self.fahrend()
        gas = k.gas
        self.laufe(k, t, t + .1, self.blick(steht=True))                        # steht schon 1 s, sagt die Kamera
        self.assertEqual(k.zustand, ki.STEHT)
        self.assertLess(k.grenze, gas)

    def test_verdeckt_ist_kein_stillstand(self):
        k, t = self.fahrend()
        self.laufe(k, t, t + 3, self.blick(steht=True, verdeckt=True))
        self.assertEqual(k.zustand, ki.FAEHRT)

    def test_langsames_auto_das_sichtbar_faehrt_bekommt_zeit(self):
        k = ki.Ki(9000, random.Random(1))
        self.laufe(k, 0, 40, self.blick(tempo=.03))
        self.assertEqual((k.zustand, k.gas), (ki.FAEHRT, ki.ANFANG))

    def test_kommt_nach_dem_halt_mit_wenig_gas_wieder_los(self):
        k, t = self.fahrend()
        k.gas = 12.0
        k.halt()
        self.laufe(k, t, t + 5, self.blick(steht=True))
        k.weiter()
        self.laufe(k, t + 5, t + 9.5, self.blick(steht=True))                   # klebt noch
        self.assertEqual((k.zustand, k.gas, k.hilfe), (ki.FAEHRT, 12.0, 16))
        self.laufe(k, t + 9.5, t + 10, self.blick())
        self.assertEqual((k.gas, k.hilfe), (12.0, 0))
        k.halt()
        self.laufe(k, t + 10, t + 11, self.blick(steht=True))
        k.weiter()
        grenze = k.grenze
        self.laufe(k, t + 11, t + 25, self.blick(steht=True))                   # liegt neben der Bahn: aufgeben, aber nichts Falsches lernen
        self.assertEqual((k.zustand, k.grenze), (ki.STEHT, grenze))

    def test_ort_aus_der_kamera(self):
        k, t = self.fahrend()
        k.wechsel = (.04, .20)
        self.assertTrue(k.schritt(t, True, self.blick(s=.1))[1])
        self.assertFalse(k.schritt(t, True, self.blick(s=.5))[1])


if __name__ == '__main__':
    unittest.main()
