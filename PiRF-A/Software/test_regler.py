"""Virtueller Regler ohne Funk.   python3 -m unittest -v test_regler"""
import contextlib
import glob
import io
import os
import time
import types
import unittest
from unittest.mock import patch

import folge as f
import pirf as p
import regler as g

MESSUNGEN = glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'Messungen', '*folge*.txt'))


class Paket(unittest.TestCase):
    def test_gleich_wie_jeder_echte_regler(self):
        n = 0
        for datei in MESSUNGEN:
            with open(datei) as z:
                for d in (bytes.fromhex(x.split()[2]) for x in z):
                    if d[:3] == f.REGLER:
                        self.assertEqual(g.paket(d[3], d[6], d[5] == 0), d)
                        n += 1
        self.assertGreater(n, 4000)

    def test_grenzen(self):
        for nr, gas in ((6, 0), (-1, 0), (0, 128), (0, -1)):
            self.assertRaises(ValueError, g.paket, nr, gas, False)

    def test_zeitfenster(self):
        for nr in range(6):                 # ganz im eigenen Fenster und vor dem nächsten Beacon
            self.assertAlmostEqual(g.versatz(nr) + g.SENDEDAUER, .00293 + nr * .0020175)
        self.assertLess(g.versatz(5) + g.SENDEDAUER + g.ZU_SPAET, .0145)


class Befehl(unittest.TestCase):
    def setUp(self):
        self.r, self.w = os.pipe()
        self.b = g.Befehle(self.r, 40)
        self.addCleanup(os.close, self.r)

    def test_letzter_befehl_grenze_und_ausfall(self):
        self.assertEqual(self.b.lies(0), (0, False))
        os.write(self.w, b'10 0\n20 1\n3')
        self.assertEqual(self.b.lies(1), (20, True))
        os.write(self.w, b'5 0\nquatsch\n200 0\n')          # „35 0“; Ungültiges zählt nicht
        self.assertEqual(self.b.lies(1.05), (35, False))
        os.write(self.w, b'127 0\n')
        self.assertEqual(self.b.lies(1.1), (40, False))     # Obergrenze
        self.assertEqual(self.b.lies(1.19), (40, False))
        self.assertEqual(self.b.lies(1.21), (0, False))     # nichts Frisches: Gas weg
        os.write(self.w, b'30 0\n')
        os.close(self.w)
        self.assertEqual(self.b.lies(1.3), (0, False))      # Mac weg: Gas weg
        self.assertTrue(self.b.ende)


class Bahn:
    """Funkmodul an einer Bahn, die alle 16 ms einen Beacon sendet; merkt sich, was wann gesendet wurde."""
    is_active = False

    def __init__(self):
        self.reg, self.start, self.naechster, self.gesendet, self.inhalt, self.an = {}, time.monotonic(), 0, [], None, False

    def on(self):
        self.an = True
        if not self.reg[p.CONFIG][0] & 1:
            self.gesendet.append((time.monotonic() - self.start, self.inhalt))

    def off(self): self.an = False

    def xfer2(self, a):
        op, d, st = a[0], bytes(a[1:]), 0x0e
        if 0x20 <= op < 0x40:
            self.reg[op & 31] = d
        elif op == p.WRITE_TX:
            self.inhalt = d
        elif op == p.READ_RX:
            self.naechster = max(self.naechster + .016, time.monotonic() - self.start)
            k = f.BEACON + bytes([20, 30, 40, 50])
            return [0x40, *k, sum(k[2:]) & 255, 0, 0]
        if self.reg.get(p.CONFIG, b'\1')[0] & 1:
            st = 0x40 if self.an and time.monotonic() - self.start >= self.naechster else 0x0e
        else:
            st |= 0x20
        return [st, *bytes(len(d))]


class Ausfall(unittest.TestCase):
    def test_stille_dann_nur_gas_null(self):
        b = Bahn()
        r = p.Radio(b, b, b)
        r.write(p.CONFIG, p.CRC16 | p.PWR_UP | p.PRIM_RX)
        immer = types.SimpleNamespace(ende=False, lies=lambda jetzt: (40, False))
        def genau(dauer):                   # sleep() auf dem Mac verschläft Sendefenster, auf dem Pi nicht
            ende = time.monotonic() + dauer
            while time.monotonic() < ende:
                pass
        with contextlib.redirect_stdout(io.StringIO()) as aus, patch.object(g, 'sleep', genau):
            g.fahre(r, immer, 4, 30, stumm=(.5, .5))
        self.assertEqual(aus.getvalue().split('\n'), ['STUMM', 'GAS 0', ''])
        vorher = [d for t, d in b.gesendet if t < .49]
        nachher = [d for t, d in b.gesendet if t > 1.02]
        self.assertFalse([t for t, _ in b.gesendet if .53 < t < .98])
        self.assertGreater(min(len(vorher), len(nachher)), 10)
        self.assertEqual(set(vorher), {g.paket(4, 40, False)})
        self.assertEqual(set(nachher), {g.paket(4, 0, False)})
        self.assertFalse(b.an)


if __name__ == '__main__':
    unittest.main()
