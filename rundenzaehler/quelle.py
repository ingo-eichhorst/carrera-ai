"""Woher die Daten kommen: echte Control Unit (USB oder AppConnect) oder die Demo-Bahn. Beide sprechen wie ControlUnit."""
import random
import time

from carreralib import ControlUnit
from carreralib.ble import BLEConnection, BleakThread

import runden

# Erst ab dieser Firmware nimmt die Control Unit Tastendrücke per Kabel oder Funk an (Quelle: OpenLap, README und race-control)
FIRMWARE_TASTEN = '5331'


class AppConnect(BLEConnection):
    """BLEConnection mit Zeitgrenzen. Das Original wartet ewig, wenn das Verbinden oder Trennen scheitert."""

    def __init__(self, adresse, timeout=3.0, verbinden=20.0):
        t = BleakThread(adresse)
        t.daemon = True
        self._BLEConnection__thread = t
        self._BLEConnection__timeout = timeout
        t.start(timeout=verbinden)

    def close(self):
        t = self._BLEConnection__thread
        try:
            t.stop(timeout=2.0)
        except Exception:       # Verbindung schon weg: Der Thread endet von selbst (daemon)
            pass
        t.join(5.0)


def suche_appconnect(dauer):
    """Adresse der ersten AppConnect in Reichweite oder None. Ist sie mit einer App verbunden, meldet sie sich nicht."""
    import asyncio

    from bleak import BleakScanner
    d = asyncio.run(BleakScanner.find_device_by_filter(lambda d, a: d.name == 'Control_Unit', timeout=dauer))
    return d.address if d else None


def verbinde(geraet=None, suchdauer=15.0):
    """Öffnet die Control Unit oder liefert None, wenn keine da ist."""
    if not geraet:
        usb = runden.usb_geraete()
        geraet = usb[0] if usb else suche_appconnect(suchdauer)
    if not geraet:
        return None
    if len(geraet.split(':')) == 6 or len(geraet.split('-')) == 5:
        return ControlUnit(AppConnect(geraet))
    return ControlUnit(geraet, timeout=3.0)


class DemoCU:
    """Erfundene Bahn: ein paar Autos mit Runden um 5 s, Ampel, Tank, Boxenstopps und gelegentlichen Abflügen."""

    # Regler: (Rundenzeit in s, Streuung, Abflug je Runde)
    AUTOS = {1: (5.0, 0.18, 0.02), 2: (5.25, 0.30, 0.03), 5: (5.1, 0.12, 0.01), 6: (5.7, 0.45, 0.05)}

    def __init__(self, tempo=1.0, saat=None, uhr=time.monotonic, version='5339', autos=None):
        self.zufall = random.Random(saat)
        self.tempo, self.uhr, self._version = tempo, uhr, version
        self.autos = dict(autos or self.AUTOS)
        self.stufen = {}                            # Grundtempo je Regler, 15 = volles Tempo
        self.hand = {}                              # Regler: Gas 0–127 vom Handy oder von der KI
        self.zeit, self.zuletzt = 0.0, uhr()        # Bahnzeit in s
        self.ampel, self.ampel_bis = 0, None
        self.tank = {n: 15.0 for n in self.autos}
        self.box = {}                               # Regler: Bahnzeit, bis zu der getankt wird
        self.ereignisse = []
        self.rest = {n: self.zufall.uniform(0.5, 4.0) for n in self.autos}

    def version(self):
        return self._version

    def close(self):
        pass

    def reset(self):
        """Uhr auf null; die Autos stehen wieder kurz vor der Linie."""
        self.zeit, self.box, self.ereignisse = 0.0, {}, []
        self.ampel_bis = None if self.ampel_bis is None else 0.0
        self.tank = {n: 15.0 for n in self.autos}
        self.rest = {n: 0.35 + 0.12 * i + self.zufall.uniform(0, 0.3) for i, n in enumerate(self.autos)}

    def press(self, taste):
        if taste != ControlUnit.START_ENTER_BUTTON_ID:
            return
        if self.ampel == 0:
            self.ampel, self.ampel_bis = 1, None                # Fahrstrom aus, alle Lichter an
        elif self.ampel == 1:
            self.ampel, self.ampel_bis = 2, self.zeit + 1.0     # Ampel läuft

    def setspeed(self, adresse, wert):
        self.stufen[adresse + 1] = wert

    def setfuel(self, adresse, wert):
        self.tank[adresse + 1] = float(wert)

    def start(self):
        self.press(ControlUnit.START_ENTER_BUTTON_ID)

    def _rundenzeit(self, n):
        mittel, streuung, abflug = self.autos[n]
        t = max(mittel - 0.45, self.zufall.gauss(mittel, streuung)) - (15 - self.tank[n]) * 0.01
        if self.zufall.random() < abflug:
            t += self.zufall.uniform(3, 7)
        return t * (1 + 0.04 * (15 - self.stufen.get(n, 15)))

    def _gas(self, n):
        """Wie schnell fährt das Auto, verglichen mit seinem eigenen Fahrer? Gas 40 ergibt wie auf der echten Bahn rund 14 s."""
        return 1.0 if n not in self.hand else 0.0 if self.hand[n] < 20 else self.hand[n] / 110

    def _weiter(self, dt):
        self.zeit += dt
        for n in self.hand:
            if n not in self.autos:                             # neues Auto vor der Linie
                self.autos[n], self.tank[n], self.rest[n] = (5.0, 0.1, 0), 15.0, 0.5
        if self.ampel_bis is not None and self.zeit >= self.ampel_bis:
            if self.ampel < 7:
                self.ampel += 1
                self.ampel_bis = self.zeit + (1.0 if self.ampel < 7 else self.zufall.uniform(0.2, 0.8))
            else:
                self.ampel, self.ampel_bis = 0, None
        if self.ampel:
            return
        for n in self.autos:
            if n in self.box:
                self.tank[n] = min(15.0, self.tank[n] + 6 * dt)
                if self.tank[n] < 14.5:
                    continue
                del self.box[n]
            if self.stufen.get(n, 15) < 5:                      # zu langsam: bleibt stehen
                continue
            self.rest[n] -= dt * self._gas(n)
            if self.rest[n] <= 0:
                self.ereignisse.append(ControlUnit.Timer(n - 1, round((self.zeit + self.rest[n]) * 1000), 1))
                if n <= 6:                                      # Ghostcar und Pace-Car tanken nicht
                    self.tank[n] = max(0.0, self.tank[n] - self.zufall.uniform(0.8, 1.2))
                if self.tank[n] < 2.5:
                    self.box[n] = True
                self.rest[n] += self._rundenzeit(n)

    def poll(self):
        jetzt = self.uhr()
        dt, self.zuletzt = (jetzt - self.zuletzt) * self.tempo, jetzt
        while dt > 0:                                           # kleine Schritte, auch bei hohem Tempo
            self._weiter(min(dt, 0.05))
            dt -= 0.05
        if self.ereignisse:
            return self.ereignisse.pop(0)
        S = ControlUnit.Status
        return S(tuple(int(self.tank.get(n, 0)) if n <= 6 else 0 for n in range(1, 9)), self.ampel, S.FUEL_MODE | S.PIT_LANE_MODE,
                 tuple(n in self.box for n in range(1, 9)), 8)
