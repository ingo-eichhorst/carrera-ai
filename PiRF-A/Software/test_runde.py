"""Testfahrt mit erfundener Bahn.   ../../rundenzaehler/.venv/bin/python -m unittest -v test_runde"""
import types
import unittest

try:
    import runde
    import quelle
    from carreralib import ControlUnit
except ImportError:
    raise unittest.SkipTest('braucht die Umgebung von rundenzaehler/')


class Uhr:
    def __init__(self): self.t = 0.0
    def __call__(self): self.t += .02; return self.t


class Fahrt(unittest.TestCase):
    def bahn(self, autos):
        u = Uhr()
        return u, quelle.DemoCU(saat=1, uhr=u, autos=autos)

    def test_zwei_runden_und_taste_nur_im_fenster(self):
        u, cu = self.bahn({5: (8.0, 0, 0), 1: (6.0, 0, 0)})
        r, spur = types.SimpleNamespace(gas=0, taste=False, puls=0), []
        poll = cu.poll
        cu.poll = lambda: (spur.append((u.t, r.gas, r.taste)), poll())[1]
        z = runde.fahrt(cu, r, 5, 40, uhr=u, sag=lambda s: None)
        self.assertEqual(len(z), 2)
        self.assertEqual((r.gas, r.taste, max(g for _, g, _ in spur)), (0, False, 40))
        gedrueckt = [t for t, _, k in spur if k]
        self.assertAlmostEqual(gedrueckt[-1] - gedrueckt[0], runde.TASTE_BIS * z[0], delta=.2)

    def test_ohne_durchfahrt_gas_weg(self):
        u, cu = self.bahn({1: (6.0, 0, 0)})
        r = types.SimpleNamespace(gas=0, taste=False, puls=0)
        self.assertRaisesRegex(RuntimeError, 'keine Durchfahrt', runde.fahrt, cu, r, 5, 40, uhr=u, sag=lambda s: None)
        self.assertEqual(r.gas, 0)

    def test_ampel_an(self):
        u, cu = self.bahn({5: (8.0, 0, 0)})
        cu.press(ControlUnit.START_ENTER_BUTTON_ID)
        self.assertRaisesRegex(RuntimeError, 'Startampel', runde.fahrt, cu, types.SimpleNamespace(), 5, 40, uhr=u)


class CockpitLesen(unittest.TestCase):
    def test_durchfahrten_und_verbindung(self):
        z = lambda nr, ms: {'nr': nr, 'laeuft_ms': ms}
        s = lambda *zeilen, v='verbunden': {'verbindung': v, 'ampel': 0, 'zeilen': list(zeilen)}
        staende = iter([s(z(5, 90000)), s(z(5, 90000)), s(z(5, 90990)), s(z(5, 40), z(1, None)), s(z(5, 1050), z(1, 10)), s(v='getrennt')])
        zeit = iter(range(100, 200))
        c = runde.Cockpit(hole=lambda: next(staende), uhr=lambda: next(zeit))
        self.assertEqual([getattr(c.poll(), 'address', None) for _ in range(4)], [None, None, 4, 0])
        self.assertRaisesRegex(RuntimeError, 'verloren', c.poll)


if __name__ == '__main__':
    unittest.main()
