"""Arcade-Rennen: Wer hinten liegt, bekommt Boni, wer vorn liegt, Pannen.

Jedes Ereignis trifft ein Auto genau dann, wenn es über die Linie fährt. Ob Bonus oder Panne, entscheidet der Platz: Der Erste
bekommt immer eine Panne, der Letzte immer einen Bonus, dazwischen entscheidet das Los. In der letzten Runde passiert nichts mehr.

Was ein Ereignis braucht (Feld „braucht“):
  ''        nur die Wertung, geht immer
  'tempo'   Grundtempo je Auto an der Control Unit, nur Regler 1–6
  'tank'    Tankstand je Auto an der Control Unit, nur Regler 1–4 und nur im Tankmodus
  'box'     angeschlossene Boxengasse
"""
import collections
import random

BONUS, PANNE = True, False
Ereignis = collections.namedtuple('Ereignis', 'id name gut braucht text')
EREIGNISSE = [Ereignis(*e) for e in [
    ('turbo', 'Turbo', BONUS, 'tempo', 'Zwei Runden lang volle Kraft.'),
    ('windschatten', 'Windschatten', BONUS, 'tempo', 'Vier Runden lang etwas schneller.'),
    ('freie_bahn', 'Freie Bahn', BONUS, 'tempo', 'Alle vor dir bremsen sechs Sekunden lang.'),
    ('abkuerzung', 'Abkürzung', BONUS, '', 'Eine Runde geschenkt.'),
    ('doppelt', 'Doppelte Runde', BONUS, '', 'Die nächste Runde zählt doppelt.'),
    ('attacke', 'Attacke', BONUS, '', 'Fahr die nächste Runde schneller als die letzte, dann zählt sie doppelt.'),
    ('klau', 'Rundenklau', BONUS, '', 'Du stibitzt dem Ersten eine Runde.'),
    ('schutz', 'Schutzengel', BONUS, '', 'Die nächste Panne prallt an dir ab.'),
    ('boxenbonus', 'Boxengeschenk', BONUS, 'box', 'Dein nächster Boxenstopp schenkt dir eine Runde.'),
    ('wundersprit', 'Wundersprit', BONUS, 'tank', 'Voller Tank und drei Runden ohne Verbrauch.'),
    ('zaehler', 'Zählerdefekt', PANNE, '', 'Diese Runde hat niemand gezählt.'),
    ('oelspur', 'Ölspur', PANNE, '', 'Fahr die nächste Runde 1 s langsamer als deine Bestzeit, sonst zählt sie nicht.'),
    ('kontrolle', 'Zeitkontrolle', PANNE, '', 'Bleib in der nächsten Runde höchstens 0,5 s über deiner Bestzeit, sonst zählt sie nicht.'),
    ('verwechslung', 'Verwechslung', PANNE, '', 'Die Rennleitung vertauscht dich mit dem Auto hinter dir.'),
    ('strafe', 'Boxenstrafe', PANNE, 'box', 'Fahr in den nächsten drei Runden in die Box, sonst zählt eine Runde nicht.'),
    ('motor', 'Motorschaden', PANNE, 'tempo', 'Zwei Runden lang weniger Kraft.'),
    ('reifen', 'Reifenplatzer', PANNE, 'tempo', 'Eine Runde lang im Schneckentempo.'),
    ('zuendung', 'Zündaussetzer', PANNE, 'tempo', 'Dreimal geht kurz der Motor aus.'),
    ('wild', 'Wildwechsel', PANNE, 'tempo', 'Vollbremsung! Zwei Sekunden Stillstand.'),
    ('leck', 'Tankleck', PANNE, 'tank', 'Die Hälfte vom Sprit ist weg.'),
]]
NACH_ID = {e.id: e for e in EREIGNISSE}
HAEUFIGKEIT = {'selten': (12, 20), 'normal': (6, 10), 'oft': (3, 6)}     # Sekunden zwischen zwei Ereignissen
TEMPO_REGLER, TANK_REGLER = 6, 4
NEBENHER = ('schutz', 'boxenbonus', 'gelb')      # hindern kein neues Ereignis
BASIS_MAX = 11                  # Arcade-Tempo; darüber bleibt Luft für den Turbo (höchste Stufe 15)
KRAFT = {'turbo': 4, 'windschatten': 2, 'motor': -3, 'reifen': -5, 'gelb': -4}     # Stufen mehr oder weniger
STEHT = 1                       # Stufe für „Motor aus“
RUNDEN = {'turbo': 2, 'windschatten': 4, 'motor': 2, 'reifen': 1, 'wundersprit': 3, 'strafe': 3, 'doppelt': 1, 'attacke': 1,
          'oelspur': 1, 'kontrolle': 1}
SEKUNDEN = {'gelb': 6, 'zuendung': 6, 'wild': 2}
RUNDE_MAX_S = 20                # Tempo-Ereignisse enden spätestens nach so vielen Sekunden je Runde
TEST_S, TEST_STUFE = 8, 5       # Tempotest: so lange fährt das Auto langsam
TANK_FRIST_S = 4                # so lange darf die Control Unit brauchen, bis sie den gestellten Tankstand meldet


def standard():
    return {'haeufigkeit': 'normal', 'tempo': 15, 'aus': []}


def pruefe(neu, alt):
    if not isinstance(neu, dict):
        raise ValueError('Arcade-Einstellungen ungültig')
    erg = {**alt, **{k: neu[k] for k in ('haeufigkeit', 'tempo', 'aus') if k in neu}}
    if not isinstance(erg['haeufigkeit'], str) or erg['haeufigkeit'] not in HAEUFIGKEIT:
        raise ValueError('Häufigkeit ungültig')
    if isinstance(erg['tempo'], bool) or not isinstance(erg['tempo'], int) or not 5 <= erg['tempo'] <= 15:
        raise ValueError('Das normale Tempo muss zwischen 5 und 15 liegen')
    if not isinstance(erg['aus'], list) or not all(isinstance(i, str) and i in NACH_ID for i in erg['aus']):
        raise ValueError('Unbekanntes Ereignis')
    erg['aus'] = sorted(set(erg['aus']))
    return erg


class Effekt:
    def __init__(self, id, nr, runden=None, bis=None):
        self.id, self.nr, self.runden, self.bis = id, nr, runden, bis      # endet nach Runden oder zur Zeit bis (s)
        self.beginn = 0.0

    @property
    def name(self):
        return 'Gelbe Flagge' if self.id == 'gelb' else 'Tempotest' if self.id == 'test' else NACH_ID[self.id].name

    @property
    def gut(self):
        return self.id in NACH_ID and NACH_ID[self.id].gut


class Arcade:
    """Verlost Ereignisse und führt laufende Effekte. Die Wertung selbst liegt in Rennen."""

    def __init__(self, r, zufall=None):
        self.r, self.zufall = r, zufall or random.Random()
        self.gestellt = set()       # Autos, deren Tempo dieses Programm verändert hat
        self.tank_wirkt = None      # None = noch nicht probiert
        self.leeren()

    def leeren(self):
        self.effekte, self.protokoll = [], []
        self.naechstes = None       # Rennsekunde, ab der das nächste Auto an der Linie dran ist
        self.zuletzt, self.letzter = collections.deque(maxlen=3), None
        self.tank_soll, self.tank_probe = {}, None
        self.tank_gestellt = {}     # Regler -> wann dieses Programm zuletzt den Tank stellen wollte

    @property
    def einst(self):
        return self.r.einst['arcade']

    @property
    def aktiv(self):
        return self.r.modus == 'arcade' and self.r.phase in ('ampel', 'laeuft', 'pause')

    def uhr(self):
        """Sekunden; steht im Rennen während einer Unterbrechung still."""
        t = self.r.rennzeit()
        return self.r.uhr() if t is None else t / 1000

    def hat(self, nr, id=None):
        return next((e for e in self.effekte if e.nr == nr and (e.id == id if id else e.id not in NEBENHER)), None)

    # ---- Was die Control Unit tun soll ---------------------------------------------------------

    def tempo_soll(self):
        """Regler -> Grundtempo. Leer, solange dieses Programm kein Tempo verändert hat."""
        normal = self.einst['tempo']
        mitspielen = self.aktiv and any(e.braucht == 'tempo' and e.id not in self.einst['aus'] for e in EREIGNISSE)
        if mitspielen or any(e.id == 'test' for e in self.effekte):
            self.gestellt |= set(range(1, TEMPO_REGLER + 1)) if mitspielen else {e.nr for e in self.effekte}
        soll, t = {}, self.uhr()
        for nr in sorted(self.gestellt):
            stufe = min(normal, BASIS_MAX) if mitspielen else normal
            for e in (e for e in self.effekte if e.nr == nr and (mitspielen or e.id == 'test')):
                if e.id == 'test':
                    stufe = min(TEST_STUFE, stufe)
                elif e.id == 'wild' or (e.id == 'zuendung' and (t - e.beginn) % 2.5 < 1):
                    stufe = -99
                else:
                    stufe += KRAFT.get(e.id, 0)
            soll[nr] = max(STEHT, min(15, stufe))
        return soll

    def alle_normal(self):
        self.effekte = [e for e in self.effekte if e.id != 'test']
        self.gestellt = set(range(1, TEMPO_REGLER + 1))

    def tempotest(self):
        """Ein Auto fährt kurz langsam. Nur so zeigt sich, ob die Control Unit das Tempo während der Fahrt annimmt."""
        if self.r.phase != 'training':
            raise ValueError('Der Test geht nur im Freien Training')
        autos = [f for f in self.r.fahrer.values() if f.nr <= TEMPO_REGLER and f.lokal is not None and self.r.uhr() - f.lokal < 30]
        if not autos:
            raise ValueError('Fahr erst mit einem Auto über die Linie')
        f = max(autos, key=lambda f: f.lokal)
        self.effekte = [e for e in self.effekte if e.id != 'test']
        self._neu('test', f.nr, sekunden=TEST_S)
        self.r.melde('info', '%s fährt jetzt %d s langsam. Merkst du es?' % (self.r.name(f.nr), TEST_S), 'Tempotest')

    # ---- Verlosung -----------------------------------------------------------------------------

    def _plane(self):
        self.naechstes = self.uhr() + self.zufall.uniform(*HAEUFIGKEIT[self.einst['haeufigkeit']])

    def _neu(self, id, nr, sekunden=None):
        e = Effekt(id, nr, RUNDEN.get(id))
        e.beginn = self.uhr()
        if sekunden is None:
            sekunden = SEKUNDEN.get(id) or (RUNDE_MAX_S * e.runden if id in KRAFT else None)
        e.bis = None if sekunden is None else e.beginn + sekunden
        self.effekte.append(e)
        self.r.version += 1

    def _karte(self, f, e, text=None):
        self.protokoll.append({'nr': f.nr, 'id': e.id, 'name': e.name, 'runde': f.runden})
        name = self.r.name(f.nr)
        self.r.melde('bonus' if e.gut else 'panne', '%s: %s' % (name, e.name), '%s: %s!' % (name, e.name),
                     karte={'nr': f.nr, 'fahrer': name, 'farbe': self.r.einst['fahrer'][str(f.nr)]['farbe'],
                            'titel': e.name, 'text': text or e.text, 'gut': e.gut})

    def _passt(self, e, f, reihe):
        """Kann dieses Ereignis das Auto gerade treffen?"""
        platz, vorn = reihe.index(f), reihe[0]
        if e.id in self.einst['aus'] or e.id in self.zuletzt:
            return False
        if e.braucht == 'tempo' and f.nr > TEMPO_REGLER:
            return False
        if e.braucht == 'tank' and (f.nr > TANK_REGLER or not self.r.tank_aktiv or f.tank is None or self.tank_wirkt is False):
            return False
        if e.braucht == 'box' and (not self.r.box_da or (self.r.box_signal or [False] * 8)[f.nr - 1]):
            return False                                    # solange das Signal steht, ist der nächste Stopp nicht sicher zu erkennen
        ziel = self.r.ziel_runden
        return {
            'freie_bahn': lambda: any(g.nr <= TEMPO_REGLER and not g.fertig for g in reihe[:platz]),
            'abkuerzung': lambda: vorn.runden - f.runden >= 1 and f.runden + 1 < ziel,
            'klau': lambda: vorn.runden - f.runden >= 2 and f.runden + 1 < ziel,
            'doppelt': lambda: f.runden + 2 <= ziel,
            'attacke': lambda: f.runden + 2 <= ziel and bool(f.zeiten),
            'schutz': lambda: not self.hat(f.nr, 'schutz'),
            'boxenbonus': lambda: f.runden + 3 <= ziel and not self.hat(f.nr, 'boxenbonus'),
            'wundersprit': lambda: f.tank <= 12,
            'zaehler': lambda: f.runden >= 1,
            'oelspur': lambda: f.beste is not None,
            'kontrolle': lambda: f.beste is not None,
            'verwechslung': lambda: platz + 1 < len(reihe) and reihe[platz + 1].runden >= max(1, f.runden - 1),
            'strafe': lambda: f.runden + 4 <= ziel,
            'leck': lambda: f.tank >= 6,
        }.get(e.id, lambda: True)()

    def an_der_linie(self, f):
        """Auto f hat gerade eine Runde beendet: Trifft es jetzt ein Ereignis?"""
        r = self.r
        if not self.aktiv or r.sieger is not None or r.letzte_runde_gemeldet or f.nr == 8:
            return
        if self.naechstes is None:                          # die erste Runde bleibt ruhig
            self.naechstes = self.uhr() + self.zufall.uniform(0, HAEUFIGKEIT[self.einst['haeufigkeit']][0])
            return
        reihe = [g for g in r.wertung() if g.kreuz]
        if self.uhr() < self.naechstes or self.hat(f.nr) or (f.nr == self.letzter and len(reihe) > 1):
            return
        hinten = reihe.index(f) / (len(reihe) - 1) if len(reihe) > 1 else .5
        gut = self.zufall.random() < hinten
        auswahl = [e for e in EREIGNISSE if e.gut == gut and self._passt(e, f, reihe)]
        if auswahl:                                         # sonst ist das nächste Auto an der Linie dran
            self.ausloesen(self.zufall.choice(auswahl), f, reihe)

    def ausloesen(self, e, f, reihe):
        self.zuletzt.append(e.id)
        self.letzter = f.nr
        self._plane()
        schutz = not e.gut and self.hat(f.nr, 'schutz')
        if schutz:
            self.effekte.remove(schutz)
            return self._karte(f, NACH_ID['schutz'], 'Hält „%s“ von dir ab.' % e.name)
        text = None
        if e.id == 'abkuerzung':
            self.r.aendere_runden(f, 1)
        elif e.id == 'klau':
            opfer, schutz = reihe[0], self.hat(reihe[0].nr, 'schutz')
            if schutz:
                self.effekte.remove(schutz)
                text = 'Daneben: %s hat einen Schutzengel.' % self.r.name(opfer.nr)
            else:
                self.r.aendere_runden(opfer, -1)
                self.r.aendere_runden(f, 1)
                text = 'Eine Runde von %s stibitzt.' % self.r.name(opfer.nr)
        elif e.id == 'zaehler':
            self.r.aendere_runden(f, -1)
        elif e.id == 'verwechslung':
            g = reihe[reihe.index(f) + 1]
            f.marken, g.marken = g.marken, f.marken
            text = 'Die Rennleitung vertauscht dich mit %s.' % self.r.name(g.nr)
        elif e.id == 'freie_bahn':
            for g in reihe[:reihe.index(f)]:
                if g.nr <= TEMPO_REGLER and not g.fertig and not self.hat(g.nr, 'gelb'):
                    self._neu('gelb', g.nr)
        elif e.id == 'leck':
            self._stelle_tank(f, max(1, f.tank // 2))
        else:
            if e.id == 'wundersprit':
                self._stelle_tank(f, 15)
            self._neu(e.id, f.nr)
        self._karte(f, e, text)
        self.r.version += 1

    # ---- Laufende Effekte ----------------------------------------------------------------------

    def zaehlt(self, f, t):
        """Wie oft zählt die eben gefahrene Runde (t in ms)? Aufruf, bevor sie eingetragen ist."""
        if not self.aktiv:
            return 1
        mal = 1
        for e in [e for e in self.effekte if e.nr == f.nr and e.runden is not None]:
            e.runden -= 1
            if e.runden > 0:
                continue
            self.effekte.remove(e)
            name = self.r.name(f.nr)
            if e.id == 'doppelt':
                mal = 2
            elif e.id == 'attacke':
                mal = 2 if t < f.zeiten[-1] else 1
                self.r.melde('info', '%s: Attacke %s' % (name, 'geglückt, zählt doppelt' if mal == 2 else 'verpufft'))
            elif e.id == 'oelspur' and t < f.beste + 1000:
                mal = 0
                self.r.melde('info', '%s rutscht auf der Ölspur aus: Runde zählt nicht' % name)
            elif e.id == 'kontrolle' and t > f.beste + 500:
                mal = 0
                self.r.melde('info', '%s fällt durch die Zeitkontrolle: Runde zählt nicht' % name)
            elif e.id == 'strafe':
                mal = 0
                self.r.melde('info', '%s war nicht in der Box: Runde zählt nicht' % name)
        return mal

    def box(self, f):
        """Auto f fährt gerade in die Box ein."""
        strafe, bonus = self.hat(f.nr, 'strafe'), self.hat(f.nr, 'boxenbonus')
        if strafe:
            self.effekte.remove(strafe)
            self.r.melde('info', '%s hat die Boxenstrafe abgesessen' % self.r.name(f.nr))
        if bonus:
            self.effekte.remove(bonus)
            if self.r.sieger is None and f.runden + 1 < self.r.ziel_runden:
                self.r.aendere_runden(f, 1)
                self.r.melde('info', '%s: Boxengeschenk, eine Runde dazu' % self.r.name(f.nr))

    def takt(self):
        """Abgelaufene Effekte entfernen."""
        t = self.uhr()
        for e in [e for e in self.effekte if e.bis is not None and t >= e.bis]:
            self.effekte.remove(e)
            self.r.version += 1
            if e.id == 'test':
                self.r.melde('info', '%s fährt wieder normal' % self.r.name(e.nr), 'Test vorbei')

    # ---- Tank ----------------------------------------------------------------------------------

    def _stelle_tank(self, f, wert):
        self.tank_soll[f.nr], self.tank_gestellt[f.nr] = wert, self.r.uhr()
        if self.tank_wirkt is None and abs(wert - f.tank) >= 2:
            self.tank_probe = (f.nr, wert, f.tank, self.r.uhr() + TANK_FRIST_S)

    def tankstand(self, f):
        """Nach jeder Statusmeldung: Hat die Control Unit den gestellten Tankstand übernommen?"""
        if self.tank_probe and self.tank_probe[0] == f.nr:
            _, soll, vorher, frist = self.tank_probe
            if abs(f.tank - soll) < abs(f.tank - vorher):
                self.tank_wirkt, self.tank_probe = True, None
            elif self.r.uhr() > frist:
                self.tank_wirkt, self.tank_probe = False, None
                self.effekte = [e for e in self.effekte if e.id != 'wundersprit']
                self.r.melde('warnung', 'Die Control Unit lässt den Tank nicht verstellen. Tank-Ereignisse fallen aus.')
        if self.tank_wirkt is not False and f.tank < 15 and self.hat(f.nr, 'wundersprit'):
            self.tank_soll[f.nr], self.tank_gestellt[f.nr] = 15, self.r.uhr()

    def stellt_tank(self, nr):
        """Kann ein steigender Tank von diesem Programm kommen statt aus der Box?"""
        return self.r.uhr() - self.tank_gestellt.get(nr, -1e9) < TANK_FRIST_S

    # ---- Anzeige -------------------------------------------------------------------------------

    def anzeige(self, nr):
        l = []
        for e in self.effekte:
            if e.nr == nr:
                rest = '' if e.runden is None or e.id in ('doppelt', 'attacke', 'oelspur', 'kontrolle') else ' %d' % e.runden
                l.append({'name': e.name + rest, 'gut': e.gut})
        return l


def liste():
    return [e._asdict() for e in EREIGNISSE]
