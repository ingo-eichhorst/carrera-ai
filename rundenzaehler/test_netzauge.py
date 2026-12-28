"""Prüft das neuronale Netz im Kameraauge: Umrechnung auf die Bahn, Verfolgung und den Abgleich der Namen. .venv/bin/python -m unittest test_netzauge"""
import json
import os
import unittest

import numpy as np

import auge
import netzauge
import plan
import schiene

HIER = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(os.path.join(HIER, 'bahn-gebaut.json')))['p']


class Bahn(unittest.TestCase):
    def setUp(self):
        self.b = netzauge.Bahn(P)

    def punkt(self, ort, spur):
        return self.b.spur[spur][int(np.argmin(abs((self.b.s - ort + .5) % 1 - .5)))]

    def test_bildpunkt_und_zurueck(self):
        for ort in (.05, .3, .55, .8):
            for spur in (0, 1):
                da = self.b.orte(*self.punkt(ort, spur), 6)
                self.assertTrue(any(g == spur and abs(o - ort) < .004 and d < 1 for g, o, d in da), (ort, spur, da))


class Fuehrt(unittest.TestCase):
    """Das Netz führt: Ort, Spur, Tempo und Namen allein aus den Funden, hier vorgegeben statt erkannt"""
    def setUp(self):
        self.lage = plan.Lage(plan.lade(os.path.join(HIER, 'strecke.json')), P[:7])
        self.v = auge.Verfolger(); self.v.strecke = self.lage; self.v.dabei, self.v.fest = frozenset({1, 2}), True
        netz = type('Netz', (), {})(); netz.mess = type('M', (), {'passe': staticmethod(lambda bild, p: (np.array(P[:7]), 1.0, .9))})()
        self.funde = {}; netz.erkenne = lambda bild: {n: self.funde.get(n, (0., 0., .01)) for n in netzauge.NR}
        self.f = netzauge.Fuehrung(netz); self.t = 0.

    def zeige(self, dauer, maske=None, **autos):
        """autos: a1=(Ort, Spur, m/s); wo die Brücke das Auto verdeckt, sieht das Netz nichts"""
        for i in range(max(1, int(round(dauer * 24)))):
            self.t += 1 / 24; self.funde = {}
            for name, (ort, spur, tempo) in autos.items():
                o = (ort + tempo * i / 24 / self.lage.laenge) % 1; b = self.f.bahn or netzauge.Bahn(P); k = int(np.argmin(abs((b.s - o + .5) % 1 - .5)))
                if not (self.f.bahn is not None and b.unten[spur][k]) and maske is None:
                    self.funde[int(name[1:])] = (*b.spur[spur][k], .95)
            self.f.nimm(self.t, None, None, self.lage, self.v, maske)
        return {n: a.s for n, a in self.v.spuren.items()}

    def weit(self, a, b):
        return abs((a - b + .5) % 1 - .5) * self.lage.laenge

    def test_kennt_stehende_autos_sofort(self):
        self.zeige(.3, a1=(.05, 1, 0), a2=(.6, 0, 0))
        self.assertEqual(sorted(self.v.spuren), [1, 2])
        self.assertLess(self.weit(self.v.spuren[1].s, .05), .03)
        self.assertEqual((self.v.spuren[1].gleis, self.v.spuren[2].gleis), (1, 0))
        self.assertTrue(self.v.spuren[1].bewiesen)
        self.assertEqual(self.v.namenlos, [])

    def test_unter_der_bruecke_faehrt_es_weiter(self):
        b = netzauge.Bahn(P); unten = np.flatnonzero(self.lage.unten[0]); ein = unten[np.argmax(np.diff(np.r_[-99, unten]) > 1)] / len(self.lage.s)
        start = (ein - .8 / self.lage.laenge) % 1; self.v.gas = {1: None}
        for teil in range(12):
            o = (start + teil * .125 * 1.2 * 3 / 3 / self.lage.laenge) % 1
            self.zeige(.125, a1=(o, 0, 1.2))
            if teil > 3:
                soll = (o + 1.2 * 2 / 24 / self.lage.laenge) % 1
                self.assertIn(1, self.v.spuren); self.assertLess(self.t - self.v.spuren[1].t, .2)
                self.assertLess(self.weit(self.v.spuren[1].s, soll), .16, (teil, self.v.spuren[1].s, soll))

    def test_umgesetzt_und_abgeflogen(self):
        self.zeige(1, a1=(.05, 1, 0)); self.zeige(.5, a1=(.7, 0, 0))
        self.assertLess(self.weit(self.v.spuren[1].s, .7), .03)
        x, y = self.f.bahn.spur[0][int(np.argmin(abs(self.f.bahn.s - .7)))]
        for _ in range(12):                                             # liegt jetzt im Innenraum neben der Bahn
            self.t += 1 / 24; self.funde = {1: (210., 215., .95)}; self.f.nimm(self.t, None, None, self.lage, self.v)
        self.assertIsNotNone(self.v.spuren[1].daneben)

    def test_fehlt_an_freier_stelle(self):
        self.zeige(1, a1=(.05, 1, 0), a2=(.6, 0, 0)); self.zeige(2, a2=(.6, 0, 0))
        self.assertLess(self.t - self.v.spuren[1].t, .2)                # stand eben noch da: Wohl ein Arm davor, es versperrt weiter die Spur (Simulation 28.12.2026, Fall 108)
        self.assertLess(self.weit(self.v.spuren[1].s, .05), .03)
        self.zeige(2.5, a2=(.6, 0, 0))
        self.assertNotIn(1, self.v.spuren)                              # nach 3 s ist es wirklich weg

    def test_faehrt_und_verschwindet(self):
        self.zeige(1.5, a1=(.55, 1, 1.0), a2=(.05, 0, 0)); self.zeige(1, a2=(.05, 0, 0))
        self.assertTrue(1 not in self.v.spuren or self.t - self.v.spuren[1].t > .8)      # fuhr und ist weg: wird sofort alt

    def bild(self, funde=None, maske=None, alle=()):
        self.t += 1 / 24; self.funde = dict(funde or {}); self.f.netz.erkenne = lambda bild: {**{n: [self.funde[n]] if n in self.funde else [] for n in netzauge.NR}, 'alle': [*self.funde.values(), *alle]}
        self.f.nimm(self.t, None, None, self.lage, self.v, maske)

    def ort(self, s, spur, quer=0.):
        """Bildpunkt; quer: Meter von der Mitte zwischen den Spuren weg (0: auf der Spur)"""
        b = self.f.bahn or netzauge.Bahn(P); i = int(np.argmin(abs((b.s - s + .5) % 1 - .5))); a, c = b.spur[0][i], b.spur[1][i]
        return (*((a, c)[spur] if not quer else (a + c) / 2 + (a - c) / .1 * quer), .95)

    def test_auto_in_fremder_farbe_bekommt_seine_nummer_an_der_linie(self):
        self.v.dabei, self.v.fest = frozenset({1, 3}), True; L = self.lage.laenge
        for i in range(40):                                             # Auto 1 steht, ein Auto in fremder Farbe fährt auf die Linie zu
            self.bild({1: self.ort(.6, 0)}, alle=[self.ort((.94 + i / 24 * 1.0 / L) % 1, 1)])
        self.assertNotIn(3, self.v.spuren) if 3 not in self.f.a else None
        for i in range(40, 60):
            self.bild({1: self.ort(.6, 0)}, alle=[self.ort((.94 + i / 24 * 1.0 / L) % 1, 1)])
        self.f.linie(3, self.t); self.bild({1: self.ort(.6, 0)}, alle=[self.ort((.94 + 60 / 24 / L) % 1, 1)])
        self.assertIn(3, self.v.spuren); self.assertLess(self.weit(self.v.spuren[3].s, (.94 + 60 / 24 / L) % 1), .2); self.assertLess(self.weit(self.v.spuren[1].s, .6), .05)

    def test_liegendes_auto_zwischen_den_spuren_versperrt_beide(self):
        """Simulation 28.12.2026, Fall 102: Das Auto lag genau dazwischen, galt als auf der Nachbarspur, und Weiß fuhr hinein"""
        for i in range(24):
            self.bild({1: self.ort(.80, 0), 2: self.ort(.70, 0)})
        for i in range(60):
            self.bild({1: self.ort(.80, 0, .001), 2: self.ort(.70, 0)})
        for spur in (0, 1):
            self.v.spuren[2].spur = (1, -1)[spur]; self.v.spuren[2].gleis = spur
            self.assertIsNotNone(self.v.vorn(2, self.t)); self.assertLess(self.v.vorn(2, self.t)[0], 1.0, spur)

    def test_lag_schon_da_als_die_kamera_anging(self):
        for i in range(60):
            self.bild({2: self.ort(.70, 0)}, alle=[self.ort(.80, 0, .012)])
        self.assertIsNotNone(self.v.vorn(2, self.t)); self.assertLess(self.v.vorn(2, self.t)[0], 1.0)

    def test_unbekanntes_auto_genau_neben_einem_bekannten(self):
        """Fall 321: Am Start stand das Ghostcar neben dem Porsche und war für die KI nicht da"""
        for i in range(30):
            self.bild({1: self.ort(.80, 0), 2: self.ort(.70, 1)}, alle=[self.ort(.80, 1)])
        self.assertEqual(len(self.f.fremde), 1); self.assertLess(self.v.vorn(2, self.t)[0], 1.0)

    def test_angeschoben_tauschen_zwei_unbekannte_nicht_die_nummern(self):
        """Fall 454: Zwei Autos in fremder Farbe dicht hintereinander, das hintere schiebt das vordere ruckartig 10 cm weiter"""
        self.v.dabei, self.v.fest = frozenset({3}), True; L = self.lage.laenge; vor = lambda cm: (.80 + cm / 100 / L) % 1
        self.bild(alle=[self.ort(vor(0), 0)]); self.f.gezaehlt.add(3)     # war schon einmal sicher erkannt
        for i in range(30):
            self.bild(alle=[self.ort(vor(0), 0)])
        self.assertIn(3, self.v.spuren)                                 # das einzige Auto ohne Nummer ist das einzige, das fehlt
        for i in range(30):
            self.bild(alle=[self.ort(vor(0), 0), self.ort(vor(-30), 0)])
        for cm in (-24, -18, -14, -10, -6, -4):
            self.bild(alle=[self.ort(vor(max(0, cm + 14)), 0), self.ort(vor(cm), 0)])
        for i in range(20):
            self.bild(alle=[self.ort(vor(10), 0), self.ort(vor(-4), 0)])
        self.assertLess(self.weit(self.v.spuren[3].s, vor(10)), .04)

    def test_opel_heisst_nicht_wie_hellblau(self):
        """Der blaue Opel des Nutzers sieht zu 35 % nach Hellblau aus. Er bekam dessen Nummer, und Hellblau selbst blieb ohne Namen (echte Bahn, 28.12.2026)."""
        for sicher in (.35, .55):                                       # auch wenn er sie doch einmal bekommt, gibt er sie wieder her
            self.setUp(); self.v.dabei, self.v.fest = frozenset({1, 6}), True; self.f.gezaehlt = {1, 6}; opel, hell, dunkel = self.ort(.95, 1), self.ort(.30, 1), self.ort(.6, 0)
            def zeige(n, mit_hell, aus):
                for i in range(n):
                    self.t += 1 / 24; sechs = [(*opel[:2], aus)] + [hell] * mit_hell
                    self.f.netz.erkenne = lambda bild: {**{n: [] for n in netzauge.NR}, 1: [dunkel], 6: sechs, 'alle': [dunkel, opel] + [hell] * mit_hell}
                    self.f.nimm(self.t, None, None, self.lage, self.v, None)
            zeige(60, 0, sicher)
            if sicher < .5:
                self.assertNotIn(6, self.v.spuren)
            zeige(60, 1, .35)
            self.assertIn(6, self.v.spuren); self.assertLess(self.weit(self.v.spuren[6].s, .30), .1, sicher)
            self.assertEqual(len(self.f.fremde), 1); self.assertLess(self.weit(self.f.fremde[0].spur.s, .95), .1)

    def test_opel_in_fahrt_ist_nicht_dunkelblau(self):
        """In Fahrt sieht der Opel aus wie Dunkelblau. War das gerade verdeckt, wanderte sein Name zum Opel, und der Opel ging verloren (Mensch gegen KI, 28.12.2026)."""
        self.v.dabei, self.v.fest = frozenset({1, 5}), True; L = self.lage.laenge; self.v.gas = {1: None}
        opel = lambda i: (.70 + 1.2 * i / 24 / L) % 1
        def zeige(i, dunkel, wie):
            self.t += 1 / 24; o = self.ort(opel(i), 1); d = [self.ort(.20, 0)] * dunkel
            self.f.netz.erkenne = lambda bild: {**{n: [] for n in netzauge.NR}, 1: d + [(*o[:2], wie)] * (wie > 0), 'alle': [*d, o]}
            self.f.nimm(self.t, None, None, self.lage, self.v, None)
        for i in range(30):
            zeige(i, 1, 0)
        self.f.gezaehlt = {1, 5}; self.f.benenne(5, self.f.fremde[0]); self.assertIsNone(self.f.aussehen[5])
        for i in range(30, 60):                                         # Dunkelblau ist nicht zu sehen, der Opel sieht jetzt aus wie es
            zeige(i, 0, .95)
            self.assertLess(self.weit(self.v.spuren[5].s, opel(i)), .25, i); self.assertGreater(self.weit(self.v.spuren[1].s, opel(i)) if 1 in self.v.spuren else 9, .6, i)

    def test_vertauschte_namen_bleiben_nicht_vertauscht(self):
        """Simulation 1325: Opel und Dunkelblau hatten einmal die Namen getauscht. Weil am Ort des „Opels“ das Dunkelblaue als fremd galt, blieb das 20 s lang so."""
        self.v.dabei, self.v.fest = frozenset({1, 5}), True; self.v.gas = {1: None}; dunkel, opel = self.ort(.30, 0), self.ort(.60, 0)
        def zeige(d, o):
            self.t += 1 / 24
            self.f.netz.erkenne = lambda bild: {**{n: [] for n in netzauge.NR}, 1: [(*d[:2], .95)], 'alle': [d, o]}
            self.f.nimm(self.t, None, None, self.lage, self.v, None)
        for i in range(30):
            zeige(dunkel, opel)
        self.f.gezaehlt = {1, 5}; self.f.benenne(5, self.f.fremde[0]); self.f.aussehen[5] = None
        self.f.a[1], self.f.a[5] = self.f.a[5], self.f.a[1]                # vertauscht
        for i in range(72):
            zeige(dunkel, opel)
        self.assertLess(self.weit(self.v.spuren[1].s, .30), .1); self.assertLess(self.weit(self.v.spuren[5].s, .60) if 5 in self.v.spuren else 0, .1)

    def test_name_klebt_nicht_am_liegenden_opel(self):
        """Simulation 1322 und 1343: Der Opel lag, Dunkelblau fuhr vorbei, und sein Name blieb am Opel. Die KI gab Gas, sah ihr Auto stehen und fuhr blind."""
        L = self.lage.laenge; fahrt = lambda i: (.60 + 1.3 * i / 24 / L) % 1
        def spiel(steht_wirklich, voraus=0.0, pause=()):
            self.setUp(); fahrt = lambda i: (.60 + voraus / L + 1.3 * i / 24 / L) % 1; self.v.dabei, self.v.fest = frozenset({1, 5}), True; self.v.gas = {1: None}; opel = self.ort(.60, 1)
            def zeige(i, wie_opel, wie_dunkel, gas):
                self.t += 1 / 24; self.v.vom_gas = {1: gas}; o, d = self.ort(.60, 1), self.ort(fahrt(i), 0)
                self.f.netz.erkenne = lambda bild: {**{n: [] for n in netzauge.NR}, 1: [(*o[:2], wie_opel), (*d[:2], wie_dunkel)], 'alle': [o, d]}
                self.f.nimm(self.t, None, None, self.lage, self.v, None)
            for i in range(30):
                zeige(0, 0, .95, 0.0)
            self.f.gezaehlt = {1, 5}; self.f.benenne(5, self.f.fremde[0]); self.f.aussehen[5] = None
            self.f.a[1], self.f.a[5] = self.f.a[5], self.f.a[1]            # der Name sitzt auf dem Falschen
            self.f.a[1].aus, self.f.a[5].aus = ({1: .95}, {1: .9}) if steht_wirklich else ({1: .4}, {1: .9})
            for i in range(26):
                zeige(i, .95 if steht_wirklich else .4, .9, .6 if i in pause else 1.3)
            return self.weit(self.v.spuren[1].s, fahrt(25))
        self.assertLess(spiel(False), .25)                              # das fahrende Auto ist das der KI
        self.assertLess(spiel(False, 3.0, (9, 10, 11)), .25)            # war schon 3 m voraus, und die KI nahm kurz Gas weg (Rennen 1374 und 1383)
        self.assertGreater(spiel(True, 3.0), 3.0)
        self.assertGreater(spiel(True), 1.0)                            # ihres hängt wirklich fest, und der Mensch fährt vorbei: Der Name bleibt

    def test_kamera_verrutscht_waehrend_autos_stehen(self):
        """Echte Bahn, 28.12.2026, 16:05: Das iPhone verrutschte ein wenig, die Strecke wurde neu gefunden, und die stehenden Autos kamen ohne Querlage zurück. Die KI stürzte ab, der Funk schwieg."""
        for i in range(30):
            self.bild({1: self.ort(.60, 0), 2: self.ort(.50, 0)})
        a = auge.Auge(lambda: None, strecke=STRECKE) if 'STRECKE' in globals() else auge.Auge(lambda: None); a.v = self.v; a.letztes = (self.t, None)
        a.verrutscht = self.t, {nr: (z, z.gleis, z.s, self.t, 0.0) for nr, z in self.v.spuren.items()}; self.v.spuren = {}
        a._setze_zurueck(self.v)
        self.assertEqual(set(self.v.spuren), {1, 2})
        self.assertAlmostEqual(self.v.vorn(2, self.t)[0], .1 * self.lage.laenge, delta=.4)

    def test_wer_noch_nie_erkannt_war_bekommt_keine_nummer_geschenkt(self):
        """Fall 454: Auto 3 stand unter der Brücke, zu sehen war nur das Ghostcar am Start"""
        self.v.dabei, self.v.fest = frozenset({1, 3}), True
        for i in range(60):
            self.bild({1: self.ort(.6, 0)}, alle=[self.ort(.975, 0)])
        self.assertNotIn(3, self.v.spuren); self.assertEqual(len(self.f.fremde), 1)

    def test_fremdes_auto_taucht_woanders_wieder_auf(self):
        """Fall 504: Es stand, jemand trat davor, es fuhr weg und lag dann woanders. Am alten Ort blieb ein Geist stehen."""
        self.v.dabei, self.v.fest = frozenset({3}), True; self.bild(alle=[self.ort(.17, 0)]); self.f.gezaehlt.add(3)
        for i in range(40):
            self.bild(alle=[self.ort(.17, 0)])
        self.assertIn(3, self.v.spuren); x, y, _ = self.ort(.17, 0); maske = np.zeros((90, 120), np.uint8); maske[int(y / 4) - 5:int(y / 4) + 6, int(x / 4) - 5:int(x / 4) + 6] = 1
        for i in range(60):
            self.bild(maske=maske)
        for i in range(60):
            self.bild(maske=maske, alle=[self.ort(.75, 0)])
        self.assertLess(self.weit(self.v.spuren[3].s, .75), .05); self.assertEqual(self.f.fremde, [])

    def test_kein_geist_unter_der_bruecke(self):
        """Fall 455: Ein unbekanntes Auto kam hinter der Brücke wieder heraus, und darunter blieb trotzdem eins liegen"""
        L, n = self.lage.laenge, len(self.lage.s); unten = np.flatnonzero(self.lage.unten[0]); ein = unten[np.argmax(np.diff(np.r_[-99, unten]) > 1)] / n; self.v.dabei, self.v.fest = frozenset({1}), True
        for i in range(24 * 4):
            s = (ein + (-1.2 + i / 24 * 1.0) / L) % 1
            self.bild({1: self.ort((ein + 3 / L) % 1, 1)}, alle=[] if self.lage.unten[0][int(s * n) % n] else [self.ort(s, 0)])
        self.assertEqual(len(self.f.fremde), 1); self.assertLess(self.weit(self.v.namenlos[0].s, s), .2)

    def test_vermutung_ist_keine_messung(self):
        """Rennen 111: Unter der Brücke und danach 0,5 s nicht erkannt. Die KI hielt den vermuteten Ort für gemessen, glaubte zu langsam zu sein und gab Gas bis zum Abflug."""
        L, n = self.lage.laenge, len(self.lage.s); unten = np.flatnonzero(self.lage.unten[0]); ein = unten[np.argmax(np.diff(np.r_[-99, unten]) > 1)] / n
        e = auge.Auge(lambda: None, strecke=os.path.join(HIER, 'strecke.json')); e.an, e.v, zeiten = True, self.v, []; self.v.gas = {1: None}
        for i in range(24 * 2):
            weg = -1.2 + i / 24 * 1.4; self.bild({1: self.ort((ein + weg / L) % 1, 0)} if weg < 0 else {}); e.letztes = (self.t, None)
            b = e.blick(1, self.t)
            if b is not None:
                zeiten.append((weg, b.bild_t))
        self.assertGreater(len(zeiten), 30)
        zuletzt = max(t for weg, t in zeiten if weg < 0)
        self.assertTrue(all(t <= zuletzt + .07 for weg, t in zeiten if weg > .1), zeiten[-3:])

    def test_mitten_im_spurwechsel_stehen_geblieben(self):
        """Fall 91: Weiß stand am Anfang der Weiche noch auf der Außenspur. Als es jemand anschob, führte die Weiche es genau vor Rot."""
        L, w = self.lage.laenge, self.lage.weichen[0]
        for drueckt in (False, True):
            self.setUp()
            for i in range(40):
                s = (w + (-1.0 + min(1.03, i / 24 * 1.0)) / L) % 1; self.v.tasten = {1: [(self.t, drueckt)]} if i < 27 else self.v.tasten
                self.bild({1: self.ort(s, 1), 2: self.ort((w - 1.5 / L) % 1, 0)})
            vorn = self.v.vorn(2, self.t)
            self.assertEqual(vorn is not None and vorn[0] < 2, drueckt, vorn)
            self.v.tasten = {1: [(self.t, False)]}
            for cm in (0, 3, 6, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9):      # jemand schiebt es an, es wackelt kurz: Es steht immer noch quer
                self.bild({1: self.ort((w + (.03 + cm / 100) / L) % 1, 1), 2: self.ort((w - 1.5 / L) % 1, 0)})
            vorn = self.v.vorn(2, self.t); self.assertEqual(vorn is not None and vorn[0] < 2, drueckt, vorn)

    def test_wer_davorsteht_macht_kein_auto_weg(self):
        """Fall 105: Jemand griff nach dem liegenden Auto, es galt als weg, und Rot fuhr hinein. Solange die Hand da ist, sind beide Spuren gesperrt."""
        for i in range(40):
            self.bild({1: self.ort(.80, 1), 2: self.ort(.70, 0)})
        maske = np.zeros((90, 120), np.uint8); x, y, _ = self.ort(.80, 1); maske[int(y / 4) - 6:int(y / 4) + 7, int(x / 4) - 6:int(x / 4) + 7] = 1
        for i in range(24 * 8):
            self.bild({2: self.ort(.70, 0)}, maske)
        self.assertLess(self.weit(self.v.spuren[1].s, .80), .05); self.assertLess(self.v.vorn(2, self.t)[0], 1.0)

    def test_unter_der_bruecke_liegen_geblieben(self):
        """Fall 123: abgeflogen, wo die Kamera es nicht sieht. Es fuhr in der Vorstellung der KI ewig weiter, und Rot fuhr hinein."""
        L, n = self.lage.laenge, len(self.lage.s); unten = np.flatnonzero(self.lage.unten[0]); ein = unten[np.argmax(np.diff(np.r_[-99, unten]) > 1)] / n; hinten = (ein - 1.6 / L) % 1
        self.v.gas = {1: None, 2: None}
        for i in range(int(24 * 1.0)):
            self.bild({1: self.ort((ein + (-1.2 + i / 24 * 1.2) / L) % 1, 0), 2: self.ort(hinten, 0)})
        for i in range(24 * 4):
            self.bild({2: self.ort(hinten, 0)})
        weg, tempo = self.v.vorn(2, self.t)
        self.assertLess(weg, 2.0); self.assertLess(tempo, .05); self.assertLess(self.t - self.v.spuren[1].t, .2)

    def test_zwei_namen_auf_einem_auto(self):
        self.zeige(1, a1=(.05, 1, 0), a2=(.6, 0, 0))
        b = self.f.bahn; ort = b.spur[1][int(np.argmin(abs(b.s - .05)))]
        for _ in range(12):
            self.t += 1 / 24; self.funde = {1: (*ort, .95), 2: (*ort, .7)}; self.f.nimm(self.t, None, None, self.lage, self.v)
        self.assertLess(self.weit(self.v.spuren[2].s, .6), .05)         # Auto 2 springt nicht auf Auto 1

    def test_schwacher_fehlfund_zaehlt_nicht(self):
        """Simulation 27.12.2026, Fall 13: Ein Fund mit .4 lag 1,2 m weiter vorn, das Auto sprang dorthin, und das nächste fuhr auf"""
        self.v.gas = {1: None}; b = None
        for i in range(400):                                            # lange Fahrt mit Lücken: Die Unsicherheit darf nie negativ werden
            self.t += 1 / 24; o = (.4 + 1.1 * i / 24 / self.lage.laenge) % 1; b = self.f.bahn or netzauge.Bahn(P); k = int(np.argmin(abs((b.s - o + .5) % 1 - .5)))
            weit = b.spur[1][(k + int(1.2 / self.lage.laenge * len(b.s))) % len(b.s)]
            self.funde = {} if i % 11 < 2 else {1: (*weit, .45)} if i % 50 == 30 else {} if self.f.bahn is None or b.unten[1][k] else {1: (*b.spur[1][k], .9)}
            self.f.nimm(self.t, None, None, self.lage, self.v)
            if 1 in self.f.a:
                self.assertGreater(self.f.a[1].h.pss, 0)
                self.assertLess(self.weit(self.v.spuren[1].s, o) if 1 in self.v.spuren else 0, .35)

    def test_wer_nicht_mitfaehrt_zaehlt_nicht(self):
        self.zeige(.5, a1=(.05, 1, 0), a5=(.6, 0, 0))
        self.assertEqual(sorted(self.v.spuren), [1])

    def test_eine_hand_ist_kein_verdecktes_auto(self):
        """Jemand schiebt Hellblau an und verdeckt dabei Rot. Die Hand sieht kurz aus wie ein rotes Auto: Rot sprang zwei Meter weit dorthin (echtes Rennen vom 28.12.2026)."""
        L = self.lage.laenge; self.v.gas = {2: None}
        for i in range(24):
            self.bild({2: self.ort((.40 + .8 * i / 24 / L) % 1, 0)})
        da = self.v.spuren[2].s; maske = np.zeros((90, 120), np.uint8)
        for w in np.arange(da - .02, da + .30, .004):
            x, y, _ = self.ort(w % 1, 0); maske[max(0, int(y / 4) - 4):int(y / 4) + 5, max(0, int(x / 4) - 4):int(x / 4) + 5] = 1
        for i in range(20):
            self.bild({2: (*self.ort((da + 1.9 / L) % 1, 0)[:2], .7)} if i > 11 else {}, maske)
            self.assertLess((self.v.spuren[2].s - da) % 1 * L, 1.2, i)


if __name__ == '__main__':
    unittest.main()
