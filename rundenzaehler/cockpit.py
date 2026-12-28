#!/usr/bin/env python3
"""Renn-Cockpit für Carrera DIGITAL 124/132: Der Mac liest die Control Unit, die Anzeige läuft im Browser jedes Geräts.

  .venv/bin/python cockpit.py            # sucht die Control Unit: erst USB, dann AppConnect
  .venv/bin/python cockpit.py --demo     # ohne Bahn, mit erfundenen Autos

Beenden mit Strg+C.
"""
import argparse
import csv
import datetime
import http.server
import ipaddress
import json
import logging.handlers
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request

from carreralib import ControlUnit

import arcade
import draht
import ghost
import plaetze
import quelle
import rennen
import runden
import sicher
import ws

HIER = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HIER, 'web')
ARTEN = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
         '.woff2': 'font/woff2', '.svg': 'image/svg+xml'}
SPALTEN = ['uhrzeit', 'phase', 'auto', 'name', 'typ', 'runde', 'rundenzeit_s', 'beste_s', 'cu_zeit_ms', 'ghost_tempo', 'modus']


class Ablage:
    """Einstellungen, Rundenprotokoll und Ergebnisse als Dateien. Die Demo speichert nur die Einstellungen."""

    def __init__(self, ordner, demo=False):
        self.ordner, self.demo = ordner, demo
        self.csv_pfad = os.path.join(ordner, 'runden', time.strftime('cockpit-%Y-%m-%d-%H%M%S.csv'))
        self.gemerkt = []       # Ergebnisse der Demo, nur bis zum Beenden

    def _schreibe(self, pfad, daten):
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad + '.neu', 'w', encoding='utf-8') as f:
            json.dump(daten, f, ensure_ascii=False, indent=1)
        os.replace(pfad + '.neu', pfad)     # nie eine halbe Datei

    def lade_einstellungen(self):
        std = rennen.standard_einstellungen()
        try:
            with open(os.path.join(self.ordner, 'einstellungen.json'), encoding='utf-8') as f:
                return rennen.pruefe_einstellungen(json.load(f), std)
        except FileNotFoundError:
            return std
        except ValueError as e:
            print('einstellungen.json ist ungültig (%s), nehme Standardwerte.' % e)
            return std

    def sichere_einstellungen(self, einst):
        self._schreibe(os.path.join(self.ordner, 'einstellungen.json'), einst)

    def lade_ki(self):
        """Was die KI je Platz über das Auto gelernt hat."""
        try:
            with open(os.path.join(self.ordner, 'ki-wissen.json'), encoding='utf-8') as f:
                w = json.load(f)
            return w if isinstance(w, dict) else {}
        except (OSError, ValueError):
            return {}

    def merke_ki(self, wissen):
        if not self.demo:
            self._schreibe(os.path.join(self.ordner, 'ki-wissen.json'), wissen)

    def ghostmessung(self, messung):
        if not self.demo:
            self._schreibe(os.path.join(self.ordner, 'ghost-tempo.json'), {
                'datum': datetime.datetime.now().isoformat(timespec='seconds'), 'runde_ms_je_stufe': messung})

    def runde(self, r, f, ts, ghost_tempo=None):
        if self.demo:
            return
        os.makedirs(os.path.dirname(self.csv_pfad), exist_ok=True)
        neu = not os.path.exists(self.csv_pfad)
        with open(self.csv_pfad, 'a', newline='', encoding='utf-8') as d:
            w = csv.writer(d)
            if neu:
                w.writerow(SPALTEN)
            e = r.einst['fahrer'][str(f.nr)]
            w.writerow([time.strftime('%H:%M:%S'), r.phase, f.nr, e['name'], e['typ'], len(f.zeiten),
                        runden.sek(f.zeiten[-1]), runden.sek(f.beste), ts,
                        ghost_tempo if f.nr == ghost.NR else '', r.modus])

    def ergebnis(self, erg):
        jetzt = datetime.datetime.now()
        erg = {'datum': jetzt.isoformat(timespec='seconds'), **erg}
        if self.demo:
            self.gemerkt.append(erg)
        elif erg['ergebnis']:
            self._schreibe(os.path.join(self.ordner, 'ergebnisse', jetzt.strftime('rennen-%Y-%m-%d-%H%M%S.json')), erg)

    def ergebnisse(self, anzahl=30):
        if self.demo:
            return self.gemerkt[::-1][:anzahl]
        ordner, liste = os.path.join(self.ordner, 'ergebnisse'), []
        namen = sorted((n for n in os.listdir(ordner) if n.endswith('.json')), reverse=True) if os.path.isdir(ordner) else []
        for n in namen[:anzahl]:
            try:
                with open(os.path.join(ordner, n), encoding='utf-8') as f:
                    liste.append(json.load(f))
            except (OSError, ValueError):
                print('Ergebnis %s ist nicht lesbar, übersprungen.' % n)
        return liste


def ampelwert(cu):
    """Ampelwert aus der nächsten Statusmeldung; None, wenn nur Durchfahrten kommen."""
    for _ in range(50):
        d = cu.poll()
        if isinstance(d, ControlUnit.Status):
            return d.start
    return None


def fassung():
    """Kennung der Webseite: Ändert sie sich nach einem Neustart, laden offene Seiten sich neu."""
    return int(max(os.path.getmtime(os.path.join(WEB, n)) for n in os.listdir(WEB)))


def strecke():
    """Streckenplan für die Anzeige von oben, alle 3 cm ein Punkt: [x, z, quer x, quer z, Höhe, Boxenspur oder None] in Metern"""
    with open(os.path.join(HIER, 'strecke.json'), encoding='utf-8') as f:
        d = json.load(f)
    r = lambda x: None if x is None else round(x, 4)
    return {'L': d['L'], 'zaehler': d['zaehler'], 'spur': d['spur'], 'weichen': d['weichen'], 'box': d.get('box'),
            'punkte': [[r(m[0]), r(m[2]), r(q[0]), r(q[2]), r(m[1]), r(b)] for m, q, b in list(zip(d['mitte'], d['quer'], d['boxspur']))[::4]]}


class Steuerung(threading.Thread):
    """Fragt die Control Unit ab, füttert die Rennlogik und weckt die Anzeigen. Verbindet sich von selbst wieder."""

    def __init__(self, ablage, oeffne, funk=None, auge=None):
        super().__init__(daemon=True)
        self.ablage, self.oeffne = ablage, oeffne
        self.sperre = threading.RLock()
        self.neu = threading.Condition(self.sperre)
        self.r = rennen.Rennen(ablage.lade_einstellungen())
        self.r.bei_runde = self._runde
        self.r.bei_ende = ablage.ergebnis
        self.verbindung, self.firmware = 'sucht', None
        self.auftraege = queue.Queue()
        self.g = ghost.Ghost(lambda stufe: self.auftraege.put(lambda cu: self._sende_tempo(cu, stufe)), self.r.melde)
        self.g.bei_ende = ablage.ghostmessung
        self.tempo_ist = {}         # zuletzt bestätigtes Grundtempo je Regler
        self.stell_pause, self.stell_fehler, self.tank_gesendet = 0.0, 0, {}
        self.schluss = threading.Event()
        self.seite = fassung()
        self.plaetze = plaetze.Plaetze(self.neu, self._geaendert, self.r.melde, self._setze_typ, funk)
        self.plaetze.wissen, self.plaetze.merke = ablage.lade_ki(), ablage.merke_ki
        self.tank_roh = None                                            # letzter Tankstand aller Plätze, direkt von der Control Unit
        self.farben_naechste, self.farben_probe, self.ampel_wartet = 0.0, {}, None
        self.auge = self.plaetze.auge = auge
        if auge:
            auge.geaendert = self._auge_geaendert
            for nr, f in self.plaetze.wissen.get('farben', {}).items():
                auge.farbe(int(nr), f['farbe'])                         # erkennt die Autos vom letzten Mal gleich wieder

    def _geaendert(self):
        self.r.version += 1
        self.neu.notify_all()

    def _auge_geaendert(self):
        with self.neu:
            self._geaendert()

    def _setze_typ(self, nr, typ):
        """Ein virtueller Regler wechselt zwischen Mensch und KI: gilt auch für Anzeige und Rundenprotokoll."""
        if self.r.einst['fahrer'][str(nr)]['typ'] != typ:
            self.r.setze_einstellungen({'fahrer': {str(nr): {'typ': typ}}})
            self.ablage.sichere_einstellungen(self.r.einst)

    def _runde(self, f, ts):
        self.ablage.runde(self.r, f, ts, self.g.stufe)     # erst speichern: Der Test stellt gleich die nächste Stufe ein
        if f.nr == ghost.NR:
            self.g.runde(f.zeiten[-1])

    def _sende_tempo(self, cu, stufe):
        from carreralib.connection import TimeoutError as KeineAntwort
        try:
            cu.setspeed(ghost.NR - 1, stufe)
        except KeineAntwort:
            with self.neu:
                self.g.abbruch()
                self.r.melde('fehler', 'Die Control Unit hat das Tempo nicht bestätigt')
                self.neu.notify_all()

    def _stelle(self, cu):
        """Bringt Tempo und Tank der Autos auf den Stand, den Arcade will. Höchstens ein Befehl je Aufruf, damit das
        Abfragen der Überfahrten nicht wartet."""
        from carreralib.connection import TimeoutError as KeineAntwort
        jetzt = time.monotonic()
        if jetzt < self.stell_pause:
            return False
        a = self.r.arcade
        with self.neu:
            befehl = next(((cu.setspeed, nr, v) for nr, v in a.tempo_soll().items() if self.tempo_ist.get(nr) != v), None)
            if befehl is None:
                tank = next((nr for nr in a.tank_soll if jetzt - self.tank_gesendet.get(nr, -9) > 1), None)
                if tank is None:
                    return False
                befehl = (cu.setfuel, tank, a.tank_soll.pop(tank))
                self.tank_gesendet[tank] = jetzt
        stelle, nr, wert = befehl
        try:
            stelle(nr - 1, wert)
            self.stell_fehler = 0
        except KeineAntwort:
            self.stell_fehler += 1
            self.stell_pause = jetzt + min(30, 2 ** self.stell_fehler)
            if self.stell_fehler == 3:
                with self.neu:
                    self.r.melde('fehler', 'Die Control Unit nimmt das Tempo der Autos nicht an')
                    self.neu.notify_all()
            return False
        if stelle == cu.setspeed:
            self.tempo_ist[nr] = wert
        return True

    def _tempo_zurueck(self, cu):
        """Vor dem Beenden: Kein Auto soll mit Arcade-Tempo zurückbleiben."""
        with self.neu:
            if self.r.phase != rennen.ZIEL:
                self.r.training()
        for _ in range(12):
            if not self._stelle(cu):
                break

    @property
    def tasten(self):
        return bool(self.firmware) and self.firmware >= quelle.FIRMWARE_TASTEN

    def _setze_verbindung(self, zustand, firmware=None):
        with self.neu:
            if zustand != self.verbindung:
                print(time.strftime('%H:%M:%S '), {
                    'sucht': 'Suche die Control Unit …', 'verbunden': 'Control Unit verbunden, Firmware %s' % firmware,
                    'getrennt': 'Verbindung verloren, verbinde neu …'}[zustand], flush=True)
            self.verbindung, self.firmware = zustand, firmware
            self.r.version += 1
            self.neu.notify_all()

    def run(self):
        draht.vorrang()
        erste = True
        while not self.schluss.is_set():
            cu = None
            try:
                cu = self.oeffne()
                if cu is not None:
                    fw = cu.version()
                    if erste:               # alte Durchfahrten verwerfen; nach einem Abbruch zählen sie dagegen noch
                        self._uhr_auf_null(cu)
                        erste = False
                    self.tempo_ist = {}     # nach einem Abriss alles neu stellen
                    self._setze_verbindung('verbunden', fw)
                    self._schleife(cu)
                    self._tempo_zurueck(cu)
            except Exception as e:          # Funk weg, Kabel ab, Bluetooth aus: melden und neu verbinden
                if self.verbindung == 'verbunden' or not self._verbindungsfehler(e):
                    print(time.strftime('%H:%M:%S '), '%s: %s' % (type(e).__name__, e), flush=True)
                if not self._verbindungsfehler(e):
                    traceback.print_exc()
            finally:
                if cu is not None:
                    try:
                        cu.close()
                    except Exception:
                        pass
            if not self.schluss.is_set():
                self._setze_verbindung('sucht' if erste else 'getrennt')
                self.schluss.wait(1.5)

    @staticmethod
    def _verbindungsfehler(e):
        from bleak.exc import BleakError
        from carreralib.connection import ConnectionError as CUFehler
        from carreralib.protocol import ChecksumError
        return isinstance(e, (OSError, CUFehler, BleakError, ChecksumError, TimeoutError))

    @staticmethod
    def _uhr_auf_null(cu):
        for _ in range(200):
            if isinstance(cu.poll(), ControlUnit.Status):
                break
        cu.reset()

    def _schleife(self, cu):
        letzte = None
        while not self.schluss.is_set():
            try:
                self.auftraege.get_nowait()(cu)
            except queue.Empty:
                pass
            d = cu.poll()
            with self.neu:
                v = self.r.version
                if isinstance(d, ControlUnit.Timer):
                    if d != letzte:         # die Control Unit meldet dieselbe Durchfahrt mehrmals
                        letzte = d
                        self.r.durchfahrt(d.address + 1, d.timestamp, d.sector)
                        if d.sector == 1:
                            self.plaetze.linie(d.address + 1, d.timestamp)
                elif isinstance(d, ControlUnit.Status):
                    S = ControlUnit.Status
                    tank = bool(d.mode & S.PIT_LANE_MODE and d.mode & (S.FUEL_MODE | S.REAL_MODE))
                    self.tank_roh = list(d.fuel)
                    self.r.status(d.start, d.fuel, d.pit, tank, bool(d.mode & S.PIT_LANE_MODE))
                self.r.takt()
                self.g.takt(strom=not self.r.start)
                self._hole_farben()
                self._starte_wenn_alle_stehen()
                self.plaetze.bahn(not self.r.start and self.r.phase in (rennen.TRAINING, rennen.LAEUFT),
                                  [f.nr for f in self.r.fahrer.values() if f.fertig],
                                  [nr for nr, (stand, _) in self._tanks().items() if stand == 0],
                                  self._tanks(),
                                  strom=not self.r.start and self.r.phase in (rennen.TRAINING, rennen.LAEUFT, rennen.AMPEL, rennen.ZIEL),
                                  noch=self.r.noch_runden())
                if self.r.version != v:
                    self.neu.notify_all()
            self._stelle(cu)
            if isinstance(cu, quelle.DemoCU):
                time.sleep(0.02)

    def _tanks(self):
        """{Platz: (Tank 0–15 oder None, in der Box)}, auch für Autos, die seit dem Start des Cockpits noch nicht über die Linie gefahren sind"""
        an, roh, erg = self.r.tank_aktiv, self.tank_roh, {}
        for nr in range(1, plaetze.REGLER + 1):
            f = self.r.fahrer.get(nr)
            stand = f.tank if f and f.tank is not None else roh[nr - 1] if roh else None
            erg[nr] = (stand if an else None, bool(f and f.in_box))
        return erg

    def _hole_farben(self):
        """Die Kamera kennt nach der ersten Überfahrt die echte Farbe jedes Autos: gilt ab dann auch im Cockpit. Wer sie danach unter „Fahrer“
        ändert, behält seine Wahl, bis auf dem Platz ein Auto in anderer Farbe fährt."""
        if not self.auge or time.monotonic() < self.farben_naechste:
            return
        self.farben_naechste = time.monotonic() + 1
        import auge
        w, neu = self.plaetze.wissen, {}
        for nr, f in self.auge.farben().items():
            alt, hexfarbe = w.setdefault('farben', {}).get(str(nr)), auge.anzeigefarbe(f)
            if alt and alt['anzeige'] == hexfarbe:
                alt['farbe'] = f
                self.farben_probe.pop(nr, None)
                continue
            self.farben_probe[nr] = self.farben_probe.get(nr, 0) + 1     # erst wenn sie einige Sekunden so bleibt
            if self.farben_probe[nr] >= 4:
                w['farben'][str(nr)] = {'farbe': f, 'anzeige': hexfarbe}
                neu[str(nr)] = {'farbe': hexfarbe}
        if neu:
            self.r.setze_einstellungen({'fahrer': neu})
            self.ablage.sichere_einstellungen(self.r.einst)
            self.ablage.merke_ki(w)

    def _starte_wenn_alle_stehen(self):
        """Startet die Control Unit die Ampel auf Befehl, wartet der Mac damit, bis die KI-Autos an der Linie stehen."""
        if self.plaetze.tippfehler:
            self.ampel_wartet = None
            return
        if self.ampel_wartet and not self.plaetze.probe and (not self.plaetze.aufstellung or self.plaetze.aufstellung['fertig'] or time.monotonic() > self.ampel_wartet):
            self.ampel_wartet = None
            if self.r.phase == rennen.AMPEL:
                self.auftraege.put(self._rennstart)

    def _stelle_auf(self, dann):
        """Zu jedem neuen Training, Qualifying und Rennen fahren die KI-Autos an die Startlinie. Ohne Kamera geht das nicht."""
        try:
            if any(p.ki for p in self.plaetze.p.values()):
                self.plaetze.aufstellen(dann)
                return True
        except ValueError:
            pass
        return False

    # ---- Befehle der Webseite ------------------------------------------------------------------

    def _rennstart(self, cu):
        self._uhr_auf_null(cu)
        if not self.tasten:
            return                          # ältere Firmware: START an der Control Unit drücken
        if ampelwert(cu) == 0:
            cu.start()                      # erster Druck: Strom aus, alle Lichter an
            ende = time.monotonic() + 2
            while ampelwert(cu) == 0 and time.monotonic() < ende:
                time.sleep(0.05)
        cu.start()                          # zweiter Druck: Ampel läuft

    def _braucht_bahn(self):
        if self.verbindung != 'verbunden':
            raise ValueError('Keine Verbindung zur Control Unit')

    def befehl(self, b):
        """Führt einen Befehl aus; ValueError wird der Webseite als Fehler gezeigt."""
        art = b.get('befehl')
        with self.neu:
            r = self.r
            if art == 'training':
                r.training()
                self._stelle_auf('los')
            elif art == 'rennen':
                self._braucht_bahn()
                modus = b.get('modus', rennen.RENNEN)
                if modus not in (rennen.RENNEN, rennen.ARCADE, rennen.QUALIFYING):
                    raise ValueError('Unbekannter Modus')
                if r.phase in (rennen.LAEUFT, rennen.PAUSE):
                    raise ValueError('Erst das laufende %s beenden' % ('Qualifying' if r.modus == rennen.QUALIFYING else 'Rennen'))
                self.g.abbruch()
                if modus == rennen.QUALIFYING:
                    r.qualifying()
                    self._stelle_auf('los')
                elif r.phase != rennen.AMPEL:       # doppelt getippt: nicht noch einmal START drücken
                    r.vorbereiten(modus)
                    if self._stelle_auf('ampel') and self.tasten:
                        self.ampel_wartet = time.monotonic() + 180        # Erkennen, Einführungsrunde und vielleicht ein Auto, das jemand wieder einsetzen muss
                    else:
                        self.auftraege.put(self._rennstart)
            elif art == 'ohne_ampel':
                if r.phase != rennen.AMPEL:
                    raise ValueError('Es ist kein Rennen vorbereitet')
                if r.start:
                    raise ValueError('Die Ampel ist an, die Autos haben keinen Strom')
                r.losfahren()
            elif art == 'beenden':
                r.beenden()
            elif art == 'tempo_test':
                self._braucht_bahn()
                r.arcade.tempotest()
            elif art == 'tempo_normal':
                self._braucht_bahn()
                if r.phase in (rennen.LAEUFT, rennen.PAUSE):
                    raise ValueError('Erst das laufende Rennen beenden')
                r.arcade.alle_normal()
                self.tempo_ist = {}                 # auch senden, was schon als gestellt gilt
                r.melde('info', 'Alle Autos auf Tempo %d gestellt' % r.einst['arcade']['tempo'])
            elif art == 'ghost_tempo':
                self._braucht_bahn()
                self.g.abbruch()
                self.g.setze(b.get('stufe'))
                r.version += 1
            elif art == 'ghost_test':
                self._braucht_bahn()
                if r.phase != rennen.TRAINING:
                    raise ValueError('Der Tempotest geht nur im Training')
                f = r.fahrer.get(ghost.NR)
                self.g.starte(f.zeiten if f else [])
            elif art == 'ghost_stopp':
                self.g.abbruch()
            elif art == 'einstellungen':
                r.setze_einstellungen(b.get('werte'))
                self.ablage.sichere_einstellungen(r.einst)
            elif art == 'auge':
                if not self.auge:
                    raise ValueError('Dieses Cockpit hat keine Kamera')
                self.auge.schalte(b.get('an') is True)
            elif art == 'auge_merken':
                if not self.auge or not self.auge.merke('von hand', str(b.get('hinweis', ''))[:300], True):
                    raise ValueError('Gerade läuft keine Aufnahme. Dafür muss die Kamera an sein und die Strecke sehen.')
            elif isinstance(art, str) and art.startswith('regler_'):
                self.plaetze.befehl(art, b)
            else:
                raise ValueError('Unbekannter Befehl')
            self.neu.notify_all()

    def stand(self):
        with self.sperre:
            return {**self.r.stand(), 'verbindung': self.verbindung, 'firmware': self.firmware, 'tasten': self.tasten,
                    'ghost': self.g.stand(), 'regler': self.plaetze.stand(),
                    'auge': self.auge.stand() if self.auge else None, 'seite': self.seite, 'demo': self.ablage.demo}

    def karte(self):
        """Für die Anzeige von oben: was die Kamera erkennt und was die KI-Autos gerade tun."""
        k = self.auge.karte(time.monotonic()) if self.auge else {'art': 'keine', 'plan': False, 'bilder': 0, 'autos': [], 'fremd': []}
        with self.sperre:
            return {**k, 'plaetze': self.plaetze.karte()}

    def warte(self, version, dauer):
        """Wartet auf eine Änderung gegenüber version."""
        with self.neu:
            self.neu.wait_for(lambda: self.r.version != version or self.schluss.is_set(), dauer)


def erlaubter_host(host):
    """Nur direkte Adressen im Heimnetz, damit keine fremde Webseite über einen eigenen Namen hierher zeigen kann."""
    name = urllib.parse.urlsplit('//' + (host or '')).hostname or ''
    if name == 'localhost' or name.endswith('.local') or name == socket.gethostname().lower():
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


class Webseite(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 60
    disable_nagle_algorithm = True      # sonst wartet eine Antwort an den Regler bis zu 40 ms
    s = None        # Steuerung, setzt starte_server()
    nur_mac = False

    def log_message(self, *a):
        pass

    def _antwort(self, code, daten, art='application/json; charset=utf-8', zwischenspeichern=False):
        if not isinstance(daten, bytes):
            daten = json.dumps(daten, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', art)
        self.send_header('Content-Length', str(len(daten)))
        self.send_header('Cache-Control', 'max-age=86400' if zwischenspeichern else 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(daten)

    def do_GET(self):
        if not erlaubter_host(self.headers.get('Host')):
            return self._antwort(403, {'fehler': 'Bitte die Adresse aus dem Terminal benutzen'})
        pfad = urllib.parse.urlsplit(self.path).path
        if pfad == '/ereignisse':
            return self._ereignisse()
        if pfad == '/api/stand':
            return self._antwort(200, self.s.stand())
        if pfad == '/karte':
            return self._karte()
        if pfad == '/api/strecke':
            return self._antwort(200, strecke())
        if pfad == '/api/arcade':
            return self._antwort(200, arcade.liste())
        if pfad == '/api/ergebnisse':
            return self._antwort(200, self.s.ablage.ergebnisse())
        if pfad == '/api/adressen':
            return self._antwort(200, [] if self.nur_mac else [a + '/regler' for a in adressen(self.server.server_address[1])])
        if pfad in ('/api/auge.jpg', '/api/auge.png'):      # nur auf diesem Mac: Das Bild zeigt auch den Raum. png: unverändert, für Testfotos
            roh = pfad.endswith('png')
            bild = self.s.auge.jpeg(roh) if self.s.auge and self.client_address[0] == '127.0.0.1' else None
            return self._antwort(200, bild, 'image/png' if roh else 'image/jpeg') if bild else self._antwort(404, {'fehler': 'Kein Bild'})
        if pfad == '/regler-draht':
            return self._regler_draht()
        datei = os.path.realpath(os.path.join(WEB, {'/': 'index.html', '/regler': 'regler.html'}.get(pfad, pfad.lstrip('/'))))
        endung = os.path.splitext(datei)[1]
        if not datei.startswith(os.path.realpath(WEB) + os.sep) or endung not in ARTEN or not os.path.isfile(datei):
            return self._antwort(404, {'fehler': 'Nicht gefunden'})
        with open(datei, 'rb') as f:
            self._antwort(200, f.read(), ARTEN[endung], endung == '.woff2')

    def _eigene_seite(self):
        herkunft, host = self.headers.get('Origin'), self.headers.get('Host')
        return erlaubter_host(host) and (not herkunft or urllib.parse.urlsplit(herkunft).netloc == host)

    def do_POST(self):
        if not self._eigene_seite():
            self.close_connection = True
            return self._antwort(403, {'fehler': 'Nicht erlaubt'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if self.path not in ('/api/befehl', '/regler-draht') or not 0 < n <= 20000:
                raise ValueError('Ungültige Anfrage')
            b = json.loads(self.rfile.read(n))
            if not isinstance(b, dict):
                raise ValueError('Ungültige Anfrage')
            if self.path == '/regler-draht':
                return self._antwort(200, self._regler(b))
            if b.get('befehl') == 'auge' and b.get('an') and self.client_address[0] != '127.0.0.1':
                raise ValueError('Die Kamera lässt sich nur auf dem Mac einschalten')
            self.s.befehl(b)
        except ValueError as e:
            self.close_connection = True
            return self._antwort(400, {'fehler': str(e)})
        self._antwort(200, {'ok': True})

    def _regler(self, b):
        """Ein Befehl vom Handy: {k: Kennung, nr, gas: 0 bis 1, taste, n}, Antwort {n, mein}."""
        try:
            with self.s.neu:
                mein = self.s.plaetze.fahre(str(b['k']), b['nr'], b['gas'], b['taste'])
            return {'n': int(b['n']), 'mein': mein}
        except (KeyError, TypeError, OverflowError) as e:
            raise ValueError('Ungültige Anfrage') from e

    def _regler_draht(self):
        """Leitung zum Handy, 20 bis 60 Befehle je Sekunde. Wo der Browser keinen WebSocket zulässt, kommen sie einzeln per POST."""
        if not self._eigene_seite() or not ws.annehmen(self):
            self.close_connection = True
            return self._antwort(400, {'fehler': 'Nur für die Regler-Seite'})
        s, kennung = self.s, None
        try:
            while not s.schluss.is_set():
                d = ws.lies(self)
                if d is None:
                    break
                b = json.loads(d)
                antwort = self._regler(b)
                kennung = str(b['k'])
                ws.schreibe(self, json.dumps(antwort).encode())
        except (OSError, ValueError, TypeError):
            pass
        finally:
            if kennung:
                with s.neu:
                    s.plaetze.weg(kennung)

    def _ereignisse(self):
        """Server-Sent Events: bei jeder Änderung der ganze Stand, sonst alle 5 s zum Gleichstellen der Uhren."""
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        try:
            while not self.s.schluss.is_set():
                stand = self.s.stand()
                self.wfile.write(b'data: ' + json.dumps(stand, ensure_ascii=False).encode() + b'\n\n')
                self.wfile.flush()
                time.sleep(0.05)            # höchstens 20 Bilder/s je Anzeige
                self.s.warte(stand['version'], 5.0)
        except OSError:                     # Seite geschlossen
            pass


    def _karte(self):
        """Server-Sent Events für die Anzeige von oben: 20-mal je Sekunde, wo die Autos sind und was sie tun. Ohne Kamera nur einmal je Sekunde."""
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.close_connection = True
        try:
            while not self.s.schluss.is_set():
                k = self.s.karte()
                self.wfile.write(b'data: ' + json.dumps(k, separators=(',', ':')).encode() + b'\n\n')
                self.wfile.flush()
                self.s.schluss.wait(.05 if k['art'] == 'sieht' else 1)
        except OSError:                     # Seite geschlossen
            pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    sicherung = None

    def finish_request(self, request, client_address):
        verbindung = self.sicherung.annehmen(request)       # hier im eigenen Thread der Verbindung
        try:
            super().finish_request(verbindung, client_address)
        finally:
            if verbindung is not request:
                verbindung.close()

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):
            super().handle_error(request, client_address)


def starte_server(steuerung, adresse, port):
    server = Server((adresse, port), type('Seite', (Webseite,), {'s': steuerung, 'nur_mac': adresse == '127.0.0.1'}))
    server.sicherung = sicher.Verschluesselung(os.path.join(steuerung.ablage.ordner, 'zertifikat.pem'), lambda: [
        urllib.parse.urlsplit(u).hostname for u in adressen(server.server_address[1])])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def adressen(port):
    """Adressen, unter denen andere Geräte im Heimnetz das Cockpit finden."""
    l = []
    try:
        name = subprocess.run(['scutil', '--get', 'LocalHostName'], capture_output=True, text=True, timeout=3).stdout.strip()
        l += ['http://%s.local:%d' % (name, port)] if name else []
    except (OSError, subprocess.SubprocessError):
        pass
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('192.0.2.1', 9))     # sendet nichts, fragt nur nach der eigenen Adresse
            l.append('http://%s:%d' % (s.getsockname()[0], port))
        except OSError:
            pass
    return l


def laeuft_schon(port):
    """Antwortet auf diesem Port schon ein Cockpit?"""
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/stand' % port, timeout=2) as a:
            return 'verbindung' in json.load(a)
    except (OSError, ValueError):
        return False


def funkprotokoll(pfad):
    """Jede Auffälligkeit im Funk mit Uhrzeit, höchstens zweimal 2 MB"""
    datei = logging.handlers.RotatingFileHandler(pfad, maxBytes=2_000_000, backupCount=1, encoding='utf-8', delay=True)
    datei.setFormatter(logging.Formatter('%(message)s'))
    return lambda b: datei.emit(logging.LogRecord('funk', logging.INFO, '', 0, json.dumps({'zeit': time.strftime('%Y-%m-%d %H:%M:%S'), **b}), None, None))


def main(argv=None):
    ap = argparse.ArgumentParser(description='Renn-Cockpit für Carrera DIGITAL 124/132 im Browser.')
    ap.add_argument('geraet', nargs='?', help='USB-Port (/dev/cu.…) oder AppConnect-Adresse; ohne: automatisch suchen')
    ap.add_argument('--demo', action='store_true', help='ohne Bahn, mit erfundenen Autos')
    ap.add_argument('--tempo', type=float, default=1.0, help='Demo schneller laufen lassen, z. B. 5')
    ap.add_argument('--port', type=int, default=8132)
    ap.add_argument('--nur-mac', action='store_true', help='nur auf diesem Mac erreichbar, nicht im Heimnetz')
    ap.add_argument('--pi', default=draht.PI, help='Funk-Pi für virtuelle Regler, ssh-Ziel (%(default)s)')
    ap.add_argument('--ohne-funk', action='store_true', help='keine virtuellen Regler für Handy und KI')
    ap.add_argument('--kamera', default='iPhone', help='Teil des Kameranamens (%(default)s); eingeschaltet wird sie im Cockpit unter „Regler“')
    ap.add_argument('--ohne-aufnahmen', action='store_true', help='kein Flugschreiber: keine Kamerabilder speichern, auch nicht bei Problemen')
    ap.add_argument('--netz', action='store_true', help='Autos mit dem neuronalen Netz erkennen (netz.onnx), ohne Antippen und ohne Bild der leeren Bahn')
    ap.add_argument('--daten', default=HIER, help='Ordner für Einstellungen, Runden und Ergebnisse')
    a = ap.parse_args(argv)

    if a.demo:
        demo = quelle.DemoCU(tempo=a.tempo, autos={**quelle.DemoCU.AUTOS, ghost.NR: (7.5, 0.05, 0)})
        oeffne = lambda: demo
        funk = draht.DemoDraht(demo)
    else:
        oeffne = lambda: quelle.verbinde(a.geraet)
        funk = draht.Draht(draht.kommando(a.pi))
    if a.ohne_funk:
        funk = None
    kamera = None
    if not a.demo:
        try:
            import auge
            kamera = auge.Auge(wunsch=a.kamera, strecke=os.path.join(HIER, 'strecke.json'), gemerkt=os.path.join(a.daten, 'kamera.json'))
            if a.netz:
                import cv2
                import netzauge
                cv2.setNumThreads(3)                    # mehr Kerne machen das Netz nicht schneller, nehmen aber KI und Funk die Zeit weg
                kamera.fuehrung = netzauge.Fuehrung(netzauge.NetzAuge())
        except ImportError:
            print('Ohne Kamera: Es fehlen numpy und opencv-python-headless, siehe README.')
    st = Steuerung(Ablage(a.daten, a.demo), oeffne, funk, kamera)
    if funk and not a.demo:
        st.plaetze.schreibe_funk = funkprotokoll(os.path.join(a.daten, 'funk-protokoll.jsonl'))
    if kamera and not a.ohne_aufnahmen:
        import aufnahme

        def gespeichert(name, anlass):
            with st.neu:
                st.r.melde(*('info', 'Aufnahme gespeichert: %s' % ', '.join(anlass)) if name else ('fehler', 'Aufnahme nicht gespeichert: %s' % anlass[0]))
                st.neu.notify_all()
        kamera.schreiber = aufnahme.Flugschreiber(os.path.join(a.daten, 'aufnahmen'), gespeichert)
    try:
        server = starte_server(st, '127.0.0.1' if a.nur_mac else '0.0.0.0', a.port)
    except OSError as e:
        if laeuft_schon(a.port):
            print('Das Cockpit läuft schon: http://localhost:%d\n'
                  'Zum Neustarten erst das andere beenden (Strg+C in dessen Terminal).' % a.port)
        else:
            print('Port %d ist von einem anderen Programm belegt (%s). Mit --port 8133 geht es trotzdem.' % (a.port, e))
        return 1
    print('Renn-Cockpit%s' % (' (Demo ohne Bahn)' if a.demo else ''))
    print('  auf diesem Mac:   http://localhost:%d' % a.port)
    for u in [] if a.nur_mac else adressen(a.port):
        print('  andere Geräte:    %s' % u)
    print('Beenden mit Strg+C.', flush=True)
    st.start()
    if funk:
        funk.start()
    if kamera:
        kamera.start()
    try:
        while st.is_alive():
            st.join(1)
    except KeyboardInterrupt:
        print('\nBeende …')
    st.schluss.set()
    with st.neu:
        st.neu.notify_all()
    if funk:
        funk.beende()                       # Gas weg, bevor die Bahn losgelassen wird
    if kamera:
        kamera.beende()
    st.join(8)                              # gibt die AppConnect sauber frei
    server.shutdown()
    return 0


if __name__ == '__main__':
    sys.exit(main())
