#!/usr/bin/env python3
"""Läuft auf dem Pi: bis zu sechs virtuelle Wireless+-Handregler zugleich, für Handy und KI im Renn-Cockpit. SENDET, außer mit --trocken.

Eingabe: Jede Zeile gilt für alle Plätze und nennt je gefahrenem Platz „fahrer gas taste“, z. B. „2 40 0 5 64 1“ (gas 0–127).
Eine leere Zeile heißt: Der Mac lebt, niemand fährt. Ein Platz, der nicht mehr genannt wird, bekommt noch kurz Gas 0 und schweigt
dann wie ein schlafender Handregler.
Ausgabe: zweimal je Sekunde eine JSON-Zeile: beacon (Bahn zu hören), echt (Plätze mit echtem Handregler), sendet, luecken, ausgelassen.
Dazu für die Fehlersuche: beacons (so viele seit der letzten Zeile), pause_ms (längste Pause dazwischen), pakete (gesendete), gas (davon mit
Gas), zeile_ms (längste Wartezeit auf eine Zeile vom Mac) und strom (False: Der Pi meldet gerade Unterspannung).

Sicherheit: ohne frische Zeile Gas 0, ohne Beacon kein Senden, nie neben dem eigenen Zeitfenster, nie auf einem Platz, auf dem in den
letzten 5 s ein echter Handregler zu hören war, Gas nie über --max-gas. Bleibt der Mac weg, endet das Programm."""
import argparse
import fcntl
import gc
import glob
import json
import os
import sys
from time import monotonic, sleep

import folge as f
import pirf as p
import regler as g

FRISCH = .2                             # so lange gilt eine Zeile; WLAN stockt manchmal gut 0,1 s
NACHLAUF = .5                           # so lange noch Gas 0, wenn ein Platz aufhört
RUHE = 5.0                              # so lange nach einem echten Handregler bleibt der Platz tabu
ERST_HOEREN = 1.5                       # vor dem ersten Senden: Ist da schon jemand?
MAC_WEG = 5.0
BERICHT = .5


class Eingang:
    """Letzte gültige Zeile von einem nicht blockierenden Dateideskriptor."""

    def __init__(self, fd, max_gas, jetzt):
        os.set_blocking(fd, False)
        self.fd, self.max_gas, self.rest, self.ende = fd, max_gas, b'', False
        self.plaetze, self.zeit, self.luecken, self.stockt = {}, jetzt, 0, False

    def _zeile(self, z):
        w = [int(x) for x in z.split()]
        if len(w) % 3:
            raise ValueError
        erg = {}
        for nr, gas, taste in zip(w[::3], w[1::3], w[2::3]):
            if not (1 <= nr <= 6 and 0 <= gas <= 127 and taste in (0, 1)):
                raise ValueError
            erg[nr - 1] = (min(gas, self.max_gas), bool(taste))
        return erg

    def lies(self, jetzt):
        """{Platz 0–5: (gas, taste)}"""
        try:
            while not self.ende:
                neu = os.read(self.fd, 4096)
                self.ende = not neu
                self.rest = (self.rest + neu)[-8192:]
        except BlockingIOError:
            pass
        *zeilen, self.rest = self.rest.split(b'\n')
        for z in reversed(zeilen):
            try:
                self.plaetze, self.zeit, self.stockt = self._zeile(z), jetzt, False
                break
            except ValueError:
                continue
        if not self.ende and jetzt - self.zeit <= FRISCH:
            return dict(self.plaetze)
        if self.plaetze and not self.stockt:
            self.stockt = True
            self.luecken += 1
        return {nr: (0, False) for nr in self.plaetze}

    def mac_weg(self, jetzt):
        return self.ende or jetzt - self.zeit > MAC_WEG


class Belegung:
    """Reine Logik: Auf welchen Plätzen darf in diesem Rahmen gesendet werden und was?"""

    def __init__(self):
        self.gehoert = {}               # Platz: wann zuletzt ein echter Handregler
        self.bis = {}                   # Platz: so lange noch Gas 0 nach dem Aufhören
        self.hoert_seit = self.letzter_beacon = None

    def beacon(self, jetzt):
        if self.letzter_beacon is None or jetzt - self.letzter_beacon > 2:
            self.hoert_seit = jetzt
        self.letzter_beacon = jetzt

    def echt(self, jetzt):
        return sorted(nr for nr, t in self.gehoert.items() if jetzt - t < RUHE)

    def bahn_da(self, jetzt):
        return self.letzter_beacon is not None and jetzt - self.letzter_beacon < 1

    def waehle(self, jetzt, wunsch):
        for nr in wunsch:
            self.bis[nr] = jetzt + NACHLAUF
        if self.hoert_seit is None or jetzt - self.hoert_seit < ERST_HOEREN:
            return []
        tabu = self.echt(jetzt)
        return [(nr, *wunsch.get(nr, (0, False))) for nr in sorted(self.bis) if self.bis[nr] > jetzt and nr not in tabu]


def strom_gut():
    """Meldet der Pi gerade Unterspannung? None, wenn er es nicht verrät. Der Kern merkt sich den Wert, das Lesen dauert keine Millisekunde."""
    global alarm
    if alarm is None:
        alarm = next((os.path.join(o, 'in0_lcrit_alarm') for o in glob.glob('/sys/class/hwmon/hwmon*') if os.path.exists(os.path.join(o, 'in0_lcrit_alarm'))), '')
    try:
        with open(alarm) as d:
            return d.read().strip() == '0'
    except OSError:
        return None


alarm = None


def fahre(r, eingang, berichte, trocken=False):
    fo, b, sender = f.Folger(), Belegung(), [g.Sender(r, nr, trocken) for nr in range(6)]
    schluss, eingestellt, rahmen, bericht, gesendet = None, None, 0, monotonic(), set()
    beacons, pause, mit_gas, zeile, vorher = 0, 0.0, 0, 0.0, sum(s.gesendet for s in sender)

    def stelle():
        nonlocal eingestellt
        if fo.kanal != eingestellt:
            r.ce.off()
            r.write(p.RF_CH, fo.kanal)
            eingestellt = fo.kanal
            r.ce.on()

    try:
        while True:
            jetzt = monotonic()
            if not b.bahn_da(jetzt):
                eingang.lies(jetzt)             # sonst liest nur der Rahmen
            if schluss is None and eingang.mac_weg(jetzt):
                schluss = jetzt + NACHLAUF
            if schluss is not None and jetzt > schluss:
                return
            if jetzt - bericht >= BERICHT and (not fo.plan or fo.plan[0][0] - jetzt > .003):
                pakete, letzter = sum(s.gesendet for s in sender), b.letzter_beacon
                berichte({'beacons': beacons, 'pause_ms': None if letzter is None else round(max(pause, jetzt - letzter) * 1000), 'pakete': pakete - vorher,
                          'gas': mit_gas, 'zeile_ms': round(max(zeile, jetzt - eingang.zeit) * 1000), 'strom': strom_gut(),
                          'beacon': b.bahn_da(jetzt), 'echt': [n + 1 for n in b.echt(jetzt)], 'sendet': sorted(n + 1 for n in gesendet),
                          'luecken': eingang.luecken, 'ausgelassen': sum(s.ausgelassen for s in sender),
                          'spaet_us': round(max((max(s.spaet, default=0) for s in sender)) * 1e6)})
                bericht = jetzt
                beacons, pause, mit_gas, zeile, vorher = 0, 0.0, 0, 0.0, pakete
                gesendet.clear()
                for s in sender:
                    s.spaet.clear()             # läuft stundenlang, also nichts ansammeln
            fo.takt(jetzt)
            stelle()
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
                if d[3] < 6:
                    b.gehoert[d[3]] = jetzt     # eigene Pakete hört das Modul nie, also ist das ein echter
                continue
            if any(k > 83 for k in d[3:7]):
                continue
            fo.beacon(jetzt, d[3:7])
            pause, beacons = max(pause, jetzt - (b.letzter_beacon or jetzt)), beacons + 1
            b.beacon(jetzt)
            stelle()
            alt = eingang.zeit
            wunsch = eingang.lies(jetzt)
            zeile = max(zeile, jetzt - alt)
            rahmen += 1
            if rahmen % g.HORCHEN:              # jeden 32. Rahmen nur zuhören, sonst fiele ein echter Regler auf dem eigenen Platz nie auf
                for nr, gas, taste in b.waehle(jetzt, wunsch):
                    sender[nr].sende(jetzt, gas, taste)
                    gesendet.add(nr)
                    mit_gas += gas > 0
    finally:
        r.ce.off()


def allein(pfad='/run/pirf-funk.lock', frist=8):
    """Nur ein Programm am Funkmodul. Nach einem WLAN-Abriss merkt das alte erst nach 5 s, dass der Mac weg ist."""
    datei, ende = open(pfad, 'w'), monotonic() + frist
    while True:
        try:
            fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return datei
        except BlockingIOError:
            if monotonic() > ende:
                raise OSError('Ein anderes Cockpit benutzt den Funk-Pi schon')
            sleep(.2)


def berichte(daten):
    try:
        os.write(1, json.dumps(daten).encode() + b'\n')
    except BlockingIOError:                     # Mac liest nicht: weiterfahren, nicht warten
        pass


def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--trocken', action='store_true', help='alles außer Senden, misst die Pünktlichkeit')
    cli.add_argument('--max-gas', type=p.bounded(0, 127), default=127)
    a = cli.parse_args(args)
    try:
        os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(50))
    except (AttributeError, PermissionError):
        print('Ohne Echtzeit-Vorrang (mit sudo starten)', file=sys.stderr)
    with allein(), p.hardware() as r:
        r.spi.max_speed_hz = 4_000_000
        f.vorbereiten(r)
        r.write(p.TX_ADDR, f.ADRESSE[::-1])
        os.set_blocking(1, False)
        gc.collect()
        gc.disable()
        fahre(r, Eingang(sys.stdin.fileno(), a.max_gas, monotonic()), berichte, a.trocken)
        r.set_checked(p.SETUP_AW, 3)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ImportError, ValueError, RuntimeError) as e:
        print('funkplaetze • %s' % e, file=sys.stderr)
        sys.exit(2)
