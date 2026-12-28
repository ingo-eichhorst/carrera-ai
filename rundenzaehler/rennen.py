"""Rennlogik des Cockpits: Runden, Reihenfolge, Ampel, Zieleinlauf. Kennt weder Funk noch Webseite.

Eingaben:  durchfahrt() je Überfahrt, status() je Statusmeldung der Control Unit, takt() regelmäßig
Ausgabe:   stand() als einfaches dict (JSON) für die Anzeige

Zeiten aus der Control Unit (ts) sind Millisekunden, die eigene Uhr (lokal) zählt Sekunden.
"""
import re
import time

import arcade

TRAINING, AMPEL, LAEUFT, PAUSE, ZIEL = 'training', 'ampel', 'laeuft', 'pause', 'ziel'
QUALIFYING, RENNEN, ARCADE = 'qualifying', 'rennen', 'arcade'     # Modi; „training“ ist Modus und Phase zugleich
MODI = (TRAINING, QUALIFYING, RENNEN, ARCADE)
REGLER = 6          # Regler 1–6, auch virtuelle für KI-Autos; 7 = Ghostcar, 8 = Pace-Car der Control Unit
PACE_CAR = 8        # fährt außer Wertung
AUSZEIT_S = 120     # so lange Runden im Training sind eine Pause: Das Auto fängt neu an
NACHLAUF_S = 20     # so lange wartet der Zieleinlauf auf ein Auto, das nicht mehr kommt
FARBEN = ['#D92B1F', '#1D5FBF', '#F5B700', '#1C8C4C', '#F26A1B', '#7B3FA0', '#7E858C', '#E9E4D8']
TYPEN = ('mensch', 'ki')


def standard_einstellungen():
    namen = ['Fahrer %d' % n for n in range(1, REGLER + 1)] + ['Ghostcar', 'Pace-Car']
    return {
        'modus': TRAINING,          # im Pult gewählt; gestartet wird er erst mit dem Startknopf
        'runden': 10,
        'quali_min': 3,
        'mindest_s': 3.0,
        'fahrer': {str(i + 1): {'name': n, 'farbe': FARBEN[i], 'typ': 'mensch' if i < REGLER else 'ki'}
                   for i, n in enumerate(namen)},
        'arcade': arcade.standard(),
    }


def pruefe_einstellungen(neu, alt):
    """Übernimmt gültige Werte aus neu in eine Kopie von alt; wirft ValueError bei ungültigen."""
    erg = {**alt, 'fahrer': {k: dict(v) for k, v in alt['fahrer'].items()}}
    if not isinstance(neu, dict):
        raise ValueError('Einstellungen fehlen')
    if 'runden' in neu:
        n = neu['runden']
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 250:
            raise ValueError('Rundenzahl muss zwischen 1 und 250 liegen')
        erg['runden'] = n
    if 'modus' in neu:
        if neu['modus'] not in MODI:
            raise ValueError('Unbekannter Modus')
        erg['modus'] = neu['modus']
    if 'quali_min' in neu:
        n = neu['quali_min']
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 60:
            raise ValueError('Das Qualifying muss zwischen 1 und 60 Minuten dauern')
        erg['quali_min'] = n
    if 'arcade' in neu:
        erg['arcade'] = arcade.pruefe(neu['arcade'], alt['arcade'])
    if 'mindest_s' in neu:
        m = neu['mindest_s']
        if isinstance(m, bool) or not isinstance(m, (int, float)) or not 0 <= m <= 60:
            raise ValueError('Mindestrundenzeit muss zwischen 0 und 60 s liegen')
        erg['mindest_s'] = float(m)
    fahrer = neu.get('fahrer', {})
    if not isinstance(fahrer, dict):
        raise ValueError('Fahrerliste ungültig')
    for nr, f in fahrer.items():
        if nr not in erg['fahrer'] or not isinstance(f, dict):
            raise ValueError('Unbekannter Fahrer')
        ziel = erg['fahrer'][nr]
        if 'name' in f:
            name = ' '.join(str(f['name']).split())[:18]
            ziel['name'] = name or standard_einstellungen()['fahrer'][nr]['name']
        if 'farbe' in f:
            if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(f['farbe'])):
                raise ValueError('Farbe ungültig')
            ziel['farbe'] = f['farbe']
        if 'typ' in f:
            if f['typ'] not in TYPEN:
                raise ValueError('Fahrertyp ungültig')
            ziel['typ'] = f['typ']
    return erg


def sek(ms, stellen=3):
    """4821 -> '4,821' (deutsch, abgeschnitten wie bei der Zeitnahme üblich)."""
    if ms is None:
        return '–'
    s = '%d,%03d' % (ms // 1000, ms % 1000)
    return s[:len(s) - (3 - stellen)]


class Fahrer:
    def __init__(self, nr):
        self.nr = nr
        self.kreuz = []         # Zeitstempel aller gewerteten Überfahrten; die erste startet nur die Zeit
        self.zeiten = []        # Rundenzeiten in ms
        self.marken = []        # wann welcher Rundenstand erreicht war; Arcade fügt Runden ein oder streicht sie
        self.lokal = None       # eigene Uhr bei der letzten gewerteten Überfahrt
        self.zu_schnell = 0     # Überfahrten unter der Mindestrundenzeit
        self.boxen, self.in_box, self.tank = 0, False, None
        self.box_kreuz, self.box_getankt = 0, False     # letzter Boxenstopp: Überfahrten bis dahin, schon Sprit bekommen
        self.tank_warnung = False
        self.fertig = False     # im Ziel

    @property
    def runden(self):
        """Gewertete Runden. Außer in Arcade sind das alle gefahrenen."""
        return max(0, len(self.marken) - 1)

    @property
    def beste(self):
        return min(self.zeiten, default=None)


class Rennen:
    def __init__(self, einstellungen=None, uhr=time.monotonic, zufall=None):
        self.uhr = uhr
        self.einst = einstellungen or standard_einstellungen()
        self.start = None           # letzter Ampelwert der Control Unit
        self.tank_aktiv = self.box_da = False
        self.box_signal = None      # „in der Box“ je Auto, wie es die Control Unit zuletzt gemeldet hat
        self.startplaetze = []      # Reihenfolge aus dem letzten Qualifying, gilt für das nächste Rennen
        self.gesehen = set()        # Autos, die seit dem Programmstart gefahren sind
        self.meldungen, self._id = [], 0
        self.version = 0            # steigt bei jeder sichtbaren Änderung
        self.bei_runde = lambda f, ts: None
        self.bei_ende = lambda ergebnis: None
        self.phase, self.modus, self.los_lokal = TRAINING, TRAINING, None
        self.arcade = arcade.Arcade(self, zufall)
        self._leeren(TRAINING)

    # ---- Zustand -------------------------------------------------------------------------------

    def _leeren(self, phase, modus=TRAINING):
        self.phase, self.modus = phase, modus
        self.fahrer = {}
        self.ziel_runden = self.einst['runden']
        self.sieger = None
        self.schluss_lokal = None   # ab hier läuft der Nachlauf: Sieger im Ziel oder Qualifying-Zeit um
        self.zeit_um = False
        self.quali_s = self.einst['quali_min'] * 60
        self.ergebnis = None
        self.versatz, self.letzter_ts, self.letzter_lokal = 0, None, None
        self.los_lokal, self.pause_seit, self.pausen, self.ende_lokal = None, None, 0.0, None
        self.letzte_runde_gemeldet = False
        self.vorab = []             # Überfahrten, die vor der Meldung „Ampel aus“ ankamen
        self.arcade.leeren()
        self.version += 1

    def name(self, nr):
        return self.einst['fahrer'][str(nr)]['name']

    def melde(self, art, text, sprich=None, **mehr):
        self._id += 1
        self.meldungen = (self.meldungen + [{'id': self._id, 'art': art, 'text': text, 'sprich': sprich, **mehr}])[-30:]
        self.version += 1

    # ---- Bedienung -----------------------------------------------------------------------------

    def training(self):
        self._leeren(TRAINING)

    def qualifying(self):
        """Zeitfahren: Die Uhr startet mit der ersten Überfahrt, es zählt nur die beste Runde."""
        self._leeren(LAEUFT, QUALIFYING)
        self.melde('info', 'Qualifying: %d min. Die Uhr startet mit der ersten Überfahrt.' % (self.quali_s // 60),
                   'Qualifying. Die schnellste Runde zählt.')

    def vorbereiten(self, modus=RENNEN):
        """Rennen scharf stellen: alles auf null, warten, bis die Ampel erlischt."""
        self._leeren(AMPEL, modus)
        art = 'Arcade-Rennen' if modus == ARCADE else 'Rennen'
        self.melde('info', '%s über %d Runden' % (art, self.ziel_runden),
                   '%s über %d Runden. Autos vor die Linie.' % (art, self.ziel_runden))

    def losfahren(self):
        """Ampel aus (oder Start ohne Ampel)."""
        if self.phase != AMPEL:
            return
        self.phase = LAEUFT
        self.los_lokal = self.uhr()
        self.melde('start', 'Los!', 'Los!')
        # Die Control Unit meldet Überfahrten vor dem Status. Was gerade eben kam, gehört schon zum Rennen.
        vorab, self.vorab = self.vorab, []
        for nr, ts, sektor, lokal in vorab:
            if self.los_lokal - lokal <= 1.0:
                self.durchfahrt(nr, ts, sektor)

    def beenden(self):
        """Rennen werten: von allein, wenn alle im Ziel sind, oder von Hand."""
        if self.phase not in (LAEUFT, PAUSE):
            return
        self.phase = ZIEL
        self.ende_lokal = self.uhr()
        self.arcade.effekte = []
        quali = self.modus == QUALIFYING
        liste = [f for f in self.wertung() if f.kreuz]
        beginn = min((f.kreuz[0] for f in liste), default=0)
        self.ergebnis = [{
            'platz': i + 1, 'nr': f.nr, **self.einst['fahrer'][str(f.nr)], 'runden': f.runden, 'im_ziel': f.fertig,
            'gesamt_ms': f.kreuz[-1] - beginn, 'beste_ms': f.beste, 'zeiten_ms': list(f.zeiten), 'boxen': f.boxen,
        } for i, f in enumerate(liste)]
        if quali:
            vorzeitig = not self.zeit_um
            self.startplaetze = [f.nr for f in liste if f.beste]
            if self.startplaetze:
                self.sieger = self.startplaetze[0]
                self.melde('sieg', 'Pole-Position: %s' % self.name(self.sieger), 'Pole-Position für %s!' % self.name(self.sieger))
            else:
                self.melde('ende', 'Qualifying ohne Zeiten beendet', 'Qualifying beendet')
        else:
            vorzeitig = self.sieger is None
            self.startplaetze = []
            self.melde('ende', 'Rennen vorzeitig beendet' if vorzeitig else 'Rennen beendet', 'Rennen beendet' if vorzeitig else None)
        self.bei_ende({'modus': self.modus, 'ziel_runden': self.ziel_runden, 'dauer_s': self.quali_s if quali else None,
                       'vorzeitig': vorzeitig, 'ergebnis': self.ergebnis, 'ereignisse': self.arcade.protokoll})

    def setze_einstellungen(self, neu):
        self.einst = pruefe_einstellungen(neu, self.einst)
        if self.phase in (TRAINING, AMPEL):
            self.ziel_runden = self.einst['runden']
        self.version += 1

    def aendere_runden(self, f, um):
        """Arcade: eine Runde schenken (+1) oder streichen (-1)."""
        if um > 0:
            f.marken.append(self._jetzt_ts())
            self._letzte_runde(f)
        elif f.runden:
            f.marken.pop()
        self.version += 1

    def _jetzt_ts(self):
        return self.letzter_ts + max(0, round((self.uhr() - self.letzter_lokal) * 1000))

    # ---- Meldungen der Control Unit ------------------------------------------------------------

    def status(self, start, tank=None, box=None, tank_aktiv=False, box_da=False):
        vorher, self.start = self.start, start
        self.box_da = box_da
        was = 'Qualifying' if self.modus == QUALIFYING else 'Rennen'
        if vorher != start:
            self.version += 1
            if start == 9:
                self.melde('warnung', 'Fehlstart', 'Fehlstart!')
        if self.phase == AMPEL and vorher and start == 0:
            self.losfahren()
        elif self.phase == LAEUFT and vorher == 0 and start:
            self.phase, self.pause_seit = PAUSE, self.uhr()
            self.melde('info', was + ' unterbrochen', was + ' unterbrochen')
        elif self.phase == PAUSE and start == 0:
            self._pause_ende()
            self.melde('start', 'Weiter geht’s', 'Weiter geht es')
        if tank_aktiv != self.tank_aktiv:
            self.tank_aktiv = tank_aktiv
            self.version += 1
        signal_vorher = self.box_signal
        if box is not None:
            self.box_signal = [bool(b) for b in box]
        for f in self.fahrer.values():
            tank_vorher = f.tank
            # Ghostcar und Pace-Car haben keinen Tank, die Control Unit meldet für sie immer 0
            if tank is not None and f.nr <= REGLER and f.tank != tank[f.nr - 1]:
                f.tank = tank[f.nr - 1]
                self.version += 1
                if f.tank > 5:
                    f.tank_warnung = False
                elif tank_aktiv and f.tank <= 2 and not f.tank_warnung and self.phase in (TRAINING, LAEUFT):
                    f.tank_warnung = True
                    self.melde('warnung', '%s: Tank fast leer' % self.name(f.nr), '%s muss tanken' % self.name(f.nr))
            if f.tank is not None:
                self.arcade.tankstand(f)
            if box is not None:
                self._box(f, signal_vorher, 0 if None in (tank_vorher, f.tank) else f.tank - tank_vorher)

    def _box(self, f, signal_vorher, getankt):
        """Boxenstopp erkennen. Die Control Unit meldet „in der Box“ noch mehrere Runden nach der Ausfahrt, auch über einen
        Rennstart hinweg. Darum zählt nur ein neu einsetzendes Signal oder, bei stehendem Signal, erneutes Tanken."""
        an = self.box_signal[f.nr - 1]
        neu = an and signal_vorher is not None and not signal_vorher[f.nr - 1]
        nochmal = an and not f.in_box and getankt > 0 and len(f.kreuz) > f.box_kreuz and not self.arcade.stellt_tank(f.nr)
        if neu or nochmal:
            f.in_box, f.box_kreuz, f.box_getankt = True, len(f.kreuz), getankt > 0
            f.boxen += 1
            self.arcade.box(f)
            self.version += 1
        elif f.in_box:
            f.box_getankt |= getankt > 0
            if not an or getankt < 0 and f.box_getankt:     # verbraucht das Auto nach dem Tanken wieder Sprit, ist es draußen
                f.in_box = False
                self.version += 1

    def _pause_ende(self):
        dauer = self.uhr() - self.pause_seit
        self.pausen += dauer
        if self.los_lokal is None:          # Qualifying, noch niemand gefahren
            self.pausen = 0.0
        if self.schluss_lokal is not None:
            self.schluss_lokal += dauer
        for f in self.fahrer.values():
            f.lokal += dauer
        self.phase, self.pause_seit = LAEUFT, None

    def durchfahrt(self, nr, ts, sektor=1):
        """Eine Überfahrt. Liefert 'los', 'runde', 'zu_schnell' oder None (nicht gewertet)."""
        if sektor != 1 or not 1 <= nr <= 8:     # Check Lanes sind Zwischenzeiten, keine Runden
            return None
        self.gesehen.add(nr)
        jetzt = self.uhr()
        if self.phase == AMPEL:
            self.vorab = [v for v in self.vorab if jetzt - v[3] <= 1.0] + [(nr, ts, sektor, jetzt)]
            return None
        if self.phase not in (TRAINING, LAEUFT, PAUSE):
            return None
        # Springt die Uhr der Control Unit zurück (aus- und eingeschaltet), läuft die Zeit nach der eigenen Uhr weiter
        if self.letzter_ts is not None and ts + self.versatz < self.letzter_ts - 2000:
            self.versatz = self.letzter_ts + round((jetzt - self.letzter_lokal) * 1000) - ts
        ts += self.versatz
        if self.letzter_ts is None or ts > self.letzter_ts:
            self.letzter_ts, self.letzter_lokal = ts, jetzt

        f = self.fahrer.get(nr)
        if f is None:
            f = self.fahrer[nr] = Fahrer(nr)
        if f.fertig or (f.kreuz and ts <= f.kreuz[-1]):     # im Ziel oder doppelt gemeldet
            return None
        quali = self.modus == QUALIFYING
        if quali and self.los_lokal is None and self.phase == LAEUFT:
            self.los_lokal = jetzt
        if not f.kreuz or ((self.phase == TRAINING or quali) and ts - f.kreuz[-1] > AUSZEIT_S * 1000):
            f.kreuz = [ts]
            f.marken = f.marken or [ts]
            f.box_kreuz = 0
            f.lokal = jetzt
            f.fertig = self.zeit_um
            self.version += 1
            return 'los'
        t = ts - f.kreuz[-1]
        if t < self.einst['mindest_s'] * 1000:
            f.zu_schnell += 1
            self.version += 1
            if f.zu_schnell in (1, 5):
                self.melde('warnung', '%s: Überfahrt nach %s s nicht gezählt. Zwei Autos auf Regler %d?'
                           % (self.name(nr), sek(t, 1), nr))
            return 'zu_schnell'

        vorn = self._fuehrender()
        beste_aller = min((g.beste for g in self.fahrer.values() if g.beste and g.nr != PACE_CAR), default=None)
        mal = self.arcade.zaehlt(f, t)
        if self.phase != TRAINING and not quali:
            mal = min(mal, self.ziel_runden - f.runden)
        f.kreuz.append(ts)
        if len(f.kreuz) > f.box_kreuz + 1:      # eine ganze Runde seit dem Stopp: nicht mehr in der Box
            f.in_box = False
        f.zeiten.append(t)
        f.marken += [max(ts, f.marken[-1])] * mal       # geschenkte Runden tragen die eigene Uhr, die kann etwas vorgehen
        f.lokal = jetzt
        self.version += 1
        if nr != PACE_CAR:
            if beste_aller is not None and t < beste_aller:
                self.melde('bestzeit', 'Bestzeit %s: %s s' % (self.name(nr), sek(t)),
                           'Bestzeit, %s, %s' % (self.name(nr), sek(t, 2)))
            if quali:
                f.fertig = self.zeit_um         # die angefangene Runde durfte noch zu Ende gefahren werden
            elif self.phase != TRAINING:
                self._rennrunde(f, vorn, jetzt)
        self.bei_runde(f, ts)
        return 'runde'

    def _rennrunde(self, f, vorn, jetzt):
        if self.sieger is not None:             # nach dem Sieger endet das Rennen für jeden an der Linie
            f.fertig = True
        elif f.runden >= self.ziel_runden:
            f.fertig, self.sieger, self.schluss_lokal = True, f.nr, jetzt
            self.melde('sieg', '%s gewinnt!' % self.name(f.nr), '%s gewinnt das Rennen!' % self.name(f.nr))
        else:
            neu = self._fuehrender()
            if vorn is not None and neu is not vorn and neu is f:
                self.melde('fuehrung', '%s führt' % self.name(f.nr), '%s übernimmt die Führung' % self.name(f.nr))
            self._letzte_runde(f)
            vorn = self._fuehrender()
            self.arcade.an_der_linie(f)
            neu = self._fuehrender()
            if vorn is not None and neu is not None and neu is not vorn:        # durch ein Ereignis
                self.melde('fuehrung', '%s führt' % self.name(neu.nr), '%s übernimmt die Führung' % self.name(neu.nr))

    def _letzte_runde(self, f):
        if f.runden == self.ziel_runden - 1 and not self.letzte_runde_gemeldet and self.ziel_runden > 1:
            self.letzte_runde_gemeldet = True
            self.melde('info', 'Letzte Runde', 'Letzte Runde!')

    def takt(self):
        """Regelmäßig aufrufen: beendet Effekte, das Qualifying nach Zeit und das Rennen, wenn alle im Ziel sind
        oder ein Auto nicht mehr kommt."""
        if self.phase in (TRAINING, LAEUFT):
            self.arcade.takt()
        if self.phase != LAEUFT:
            return
        if self.modus == QUALIFYING and not self.zeit_um and self.rest_ms() == 0:
            self.zeit_um, self.schluss_lokal = True, self.uhr()
            self.melde('zeit', 'Zeit um! Angefangene Runden zählen noch.', 'Die Zeit ist um. Letzte Runde zu Ende fahren.')
        if self.schluss_lokal is None:
            return
        offen = [f for f in self.fahrer.values() if f.kreuz and not f.fertig and f.nr != PACE_CAR]
        if not offen or self.uhr() - self.schluss_lokal > NACHLAUF_S:
            self.beenden()

    # ---- Wertung -------------------------------------------------------------------------------

    def wertung(self):
        """Training und Qualifying: nach Bestzeit. Rennen: nach Runden, bei Gleichstand wer den Stand zuerst erreicht hat."""
        l = [f for f in self.fahrer.values() if f.nr != PACE_CAR]
        if self.modus in (TRAINING, QUALIFYING):
            return sorted(l, key=lambda f: (f.beste is None, f.beste or 0, f.nr))
        return sorted(l, key=lambda f: (-f.runden, not f.kreuz, f.marken[-1] if f.marken else 0, f.nr))

    def noch_runden(self):
        """{Nummer: höchstens so viele Runden bis ins Ziel}, damit niemand kurz vor Schluss noch tankt. Leer, solange kein Rennen läuft. Ist der Erste im Ziel, zählt für alle nur noch die laufende Runde."""
        v = self._fuehrender() if self.phase == LAEUFT and self.modus in (RENNEN, ARCADE) else None
        if not v:
            return {}
        rest = self.ziel_runden - v.runden
        schneller = lambda f: max(1.0, v.beste / f.beste) if v.beste and f.beste else 1.0
        return {f.nr: max(0, min(self.ziel_runden - f.runden, int(rest * schneller(f) + .999) + 1)) for f in self.fahrer.values()}

    def _fuehrender(self):
        l = self.wertung()
        return l[0] if l and l[0].runden else None

    def abstand(self, f, vorn):
        """(ms, Runden) hinter dem Führenden, gemessen an der letzten Überfahrt, die beide gemacht haben."""
        if f is vorn:
            return None, 0
        if self.modus in (TRAINING, QUALIFYING):
            return (f.beste - vorn.beste if f.beste and vorn.beste else None), 0
        if not f.kreuz or not vorn.kreuz:
            return None, 0
        n = f.runden
        ueberrundet = sum(1 for ts in vorn.marken[n + 1:] if ts <= f.marken[n])
        ueberrundet = max(ueberrundet, vorn.runden - n - 1)
        return (None, ueberrundet) if ueberrundet > 0 else (max(0, f.marken[n] - vorn.marken[n]), 0)

    def rennzeit(self):
        if self.los_lokal is None:
            return None
        bis = self.ende_lokal or self.pause_seit or self.uhr()
        return round((bis - self.los_lokal - self.pausen) * 1000)

    def rest_ms(self):
        """Restzeit im Qualifying."""
        return max(0, self.quali_s * 1000 - (self.rennzeit() or 0)) if self.modus == QUALIFYING else None

    def stand(self):
        jetzt = self.pause_seit or self.ende_lokal or self.uhr()
        reihen = self.wertung()
        vorn = reihen[0] if reihen else None
        beste = min((f.beste for f in reihen if f.beste), default=None)
        zeilen = []
        for i, f in enumerate(reihen + [f for f in self.fahrer.values() if f.nr == PACE_CAR]):
            ms, rd = self.abstand(f, vorn) if vorn and f.nr != PACE_CAR else (None, 0)
            zeilen.append({
                'nr': f.nr, **self.einst['fahrer'][str(f.nr)], 'platz': i + 1 if f.nr != PACE_CAR else None,
                'runden': f.runden, 'gefahren': len(f.zeiten), 'letzte_ms': f.zeiten[-1] if f.zeiten else None, 'beste_ms': f.beste,
                'ist_bestzeit': f.beste is not None and f.beste == beste, 'abstand_ms': ms, 'abstand_runden': rd,
                'laeuft_ms': None if f.fertig or f.lokal is None else max(0, round((jetzt - f.lokal) * 1000)),
                'tank': f.tank if self.tank_aktiv else None, 'boxen': f.boxen, 'in_box': f.in_box,
                'zu_schnell': f.zu_schnell, 'fertig': f.fertig, 'verlauf_ms': f.zeiten[-12:],
                'effekte': self.arcade.anzeige(f.nr),
            })
        return {
            'phase': self.phase, 'modus': self.modus, 'ampel': self.start, 'ziel_runden': self.ziel_runden,
            'runde': min(self.ziel_runden, max((f.runden for f in reihen), default=0) + 1),
            'rennzeit_ms': self.rennzeit(), 'rest_ms': self.rest_ms(), 'zeit_um': self.zeit_um,
            'startplaetze': [self.name(nr) for nr in self.startplaetze],
            'uhr_laeuft': self.phase == LAEUFT and self.los_lokal is not None, 'sieger': self.sieger,
            'zeilen': zeilen, 'ergebnis': self.ergebnis, 'meldungen': self.meldungen, 'einstellungen': self.einst,
            'warten_auf': sorted(self.gesehen - set(self.fahrer)), 'version': self.version,
        }
