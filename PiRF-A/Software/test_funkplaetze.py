"""Mehrere virtuelle Regler ohne Funk.   python3 -m unittest -v test_funkplaetze"""
import collections
import os
import time
import unittest
from unittest.mock import patch

import folge as f
import funkplaetze as m
import pirf as p
import regler as g
from test_regler import Bahn


def genau(dauer):                       # sleep() auf dem Mac verschläft Sendefenster, auf dem Pi nicht
    ende = time.monotonic() + dauer
    while time.monotonic() < ende:
        pass


class EingangTest(unittest.TestCase):
    def setUp(self):
        r, self.w = os.pipe()
        self.e = m.Eingang(r, 100, 0)
        self.addCleanup(os.close, r)

    def test_zeilen(self):
        self.assertEqual(self.e.lies(0), {})
        os.write(self.w, b'5 40 0\n2 10 1 5 127 0\n3 5')
        self.assertEqual(self.e.lies(1), {1: (10, True), 4: (100, False)})      # neueste ganze Zeile, Obergrenze 100
        os.write(self.w, b'0 1\nquatsch\n7 10 0\n1 128 0\n1 2\n')               # „3 50 1“, danach nur Ungültiges
        self.assertEqual(self.e.lies(1.1), {2: (50, True)})
        self.assertEqual(self.e.lies(1.29), {2: (50, True)})
        self.assertEqual(self.e.lies(1.31), {2: (0, False)})                    # nichts Frisches: Gas weg
        self.assertEqual((self.e.lies(1.5), self.e.luecken), ({2: (0, False)}, 1))
        os.write(self.w, b'\n')
        self.assertEqual(self.e.lies(2), {})
        self.assertFalse(self.e.mac_weg(6.9))
        self.assertTrue(self.e.mac_weg(7.1))
        os.write(self.w, b'1 90 0\n')
        os.close(self.w)
        self.assertEqual(self.e.lies(7.2), {0: (0, False)})                     # Mac hat aufgelegt
        self.assertTrue(self.e.mac_weg(7.2))


class BelegungTest(unittest.TestCase):
    def setUp(self):
        self.b = m.Belegung()

    def test_erst_hoeren_dann_senden_dann_ausklingen(self):
        w = {4: (40, True)}
        self.b.beacon(0)
        self.assertEqual(self.b.waehle(1.4, w), [])
        self.b.beacon(1.5)
        self.assertEqual(self.b.waehle(1.6, w), [(4, 40, True)])
        self.assertEqual(self.b.waehle(1.9, {}), [(4, 0, False)])
        self.assertEqual(self.b.waehle(2.2, {}), [])
        self.b.beacon(9)                                                        # Bahn war weg: neu hinhören
        self.assertEqual(self.b.waehle(9.1, w), [])

    def test_echter_handregler_hat_vorrang(self):
        self.b.beacon(0)
        self.b.beacon(1.9)
        w = {1: (30, False), 4: (40, False)}
        self.b.gehoert[4] = 2
        self.assertEqual(self.b.waehle(2.1, w), [(1, 30, False)])
        self.assertEqual(self.b.echt(2.1), [4])
        self.assertEqual(self.b.waehle(7.1, w), [(1, 30, False), (4, 40, False)])


class Lauf(unittest.TestCase):
    def lauf(self, bahn, zeilen, dauer):
        """zeilen(Sekunde) liefert die Zeile, die der Mac gerade schickt; danach legt er auf."""
        lesen, schreiben = os.pipe()
        self.addCleanup(os.close, lesen)
        start, e, berichte = time.monotonic(), m.Eingang(lesen, 127, time.monotonic()), []
        echt_lies, offen = e.lies, [True]

        def lies(jetzt):
            t = jetzt - start
            if t < dauer:
                os.write(schreiben, zeilen(t))
            elif offen[0]:
                offen[0] = False
                os.close(schreiben)
            return echt_lies(jetzt)
        e.lies = lies
        r = p.Radio(bahn, bahn, bahn)
        r.write(p.CONFIG, p.CRC16 | p.PWR_UP | p.PRIM_RX)
        with patch.object(g, 'sleep', genau), patch.object(m, 'sleep', genau), patch.object(m, 'ERST_HOEREN', .3):
            m.fahre(r, e, berichte.append)
        self.assertFalse(bahn.an)
        return berichte

    def test_zwei_plaetze_im_eigenen_zeitfenster(self):
        b = Bahn()
        berichte = self.lauf(b, lambda t: b'1 40 0 2 90 1\n' if t < 1 else b'2 90 1\n', 2)
        n = collections.Counter(d for _, d in b.gesendet)
        self.assertFalse([t for t, _ in b.gesendet if t < .3])
        self.assertEqual(set(n), {g.paket(0, 40, False), g.paket(1, 90, True), g.paket(0, 0, False), g.paket(1, 0, False)})
        self.assertGreater(n[g.paket(1, 90, True)], 70)
        self.assertGreater(n[g.paket(1, 0, False)], 10)                         # am Ende Gas weg, nicht einfach still
        abstand = [t2 - t1 for (t1, d1), (t2, d2) in zip(b.gesendet, b.gesendet[1:]) if (d1[3], d2[3]) == (0, 1) and t2 - t1 < .01]
        self.assertAlmostEqual(sorted(abstand)[len(abstand) // 2], g.FENSTER, delta=.0001)
        self.assertIn([1, 2], [x['sendet'] for x in berichte])
        x = berichte[1]                                                         # Zahlen für die Fehlersuche
        self.assertGreater(x['beacons'], 20)
        self.assertGreater(x['pakete'], x['beacons'])                           # zwei Plätze
        self.assertTrue(0 < x['gas'] <= x['pakete'])
        self.assertTrue(5 < x['pause_ms'] < 60 and x['zeile_ms'] < 60, x)
        self.assertTrue(berichte[-1]['beacon'])

    def test_echter_regler_taucht_auf(self):
        """Ein echter Regler auf Platz 2 ist nur in den stillen Rahmen zu hören und bekommt dann den Platz."""
        class MitRegler(Bahn):
            zaehler = 0

            def xfer2(self, a):
                if a[0] == p.READ_RX:
                    self.zaehler += 1
                    if time.monotonic() - self.start > 1 and self.zaehler % 40 == 0:
                        self.naechster = max(self.naechster + .016, time.monotonic() - self.start)
                        return [0x40, *g.paket(1, 0, False)]
                return super().xfer2(a)
        b = MitRegler()
        berichte = self.lauf(b, lambda t: b'1 40 0 2 90 0\n', 2.4)
        self.assertGreater(len([t for t, d in b.gesendet if d[3] == 1 and t < 1]), 20)
        self.assertFalse([t for t, d in b.gesendet if d[3] == 1 and t > 1.8])
        self.assertGreater(len([t for t, d in b.gesendet if d[3] == 0 and t > 1.8]), 20)
        self.assertEqual(berichte[-1]['echt'], [2])


class Sperre(unittest.TestCase):
    def test_nur_einer(self):
        import tempfile
        with tempfile.NamedTemporaryFile() as t:
            erster = m.allein(t.name, 0)
            self.assertRaises(OSError, m.allein, t.name, 0)
            erster.close()
            m.allein(t.name, 0).close()


if __name__ == '__main__':
    unittest.main()
