#!/usr/bin/env python3
"""Läuft auf dem Pi: liest nRF24-Pakete unbekannter Absender mit und sendet nie. Ausgabe je Treffer: Zeit in ms, Kanal, Pipe, 32 Byte hex.

Trick (Travis Goodspeed): 2 Byte „Adresse“ aus Rauschen und Präambel, Prüfsumme aus. Die echte Adresse steht dann am Anfang der Nutzdaten.
Das liefert viel Rauschen und verpasst viele Pakete; zerlege.py sucht auf dem Mac die echten heraus."""
import argparse
import sys
from time import monotonic, sleep

import pirf as p

RX_ADDR_P1, RX_PW_P1 = 11, 18
# Pipe 0: Einsen vor 0x55, Pipe 1: Nullen vor 0x55, Pipe 2: Nullen vor 0xAA (teilt das obere Byte mit Pipe 1)
ADRESSEN = ((p.RX_ADDR_P0, b'\x55\xff'), (RX_ADDR_P1, b'\x55\x00'), (RX_ADDR_P1 + 1, b'\xaa'))


def vorbereiten(r, rate):
    r.ce.off()
    r.set_checked(p.CONFIG, 0)              # aus, keine Prüfsumme
    r.set_checked(p.EN_AA, 0)               # nie antworten
    r.set_checked(p.SETUP_AW, 0)            # laut Datenblatt ungültig: 2 Byte Adresse
    r.set_checked(p.EN_RXADDR, 0b111)
    for i, (reg, adresse) in enumerate(ADRESSEN):
        r.write(reg, adresse)
        r.set_checked(p.RX_PW_P0 + i, 32)
    r.rate(rate)
    r.set_checked(p.CONFIG, p.PWR_UP | p.PRIM_RX)
    sleep(.005)


def lausche(r, kanaele, sekunden, wechsel, aus):
    """Sammelt Pakete, wechselt alle `wechsel` Sekunden den Kanal. Liefert die Zahl der Treffer."""
    start, treffer, i = monotonic(), 0, 0
    try:
        while monotonic() - start < sekunden:
            kanal = kanaele[i % len(kanaele)]
            i += 1
            r.ce.off()
            r.write(p.RF_CH, kanal)
            r.cmd(p.FLUSH_RX)
            r.write(p.STATUS, 0x70)
            r.ce.on()
            ende = min(monotonic() + wechsel, start + sekunden)
            while monotonic() < ende:
                status = r.cmd(p.NOP)[0]
                pipe = status >> 1 & 7
                if pipe > 5:                # FIFO leer
                    sleep(.0002)
                    continue
                daten = r.cmd(p.READ_RX, bytes([p.NOP] * 32))[1:]
                r.write(p.STATUS, 0x40)
                aus.write('%.1f %d %d %s\n' % ((monotonic() - start) * 1000, kanal, pipe, daten.hex()))
                treffer += 1
    finally:
        r.ce.off()
    return treffer


def kanalliste(s):
    k = [int(x) for x in s.split(',')]
    if not k or not all(0 <= x <= 83 for x in k):
        raise argparse.ArgumentTypeError('Kanäle 0 bis 83, z. B. 50,54,58')
    return k


def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--rate', type=int, choices=p.RATES, default=250)
    cli.add_argument('--kanaele', type=kanalliste, default=[50, 54, 58, 60, 62, 64, 66])
    cli.add_argument('--sekunden', type=p.bounded(1, 3600), default=30)
    cli.add_argument('--wechsel', type=float, default=1.0, help='Sekunden je Kanal')
    a = cli.parse_args(args)
    with p.hardware() as r:
        r.spi.max_speed_hz = 4_000_000
        vorbereiten(r, a.rate)
        n = lausche(r, a.kanaele, a.sekunden, a.wechsel, sys.stdout)
        r.set_checked(p.SETUP_AW, 3)
    print('%d Treffer in %d s, %d kbit/s' % (n, a.sekunden, a.rate), file=sys.stderr)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ImportError, ValueError, RuntimeError) as e:
        print('lausch • %s' % e, file=sys.stderr)
        sys.exit(2)
