"""Test des Rundenzählers ohne Bahn: eine nachgebildete Control Unit an einem Pseudo-Terminal (wie ein USB-Port).

  .venv/bin/python -m unittest -v test_runden
"""
import csv
import io
import os
import threading
import tty
import unittest

from carreralib import ControlUnit, protocol

import runden


class FalscheCU(threading.Thread):
    """Antwortet wie eine Control Unit: '"Befehl$' rein, 'Antwort$' raus (19200 Baud, Text)."""

    def __init__(self, fd, ereignisse):
        super().__init__(daemon=True)
        self.fd, self.ereignisse, self.befehle = fd, list(ereignisse), []

    @staticmethod
    def status():
        return protocol.pack('cc8YYYBYC', b'?', b':', *[14] * 6, 0, 0, 0, 6, 0, 8)

    def antwort(self, cmd):
        if cmd == b'0':
            return protocol.pack('c4sC', b'0', b'5337')
        if cmd == b'?':
            if self.ereignisse:
                adr, ts, sektor = self.ereignisse.pop(0)
                return protocol.pack('cYIYC', b'?', adr, ts, sektor)
            return self.status()
        return cmd[:1]  # '=', 'J', 'T': Quittung mit dem Befehlsbuchstaben

    def run(self):
        puffer = b''
        while True:
            try:
                b = os.read(self.fd, 64)
            except OSError:
                return
            if not b:
                return
            puffer += b
            while b'$' in puffer:
                msg, puffer = puffer.split(b'$', 1)
                cmd = msg[msg.index(b'"') + 1:]
                self.befehle.append(cmd[:1])
                os.write(self.fd, self.antwort(cmd) + b'$')


class TestRunden(unittest.TestCase):
    def test_runden_ueber_pty(self):
        master, slave = os.openpty()
        tty.setraw(master)
        # Adresse in der CU ist Auto+0 (poll() zieht 1 ab, runden.py zählt wieder 1 dazu)
        ev = [(1, 1000, 1), (2, 1100, 1),
              (1, 9500, 1), (1, 9500, 1),  # doppelt gemeldet: zählt einmal
              (2, 9900, 2),                # Check Lane: keine Runde
              (2, 9800, 1), (1, 17300, 1), (2, 18600, 1)]
        # Eine alte Durchfahrt liegt noch in der CU: runden.py verwirft sie (fragt bis zum ersten Status)
        cu_sim = FalscheCU(master, [(5, 300, 1)])
        cu_sim.start()
        cu = ControlUnit(os.ttyname(slave), timeout=2.0)
        try:
            self.assertEqual(cu.version(), '5337')
            buf, aus = io.StringIO(), io.StringIO()
            w = csv.writer(buf)
            # Die Rennereignisse kommen erst nach dem Zurücksetzen der Uhr
            orig_reset = cu.reset

            def reset():
                orig_reset()
                cu_sim.ereignisse = list(ev)
            cu.reset = reset
            z = runden.zaehlen(cu, w, aus, ende=lambda z: sum(z.runden.values()) >= 4)
        finally:
            cu.close()
            os.close(slave)
            os.close(master)
        self.assertEqual(z.runden, {1: 2, 2: 2})
        self.assertEqual(z.beste, {1: 7800, 2: 8700})
        zeilen = list(csv.reader(io.StringIO(buf.getvalue())))
        self.assertEqual([(r[1], r[2], r[3]) for r in zeilen],
                         [('1', '1', '8.500'), ('2', '1', '8.700'), ('1', '2', '7.800'), ('2', '2', '8.800')])
        self.assertIn('=', [c.decode() for c in cu_sim.befehle])
        self.assertIn('Bestzeit', aus.getvalue())

    def test_zaehler(self):
        z = runden.Zaehler()
        self.assertIsNone(z.durchfahrt(3, 500))
        self.assertEqual(z.durchfahrt(3, 6500), (1, 6000, 6000))
        self.assertEqual(z.durchfahrt(3, 12000), (2, 5500, 5500))
        self.assertEqual(z.durchfahrt(3, 19000), (3, 7000, 5500))


if __name__ == '__main__':
    unittest.main()
