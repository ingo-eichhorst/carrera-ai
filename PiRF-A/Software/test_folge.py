"""Kanalfolge ohne Funk.   python3 -m unittest -v test_folge"""
import unittest

import folge as f


class Folge(unittest.TestCase):
    def test_echte_pakete_sind_gueltig(self):
        for h in ('5354072a261e0e830000', '53520700000100080000', '535207040001000c0000'):
            self.assertTrue(f.gueltig(bytes.fromhex(h)))
        self.assertFalse(f.gueltig(bytes.fromhex('5354072a261e0e840000')))

    def test_springt_mit_und_ueberbrueckt_luecken(self):
        x = f.Folger()
        x.beacon(0, [42, 38, 30, 14])
        self.assertEqual(x.kanal, 42)
        x.takt(.0165); self.assertEqual(x.kanal, 42)        # noch im Spielraum
        x.takt(.0171); self.assertEqual(x.kanal, 38)        # Beacon verpasst
        x.beacon(.032, [30, 14, 60, 62])
        self.assertEqual((x.kanal, x.vorschau_ok, x.vorschau_falsch, x.verpasst), (30, 1, 0, 1))

    def test_sucht_neu_nach_vier_luecken(self):
        x = f.Folger(50)
        x.beacon(0, [42, 38, 30, 14])
        x.takt(.1)
        self.assertEqual((x.kanal, x.verpasst, x.verloren, len(x.plan)), (50, 4, 1, 0))


if __name__ == '__main__':
    unittest.main()
