"""Prüft die Verfolgung an den Schlitzen mit Bildern der simulierten Kamera (testdaten/bahnsim.py): .venv/bin/python -m unittest test_schiene"""
import os
import sys
import unittest

import cv2
import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(1, os.path.join(HIER, 'testdaten'))
import auge
import plan
import schiene

DA = os.path.exists(os.path.join(HIER, 'testdaten', 'sim-nacht.npz'))
if DA:
    import bahnsim
    import weichenfall
DT = .04


@unittest.skipUnless(DA, 'testdaten/sim-nacht.npz fehlt')
class Schlitz(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.daten = plan.lade(os.path.join(HIER, 'strecke.json'))

    def test_diagonale(self):
        for spur, quer in [(1, .10), (0, -.10)]:
            def versatz(meter):
                return bahnsim.wechselweg((.99 + meter / 10) % 1, spur, .99, 10)
            self.assertEqual(versatz(0), (quer, 0.))
            mitte, winkel = versatz(bahnsim.DIAGONALE / 2)
            self.assertAlmostEqual(mitte, quer / 2)
            self.assertLess(winkel * quer, 0)
            self.assertEqual(versatz(bahnsim.DIAGONALE + .01), (0., 0.))

    def test_seitentreffer_erst_auf_der_diagonale(self):
        x = dict(nr=6, s=.2, spur=1, weiche=.2)
        y = dict(nr=2, s=.2, spur=1)
        vorher = {6: .05, 2: -.05}
        self.assertFalse(bahnsim.seitentreffer(x, y, vorher, 10))
        x['s'] = .22
        self.assertFalse(bahnsim.seitentreffer(x, y, vorher, 10))
        y['s'] = .22
        self.assertTrue(bahnsim.seitentreffer(x, y, vorher, 10))
        self.assertFalse(bahnsim.seitentreffer(x, y, {6: 0., 2: -.05}, 10))

    def test_nach_einer_bildluecke_sucht_das_vordere_zuerst(self):
        """Simulation 27.12.2026, Fall 915: Hellblau lag hinter der zweiten Weiche, Weiß kam von hinten. Nach 0,5 s ohne Bild nahm Weiß dessen Stelle ein."""
        import types
        s = schiene.Schienen()
        s.L, s.lage, w = 8.85, types.SimpleNamespace(weichen=[.1447, .3321]), .3321
        auto = lambda cm, annahmen=1: types.SimpleNamespace(gleis=1, ms=w + cm / 885, gesehen=0.0, annahmen=[None] * annahmen)
        for hinten, vorn, annahmen, soll in ((-77, 21, 1, True), (-77, 21, 2, False), (-77, 5, 1, False), (-77, -15, 1, False), (60, 100, 1, True)):
            wer = {1: (5, auto(hinten)), 2: (6, auto(vorn, annahmen))}
            self.assertEqual(s._wer_ist_davor(wer, .5), {1: 2} if soll else {}, (hinten, vorn, annahmen))

    def test_rennen_weiche_zwei(self):
        for namenlos in (False, True):
            with self.subTest(namenlos=namenlos):
                e = weichenfall.szene(namenlos=namenlos)
                self.assertEqual(e['geprueft'], 14 if namenlos else 19)
                self.assertEqual(e['fehler'], [])
                if namenlos:
                    self.assertTrue(e['ohne_nummer_gesehen'])
                self.assertFalse(e['kontakt'])
                self.assertGreater(e['rot_gefahren_m'], .9)
                self.assertGreaterEqual(e['ab_freigabe_m'], .18)
                self.assertEqual(e['letzte_sekunde_max_m_s'], 0.)

    def auge_(self, hell=1.0):
        self.k = bahnsim.Kamera(self.daten, hell, np.random.default_rng(1))
        self.l, self.L, self.t = self.k.l, self.k.l.laenge, 0.0
        a = auge.Auge(lambda: None, strecke=os.path.join(HIER, 'strecke.json'))
        a.an, a.zustand, a.v.strecke, a.naechste_suche = True, 'sieht', self.l, 1e9
        a.aussehen = plan.Aussehen(os.path.join(HIER, 'testdaten', 'sim-aussehen-sauber.npz'))
        a.aussehen.datei = None
        return a

    def fahre(self, a, autos, sekunden, gas=None, taste=(), bein=None):
        """autos: [[Platz, Ort, Spur, m/s]]. An den Weichen wechselt, wer in taste steht."""
        for _ in range(int(sekunden / DT)):
            self.t += DT
            for x in autos:
                neu = (x[1] + x[3] * DT / self.L) % 1
                if x[0] in taste and any((w - x[1]) % 1 < (neu - x[1]) % 1 for w in self.l.weichen):
                    x[2] = 1 - x[2]
                x[1] = neu
            a.gas(self.t, {x[0]: int(x[3] > 0) for x in autos} if gas is None else gas)
            a.setze_absicht([], taste, self.t)
            a.nimm(self.t, np.repeat(np.repeat(self.k.nimm([dict(nr=n, s=s, spur=g, v=v, licht=True, ab=None) for n, s, g, v in autos], bein), 2, 0), 2, 1))
            if a.rechner:
                a.rechner.join()

    def benenne(self, a, autos):
        a.setze_autos([x[0] for x in autos], True)
        self.fahre(a, autos, 1.0)
        a.setze_namen({n: {'neu': s, 'alt': s, 'spur': g, 'farbe': None} for n, s, g, _ in autos}, self.t)
        self.fahre(a, autos, .2)
        self.stimmt(a, autos)

    def stimmt(self, a, autos, weit=.2):
        for n, s, g, _ in autos:
            q = a.v.spuren.get(n)
            self.assertIsNotNone(q, 'Auto %d ist weg' % n)
            self.assertLess(abs((q.s - s + .5) % 1 - .5) * self.L, weit, 'Auto %d: wahr %.3f, geglaubt %.3f' % (n, s, q.s))
            self.assertEqual(q.gleis, g, 'Auto %d auf der falschen Spur' % n)

    def test_leere_bahn(self):
        for hell in (.55, 1.0, 2.5):
            a = self.auge_(hell)
            self.fahre(a, [], 1.2)
            self.assertEqual([(round(x.s, 3), x.gleis) for x in a.v.namenlos], [])

    def test_vier_autos_mit_licht_stehen_da(self):
        a = self.auge_()
        self.fahre(a, [[1, .30, 0, 0], [2, .75, 1, 0], [5, .52, 1, 0], [6, .20, 0, 0]], 1.2)
        for s, g in ((.30, 0), (.75, 1), (.52, 1), (.20, 0)):
            self.assertTrue(any(x.gleis == g and abs(x.s - s) * self.L < .2 for x in a.v.namenlos), (s, g))
        mehr = [(round(x.s, 3), x.gleis) for x in a.v.namenlos if not any(abs((x.s - s + .5) % 1 - .5) * self.L < .2 for s in (.30, .75, .52, .20))]
        self.assertEqual(mehr, [])                                      # im Lichtkegel direkt vor der Schnauze darf sie sich irren, sonst nirgends

    def test_weiche_mit_taste(self):
        """Zwei Autos nacheinander über dieselbe Weiche: Eins wechselt, eins nicht."""
        a = self.auge_()
        autos = [[5, .10, 0, 0.0], [2, .04, 0, 0.0]]
        self.benenne(a, autos)
        for x in autos: x[3] = .9
        self.fahre(a, autos, 1.4, taste=(5,))
        self.stimmt(a, autos, .3)

    def test_nebeneinander(self):
        """Der Schatten des Autos daneben zieht die Verfolgung nicht zurück (27.12.2026)."""
        a = self.auge_(.55)
        autos = [[5, .17, 1, 0.0], [6, .165, 0, 0.0]]
        self.benenne(a, autos)
        autos[0][3], autos[1][3] = 1.0, .8
        self.fahre(a, autos, 1.3)
        self.stimmt(a, autos, .3)

    def test_unter_der_bruecke(self):
        a = self.auge_()
        autos = [[1, .50, 0, 0.0]]
        self.benenne(a, autos)
        autos[0][3] = .8
        self.fahre(a, autos, 1.8)
        self.stimmt(a, autos, .3)

    def test_losfahren_aus_der_schlange(self):
        """Stoßstange an Stoßstange: Das vordere fährt los, das hintere bleibt stehen."""
        a = self.auge_()
        autos = [[6, .765, 1, 0.0], [5, .782, 1, 0.0]]
        self.benenne(a, autos)
        autos[1][3] = .7
        self.fahre(a, autos, 1.2)
        self.stimmt(a, autos, .3)

    def test_beine_im_bild(self):
        """Beine verdecken alles: Danach heißen die Autos noch genauso."""
        a = self.auge_()
        autos = [[1, .30, 0, 0.0], [2, .75, 1, 0.0], [5, .52, 1, 0.0]]
        self.benenne(a, autos)
        for i in range(0, len(self.k.beine), 2):
            self.fahre(a, autos, .08, bein=self.k.beine[i])
        self.fahre(a, autos, 1.0)
        self.stimmt(a, autos)


    def test_dicht_hintereinander_wiedergefunden(self):
        """Simulation 27.12.2026: Zwei fuhren 20 cm hintereinander, eins verlor seinen Namen und wurde neben dem anderen nie wieder gesucht."""
        for fehlt in (1, 2):
            autos = [[1, .425, 1, 1.0], [2, .40, 1, 1.0]]
            a = self.auge_()
            a.setze_autos([1, 2], True)
            self.fahre(a, [[n, s, g, 0] for n, s, g, _ in autos], 1.0)
            self.benenne(a, [[n, s, g, 0] for n, s, g, _ in autos])
            self.fahre(a, autos, .6)
            q = a.v.spuren.pop(fehlt)
            a.v.verloren[fehlt] = q.ms, q.gesehen, q.gleis, True
            self.fahre(a, autos, 2.0)
            self.stimmt(a, autos, .25)

    def verschiebe(self, a, autos, sekunden, versatz=(0, 0), dunkel=False):
        """Wie fahre(), aber mit verschobener Kamera oder verdeckter Linse; wartet auf alles, was das Auge nebenher rechnet"""
        for _ in range(int(sekunden / DT)):
            self.t += DT
            b = self.k.nimm([dict(nr=n, s=s, spur=g, v=v, licht=True, ab=None) for n, s, g, v in autos], None)
            b = np.zeros_like(b) if dunkel else cv2.warpAffine(b, np.float32([[1, 0, versatz[0]], [0, 1, versatz[1]]]), (b.shape[1], b.shape[0]), borderMode=cv2.BORDER_REPLICATE)
            a.gas(self.t, {x[0]: 0 for x in autos})
            a.nimm(self.t, np.repeat(np.repeat(b, 2, 0), 2, 1))
            for f in (a.rechner, a.sucher):
                if f and f.is_alive():
                    f.join()

    def test_kamera_verschoben(self):
        """27.12.2026: Nach dem Unfall wurde das Handy angestoßen, und alle Autos standen auf der Karte daneben."""
        autos = [[1, .30, 0, 0], [2, .75, 1, 0], [5, .52, 1, 0], [6, .20, 0, 0]]
        a = self.auge_()
        self.benenne(a, autos)
        self.verschiebe(a, autos, 1.0)
        alt = a.v.strecke
        self.verschiebe(a, autos, 2.0, (9, -6))
        self.assertIsNotNone(a.v.strecke)
        self.assertIsNot(a.v.strecke, alt)
        weit = np.nanmedian((a.v.strecke.schlitze - alt.schlitze).reshape(-1, 2), 0)
        self.assertLess(np.hypot(*(weit - (9, -6))), 1.5, weit)
        self.stimmt(a, autos)
        self.assertTrue(all(q.bewiesen for q in a.v.spuren.values()))

    def test_linse_kurz_verdeckt(self):
        autos = [[1, .30, 0, 0], [2, .75, 1, 0]]
        a = self.auge_()
        self.benenne(a, autos)
        self.verschiebe(a, autos, 1.0)
        self.verschiebe(a, autos, 1.2, dunkel=True)
        self.assertFalse(a.sieht(self.t))                               # so lange gibt niemand Gas
        self.verschiebe(a, autos, 2.0)
        self.assertTrue(a.sieht(self.t))
        self.stimmt(a, autos)


    def test_reihenfolge_nach_einem_aussetzer(self):
        """Simulation 27.12.2026, Fall 559: Alle Autos kurz weg, das hintere bremst, das vordere fährt weiter. Danach hießen beide vertauscht."""
        for weg in (.4, .7, .9):
            for hinten in (.1, .5):
                a = self.auge_()
                autos = [[2, .040, 1, 0], [5, .975, 1, 0]]
                self.benenne(a, autos)
                autos[0][3], autos[1][3] = .75, 1.2
                self.fahre(a, autos, .5)
                self.t += weg                                           # kein Bild, die Autos fahren weiter
                for x, v in zip(autos, (.85, hinten)):
                    x[1], x[3] = (x[1] + v * weg / self.L) % 1, v
                self.fahre(a, autos, .4)
                self.stimmt(a, autos)

    def test_steht_mit_gas_waehrend_ein_namenloses_faehrt(self):
        """Simulation 27.12.2026, Fall 722: Rot hieß das Auto, das dort stand. Das echte fuhr namenlos weiter und bekam immer mehr Gas."""
        a = self.auge_()
        autos = [[2, .040, 1, 0], [6, .500, 1, 0], [5, .750, 0, 0]]
        self.benenne(a, autos)
        autos[0][3] = 1.0
        self.fahre(a, autos, .6, gas={2: 1, 6: 0, 5: 0})
        a.v.namenlos, a.v.spuren = [], {2: a.v.spuren[5], 6: a.v.spuren[6]}      # ab jetzt falsch: 2 heißt das stehende, das echte taucht gleich namenlos wieder auf
        a.setze_autos([2, 6], True)
        self.fahre(a, autos, 1.8, gas={2: 1, 6: 0})
        self.stimmt(a, autos[:2])

    def test_iphone_haelt_die_kamera_an(self):
        """27.12.2026: Das iPhone schickte nur noch ein unscharfes Standbild, und das Cockpit meldete weiter, es sehe die Strecke."""
        autos = [[1, .30, 0, 0], [2, .75, 1, 0]]
        a = self.auge_()
        self.benenne(a, autos)
        self.verschiebe(a, autos, 1.0)
        b = cv2.GaussianBlur(self.k.nimm([dict(nr=n, s=s, spur=g, v=v, licht=True, ab=None) for n, s, g, v in autos], None), (0, 0), 14)
        for _ in range(25):
            self.t += DT
            a.nimm(self.t, np.repeat(np.repeat(b, 2, 0), 2, 1))
        self.assertFalse(a.sieht(self.t))
        self.assertEqual(a.zustand, 'fehler')
        self.verschiebe(a, autos, 2.0)
        self.assertTrue(a.sieht(self.t))
        self.stimmt(a, autos)


    def test_lichtprofil_bei_wenigen_falschen_treffern(self):
        """Zwei Autos nebeneinander an Weiche 2, eine falsche Stelle in Kurve 1."""
        import tempfile
        a = self.auge_()
        autos = [[1, .50, 0, 0], [2, .395, 1, 0], [6, .395, 0, 0], [5, .22, 0, 0]]
        bild = self.k.nimm([dict(nr=n, s=s, spur=g, v=v, licht=True, ab=None) for n, s, g, v in autos])
        with tempfile.TemporaryDirectory() as ordner:
            a.gemerkt = os.path.join(ordner, 'kamera.json')
            richtig = os.path.join(ordner, auge.BILDER[1])
            a.aussehen.datei = richtig
            a.aussehen.sichere()
            a.aussehen.datei = os.path.join(ordner, auge.BILDER[0])
            a.aussehen.leer[0, 12:42] = a.aussehen.leer[0, 12:42, ::-1].copy()
            a.schienen.sieh(self.l, a.aussehen, bild)
            self.assertLess((a.schienen.e > .6).sum(), 90)
            a.v.tippt = True
            self.assertFalse(a._waehle_bild(0, self.l, bild))
            a.v.tippt = False
            a.nimm(.1, np.repeat(np.repeat(bild, 2, 0), 2, 1))
            self.assertEqual(a.aussehen.datei, richtig)
            self.assertIs(a.schienen.leer, a.aussehen.leer)
            self.assertFalse(a._waehle_bild(4, self.l, bild))

    def test_waehlt_tag_oder_nacht(self):
        """27.12.2026: Gelernt war die Bahn nachts, gefahren werden sollte mittags. Hier umgekehrt."""
        import shutil
        import tempfile
        autos = [[1, .30, 0, 0], [2, .75, 1, 0]]
        with tempfile.TemporaryDirectory() as ordner:
            t = os.path.join(HIER, 'testdaten')
            shutil.copy(os.path.join(t, 'bahn-aussehen-tag.npz'), os.path.join(ordner, auge.BILDER[0]))
            shutil.copy(os.path.join(t, 'sim-aussehen-sauber.npz'), os.path.join(ordner, auge.BILDER[1]))
            a = self.auge_()
            a.gemerkt, a.aussehen = os.path.join(ordner, 'kamera.json'), plan.Aussehen(os.path.join(ordner, auge.BILDER[0]))
            self.verschiebe(a, autos, 5.0)
            self.assertEqual(os.path.basename(a.aussehen.datei), auge.BILDER[1])
            self.assertEqual(sorted((round(x.s, 1), x.gleis) for x in a.v.namenlos if x.menge > 7), [(.3, 0), (.7, 1)])


class LichtOderMensch(unittest.TestCase):
    """27.12.2026 im dunklen Zimmer: Das Licht von Hellblau an der Wand galt als Mensch, und alle Autos hielten 37 Mal an."""
    def bild(self, fleck=None, farbe=(0, 0, 0)):
        b = np.full((360, 480, 3), (60, 75, 90), np.float32)                 # Lampenlicht: rötlich
        if fleck is not None:
            y, x = np.mgrid[:360, :480]
            b += np.clip(1.4 - np.hypot(x - fleck[0], y - fleck[1]) / 60, 0, 1)[..., None] * np.float32(farbe)
        return np.clip(b, 0, 255).astype(np.uint8)

    def sieht(self, farbe, dauer=20):
        l = schiene.Leute()
        for _ in range(20): l.nimm(self.bild())
        return [l.nimm(self.bild((200, 100), farbe)) is not None for _ in range(dauer)], l

    def test_unterscheidet_scheinwerfer_und_beine(self):
        self.assertFalse(any(self.sieht((90, 70, 50))[0]))                   # Scheinwerfer: heller und bläulich
        self.assertTrue(all(self.sieht((-50, -60, -70))[0]))                 # dunkle Hose
        self.assertTrue(all(self.sieht((40, 70, 110))[0]))                   # Hand, heller Ärmel

    def test_licht_geht_wieder_weg(self):
        """Stand das Licht länger an der Wand, sah die Wand danach zu dunkel aus und galt wieder als Mensch."""
        _, l = self.sieht((90, 70, 50), 260)
        self.assertFalse(any(l.nimm(self.bild()) is not None for _ in range(30)))


class Filter(unittest.TestCase):
    def test_bremst_nicht_auf_der_stelle(self):
        """Eine falsche Messung 13 cm dahinter wirft den Ort kaum zurück."""
        h = schiene.Annahme(0, .1, 1.0, 0.0)
        L, s = 8.85, .1
        for i in range(1, 26):
            s += .04 / L
            h.weiter(.04 * i, None, L)
            h.miss(.04 * i, s, L)
        vor = h.v
        h.weiter(1.04, None, L)
        self.assertGreater(((s - .13 / L) - h.s) ** 2 * L * L / (h.pss + schiene.UNRUHE ** 2), 4)      # mehr als zwei Standardabweichungen daneben
        self.assertAlmostEqual(vor, 1.0, delta=.1)

    def test_rollt_aus(self):
        h = schiene.Annahme(0, .1, 1.0, 0.0)
        for i in range(1, 50):
            h.weiter(.04 * i, 0.0, 8.85)
        self.assertLess(h.v, .05)
        self.assertLess((h.s - .1) * 8.85, .45)


if __name__ == '__main__':
    unittest.main()
