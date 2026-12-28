#!/usr/bin/env python3
"""Läuft auf dem Pi: virtueller Wireless+-Handregler. SENDET, außer mit --trocken.

Befehle kommen zeilenweise über die Standardeingabe: „gas taste“, gas 0–127, taste 0 oder 1, mindestens alle 100 ms.
Sicherheit: ohne frischen Befehl Gas 0, ohne Beacon kein Senden, nie neben dem eigenen Zeitfenster, Abbruch, wenn ein echter Regler
mit derselben Nummer funkt, Gas nie über --max-gas."""
import argparse
import gc
import io
import os
import sys
from time import monotonic, sleep

import folge as f
import pirf as p

FRISCH = .1                             # so lange gilt ein Befehl
ERSTER, FENSTER = .00293, .0020175      # gemessen: Paketende von Regler 1 nach dem Beacon, Abstand der Regler
SENDEDAUER = .00013 + 16 * 8 / 250e3    # Anlauf + Präambel, Adresse, Inhalt, CRC
ZU_SPAET = .0003
HORCHEN = 32                            # jeden 32. Rahmen zuhören statt senden


class Belegt(RuntimeError):
    pass


def paket(nr, gas, taste):
    """Inhalt wie vom echten Regler: Nummer, Gasstufe 0–15, Taste (0 = gedrückt), Gas fein 0–127, Quersumme."""
    if not (0 <= nr <= 5 and 0 <= gas <= 127):
        raise ValueError('Regler 0–5 und Gas 0–127')
    d = f.REGLER + bytes([nr, gas >> 3, 0 if taste else 1, gas])
    return d + bytes([sum(d[2:]) & 255, 0, 0])


def versatz(nr):
    """Sendebeginn nach dem Empfang des Beacons."""
    return ERSTER + FENSTER * nr - SENDEDAUER


class Befehle:
    """Letzter Befehl von einem nicht blockierenden Dateideskriptor."""

    def __init__(self, fd, max_gas):
        os.set_blocking(fd, False)
        self.fd, self.max_gas, self.rest, self.ende = fd, max_gas, b'', False
        self.gas, self.taste, self.zeit = 0, False, float('-inf')

    def lies(self, jetzt):
        try:
            while not self.ende and (neu := os.read(self.fd, 4096)) is not None:
                self.ende = not neu
                self.rest += neu
        except BlockingIOError:
            pass
        *zeilen, self.rest = self.rest[-4096:].split(b'\n')
        for z in reversed(zeilen):
            try:
                gas, taste = (int(x) for x in z.split())
            except ValueError:
                continue
            if 0 <= gas <= 127 and taste in (0, 1):
                self.gas, self.taste, self.zeit = min(gas, self.max_gas), bool(taste), jetzt
                break
        if self.ende or jetzt - self.zeit > FRISCH:
            return 0, False
        return self.gas, self.taste


class Sender:
    def __init__(self, r, nr, trocken):
        self.r, self.nr, self.trocken = r, nr, trocken
        self.gesendet = self.ausgelassen = 0
        self.spaet = []

    def sende(self, beacon, gas, taste):
        r, ziel = self.r, beacon + versatz(self.nr)
        sleep(max(0, ziel - .0009 - monotonic()))
        r.ce.off()
        r.write(p.CONFIG, p.CRC16 | p.PWR_UP)
        r.cmd(p.FLUSH_TX)
        r.write(p.STATUS, 0x70)
        r.cmd(p.WRITE_TX, paket(self.nr, gas, taste))
        while monotonic() < ziel:
            pass
        spaet = monotonic() - ziel
        self.spaet.append(spaet)
        if spaet > ZU_SPAET:
            self.ausgelassen += 1               # lieber gar nicht als in ein fremdes Fenster
        elif not self.trocken:
            r.ce.on()
            sleep(.00002)
            r.ce.off()
            while not r.cmd(p.NOP)[0] & 0x20:
                if monotonic() > ziel + .003:
                    raise OSError('Kein TX_DS nach dem Senden')
            self.gesendet += 1
        r.cmd(p.FLUSH_TX)
        r.write(p.STATUS, 0x70)
        r.write(p.CONFIG, p.CRC16 | p.PWR_UP | p.PRIM_RX)
        r.ce.on()


def ist_belegt(r, nr, sekunden):
    aus = io.StringIO()
    f.empfange(r, f.Folger(), sekunden, aus)
    pakete = [bytes.fromhex(z.split()[2]) for z in aus.getvalue().splitlines()]
    if not any(d[:3] == f.BEACON for d in pakete):
        raise OSError('Kein Beacon. Ist die Bahn mit dem Wireless+-Empfänger an?')
    return any(d[:3] == f.REGLER and d[3] == nr for d in pakete)


def fahre(r, befehle, nr, sekunden, trocken=False, stumm=None):
    """Sendet je Beacon einen Befehl. Am Ende noch 0,5 s Gas 0, auch wenn der Mac weg ist.

    stumm=(ab, dauer) spielt einen Ausfall nach: ab dieser Sekunde kein Senden, danach nur noch Gas 0."""
    fo, s = f.Folger(), Sender(r, nr, trocken)
    start, schluss, eingestellt, rahmen, still = monotonic(), None, None, 0, False
    try:
        while True:
            jetzt = monotonic()
            if schluss is None and (befehle.ende or jetzt - start > sekunden):
                schluss = jetzt + .5
            if schluss is not None and jetzt > schluss:
                return fo, s
            if stumm and schluss is None:
                if not still and jetzt - start >= stumm[0]:
                    still = True
                    print('STUMM', flush=True)
                elif still and jetzt - start >= sum(stumm):
                    still, schluss = False, jetzt + 1
                    print('GAS 0', flush=True)
            fo.takt(jetzt)
            if fo.kanal != eingestellt:
                r.ce.off()
                r.write(p.RF_CH, fo.kanal)
                eingestellt = fo.kanal
                r.ce.on()
            if r.cmd(p.NOP)[0] >> 1 & 7:
                if not fo.plan or fo.plan[0][0] - jetzt > .0015:    # kurz vor dem Beacon ohne Pause abfragen
                    sleep(.0001)
                continue
            d = r.cmd(p.READ_RX, bytes([p.NOP] * f.LAENGE))[1:]
            r.write(p.STATUS, 0x40)
            jetzt = monotonic()
            if not f.gueltig(d):
                continue
            if d[:3] == f.REGLER:
                if d[3] == nr:
                    raise Belegt('Ein echter Regler funkt als Fahrer %d. Ich höre auf zu senden.' % (nr + 1))
                continue
            if any(k > 83 for k in d[3:7]):
                continue
            fo.beacon(jetzt, d[3:7])
            r.ce.off()
            r.write(p.RF_CH, fo.kanal)
            eingestellt = fo.kanal
            r.ce.on()
            gas, taste = befehle.lies(jetzt)
            rahmen += 1
            if rahmen % HORCHEN and not still:
                s.sende(jetzt, *((0, False) if schluss else (gas, taste)))
    finally:
        r.ce.off()


def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('fahrer', type=int, choices=range(1, 7))
    cli.add_argument('--trocken', action='store_true', help='alles außer Senden, misst die Pünktlichkeit')
    cli.add_argument('--sekunden', type=p.bounded(1, 3600), default=20)
    cli.add_argument('--max-gas', type=p.bounded(0, 127), default=40)
    cli.add_argument('--ausfall', type=float, nargs=2, metavar=('AB', 'DAUER'), help='Ausfall nachspielen: ab Sekunde AB so lange nicht senden')
    a = cli.parse_args(args)
    try:
        os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(50))
    except (AttributeError, PermissionError):
        print('Ohne Echtzeit-Vorrang (mit sudo starten)', file=sys.stderr)
    nr = a.fahrer - 1
    with p.hardware() as r:
        r.spi.max_speed_hz = 4_000_000
        f.vorbereiten(r)
        r.write(p.TX_ADDR, f.ADRESSE[::-1])
        if ist_belegt(r, nr, 2):
            raise Belegt('Fahrer %d ist schon durch einen echten Regler belegt.' % a.fahrer)
        print('BEREIT', flush=True)
        gc.disable()
        fo, s = fahre(r, Befehle(sys.stdin.fileno(), a.max_gas), nr, a.sekunden, a.trocken, a.ausfall)
        r.set_checked(p.SETUP_AW, 3)
    v = sorted(s.spaet) or [0]
    print('%s • Beacons %d, verpasst %d • gesendet %d • zu spät und ausgelassen %d • Verspätung Median %.0f µs, 99 %% %.0f µs, größte %.0f µs'
          % ('TROCKEN' if a.trocken else 'GESENDET', fo.beacons, fo.verpasst, s.gesendet, s.ausgelassen,
             v[len(v) // 2] * 1e6, v[int(len(v) * .99)] * 1e6, v[-1] * 1e6))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ImportError, ValueError, RuntimeError) as e:
        print('regler • %s' % e, file=sys.stderr)
        sys.exit(2)
