"""Tests für den Flugschreiber.   .venv/bin/python -m unittest -v test_aufnahme"""
import os
import tempfile
import unittest

import numpy as np

import aufnahme


class Flugschreiber(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.ordner, self.fertig = ordner.name, []
        self.f = aufnahme.Flugschreiber(self.ordner, lambda name, anlass: self.fertig.append((name, anlass)))
        self.f.kopf = {'kamera': {'p': [1.0] * 7}, 'farben': {2: [1, 2, 3]}}
        self.t = 100.0

    def nimm_auf(self, sekunden):
        ende = self.t + sekunden
        while self.t < ende:
            self.f.bild(self.t, np.full((36, 48, 3), int(self.t) % 200, np.uint8))
            self.t += 1 / 60
        if self.f.schreiber:
            self.f.schreiber.join()

    def test_speichert_die_letzte_minute_und_den_nachlauf(self):
        self.nimm_auf(90)
        self.f.ereignis(self.t, 'linie', 2)
        self.assertTrue(self.f.merke(self.t, 'KI steht Platz 5', 'Blick'))
        self.assertTrue(self.f.merke(self.t + .1, 'mensch im bild'))            # gehört zum selben Vorfall
        self.nimm_auf(3)
        self.assertEqual(self.fertig, [])
        self.nimm_auf(4)
        self.assertEqual(self.fertig[0][1], ['KI steht Platz 5', 'mensch im bild'])
        a = aufnahme.alle(self.ordner)[0]
        self.assertTrue(a.ordner.endswith('-ki-steht-platz-5-mensch-im-bild'))
        zeiten = [t for t, _ in a.bilder()]
        self.assertAlmostEqual(zeiten[-1] - zeiten[0], aufnahme.DAUER, delta=.5)
        self.assertLess(len(zeiten), 32 * aufnahme.DAUER)                       # höchstens gut 30 Bilder je Sekunde
        self.assertEqual(a.daten['ereignisse'][0][1:], ['linie', 2])
        self.assertAlmostEqual(a.daten['ereignisse'][0][0], zeiten[-1] - aufnahme.NACHLAUF, delta=.3)
        self.assertEqual((a.daten['hinweis'], a.daten['farben']), ('Blick', {'2': [1, 2, 3]}))

    def test_nicht_dauernd_aber_von_hand_immer(self):
        self.nimm_auf(2)
        self.assertTrue(self.f.merke(self.t, 'a'))
        self.nimm_auf(6)
        self.assertFalse(self.f.merke(self.t, 'b'))
        self.assertTrue(self.f.merke(self.t, 'von hand', von_hand=True))
        self.nimm_auf(6)
        self.assertEqual(len(self.fertig), 2)

    def test_voller_ordner(self):
        with open(os.path.join(self.ordner, 'gross'), 'wb') as f:
            f.write(b'x' * 5000)
        alt, aufnahme.VOLL = aufnahme.VOLL, 4000
        self.addCleanup(setattr, aufnahme, 'VOLL', alt)
        self.assertFalse(self.f.merke(self.t, 'a'))
        self.assertTrue(self.f.merke(self.t, 'a', von_hand=True))


if __name__ == '__main__':
    unittest.main()
