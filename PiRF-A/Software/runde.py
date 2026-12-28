#!/usr/bin/env python3
"""Läuft auf dem Mac: fährt Testrunden als FAHRER, zählt sie über die Control Unit und probiert die Weichentaste. SENDET.

  ../../rundenzaehler/.venv/bin/python runde.py 5 --gas 40

Ablauf: bis zur Zähllinie, eine Runde ohne Taste, eine Runde mit gehaltener Taste von der Linie bis hinter die zweite Doppelweiche
(vor der Boxeneinfahrt ist sie wieder los), an der Linie Gas weg. Gas weg auch, wenn 20 s keine Runde kommt oder die Control Unit
nicht mehr antwortet."""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'rundenzaehler'))

TASTE_BIS = .62             # Anteil der Runde ab Zähllinie; Boxeneinfahrt erst bei rund 94 %
PULS = 1.5                  # so lange darf die Hauptschleife schweigen, bevor das Gas weggeht


class Fernregler:
    """Schickt 50-mal je Sekunde den aktuellen Befehl an regler.py. Ohne Lebenszeichen der Hauptschleife Gas 0."""

    def __init__(self, fahrer, max_gas, pi, sekunden):
        fern = 'cd pirf && sudo python3 -B regler.py %d --max-gas %d --sekunden %d' % (fahrer, max_gas, sekunden)
        self.p = subprocess.Popen(['ssh', '-T', '-o', 'BatchMode=yes', pi, fern], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.gas, self.taste, self.puls, self.aus = 0, False, 0.0, False
        if self.p.stdout.readline().strip() != 'BEREIT':
            raise RuntimeError('Der Pi sendet nicht, siehe Meldung oben')
        self.t = threading.Thread(target=self._sende, daemon=True)
        self.t.start()

    def _sende(self):
        try:
            while not self.aus:
                lebt = time.monotonic() - self.puls < PULS
                self.p.stdin.write('%d %d\n' % ((self.gas, self.taste) if lebt else (0, 0)))
                self.p.stdin.flush()
                time.sleep(.02)
        except (BrokenPipeError, ValueError):
            pass

    def ende(self):
        self.gas, self.taste, self.aus = 0, False, True
        self.t.join(1)
        try:
            self.p.stdin.close()
        except BrokenPipeError:
            pass
        print(self.p.stdout.read().strip())
        self.p.wait(10)


class Cockpit:
    """Liest Durchfahrten aus dem laufenden Renn-Cockpit, das die AppConnect schon belegt. Verhält sich beim Abfragen wie ControlUnit."""

    def __init__(self, url='http://localhost:8132/api/stand', hole=None, uhr=time.monotonic):
        self.hole = hole or (lambda: json.load(urllib.request.urlopen(url, timeout=1)))
        self.uhr, self.linie, self.neu = uhr, None, []
        self.stand = self.hole()

    def poll(self):
        from carreralib import ControlUnit
        time.sleep(.03)
        jetzt, self.stand = self.uhr(), self.hole()
        if self.stand['verbindung'] != 'verbunden':
            raise RuntimeError('Das Cockpit hat die Control Unit verloren')
        linie = {z['nr']: jetzt * 1000 - z['laeuft_ms'] for z in self.stand['zeilen'] if z['laeuft_ms'] is not None}
        if self.linie is not None:          # beim ersten Mal nur merken
            self.neu += [ControlUnit.Timer(nr - 1, round(t), 1) for nr, t in linie.items() if t > self.linie.get(nr, float('-inf')) + 1000]
        self.linie = linie
        if self.neu:
            return self.neu.pop(0)
        return ControlUnit.Status((0,) * 8, self.stand['ampel'], 0, (False,) * 8, 8)

    def zeile(self, nr):
        return next((z for z in self.stand['zeilen'] if z['nr'] == nr), None)

    def close(self):
        pass


def fahrt(cu, regler, fahrer, gas, frist=20.0, uhr=time.monotonic, sag=print):
    """Liefert die gezählten Rundenzeiten in s. regler braucht gas, taste, puls."""
    from carreralib import ControlUnit
    for _ in range(200):                        # alte Durchfahrten verwerfen
        d = cu.poll()
        if isinstance(d, ControlUnit.Status):
            break
    if d.start:
        raise RuntimeError('Die Startampel ist an (Wert %d), die Autos haben keinen Strom' % d.start)
    linie, zeiten, taste_bis, letzte = None, [], 0, None
    start = seit = uhr()
    try:
        while len(zeiten) < 2:
            jetzt = uhr()
            regler.puls = jetzt
            regler.gas = min(gas, round(gas * (jetzt - start) / .6))
            if regler.taste and jetzt > taste_bis:
                regler.taste = False
                sag('  Weichentaste los')
            if jetzt - seit > frist:
                raise RuntimeError('%d s keine Durchfahrt gezählt, Gas weg' % frist)
            d = cu.poll()
            if not isinstance(d, ControlUnit.Timer) or d == letzte:
                continue
            letzte = d
            if d.address != fahrer - 1 or d.sector != 1:
                sag('  (Fahrer %d über die Linie)' % (d.address + 1))
                continue
            seit = jetzt
            if linie is None:
                sag('Fahrer %d an der Linie, Runde 1 ohne Taste' % fahrer)
            else:
                zeiten.append((d.timestamp - linie) / 1000)
                sag('Runde %d gezählt: %.3f s' % (len(zeiten), zeiten[-1]))
                if len(zeiten) == 1:
                    regler.taste, taste_bis = True, jetzt + TASTE_BIS * zeiten[0]
                    sag('  Weichentaste gedrückt')
            linie = d.timestamp
        return zeiten
    finally:
        regler.gas, regler.taste = 0, False


def main():
    import quelle
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('fahrer', type=int, choices=range(1, 7))
    cli.add_argument('--gas', type=int, default=40, choices=range(0, 128), metavar='0-127')
    cli.add_argument('--pi', default='ingo@pirf1.local')
    a = cli.parse_args()
    try:
        cu = Cockpit()
        print('Gezählt wird im laufenden Cockpit')
    except OSError:
        cu = quelle.verbinde()
    if cu is None:
        print('Keine Control Unit gefunden. Hält ein anderes Programm oder OpenLap auf dem iPad die Verbindung?')
        return 1
    try:
        r = Fernregler(a.fahrer, a.gas, a.pi, 75)
        try:
            fahrt(cu, r, a.fahrer, a.gas)
        finally:
            r.ende()
            z = cu.zeile(a.fahrer) if isinstance(cu, Cockpit) else None
            if z:
                print('Cockpit: %s, Runden %d, letzte Zeiten %s s, Tank %s, Boxenstopps %d'
                      % (z['name'], z['runden'], [t / 1000 for t in z['verlauf_ms'][-3:]], z['tank'], z['boxen']))
    except (RuntimeError, OSError) as e:
        print('Abbruch: %s' % e)
        return 1
    finally:
        cu.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
