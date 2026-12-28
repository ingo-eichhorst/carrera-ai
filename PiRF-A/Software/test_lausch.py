"""Mitlesen ohne Funk: nachgebaute Pakete im Rauschen.   python3 -m unittest -v test_lausch"""
import io
import random
import unittest
from unittest.mock import patch

import lausch
import pirf
import zerlege as z

ADR = bytes.fromhex('a7315c9e42')


def luft(nutzdaten, zufall, adresse=ADR, enhanced=False, lage=0, breite=16):
    """32 Byte, wie sie das Funkmodul liefert: ab Adresse, `lage` Bits verschoben (-1: erstes Bit fehlt), dahinter Rauschen."""
    v, n = int.from_bytes(adresse, 'big'), 8 * len(adresse)
    if enhanced:
        v, n = v << 9 | len(nutzdaten) << 3 | zufall.randrange(4) << 1, n + 9
    v, n = v << 8 * len(nutzdaten) | int.from_bytes(nutzdaten, 'big'), n + 8 * len(nutzdaten)
    v, n = v << breite | z.crc_bits(v, n, breite), n + breite
    if lage > 0:
        v |= zufall.getrandbits(lage) << n
        n += lage
    elif lage < 0:
        n -= 1
        v &= (1 << n) - 1
    v = v << 256 - n | zufall.getrandbits(256 - n)
    return v.to_bytes(32, 'big')


class Zerlegen(unittest.TestCase):
    def setUp(self):
        self.r = random.Random(4)

    def test_crc_pruefwerte(self):
        n = int.from_bytes(b'123456789', 'big')
        self.assertEqual(z.crc_bits(n, 72), 0x29b1)             # bekannter Prüfwert CRC-16/CCITT-FALSE
        c = 0xff
        for b in b'123456789':
            c = z.TABELLE[8][c ^ b]
        self.assertEqual(z.crc_bits(n, 72, 8), c)

    def test_alle_lagen_und_arten(self):
        for enhanced in (False, True):
            for lage in range(-1, 8):
                roh = luft(b'\x01\x02\x03\x04\x05', self.r, enhanced=enhanced, lage=lage)
                f = [k[:3] for k in z.kandidaten(roh) if k[3][:5] == ADR]
                self.assertIn(('enhanced', 16, 11) if enhanced else ('einfach', 16, 10), f, lage)

    def test_trennt_die_formate(self):
        for enhanced in (False, True):
            t = [(i, 50, luft(bytes([i, 3, 0, i * 7 & 255]), self.r, enhanced=enhanced)) for i in range(20)]
            g = z.suche(t)
            self.assertEqual([(s[0], len(l)) for s, l in g.items()], [('enhanced' if enhanced else 'einfach', 20)])

    def test_nullen_nach_dem_sendeende(self):
        t = []
        for i in range(12):
            roh = int.from_bytes(luft(bytes([i, 3, 0, i * 7 & 255]), self.r), 'big')
            t.append((i, 50, (roh >> 168 << 168).to_bytes(32, 'big')))     # 9 Byte + CRC = 88 Bit, dahinter nur Nullen
        self.assertEqual([(s[0], s[2], len(l)) for s, l in z.suche(t).items()], [('einfach', 9, 12)])

    def test_findet_absender_im_rauschen(self):
        t = [(i, 50, self.r.randbytes(32)) for i in range(3000)]
        t += [(i, 54, luft(bytes([0x10, i, 0, 7]), self.r, lage=self.r.choice((-1, 0)))) for i in range(6)]
        self.r.shuffle(t)
        g = z.suche(t)
        self.assertEqual([s[3] for s in g], [ADR[:3]])          # genau einer, kein Zufallstreffer
        self.assertEqual(len(next(iter(g.values()))), 6)

    def test_nur_rauschen(self):
        self.assertFalse(z.suche([(i, 50, self.r.randbytes(32)) for i in range(4000)]
                                 + [(i, 50, b) for i in range(50) for b in (bytes(32), b'\xaa' * 32, b'\xff' * 32)]))


class FakeRadio:
    """Register und FIFO; zählt, ob je gesendet würde."""
    def __init__(self, pakete):
        self.reg, self.fifo, self.befehle, self.an = {}, list(pakete), [], False

    def xfer2(self, a):
        op, d = a[0], bytes(a[1:])
        self.befehle.append(op)
        st = 0x40 | 1 << 1 if self.fifo and self.an else 0x0e
        if 0x20 <= op < 0x40:
            self.reg[op & 31] = d
        elif op < 0x20:
            return [st, *self.reg.get(op, b'\0')]
        elif op == pirf.READ_RX:
            return [st, *self.fifo.pop(0)]
        return [st, *bytes(len(d))]

    def on(self): self.an = True
    def off(self): self.an = False
    is_active = False


class Lauschen(unittest.TestCase):
    def test_sammelt_und_sendet_nie(self):
        f = FakeRadio([bytes([i]) * 32 for i in range(5)])
        r = pirf.Radio(f, f, f)
        lausch.vorbereiten(r, 250)
        self.assertEqual((f.reg[pirf.SETUP_AW], f.reg[pirf.EN_AA], f.reg[pirf.RF_SETUP]), (b'\0', b'\0', b'\x20'))
        self.assertEqual(f.reg[pirf.CONFIG], b'\x03')           # an, Empfang, keine Prüfsumme
        aus = io.StringIO()
        self.assertEqual(lausch.lausche(r, [50, 54], .05, .02, aus), 5)
        self.assertEqual([x[2] for x in z.lies(aus.getvalue().splitlines())], [bytes([i]) * 32 for i in range(5)])
        self.assertFalse(f.an)
        self.assertNotIn(pirf.WRITE_TX, f.befehle)


if __name__ == '__main__':
    unittest.main()
