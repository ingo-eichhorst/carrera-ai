#!/usr/bin/env python3
"""Läuft auf dem Pi: folgt den Kanalsprüngen des Wireless+-Empfängers und schreibt alle Pakete mit. Sendet nie.

Ausgabe je Paket: Zeit in ms, Kanal, 10 Byte Inhalt hex. Gemessen am 25.12.2026, 250 kbit/s, CRC-16, Adresse 88 0f 4e:
  Beacon  53 54 07 k1 k2 k3 k4 q 00 00     nächste vier Kanäle
  Regler  53 52 07 nr ?  ?  ?  q 00 00     nr = Fahreradresse − 1; q = Quersumme der fünf Bytes davor"""
import argparse
import collections
import sys
from time import monotonic, sleep

import pirf as p

ADRESSE = bytes.fromhex('880f4e')       # Reihenfolge in der Luft; das Register will sie umgekehrt
LAENGE, RAHMEN, SPIEL = 10, .016, .001
BEACON, REGLER = b'\x53\x54\x07', b'\x53\x52\x07'


def gueltig(d):
    return len(d) == LAENGE and d[:3] in (BEACON, REGLER) and sum(d[2:7]) & 255 == d[7]


class Folger:
    """Reine Logik: Auf welchem Kanal muss der Empfänger gerade hören?"""

    def __init__(self, suchkanal=50):
        self.kanal = self.suchkanal = suchkanal
        self.plan = collections.deque()     # (Zeit des Beacons, Kanal); vorn steht der, auf den wir warten
        self.beacons = self.verpasst = self.verloren = self.vorschau_ok = self.vorschau_falsch = 0

    def beacon(self, zeit, kanaele):
        erwartet = [k for _, k in list(self.plan)[1:]] if self.plan else []
        if erwartet:
            gleich = erwartet == list(kanaele[:len(erwartet)])
            self.vorschau_ok += gleich
            self.vorschau_falsch += not gleich
        self.beacons += 1
        self.plan = collections.deque((zeit + RAHMEN * (i + 1), k) for i, k in enumerate(kanaele))
        self.kanal = kanaele[0]

    def takt(self, zeit):
        """Ist der erwartete Beacon ausgeblieben, zum nächsten angekündigten Kanal weitergehen."""
        while self.plan and zeit > self.plan[0][0] + SPIEL:
            self.plan.popleft()
            self.verpasst += 1
            if self.plan:
                self.kanal = self.plan[0][1]
            else:
                self.kanal = self.suchkanal
                self.verloren += 1


def vorbereiten(r):
    r.ce.off()
    r.set_checked(p.CONFIG, p.CRC16)
    r.set_checked(p.EN_AA, 0)               # nie antworten
    r.set_checked(p.SETUP_AW, 1)            # 3 Byte Adresse
    r.set_checked(p.EN_RXADDR, 1)
    r.write(p.RX_ADDR_P0, ADRESSE[::-1])
    r.set_checked(p.RX_PW_P0, LAENGE)
    r.rate(250)
    r.set_checked(p.CONFIG, p.CRC16 | p.PWR_UP | p.PRIM_RX)
    sleep(.005)


def empfange(r, f, sekunden, aus):
    start, eingestellt = monotonic(), None
    try:
        while (jetzt := monotonic()) - start < sekunden:
            f.takt(jetzt)
            if f.kanal != eingestellt:
                r.ce.off()
                r.write(p.RF_CH, f.kanal)
                eingestellt = f.kanal
                r.ce.on()
            if r.cmd(p.NOP)[0] >> 1 & 7:    # 7 = FIFO leer, 0 = Paket auf Pipe 0
                sleep(.0001)
                continue
            d = r.cmd(p.READ_RX, bytes([p.NOP] * LAENGE))[1:]
            r.write(p.STATUS, 0x40)
            jetzt = monotonic()
            aus.write('%.2f %d %s\n' % ((jetzt - start) * 1000, eingestellt, d.hex()))
            if gueltig(d) and d[:3] == BEACON and all(k <= 83 for k in d[3:7]):
                f.beacon(jetzt, d[3:7])
    finally:
        r.ce.off()


def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--sekunden', type=p.bounded(1, 3600), default=20)
    a = cli.parse_args(args)
    f = Folger()
    with p.hardware() as r:
        r.spi.max_speed_hz = 4_000_000
        vorbereiten(r)
        empfange(r, f, a.sekunden, sys.stdout)
        r.set_checked(p.SETUP_AW, 3)
    print('Beacons %d von etwa %d • verpasst %d • neu gesucht %d • Vorschau richtig %d, falsch %d'
          % (f.beacons, a.sekunden / RAHMEN, f.verpasst, f.verloren, f.vorschau_ok, f.vorschau_falsch), file=sys.stderr)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ImportError, ValueError, RuntimeError) as e:
        print('folge • %s' % e, file=sys.stderr)
        sys.exit(2)
