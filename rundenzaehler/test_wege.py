"""Prüft die Wege an den Start (wege.py): .venv/bin/python -m unittest test_wege"""
import random
import unittest

import plaetze
import wege

L, WEICHEN = 8.8485, [.1447, .3321]
START = [((-m / L) % 1, g) for g, m in plaetze.STARTPLAETZE[:4]]


def weit(a, b):
    return abs((a - b + .5) % 1 - .5) * L


class Wege(unittest.TestCase):
    def setUp(self):
        self.netz = wege.Netz(L, WEICHEN)

    def pruefe(self, orte, plan):
        """Fährt den Plan nach: Jeder Weg ist frei, und am Ende steht auf jedem Startplatz eins."""
        orte = dict(orte)
        for nr, ziel in plan:
            andere = [o for n, o in orte.items() if n != nr]
            w = self.netz.weg(orte[nr], ziel, andere)
            self.assertIsNotNone(w, (nr, ziel, orte))
            weg, spur, bei = 0.0, orte[nr][1], orte[nr][0]
            for ort, neu in [*w[1], (ziel[0], None)]:                   # Stück für Stück: Auf der Spur steht niemand
                bis = (ort - bei) % 1 * L if weg or w[0] < L else (ort - bei) % 1 * L
                if neu is None:
                    bis = w[0] - weg
                for s, g in andere:
                    d = (s - bei) % 1 * L
                    self.assertFalse(g == spur and .01 < d < bis + .1, (nr, ziel, w, orte))
                weg, bei = weg + bis, ort
                spur = spur if neu is None else neu
            self.assertEqual(spur, ziel[1])
            orte[nr] = ziel
        for z in START[:len(orte)]:
            self.assertEqual(sum(g == z[1] and weit(s, z[0]) < wege.STEHT_DORT for s, g in orte.values()), 1, (z, orte))

    def test_geradeaus(self):
        meter, wechsel, _ = self.netz.weg((.5, 1), (.9, 1), [])
        self.assertAlmostEqual(meter, .4 * L, 3)
        self.assertEqual(wechsel, [])

    def test_am_hindernis_vorbei(self):
        """Auf der eigenen Spur steht eins im Weg: an der Weiche hinüber"""
        meter, wechsel, _ = self.netz.weg((.05, 1), (.9, 1), [(.2, 1)])
        self.assertEqual([g for _, g in wechsel], [-1, 1])

    def test_kein_weg(self):
        self.assertIsNone(self.netz.weg((.5, 1), (.9, 1), [(.7, 1)]))     # davor kommt keine Weiche mehr

    def test_richtige_stelle_falsche_spur(self):
        """27.12.2026 in der Simulation: Das Auto stand innen neben seinem Platz und hielt sich für angekommen"""
        meter, wechsel, _ = self.netz.weg((.987, -1), (.975, 1), [])
        self.assertGreater(meter, .9 * L)
        self.assertEqual(len(wechsel), 1)

    def test_wer_richtig_steht_bleibt(self):
        orte = dict(zip((1, 2, 5, 6), START))
        self.assertEqual(self.netz.plan(orte, START, plaetze.PARKEN), [])
        orte = {n: ((s + .1 / L) % 1, g) for n, (s, g) in orte.items()}     # 10 cm daneben zählt noch
        self.assertEqual(self.netz.plan(orte, START, plaetze.PARKEN), [])

    def test_unfall_vom_27_dezember(self):
        """Weiß (5) stand außen bei .904, Rot (2) kam von hinten: Erst fährt Weiß, dann die anderen."""
        orte = {5: (.904, -1), 6: (.60, 1), 2: (.45, 1), 1: (.30, -1)}
        plan = self.netz.plan(orte, START, plaetze.PARKEN)
        self.assertEqual(plan[0][0], 5)
        self.pruefe(orte, plan)

    def test_viele_ausgangslagen(self):
        z, ohne = random.Random(27), 0
        for _ in range(250):
            orte = {}
            while len(orte) < 4:
                o = (z.random(), z.choice((1, -1)))
                if all(o[1] != g or weit(o[0], s) > .2 for s, g in orte.values()) and not any(-.2 < ((o[0] - w + .5) % 1 - .5) * L < .4 for w in WEICHEN):
                    orte[(1, 2, 5, 6)[len(orte)]] = o
            plan = self.netz.plan(orte, START, plaetze.PARKEN)
            if plan is None:
                ohne += 1
            else:
                self.pruefe(orte, plan)
        self.assertLess(ohne, 8)                                        # in seltenen Lagen blockieren sich alle: Dann sagt das Programm es


if __name__ == '__main__':
    unittest.main()
