#!/usr/bin/env python3
"""Rundenzähler für Carrera DIGITAL 124/132 am Mac.

Liest mit carreralib die Durchfahrten an der Control Unit (USB-Kabel oder AppConnect per Bluetooth),
zeigt jede Runde an und schreibt sie in eine CSV-Datei.

  .venv/bin/python runden.py                          # Gerät suchen: erst USB, dann AppConnect
  .venv/bin/python runden.py /dev/cu.usbserial-1410   # USB-Port direkt
  .venv/bin/python runden.py --liste                  # gefundene Geräte anzeigen
  .venv/bin/python runden.py --start                  # zusätzlich die Startampel der CU auslösen

Beenden mit Strg+C.
"""
import argparse
import contextlib
import csv
import datetime
import glob
import os
import sys

from carreralib import ControlUnit

HIER = os.path.dirname(os.path.abspath(__file__))
# USB-Seriell-Wandler unter macOS (FTDI, Prolific, CP210x, CH340, CDC)
USB_MUSTER = ('/dev/cu.usbserial*', '/dev/cu.usbmodem*', '/dev/cu.SLAB_USBtoUART*', '/dev/cu.wchusbserial*')
SPALTEN = ['uhrzeit', 'auto', 'runde', 'rundenzeit_s', 'beste_s', 'cu_zeit_ms']


def usb_geraete():
    return sorted(p for m in USB_MUSTER for p in glob.glob(m))


def appconnect_geraete():
    from carreralib.ble import BLEConnection
    return [d for d, _ in BLEConnection.scan()]


def sek(ms):
    return '–' if ms is None else '%d.%03d' % (ms // 1000, ms % 1000)


class Zaehler:
    """Runden je Auto aus den Zeitstempeln der Start-Ziel-Durchfahrten (ms)."""

    def __init__(self):
        self.letzte, self.runden, self.beste = {}, {}, {}

    def durchfahrt(self, auto, ts):
        """Liefert (Runde, Rundenzeit, Bestzeit) oder None bei der ersten Durchfahrt eines Autos."""
        vor, self.letzte[auto] = self.letzte.get(auto), ts
        if vor is None:
            return None
        t = ts - vor
        n = self.runden[auto] = self.runden.get(auto, 0) + 1
        if auto not in self.beste or t < self.beste[auto]:
            self.beste[auto] = t
        return n, t, self.beste[auto]


def zaehlen(cu, schreiber, aus=sys.stdout, start=False, ende=lambda z: False):
    """Hauptschleife: fragt die CU ab, bis ende(zaehler) wahr ist oder Strg+C kommt."""
    # Alte Meldungen verwerfen und die Uhr der CU zurücksetzen (wie die RMS von carreralib)
    while not isinstance(cu.poll(), ControlUnit.Status):
        pass
    cu.reset()
    if start:
        cu.start()
    z, vorige = Zaehler(), None
    print('Bereit. Jede Durchfahrt an Start-Ziel zählt; die erste startet die Zeit.', file=aus)
    while not ende(z):
        d = cu.poll()
        if d == vorige:  # die CU meldet dieselbe Durchfahrt mehrmals
            continue
        vorige = d
        # Sektor 1 = Start-Ziel (Control Unit), 2 und 3 = Check Lanes (Zwischenzeiten, hier nicht gezählt)
        if not isinstance(d, ControlUnit.Timer) or d.sector != 1:
            continue
        auto = d.address + 1  # Regler 1–6, 7 = Autonomous Car, 8 = Pace Car
        r = z.durchfahrt(auto, d.timestamp)
        jetzt = datetime.datetime.now().strftime('%H:%M:%S')
        if r is None:
            print('%s  Auto %d  los' % (jetzt, auto), file=aus)
            continue
        n, t, beste = r
        neu = '  Bestzeit' if t == beste else ''
        print('%s  Auto %d  Runde %3d  %8s s  (beste %s s)%s' % (jetzt, auto, n, sek(t), sek(beste), neu), file=aus)
        schreiber.writerow([jetzt, auto, n, sek(t), sek(beste), d.timestamp])
    return z


def main(argv=None):
    ap = argparse.ArgumentParser(description='Rundenzähler für Carrera DIGITAL 124/132 (USB oder AppConnect).')
    ap.add_argument('geraet', nargs='?', help='USB-Port (/dev/cu.…) oder AppConnect-Adresse; ohne: automatisch suchen')
    ap.add_argument('--csv', help='CSV-Datei (Standard: runden/runden-DATUM-UHRZEIT.csv)')
    ap.add_argument('--start', action='store_true', help='Startampel der Control Unit auslösen')
    ap.add_argument('--liste', action='store_true', help='nur die gefundenen Geräte anzeigen')
    ap.add_argument('-t', '--timeout', type=float, default=3.0, help='Wartezeit auf die Control Unit in s')
    a = ap.parse_args(argv)

    if a.liste:
        from carreralib import connection
        for dev, info in connection.scan():
            print('%s\t%s' % (dev, info))
        return 0

    dev = a.geraet
    if not dev:
        usb = usb_geraete()
        if usb:
            dev = usb[0]
        else:
            print('Kein USB-Seriell-Gerät gefunden, suche AppConnect per Bluetooth …')
            ble = appconnect_geraete()
            dev = ble[0] if ble else None
    if not dev:
        print('Keine Control Unit gefunden. USB-Kabel eingesteckt bzw. AppConnect an der CU und Bluetooth an?')
        return 1

    pfad = a.csv or os.path.join(HIER, 'runden', datetime.datetime.now().strftime('runden-%Y-%m-%d-%H%M%S.csv'))
    os.makedirs(os.path.dirname(os.path.abspath(pfad)), exist_ok=True)
    print('Verbinde mit %s …' % dev)
    # zeilenweise gepuffert: jede Runde steht sofort in der Datei
    with contextlib.closing(ControlUnit(dev, timeout=a.timeout)) as cu, open(pfad, 'w', newline='', buffering=1) as f:
        print('Control Unit, Firmware %s. Runden gehen nach %s' % (cu.version(), pfad))
        w = csv.writer(f)
        w.writerow(SPALTEN)
        try:
            zaehlen(cu, w, start=a.start)
        except KeyboardInterrupt:
            pass
    print('\nBeendet. Runden stehen in %s' % pfad)
    return 0


if __name__ == '__main__':
    sys.exit(main())
