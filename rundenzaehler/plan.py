"""Streckenplan und Kamera zur Deckung bringen: Danach ist jeder Bildpunkt ein Ort auf der Bahn in Metern.

Grundlage ist strecke.json (aus dem Softy-Plan, siehe strecke_export.js). Gesucht werden Lage und Brennweite der Kamera, bei denen die
Mittellinie des Plans auf den weißen Strichen der Bahn liegt. Das geht aus einem einzigen Bild, ohne Marken und ohne Lernrunde.
"""
import json
import os
import time

import cv2
import numpy as np

BB, BH = 960, 720               # Bild für die Suche; die Verfolgung rechnet mit halber Größe
AUTO = .018                     # Mitte des Autos über der Fahrbahn (m)
SCHRITT = np.array([.5, 1e-4, 1e-4, 1e-4, 1e-3, 1e-3, 1e-3])
GUT = .7                                 # so gut passt die strenge Maske bei Lampenlicht (.72 bis .83); darunter auch die für Tageslicht versuchen
WARM = 120
NAH_PX, NAH_DECKUNG = 4.8, .50               # das reicht, wenn die Kamera fast genau so steht wie beim letzten Mal
GRENZE_PX, GRENZE_DECKUNG = 4.0, .55     # am 25.12.2026: richtige Lagen bis 3 px und ab .73, falsche ab 5,1 px und bis .35


def striche(bild, tag=False):
    """Maske der weißen Mittelstriche: schmal, hell, farblos, ringsum dunkler Asphalt. tag: Fensterlicht spiegelt auf dem Asphalt, die Striche heben
    sich weniger ab (26.12.2026)."""
    grau, hsv = cv2.cvtColor(bild, cv2.COLOR_BGR2GRAY), cv2.cvtColor(bild, cv2.COLOR_BGR2HSV)
    # Abends macht Lampenlicht die Striche gelblich (26.12.2026: Sättigung 70 bis 110); die gelben Randstreifen haben über 150
    farblos = (hsv[:, :, 1] < 70) | (hsv[:, :, 1] < WARM) & (hsv[:, :, 0] > 4) & (hsv[:, :, 0] < 26)
    hut = cv2.morphologyEx(grau, cv2.MORPH_TOPHAT, np.ones((13, 13), np.uint8))
    dunkel = cv2.blur((grau < (130 if tag else 95)).astype(np.float32), (25, 25))
    m = ((hut > (40 if tag else 55)) & farblos & (dunkel > .55)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    gut = (st[:, 4] >= 8) & (st[:, 4] <= 260) & (np.maximum(st[:, 2], st[:, 3]) < 45)
    gut[0] = False
    return gut[lab].astype(np.uint8)


def projiziere(p, X, breite=BB):
    """p: Brennweite in Pixeln bei 960 Breite, Drehung (3), Lage (3)"""
    f = breite / BB
    K = np.array([[p[0] * f, 0, breite / 2], [0, p[0] * f, breite * BH / BB / 2], [0, 0, 1.0]])
    return cv2.projectPoints(np.ascontiguousarray(X, float).reshape(-1, 1, 3), p[1:4], p[4:7], K, None)[0].reshape(-1, 2)


def ausgleich(res, p, runden):
    """Levenberg-Marquardt mit gerechneten Differenzen"""
    lam, r = 1e-2, res(p)
    c = r @ r
    for _ in range(runden):
        J = np.stack([(res(p + e) - r) / e.max() for e in np.diag(SCHRITT)], 1)
        A = J.T @ J
        try:
            neu = p - np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), J.T @ r)
        except np.linalg.LinAlgError:
            return p, c
        rn = res(neu)
        cn = rn @ rn
        if cn < c:
            fertig = c - cn < 1e-5 * c
            p, r, c, lam = neu, rn, cn, lam / 3
            if fertig:
                break
        else:
            lam *= 4
            if lam > 1e7:
                break
    return p, c


class Deckung:
    """Wie gut liegt die Mittellinie auf den Strichen dieses Bildes?"""

    def __init__(self, daten, bild, tag=False):
        self.mitte = np.array(daten['mitte'])[::4]
        self.maske = striche(bild, tag)
        self.tiefe = cv2.distanceTransform(1 - self.maske, cv2.DIST_L2, 5)
        einzeln = cv2.blur(self.maske.astype(np.float32), (61, 61)) < .085 if tag else True    # Tannennadeln im Fensterlicht: viele helle Striche dicht an dicht
        self.strichpunkte = np.argwhere(self.maske & einzeln)[::7][:, ::-1].astype(np.float32)

    def reste(self, p, decke):
        q = projiziere(p, self.mitte)
        drin = (q[:, 0] >= 0) & (q[:, 0] < BB - 1) & (q[:, 1] >= 0) & (q[:, 1] < BH - 1)
        q = np.nan_to_num(np.clip(q, 0, (BB - 1.01, BH - 1.01)))
        i, j = q[:, 0].astype(int), q[:, 1].astype(int)
        x, y, d = q[:, 0] - i, q[:, 1] - j, self.tiefe
        d = (d[j, i] * (1 - x) + d[j, i + 1] * x) * (1 - y) + (d[j + 1, i] * (1 - x) + d[j + 1, i + 1] * x) * y
        return np.where(drin, np.minimum(d, decke), decke)

    def grob(self, p):
        """Schnelle Vorauswahl, klein ist gut: viele Striche in der Nähe der Linie, wenig Linie weit weg von Strichen"""
        q = projiziere(p, self.mitte) / 8
        bild = np.zeros((BH // 8, BB // 8), np.uint8)
        cv2.polylines(bild, [np.nan_to_num(np.clip(q, -500, 500)).round().astype(np.int32)], True, 1, 5)
        s = (self.strichpunkte / 8).astype(int)
        return float(self.reste(p, 60).mean() / 60 - bild[s[:, 1], s[:, 0]].mean())

    def verbessere(self, p, stufen=(40, 25, 14), runden=12):
        for decke in stufen:
            p, _ = ausgleich(lambda q: self.reste(q, decke), p, runden)
        return p

    def guete(self, p):
        """(mittlerer Abstand in Pixeln, Anteil der Mittellinie im Bild, der höchstens 3 Pixel neben einem Strich liegt)"""
        q, r = projiziere(p, self.mitte), self.reste(p, 10)
        drin = (q[:, 0] >= 0) & (q[:, 0] < BB - 1) & (q[:, 1] >= 0) & (q[:, 1] < BH - 1)
        breit, hoch = np.ptp(np.percentile(q, (2, 98), 0), 0)           # am 25.12.2026 lag der Plan einmal als winziger Strich genau auf der Bahn
        if not 350 < p[0] < 3000 or drin.mean() < .5 or breit < .35 * BB or hoch < .25 * BH or self.erklaert(q) < .15:
            return float(r.mean()), 0.0
        return float(r.mean()), float((r[drin] < 3).mean())

    def erklaert(self, q):
        """Anteil der hellen Striche im Bild, die auf dem Plan liegen: richtig ab .3, falsch bis .2"""
        bild = np.zeros((BH, BB), np.uint8)
        cv2.polylines(bild, [np.nan_to_num(np.clip(q, -5000, 5000)).round().astype(np.int32)], True, 1, 9)
        s = self.strichpunkte.astype(int)
        return float(bild[s[:, 1], s[:, 0]].mean()) if len(s) else 0.0


def blickwinkel(winkel, hoehe, abstand, f, ziel=(0, 0, 0)):
    """Kamera, die aus dieser Richtung (rad) auf die Mitte der Bahn schaut, oben ist oben."""
    auge = np.array(ziel) + abstand * np.array([np.cos(winkel) * np.cos(hoehe), np.sin(hoehe), np.sin(winkel) * np.cos(hoehe)])
    vor = np.array(ziel) - auge
    vor /= np.linalg.norm(vor)
    rechts = np.cross(vor, (0, 1, 0))
    rechts /= np.linalg.norm(rechts)
    R = np.stack([rechts, np.cross(vor, rechts), vor])
    return np.r_[f, cv2.Rodrigues(R)[0].ravel(), -R @ auge]


zuletzt = ''                    # Ergebnis der letzten Suche in Worten, fürs Protokoll


def suche(daten, bild, start=(), frist=20.0, tag=False):
    """Kameralage zu diesem Bild oder None. start: frühere Lagen, die zuerst probiert werden, mit beiden Masken. tag: Maske für die Suche ohne
    Startwert. Liefert (p, Pixel, Anteil)."""
    global zuletzt
    ende, zuletzt = time.monotonic() + frist, '%d Startwerte' % len(start)

    def fertig(d, p, alt=None):
        global zuletzt
        p = d.verbessere(p, (10, 7), 30)
        px, anteil = d.guete(p)
        for _ in range(4):                                              # fast richtig: Brennweite und Abstand gleichen sich gegenseitig aus, das findet sich schwer
            if not .37 < anteil < .74:
                break
            vorher = anteil
            for mal in (.75, .87, 1, 1.15, 1.33):
                q = d.verbessere(p * (mal, 1, 1, 1, 1, 1, mal), (30, 20, 12, 8), 25)
                e = d.guete(q)
                if e[1] > anteil:
                    p, (px, anteil) = q, e
            if anteil < vorher + .01:
                break
        # Am 26.12.2026 zoomte das iPhone von selbst um 11 %, und bei wenig Licht waren viele Striche zu blass: gleiche Stelle, gleiche Richtung
        nah = alt is not None and np.linalg.norm(p[1:4] - alt[1:4]) < .03 and np.linalg.norm(p[4:7] - alt[4:7]) < .06 and .8 < p[0] / alt[0] < 1.25
        zuletzt = '%.2f px, %.0f %% gedeckt%s' % (px, 100 * anteil, ', wie beim letzten Mal' if nah else '')
        return (p, px, anteil) if px < GRENZE_PX and anteil > GRENZE_DECKUNG or nah and px < NAH_PX and anteil > NAH_DECKUNG else None
    beste = None
    for hell in (False, True) if len(start) else ():
        d = Deckung(daten, bild, hell)
        for p in start if d.maske.sum() >= 400 else ():
            e = fertig(d, d.verbessere(np.array(p, float)), np.array(p, float))
            if e and (beste is None or e[2] > beste[2]):
                beste = e
        if beste and beste[2] > GUT:
            break
    if beste or frist <= 0:                                             # frist 0: nur die Startwerte
        return beste
    d = Deckung(daten, bild, tag)
    if d.maske.sum() < 400:
        return None
    # Aus allen Richtungen, flach bis steil, nah und fern, auf verschiedene Stellen der Bahn. Ein Startwert darf etwa 8° und 15 cm daneben liegen.
    grob = []
    for w in np.arange(0, 2 * np.pi, np.pi / 12):
        for h in (.45, .65, .9, 1.25):
            for a, f in ((1.5, 770.0), (1.85, 770.0), (2.3, 770.0), (1.5, 600.0), (1.85, 600.0)):
                for x in (-.3, 0, .3):
                    for z in (-.25, 0, .25):
                        p = blickwinkel(w, h, a, f, (x, 0, z))
                        grob.append((d.grob(p), len(grob), p))
    kand = []
    for nr, (_, _, p) in enumerate(sorted(grob)[:240]):                 # nr: bei gleichem c nicht nach p sortieren
        p, c = ausgleich(lambda q: d.reste(q, 80), p, 8)
        kand.append((c, nr, p))
        if nr % 40 == 39 or time.monotonic() > ende:             # zwischendurch die besten zu Ende rechnen
            kand.sort()
            for _, _, p in kand[:4]:
                e = fertig(d, d.verbessere(p, (40, 20, 12), 15))
                if e:
                    return e
            kand = kand[4:]
        if time.monotonic() > ende:
            break
    return None


def stelle_nach(daten, bild, lage):
    """Hat sich die Bahn oder die Kamera ein wenig bewegt? Liefert (neue Lage oder None, Pixel Versatz). Schon ein Pixel macht aus dem Zielkaro
    ein Auto, das gar nicht da ist."""
    for tag in (False, True):
        d = Deckung(daten, bild, tag)
        p = d.verbessere(np.array(lage.p, float), (10, 7), 30)
        if d.guete(p)[1] > GUT:
            break
    if d.maske.sum() < 400:
        return None, 0.0
    if d.guete(p)[1] < d.guete(lage.p)[1] - .005 or d.guete(p)[1] < NAH_DECKUNG:
        return None, 0.0                                                # gerade verdeckt oder nicht besser
    neu = Lage(daten, p)
    weit = float(np.nanmedian(np.hypot(*(neu.schlitze - lage.schlitze).reshape(-1, 2).T)))
    return (neu if .3 < weit < 6 else None), weit


class Lage:
    """Plan und gefundene Kamera zusammen: rechnet Bildpunkte (480 breit) in Orte auf der Bahn um. Anteil 0 ist die Zähllinie."""
    nah, daneben, sitzt = .065, .10, .035                               # Meter neben dem Schlitz: noch dasselbe Auto, abgeflogen, sicher im Schlitz

    def __init__(self, daten, p):
        self.p, self.laenge, self.halb = np.array(p, float), daten['L'], daten['spur']
        s = (np.array(daten['s']) - daten['zaehler']) % self.laenge
        o = np.argsort(s)
        self.m, self.k = s[o], np.array(daten['k'])[o]
        self.s = self.m / self.laenge
        self.mitte, self.quer = np.array(daten['mitte'])[o] + (0, AUTO, 0), np.array(daten['quer'])[o]
        box = np.array([np.nan if b is None else b for b in daten['boxspur']], float)[o]
        self.weichen = [((w - daten['zaehler']) % self.laenge) / self.laenge for w in daten['weichen']]
        self.box = [((x - daten['zaehler']) % self.laenge) / self.laenge for x in daten['box']] if daten.get('box') else None    # Einfahrt von, bis, Ausfahrt von, bis
        self.spuren = np.stack([np.full(len(o), self.halb), np.full(len(o), -self.halb), np.where(np.isnan(box), self.halb, box)])
        h, n = self.mitte[:, 1], len(o) // 60                           # Steigung über etwa 30 cm gemittelt
        hang = (np.roll(h, -n) - np.roll(h, n)) / (2 * n * self.laenge / len(o))
        self.last = np.where(hang > 0, 3.0, 1.0) * hang                 # so viele m/s kostet der Berg; am 25.12.2026 waren es .35 bei 11 %
        self._rechne()

    def steigung(self, s):
        return float(self.last[int(s * len(self.last)) % len(self.last)])

    def _rechne(self):
        self.xy = projiziere(self.p, self.mitte, 480)
        self.px_quer = (projiziere(self.p, self.mitte + .05 * self.quer, 480) - projiziere(self.p, self.mitte - .05 * self.quer, 480)) / .1
        self.px_laengs = (np.roll(self.xy, -1, 0) - np.roll(self.xy, 1, 0)) / (2 * self.laenge / len(self.s))
        self.schlitze = self.xy + self.spuren[:, :, None] * self.px_quer    # [Spur, Punkt, xy]
        self.unten = np.stack([self._unter_der_bruecke(x) for x in self.schlitze])       # [Spur, Punkt]: von der Brücke verdeckt
        a, b = self.px_laengs, self.px_quer
        self.auto = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) * .13 * .055 + 6      # so viele Pixel hat ein Auto hier mindestens

    def _unter_der_bruecke(self, xy):
        """Welche dieser Bildpunkte der Strecke liegen hinter der höheren Fahrbahn? Was dort zu sehen ist, fährt oben."""
        h, d = self.mitte[:, 1], xy[:, None] - self.xy[None]
        drueber = h[None] - h[:, None] > .04
        a, b = self.px_laengs, self.px_quer
        det = a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1]
        det = np.where(np.abs(det) < 1e-6, 1e-6, det)
        laengs, quer = (b[:, 1] * d[..., 0] - b[:, 0] * d[..., 1]) / det, (a[:, 0] * d[..., 1] - a[:, 1] * d[..., 0]) / det
        return (drueber & (np.abs(laengs) < .02) & (np.abs(quer) < .095)).any(1)

    def verschwindet(self, s):
        """Ist das Auto an dieser Stelle gerade unter der Brücke oder gleich dort?"""
        n = len(self.s)
        return bool(self.unten[:, np.arange(int((s - .01) * n), int((s + .04) * n)) % n].any())

    def autoflaeche(self, s):
        return float(self.auto[int(s * len(self.auto)) % len(self.auto)])

    def ort(self, x, y, um=None, zurueck=.03, vor=.12):
        """(Anteil, Abstand zum nächsten Schlitz in m, Querlage in m: +.05 innere, -.05 äußere Spur an der Zähllinie, .15 Box)"""
        d = np.where(self.unten, 1e6, np.hypot(self.schlitze[:, :, 0] - x, self.schlitze[:, :, 1] - y))
        if um is not None:
            w = (self.s - um + zurueck) % 1
            d = np.where(w <= zurueck + vor, d, np.inf)
        i = int(np.argmin(d.min(0)))
        A = np.stack([self.px_laengs[i], self.px_quer[i]], 1)
        det = A[0, 0] * A[1, 1] - A[0, 1] * A[1, 0]
        dx, dy = x - self.xy[i, 0], y - self.xy[i, 1]
        if abs(det) < 1e-6:
            return float(self.s[i]), 9.0, 0.0
        laengs, quer = (A[1, 1] * dx - A[0, 1] * dy) / det, (A[0, 0] * dy - A[1, 0] * dx) / det
        return float((self.s[i] + max(-.05, min(.05, laengs)) / self.laenge) % 1), float(np.hypot(np.abs(self.spuren[:, i] - quer).min(), max(0.0, abs(laengs) - .05))), float(quer)


class Aussehen:
    """Wie die leere Bahn entlang der Schlitze aussieht. Daran ist ein stehendes Auto zu erkennen, auch wenn es schon beim Einschalten dastand.
    Zwei Merkmale: Die Farbe ist anders, und das Muster der hellen Stromschienen fehlt. Das zweite verrät auch ein dunkles Auto.
    Gemerkt wird nur der Streifen von 6 cm um jeden Schlitz, unabhängig von der Kameralage, kein Bild vom Raum."""
    TAKT, QUER = .02, np.linspace(-.03, .03, 9)                         # alle 2 cm ein Querstreifen
    # Am 25.12.2026 gemessen: leere Bahn Farbe bis 8, Ähnlichkeit ab .85; Autos Farbe ab 17, Ähnlichkeit bis .45; dunkles Auto von hinten 10 und .74
    LAENGS, QUERS = (0,), (0, -1, 1)                                    # um so viele Querstreifen (2 cm) und Punkte quer (7,5 mm) darf die Bahn verrutscht sein
    FARBE, MUSTER = 10.0, .5                                            # beides geteilt hierdurch und addiert: ab 1 ist es ein Auto

    def __init__(self, datei=None):
        self.zuletzt = None                                             # [Spur, Ort]: wie sehr es dort zuletzt nach einem Auto aussah
        self.datei, self.leer, self.ruhe, self.lage = datei, None, None, None      # ruhe: [Merkmal, Spur, Ort], so weit weichen sie auch leer ab
        if datei and os.path.exists(datei):
            try:
                a = np.load(datei)
                if a['leer'].ndim == 4 and len(a['leer']) == 3 and a['leer'].shape[2:] == (len(self.QUER), 3) and a['ruhe'].shape == (2, *a['leer'].shape[:2]):
                    self.leer, self.ruhe = a['leer'].astype(np.float32), a['ruhe'].astype(np.float32)
            except (OSError, ValueError, KeyError):
                pass

    def streifen(self, lage, bild):
        """[Spur, Ort, quer, Farbe] aus einem Bild in 480 × 360; Spur 0 innen, 1 außen, 2 Boxengasse"""
        if lage is not self.lage:
            n, N = len(lage.s), int(lage.laenge / self.TAKT)
            i = (np.arange(N) / N * n).astype(int)
            self.lage, self.punkte = lage, np.stack([lage.schlitze[p][i][:, None] + self.QUER[None, :, None] * lage.px_quer[i][:, None] for p in (0, 1, 2)]).astype(np.float32)
            eigen = np.array([lage.unten[0][i], lage.unten[1][i], lage.spuren[2][i] < .09])       # Boxengasse nur dort, wo sie eine eigene Fahrbahn ist
            self.unten = eigen
        lab = cv2.cvtColor(bild.astype(np.float32) / 255, cv2.COLOR_BGR2LAB) * np.float32([.5, 1, 1])
        return np.stack([cv2.remap(lab, p[..., 0], p[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) for p in self.punkte])

    def merkmale(self, jetzt):
        """(Farbunterschied je Pixel, derselbe ohne Richtung, [Merkmal, Spur, Ort] über 10 cm geglättet: Farbunterschied; fehlende Ähnlichkeit, 0 bis 2)"""
        d = jetzt - self.leer
        zeile = np.nanmedian(d, 2) if np.isnan(d).any() else np.median(d, 2)
        licht = np.nan_to_num(np.ma.median(np.ma.masked_invalid(np.stack([np.roll(zeile, j, 1) for j in range(-30, 31, 3)])), 0).filled(0))      # hier insgesamt heller oder dunkler
        d = np.nan_to_num(d - licht[:, :, None])
        pixel = np.linalg.norm(d, axis=3) + 1e-3
        summe = lambda x: sum(np.roll(x, j, 1) for j in range(-2, 3))
        leer, best, m, Q = np.nan_to_num(self.leer), None, None, len(self.QUER)
        for laengs in self.LAENGS:                                       # Bahn oder Kamera um ein paar Millimeter verrutscht: beste Deckung suchen
            j = np.roll(jetzt, laengs, 1) - licht[:, :, None]
            for quer in self.QUERS:
                x, y = j[:, :, max(0, quer):Q + min(0, quer)], leer[:, :, max(0, -quer):Q - max(0, quer)]
                a, b = (z[..., 0] - z[..., 0].mean(2, keepdims=True) for z in (x, y))
                gleich = summe((a * b).sum(2)) / np.sqrt(summe((a * a).sum(2)) * summe((b * b).sum(2)) + 1.0)
                hier = np.stack([summe(np.linalg.norm(x - y, axis=3).mean(2)) / 5, 1 - gleich])
                summe_hier = hier[0] / self.FARBE + hier[1] / self.MUSTER
                if best is None:                                        # zuerst ohne Verschiebung
                    best, m, self.streng = summe_hier, hier, hier
                else:
                    besser = summe_hier < best
                    best, m = np.where(besser, summe_hier, best), np.where(besser, hier, m)
        return d, pixel, np.where(self.unten | np.isnan(self.leer[:, :, 0, 0]), 0, m)

    def autos(self, lage, bild):
        """[(Ort 0–1, Spur 0 bis 2, Farbe)] der Autos, die in diesem Bild stehen; leer, solange die leere Bahn nicht bekannt ist"""
        self.zuletzt = None
        if self.leer is None:
            return []
        jetzt = self.streifen(lage, bild)
        if jetzt.shape != self.leer.shape:
            return []
        anders, pixel, m = self.merkmale(jetzt)
        N, erg, um0 = jetzt.shape[1], [], np.arange(-6, 7)
        wert, self.zuletzt = self._wert(m), self._wert(self.streng)         # leer heißt: auch ohne Verschieben
        for spur in (0, 1, 2):
            g = np.where(m[0, spur] > 6, wert[spur], 0)
            lang = (g > .8) | (np.roll(g, 1) > .8) & (np.roll(g, -1) > .8)
            for _ in range(int(.70 / self.TAKT) // 2):                  # übrig bleibt, was länger als 70 cm am Stück ist: keine zwei, drei Autos hintereinander, sondern Arm, Laptop, Deko
                lang = lang & np.roll(lang, 1) & np.roll(lang, -1)
            for _ in range(int(.70 / self.TAKT) // 2 + 3):
                lang = lang | np.roll(lang, 1) | np.roll(lang, -1)
            g = np.where(lang & ~self._ragt_heraus(g), 0, g)
            while g.max() > 1:
                i = int(np.argmax(g))
                um = (i + um0) % N
                w = np.where(g[um] > .45 * g[i], g[um], 0)
                if (w > 0).sum() * self.TAKT >= .06:
                    k = um[w > 0]
                    mittel = lambda x: (x[spur][k] * pixel[spur][k][:, :, None]).sum((0, 1)) / pixel[spur][k].sum()
                    f, d = mittel(jetzt), mittel(anders)      # wie Hintergrund.farbe: was sich abhebt, zählt mehr
                    if g[i] < 2 and d[0] > 4 and abs(d[1]) < 3 and abs(d[2]) < 6:       # nur etwas heller: weiße Farbe auf der Bahn, z. B. das Zielkaro
                        g[(i + np.arange(-7, 8)) % N] = 0
                        continue
                    d[2] = 0 if 0 < d[2] < 15 else d[2]                 # etwas gelblicher ist nur warmes Licht oder der Randstreifen
                    klar = g[i] > 1.9 and m[0, spur, i] - (0 if self.ruhe is None else self.ruhe[0, spur, i]) > 5.8        # dunkles Auto; leer dort höchstens 4,7
                    if np.linalg.norm(d) > 7 or klar:                   # sonst ist es Asphalt, nur ein wenig verschoben
                        erg.append((((i + (w * um0).sum() / w.sum()) / N) % 1, spur, f, float(g[i])))
                g[(i + np.arange(-7, 8)) % N] = 0
        return [a[:3] for a in erg if not any(self._schein(a, b, lage.laenge) for b in erg)]

    def _ragt_heraus(self, g):
        """Zwei Autos dicht hintereinander und ein Schatten daneben sind zusammen auch länger als 70 cm (26.12.2026). Autos sind aber viel
        deutlicher als ihre Umgebung und für sich genommen kurz; Arm oder Laptop sind überall gleich deutlich."""
        N, um = len(g), int(.35 / self.TAKT)
        hoch = np.max([np.roll(g, j) for j in range(-um, um + 1)], 0)       # das Deutlichste im Umkreis von 35 cm
        kern = (g > .45 * hoch) & (hoch > 3.5)
        erg = np.zeros(N, bool)
        if kern.all():
            return erg
        kern = np.roll(kern, -(ab := int(np.argmin(kern))))                 # an einer Lücke beginnen
        kanten = np.flatnonzero(np.diff(np.r_[0, kern.astype(int), 0]))
        for von, bis in zip(kanten[::2], kanten[1::2]):
            erg[von:bis] = (bis - von) * self.TAKT < .60
        return np.roll(erg, ab)

    def wert_bei(self, s, quer):
        """Wie sehr es an dieser Stelle im letzten Bild von autos() nach einem Auto aussah: leer unter etwa 1, ein Auto über 2. None: unbekannt,
        z. B. unter der Brücke."""
        if self.zuletzt is None:
            return None
        spur, N = 2 if quer > .1 else 0 if quer > 0 else 1, self.zuletzt.shape[1]
        um = (int(s * N) + np.arange(-3, 4)) % N
        return None if self.unten[spur, um].any() or np.isnan(self.leer[spur, um, 0, 0]).any() else float(self.zuletzt[spur, um].max())

    def _wert(self, m):
        r = np.zeros_like(m) if self.ruhe is None else self.ruhe
        return np.maximum(0, m[0] - r[0]) / self.FARBE + np.maximum(0, m[1] - r[1] - .1) / self.MUSTER

    @staticmethod
    def _schein(a, b, laenge):
        """Ist a nur ein Ausläufer von b? Ein hohes Auto ragt im Bild auf die Nachbarspur, und sein Licht fällt dort nach vorn auf den Asphalt."""
        weg = ((a[0] - b[0] + .5) % 1 - .5) * laenge
        gleich = np.linalg.norm(a[2] - b[2]) < 12
        return a[3] < .7 * b[3] and (a[1] != b[1] and (abs(weg) < .2 and gleich or -.05 < weg < .35 and a[2][0] < 15) or a[1] == b[1] and 0 < weg < .35 and a[2][2] < -12)

    def lerne(self, lage, bild, frei, sicher=False):
        """frei: [Spur, Ort] Wahrheitswerte, wo die Bahn leer sein müsste; sicher: wo sie es ist, selbst wenn es nach einem Auto aussieht"""
        jetzt = self.streifen(lage, bild)
        if self.leer is None or self.leer.shape != jetzt.shape:
            self.leer = np.full_like(jetzt, np.nan)
            self.ruhe = np.zeros((2, *jetzt.shape[:2]), np.float32)
        _, _, m = self.merkmale(jetzt)
        neu = np.isnan(self.leer[:, :, 0, 0])
        frei = frei & (neu | (self._wert(m) < .6) | sicher)                      # sieht es dort nach einem Auto aus, ist es auch eins
        rest = np.stack([np.clip(m[0] - 4, 0, 12), np.clip(m[1] - .1, 0, .6)])
        self.ruhe = np.where(frei & ~neu & ~np.asarray(sicher), np.maximum(.98 * self.ruhe, rest), self.ruhe).astype(np.float32)
        misch = np.where(neu[:, :, None, None], jetzt, self.leer + .2 * (jetzt - self.leer))
        self.leer = np.where(frei[:, :, None, None], misch, self.leer).astype(np.float32)

    def ersetze(self, lage, bild, wo):
        """wo: [Spur, Ort], wo die Bahn sicher leer ist, das gemerkte Bild aber nicht passt, z. B. weil beim Lernen ein Auto dort stand"""
        if self.leer is not None and self.leer.shape[:2] == wo.shape:
            jetzt = self.streifen(lage, bild)
            self.leer = np.where(wo[:, :, None, None], jetzt, self.leer).astype(np.float32)
            self.ruhe = np.where(wo, 0, self.ruhe).astype(np.float32)

    def sichere(self):
        if self.datei and self.leer is not None:
            np.savez_compressed(self.datei + '.neu.npz', leer=self.leer.astype(np.float16), ruhe=self.ruhe.astype(np.float16))
            os.replace(self.datei + '.neu.npz', self.datei)


class Profil:
    """Solltempo entlang der Bahn für eine gewünschte Rundenzeit: in Kurven so schnell, wie die Querbeschleunigung a erlaubt, davor
    gebremst, auf Geraden schneller. bremse: Punkte, an denen es vorsichtiger sein soll, weil dort ein Auto abgeflogen ist."""
    A_MAX = 11.0                                                        # m/s²; am 25.12.2026 fuhr ein Auto mit 11 durch die engste Kurve
    GERADE = 1.75                                                       # Spitze gegenüber der engsten Kurve
    RUHIG = .7                                                          # bis zu diesem Teil der Haftung fährt es gleichmäßig wie ein Mensch, statt in jeder Kurve zu bremsen (27.12.2026: „stop and go“)
    BESCHLEUNIGEN, BREMSEN = 2.5, 3.5

    def __init__(self, lage, sekunden, a_max=A_MAX, vorsicht=None):
        self.n, self.lage = len(lage.s), lage
        self.vorsicht = np.ones(self.n) if vorsicht is None else vorsicht
        unten, oben, self.deckel = .3, a_max, None
        self.am_limit = self._rechne(oben) > sekunden
        ruhig = self.RUHIG * a_max
        if self._rechne(ruhig) <= sekunden:                             # die Zeit ist bequem zu schaffen: überall dasselbe Tempo, nur in den engsten Kurven weniger
            u, o = .2, self.GERADE * float(np.sqrt(ruhig * .247))
            for _ in range(18):
                self.deckel = (u + o) / 2
                if self._rechne(ruhig) > sekunden:
                    u = self.deckel
                else:
                    o = self.deckel
            self.deckel = o
            self.zeit = self._rechne(ruhig)
            self.a = max(float((self.v[i] ** 2 * np.abs(lage.k / (1 - lage.k * q))).max()) for i, q in enumerate((lage.halb, -lage.halb)))      # so viel Querbeschleunigung braucht es wirklich
            return
        unten = ruhig
        if not self.am_limit:
            for _ in range(18):
                mitte = (unten + oben) / 2
                if self._rechne(mitte) > sekunden:
                    unten = mitte
                else:
                    oben = mitte
        self.a, self.zeit = oben, self._rechne(oben)

    def _rechne(self, a):
        L, v = self.lage, []
        zeit = 0
        for o in (L.halb, -L.halb):
            k = np.abs(L.k / (1 - L.k * o))
            enge = np.sqrt(a * .247)
            w = np.minimum(np.sqrt(a * self.vorsicht / np.maximum(k, 1e-3)), self.GERADE * enge if self.deckel is None else self.deckel * np.sqrt(self.vorsicht))
            ds = (L.laenge / self.n) * (1 - L.k * o)
            f = min(1.0, a / 4)                                         # gemächlich fahren heißt auch sanft beschleunigen
            q = w * w
            q = self._begrenze(q, 2 * self.BESCHLEUNIGEN * f * ds)
            q = self._begrenze(q[::-1], 2 * self.BREMSEN * f * ds[::-1])[::-1]
            w = np.sqrt(q)
            v.append(w)
            zeit += (ds / w).sum() / 2
        self.v = np.array(v)
        self.dv = (np.roll(self.v, -1, 1) ** 2 - np.roll(self.v, 1, 1) ** 2) / (4 * L.laenge / self.n)     # Beschleunigung
        return zeit

    @staticmethod
    def _begrenze(q, zuwachs):
        """q[i+1] <= q[i] + zuwachs[i], ringsherum: ein Durchlauf ab der langsamsten Stelle genügt"""
        i0 = int(np.argmin(q))
        q, z = np.roll(q, -i0), np.roll(zuwachs, -i0)
        c = np.concatenate([[0], np.cumsum(z)[:-1]])
        return np.roll(np.minimum.accumulate(q - c) + c, i0)

    def soll(self, s, quer=0.0):
        """(Tempo in m/s, Beschleunigung in m/s²)"""
        i, spur = int(s * self.n) % self.n, 0 if quer >= 0 else 1
        return float(self.v[spur, i]), float(self.dv[spur, i])


def lade(pfad):
    with open(pfad, encoding='utf-8') as f:
        return json.load(f)


def lade_kamera(pfad):
    try:
        with open(pfad) as f:
            p = np.array(json.load(f)['p'], float)
        return [p] if p.shape == (7,) and np.isfinite(p).all() else []
    except (OSError, ValueError, KeyError, TypeError):
        return []


def merke_kamera(pfad, p):
    with open(pfad + '.neu', 'w') as f:
        json.dump({'p': [float(x) for x in p]}, f)
    os.replace(pfad + '.neu', pfad)
