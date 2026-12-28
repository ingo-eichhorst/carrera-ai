"""Auge: Kamera über der Bahn, z. B. ein iPhone über die Kamera-Übergabe von macOS. Sagt, wo die Autos sind und ob sie fahren.

Die Strecke erkennt das Auge in etwa einer Sekunde am Bild, wenn sie zum Plan in strecke.json passt (plan.py). Dann kennt es Ort, Spur und
Tempo jedes Autos in Metern. Passt der Plan nicht, lernt es die Strecke aus einer Runde: Fährt ein Auto allein mit gleichmäßigem Gas, ist
sein Weg im Bild die Strecke. Der Ort ist immer der Anteil der Runde, 0 = Zähllinie. Welches Auto welches ist, sagt die Control Unit
beim Überfahren der Linie.
Das Auto selbst ist einfach das, was sich vom Hintergrund abhebt; Farbe und Form sind egal.
"""
import collections
import itertools
import os
import re
import subprocess
import threading
import time

import cv2
import numpy as np

import draht
import plan
import schiene

B, H = 480, 360
SCHWELLE = 35                   # so viel heller oder dunkler als der Hintergrund (0–255)
KLEINSTER = 8                   # Fleck in Pixeln
VERSCHOLLEN = 1.5               # so lange (s) lässt sich der Ort eines verdeckten Autos noch hochrechnen
KLAR = 2.4                                      # so deutlich (plan.Aussehen.wert_bei) sieht ein stehendes Auto mindestens aus, dem sie einen Namen gibt
ANDERS = 9.0                    # so sehr (Lab, Helligkeit halb) unterscheidet sich die Bahn, wenn ein Auto kommt oder geht; Rauschen liegt um 2
BILDER = 'bahn-aussehen.npz', 'bahn-aussehen-tag.npz', 'bahn-aussehen-abend.npz', 'bahn-aussehen-licht.npz'      # die leere Bahn nachts, bei Tageslicht, in der Dämmerung und in der Dämmerung mit Zimmerlicht
ZU_LANGSAM = .2                 # kommen Bilder seltener (s), etwa weil der Mac überlastet ist, zählt das als blind: Am 27.12.2026 verlor sie dabei zwei Autos
SCHNELL = 4                     # so oft probiert sie nach dem Einschalten erst nur die letzte Kameralage, das dauert je 1 s
LATENZ = .08                    # so alt ist ein Bild, wenn es hier ankommt (geschätzt)
K3 = np.ones((3, 3), np.uint8)
FENSTER = cv2.createHanningWindow((B, H), cv2.CV_32F)


def kameras():
    a = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'avfoundation', '-list_devices', 'true', '-i', ''], capture_output=True, text=True, timeout=15)
    return re.findall(r'\] \[\d+\] (.+)', a.stderr.split('audio devices')[0])


def waehle_kamera(namen, wunsch='iPhone'):
    """Die Kamera, deren Name den Wunsch enthält; nie die Schreibtischansicht, die zeigt nur den Boden davor."""
    return next((n for n in namen if wunsch.lower() in n.lower() and not n.startswith(('Schreibtisch', 'Desk'))), None)


def kommando(name):
    return ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-fflags', 'nobuffer', '-f', 'avfoundation', '-framerate', '30', '-pixel_format', 'nv12',
            '-video_size', '1920x1440', '-i', name + ':none', '-vf', 'scale=%d:%d:flags=area' % (2 * B, 2 * H), '-fps_mode', 'passthrough',
            '-pix_fmt', 'bgr24', '-f', 'rawvideo', '-']
STUMM_ANFANG, STUMM = 15.0, 5.0                       # so lange (s) darf die Kamera beim Einschalten und danach kein Bild liefern


class Hintergrund:
    """Median der letzten Sekunden: Was fährt, verschwindet darin; was länger steht, gehört irgendwann dazu."""

    def __init__(self, abstand=.7, anzahl=15, mindestens=5):
        self.abstand, self.mindestens, self.proben, self.naechste = abstand, mindestens, collections.deque(maxlen=anzahl), 0.0
        self.bild = self.unten = self.oben = None
        self.jetzt = self.marken = self.anders = None                   # letztes Bild, seine Flecken als Nummern, Unterschied zum Hintergrund
        self.nummer, self.teil = {}, {}                                 # Fleck -> (Nummer, Rechteck); Teil eines geteilten Flecks -> seine Punkte

    def nimm(self, t, bild):
        """True, wenn genug Neues da ist und rechne() sich lohnt."""
        if t < self.naechste:
            return False
        self.naechste = t + self.abstand
        self.proben.append(bild.copy())
        return len(self.proben) >= self.mindestens

    def rechne(self):
        g = np.median(np.array(self.proben), axis=0).astype(np.uint8)
        self.setze(g)

    def setze(self, g):
        self.bild, self.unten, self.oben = g, cv2.erode(g, K3), cv2.dilate(g, K3)     # verträgt 1 Pixel Wackeln

    def _licht(self, bild):
        """Gleicht aus, wenn das iPhone nachregelt oder jemand Schatten wirft: Je Feld von 60 Pixeln zählt der Median, ein Auto ändert ihn nicht."""
        d = bild[1::3, 1::3].astype(np.int16) - self.bild[1::3, 1::3]
        f = np.median(d.reshape(H // 60, 20, B // 60, 20, 3).swapaxes(1, 2).reshape(H // 60, B // 60, 400, 3), axis=2)
        if np.abs(f).max() < 5:
            return bild
        f = cv2.resize(np.clip(f, -70, 70).astype(np.float32), (B, H), interpolation=cv2.INTER_LINEAR)
        return np.clip(bild - f, 0, 255).astype(np.uint8)

    def flecken(self, bild):
        """[(x, y, Fläche)], größter zuerst"""
        if self.oben is None:
            return []
        bild = self._licht(bild)
        d = cv2.max(cv2.subtract(bild, self.oben), cv2.subtract(self.unten, bild))
        d = cv2.max(cv2.max(d[:, :, 0], d[:, :, 1]), d[:, :, 2])
        m = cv2.morphologyEx(cv2.threshold(d, SCHWELLE, 1, cv2.THRESH_BINARY)[1], cv2.MORPH_CLOSE, K3)
        n, self.marken, s, c = cv2.connectedComponentsWithStats(m)
        self.nummer = {(float(c[j][0]), float(c[j][1]), int(s[j, 4])): (j, *s[j, :4]) for j in range(1, min(n, 200)) if s[j, 4] >= KLEINSTER}
        self.jetzt, self.anders, self.teil = bild, d, {}
        return sorted(self.nummer, key=lambda f: -f[2])[:12]

    def punkte(self, fleck):
        """(y, x) aller Pixel des Flecks oder None"""
        if fleck in self.teil:
            return self.teil[fleck]
        if fleck not in self.nummer:
            return None
        j, x, y, b, h = self.nummer[fleck]
        a = np.nonzero(self.marken[y:y + h, x:x + b] == j)
        return a[0] + y, a[1] + x

    def farbe(self, fleck):
        """Mittlere Farbe (Helligkeit halb gewichtet, zwei Farbwerte) der Pixel, die sich am stärksten vom Hintergrund abheben"""
        p = self.punkte(fleck)
        if p is None:
            return None
        g = self.anders[p].astype(np.float32) + 1e-3
        l, a, b = cv2.cvtColor(((self.jetzt[p] * g[:, None]).sum(0) / g.sum() / 255).reshape(1, 1, 3).astype(np.float32), cv2.COLOR_BGR2LAB)[0, 0]
        return np.array([l / 2, a, b])

    def echt(self, fleck):
        """Steht hier jetzt etwas? Sonst ist es ein Geist: Hier stand etwas, als der Hintergrund entstand, und jetzt ist hier Asphalt wie ringsum."""
        p, f = self.punkte(fleck), self.farbe(fleck)
        if p is None:
            return False
        y, x = max(0, p[0].min() - 8), max(0, p[1].min() - 8)
        um = np.s_[y:p[0].max() + 9, x:p[1].max() + 9]
        ring = self.jetzt[um][self.marken[um] == 0]
        if len(ring) < 20:
            return False
        l, a, b = cv2.cvtColor((np.median(ring, 0) / 255).reshape(1, 1, 3).astype(np.float32), cv2.COLOR_BGR2LAB)[0, 0]
        return float(np.linalg.norm(f - (l / 2, a, b))) > 9

    def teile(self, fleck, punkte):
        """Zwei Autos nebeneinander sind oft ein Fleck. Teilt ihn auf die Autos auf, die bei den Punkten erwartet werden; None, wenn das nicht passt."""
        p = self.punkte(fleck)
        if p is None:
            return None
        xy, m = np.stack([p[1], p[0]], 1).astype(np.float32), np.array(punkte, np.float32)
        m = m[np.hypot(*(xy[:, None] - m[None]).transpose(2, 0, 1)).min(0) < 6]      # erwartete Orte, die wirklich im Fleck liegen
        for _ in range(3):
            if len(m) < 2:
                return None
            wem = np.argmin(np.hypot(*(xy[:, None] - m[None]).transpose(2, 0, 1)), 1)
            da = [i for i in range(len(m)) if (wem == i).sum() >= KLEINSTER]
            m = np.array([xy[wem == i].mean(0) for i in da])
        erg = []
        for (x, y), i in zip(m, da):
            erg.append((float(x), float(y), int((wem == i).sum())))
            self.teil[erg[-1]] = (p[0][wem == i], p[1][wem == i])
        return erg if len(erg) > 1 else None

    def nach_farbe(self, fleck, farben, flaeche):
        """Stehen zwei bekannte Autos Stoßstange an Stoßstange, sind sie von Anfang an ein Fleck: nach ihren Farben teilen.
        farben: [Farbe]; flaeche: so groß ist hier ein Auto mindestens. Liefert die Teile oder None."""
        p = self.punkte(fleck)
        if p is None or len(farben) < 2:
            return None
        lab = cv2.cvtColor((self.jetzt[p].astype(np.float32) / 255).reshape(-1, 1, 3), cv2.COLOR_BGR2LAB)[:, 0] * (.5, 1, 1)
        d = np.linalg.norm(lab[:, None] - np.array(farben)[None], axis=2)
        wem, klar = np.argmin(d, 1), np.ptp(np.sort(d, 1)[:, :2], axis=1) > 6           # Fenster und Reifen sind bei beiden dunkel: zählen nicht
        xy = np.stack([p[1], p[0]], 1).astype(np.float32)
        mitten = [np.median(xy[klar & (wem == i)], 0) for i in range(len(farben)) if (klar & (wem == i)).sum() > .2 * flaeche]
        if len(mitten) != 2 or np.hypot(*(mitten[0] - mitten[1])) < .8 * flaeche ** .5:
            return None                                                 # nur eine Farbe, oder beide bunt gemischt: ein Auto
        return self.teile(fleck, mitten)

    def heile(self, bild, stellen):
        """An den Stellen (x, y, Radius) steht nichts mehr: das jetzige Bild gleich als Hintergrund nehmen, sonst bliebe dort noch
        sekundenlang ein Geist des Autos, das weggefahren ist."""
        if self.bild is None or not stellen:
            return
        for x, y, r in stellen:
            u = np.s_[max(0, int(y - r)):int(y + r) + 1, max(0, int(x - r)):int(x + r) + 1]
            self.bild = self.bild.copy()
            for b in (self.bild, *self.proben):
                b[u] = bild[u]
        self.setze(self.bild)

    def ohne_autos(self, bild, autos):
        """Bild, in dem an den Stellen (x, y, Radius) noch der alte Hintergrund steht: So wird ein stehendes Auto nie zum Hintergrund."""
        if self.bild is None or not autos:
            return bild
        maske = np.zeros((H, B), np.uint8)
        for x, y, r in autos:
            cv2.circle(maske, (int(x), int(y)), int(r), 1, -1)
        return np.where(maske[:, :, None] > 0, self.bild, bild)


def kanten(bild):
    g = cv2.GaussianBlur(cv2.cvtColor(bild, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 1.5)
    return cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))


def versatz(alt, neu):
    """(x, y, Güte) zwischen zwei Kantenbildern. Gemessen am 25.12.2026: gleiche Lage 0 Pixel, Güte .98; iPhone nachgestellt 13 Pixel, .92;
    Mensch vor der Kamera 0 Pixel, .42; ganz anderes Bild Güte .01."""
    (x, y), guete = cv2.phaseCorrelate(alt, neu, FENSTER)
    return x, y, guete


class Strecke:
    """Gelernte Linie: Punkte im Bild und ihr Anteil an der Runde."""
    nah, daneben = 34, 41                                               # so viele Pixel darf ein Auto weg sein (andere Spur: etwa 22)
    laenge = None

    def __init__(self, zeiten, punkte):
        """Eine Runde: Zeiten ab der Linie bis wieder dorthin (0–1) und Orte im Bild."""
        self.s = np.linspace(0, 1, 400, endpoint=False)
        self.xy = np.stack([np.interp(self.s, zeiten, punkte[:, i]) for i in (0, 1)], axis=1)

    @staticmethod
    def aus_runde(t0, t1, spur):
        """spur: [(t, x, y)] eines allein fahrenden Autos. None, wenn die Runde nicht taugt."""
        a = np.array([p for p in spur if t0 <= p[0] <= t1])
        if len(a) >= 40:                                                # Hand oder Mensch kurz verwechselt: einzelne Ausreißer weglassen
            mitte = np.array([np.median(a[max(0, i - 6):i + 7, 1:], axis=0) for i in range(len(a))])
            a = a[np.hypot(*(a[:, 1:] - mitte).T) < 30]
        if len(a) < 40 or np.diff(a[:, 0]).max() > 1.2:                 # unter der Brücke fehlt es kurz, länger darf es nicht weg sein
            return None
        sprung = np.hypot(*np.diff(a[:, 1:], axis=0).T) / np.maximum(np.diff(a[:, 0]), .02)
        if np.percentile(sprung, 98) > 1500 or np.hypot(*(a[0, 1:] - a[-1, 1:])) > 40 or np.ptp(a[:, 1]) < 60:
            return None                                                 # springt, schließt sich nicht oder ist gar keine Runde
        return Strecke((a[:, 0] - t0) / (t1 - t0), a[:, 1:])

    def ort(self, x, y, um=None, zurueck=.03, vor=.12):
        """(Anteil, Abstand in Pixeln, Querlage: hier unbekannt), nur im Fenster um den erwarteten Anteil; sonst wären Brücke und Nachbarspur verwechselbar."""
        d = np.hypot(self.xy[:, 0] - x, self.xy[:, 1] - y)
        if um is not None:
            w = (self.s - um + zurueck) % 1
            d = np.where(w <= zurueck + vor, d, np.inf)
        i = int(np.argmin(d))
        return float(self.s[i]), float(d[i]), 0.0


def anzeigefarbe(farbe):
    """Aus der gemessenen Farbe (Helligkeit halb, a, b) eine klare Farbe für die Anzeige. Das Licht der Scheinwerfer macht alles etwas bläulich."""
    hell, a, b = (float(x) for x in farbe)
    bunt, winkel = np.hypot(a, b), np.degrees(np.arctan2(b, a)) % 360
    if hell > 23 and bunt < 22:
        return '#F4F1EA'                                                # weiß
    if bunt < 11:
        return '#2B2B30' if hell < 14 else '#A7ADB4'                    # schwarz, silber
    if winkel < 52 or winkel > 345:
        return '#D92B1F'
    if winkel < 72:
        return '#F26A1B'
    if winkel < 105:
        return '#F5B700'
    if winkel < 200:
        return '#1C8C4C'
    if winkel < 315:
        return '#1B3C8C' if hell < 20 else '#2F78D0'                    # dunkelblau, blau
    return '#C2417F'


class Spur:
    """Ein Auto, das gerade verfolgt wird."""

    def __init__(self, t, x, y, s):
        self.t, self.x, self.y, self.s, self.fleck = t, x, y, s, None    # fleck: der Fleck im letzten Bild
        self.ab, self.frei = t, False                                   # erstes Bild; stand schon da, als kein bekanntes Auto dahinter war: kein Licht
        self.vx = self.vy = self.vs = self.quer = self.gross = 0.0       # gross: Fläche verglichen mit einem Auto an dieser Stelle
        self.spur, self.anders_seit = 0, None                           # 1 innen, -1 außen (an der Zähllinie), 0 noch unklar
        self.sieht_aus = None                                           # Farbe, die der verfolgte Fleck zuletzt hatte, auch wenn sie nicht passt
        self.farbe, self.echt, self.bestaetigt = None, 0.0, None        # Farbe; steht wirklich da (0–1); zuletzt sicher erkannt (Zeit)
        self.q = None                                                   # mit Netz: wirkliche Querlage (m), wenn es nicht sauber im Schlitz steckt
        self.quert = False                                              # mit Netz: steht mitten im Spurwechsel auf der Weiche, versperrt beide Spuren
        self.hinten = -9.0, 0.0                                         # mit Netz: (wann, Ort) so weit hinten kann es noch stehen, verdeckt von jemandem
        self.hand = -9.0                                                # mit Netz: so spät stand zuletzt jemand davor, während es stand oder lag
        self.daneben, self.gefahren = None, 0.0                         # seit wann neben den Schlitzen; Weg seit dem ersten Bild (Runden)
        self.zweifel = 0                                                # so oft hintereinander sah es im Stand aus wie ein anderes, vermisstes Auto
        self.getippt = False                                            # beim Antippen erkannt: Bis zur Zähllinie benennt die Farbe es nicht um
        self.wartet, self.leer = False, 0                               # erkannt und ohne Gas: steht fest; so oft hintereinander sah es dort leer aus
        self.bewiesen = False                                           # der Name stimmt: am Losfahren erkannt oder von der Zähllinie bestätigt, seitdem hat niemand das Auto versetzt
        self.sah = 0.0                                                  # wie sehr es an seinem Platz schon nach Auto aussah (plan.Aussehen.wert_bei)
        self.weg = collections.deque([(t, x, y, s)], maxlen=80)         # gut 2 s

    def folge(self, t, x, y, s, quer=0.0):
        dt = max(t - self.t, .005)
        ds = (s - self.s + .5) % 1 - .5
        g = min(1.0, dt / .1)                                           # glätten über etwa 0,1 s
        self.vx += g * ((x - self.x) / dt - self.vx)
        self.vy += g * ((y - self.y) / dt - self.vy)
        self.quer += g * (quer - self.quer)
        self.gefahren += ds
        self.t, self.x, self.y, self.s = t, x, y, s
        self.weg.append((t, x, y, s))
        a = [p for p in self.weg if p[0] > t - .19]                     # Tempo: Gerade durch die letzten Bilder, im Mittel .08 s alt
        if len(a) >= 3:
            z = np.array([p[0] for p in a]) - t
            w = (np.array([p[3] for p in a]) - s + .5) % 1 - .5
            z -= z.mean()
            self.vs = max(0.0, float((z * w).sum() / (z * z).sum()))

    def dann(self, t):
        """Wo im Bild es zur Zeit t sein müsste."""
        dt = min(t - self.t, .3)
        return self.x + self.vx * dt, self.y + self.vy * dt

    def steht(self, dauer=1.0, pixel=2.5):
        """Seit `dauer` Sekunden am selben Fleck, die ganze Zeit gesehen."""
        w = list(self.weg)
        k = max((i for i, p in enumerate(w) if p[0] <= self.t - dauer), default=None)
        if k is None or self.t - w[k][0] > dauer + .4:
            return False
        a = w[k:]
        return all(abs(p[1] - self.x) < pixel and abs(p[2] - self.y) < pixel for p in a)


class Verfolger:
    """Reine Logik ohne Kamera: bekommt Flecken je Bild und Überfahrten, kennt danach die Orte der Autos."""

    def __init__(self):
        self.strecke, self.spuren = None, {}
        self.namenlos = []                                              # Autos auf der Bahn, von denen noch keiner weiß, welche es sind
        self.lern, self.linien = collections.deque(maxlen=1500), {}     # allein fahrendes Auto, letzte Überfahrt je Auto
        self.schienen, self.am_schlitz, self.verloren = None, False, {}  # Verfolgung entlang der Schlitze (schiene.py), sobald die leere Bahn bekannt ist; Platz -> (Ort, Zeit, Spur)
        self.ueberfahrten, self.querungen = [], []                      # (Platz, Zeit) von der Control Unit; (Auto, Zeit), wie die Kamera sie über die Linie fahren sah
        self.tasten = {}                                                # Platz -> [(Zeit, drückt der Mac die Weichentaste?)]
        self.zur_box = frozenset()                                      # Plätze, die der Mac gerade in die Box fährt
        self.gas_an, self.zweifel_gas = {}, {}                          # Platz -> seit wann es Gas bekommt; -> (seit wann, Auto, das stattdessen fährt)
        self.losgefahren = {}                                           # Platz -> (Zeit, Ort): erkannt, der Platz ist leer, das Auto noch nicht wiedergefunden
        self.sicher_da, self.berichtigt_war = {}, None                  # Platz -> (Spur, Zeit, Ort, m/s), wo ein erkanntes Auto zuletzt sicher war
        self.h = None                                                   # Hintergrund, wenn es Bilder gibt
        self.kandidaten = []                                            # stehende Autos auf Bewährung: (Ort, Spur, wie oft gesehen, Zeit)
        self.passiert = collections.deque(maxlen=4000)                  # (Zeit, Ort, Querlage) fahrender Autos: Dort ist die Bahn danach leer
        self.dabei, self.fest = None, False                             # Plätze der Autos auf der Bahn oder None; fest: von Hand festgelegt, mehr sind es sicher nicht
        self.egal = []                                                  # [(Ort, Querlage, bis wann)]: dort steht wohl doch nichts
        self.vom_gas = {}                                               # je Platz: Tempo, das allein aus dem Gas folgt, egal was das Bild zeigt (m/s)
        self.modell = {}                                                # je Platz, den die KI fährt: Tempo nach ihrem Modell (m/s)
        self.gas = {}                                                   # je Platz, den der Mac fährt: seit wann ohne Gas (Zeit) oder None
        self.widerspruch, self.berichtigt = {}, None                    # so oft fuhr es ohne Gas; letzte Berichtigung eines Namens (Zeit, Grund)
        self.fremd = {}                                                 # so viele Bilder lang trägt ein Auto schon klar die Farbe eines fehlenden
        self.fremde_farbe = {}                                          # Farbe, die zuletzt nicht zum Auto passte, und bei welchen Überfahrten
        self.farben, self.falsch = {}, {}                               # Farbe je Auto, an der Zähllinie bestätigt; so oft passte sie zuletzt nicht
        self.licht_neu = True                                           # die Farben stammen vom letzten Mal, vielleicht von anderem Licht
        self.nur_bewegung = None                                        # bis dahin gibt es Namen nur für Autos, die sich auf Befehl bewegen, nicht nach Farbe
        self.frisch = set()                                             # von diesen Autos hat die Zähllinie die Farbe seit dem Einschalten bestätigt

    def _lerne(self, t, flecken):
        if not flecken:
            return
        x, y, _ = flecken[0]
        if self.lern and t - self.lern[-1][0] < .3:                     # lieber am letzten Ort weiter als zum größten Fleck springen
            _, a, b = self.lern[-1]
            nah = min(flecken, key=lambda f: (f[0] - a) ** 2 + (f[1] - b) ** 2)
            if (nah[0] - a) ** 2 + (nah[1] - b) ** 2 < 25 ** 2 and nah[2] > .15 * flecken[0][2]:
                x, y = nah[:2]
        self.lern.append((t, x, y))

    def bild(self, t, flecken):
        if self.strecke is None:
            self._lerne(t, flecken)
            return
        if self.am_schlitz:
            self._am_schlitz(t)
            return
        frei = self._trenne(t, list(flecken))
        frei = self._wartende(t, frei)
        self.gesehen, self.wirklich = {}, {}                            # in diesem Bild je Fleck: Farbe; steht dort etwas oder nur ein Geist
        sichtbar = [a for a in self._grosse() if t - a.t < .3]
        wahl = []
        for a in sichtbar:                                              # eben noch gesehen: nächster Fleck am erwarteten Ort
            if a.wartet:
                continue
            px, py = a.dann(t)
            r = 12 + 1.2 * np.hypot(a.vx, a.vy) * (t - a.t) + 40 * (t - a.t)
            if self.h and self.strecke.laenge and a.vs * self.strecke.laenge < .4 and a.farbe is not None:      # fährt gerade los: nicht am leeren Platz kleben bleiben
                geister = {f for f in frei if np.hypot(f[0] - px, f[1] - py) < r and not self._echt(f)}
            else:
                geister = ()
            wahl += [(d + self._andersfarbig(a.farbe, f) + self._neben(a, f, t), a, f) for f in frei if f not in geister for d in [np.hypot(f[0] - px, f[1] - py)] if d < r]
        frei = self._vergib(t, wahl, frei)
        wahl = []                                                       # erst danach die verdeckten, sonst nähmen sie den anderen ihren Fleck weg
        steht_da = [b for b in self.spuren.values() if b.wartet] if self.strecke.laenge else []
        if steht_da:                                                    # der Lichtfleck neben einem wartenden Auto ist kein verschwundenes (26.12.2026, Beine im Bild)
            bei = {f: self.strecke.ort(f[0], f[1])[0] for f in frei}
            daneben = {f for f in frei if any(abs((bei[f] - b.s + .5) % 1 - .5) * self.strecke.laenge < .35 for b in steht_da)}
        else:
            daneben = ()
        for a in self.spuren.values():
            if t - a.t < .3 or a.t == t:
                continue
            if a.steht():                                               # stand zuletzt: dort muss es wieder auftauchen
                k = [(np.hypot(f[0] - a.x, f[1] - a.y) / 12, f) for f in frei]
            else:                                                       # weiter vorn an der Strecke suchen
                k = [(self.strecke.ort(f[0], f[1], a.s, .02, .05 + 1.6 * max(a.vs, .03) * (t - a.t))[1] / self.strecke.nah, f) for f in frei if f not in daneben]
            wahl += [(d + c / 12, a, f) for d, f in k if d < 1 for c in [self._andersfarbig(a.farbe, f)] if c < 9]
        frei = self._vergib(t, wahl, frei)
        for nr in [nr for nr, a in self.spuren.items() if t - a.t > (40 if a.steht() else 3)]:     # wer steht, verschwindet im Hintergrund, ist aber noch da
            del self.spuren[nr]
        self.frei = frei
        if self.strecke.laenge:
            self._folge_namenlosen(t, frei)
            self._pruefe_gas(t)
            self._pruefe_farben(t)
            self._wer_fuhr_los(t)
            self._kein_sprung(t)

    def _am_schlitz(self, t):
        """Alle Autos entlang der Schlitze verfolgen, statt nach Flecken im Bild zu suchen: Lichtkegel, Schatten und Leute stören dabei kaum."""
        sch, self.frei, L = self.schienen, [], self.strecke.laenge
        for nr, a in self.spuren.items():
            a.darf_box = nr not in self.gas or nr in self.zur_box       # was der Mac fährt, biegt nur ab, wenn er es will
            k = [g for z, g in self.tasten.get(nr, ()) if .02 < t - z < .45]
            a.taste = None if nr not in self.gas else sum(k) / len(k) if k else 0.0
        for a in [*self.spuren.values(), *self.namenlos]:
            if not hasattr(a, 'gleis') or a.gleis is None:
                schiene.ruest_aus(a, 2 if a.quer > .1 else 0 if a.quer > 0 else 1, t)
        for nr, a in sch.folge(t, [*self.spuren.items(), *((None, a) for a in self.namenlos)], self.gas, bool(self.fest and self.dabei and all(nr in self.spuren for nr in self.dabei))):
            if nr is None:
                self.namenlos = [b for b in self.namenlos if b is not a]
            else:                                                       # nicht mehr auf der Bahn; vielleicht setzt es gleich jemand wieder ein
                self.verloren[nr] = a.ms, a.gesehen, a.gleis, a.bewiesen
                if t - a.gesehen > 3:
                    del self.spuren[nr]
        self.namenlos = [a for a in self.namenlos if a.fehlt < .4]
        for b in self.namenlos:                                         # die andere Hälfte eines bekannten Autos ist kein zweites: Am 27.12.2026 lief sie mit Rot davon, und der Name blieb stehen
            teil = b.gesehen == t and any(a.gleis == b.gleis and a.gesehen == t and sch.ein_auto(a.gleis, int(round(a.ms * sch.N)), int(round(b.ms * sch.N))) for a in [*self.spuren.values(), *(c for c in self.namenlos if c.ab < b.ab)])
            b.haelfte = max(0, getattr(b, 'haelfte', 0) + (1 if teil else -.5))
        self.namenlos = [b for b in self.namenlos if b.haelfte < 6]
        self.namenlos = [a for i, a in enumerate(self.namenlos) if t - a.ab > 1 or not any(b.gleis == a.gleis and abs((b.s - a.s + .5) % 1 - .5) * L < .125 for b in self.namenlos[:i])]      # zweimal dasselbe; zwei alte sind zwei, dicht aufgefahren
        a_nr = {id(a): nr for nr, a in self.spuren.items()}
        weg = [(nr, a) for nr, a in self.spuren.items() if .25 < t - a.gesehen < 4]      # eben noch verfolgt, und ein Stück weiter ist etwas Neues: dasselbe Auto

        def kann(a, b):
            dt = max(0.0, b.ab - a.gesehen)
            if self._ohne_gas(a_nr.get(id(a)), a.gesehen) and a.vs_gemessen < .1:
                return (b.gleis == a.gleis or 2 in (a.gleis, b.gleis)) and abs(sch.weit(a.ms, b.s)) < .35
            for ort, gleis, v in [(a.ms, a.gleis, a.vs_gemessen), *((h.ms, h.gleis, h.vs_gemessen) for h in a.annahmen or ())]:
                d = sch.weit(ort, b.geburt)
                wechsel = b.gleis != gleis and (2 in (gleis, b.gleis) or any(-.3 < sch.weit(ort, w) < d + .3 for w in self.strecke.weichen))
                if b.ab > a.gesehen - 1 and (b.gleis == gleis or wechsel) and -.2 < d < .3 + 1.6 * max(.5, v) * dt:
                    return True
            return False
        for nr, a in weg:
            k = [b for b in self.namenlos if b.gesehen == t and kann(a, b)]
            if len(k) == 1 and not any(m != nr and kann(c, k[0]) for m, c in weg):
                b = k[0]
                b.bewiesen, b.getippt, b.bestaetigt, b.sieht_aus = a.bewiesen, a.getippt, a.bestaetigt, a.sieht_aus
                self.spuren[nr], self.namenlos = b, [x for x in self.namenlos if x is not b]
        for nr, a in self.spuren.items():
            if a.gesehen == t:
                self.verloren.pop(nr, None)
        for a in [*self.spuren.values(), *self.namenlos]:
            if a.gesehen == t and a.vs * L > .25 and a.gefahren * L > .3:
                self.passiert.append((t, a.s, a.quer, a))
        alt, self.kandidaten = [k for k in self.kandidaten if len(k) == 5 and t - k[3] < .4], []
        alle = bool(self.fest and self.dabei and all(nr in self.spuren and t - self.spuren[nr].gesehen < .3 for nr in self.dabei))
        fehlt = bool(self.fest and self.dabei and not alle and any(nr in self.spuren and t - self.spuren[nr].gesehen > .4 or nr in self.verloren for nr in self.dabei))
        for s, gleis in sch.freie([*self.spuren.items(), *((None, a) for a in self.namenlos)], t, alle, fehlt):
            k = min((k for k in alt if k[1] == gleis and -.06 - .12 * fehlt < sch.weit(k[0], s) < .06 + .08 * fehlt + schiene.SPITZE * (t - k[3])), key=lambda k: abs(sch.weit(k[0], s)), default=None)
            n, ab = (k[2] + 1, k[4]) if k else (1, t)
            if n < 5 or t - ab < .2:
                self.kandidaten.append((s, gleis, n, t, ab))
                continue
            j = int(s * len(self.strecke.s)) % len(self.strecke.s)
            a = Spur(t, *(float(x) for x in self.strecke.schlitze[gleis, j]), s)
            a.quer, a.spur, a.gross, a.echt, a.frei, a.sah, a.ab = float(self.strecke.spuren[gleis, j]), (1, -1, 1)[gleis], 1.0, 1.0, True, 3.0, ab
            self.namenlos.append(schiene.ruest_aus(a, gleis, t))
        self._wer_fehlte(t)
        self._gleiche_linie_ab(t)
        self._gas_beweist(t)
        self._pruefe_gas(t)

    def _gas_beweist(self, t):
        """Bekommt ein Auto Gas und rührt sich nicht, während genau ein anderes ohne Gas losfährt, sind die Namen vertauscht."""
        L = self.strecke.laenge
        for nr, ohne in self.gas.items():
            self.gas_an[nr] = None if ohne is not None else self.gas_an.get(nr) or t
        for nr, seit in self.gas_an.items():
            a = self.spuren.get(nr)
            if not seit or t - seit < .8 or nr not in self.gas or a is None or a.vs * L > .08 or t - a.gesehen > .3 or a.gesehen - a.weg[0][0] < .8 or abs((a.s - a.weg[0][3] + .5) % 1 - .5) * L > .05:
                continue
            k = [(n, b) for n, b in [*((m, b) for m, b in self.spuren.items() if m != nr), *((None, b) for b in self.namenlos)]
                 if b.gesehen == t and b.vs * L > .25 and b.gefahren * L > .15 and b.ab < seit and max((p[0] for p in b.weg if abs((p[3] - b.weg[0][3] + .5) % 1 - .5) * L < .05), default=9e9) > seit and (n is None or n in self.gas and self.gas[n] is not None and t - self.gas[n] > 1.2)]
            if not k:                                                   # es fuhr schon, als es den Namen verlor (Simulation 27.12.2026, Fall 722: Rot „stand“, bekam immer mehr Gas und flog ab)
                k = [(None, b) for b in self.namenlos if b.gesehen == t and b.vs * L > .5 and b.gefahren * L > .6]
            if len(k) != 1 or any(t - b.gesehen > .15 for m, b in self.spuren.items() if m != nr) or any(m != nr and s and (m not in self.spuren or self.spuren[m].vs * L < .1) for m, s in self.gas_an.items()):
                self.zweifel_gas.pop(nr, None)
                continue
            n, b = k[0]
            if n is None and any(c is not b and c.vs * L > .15 and abs((c.s - b.s + .5) % 1 - .5) * L < .6 for c in self.spuren.values()):
                continue                                                # dicht neben einem bekannten: ist wohl nur dessen Licht
            von, wer = self.zweifel_gas.get(nr, (t, b))
            self.zweifel_gas[nr] = (von, b) if wer is b else (t, b)
            if wer is b and t - von > .35:
                self.spuren[nr], self.namenlos = b, [x for x in self.namenlos if x is not b]
                if n is None: self.namenlos.append(a)
                else: self.spuren[n] = a
                b.bewiesen = b.getippt = True
                self.berichtigt, self.zweifel_gas = (t, 'Gas'), {}
                return

    def _ohne_gas(self, nr, zeit):
        """Fährt der Mac dieses Auto, und hatte es schon vor dieser Zeit kein Gas mehr und seitdem auch nicht?"""
        return self.gas.get(nr) is not None and self.gas[nr] < zeit - .6

    def _wer_fehlte(self, t):
        """Ein bekanntes Auto war weg, und eins ohne Namen ist da: Passt nur eine Zuordnung, ist sie es."""
        if self.schienen.leute_da:                                      # nicht raten, solange jemand davorsteht (Simulation 27.12.2026: Ein Bein bekam so den Namen 6)
            return
        da = [a for a in self.namenlos if t - a.ab > .35 and a.gesehen == t]
        if self.fest and self.dabei and len(self.dabei) > 1:            # nur eins hat keinen Namen, und nur eins fährt namenlos herum
            ohne = [nr for nr in self.dabei if nr not in self.spuren]
            faehrt = [a for a in da if a.vs * self.strecke.laenge > .2 and a.gefahren * self.strecke.laenge > .3]
            if len(ohne) == 1 and len(faehrt) == 1 and all(t - a.gesehen < .3 for a in self.spuren.values()) and self.gas.get(ohne[0]) is None:
                a = faehrt[0]
                self.verloren.pop(ohne[0], None)
                a.bewiesen = a.getippt = True
                self.spuren[ohne[0]], self.namenlos = a, [b for b in self.namenlos if b is not a]
                return
        weg = [nr for nr, z in self.verloren.items() if self._spielt(nr) and (nr not in self.spuren or self.spuren[nr].fehlt > schiene.UNSICHTBAR)]
        if not da or not weg:
            return

        def kann(nr, a):
            ort, zeit, gleis, _ = self.verloren[nr]
            if a.ab < zeit - 1:                                         # war schon da, als das Auto noch zu sehen war: also ein anderes, oder ein Fehler im Bild der leeren Bahn
                return False
            seit = self.gas.get(nr)                                     # None: hat Gas, oder ein Mensch fährt es
            if seit is not None:                                        # der Mac gibt ihm kein Gas: Es ist nur noch ausgerollt, sonst wird es neu angetippt. Nie irgendwo anders
                return (a.gleis == gleis or 2 in (a.gleis, gleis)) and -.35 < self.schienen.weit(ort, a.s) < (.35 if seit < zeit - .6 else 1.0)      # an der Box sind Gasse und Innenspur leicht zu verwechseln
            if nr in self.gas and a.gefahren * self.strecke.laenge < .3:
                return False                                            # es hat Gas, das hier rührt sich nicht: wohl ein Fehler im Bild der leeren Bahn
            return t - zeit > 5 or self.schienen.weit(ort, a.s - a.gefahren) < schiene.SPITZE * max(.2, a.ab - zeit) + .4      # nach 5 s hat es wohl jemand eingesetzt
        paare = [(nr, a) for nr in weg for a in da if kann(nr, a)]
        mit_gas = [nr for nr in weg if nr in self.gas and self.gas[nr] is None]
        for nr, a in paare:
            allein = sum(b is a for _, b in paare) == 1 and sum(n == nr for n, _ in paare) == 1
            faehrt = a.vs * self.strecke.laenge > .3 and a.gefahren * self.strecke.laenge > .25 and mit_gas == [nr]
            nah = len(weg) == 1 and all(b is a or abs(self.schienen.weit(self.verloren[nr][0], b.s)) > abs(self.schienen.weit(self.verloren[nr][0], a.s)) + .8 for b in da)
            if allein or faehrt or nah:
                a.bewiesen = a.getippt = self.verloren.pop(nr)[3]
                self.spuren[nr], self.namenlos = a, [b for b in self.namenlos if b is not a]
                return

    def _wer_fuhr_los(self, t):
        """Der Platz eines erkannten Autos ist leer. Vor ihm liegt sein Lichtkegel, der bis dahin als eigener Fleck galt (26.12.2026, Auto 6):
        Was dicht davor als Erstes rollt, ist das Auto; bei mehreren das hinterste."""
        L = self.strecke.laenge
        for nr, (zeit, s) in list(self.losgefahren.items()):
            if nr in self.spuren or t - zeit > 2.5:
                del self.losgefahren[nr]
                continue
            weg = lambda b: (b.s - s) % 1 * L
            k = [b for b in self.namenlos if b.t == t and b.vs * L > .25 and b.gross > .5 and .05 < weg(b) < .5 + 1.5 * (t - zeit) and not self._licht(b, t, nr)]
            if k:
                b = min(k, key=weg)
                b.bewiesen, b.getippt, self.spuren[nr] = True, True, b
                self.namenlos = [x for x in self.namenlos if x is not b]
                del self.losgefahren[nr]

    def _erreichbar(self, nr, a, t):
        """Kann das erkannte Auto nr, das eben noch zu sehen war, inzwischen dort sein, wo a ist?"""
        z, L = self.sicher_da.get(nr), self.strecke.laenge
        if not z or t - z[1] >= 3:
            return True
        weg = (a.s - z[2]) % 1 * L
        return weg < .5 + (1.6 * z[3] + .5) * (t - z[1]) or weg > L - .4

    def _kein_sprung(self, t):
        """Ein erkanntes Auto, das kurz nicht zu sehen ist, taucht dort wieder auf, wo es hinfahren konnte (26.12.2026: Das dunkle fuhr hinter dem
        Tannenzweig, und der Lichtfleck vor Auto 6 bekam vier Meter weiter vorn seinen Namen)."""
        L, berichtigt = self.strecke.laenge, self.berichtigt is not self.berichtigt_war
        self.berichtigt_war = self.berichtigt
        for nr, a in list(self.spuren.items()):
            z = self.sicher_da.get(nr)
            if z and a is not z[0] and not berichtigt and not any(z[0] is b for b in self.spuren.values()) and not self._erreichbar(nr, a, t):
                self.spuren[nr] = z[0]
                if not any(a is b for b in self.namenlos):
                    self.namenlos.append(a)
                self.namenlos = [b for b in self.namenlos if b is not z[0]]
                continue
            if z and a is not z[0] and z[0].getippt and t - z[1] < 3:       # dasselbe Auto, nur ein neuer Fleck
                a.bewiesen = a.getippt = True
            if a.bewiesen and (a.t == t or z is None or a is not z[0]):
                self.sicher_da[nr] = a, a.t, a.s, abs(a.vs) * L
            elif not a.bewiesen and (z is None or t - z[1] >= 3 or a is not z[0]):
                self.sicher_da.pop(nr, None)

    def _wartende(self, t, flecken):
        """Wer erkannt ist und seit einer Sekunde kein Gas bekommt, steht noch dort, auch wenn gerade ein anderes Auto daran vorbeifährt (26.12.2026:
        Dabei nahm es dem wartenden den Namen weg). Liefert die übrigen Flecken."""
        if not self.strecke.laenge:
            return flecken
        for nr, a in self.spuren.items():
            ohne = self.gas.get(nr)
            a.wartet = bool(a.bewiesen and ohne is not None and (a.wartet or t - ohne > 1.0 and a.vs * self.strecke.laenge < .08))
            if a.wartet:
                a.t, a.vx, a.vy, a.vs = t, 0.0, 0.0, 0.0
                a.weg.append((t, a.x, a.y, a.s))
                r = 5 + .6 * self.strecke.autoflaeche(a.s) ** .5
                flecken = [f for f in flecken if np.hypot(f[0] - a.x, f[1] - a.y) > r or f[2] > 1.8 * self.strecke.autoflaeche(a.s)]
        return flecken

    def _sichere(self):
        """Alle Autos mit Namen und die namenlosen, die sicher Autos sind: Sie sind selbst gefahren, groß genug und schon eine Weile zu sehen."""
        L = self.strecke.laenge
        return [*self.spuren.values(), *(a for a in self.namenlos if L and a.gefahren * L > .3 and a.gross > .5 and a.t - a.ab > .7)]

    def _grosse(self):
        """Alle mit Namen und was sonst schon eine Weile so groß wie ein Auto ist, auch wenn es steht"""
        return [*self.spuren.values(), *(a for a in self.namenlos if a.gross > .5 and a.t - a.ab > .7 and (a.echt > .5 or a.gefahren * (self.strecke.laenge or 0) > .3))]

    def _farbe(self, f):
        if f not in self.gesehen:
            self.gesehen[f] = self.h.farbe(f) if self.h else None
        return self.gesehen[f]

    def _echt(self, f):
        if f not in self.wirklich:
            self.wirklich[f] = f in self.geteilt or bool(self.h.echt(f))
        return self.wirklich[f]

    def _andersfarbig(self, farbe, f):
        """Aufschlag in Pixeln, wenn der Fleck eine andere Farbe hat als das Auto: entscheidet, wenn zwei Autos sich nahe kommen."""
        if farbe is None or f in self.geteilt:                          # in einem geteilten Fleck mischen sich die Farben
            return 0.0
        neu = self._farbe(f)
        return 0.0 if neu is None else min(12.0, .3 * float(np.linalg.norm(neu - farbe)))

    def _neben(self, a, f, t):
        """Aufschlag in Pixeln für Flecken neben der Bahn: meist Scheinwerferlicht an der Wand, nur selten ein abgeflogenes Auto."""
        if not self.strecke.laenge:
            return 0.0
        return 60 * min(.3, max(0.0, self.strecke.ort(f[0], f[1], a.s, .03, .06 + 2 * max(a.vs, .05) * (t - a.t))[1] - .04))

    def _merke_farbe(self, t):
        """Farbe jedes gerade gesehenen Autos nachführen, aber nur wenn kein anderes in der Nähe ist."""
        alle = [a for a in [*self.spuren.values(), *self.namenlos] if t - a.t < .3]
        for a in alle:
            neu = self.gesehen.get(a.fleck) if a.t == t and a.fleck not in self.geteilt else None
            if neu is None or any(b is not a and b.gross > .4 and np.hypot(a.x - b.x, a.y - b.y) < 20 for b in alle):
                continue
            a.sieht_aus = neu if a.sieht_aus is None else a.sieht_aus + .06 * (neu - a.sieht_aus)
            if a.farbe is None or np.linalg.norm(neu - a.farbe) < 14:       # sonst ist es Licht oder etwas anderes
                a.farbe = neu if a.farbe is None else a.farbe + .06 * (neu - a.farbe)

    def _pruefe_gas(self, t):
        """Der Mac weiß, welchem Auto er gerade Gas gibt. Fährt eins seit einer Sekunde ohne Gas, trägt es den falschen Namen."""
        for nr, a in list(self.spuren.items()):
            ohne = self.gas.get(nr)
            if self.am_schlitz and a.bewiesen:                          # lückenlos verfolgt: Dann hat es jemand angeschoben
                continue
            if a.daneben is not None or a.vs * self.strecke.laenge > .1 and (nr not in self.gas or ohne is not None and t - ohne > 1.5):
                a.bewiesen = False                                      # bewegt sich, obwohl niemand Gas gibt: Da ist eine Hand im Spiel
            if a.t != t or ohne is None or t - ohne < 1.0 or a.vs * self.strecke.laenge < .4:
                self.widerspruch.pop(nr, None)
                continue
            self.widerspruch[nr] = self.widerspruch.get(nr, 0) + 1
            if self.widerspruch[nr] > 12:
                del self.spuren[nr], self.widerspruch[nr]
                self.namenlos.append(a)
                self.berichtigt = t, 'ohne Gas'

    def pruefe_namen(self, t):
        """Vor dem Aufstellen: Wer steht und seinen Namen nicht bewiesen hat, gibt ihn ab und wird am Losfahren neu erkannt. Autos sehen in jedem
        Licht anders aus, und beim Umsetzen von Hand wandern die Namen mit der Hand mit (26.12.2026)."""
        ohne = [nr for nr, a in self.spuren.items() if not a.bewiesen and a.vs * self.strecke.laenge < .2]
        for nr in ohne:
            a = self.spuren.pop(nr)
            if a.daneben is None and not any(a is b for b in self.namenlos):
                self.namenlos.append(a)
        if ohne or self.fehlen(t):
            self.nur_bewegung = t + 60
        return ohne + [nr for nr in self.fehlen(t) if nr not in ohne]

    def in_der_box(self, nr, t):
        """Die Control Unit meldet, dass Auto nr gerade in der Box ist oder tankt: Steht oder rollt dort genau eins, ist es das."""
        if not self.strecke or not self.strecke.laenge:
            return
        dort = [a for a in [*self.spuren.values(), *self._grosse()[len(self.spuren):]] if t - a.t < 1 and a.quer > .1 and (a.s < .05 or a.s > .99)]
        if len(dort) == 1 and self.spuren.get(nr) is not dort[0]:
            for n in [n for n, a in self.spuren.items() if a is dort[0]]:
                del self.spuren[n]
            self.namenlos = [a for a in self.namenlos if a is not dort[0]]
            self.spuren[nr] = dort[0]
            self.berichtigt = t, 'Box'

    def _pruefe_farben(self, t):
        """Passt die Farbe nicht zum Namen, aber zu einem anderen Auto, wurden sie verwechselt: tauschen. Kennt sie die Farbe eines
        namenlosen Autos von der Zähllinie, bekommt es gleich seinen Namen."""
        for a in self._grosse():
            if a.t == t and a.fleck and self.h:
                self._farbe(a.fleck)
        self._merke_farbe(t)
        for nr, a in self.spuren.items():                               # am Losfahren erkannt, Farbe noch unbekannt: gleich merken, solange es allein fährt
            if a.bewiesen and nr not in self.farben and a.sieht_aus is not None and a.gefahren * self.strecke.laenge > .9 and a.vs * self.strecke.laenge > .3 and not any(
                    b is not a and t - b.t < .5 and b.gross > .5 and abs((b.s - a.s + .5) % 1 - .5) * self.strecke.laenge < .6 for b in self._grosse()):
                self.farben[nr] = a.sieht_aus.copy()
        if self._wartet_auf_bewegung(t):
            return
        weit = lambda a, nr: float(np.linalg.norm(a.sieht_aus - self.farben[nr]))
        for nr, a in list(self.spuren.items()):
            if a.sieht_aus is None or a.getippt:                        # im Dunkeln sehen Weiß und Hellblau gleich aus (26.12.2026)
                continue
            if a.bestaetigt is not None and t - a.bestaetigt < 1.2:     # an der Linie bestätigt, und kein anderes Auto in der Nähe
                if t - a.bestaetigt > .3:
                    self._lerne_farbe(nr, a)
                continue
            if nr not in self.farben or t - a.t > .1:
                continue
            passt = []
            for b in self._grosse():
                if b is not a and b.sieht_aus is not None and not b.getippt and t - b.t < .1 and weit(a, nr) > 14 and weit(b, nr) < .5 * weit(a, nr):
                    m = next((n for n, x in self.spuren.items() if x is b), None)
                    if m is None or m not in self.farben or weit(a, m) < weit(b, m):
                        passt.append((weit(b, nr), m, b))
            self.falsch[nr] = self.falsch.get(nr, 0) + 1 if passt else 0
            if self.falsch[nr] > 12:                                    # 0,2 bis 0,4 s lang
                _, m, b = min(passt, key=lambda k: k[0])
                self.spuren[nr], self.falsch, self.berichtigt = b, {}, (t, 'Farbe')
                a.farbe, b.farbe = a.sieht_aus.copy(), b.sieht_aus.copy()
                if m is None:
                    self.namenlos = [x for x in self.namenlos if x is not b] + [a]
                elif m not in self.farben or weit(a, m) < 30:
                    self.spuren[m] = a
                else:                                                   # das war gar kein Auto
                    del self.spuren[m]
                return
        fehlen = [m for m in self.farben if self._spielt(m) and (m not in self.spuren or t - self.spuren[m].t > VERSCHOLLEN)]
        for nr, a in list(self.spuren.items()):                         # sieht klar aus wie ein anderes Auto, das gerade nirgends zu sehen ist
            k = min(((weit(a, m), m) for m in fehlen if m != nr), default=None) if a.sieht_aus is not None and a.t == t and nr in self.farben and not a.getippt else None
            if not k or a.bestaetigt is not None and t - a.bestaetigt < 1.2 or k[0] > 14 or weit(a, nr) < 2 * k[0] + 10:
                self.fremd.pop(nr, None)
                continue
            self.fremd[nr] = self.fremd.get(nr, 0) + 1
            if self.fremd[nr] > 20:
                self.spuren[k[1]] = self.spuren.pop(nr)
                self.fremd, self.berichtigt = {}, (t, 'Farbe')
                return
        for a in [a for a in self._sichere()[len(self.spuren):] if a.sieht_aus is not None and a.t == t and t - a.weg[0][0] > .4 and not self._licht(a, t)]:
            k = sorted((weit(a, nr), nr) for nr in self.farben if self._spielt(nr))
            if k and k[0][0] < 15 and (len(k) == 1 or k[1][0] > 1.6 * k[0][0] + 3):
                nr = k[0][1]
                if (nr not in self.spuren or t - self.spuren[nr].t > VERSCHOLLEN) and self._erreichbar(nr, a, t):
                    self.spuren[nr] = a
                    self.namenlos = [x for x in self.namenlos if x is not a]
                    return

    def _lerne_farbe(self, nr, a):
        """Die Farbe wird bei jeder sicheren Überfahrt etwas genauer. Eine ganz andere gilt erst nach drei Überfahrten hintereinander: Dann
        fährt auf dem Platz ein anderes Auto. Einmal kann auch ein Nachbar dazwischengekommen sein."""
        if nr not in self.farben or nr not in self.frisch:
            self.farben[nr] = a.sieht_aus.copy()
            self.frisch.add(nr)
        elif np.linalg.norm(a.sieht_aus - self.farben[nr]) < 16:
            self.farben[nr] = self.farben[nr] + .03 * (a.sieht_aus - self.farben[nr])
            self.fremde_farbe.pop(nr, None)
        else:
            alt = self.fremde_farbe.get(nr)
            passt = alt and np.linalg.norm(alt[0] - a.sieht_aus) < 14
            if not passt:
                self.fremde_farbe[nr] = (a.sieht_aus.copy(), {a.bestaetigt})
            else:
                alt[1].add(a.bestaetigt)
                if len(alt[1]) >= 3:
                    self.farben[nr] = a.sieht_aus.copy()
                    del self.fremde_farbe[nr]
            return
        a.farbe = a.sieht_aus.copy()

    def _trenne(self, t, flecken):
        """Autos dicht nebeneinander sind im Bild ein Fleck: Jedes bekommt seinen Teil."""
        L, self.geteilt = self.strecke.laenge, set()
        if not L or not self.h:
            return flecken
        autos = [(a.dann(t), (a.gross or 1.0) * self.strecke.autoflaeche(a.s)) for a in self._sichere() if t - a.t < .5]
        erg = []
        for f in flecken:
            k = [(p, g) for p, g in autos if np.hypot(p[0] - f[0], p[1] - f[1]) < 40]
            teile = self.h.teile(f, [p for p, _ in k]) if len(k) > 1 and f[2] > .7 * sum(sorted(g for _, g in k)[:2]) else None
            if not teile and f[2] > 1.7 * self.strecke.autoflaeche(self.strecke.ort(f[0], f[1])[0]) and self._zwei_moeglich(f, t):
                teile = self.h.nach_farbe(f, list(self.farben.values()), self.strecke.autoflaeche(self.strecke.ort(f[0], f[1])[0]))
                erg += teile or [f]                                     # diese Teile haben reine Farben
                continue
            self.geteilt.update(teile or ())
            erg += teile or [self._ohne_lichtkegel(f, t) if len(k) < 2 else f]
        return erg

    def _ohne_lichtkegel(self, f, t):
        """Im dunklen Zimmer ist der Scheinwerferkegel heller und größer als das Auto (26.12.2026). Er liegt immer vor ihm: Ist ein Fleck viel länger
        als ein Auto, zählt nur sein hinteres Ende. In Kurven leuchtet er neben die Bahn: Erwartet sie dort ein angetipptes Auto, zählt nur, was auf der Bahn liegt."""
        l = self.strecke
        s0, abstand, _ = l.ort(f[0], f[1])
        auto = l.autoflaeche(s0)
        erwartet = [(b.s + b.vs * min(t - b.t, .5)) % 1 for b in self.spuren.values() if b.getippt and not b.wartet and t - b.t < 1]
        p = self.h.punkte(f) if 2.5 * auto < f[2] < 7 * auto and (abstand < .3 or erwartet) or erwartet and 7 * auto <= f[2] < 25 * auto else None         # gemessen 2,7 bis 6,2 Autos; noch größer ist es eine Hand
        if p is None or not hasattr(l, 'schlitze'):
            return f
        schritt = max(1, len(p[0]) // 300)
        y, x = p[0][::schritt], p[1][::schritt]
        n = len(l.s)
        i = (int(s0 * n) + np.arange(-int(.09 * n), int(.09 * n), 3)) % n               # nur hier in der Nähe, nicht auf der Fahrbahn darüber
        d = np.where(l.unten[:, i][:, :, None], 1e6, np.hypot(l.schlitze[:, i, 0][:, :, None] - x, l.schlitze[:, i, 1][:, :, None] - y))
        j = i[np.argmin(d.min(0), 0)]
        a, q = l.px_laengs[j], l.px_quer[j]
        det = a[:, 0] * q[:, 1] - a[:, 1] * q[:, 0]
        dx, dy = x - l.xy[j, 0], y - l.xy[j, 1]
        laengs, quer = (q[:, 1] * dx - q[:, 0] * dy) / det, (a[:, 0] * dy - a[:, 1] * dx) / det
        weg = ((l.s[j] - s0 + .5) % 1 - .5) * l.laenge + np.clip(laengs, -.05, .05)     # Meter vor der Mitte des Flecks
        neben = np.abs(l.spuren[:, j] - quer).min(0)
        auf = neben < .045
        if erwartet and (auf.mean() < .7 or f[2] >= 7 * auto):
            da = [np.abs((l.s[j] - s + .5) % 1 - .5) * l.laenge for s in erwartet]
            auf = auf & (np.min(da, 0) < .3)
            if auf.sum() * schritt < .5 * auto:
                return f
        elif auf.sum() < 10 or auf.mean() < .7 or abstand >= .3:                                                   # ein Kegel liegt auf der Fahrbahn, ein Arm ragt herüber
            return f
        heck = np.percentile(weg[auf], 4)
        if np.percentile(weg[auf], 96) - heck < .19:
            return f
        hinten = auf & (weg < heck + .14)
        mitte = np.median(quer[auf & (weg < heck + .09)])
        hinten &= np.abs(quer - mitte) < .045
        if hinten.sum() < 6 or hinten.sum() * schritt < .85 * auto:                              # der Rest wäre kleiner als ein Auto: Hand oder Schatten
            return f
        neu = (float(x[hinten].mean()), float(y[hinten].mean()), int(hinten.sum() * schritt))
        self.h.teil[neu] = (y[hinten], x[hinten])
        return neu

    def _zwei_moeglich(self, f, t):
        """Fehlt gerade ein bekanntes Auto? Sonst sind alle anderswo zu sehen, und der große Fleck ist eins mit viel Licht."""
        weg = sum(nr not in self.spuren or t - self.spuren[nr].t > .1 or np.hypot(self.spuren[nr].x - f[0], self.spuren[nr].y - f[1]) < 30 for nr in self.farben)
        return weg >= 2

    def _vergib(self, t, wahl, frei):
        """wahl: [(Abstand, Spur, Fleck)]. Jedes Auto bekommt höchstens einen Fleck, die nächsten zuerst. Liefert, was übrig ist."""
        for d, a, f in sorted(wahl, key=lambda w: w[0]):
            if a.t == t or f not in frei:
                continue
            s, abstand, quer = self.strecke.ort(f[0], f[1], a.s, .03, .06 + 2 * max(a.vs, .05) * (t - a.t))
            if abstand > self.strecke.daneben and self.strecke.laenge and self.strecke.verschwindet(a.s) and self.strecke.ort(f[0], f[1])[1] < self.strecke.sitzt:
                continue                                                # fährt gleich unter der Brücke durch, und das hier steht oben drauf
            if abstand > self.strecke.daneben and self._andersfarbig(a.farbe, f) > 7:
                continue                                                # Lichtkegel an der Wand, kein abgeflogenes Auto
            if abstand > self.strecke.daneben:                          # neben der Bahn: Ort bleibt, der Fleck zählt trotzdem als Auto
                s, quer, a.daneben = a.s, a.quer, a.daneben or t
            else:
                a.daneben = None
            a.folge(t, f[0], f[1], s, quer)
            a.fleck = f
            if self.strecke.laenge:
                a.gross += .1 * (min(3.0, f[2] / self.strecke.autoflaeche(s)) - a.gross)
                if a.vs * self.strecke.laenge > .25 and a.gefahren * self.strecke.laenge > .3:
                    self.passiert.append((t, a.s, a.quer, a))
                self._steht_da(a)
                self._spur(a)
            frei.remove(f)
        return frei

    def _spur(self, a):
        """Die Spur wechselt ein Auto nur an einer Weiche. Fahren zwei nebeneinander, liegt der Fleck oft dazwischen: Dann gilt, was vorher war."""
        neu = 1 if a.quer > 0 else -1
        if neu == a.spur or abs(a.quer) < .02:
            a.anders_seit = None
            return
        a.anders_seit = a.anders_seit or a.t
        weiche = any(0 < ((a.s - w + .5) % 1 - .5) * self.strecke.laenge < 1 for w in self.strecke.weichen)
        if not a.spur or a.t - a.anders_seit > (.1 if weiche else .7):
            a.spur, a.anders_seit = neu, None

    def _steht_da(self, a):
        if self.h and a.gefahren * self.strecke.laenge <= .3 and a.gross > .5:
            a.echt += .05 * (self.h.echt(a.fleck) - a.echt)
            a.frei = a.frei or a.echt > .6 and not self._licht(a, a.t)

    def bekannte(self, t):
        """[(x, y, Radius)] der Autos, die sicher welche sind: Sie sollen nicht im Hintergrund verschwinden."""
        L = self.strecke.laenge if self.strecke else None
        if not L:
            return []
        k = [*self._sichere(), *(a for a in self.namenlos if a.frei and a.echt > .6)]
        return [(a.x, a.y, 4 + 1.6 * self.strecke.autoflaeche(a.s) ** .5) for a in k if t - a.t < .9]

    def vergiss(self, geister):
        """Diese Spuren gehören zu keinem Auto mehr. Hatte eine einen Namen, bekommt ihn das Auto, das dort gerade weggefahren ist."""
        self.namenlos, L = [a for a in self.namenlos if not any(a is g for g in geister)], self.strecke.laenge
        for nr in [nr for nr, a in self.spuren.items() if any(a is g for g in geister)]:
            g = self.spuren.pop(nr)
            weit = lambda b: 0.0 if b.sieht_aus is None or nr not in self.farben else float(np.linalg.norm(b.sieht_aus - self.farben[nr]))
            k = [b for b in self.namenlos if g.t - b.t < .2 and b.vs * L > .1 and .05 < ((b.s - g.s) % 1) * L < 2 and b.gross > .25 and weit(b) < 22 and not self._licht(b, g.t, nr)]
            if k and (len(k) == 1 or all(b.sieht_aus is not None for b in k) and nr in self.farben):
                b = min(k, key=weit)
                self.spuren[nr] = b
                self.namenlos = [x for x in self.namenlos if x is not b]
            elif g.bewiesen:                                        # erkannt und eben losgefahren: Gleich zeigt sich, was davon das Auto ist
                self.losgefahren[nr] = g.t, g.s

    def sieht_aus_wie(self, t, autos, werte):
        """Die Farbe zu den Autos, die am Schlitz verfolgt werden. Ohne Antippen bekommen sie danach auch ihren Namen, bis die Zähllinie es besser weiß."""
        for (s, spur, farbe), wert in zip(autos, werte):
            a = min((a for a in [*self.spuren.values(), *self.namenlos] if a.gleis == spur and a.gesehen == t), key=lambda a: abs((a.s - s + .5) % 1 - .5), default=None)
            if a is None or abs((a.s - s + .5) % 1 - .5) * self.strecke.laenge > .1:
                continue
            a.sieht_aus, a.sah = np.asarray(farbe), max(a.sah, wert or 0)
            nr = self._name(farbe, t) if any(a is b for b in self.namenlos) and (wert is None or wert >= KLAR) and a.vs * self.strecke.laenge < .3 else None
            if nr and nr not in self.verloren:
                self.spuren[nr], self.namenlos = a, [b for b in self.namenlos if b is not a]
            for n, b in self.spuren.items():
                if b is a and a.bestaetigt is not None and t - a.bestaetigt < 1.2:
                    self._lerne_farbe(n, a)
        ohne = [nr for nr in self.dabei or () if nr not in self.spuren] if self.fest else []
        if len(ohne) == 1 and len(self.dabei) > 1 and not self._wartet_auf_bewegung(t) and not any(b.getippt for b in self.spuren.values()):      # noch nichts angetippt: Es bleibt nur ein deutliches Auto übrig
            k = [b for b in self.namenlos if b.sieht_aus is not None and t - b.ab > 1.5 and any(b.gleis == g and abs((b.s - s + .5) % 1 - .5) * self.strecke.laenge < .1 and (w or 0) >= KLAR for (s, g, _), w in zip(autos, werte))]
            if len(k) == 1:
                self.spuren[ohne[0]], self.namenlos = k[0], [b for b in self.namenlos if b is not k[0]]

    def parke(self, t, autos, werte=None):
        """autos: [(Ort, Spur, Farbe)], die plan.Aussehen im Bild gefunden hat, auch wenn sie schon beim Einschalten dastanden. Sie gelten
        gleich als Hindernis, und passt die Farbe klar zu einem bekannten Auto, haben sie auch gleich dessen Namen. werte: wie deutlich es
        jeweils nach Auto aussieht; Undeutliches bekommt nur dann einen Namen, wenn nicht feststeht, wer mitfährt."""
        L, alle = self.strecke.laenge, [*self.spuren.values(), *self.namenlos]
        for (s, spur, farbe), wert in zip(autos, werte or [None] * len(autos)):
            klar = wert is None or not self.fest or wert >= KLAR
            i = int(s * len(self.strecke.s)) % len(self.strecke.s)
            quer, (x, y) = float(self.strecke.spuren[spur, i]), (float(v) for v in self.strecke.schlitze[spur, i])
            weg = lambda a: abs((a.s + a.vs * min(t - a.t, 1.0) - s + .5) % 1 - .5) * L
            selbe = lambda a: a.farbe is None or np.linalg.norm(a.farbe - farbe) < 15          # dicht hintereinander können zwei verschiedene stehen
            hier = [a for a in alle if (weg(a) < (.2 if selbe(a) else .1) and abs(a.quer - quer) < .07 or np.hypot(a.x - x, a.y - y) < (10 if a.echt > .9 else 20)) and (t - a.t < 1.5 or a.steht() or a.echt > .9)]
            if hier:
                a = min(hier, key=weg)
                if t - a.t > .2 and a.vs * L < .3:                      # steht und hebt sich nicht vom Hintergrund ab: ist aber noch da
                    a.t = t
                    a.weg.append((t, a.x, a.y, a.s))
                nr = self._name(farbe, t) if klar and any(a is b for b in self.namenlos) and (a.vs * L < .3 or t - a.t < .05 and a.vs * L < 1.5 and weg(a) < .07) else None
                n = next((n for n, b in self.spuren.items() if b is a), None)
                if n and not a.getippt and a.vs * L < .3 and weg(a) < .12:                # trägt es den Namen eines anderen? Hier stört kein Scheinwerferlicht die Farbe
                    m = self._name(farbe, t) if n in self.farben and np.linalg.norm(farbe - self.farben[n]) > 20 else None
                    a.zweifel = a.zweifel + 1 if m else 0
                    if a.zweifel >= 3:
                        self.spuren[m], a.farbe, a.sieht_aus, a.zweifel, self.berichtigt = self.spuren.pop(n), farbe, farbe, 0, (t, 'Farbe im Stand')
                if nr:                                                  # die Farbe ist erst jetzt bekannt
                    self.namenlos = [b for b in self.namenlos if b is not a]
                    self.spuren[nr], a.farbe, a.sieht_aus = a, farbe, farbe
                continue
            a = Spur(t, x, y, s)
            a.quer, a.spur, a.gross, a.echt, a.frei, a.farbe, a.sieht_aus = quer, (1, -1, 1)[spur], 1.0, 1.0, True, farbe, farbe
            zuvor = [k for k in self.kandidaten if k[1] == spur and abs((k[0] - s + .5) % 1 - .5) * L < .06 and t - k[3] < 1.5]
            self.kandidaten = [k for k in self.kandidaten if k not in zuvor and t - k[3] < 1.5] + [(s, spur, max([k[2] for k in zuvor], default=0) + 1, t)]
            if self.kandidaten[-1][2] < 3:                              # erst nach etwa einer Sekunde am selben Fleck: kein Flackern vom Licht
                continue
            a.sah = wert or 0.0
            nr = self._name(farbe, t) if klar else None
            if nr:
                self.spuren[nr] = a
            else:
                self.namenlos.append(a)
            alle.append(a)
        if self.licht_neu:
            self._vergleiche(t, autos)

    def _vergleiche(self, t, autos):
        """Nach dem Einschalten ist das Licht oft anders als beim letzten Mal: Am 26.12.2026 sah das rote Auto bei Tageslicht eher aus wie das
        weiße vom Abend davor. Stehen alle Autos da, zählt deshalb, wie sie sich voneinander unterscheiden, und nicht jede Farbe für sich."""
        nrn, L = sorted(self.dabei or ()), self.strecke.laenge
        if self._wartet_auf_bewegung(t) or not self.fest or not 2 <= len(nrn) <= 4 or any(nr not in self.farben for nr in nrn):
            return
        k = []
        for a in [*self.spuren.values(), *self.namenlos]:
            hier = [f for s, _, f in autos if abs((a.s - s + .5) % 1 - .5) * L < .1]
            if hier and t - a.t < .5 and a.vs * L < .1 and a.sah > 2.4:
                k.append((a.sah, len(k), a, hier[0]))
        k.sort(reverse=True)
        n, wege = len(nrn), []
        if len(k) < n:
            return
        soll = np.array([self.farben[nr] for nr in nrn])
        for wahl in itertools.permutations(range(min(len(k), n + 2)), n):       # die beiden deutlichsten Geister dürfen mitspielen
            d = np.array([k[i][3] for i in wahl]) - soll
            undeutlich = sum(4 * max(0.0, 5 - k[i][0]) for i in wahl)
            wege.append((float(np.linalg.norm(d - d.mean(0), axis=1).sum()) + undeutlich, wahl))      # was bei allen gleich anders ist, ist das Licht
        wege.sort()
        if wege[1][0] < wege[0][0] + 8:                                 # sehen sich zu ähnlich
            return
        k = [k[i] for i in wege[0][1]]
        neu = {nr: a for nr, (_, _, a, _) in zip(nrn, k)}
        if any(self.spuren.get(nr) is not a for nr, a in neu.items()):
            alle = [a for a in [*self.spuren.values(), *self.namenlos] if not any(a is b for b in neu.values())]
            if any(nr in self.spuren and self.spuren[nr] is not a for nr, a in neu.items()):
                self.berichtigt = t, 'Farbvergleich'
            self.spuren, self.namenlos = neu, alle
        # Die Farben selbst gelten weiter, bis die Zähllinie die Autos bestätigt: Am Fenster sieht dasselbe Auto ganz anders aus als unter der Lampe
        self.licht_neu, self.falsch, self.fremd, self.fremde_farbe = False, {}, {}, {}

    def _wartet_auf_bewegung(self, t):
        if self.nur_bewegung is not None and (t > self.nur_bewegung or self.dabei and all(nr in self.spuren and self.spuren[nr].bewiesen for nr in self.dabei)):
            self.nur_bewegung = None
        return self.nur_bewegung is not None

    def _name(self, farbe, t):
        """Welches bekannte Auto hat klar diese Farbe und wird gerade nirgends gesehen? None, wenn keins oder nicht eindeutig."""
        k = sorted((float(np.linalg.norm(farbe - f)), nr) for nr, f in self.farben.items() if self._spielt(nr))
        if self._wartet_auf_bewegung(t):
            return None
        neuling = self.fest and any(m not in self.farben for m in self.dabei or ())        # ein Auto, dessen Farbe sie noch nicht kennt, kann jedem ähneln
        if not k or k[0][0] > (9 if neuling else 16) or len(k) > 1 and k[1][0] < 1.6 * k[0][0]:
            return None
        nr = k[0][1]
        return nr if nr not in self.spuren or t - self.spuren[nr].t > VERSCHOLLEN else None

    def _folge_namenlosen(self, t, flecken):
        neu = []
        for x, y, flaeche in flecken:
            nah = [a for a in self.namenlos if a.t < t and np.hypot(a.x + a.vx * (t - a.t) - x, a.y + a.vy * (t - a.t) - y) < 14 + 1.2 * np.hypot(a.vx, a.vy) * (t - a.t)]
            a = min(nah, key=lambda a: np.hypot(a.x - x, a.y - y)) if nah else None
            s, abstand, quer = self.strecke.ort(x, y, *((a.s, .03, .08) if a else ()))
            if abstand > (self.strecke.nah if a else self.strecke.sitzt):
                continue
            if a:
                a.folge(t, x, y, s, quer)
            else:
                a = Spur(t, x, y, s)
                a.quer = quer
                neu.append(a)
            a.gross += .2 * (flaeche / self.strecke.autoflaeche(s) - a.gross)
            a.fleck = (x, y, flaeche)
            self._spur(a)
            self._steht_da(a)
        self.namenlos = [a for a in self.namenlos if t - a.t < .9] + neu

    def faehrt_vorbei(self, t):
        """Fährt gerade ein bekanntes Auto nah an einem ohne Namen? Liefe das jetzt auch los, wären sie nebeneinander kaum zu unterscheiden."""
        L = self.strecke.laenge
        return any(b.vs * L > .1 and t - b.t < 1 and abs((b.s - a.s + .5) % 1 - .5) * L < 1.6
                   for a in self.namenlos if t - a.t < 1 and a.gross > .5 and a.vs * L < .1 and not self._licht(a, t) for b in self.spuren.values())

    def wer_zuerst(self, nrn, t):
        """In dieser Reihenfolge sollen die Autos ohne Namen losfahren: zuerst, wer nach seiner Farbe wohl am meisten Platz vor sich hat."""
        da = [a for a in self.namenlos if t - a.t < 1 and a.gross > .5 and a.sieht_aus is not None]
        alle = [*self.spuren.values(), *da]

        def platz(a):
            return min([self._voraus(a, b, t) for b in alle if b is not a and abs(self._quer(b) - self._quer(a)) < .06], default=9.0)

        def wohl(nr):
            if nr in self.farben:
                return min(da, key=lambda a: float(np.linalg.norm(a.sieht_aus - self.farben[nr])))
            return max(da, key=lambda a: min((float(np.linalg.norm(a.sieht_aus - f)) for f in self.farben.values()), default=0.0))      # neues Auto: sieht aus wie keins der bekannten
        return sorted(nrn, key=lambda nr: -platz(wohl(nr))) if da else list(nrn)

    def erkenne(self, nr, t, allein=False, seit=None):
        """Auto nr bekommt gerade als einziges unbekanntes Gas: Fährt genau ein namenloses Auto, ist es das. allein: Der Mac fährt alle Autos,
        die Farbe spielt dann keine Rolle. seit: Da bekam es Gas, vorher stand es also schon da.
        Liefert True, False oder 'zwei', wenn es ein anderes Auto vor sich her schiebt."""
        k = [a for a in self.namenlos if t - a.t < .2 and not self._licht(a, t, nr) and a.t - a.weg[0][0] > .8 and a.gross > .5 and a.vs * self.strecke.laenge > .15 and
             .2 < ((a.s - a.weg[0][3]) % 1) * self.strecke.laenge < 4]
        k = [a for a in k if self._erreichbar(nr, a, t)]
        if self.h and nr in self.farben and not allein:                 # die Farbe ist bekannt: Ein andersfarbiges Auto ist es nicht
            k = [a for a in k if a.sieht_aus is not None and np.linalg.norm(a.sieht_aus - self.farben[nr]) < 16]
        if seit is not None:                                            # was erst danach auftaucht, ist ein Doppelgänger eines anderen Autos
            rollte = lambda a: [p for p in a.weg if seit - .5 < p[0] <= seit]        # fuhr da schon: gehört zu einem früheren Versuch
            k = [a for a in k if (a.ab < seit or a.frei) and not (rollte(a) and ((rollte(a)[-1][3] - rollte(a)[0][3] + .5) % 1 - .5) * self.strecke.laenge > .06)]
        standen = [a for a in k if a.frei or a.echt > .6]               # waren schon da, bevor sie losfuhren: Autos und kein Licht
        if len(standen) > 1:
            return 'zwei'
        k = standen or k
        if len(k) > 1 and all(min((a.s - k[0].s) % 1, (k[0].s - a.s) % 1) * self.strecke.laenge < .4 for a in k):
            k = [min(k, key=lambda a: abs(abs(a.quer) - self.strecke.halb))]        # ein Auto und sein Schatten: Das Auto sitzt im Schlitz
        if len(k) == 1 and (nr not in self.spuren or t - self.spuren[nr].t > VERSCHOLLEN):
            self.spuren[nr] = k[0]
            k[0].bewiesen = True
            self.namenlos.remove(k[0])
            return True
        return False

    frei, geteilt = (), frozenset()

    def andere(self, nr, t):
        """[(Meter voraus, Querlage, Tempo in m/s)] aller anderen Autos. Namenlose zählen nur, wenn sie selbst gefahren sind oder als Hindernis
        wirklich dastehen, und nicht dicht vor einem bekannten Auto: Das ist dessen Scheinwerferlicht auf der Bahn."""
        if self.netz:                                                   # das Netz sieht nur wirkliche Autos. Eins, das neben dem Schlitz liegt, versperrt die Spur, auf der es liegt
            ich, erg = self.spuren[nr], []
            for n, a in [*self.spuren.items(), *((None, a) for a in self.namenlos)]:
                if a is ich:
                    continue
                tempo = min(a.vs * self.strecke.laenge, self.modell.get(n, 9.0) + .05)      # nimmt die KI einem Auto das Gas weg, weiß es das Auto dahinter sofort und nicht erst 0,3 s später aus dem Bild
                if t - a.hinten[0] < .2:
                    erg += [((a.hinten[1] - ich.s - ich.vs * min(t - ich.t, 1.0)) % 1 * self.strecke.laenge, g, 0.0) for g in (self.strecke.halb, -self.strecke.halb)]
                sperrt = t - a.hand < .5 or a.quert                    # Weiß wurde aus dem Spurwechsel genau vor Rot geschoben (Simulation 28.12.2026, Fall 91)
                if a.q is not None or sperrt:                  # liegt neben dem Schlitz, steht quer auf der Weiche oder zwischen den Spuren, oder jemand greift gerade danach:
                    halb, eigen = self.strecke.halb, None if a.daneben is not None else self._quer(a)      # Dann kann es gleich auf jeder Spur stehen, und da ist eine Hand
                    erg += [(self._voraus(ich, a, t), g, 0.0 if a.daneben is not None or sperrt else tempo) for g in (halb, -halb)
                            if sperrt or abs(a.q - g) < (.095 if a.daneben is not None else .062) or eigen is not None and abs(eigen - g) < .02]
                else:
                    erg.append((self._voraus(ich, a, t), self._quer(a), tempo))
            return erg
        ich, L, zuviel = self.spuren[nr], self.strecke.laenge, self.zuviel(t)
        k = [a for n, a in self.spuren.items() if n != nr]
        k += [a for a in self.namenlos if a.gross > .5 and (a.gefahren * L > .3 or a.echt > .6 and a.gross < 3 and abs(abs(a.quer) - self.strecke.halb) < .03)
              and (a.frei or not self._licht(a, t))
              and not self._egal(a, t) and not any(a is g for g in zuviel) and not (abs(self._quer(a) - self._quer(ich)) < .06 and min(self._voraus(ich, a, t), self._voraus(a, ich, t)) < .10)]     # Autos sind 13 cm lang: So nah ist es ein Stück von ihm selbst
        return [(self._voraus(ich, a, t), self._quer(a), a.vs * L) for a in k]

    def fehlen(self, t):
        """Autos, die mitfahren, aber gerade nicht zu sehen sind"""
        return [nr for nr in self.dabei or () if nr not in self.spuren or t - self.spuren[nr].t > (40 if self.spuren[nr].steht() else 1.5)]

    def zuviel(self, t):
        """Was ohne Namen ist und kein Auto sein kann, weil alle anderen schon da sind. Fehlen noch welche, zählt nur das Glaubwürdigste."""
        if self.dabei is None or not self.namenlos or self.netz:
            return []
        fehlen, L = self.fehlen(t), self.strecke.laenge or 0

        def beweis(a):
            farbe = [float(np.linalg.norm(a.sieht_aus - self.farben[nr])) for nr in fehlen if nr in self.farben] if a.sieht_aus is not None else []
            if self.am_schlitz and hasattr(a, 'menge'):
                return a.menge + 20 * (abs((a.s - a.geburt + .5) % 1 - .5) * L > .3)
            return min(a.sah, 5) + 3 * (a.gefahren * L > .5) - min(farbe, default=20) / 10
        k = sorted(self.namenlos, key=beweis, reverse=True)[len(fehlen):]
        return k if self.fest else [a for a in k if a.sah < 2.6 and a.gefahren * L < .5]

    def _spielt(self, nr):
        return not self.fest or not self.dabei or nr in self.dabei

    def glaubwuerdiger(self, t):
        """Steht ein Auto dort, wo es kaum nach Auto aussieht, und woanders steht ohne Namen eins in seiner Farbe, das viel klarer ist: Name dorthin.
        Liefert die Geister, die dabei übrig bleiben."""
        weg = []
        for nr, a in list(self.spuren.items()):
            if nr not in self.farben or a.getippt or not 0 < a.sah < 2.2 or a.vs * self.strecke.laenge > .15 or a.bestaetigt is not None and t - a.bestaetigt < 1.2:
                continue
            k = [b for b in self.namenlos if t - b.t < .5 and b.sah > max(2.4, 1.5 * a.sah) and b.sieht_aus is not None and np.linalg.norm(b.sieht_aus - self.farben[nr]) < 16]
            if k:
                b = max(k, key=lambda b: b.sah)
                self.spuren[nr], self.berichtigt = b, (t, 'steht woanders klarer')
                self.namenlos = [x for x in self.namenlos if x is not b]
                weg.append(a)
        return weg

    def zweifle(self, nr, t):
        """Auto nr steht schon lange vor etwas ohne Namen, das nicht klar wie ein Auto aussieht: für eine Weile nicht mehr beachten."""
        ich, L = self.spuren.get(nr), self.strecke.laenge
        k = [(self._voraus(ich, a, t), i, a) for i, a in enumerate(self.namenlos) if abs(self._quer(a) - self._quer(ich)) < .06 and a.vs * L < .1] if ich else []
        if k and min(k)[0] < 1.5 and min(k)[2].sah < 2.6:
            a = min(k)[2]
            self.egal.append((a.s, self._quer(a), t + 15))
            return True
        return False

    def _egal(self, a, t):
        self.egal = [e for e in self.egal if e[2] > t]
        return any(abs((a.s - s + .5) % 1 - .5) * self.strecke.laenge < .15 and abs(self._quer(a) - q) < .06 for s, q, _ in self.egal)

    def _quer(self, a):
        return a.quer if abs(a.quer) > .09 or not a.spur else a.spur * self.strecke.halb

    def vorn(self, nr, t):
        """Nächstes Auto voraus auf derselben Spur: (Abstand in m, Tempo in m/s)"""
        ich, andere, box = self._quer(self.spuren[nr]), self.andere(nr, t), getattr(self.strecke, 'box', None)
        k = [(weg, v) for weg, quer, v in andere if abs(quer - ich) < .06]
        if box is not None and ich > 0:                                 # Boxenausfahrt: Dort treffen Gasse und Innenspur zusammen
            L, s = self.strecke.laenge, self.spuren[nr].s
            for weg, quer, v in andere:
                ort = (s + weg / L) % 1
                faehrt_aus = ich < .09 and quer > .09 and v > .15 and box[2] < ort < box[3] + .01
                gleich_davor = ich > .09 and 0 < quer < .09 and box[3] - .02 < ort < box[3] + .12
                if weg < 1.6 and (faehrt_aus or gleich_davor):
                    k.append((weg, v))
                elif nr in self.zur_box and ich < .09 < quer and weg < 1.8 and (box[0] - s) % 1 * L < weg:      # will in die Gasse, und dort steht schon eins
                    k.append((weg, v))
        return min(k) if k else None

    def _voraus(self, a, b, t):
        """So viele Meter ist b vor a."""
        return (b.s + b.vs * min(t - b.t, 1.0) - a.s - a.vs * min(t - a.t, 1.0)) % 1 * self.strecke.laenge

    def _licht(self, a, t, ausser=None):
        """Gehört der Fleck zu einem bekannten Auto oder zu seinem Scheinwerferlicht? Sieht er aus wie ein bekanntes Auto, ist er eins."""
        if a.sieht_aus is not None and a.gross > .7 and any(np.linalg.norm(a.sieht_aus - f) < 16 for nr, f in self.farben.items()
                                                            if nr == ausser or nr not in self.spuren or t - self.spuren[nr].t > .3):
            return False
        return any((self._voraus(b, a, t) + .2) % self.strecke.laenge < .9 for nr, b in self.spuren.items() if nr != ausser and t - b.t < VERSCHOLLEN)

    def linie(self, nr, t):
        """Die Control Unit hat Auto nr gesehen. True, wenn dabei die Strecke gelernt wurde."""
        vorher, self.linien[nr] = self.linien.get(nr), t
        if nr in self.spuren and not self.am_schlitz:
            self.spuren[nr].getippt = False
        if self.strecke is None:
            allein = all(n == nr or t - z > 25 for n, z in self.linien.items())
            if vorher is not None and allein and 4 < t - vorher < 25:
                self.strecke = Strecke.aus_runde(vorher, t, self.lern)
            if self.strecke is None:
                return False
            _, x, y = self.lern[-1]
            self.spuren = {nr: Spur(self.lern[-1][0], x, y, 0.0)}
            return True
        if self.am_schlitz:
            self._linie_am_schlitz(nr, t)
            return False
        if vorher is None and self.licht_neu and self.strecke.laenge:
            self._erste_ueberfahrt(nr, t)
        self._ordne_zu(nr, t)
        a, L = self.spuren.get(nr), self.strecke.laenge
        if a is not None:
            eng = L and (any(n != nr and t - z < .6 for n, z in self.linien.items()) or
                         any(b is not a and t - b.t < .5 and b.gross > .5 and abs((b.s - a.s + .5) % 1 - .5) * L < .5 for b in self._grosse()))
            if not eng:                                                 # im Pulk über die Linie: Da ist nichts sicher
                a.bestaetigt, a.bewiesen = t, True
            else:
                for n in [nr, *(n for n, z in self.linien.items() if t - z < .6)]:
                    if n in self.spuren:
                        self.spuren[n].bestaetigt = None
        return False

    tippt = netz = False                                                # netz: netzauge.Fuehrung sagt, wo die Autos sind

    def _linie_am_schlitz(self, nr, t):
        self.ueberfahrten.append((nr, t))

    def _gleiche_linie_ab(self, t):
        """Die Control Unit irrt sich nicht. Kurz nach jeder Gruppe von Überfahrten: Welches Auto sah die Kamera wann über die Linie fahren?
        Passt eine andere Zuordnung besser zu den gemessenen Zeiten, bekommen die Autos die richtigen Namen."""
        if self.tippt:                                                  # da schiebt oft eins das andere über die Linie; Namen gibt nur das Antippen (Simulation 27.12.2026)
            self.ueberfahrten, self.querungen = [], []
            return
        for a in [*self.spuren.values(), *self.namenlos]:
            vor, a.vor_linie = getattr(a, 'vor_linie', None), (t, a.s)
            if vor and vor[1] > .85 and a.s < .15 and t - vor[0] < .5:
                d1, d2 = (1 - vor[1]) * self.strecke.laenge, a.s * self.strecke.laenge
                self.querungen.append((a, vor[0] + (t - vor[0]) * d1 / max(1e-6, d1 + d2)))
        self.querungen = [q for q in self.querungen if t - q[1] < 4]
        if not self.ueberfahrten or t - self.ueberfahrten[-1][1] < .4:
            return
        gruppe = [self.ueberfahrten.pop()]                              # alle, die dicht hintereinander kamen
        while self.ueberfahrten and gruppe[-1][1] - self.ueberfahrten[-1][1] < .9:
            gruppe.append(self.ueberfahrten.pop())
        self.ueberfahrten = []
        gruppe = gruppe[::-1]
        von, bis = gruppe[0][1] - .75, gruppe[-1][1] + .35
        autos = [(a, z) for a, z in self.querungen if von < z < bis and (any(a is b for b in self.spuren.values()) or any(a is b for b in self.namenlos))]
        if len({nr for nr, _ in gruppe}) < len(gruppe) or len({id(a) for a, _ in autos}) < len(autos) or len(autos) != len(gruppe) or len(gruppe) > 5:
            return
        heisst = lambda a: next((n for n, b in self.spuren.items() if b is a), None)
        for nr, _ in gruppe:                                            # steht oder kriecht das Auto selbst gerade an der Linie, widerspricht die Meldung ihm nicht: Es war nur noch nicht ganz drüben
            a = self.spuren.get(nr)
            if a is not None and a.bewiesen and not any(a is b for b, _ in autos) and t - a.gesehen < .5 and abs((a.s + .5) % 1 - .5) * self.strecke.laenge < .4:
                return

        def kosten(p):
            d = np.array([z - autos[i][1] for (_, z), i in zip(gruppe, p)])
            m = float(np.clip(np.median(d), -.05, .30))                 # so viel später meldet die Control Unit
            return float(np.abs(d - m).sum() + .5 * abs(np.median(d) - m) * len(d))
        jetzt = [next((i for i, (a, _) in enumerate(autos) if heisst(a) == nr), None) for nr, _ in gruppe]
        beste = min(itertools.permutations(range(len(autos))), key=kosten)
        unsicher = .10 + sum(.08 / max(.12, a.vs * self.strecke.laenge) for a, _ in autos if a.bewiesen)      # 8 cm daneben sind bei einem langsamen Auto viel Zeit. Zu zweit fast gleichzeitig: im Zweifel bleiben die Namen
        if None not in jetzt and sorted(jetzt) == list(range(len(autos))) and kosten(jetzt) < kosten(beste) + unsicher:
            beste = jetzt
        elif len(gruppe) > 1:                                           # nur, wenn es eindeutig ist
            k = sorted(kosten(p) for p in itertools.permutations(range(len(autos))))
            if k[1] - k[0] < .06:
                return
        neu = {nr: autos[i][0] for (nr, _), i in zip(gruppe, beste)}
        self.querungen = [q for q in self.querungen if not any(q[0] is a for a in neu.values())]      # jede Überfahrt gehört zu einer Meldung
        if any(self.spuren.get(nr) is not a for nr, a in neu.items()):
            alle = [*self.spuren.values(), *self.namenlos]
            rest = {n: a for n, a in self.spuren.items() if n not in neu and not any(a is b for b in neu.values())}
            verdraengt = [n for n in self.spuren if n not in neu and n not in rest]      # ihr Auto heißt jetzt anders
            self.spuren = {**rest, **neu}
            frei = [a for a in alle if not any(a is b for b in self.spuren.values())]
            for n in verdraengt:                                        # es bleibt nur eins übrig: getauscht
                k = [a for a in frei if t - a.gesehen < 1]
                if len(verdraengt) == 1 and len(k) == 1:
                    self.spuren[n] = k[0]
                    frei = [a for a in frei if a is not k[0]]
            self.namenlos = frei
            self.berichtigt = t, 'Zähllinie'
        for nr, a in neu.items():
            a.bestaetigt, a.bewiesen, a.getippt = t, True, True
            self.verloren.pop(nr, None)

    def _erste_ueberfahrt(self, nr, t):
        """Die Control Unit irrt sich nicht, die Farbe vom letzten Mal schon: Fährt an der Linie nur eins und trägt es einen Namen, den die
        Zähllinie noch nie bestätigt hat, ist es Auto nr, egal welche Farbe es hat."""
        L = self.strecke.laenge
        dort = [a for a in self._grosse() if t - a.t < .3 and (a.s + .06) % 1 < .16]
        if len(dort) != 1 or dort[0].vs * L < .15 or self.spuren.get(nr) is dort[0]:
            return
        a, n = dort[0], next((n for n, b in self.spuren.items() if b is dort[0]), None)
        if n is None and (nr not in self.farben or a.sieht_aus is None or np.linalg.norm(a.sieht_aus - self.farben[nr]) < 26) or n in self.linien:
            return                                                      # der gewöhnliche Weg reicht, oder es ist sicher Auto n
        alt = self.spuren.pop(nr, None)
        self.spuren.pop(n, None)
        self.namenlos = [b for b in self.namenlos if b is not a] + ([alt] if alt and n is None else [])
        self.spuren[nr] = a
        if alt and n is not None:                                       # vertauscht
            self.spuren[n] = alt
        self.farben = {m: f for m, f in self.farben.items() if m in self.linien and m != nr}       # alle anderen Farben stimmen dann auch nicht mehr
        if a.sieht_aus is not None:
            self.farben[nr] = a.sieht_aus.copy()
        self.licht_neu, self.falsch, self.fremd, self.fremde_farbe, self.berichtigt = False, {}, {}, {}, (t, 'erste Überfahrt')

    def _ordne_zu(self, nr, t):
        L = self.strecke.laenge
        a = self.spuren.get(nr)
        if a is None or min(a.s, 1 - a.s) > .12:                        # nicht oder am falschen Ort verfolgt: neu zuordnen
            wo = lambda s: abs((s + .49) % 1 - .5)                      # die Meldung kommt etwas später: erwartet bei .01
            sicher = [(wo(b.s), i, b) for i, b in enumerate(self._sichere()[len(self.spuren):]) if t - b.t < .3 and (b.s + .05) % 1 < .13 and (b.vs * (L or 0) > .15 or not L)]      # ein Geist fährt nicht
            k = [(self.strecke.ort(f[0], f[1], 0.0, .05, .08), f) for f in self.frei]
            k = [(wo(s), s, f) for (s, d, _), f in k if d < self.strecke.nah]
            if nr in self.farben and self.h:                            # nur Autos in der bekannten Farbe kommen in Frage, wenn man sie schon sieht
                anders = lambda b: b.sieht_aus is not None and np.linalg.norm(b.sieht_aus - self.farben[nr]) > 26
                sicher = [x for x in sicher if not anders(x[2])]
                k = [x for x in k if self._andersfarbig(self.farben[nr], x[2]) < 6]
            falsch = [(min(b.s, 1 - b.s), n) for n, b in self.spuren.items() if n != nr and t - b.t < .3 and (b.s + .05) % 1 < .13 and t - self.linien.get(n, -9e9) > 1
                      and not (nr in self.farben and b.sieht_aus is not None and np.linalg.norm(b.sieht_aus - self.farben[nr]) > 26)]
            if sicher:
                self.spuren[nr] = min(sicher)[2]
                self.namenlos = [b for b in self.namenlos if b is not self.spuren[nr]]
            elif k:
                _, s, f = min(k)
                self.spuren[nr] = Spur(t, f[0], f[1], s)
                self.namenlos = [a for a in self.namenlos if np.hypot(a.x - f[0], a.y - f[1]) > 12]      # hat jetzt einen Namen
            elif falsch:                                                # an der Linie ist nur eins, und das trägt den falschen Namen: tauschen
                n = min(falsch)[1]
                self.spuren[nr], self.berichtigt = self.spuren.pop(n), (t, 'Zähllinie')
                if a is not None:
                    self.spuren[n] = a
            elif a is not None:
                del self.spuren[nr]


# Ort 0–1, steht seit 1 s, gerade nicht zu sehen, Runden je s, Querlage in m, seit gut 0,3 s neben der Bahn,
# plan.Lage wenn bekannt, letzter gesehener Ort und wann das war, nächstes Auto voraus auf derselben Spur (Abstand m, Tempo m/s) oder None,
# alle anderen Autos [(Meter voraus, Querlage, Tempo)]
Blick = collections.namedtuple('Blick', 's steht verdeckt tempo quer daneben lage roh bild_t vorn andere', defaults=(0.0, False, None, 0.0, None, None, ()))


class Auge(threading.Thread):
    """Liest die Kamera, solange an ist. zustand: aus, sucht, lernt, sieht, fehler"""

    def __init__(self, geaendert=lambda: None, wunsch='iPhone', starte=None, uhr=time.monotonic, strecke=None, gemerkt=None):
        """strecke: Pfad zu strecke.json; gemerkt: Datei, in der die letzte Kameralage steht"""
        super().__init__(daemon=True)
        self.geaendert, self.wunsch, self.uhr = geaendert, wunsch, uhr
        self.starte = starte or self._ffmpeg
        self.schluss, self.an, self.sperre = threading.Event(), False, threading.Lock()
        self.zustand, self.text, self.letztes, self.takt, self.rechner = 'aus', '', None, 0.0, None
        self.daten = plan.lade(strecke) if strecke and os.path.exists(strecke) else None
        self.schreiber, self.voll_seit, self.suche_seit, self.naechstes_protokoll = None, None, None, 0.0      # schreiber: aufnahme.Flugschreiber
        self.v, self.naechstes_parken, self.gesichert = None, 0.0, 0.0
        self.aussehen = plan.Aussehen(os.path.join(os.path.dirname(gemerkt), 'bahn-aussehen.npz') if gemerkt else None)
        self.gemerkt, self.lagen, self.sucher, self.naechste_suche = gemerkt, plan.lade_kamera(gemerkt) if gemerkt else [], None, 0.0
        self.leute, self.naechster_vergleich = schiene.Leute(), 0.0
        self.schienen = schiene.Schienen()                               # sieht Autos daran, dass sie die Stromschienen verdecken
        self.gas_frage = None                                           # (Platz, wo die Autos ohne Namen standen, als er Gas bekam)
        self.fuehrung, self.leute_m = None, 0.0                         # netzauge.Fuehrung: Das Netz allein sagt, wo die Autos sind; so viele Meter Fahrspur verdecken Menschen dann
        self.klein, self.probe_t, self.vergleich = None, None, plan.Aussehen()                           # letztes Bild in halber Größe; zuletzt verglichenes Bild
        self.pause, self.zuvor = False, None                            # das iPhone hat die Kamera angehalten; letztes Bild, stark verkleinert
        self.verrutscht = None                                          # (Zeit, {Platz: …}): Die Kamera wurde verschoben, so standen die Autos davor
        self.versuche, self.vermisst = 0, False                         # so oft schon nach der Strecke gesucht; Aufnahme davon ist gespeichert
        self._neu()

    def _neu(self):
        self.bild_geprueft = False
        self.naechster_vergleich = 0.0
        alt, farben = self.v, self.v.farben if self.v else {}                        # die Autos bleiben dieselben, auch wenn die Kamera neu anfängt
        self.v, self.h, self.bezug = Verfolger(), Hintergrund(), None    # bezug: Kanten beim Lernen der Strecke
        self.v.farben = farben
        self.v.h = self.h
        if alt:
            self.v.dabei, self.v.fest = alt.dabei, alt.fest
        self.wackelt, self.zuletzt_fest, self.naechster_blick, self.verrutscht = 0, None, 0.0, None      # so oft stand die Kamera zuletzt anders; (Zeit, wo die Autos waren), als sie noch richtig stand
        self.naechste_suche, self.genau = 0.0, None                     # genau: wann die Lage zuletzt auf den Pixel gestimmt hat

    def _stelle_nach(self, t, gross, v, lage):
        """Läuft alle 8 s nebenher: Beim Einsetzen der Autos verschiebt sich die Bahn leicht um ein paar Millimeter."""
        neu, weit = plan.stelle_nach(self.daten, gross, lage)
        with self.sperre:
            if v is not self.v or v.strecke is not lage:
                return
            if neu:
                v.strecke, self.bezug, self.genau = neu, None, t
            elif 0 < weit <= .3:
                self.genau = t
        if neu:
            self.lagen = [neu.p]
            if self.gemerkt:
                try:
                    plan.merke_kamera(self.gemerkt, neu.p)
                except OSError:
                    pass

    def _suche_plan(self, gross, v):
        """Läuft nebenher. Wer in der Zwischenzeit neu angefangen hat (v ersetzt), bekommt das Ergebnis nicht mehr."""
        n, beginn = self.versuche + 1, time.monotonic()
        self.versuche = n
        if self.lagen:                                                  # meist steht die Kamera noch wie beim letzten Mal; im ersten Bild stimmt nur die Belichtung nicht
            n -= 30 if self.verrutscht else SCHNELL                     # angestoßen oder verdeckt: Sie steht fast noch wie eben, gleich ist die Sicht wieder frei
        # danach überall suchen, abwechselnd für Lampen- und Tageslicht, erst kurz, dann gründlicher
        e = plan.suche(self.daten, gross, self.lagen, frist=0 if n <= 0 else 6 if self.verrutscht else min(24, 6 * ((n + 1) // 2)), tag=n % 2 == 0)
        if not e:
            print('%s  Strecke nicht gefunden: Versuch %d, %.1f s, %s' % (time.strftime('%H:%M:%S'), self.versuche, time.monotonic() - beginn, plan.zuletzt), flush=True)
            if n <= 0:
                self.naechste_suche = self.letztes[0] + .4 if self.verrutscht and self.letztes else 0.0
        if e:
            self.versuche = 0
            with self.sperre:
                if v is self.v:
                    v.strecke, v.spuren, self.bezug = plan.Lage(self.daten, e[0]), {}, None
                    self._setze_zurueck(v)
            self.lagen = [e[0]]
            if self.gemerkt:
                try:
                    plan.merke_kamera(self.gemerkt, e[0])
                except OSError:
                    pass

    def _setze(self, zustand, text=''):
        if (zustand, text) != (self.zustand, self.text):
            self.zustand, self.text = zustand, text
            self.geaendert()

    def _ffmpeg(self):
        name = waehle_kamera(kameras(), self.wunsch)
        if not name:
            raise OSError('Keine Kamera „%s“ gefunden. Ist das iPhone gesperrt und in der Nähe?' % self.wunsch)
        return subprocess.Popen(kommando(name), stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, bufsize=0)

    def schalte(self, an):
        self.an = bool(an)

    def run(self):
        draht.vorrang()
        while not self.schluss.wait(.2):
            if not self.an:
                self._setze('aus')
                continue
            self._setze('sucht')
            with self.sperre:
                self._neu()
            try:
                self._sieh()
            except (OSError, subprocess.SubprocessError) as e:
                self._setze('fehler', str(e))
                self.schluss.wait(4)
        self._setze('aus')

    def _sieh(self):
        p = self.starte()
        zuletzt, fertig = [time.monotonic(), STUMM_ANFANG], threading.Event()

        def wache():                                                    # keine Bilder mehr (iPhone weg) oder ausgeschaltet: nicht ewig warten
            while not fertig.wait(.2):
                if not self.an or self.schluss.is_set() or time.monotonic() - zuletzt[0] > zuletzt[1]:
                    p.kill()
                    return
        threading.Thread(target=wache, daemon=True).start()
        da, neu, ende = threading.Condition(), [], []

        def lies():
            """Holt jedes Bild sofort ab und behält nur das neueste. Braucht die Auswertung länger als die Kamera für ein Bild, stauen sich sonst Bilder in ffmpeg: Am 28.12.2026
            sah die KI die Bahn deshalb fast eine Sekunde zu spät, und jedes Auto rollte über seinen Startplatz hinaus."""
            draht.vorrang()
            try:
                while not fertig.is_set():
                    d = bytearray()
                    while len(d) < 12 * B * H:
                        s = p.stdout.read(12 * B * H - len(d))
                        if not s:
                            return
                        d += s
                    zuletzt[:] = time.monotonic(), STUMM
                    with da:
                        neu[:] = [(self.uhr() - LATENZ, d)]
                        da.notify()
            except (OSError, ValueError):                               # ffmpeg ist weg
                pass
            finally:
                with da:
                    ende.append(True)
                    da.notify()
        threading.Thread(target=lies, daemon=True).start()
        try:
            while self.an and not self.schluss.is_set():
                with da:
                    da.wait_for(lambda: neu or ende, .5)
                    bild, neu[:] = neu[:], []
                if bild:
                    self.nimm(bild[0][0], np.frombuffer(bild[0][1], np.uint8).reshape(2 * H, 2 * B, 3))
                elif ende:
                    if not self.an or self.schluss.is_set():
                        return
                    fehler = p.stderr.read().decode(errors='replace').strip().splitlines() if p.stderr else []
                    raise OSError(fehler[-1] if fehler else 'Die Kamera liefert keine Bilder. Darf dieses Terminal die Kamera benutzen?')
        finally:
            fertig.set()
            p.kill()
            p.wait()

    def nimm(self, t, bild):
        """Ein Bild, aufgenommen zur Zeit t: 960 × 720, verfolgt wird in halber Größe."""
        gross, bild = bild, cv2.resize(bild, (B, H), interpolation=cv2.INTER_AREA)
        if self._pausenbild(bild):                                      # keine neuen Bilder: Nach einer halben Sekunde gibt niemand mehr Gas
            self.pause = True
            self._setze('fehler', 'Das iPhone hat die Kamera angehalten. Tippe dort auf „Fortsetzen“, oder sperre es')
            return
        if self.pause:                                                  # geht weiter: Vielleicht liegt es jetzt anders, und wer fuhr, ist woanders
            self.pause = False
            with self.sperre:
                if self.v.am_schlitz and self.v.strecke is not None:
                    self._verliere_lage(t)
        if self.daten and self.v.strecke is None and t >= self.naechste_suche and not (self.sucher and self.sucher.is_alive()):
            self.naechste_suche = t + 6
            self.sucher = threading.Thread(target=self._suche_plan, args=(gross, self.v), daemon=True)
            self.sucher.start()
        elif self.daten and self.v.strecke is not None and self.v.strecke.laenge and t >= self.naechste_suche and not (self.sucher and self.sucher.is_alive()):
            self.naechste_suche = t + 8
            self.sucher = threading.Thread(target=self._stelle_nach, args=(t, gross, self.v, self.v.strecke), daemon=True)
            self.sucher.start()
        if self.v.am_schlitz and self.v.strecke is not None and t >= self.naechster_blick and not (self.rechner and self.rechner.is_alive()):
            self.naechster_blick = t + .35
            self.rechner = threading.Thread(target=self._steht_noch, args=(t, bild, self.v.strecke), daemon=True)
            self.rechner.start()
        if self.fuehrung and hasattr(self.v.strecke, 'schlitze') and self.v.strecke.laenge:
            return self._nimm_mit_netz(t, gross, bild, self.v)
        probe = None
        if t >= self.h.naechste and not self.v.am_schlitz:              # die Verfolgung am Schlitz braucht keinen Hintergrund
            with self.sperre:
                autos = self.v.bekannte(t)
            probe = self.h.ohne_autos(bild, autos)
        if probe is not None and self.h.nimm(t, probe):
            if self.h.oben is None:
                self.h.rechne()
            elif not (self.rechner and self.rechner.is_alive()):
                self.rechner = threading.Thread(target=self._erneuere, args=(self.h,), daemon=True)
                self.rechner.start()
        self.zaehler = getattr(self, 'zaehler', 0) + 1
        flecken = self.h.flecken(bild) if not self.v.am_schlitz or self.zaehler % 8 == 0 or not self.letztes else self.letztes[2]
        lage = self.v.strecke
        am_schlitz = lage is not None and hasattr(lage, 'schlitze') and self.schienen.sieh(lage, self.aussehen, bild, self.leute.nimm(bild, lage))
        if am_schlitz and t >= self.naechster_vergleich:
            self.naechster_vergleich = t + 3
            if self._waehle_bild(t, lage, bild):
                # Bereits das erste Bild mit dem passenden Profil auswerten.
                self.schienen.sieh(lage, self.aussehen, bild)
        if self.schreiber:
            self._protokolliere(t, bild, flecken)
        self.klein = (t, bild)
        with self.sperre:
            self.letztes, self.takt = (t, gross, flecken), self.takt + .05 * ((t - self.letztes[0] if self.letztes else .03) - self.takt)
            self.v.schienen, self.v.am_schlitz = self.schienen, am_schlitz and self.v.strecke is lage
            if self.v.am_schlitz:                                       # auch mit Leuten im Bild: Was sie verdecken, weiß die Verfolgung am Schlitz selbst
                self.v.bild(t, flecken)
                v = self.v
                alle = bool(v.fest and v.dabei and all(nr in v.spuren and v.spuren[nr].bewiesen and t - v.spuren[nr].gesehen < .3 for nr in v.dabei))
                leer = self.schienen.sicher_leer(t, [*v.spuren.items(), *((None, a) for a in v.namenlos)], alle)
                if leer.any() and not self.wackelt:                     # steht die Kamera gerade anders, passt das Bild nicht dorthin
                    self.aussehen.ersetze(lage, bild, leer)
            elif self.verrutscht:                                       # erst die Strecke wiederfinden
                pass
            elif sum(f[2] for f in flecken) >= .15 * B * H:
                for a in self.v.spuren.values():
                    a.bewiesen = False
            else:                                                       # sonst Hand, Mensch oder verrückte Kamera: nichts daraus schließen
                self.v.bild(t, flecken)
            sieht = self.v.strecke is not None
            lage = self.v.strecke if sieht and self.v.strecke.laenge and t >= self.naechstes_parken else None
        if lage and sum(f[2] for f in flecken) < .15 * B * H:
            self.naechstes_parken = t + .3
            self._schau_nach_stehenden(t, lage, bild)
        self._setze('sieht' if sieht else 'lernt')

    def _nimm_mit_netz(self, t, gross, bild, v):
        """Das Netz führt (netzauge.Fuehrung): ohne Bild der leeren Bahn, ohne Antippen, ohne Autos ohne Namen"""
        lage, self.leute.RUHIG = v.strecke, 720
        maske = self.leute.nimm(bild, lage)
        self.leute_m = sum(float((maske[k[:, 1], k[:, 0]] > 0).mean()) * lage.laenge for k in (np.clip((lage.schlitze[g] / 4).astype(int), 0, (119, 89)) for g in (0, 1))) if maske is not None else 0.0
        if self.schreiber:
            self._protokolliere(t, bild, [])
        with self.sperre:
            if v is not self.v or v.strecke is not lage:
                return
            v.am_schlitz = True                                         # Namen kommen weder aus Farben noch aus der Zähllinie
            if not self.wackelt:
                self.fuehrung.nimm(t, bild, gross, lage, v, maske)
            self.klein = (t, bild)
            self.letztes, self.takt = (t, gross, []), self.takt + .05 * ((t - self.letztes[0] if self.letztes else .03) - self.takt)
        self._setze('sieht')

    def _protokolliere(self, t, bild, flecken):
        """Flugschreiber füttern und bemerken, wenn mit dem Sehen etwas nicht stimmt"""
        s, strecke = self.schreiber, self.v.strecke
        if strecke and strecke.laenge:
            s.kopf = {'kamera': {'p': [float(x) for x in strecke.p]}, 'farben': self.farben(), 'dabei': sorted(self.v.dabei) if self.v.fest and self.v.dabei else None}
            self.suche_seit = None
            if t >= self.naechstes_protokoll:
                self.naechstes_protokoll = t + .1
                s.ereignis(t, 'autos', [[nr, round(a.s, 4), round(a.quer, 3), round(a.vs * strecke.laenge, 2), round(t - a.t, 2)] for nr, a in list(self.v.spuren.items())])
        s.bild(t, bild)
        if not s.kopf:
            return
        gross = sum(f[2] for f in flecken) > .15 * B * H
        self.voll_seit = (self.voll_seit or t) if gross else None
        self.suche_seit = None if strecke else self.suche_seit or t
        if not self.suche_seit:
            self.vermisst = False
        if self.voll_seit and t - self.voll_seit > 1.5:
            s.merke(t, 'mensch im bild')
        elif self.suche_seit and t - self.suche_seit > 6 and not self.vermisst:     # einmal je Suche: Am 26.12.2026 waren es über Mittag 100 gleiche
            self.vermisst = s.merke(t, 'strecke nicht gefunden')
        if self.v.berichtigt and t - self.v.berichtigt[0] < .2:
            s.merke(t, 'name berichtigt', 'Grund: ' + self.v.berichtigt[1])

    def merke(self, anlass, hinweis='', von_hand=False):
        """Aufnahme der letzten Minute speichern lassen. False, wenn keine läuft oder gerade erst eine gespeichert wurde."""
        return bool(self.schreiber and self.letztes and self.an and self.schreiber.kopf and self.schreiber.merke(self.letztes[0], anlass, hinweis, von_hand))

    def gas(self, jetzt, stufen, lage=None):
        """stufen: {Platz: Gasstufe}, die der Mac gerade sendet: ein Beweis, welches Auto welches ist. lage: fürs Protokoll"""
        with self.sperre:
            alt = self.v.gas
            self.v.gas = {nr: None if stufe else alt.get(nr) if nr in alt and alt[nr] is not None else jetzt for nr, stufe in stufen.items()}
        if self.schreiber and lage:
            self.schreiber.ereignis(jetzt, 'ki', lage)

    def funk(self, jetzt, bericht):
        """Was der Funk-Pi zweimal je Sekunde meldet, fürs Protokoll"""
        if self.schreiber:
            self.schreiber.ereignis(jetzt, 'funk', bericht)

    def in_der_box(self, nr, jetzt):
        with self.sperre:
            self.v.in_der_box(nr, jetzt)
        if self.schreiber:
            self.schreiber.ereignis(jetzt, 'box', nr)

    def _schau_nach_stehenden(self, t, lage, bild):
        """Dreimal je Sekunde: stehende Autos finden und merken, wie die Bahn leer aussieht, wo gerade eins gefahren ist."""
        autos = sorted(self.aussehen.autos(lage, bild), key=lambda a: -(self.aussehen.wert_bei(a[0], (.05, -.05, .15)[a[1]]) or 0))     # das Klarste zuerst
        with self.sperre:
            if self.v.strecke is not lage:
                return
            if self.v.am_schlitz:
                self.v.sieht_aus_wie(t, autos, [self.aussehen.wert_bei(a[0], (.05, -.05, .15)[a[1]]) for a in autos])
            geister = [a for a in [*self.v.spuren.values(), *self.v.namenlos] if t - a.t < 1.5 and a.vs * lage.laenge < .15 and self._ist_geist(a)] if not self.v.am_schlitz else []
            if geister:
                self.v.vergiss(geister)
                self.h.heile(bild, [(a.x, a.y, 5 + 1.8 * lage.autoflaeche(a.s) ** .5) for a in geister])
            geister = self.v.glaubwuerdiger(t) if not self.v.am_schlitz else []
            if geister:
                self.h.heile(bild, [(a.x, a.y, 5 + 1.8 * lage.autoflaeche(a.s) ** .5) for a in geister])
            if not self.v.am_schlitz:
                self.v.parke(t, autos, [self.aussehen.wert_bei(a[0], (.05, -.05, .15)[a[1]]) for a in autos])
            N = int(lage.laenge / plan.Aussehen.TAKT)
            frei = np.zeros((3, N), bool)
            sicher = np.zeros((3, N), bool)                             # hier ist die Bahn leer, auch wenn sie bei neuem Licht ganz anders aussieht
            alle_da = self.v.fest and not self.v.fehlen(t)
            for z, s, quer, a in self.v.passiert:                       # hier fuhr gerade eins durch, und es ist schon weiter: sicher leer
                if .3 < t - z < 6 and t - a.t < .3 and ((a.s - s) % 1) * lage.laenge > .45:
                    hier = np.s_[2 if quer > .1 else 0 if quer > 0 else 1, (int(s * N) + np.arange(-3, 4)) % N]
                    frei[hier] = True
                    if alle_da and all(t - b.t < .3 for b in self.v.spuren.values()):
                        sicher[hier] = True
            zuviel = self.v.zuviel(t) if alle_da else []
            klar = min((a.sah for a in self.v.spuren.values()), default=0.0)
            for a in zuviel:                                            # alle Autos sind anderswo: So sieht hier also die leere Bahn aus
                if t - a.ab > 3 and a.vs * lage.laenge < .1:
                    hier = np.s_[2 if a.quer > .1 else 0 if a.quer > 0 else 1, (int(a.s * N) + np.arange(-5, 6)) % N]
                    frei[hier] = True
                    if self.v.am_schlitz or klar > 3 and a.sah < .85 * klar:                 # alle Autos sind viel deutlicher zu sehen als das hier
                        sicher[hier] = True
            for a in [*self.v.spuren.values(), *(a for a in self.v.namenlos if not any(a is g for g in zuviel))]:
                if t - a.t < 3:
                    frei[:, (int(a.s * N) + np.arange(-22, 40)) % N] = False           # davor liegt sein Licht auf der Bahn
        if self.v.am_schlitz:                                           # wo sie nicht stimmt, sorgt Schienen.sicher_leer dafür; hier kommt nur dazu, was noch ganz fehlt
            frei &= np.isnan(self.aussehen.leer[:, :, 0, 0])
        if frei.any() and (not self.daten or self.genau is not None and t - self.genau < 20):       # mit schiefer Lage lernte sie Unsinn
            self.aussehen.lerne(lage, bild, frei, sicher & frei)
            if t - self.gesichert > 60:
                self.gesichert = t
                threading.Thread(target=self.aussehen.sichere, daemon=True).start()

    def _ist_geist(self, a):
        """Hier stand ein Auto, aber inzwischen sieht es an der Stelle nach leerer Bahn aus: Es ist weggefahren, nur der Fleck blieb übrig."""
        w = self.aussehen.wert_bei(a.s, a.quer)
        if w is None:
            return False
        a.sah = max(a.sah, w)
        weg = w < .5 or w < 1.3 and w < .35 * a.sah
        a.leer = a.leer + 1 if weg else 0
        return weg and (not a.wartet or a.leer > 6)                     # wartet es, muss es schon zwei Sekunden lang leer aussehen: Dann hat es jemand weggenommen

    def _steht_noch(self, t, bild, lage):
        """Alle 0,35 s nebenher: Steht die Kamera noch wie beim Anlegen des Plans? In 55 echten Aufnahmen wich sie nie mehr als 0,5 Pixel ab, solange sie
        niemand berührt hat; nach dem Unfall vom 27.12.2026 waren es 11, und alle Autos standen auf der Karte daneben."""
        jetzt = kanten(bild)
        with self.sperre:
            if self.v.strecke is not lage:
                return
            bezug = self.bezug
            if bezug is None:
                self.bezug, self.wackelt = jetzt, 0
                return
        x, y, guete = versatz(bezug, jetzt)
        weit = float(np.hypot(x, y))
        with self.sperre:
            v = self.v
            if v.strecke is not lage or self.bezug is not bezug:
                return
            if weit <= 2 and guete >= .12:
                self.wackelt = 0
                self.zuletzt_fest = t, {nr: (a, a.gleis, a.ms, a.gesehen, a.vs_gemessen) for nr, a in v.spuren.items() if getattr(a, 'gleis', None) is not None}
                return
            self.wackelt += 1
            if self.wackelt < 2:                                        # einmal kann ein Arm vor der Linse sein
                return
            if self.schreiber:
                self.schreiber.merke(self.letztes[0], 'kamera verrutscht', '%.1f Pixel, Güte %.2f' % (weit, guete))
            self._verliere_lage(t)

    def _verliere_lage(self, t):
        v = self.v
        self.bild_geprueft = False
        self.naechster_vergleich = 0.0
        self.verrutscht, self.wackelt, self.lagen = self.zuletzt_fest or (t, {}), 0, [v.strecke.p]
        v.strecke, v.spuren, v.namenlos, v.kandidaten = None, {}, [], []      # der Plan ist meist in 0,1 s wieder angelegt; bis dahin sieht das Auge nichts, und niemand gibt Gas
        self.bezug, self.naechste_suche, self.genau, self.versuche = None, 0.0, None, 0

    def _waehle_bild(self, t, lage, bild):
        """Tag oder Nacht? Mit dem Nachtbild sahen am 27.12.2026 mittags 14 leere Stellen aus wie Autos. Passt das andere Bild der leeren Bahn viel
        besser, gilt ab jetzt das. Nur solange alles steht."""
        v, verdeckt = self.v, lambda s: int((s.e > .6).sum())
        jetzt = verdeckt(self.schienen)
        # Bei neuer Kameralage einmal auch kleine Abweichungen prüfen. Schon bei
        # 60 statt 38 Stellen verdrängte ein falscher Treffer ein echtes Auto.
        if not self.gemerkt or (jetzt < 90 and (self.bild_geprueft or v.spuren)) or self.schienen.leute_da or v.tippt:
            return False
        if any(x is None or t - x < 3 for x in v.gas.values()) or any(getattr(a, 'vs_gemessen', 0) > .1 for a in v.spuren.values()):
            return False
        self.bild_geprueft = True
        beste = jetzt, None
        for name in BILDER:
            datei = os.path.join(os.path.dirname(self.gemerkt), name)
            if datei == self.aussehen.datei or not os.path.exists(datei):
                continue
            a, s = plan.Aussehen(datei), schiene.Schienen()
            if s.sieh(lage, a, bild) and verdeckt(s) < beste[0]:
                beste = verdeckt(s), a
        if beste[1] is not None and beste[0] < .7 * jetzt:
            with self.sperre:
                self.aussehen = beste[1]
                v.spuren, v.namenlos, v.kandidaten, v.verloren = {}, [], [], {}      # was sie bis eben sah, waren vor allem Fehler im Bild
            return True
        return False

    def _pausenbild(self, bild):
        """Hält das iPhone die Kamera an (Anruf, jemand nimmt es in die Hand), schickt es weiter Bilder: immer dasselbe, ganz unscharf. Gemessen am
        27.12.2026: Schärfe 7, in allen Aufnahmen mindestens 129."""
        klein, zuvor = bild[::6, ::6], self.zuvor
        self.zuvor = klein.copy()
        if zuvor is None or not np.array_equal(zuvor, klein):
            return False
        return cv2.minMaxLoc(cv2.convertScaleAbs(cv2.Laplacian(cv2.cvtColor(bild, cv2.COLOR_BGR2GRAY), cv2.CV_16S)))[1] < 80

    def _setze_zurueck(self, v):
        """Die Strecke ist wieder da: Was stand, steht noch dort und behält seinen Namen. Was fuhr, muss erst wieder erkannt werden."""
        (seit, orte), self.verrutscht = self.verrutscht or (0, {}), None
        t = self.letztes[0] if self.letztes else 0
        if t - seit > 60:                                               # so lange war niemand mehr sicher zu sehen
            return
        for nr, (a, gleis, s, gesehen, vs) in orte.items():
            if abs(vs) > .1 or seit - gesehen > 1 or not a.bewiesen:
                v.verloren[nr] = s, gesehen, gleis, a.bewiesen
                continue
            i = int(s * len(v.strecke.s)) % len(v.strecke.s)
            n = v.spuren[nr] = schiene.ruest_aus(Spur(t, *(float(x) for x in v.strecke.schlitze[gleis, i]), s), gleis, t)
            n.quer, n.spur, n.gross, n.echt, n.sah, n.frei, n.ab = float(v.strecke.spuren[gleis, i]), (1, -1, 1)[gleis], 1.0, 1.0, 3.0, True, a.ab
            n.bewiesen, n.getippt, n.bestaetigt, n.sieht_aus, n.farbe = a.bewiesen, a.getippt, a.bestaetigt, a.sieht_aus, a.farbe

    def _erneuere(self, h):
        """Neuer Hintergrund alle 0,7 s; dabei prüfen, ob die Kamera noch so steht wie beim Lernen."""
        h.rechne()
        jetzt = kanten(h.bild)
        with self.sperre:
            if h is not self.h or self.v.strecke is None:
                return
            if self.bezug is None:
                self.bezug = jetzt
                return
            x, y, guete = versatz(self.bezug, jetzt)
            if self.schreiber and np.hypot(x, y) > 2:
                self.schreiber.merke(self.letztes[0], 'kamera verrutscht', '%.1f Pixel, Güte %.2f' % (np.hypot(x, y), guete))
            if guete < .12 or (np.hypot(x, y) > 5 and guete < .6):
                self._neu()                                             # steht ganz anders: neu lernen
            elif np.hypot(x, y) > (5 if self.v.strecke.laenge is None else 2):
                if self.v.strecke.laenge is not None:
                    self._neu()                                         # der Plan ist in 0,1 s wieder angelegt
                    return
                self.v.strecke.xy += (x, y)                             # gelernte Linie nur etwas verschoben
                self.v.spuren.clear()
                self.bezug = jetzt

    def linie(self, nr, t):
        if self.schreiber:
            self.schreiber.ereignis(t, 'linie', nr)
        if self.zustand in ('lernt', 'sieht'):
            with self.sperre:
                if self.fuehrung and self.v.am_schlitz:
                    if not self.fuehrung.linie(nr, t) and self.schreiber:
                        self.schreiber.merke(t, 'netz widerspricht der zähllinie', 'Auto %d' % nr)
                    return
                self.v.linie(nr, t)

    def blick(self, nr, jetzt):
        """Blick auf Auto nr, auf jetzt hochgerechnet; None, wenn das Auge es nicht kennt."""
        with self.sperre:
            a = self.v.spuren.get(nr) if self.an and self.v.strecke is not None else None
            if a is None or not self.letztes or jetzt - self.letztes[0] > .5 or jetzt - a.t > VERSCHOLLEN:
                return None
            alter = jetzt - a.t
            lage = self.v.strecke if self.v.strecke.laenge else None
            gesehen = a.gesehen if self.v.netz and a.t - a.gesehen > .06 else a.t      # nur vermutet, etwa unter der Brücke: Das ist keine Messung. Hellblau hielt sich sonst für zu langsam, gab immer mehr Gas und flog ab (Simulation 28.12.2026, Rennen 111)
            return Blick((a.s + a.vs * min(alter, 1.0)) % 1, alter < .3 and a.steht(), alter > .3, a.vs, a.quer,
                         a.daneben is not None and a.t - a.daneben > .3, lage, a.s, gesehen, self.v.vorn(nr, jetzt) if lage else None, self.v.andere(nr, jetzt) if lage else ())

    def farbe(self, nr, neu=None):
        """Farbe des Autos, wie an der Zähllinie bestätigt, oder None. neu: vom letzten Mal, gilt nur, solange nichts Besseres bekannt ist."""
        with self.sperre:
            if neu is not None and nr not in self.v.farben and np.shape(neu) == (3,):
                self.v.farben[nr] = np.array(neu, float)
            f = self.v.farben.get(nr)
            return None if f is None else [round(float(x), 1) for x in f]

    def sieht(self, jetzt):
        """Kommen frische Bilder, und ist die Strecke darin erkannt?"""
        with self.sperre:
            return bool(self.an and self.v.strecke is not None and self.v.strecke.laenge and self.letztes and jetzt - self.letztes[0] < .5 and self.takt < ZU_LANGSAM)

    def setze_autos(self, nrn, fest):
        """nrn: Plätze der Autos, die auf der Bahn sind. fest: so festgelegt, weitere gibt es nicht."""
        with self.sperre:
            self.v.dabei, self.v.fest = frozenset(nrn), bool(fest)

    def setze_absicht(self, box, taste, jetzt):
        """box: Plätze, die der Mac gerade in die Boxengasse fährt oder dort hat; taste: die gerade die Weichentaste drücken"""
        self.v.zur_box = frozenset(box)
        for nr in list(self.v.gas):
            self.v.tasten.setdefault(nr, collections.deque(maxlen=40)).append((jetzt, nr in taste))

    def setze_modell(self, tempo, vom_gas=None):
        """{Platz: m/s}: So schnell müssten die Autos nach dem Gas der KI gerade sein. Hilft, solange eins nicht zu sehen ist."""
        self.v.modell, self.v.vom_gas = tempo, vom_gas or {}

    def zweifle(self, nr, jetzt):
        with self.sperre:
            return bool(self.v.strecke and self.v.strecke.laenge) and self.v.zweifle(nr, jetzt)

    def im_pulk(self, nr, jetzt, blick):
        """Auto nr hat gerade keinen Namen. Ist dort, wo es nach seinem letzten Blick sein müsste, ein großer Fleck aus mehreren Autos oder
        ein Auto ohne Namen? Dann ist es wohl darin und nicht abgeflogen."""
        with self.sperre:
            v, dt = self.v, jetzt - blick.bild_t if blick.bild_t is not None else 9.0
            if not v.strecke or not v.strecke.laenge or not 0 <= dt < 5:
                return False
            L = v.strecke.laenge
            nah = lambda a: jetzt - a.t < .3 and -.3 < ((a.s - blick.s + .5) % 1 - .5) * L < (max(.5, blick.tempo * L) + .6) * dt + .5
            return any(nah(a) and a.gross > 1.5 for a in v.spuren.values()) or any(nah(a) and a.gross > .5 for a in v.namenlos)

    def farben(self):
        """{Platz: gemessene Farbe} aller Autos, die an der Zähllinie bestätigt wurden"""
        with self.sperre:
            return {nr: [round(float(x), 1) for x in f] for nr, f in self.v.farben.items()}

    # ---- Autos einzeln antippen: Idee des Nutzers vom 26.12.2026. Verglichen werden zwei Bilder, auf denen alles steht. ----

    def still(self):
        """Wie die Bahn jetzt aussieht, zum Vergleichen nach dem Antippen"""
        lage, klein = self.v.strecke, self.klein
        if lage is None or not lage.laenge or klein is None:
            return None
        if self.v.am_schlitz:
            with self.sperre:
                return {'t': self.letztes[0], 'lage': lage, 'autos': {id(a): (a, a.ms) for a in [*self.v.spuren.values(), *self.v.namenlos]}}
        return {'t': klein[0], 'lage': lage, 'streifen': self.vergleich.streifen(lage, klein[1]), 'bild': klein[1]}

    def _unterschied(self, vorher):
        """[Spur, Ort]: so sehr hat sich die Bahn dort verändert, über 10 cm gemittelt. None: noch kein neues Bild."""
        klein, a = self.klein, self.vergleich
        if klein is None or klein[0] <= vorher['t']:
            return None
        d = a.streifen(vorher['lage'], klein[1]) - vorher['streifen']
        d = np.linalg.norm(d - np.median(d, axis=(0, 1, 2)), axis=3).mean(2)
        d = sum(np.roll(d, j, 1) for j in range(-2, 3)) / 5
        return np.where(a.unten, 0, d)

    def bewegt(self, vorher):
        """Fährt gerade etwas los?"""
        if 'autos' in vorher:
            return bool(self._bewegte(vorher))
        if self.klein is None or self.klein[0] == self.probe_t:
            return False
        self.probe_t = self.klein[0]
        d = self._unterschied(vorher)
        return d is not None and bool(((d > ANDERS).sum(1) >= 3).any())

    def _bewegte(self, vorher):
        """[(Auto, Ort vorher)], die sich seitdem bewegt haben oder erst jetzt aufgetaucht sind, etwa unter der Brücke hervor"""
        with self.sperre:
            if not self.v.am_schlitz:
                return []
            alle, weit = [*self.v.spuren.values(), *self.v.namenlos], self.schienen.weit
            erg = [(a, von) for a, von in vorher['autos'].values() if any(a is b for b in alle) and a.gesehen > vorher['t'] and weit(von, a.ms) > .045]
            steht = [a for a, von in vorher['autos'].values() if any(a is b for b in alle) and weit(von, a.ms) <= .045]
            teil = lambda a: any(b.gleis == a.gleis and abs(weit(b.ms, a.ms)) < .26 for b in steht)      # Bug oder Heck eines stehenden: Weiß verdeckt in der Kurve 30 cm (27.12.2026)
            return erg + [(a, a.weg[0][3]) for a in alle if id(a) not in vorher['autos'] and not teil(a) and weit(a.geburt, a.ms) > (.045 if a.ab > vorher['t'] + .1 else .12)]      # zum Losfahren gehört auch eins, das gerade erst auftauchte

    def jemand_davor(self):
        """Verdeckt gerade jemand ein Stück der Bahn?"""
        return self.leute_m > 0 if self.fuehrung else bool(self.v.am_schlitz and self.schienen.bereit and self.schienen.leute_da)

    def verdeckte_meter(self):
        """So viele Meter Fahrspur verdeckt gerade jemand. Beide Spuren zusammen haben fast 18 m."""
        return self.leute_m if self.fuehrung else self.schienen.verdeckt_m if self.jemand_davor() else 0.0

    def was_fuhr(self, vorher, bekannt=None):
        """Welches Auto steht jetzt woanders? {'alt', 'neu': Orte, 'spur', 'farbe'} oder None. Sein Lichtkegel wandert mit, liegt aber immer vor ihm:
        Es zählt die hinterste Stelle, an der sich etwas verändert hat. bekannt: {Platz: schon erkannt}. Steht so eins noch genau da, war es das nicht
        (26.12.2026: Rot schob Weiß an und stand dann, wo vorher Weiß war; beide bekamen denselben Ort)."""
        if 'autos' in vorher:                                           # Schiebt es ein anderes an, ist es das hintere
            k = self._bewegte(vorher)
            k = [(a, von) for a, von in k if not any(b is not a and b.gleis == a.gleis and 0 < self.schienen.weit(b.ms, a.ms) < .22 for b, _ in k)]
            if len(k) != 1:
                return None
            a, von = k[0]
            return {'alt': von, 'neu': a.ms, 'spur': a.gleis, 'farbe': a.sieht_aus, 'auto': a}
        d = self._unterschied(vorher)
        if d is None:
            return None
        lage, N = vorher['lage'], d.shape[1]
        L, weit, stellen = lage.laenge, int(1.3 / plan.Aussehen.TAKT), []
        for spur in range(3):
            an = d[spur] > ANDERS
            for i in np.flatnonzero(an & ~np.roll(an, 1)):
                if an[(i + np.arange(3)) % N].all() and not any(an[(i - j) % N] for j in range(1, weit)):
                    stellen.append((float(d[spur, (i + np.arange(12)) % N].sum()), int(i), spur))
        if not stellen:
            return None
        hinten = min(stellen, key=lambda x: sum((x[1] - y[1]) % N < weit for y in stellen))[1]       # hinter dieser Stelle hat sich nichts verändert
        _, i, spur = max((x for x in stellen if (x[1] - hinten) % N < .15 / plan.Aussehen.TAKT), key=lambda x: x[0])        # auf seiner eigenen Spur am meisten
        alt = ((i + 3) / N) % 1
        war = lambda s, p: any(o['neu'] is not None and o['spur'] == p and abs((o['neu'] - s + .5) % 1 - .5) * L < .02 for o in (bekannt or {}).values())
        autos = [(((s - i / N) % 1) * L, s, f) for s, p, f in self.aussehen.autos(lage, self.klein[1]) if p == spur and not war(s, p) and ((s - i / N) % 1) * L < 1.5 and d[spur, int(s * N) % N] > .5 * ANDERS]
        _, neu, farbe = min(autos, key=lambda a: a[0]) if autos else (0, None, None)
        return {'alt': alt, 'neu': neu, 'spur': spur, 'farbe': farbe}

    def setze_namen(self, orte, t):
        """orte: {Platz: {'neu', 'spur', 'farbe'}}, alle stehen. Was danach von einem anderen Auto angeschoben wurde, steht etwas weiter vorn."""
        lage, klein = self.v.strecke, self.klein
        if lage is None or not lage.laenge:
            return
        if self.v.am_schlitz and all('auto' in o for o in orte.values()):
            with self.sperre:
                v = self.v
                da = [*v.spuren.values(), *v.namenlos]
                neu = {nr: o['auto'] for nr, o in orte.items() if any(o['auto'] is a for a in da)}
                neu.update({nr: a for nr, a in v.spuren.items() if nr not in orte and a.bewiesen and not any(a is b for b in neu.values())})
                # Wer sich nicht gerührt hat, bleibt namenlos, auch wenn nur noch eins übrig ist: Das kann ein Fehler im Bild der leeren Bahn sein (Simulation 27.12.2026)
                for a in neu.values():
                    a.bewiesen = a.getippt = True
                    a.anders_seit = None
                v.spuren, v.namenlos = neu, [a for a in da if not any(a is b for b in neu.values())]
                self.schienen.kein_geist([(a.gleis, a.ms) for a in neu.values()])
                v.verloren, v.nur_bewegung, v.licht_neu, v.kandidaten = {}, None, False, []
                v.farben = {nr: np.asarray(a.sieht_aus) for nr, a in neu.items() if a.sieht_aus is not None}
                v.frisch, v.falsch, v.fremd, v.fremde_farbe = set(v.farben), {}, {}, {}
            return
        da, L, spuren = self.aussehen.autos(lage, klein[1]), lage.laenge, {nr: a for nr, a in self.v.spuren.items() if a.bewiesen and nr not in orte}
        vergeben = []
        for nr, o in reversed(orte.items()):                        # das zuletzt angetippte hat danach keins mehr angeschoben; jedes Auto nur einmal
            k = [(((s - o['neu'] + .5) % 1 - .5) * L, s, f) for s, p, f in da if p == o['spur'] and all(p != q or abs((s - r + .5) % 1 - .5) * L > .08 for r, q in vergeben)]
            k = min((x for x in k if -.05 < x[0] < .4), key=lambda x: abs(x[0]), default=(0, o['neu'], o['farbe']))
            vergeben.append((k[1], o['spur']))
            i = int(k[1] * len(lage.s)) % len(lage.s)
            a = spuren[nr] = Spur(klein[0], *(float(x) for x in lage.schlitze[o['spur'], i]), float(k[1]))
            a.quer, a.spur, a.gross, a.echt, a.sah, a.frei, a.bewiesen, a.farbe, a.sieht_aus = float(lage.spuren[o['spur'], i]), (1, -1, 1)[o['spur']], 1.0, 1.0, 3.0, True, True, k[2], k[2]
            a.wartet = a.getippt = True                             # sonst rutscht der Name gleich nach vorn in seinen Lichtkegel (26.12.2026, Auto 6)
        with self.sperre:
            self.v.gas = {**self.v.gas, **{nr: t for nr in orte if self.v.gas.get(nr) is None}}
            self.v.spuren, self.v.namenlos, self.v.nur_bewegung, self.v.licht_neu, self.v.kandidaten = spuren, [], None, False, []
            self.v.farben = {nr: f for nr, f in self.v.farben.items() if nr in spuren and nr not in orte}
            self.v.frisch, self.v.falsch, self.v.fremd, self.v.fremde_farbe = set(self.v.farben), {}, {}, {}       # die anderen Farben sind von anderem Licht: beim Losfahren neu lernen
            self.h.heile(klein[1], [(*(float(x) for x in lage.schlitze[o['spur'], int(o['alt'] * len(lage.s)) % len(lage.s)]), 6 + 1.8 * lage.autoflaeche(o['alt']) ** .5) for o in orte.values()])

    def faehrt_vorbei(self, jetzt):
        with self.sperre:
            return bool(self.v.strecke is not None and self.v.strecke.laenge and self.v.faehrt_vorbei(jetzt))

    def pruefe_namen(self, jetzt):
        with self.sperre:
            return self.v.pruefe_namen(jetzt) if self.v.strecke is not None and self.v.strecke.laenge else []

    def wer_zuerst(self, nrn, jetzt):
        with self.sperre:
            return self.v.wer_zuerst(nrn, jetzt) if self.v.strecke is not None and self.v.strecke.laenge else list(nrn)

    def erkenne(self, nr, jetzt, allein=False, seit=None):
        """Nur aufrufen, wenn nr das einzige fahrende Auto ist, das das Auge noch nicht kennt."""
        with self.sperre:
            if self.fuehrung:                                           # bekommt als einziges Unbekanntes Gas: Rollt genau ein Auto ohne Namen, ist es das
                f = self.fuehrung
                if self.gas_frage is None or self.gas_frage[0] != nr:
                    self.gas_frage = nr, f.orte_fremder()
                z = f.wer_rollt(self.gas_frage[1]) if f.bahn is not None else None
                if z is not None and z.h.v > .1:
                    f.benenne(nr, z); f.gezaehlt.add(nr); self.gas_frage = None
                    return True
                return False
            if self.an and self.v.strecke is not None and self.v.strecke.laenge and self.letztes and jetzt - self.letztes[0] < .5:
                return self.v.erkenne(nr, self.letztes[0], allein, seit)

    def stand(self):
        with self.sperre:
            s = self.v.strecke
            return {'art': self.zustand, 'text': self.text, 'autos': sorted(self.v.spuren), 'plan': bool(s and s.laenge)}

    def karte(self, jetzt):
        """Für die Anzeige von oben: alle Autos, die das Auge verfolgt, und was es sonst als Auto oder Hindernis erkennt. Sehr kurzlebig."""
        with self.sperre:
            v, L = self.v, self.v.strecke.laenge if self.v.strecke else None
            erg = {'art': self.zustand, 'plan': bool(L), 'bilder': round(1 / self.takt) if self.takt > .005 and self.an else 0, 'autos': [], 'fremd': []}
            if L:
                erg['laenge'], erg['weichen'] = L, v.strecke.weichen
            if not self.an or not L or not self.letztes or jetzt - self.letztes[0] > 1:
                return erg
            ort = lambda a: {'s': round((a.s + a.vs * min(jetzt - a.t, 1.0)) % 1, 4), 'quer': round(a.quer, 3), 'v': round(a.vs * L, 2)}
            for nr, a in v.spuren.items():
                alter = jetzt - a.t
                if alter < (40 if a.steht() else 3):
                    erg['autos'].append({'nr': nr, **ort(a), 'alter': round(alter, 1), 'art': 'daneben' if a.daneben is not None and a.t - a.daneben > .3 else 'verdeckt' if alter > (2.0 if a.steht() else .3) else 'steht' if a.steht() else 'sieht'})       # ein stehendes misst sie seltener nach
            zuviel = v.zuviel(jetzt)
            erg['fremd'] = [ort(a) for a in v.namenlos if jetzt - a.t < .9 and not (v.netz and a.daneben is not None and abs(a.q or 0) > .11) and not v._egal(a, jetzt) and not any(a is g for g in zuviel) and a.gross > .5 and (a.t - a.ab > .5 or a.echt > .9)
                            and (a.gefahren * L > .3 or a.echt > .6) and (a.frei or not v._licht(a, a.t))]
            return erg

    def jpeg(self, roh=False):
        """Letztes Bild mit Strecke und erkannten Autos; roh: als PNG und ohne Einzeichnungen, so wie es die Suche bekommt."""
        with self.sperre:
            if not self.letztes:
                return None
            bild, flecken = self.letztes[1].copy(), self.letztes[2]
            if roh:
                return cv2.imencode('.png', bild)[1].tobytes()
            strecke, autos = self.v.strecke, [(nr, a.x, a.y, a.s, a.vs) for nr, a in self.v.spuren.items()]
        if strecke is not None and strecke.laenge:
            for linie, farbe in zip(strecke.schlitze, ((0, 255, 255), (255, 255, 0), (255, 0, 255))):
                cv2.polylines(bild, [np.nan_to_num(2 * linie).round().astype(np.int32)], True, farbe, 1, cv2.LINE_AA)
        elif strecke is not None:
            for i, (x, y) in enumerate(strecke.xy[::4]):
                cv2.circle(bild, (int(2 * x), int(2 * y)), 2, (0, 255, 255) if i else (255, 0, 255), -1)
        for x, y, _ in flecken:
            cv2.circle(bild, (int(2 * x), int(2 * y)), 6, (0, 0, 255), 1)
        for nr, x, y, s, vs in autos:
            cv2.circle(bild, (int(2 * x), int(2 * y)), 22, (0, 255, 0), 2)
            cv2.putText(bild, '%d  %.2f' % (nr, s), (int(2 * x) + 24, int(2 * y)), cv2.FONT_HERSHEY_SIMPLEX, .7, (0, 255, 0), 2)
        return cv2.imencode('.jpg', bild, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()

    def beende(self):
        self.schluss.set()
        if self.is_alive():
            self.join(6)
