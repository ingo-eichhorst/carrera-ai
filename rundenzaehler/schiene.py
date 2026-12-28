"""Verfolgt Autos entlang der Schlitze. Ein Auto verdeckt das Muster der Stromschienen, Licht macht es nur heller: Lichtkegel, Schatten und Zimmerlicht
stören deshalb kaum (an Aufnahmen vom 26.12.2026 gemessen: Autos .5 bis 1.3, leere Bahn .03, im Lichtkegel meist unter .3).
Dazu die Regeln der Bahn: Autos fahren vorwärts und im Schlitz, wechseln die Spur nur an Weichen, können nicht springen und nicht durcheinander hindurch."""
import collections

import cv2
import numpy as np

import plan

TAKT, QUER = plan.Aussehen.TAKT, plan.Aussehen.QUER
AUTO, KOPF = .13, .115                                                  # Länge eines Autos; so nah kommen sich zwei Mitten auf einer Spur höchstens (m)
SICHER = .30                                                            # so deutlich muss ein bekanntes Auto zu sehen sein, damit der Ort gilt
NEU = .62                                                               # so deutlich ein unbekanntes
WEITESTE = 3.0                  # so weit (m) voraus wird ein Auto höchstens gesucht: Weiter herum käme es von hinten wieder an sich selbst vorbei
SPITZE = 3.4                                                            # schneller (m/s) fährt hier keins
UNSICHTBAR = .7                                                         # so lange (s) darf es an einer freien Stelle fehlen, dann ist es nicht mehr auf der Bahn
EIN_AUTO = .07                                                          # so viel (m) mehr, als nach der Rechnung zu erwarten, verdeckt eins allein höchstens: gemessen bis 6 cm, zwei aneinander ab 8 (27.12.2026)
ZU = .62                                                                # länger verdeckt (m) ist es kein Auto, sondern Arm, Bein oder Laptop
BREMST = .2                                                             # s, wie in ki.py
SCHATTIG = .4                                                           # ab diesem Anteil kann ein Schatten auf der Nachbarspur wie ein Auto aussehen; darunter steht dort wirklich eins (27.12.2026: Dunkel neben Rot)
SCHATTEN = 2.4                                                          # ist die Hälfte der Nachbarspur verdeckt, sieht das aus wie ein Auto
UNRUHE = .03                                                            # so genau ist eine Messung (m)
WECHSELWEG = .24                # m bis die Kamera ein wechselndes Auto auf der neuen Spur getrennt sehen kann


def _summe(x, von, bis):
    """Summe der Zeilen i+von bis i+bis ringsherum, je Ort i"""
    r, n = 8, x.shape[1]
    c = np.cumsum(np.concatenate([np.zeros((len(x), 1), x.dtype), x[:, -r:], x, x[:, :r]], 1), 1, dtype=np.float64)
    return (c[:, r + bis + 1:r + bis + 1 + n] - c[:, r + von:r + von + n]).astype(np.float32)


class Annahme:
    """Ein Auto könnte auf Spur gleis am Ort s mit Tempo v (m/s) sein. Wie unsicher das ist, steht in pss, psv, pvv (Kalman-Filter)."""
    __slots__ = 'gleis', 's', 'v', 'pss', 'psv', 'pvv', 'punkte', 'ms', 'gemessen', 'geteilt', 't', 'frisch', 'ab', 'klar', 'taste'

    def __init__(self, gleis, s, v, t):
        self.gleis, self.s, self.v, self.pss, self.psv, self.pvv, self.punkte = gleis, s, v, UNRUHE ** 2, 0.0, .15, 5.0
        self.ms, self.gemessen, self.geteilt, self.t, self.frisch, self.ab, self.klar, self.taste = s, t, None, t, True, None, .7, None      # zuletzt gemessen; an dieser Weiche schon verzweigt; erst ab hier ist es auf dieser Spur

    gesehen = property(lambda self: self.gemessen)
    vs_gemessen = property(lambda self: max(0.0, self.v))

    def kopie(self, gleis):
        n = Annahme(gleis, self.s, self.v, self.t)
        n.pss, n.psv, n.pvv, n.punkte, n.ms, n.gemessen, n.geteilt, n.frisch, n.klar, n.taste = self.pss, self.psv, self.pvv, self.punkte, self.ms, self.gemessen, self.geteilt, False, self.klar, self.taste
        return n

    def weiter(self, t, ohne, L):
        """Vorhersage bis zur Zeit t. ohne: seit wann kein Gas"""
        dt = min(.5, max(0.0, t - self.t)); self.t = t
        rollt = ohne is not None and t - ohne > .2
        k = np.exp(-dt / BREMST) if rollt else 1.0
        weg, q = (self.v * BREMST * (1 - k) if rollt else self.v * dt), (.4 if rollt and t - ohne > .7 else 2.5)      # am 26.12.2026 rollte Rot noch 18 cm aus
        f = BREMST * (1 - k) if rollt else dt
        self.s, self.v = (self.s + weg / L) % 1, self.v * k
        self.pss, self.psv, self.pvv = self.pss + 2 * f * self.psv + f * f * self.pvv + q * dt ** 3 / 3, k * (self.psv + f * self.pvv) + q * dt * dt / 2, k * k * self.pvv + q * dt
        self.pvv = min(self.pvv, 1.0)

    def miss(self, t, ort, L, w=1.0):
        z = ((ort - self.s + .5) % 1 - .5) * L; S = self.pss + (UNRUHE / min(1.0, max(.25, w))) ** 2; a, b = self.pss / S, self.psv / S
        self.s, self.v = (self.s + a * z / L) % 1, min(SPITZE, max(-.1, self.v + b * z))
        self.pss, self.psv, self.pvv = (1 - a) * self.pss, (1 - a) * self.psv, self.pvv - b * self.psv
        self.ms, self.gemessen, self.ab = self.s, t, None
        self.klar += .15 * (min(1.3, w) - self.klar)


class Schienen:
    def __init__(self):
        self.wo, self.basis, self.parkt = {}, None, {}                  # parkt: seit wann welches Auto steht
        self.lage, self.leer, self.bereit, self.leute_da = None, None, False, False
        self.verdeckt_m = 0.0                                           # so viele Meter Fahrspur verdecken Menschen im letzten Bild

    def _richte_ein(self, lage, leer, ruhe):
        n, N = len(lage.s), leer.shape[1]
        i = (np.arange(N) / N * n).astype(int)
        if lage is not self.lage:
            p = np.stack([lage.schlitze[k][i][:, None] + QUER[None, :, None] * lage.px_quer[i][:, None] for k in (0, 1, 2)]).astype(np.float32)
            self.punkte = p.reshape(-1, len(QUER), 2)
            self._schatten(lage, i)
        self.lage, self.leer, self.N, self.L = lage, leer, N, lage.laenge
        blind = np.isnan(leer[:, :, :, 0]).any(2)
        self.unten = np.array([lage.unten[0][i], lage.unten[1][i], lage.spuren[2][i] < .09]) | blind      # hier ist nichts zu sehen; Boxengasse nur, wo sie eine eigene Fahrbahn ist
        self.verdeckt = self.unten[:2]
        self.b = {}
        y0 = np.nan_to_num(leer[..., 0]).astype(np.float32)
        self.leer_hell = y0.mean(2)
        for q in (0, -1, 1):
            y = y0[:, :, max(0, -q):len(QUER) - max(0, q)]
            y = y - y.mean(2, keepdims=True)
            b2 = (y * y).sum(2)
            self.b[q] = y, _summe(b2, -3, 3), _summe(b2, -7, -4), _summe(b2, -1, 1)
        self.grund = np.clip(np.zeros_like(blind, float) if ruhe is None else ruhe[1], 0, .5) + .12
        self.bereit = True

    def _schatten(self, lage, i):
        """schatten[Spur, Ort, k]: welchen Teil der Nachbarspur k-20 Zeilen weiter ein Auto hier im Bild verdeckt, weil es 3,5 cm hoch ist (0 bis 1)"""
        N, n = len(i), len(lage.s)
        self.schatten, self.eigen = np.zeros((2, N, 41), np.float32), np.full((3, N), .20)      # eigen: So viele Meter der eigenen Spur verdeckt ein Auto hier, quer in der Kurve mehr als längs auf der Geraden
        laengs = np.roll(lage.mitte, -3, 0) - np.roll(lage.mitte, 3, 0); laengs /= np.linalg.norm(laengs, axis=1)[:, None]
        p = self.punkte.reshape(3, N, len(QUER), 2)
        ecken = np.float64([(l, q, h) for l in (-.07, .07) for q in (-.028, .028) for h in (.004, .035)])
        for g in (0, 1):
            m = lage.mitte[i] + lage.quer[i] * lage.spuren[g][i][:, None]
            e = np.stack([m + laengs[i] * l + lage.quer[i] * q + np.float64([0, h, 0]) for l, q, h in ecken], 1)
            px = plan.projiziere(lage.p, e.reshape(-1, 3), 480).reshape(N, 8, 2).astype(np.float32)
            for j in range(N):
                h = cv2.convexHull(px[j]).reshape(-1, 2); z = (j + np.arange(-20, 21)) % N; q = p[1 - g, z]
                r, vor = h - np.roll(h, 1, 0), np.roll(h, 1, 0)
                k = r[:, 0] * (q[..., 1, None] - vor[:, 1]) - r[:, 1] * (q[..., 0, None] - vor[:, 0])      # innen: überall dasselbe Vorzeichen
                self.schatten[g, j] = ((k >= 0).all(-1) | (k <= 0).all(-1)).mean(1)
                q = p[g, z]; k = r[:, 0] * (q[..., 1, None] - vor[:, 1]) - r[:, 1] * (q[..., 0, None] - vor[:, 0])
                self.eigen[g, j] = (((k >= 0).all(-1) | (k <= 0).all(-1)).mean(1) > .3).sum() * lage.laenge / N

    def _wirft(self, g, i):
        """Schatten auf der Nachbarspur um Zeile i, auf ein paar Zentimeter ungenau: [41]"""
        return np.max([np.roll(self.schatten[g, (i + j) % self.N], j) for j in (-3, -2, -1, 0, 1, 2, 3)], 0)

    def _verschattet(self, g, s, zeilen):
        """Anteil, den ein Auto auf Spur g am Ort s von diesen Zeilen der Nachbarspur verdeckt"""
        if g > 1:
            return np.zeros(len(zeilen))
        j = int(round(s * self.N)) % self.N; k = (zeilen - j + self.N // 2) % self.N - self.N // 2 + 20
        return np.where((k >= 0) & (k <= 40), self.schatten[g, j, np.clip(k, 0, 40)], 0)

    def sieh(self, lage, aussehen, bild, leute=None):
        """Ein Bild in 480 × 360 auswerten. False, solange die leere Bahn nicht bekannt ist."""
        if aussehen.leer is None or not lage.laenge:
            self.bereit = False
            return False
        if lage is not self.lage or aussehen.leer is not self.leer:
            self._richte_ein(lage, aussehen.leer, aussehen.ruhe)
        x = cv2.remap(bild, self.punkte[..., 0], self.punkte[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        farbe = x.reshape(3, self.N, len(QUER), 3)
        self.grell = _summe((farbe.max(3) > 246).mean(2).astype(np.float32), -1, 1) > 1.2      # überstrahlt: Hier leuchtet ein Scheinwerfer, ob die Schienen verdeckt sind, ist nicht zu sagen
        x = cv2.cvtColor(x.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)[..., 0].reshape(3, self.N, len(QUER)) * .5
        heller, streut = x.mean(2) - self.leer_hell, x.std(2)
        heller = heller - np.median(heller)
        kegel = (_summe(heller, -2, 2) > 50) & (_summe(streut, -2, 2) < 15)      # gleichmäßig viel heller als sonst: ein Lichtkegel, kein Auto
        vorn = hinten = eng = None
        for q, (y, bv, bh, be) in self.b.items():                           # die Kamera kann um ein paar Millimeter verrutscht sein
            a = x[:, :, max(0, q):len(QUER) + min(0, q)]
            a = a - a.mean(2, keepdims=True)
            ab, aa = (a * y).sum(2), (a * a).sum(2)
            v = 1 - _summe(ab, -3, 3) / np.sqrt((_summe(aa, -3, 3) + 1.5) * (bv + 1.5))
            h = 1 - _summe(ab, -7, -4) / np.sqrt((_summe(aa, -7, -4) + 1.0) * (bh + 1.0))
            k = 1 - _summe(ab, -1, 1) / np.sqrt((_summe(aa, -1, 1) + 1.0) * (be + 1.0))
            vorn, hinten, eng = (v, h, k) if vorn is None else (np.minimum(vorn, v), np.minimum(hinten, h), np.minimum(eng, k))
        k = np.where(self.unten | self.grell, 0, eng) > np.maximum(.42, self.grund + .1)      # genauer, aber unruhiger: auf 6 cm
        k |= np.roll(k, 1, 1) & np.roll(k, -1, 1) | np.roll(k, 1, 1) & np.roll(k, -2, 1) | np.roll(k, 2, 1) & np.roll(k, -1, 1)      # Lücken bis 4 cm
        self.kern = k & ~self.unten
        self.e = np.where(self.unten, 0, np.clip((vorn - self.grund) / .45, 0, 1.5))      # 0 leer, ab etwa .6 ein Auto
        self.e = np.where(kegel, np.minimum(self.e, .8), self.e)
        self.wert = self.e - .4 * np.where(self.unten, 0, np.clip((hinten - np.roll(self.grund, 5, 1)) / .45, 0, 1.2))      # am höchsten, wo hinter dem Heck wieder Bahn zu sehen ist
        self.lang = self.zu = np.stack([self._lang(z > .5) for z in self.e])
        self.leute_da, self.verdeckt_m = False, 0.0
        if leute is not None:                                           # Beine, Arme: Was dahinter ist, sieht niemand
            z = cv2.remap(leute, self.punkte[..., 0] / 4, self.punkte[..., 1] / 4, cv2.INTER_NEAREST).reshape(3, self.N, len(QUER)).max(2) > 0
            self.leute_da = bool(z.any())
            self.verdeckt_m = float(z[:2].sum() * self.L / self.N)
            self.zu = self.lang | np.any([np.roll(z, j, 1) for j in range(-6, 7, 2)], 0)      # am Rand sieht ein Bein aus wie ein Auto
        return True

    def _lang(self, z):
        """Wo es länger als ZU am Stück verdeckt ist"""
        if not z.any():
            return z
        if z.all():
            return z
        r = -int(np.argmin(z)); z = np.roll(z, r); k = np.flatnonzero(np.diff(np.r_[0, z.astype(int), 0])); erg = np.zeros(self.N, bool)
        for von, bis in zip(k[::2], k[1::2]):
            if (bis - von) * TAKT > ZU:
                erg[max(0, von - 4):bis + 4] = True
        return np.roll(erg, -r)

    # --- Wege -----------------------------------------------------------------------------------------------------------------------------

    def weit(self, von, bis):
        """Meter von von nach bis, vorwärts, kleine Rückwärtswege negativ"""
        d = (bis - von) % 1 * self.L
        return d - self.L if d > self.L - .6 else d

    def erwarte(self, a, t, ohne):
        """(kleinster, größter) Weg in m seit der letzten Messung. ohne: seit wann es kein Gas bekommt (Zeit) oder None"""
        dt, v = t - a.gesehen, a.vs_gemessen
        if ohne is not None and t - ohne > .25:                         # rollt aus; angeschoben werden kann es trotzdem
            return -.06, v * BREMST * (1 - np.exp(-dt / BREMST)) + .08 + min(.25, .5 * dt)
        return (min(-.04, .5 * v * dt - .08) if dt < .3 else -.05), min(WEITESTE, SPITZE * dt + .08, v * dt + .08 + .6 * dt + min(2.0 * dt * dt, .9 * dt))

    def folge(self, t, autos, gas, alle=False):
        """autos: [(Platz oder None, Spur)], alle mit gleis, ms (zuletzt gemessener Ort), gesehen, vs_gemessen. Setzt neue Orte; liefert, wen es nicht mehr sieht.
        Zu jedem Auto gehören eine oder mehrere Annahmen (Spur, Ort, Tempo): Nach einer Weiche gibt es eine für jede Spur, bis die Bilder es entscheiden."""
        L, N, self.alle = self.L, self.N, alle                           # alle: Jeder Teilnehmer hat einen Namen, was sonst noch herumsteht, fährt nicht
        reglos = [(b.gleis, b.ms, b.ab) for nr, b in autos if nr is None and self._reglos(b, t)]      # steht schon lange da: ein Hindernis oder ein Fehler im Bild der leeren Bahn, aber kein bekanntes Auto
        self.fahrende = [b.ms for nr, b in autos if nr is not None and b.vs_gemessen > .1 and t - b.gesehen < 1.5]
        if self.basis is None or self.basis.shape != self.wert.shape:
            self.basis = np.zeros(self.wert.shape)
        nah = np.zeros(self.wert.shape, bool)                           # wo ein bekanntes Auto ist oder hinleuchtet
        for nr, b in autos:
            if nr is not None: nah[:, (int(b.ms * N) + np.arange(-15, 35)) % N] = True
        da = np.zeros(self.wert.shape, bool)
        for g, ort, ab in reglos:
            if t - ab > 3: da[g, (int(ort * N) + np.arange(-8, 9)) % N] = True
        neu = np.where(da, np.clip(self.wert, 0, 1.5), 0)
        self.basis = np.where(nah, self.basis, self.basis + .08 * (neu - self.basis))      # so viel sieht dort schon ohne Auto nach einem aus
        self._lerne_kegel(t, autos)
        self.phantom = self.basis > .5
        for nr, a in autos:
            h = a.annahmen
            if not h or a.stand != (a.gleis, a.s):                       # von anderer Stelle neu gesetzt
                a.annahmen = [Annahme(a.gleis, a.s, a.vs_gemessen, a.gesehen)]
            if nr not in gas or gas[nr] is not None: a.an = t               # seit wann es Gas bekommt
            for h in a.annahmen:
                h.weiter(t, gas.get(nr), L)
            self._halte_zusammen(a)
            self._verzweige(a)
        wer = {id(a): (nr, a) for nr, a in autos}
        self.wo = {k: (a.annahmen[0].gleis, a.annahmen[0].s) for k, (nr, a) in wer.items() if not (nr is None and self._reglos(a, t) and a.gleis is not None and self.phantom[a.gleis][int(a.ms * N) % N]) and (t - a.gesehen < (.9 if nr is not None and self._blind(nr, a, a.annahmen[0]) else .3))}      # vorhergesagt; auch unter der Brücke bleibt die Reihenfolge. Durch einen Lichtfleck fährt es hindurch
        self.steht = {k for k, (_, a) in wer.items() if a.vs_gemessen < .05 and t - a.gesehen < .3}
        offen, belegt, erste, self.neue = dict(wer), [], {}, []
        such = lambda nr, a, h: self._miss(nr, a, h, t, gas.get(nr), reglos, belegt)
        funde = {k: such(nr, a, a.annahmen[0]) for k, (nr, a) in wer.items()}
        davor = self._wer_ist_davor(wer, t)
        while offen:                                                    # das Deutlichste zuerst; was fährt, geht vor
            k = max([k for k in offen if davor.get(k) not in offen] or offen, key=lambda k: funde[k][0] + .15 * (offen[k][0] is not None) + .12 * (offen[k][1].vs_gemessen > .15) + .02 * min(10, offen[k][1].annahmen[0].punkte))
            nr, a = offen.pop(k)
            fund = funde[k]
            if fund[1] is not None and any(q == a.annahmen[0].gleis and abs((r - fund[1] + .5) % 1 - .5) * L < KOPF for q, r in belegt):
                fund = such(nr, a, a.annahmen[0])                       # die Stelle ist inzwischen vergeben
            erste[k] = fund
            if fund[1] is not None:
                belegt.append((a.annahmen[0].gleis, fund[1]))
                self.wo[k] = a.annahmen[0].gleis, fund[1]
        weg = []
        for a, n in self.neue:
            if not any(q == n.gleis and abs((r - n.s + .5) % 1 - .5) * L < KOPF for q, r in belegt) and not any(x.gleis == n.gleis and abs((x.s - n.s + .5) % 1 - .5) * L < .1 for x in a.annahmen):
                a.annahmen.append(n)
        for k, (nr, a) in wer.items():
            eigene = [x for x in belegt if not (erste[k][1] is not None and x == (a.annahmen[0].gleis, erste[k][1]))]
            for j, h in enumerate(a.annahmen):
                q, ort, w = erste[k] if not j else self._miss(nr, a, h, t, gas.get(nr), reglos, eigene)
                blind = ort is None and self._blind(nr, a, h)
                h.punkte = .93 * h.punkte + (min(1.1, w) - .4 * (w - q) if ort is not None else .45 if blind or h.ab is not None and self.weit(h.ab, h.s) < .1 else -.5)
                if ort is not None: h.miss(t, ort, L, w)
                if len(a.annahmen) > 1 and nr is not None and gas.get(nr) is None and h.v < .12 and any(x.v > .3 and x.gemessen > t - .1 for x in a.annahmen):
                    h.punkte -= .5                                      # was fährt, ist ein Auto; was stehen bleibt, vielleicht nur ein Fehler im Bild der leeren Bahn
                if len(a.annahmen) > 1 and nr in gas:                    # passt es dazu, was der Mac mit dem Auto macht?
                    if gas[nr] is None and t - a.an > .5 and h.v < .12 or gas[nr] is not None and t - gas[nr] > .8 and h.v > .3:
                        h.punkte -= .4
            self._waehle(a, t)
            h = a.annahmen[0]
            if h.gemessen == t:
                self._setze(a, t, h, gas.get(nr))
            elif not self._vermute(nr, a, h, t, gas.get(nr)):
                weg.append((nr, a))
            a.stand = a.gleis, a.s
        return weg

    def _lerne_kegel(self, t, autos):
        """Der Scheinwerfer eines parkenden Autos sieht im dunklen Zimmer auf der Spur davor und daneben dauerhaft aus wie ein Auto. Am 27.12.2026 blieb die
        Verfolgung dort hängen, und Rot und Weiß fuhren über ihren Startplatz hinaus. Was schon da ist, bevor ein Auto kommt, ist keins."""
        N, zeilen = self.N, lambda s, von, bis: (int(s * self.N) + np.arange(von, bis)) % self.N
        steht = {id(a): a for nr, a in autos if nr is not None and a.vs_gemessen < .05 and t - a.gesehen < .3}
        for k in [k for k in self.parkt if k not in steht]:             # fährt los: Sein Licht fährt mit
            seit, s = self.parkt.pop(k)
            if t - seit > 1: self.basis[:, zeilen(s, 4, 40)] = 0
        for k, a in steht.items():
            self.parkt[k] = self.parkt.get(k, (t, 0))[0], a.ms
        if not self.alle or any(t - a.gesehen > .3 for nr, a in autos if nr is not None) or self.leute_da:
            return
        lern = np.zeros(self.wert.shape, bool)
        for k, (seit, s) in self.parkt.items():
            if t - seit > 1: lern[:2, zeilen(s, 4, 36)] = True
        for nr, a in autos:
            if nr is None and self._reglos(a, t): continue              # stand schon da, bevor jemand kam: wohl der Lichtfleck selbst
            if a.gleis is not None: lern[a.gleis, zeilen(a.ms, -9, 10)] = False      # hier steht ein Auto
            if id(a) not in steht: lern[:, zeilen(a.ms, -25, 60)] = False      # hier fährt gleich eins
        self.basis = np.where(lern, self.basis + .08 * (np.clip(self.wert, 0, 1.5) - self.basis), self.basis)

    def _wer_ist_davor(self, wer, t):
        """{Auto: Auto davor} nach einem Aussetzer. Im selben Schlitz kann niemand überholen, solange keine Weiche dazwischenliegt: Dann sucht das vordere
        zuerst, sonst nimmt das hintere dessen Stelle (Simulation 27.12.2026, Fall 559: Die Kamera wackelte, danach hieß Weiß Rot und fuhr auf)."""
        erg, k = {}, [(i, a) for i, (nr, a) in wer.items() if nr is not None]
        for i, a in k:
            if t - a.gesehen < .15:
                continue
            vor = min(((self.weit(a.ms, b.ms), j) for j, b in k if j != i and b.gleis == a.gleis and .05 < self.weit(a.ms, b.ms) < 2.5), default=None)
            if not vor:
                continue
            b, weichen = wer[vor[1]][1], self.lage.weichen
            frei = not any(-.2 < self.weit(a.ms, w) < vor[0] + .2 for w in weichen)
            # Hat das vordere die Weiche hinter sich und steht seine Spur fest, gehört die Stelle ihm, auch wenn die Weiche dazwischenliegt. Sonst sprang Weiß
            # nach einer Bildlücke über das liegen gebliebene Hellblau hinweg und fuhr auf (Simulation 27.12.2026, Fall 915)
            fest = len(b.annahmen or ()) == 1 and not any(-.1 < self.weit(b.ms, w) < .2 for w in weichen)
            if frei or fest:
                erg[i] = vor[1]
        return erg

    def _reglos(self, a, t):
        """Steht seit mindestens 1 s da, wo es auftauchte. Der gefahrene Weg taugt dafür nicht: Das Zittern summiert sich."""
        return t - a.ab > 1 and abs((a.ms - a.geburt + .5) % 1 - .5) * self.L < .12

    def _halte_zusammen(self, a):
        """Vor der Weiche sind beide Annahmen dasselbe Auto. Am 27.12.2026 bremste Hellblau kurz davor, die zweite Annahme lief voraus und fiel weg: Es wechselte
        nach außen, galt weiter als innen, und Rot fuhr auf."""
        for h in a.annahmen:
            # Im diagonalen Schlitz verdeckt das Auto zunächst die alte Spur.
            # Solange die neue Spur keine eigene Messung hat, darf sie deshalb
            # nicht mit jedem Kamerabild Punkte verlieren (Rennen 17:52).
            x = next((x for x in a.annahmen if h.ab is not None and x is not h and x.ab is None and x.geteilt == h.ab and self.weit(h.ab, x.s) < WECHSELWEG), None)
            if x:
                h.s, h.v, h.pss, h.psv, h.pvv, h.ms, h.gemessen, h.t, h.punkte = x.s, x.v, x.pss, x.psv, x.pvv, x.ms, x.gemessen, x.t, max(h.punkte, x.punkte - .5)

    def _verzweige(self, a):
        """Hinter einer Weiche und an der Boxeneinfahrt geht es auf zwei Wegen weiter."""
        L, l = self.L, self.lage
        hier = lambda s, w: ((s - w + .5) % 1 - .5) * L
        for h in list(a.annahmen):
            if h.geteilt is not None and not -.3 < hier(h.s, h.geteilt) < .9:
                h.geteilt = None
            if h.taste is not None and hier(h.s, h.taste[0]) > .03:
                k, wechselt = a.taste, h.taste[1]                       # k: Anteil der letzten halben Sekunde, in der der Mac die Weichentaste gedrückt hat; None: fährt ein Mensch
                h.punkte -= 0 if k is None else 4 if k > .6 and not wechselt else 6 if k < .1 and wechselt else 0
                h.taste = None
            if h.gleis < 2:
                for w in l.weichen:
                    if h.geteilt != w and -.2 < hier(h.s, w) < .45 and not h.frisch:
                        h.geteilt = w
                        n = h.kopie(1 - h.gleis); n.ab = w
                        n.punkte -= .5 if a.taste is None else .3
                        h.taste, n.taste = (None, None) if a.taste is None else ((w, False), (w, True))      # Ob der Mac die Taste drückt, zählt erst über der Weiche: Am 27.12.2026 (Simulation) kam der Druck 20 cm davor
                        a.annahmen.append(n)
            if l.box:
                e0, e1, a0, a1 = l.box
                if h.gleis == 0 and a.darf_box and h.geteilt != e0 and -.1 < hier(h.s, e0) < .5 and not h.frisch:
                    h.geteilt = e0
                    n = h.kopie(2); n.punkte -= .5; a.annahmen.append(n)
                if h.gleis == 2 and hier(h.s, a0) > 0 and hier(h.s, a1) < .5 and self.unten[2][int(h.s * self.N) % self.N]:
                    h.gleis = 0                                         # wieder auf der Bahn
                if h.gleis == 2 and hier(h.s, a1) >= .5: h.gleis = 0
            h.frisch = False

    def _miss(self, nr, a, h, t, ohne, reglos, belegt):
        """(Güte, Ort oder None, Deutlichkeit) der Stelle, an der Auto a am ehesten ist, wenn Annahme h stimmt"""
        N, L, takt, gleis = self.N, self.L, self.L / self.N, h.gleis
        zurueck, vor = self.erwarte(h, t, ohne)
        if self.leute_da and h.v < .05 and (nr is None or ohne is not None and t - ohne > 1.5):
            zurueck, vor = -.05, .06                                    # Beine im Bild sehen am Rand aus wie ein Auto: Was steht, bleibt stehen, bis die Sicht frei ist
        if nr is None and self._reglos(a, t) and (self.alle or any(-1 < ((a.ms - s + .5) % 1 - .5) * L < 1 for s in self.fahrende)):
            z = ((a.geburt - h.ms + .5) % 1 - .5) * L
            zurueck, vor = z - .05, z + .05                             # gerade fährt eins daran vorbei: Was hier reglos steht, fährt nicht mit
        i0, sucht = h.ms * N, h is a.annahmen[0] and nr is not None and h.ab is None and vor > .045 and (ohne is None or t - ohne < 1.5)
        fern = 1.6 if nr is not None and ohne is None and t - a.an > .6 and h.v < .12 else .45      # bekommt Gas und steht scheinbar: Vielleicht klebt sie an einem Bein, und das Auto ist schon weiter
        orte = np.arange(int(np.floor(i0 + zurueck / takt)), int(np.ceil(i0 + (max(vor, fern) if sucht else vor) / takt)) + 1)
        w = np.where(self.lang[gleis][orte % N], -1, self.wert[gleis][orte % N] - .3 * self.zu[gleis][orte % N])      # neben Beinen ist es unsicherer, aber nicht unmöglich
        nah = lambda s, m: np.abs(((orte / N - s + .5) % 1 - .5) * L) < m
        for k, (g, s) in self.wo.items():
            if k != id(a) and g < 2 and gleis < 2 and g != gleis:       # ein hohes Auto auf der Nachbarspur verdeckt im Bild auch hier etwas
                w = w - .15 * nah(s, .15) - SCHATTEN * np.minimum(.5, self._verschattet(g, s, orte % N))
        for g, s in belegt:
            if g == gleis:                                              # gleich davor verdeckt noch dessen Schnauze, und dort liegt sein Licht
                d = ((orte / N - s + .5) % 1 - .5) * L
                w = np.where(np.abs(d) < KOPF, -1, w - (.5 if nr is not None and ohne is None else 0) * ((d > 0) & (d < .21)))
        if h.ab is not None: w = np.where(((orte / N - h.ab + .5) % 1 - .5) * L < .0, -1, w)
        if nr is not None:                                              # Es zählt nur, was dort mehr verdeckt ist als ohne Auto. Verboten ist die Stelle nicht: Am 27.12.2026 galt
            w = w - self.basis[gleis][orte % N]                         # die hintere Hälfte von Rot als Geist, Rot war darin unsichtbar und fuhr in Weiß
        for k, (g, s) in self.wo.items():                               # nicht durch ein anderes hindurch
            if k != id(a) and g == gleis:
                d = self.weit(h.ms, s)
                if .06 < d < vor + .05: w = np.where((orte - i0) * takt > d - (.11 if d > .25 and k in self.steht else -.02), -1, w)      # und auf ein stehendes nicht drauf: Dort sieht dessen Heck aus wie das gesuchte
        abstand = (orte - i0) * takt - self.weit(h.ms, h.s)
        gut = w - np.minimum(1.5, .13 * abstand ** 2 / (h.pss + UNRUHE ** 2))
        noetig = max(SICHER, min(.6, .45 * h.klar) if h.v > .3 or nr is not None and ohne is None else 0) + .35 * np.clip((np.abs(abstand) - .15) / .3, 0, 1)      # weit weg von dort, wo es sein müsste, zählt nur etwas Deutliches
        j = int(np.argmax(np.where((w > noetig) & ((orte - i0) * takt < vor + takt), gut, -9)))
        if sucht and len(a.annahmen) < 4:      # weiter vorn etwas ebenso Deutliches? Vielleicht ist es das
            weiter = np.where((np.abs(orte - orte[j]) * takt > .12) & (np.abs(abstand) < fern), w, -1); m = int(np.argmax(weiter))
            if weiter[m] > NEU and weiter[m] > w[j] - .7 and not any(x.gleis == gleis and abs((x.s - orte[m] / N + .5) % 1 - .5) * L < .12 for x in a.annahmen):
                n = h.kopie(gleis)
                n.s = n.ms = orte[m] / N % 1; n.pss, n.psv, n.pvv, n.punkte, n.gemessen = UNRUHE ** 2, 0.0, .5, h.punkte - 4, t
                self.neue.append((a, n))
        if w[j] <= noetig[j] or gut[j] < -.2:
            return -1.0, None, 0.0
        i = int(orte[j]); um = np.arange(i - 2, i + 3); z = np.clip(self.wert[gleis][um % N] - .5 * w[j], 0, None)
        return float(gut[j]), float(((z * um).sum() / z.sum() if z.sum() > 0 else i) / N % 1), float(w[j])

    def _waehle(self, a, t):
        """Die beste Annahme nach vorn; aussichtslose und doppelte fallen weg"""
        h = a.annahmen
        if len(h) > 1:
            beste = max(h, key=lambda x: x.punkte + .5 * (x is h[0]) - 99 * (x.ab is not None and x is not h[0] and any(y.ab is None for y in h) and self.weit(x.ab, x.s) < 0))
            rest = [x for x in h if x is not beste and x.punkte > beste.punkte - 5 and not (x.gleis == beste.gleis and abs((x.s - beste.s + .5) % 1 - .5) * self.L < .12)]
            a.annahmen = [beste, *sorted(rest, key=lambda x: -x.punkte)[:2]]

    def _setze(self, a, t, h, ohne):
        l, s, gleis = self.lage, h.s, h.gleis
        ruht = ohne is not None and t - ohne > .8
        if ruht and gleis == a.gleis and abs(self.weit(a.s, s)) < .035 and t - a.gesehen < .5:     # steht: nicht mit dem Bildrauschen zittern
            s = h.s = a.s
        k = int(s * len(l.s)) % len(l.s)
        x, y = (float(v) for v in l.schlitze[gleis, k])
        a.folge(t, x, y, s, float(l.spuren[gleis, k]))
        a.x, a.y, a.quer = x, y, float(l.spuren[gleis, k])
        a.gleis, a.spur, a.ms, a.gesehen, a.fehlt, a.daneben = gleis, (1, -1, 1)[gleis], s, t, 0.0, None
        a.vs = max(0.0, h.v) / self.L
        if ruht and a.vs * self.L < .08: a.vs = h.v = 0.0
        if ruht and a.vs and t - ohne > 1.2:                            # ohne Gas und seit 0,6 s auf der Stelle: steht, auch wenn der Filter noch ein Resttempo führt
            alt = next((w for w in reversed(a.weg) if t - w[0] > .6), None)
            if alt and abs(self.weit(alt[3], s)) < .06: a.vs = h.v = 0.0
        a.vs_gemessen, a.gross, a.echt, a.sah = a.vs * self.L, 1.0, 1.0, 3.0
        a.menge += .1 * (float(self.e[gleis, (int(s * self.N) + np.arange(-6, 7)) % self.N].sum()) - a.menge)

    def _blind(self, nr, a, h):
        """Ist die Stelle, an der es sein müsste, gerade verdeckt?"""
        N = self.N; k = (int(h.s * N) + np.arange(-3, 4)) % N
        blind = self.unten[h.gleis][k] | self.zu[h.gleis][k]
        if nr is not None: blind = blind | self.phantom[h.gleis][k]
        for j, (g, s) in self.wo.items():
            if j != id(a) and g != h.gleis and g < 2:                     # hinter einem Auto auf der Nachbarspur
                blind = blind | (self._verschattet(g, s, k) > .3)
        return bool(blind.any())

    def _vermute(self, nr, a, h, t, ohne):
        """Gerade nicht zu sehen: unter der Brücke, hinter Beinen, oder ist es weg? False, wenn es nicht mehr auf der Bahn ist."""
        N, takt, dt, g = self.N, self.L / self.N, t - h.gemessen, h.gleis
        vor = self.erwarte(h, t, ohne)[1]
        if ohne is not None and t - ohne > 1.2: a.vs = h.v = 0.0            # ohne Gas ist es längst ausgerollt, auch wenn es gerade niemand sieht
        i0 = int(h.ms * N); k = (i0 + np.arange(-3, max(4, int(np.ceil(min(vor, 2.0) / takt)) + 4))) % N
        blind = self.unten[g][k] | self.zu[g][k]
        if nr is None:
            unter = a.gefahren * self.L > .1 and self.unten[g][(i0 + np.arange(-12, 13)) % N].any()      # es fuhr eben und steht jetzt wohl unter der Brücke
            if dt > .6 and not blind[:7].any() and not (unter and dt < 40): return False              # ohne Namen wird nur gewartet, wenn jemand davorsteht
        else: blind = blind | self.phantom[g][k]
        for j, (q, s) in self.wo.items():                                # hinter einem Auto auf der Nachbarspur
            if j != id(a) and q != g and q < 2:
                blind = blind | (self._verschattet(q, s, k) > .3)
        soll = max(0.0, self.weit(h.ms, h.s))
        for j, (q, s) in self.wo.items():                                # auch unsichtbar fährt es nicht durch ein anderes hindurch
            if j != id(a) and q == g and .04 < self.weit(h.ms, s) < 2:
                soll = min(soll, max(0.0, self.weit(h.ms, s) - .13))
        if blind.any() and 3 + int(soll / takt) >= int(np.flatnonzero(blind)[0]) - 3:
            letzte = int(np.flatnonzero(blind)[-1])                       # weiter als bis zum Ende der verdeckten Stelle wäre es zu sehen
            ort = min(soll, max(0.0, (letzte - 3) * takt))
            if self.zu[g][k].any(): ort = min(ort, .6 * h.vs_gemessen + .1)      # hinter Beinen bleibt es eher stehen, als dass es weit weiterfährt
            if dt < 6 or self.zu[g][k].any() and dt < 20 or ohne is not None and t - ohne > 1 and self.unten[g][k[:12]].any() and dt < 240:      # ohne Gas kommt es unter der Brücke nicht weg
                h.s = a.s = (h.ms + ort / self.L) % 1
                a.gleis, a.spur = g, (1, -1, 1)[g]
                if ort < soll - .3: a.vs = 0.0
                a.t, a.fehlt, a.zuletzt_da = t, 0.0, t
                j = int(a.s * len(self.lage.s)) % len(self.lage.s); a.x, a.y = (float(v) for v in self.lage.schlitze[g, j]); a.quer = float(self.lage.spuren[g, j])
                return True
        if dt > .5: h.s = h.ms                                           # an einer freien Stelle nicht zu sehen: nicht weiter raten
        a.fehlt = getattr(a, 'fehlt', 0.0) + min(.1, t - getattr(a, 'zuletzt_da', t - .04)); a.zuletzt_da = t
        if a.fehlt > UNSICHTBAR:
            a.daneben = a.daneben or t
            return a.fehlt < UNSICHTBAR + .5
        return True

    def kein_geist(self, orte):
        """orte: [(Spur, Ort)] von Autos, die gerade ihren Namen bekommen. Solange sie keinen hatten, sahen sie aus wie Fehler im Bild der leeren Bahn."""
        for g, s in orte:
            if self.basis is not None and self.basis.shape[1] == self.N:
                self.basis[:, (int(s * self.N) + np.arange(-12, 13)) % self.N] = 0
                self.phantom = self.basis > .5

    def ein_auto(self, g, r, i):
        """Gehören diese beiden Stellen (Nummern) auf Spur g zu einem Auto? Zwei Autos hintereinander verdecken deutlich mehr, als eins hier verdecken kann, oder dazwischen ist eine Lücke."""
        N, takt = self.N, self.L / self.N
        d = (i - r + N // 2) % N - N // 2
        if abs(d) > 12:
            return False
        k = self.kern[g, (r + np.arange(-22, 23)) % N]; a, b = 22 + min(0, d), 22 + max(0, d)
        if not k[a:b + 1].all():
            return abs(d) < 7                                           # sonst ist dazwischen eine Lücke
        while a > 0 and k[a - 1]: a -= 1
        while b < 44 and k[b + 1]: b += 1
        return (b - a + 1) * takt < self.eigen[g, (r - 22 + (a + b) // 2 + np.arange(-2, 3)) % N].max() + EIN_AUTO

    def freie(self, autos, t, alle=False, fehlt=False):
        """[(Ort, Spur)]: Autos, die noch keiner verfolgt. fehlt: Ein Teilnehmer ist verschwunden, dann wird auch dicht vor und hinter den anderen gesucht. Ein Auto verdeckt 14 bis 18 cm am Stück; ist es länger, stehen dort mehrere hintereinander."""
        N, takt, z = self.N, self.L / self.N, self.kern & ~self.zu
        if fehlt:                                                       # wo das verschwundene zuletzt war, darf es wieder auftauchen
            autos = [(nr, a) for nr, a in autos if nr is None or t - a.gesehen < .4]
        for nr, a in autos:
            i = int(round(a.s * N)); faehrt = not fehlt and nr is not None and (a.vs_gemessen > .1 or t - a.gesehen > .1)
            for g in (0, 1, 2):
                um = np.arange(-14, 15) if g == a.gleis and faehrt else np.arange(-6, 7) if g == a.gleis else np.arange(-5, 6)      # dicht neben einem, das fährt, ist kein zweites
                z[g, (i + um) % N] = False
            if a.gleis < 2: z[1 - a.gleis, (i + np.arange(-20, 21)) % N] &= self._wirft(a.gleis, i) < SCHATTIG
        erlaubt, gut = z | ~self.kern & ~self.zu, []                       # wo gesucht wird
        for nr, a in autos:
            i = int(round(a.s * N)); weit = 14 if not fehlt and nr is not None and (a.vs_gemessen > .1 or t - a.gesehen > .1) else 6
            if alle and nr is not None: z[:, (i + np.arange(-25, 26)) % N] = False      # alle Teilnehmer sind da: Dicht daneben kann nichts Neues sein
            erlaubt[a.gleis, (i + np.arange(-weit, weit + 1)) % N] = False
            if a.gleis < 2: erlaubt[1 - a.gleis, (i + np.arange(-20, 21)) % N] &= self._wirft(a.gleis, i) < SCHATTIG

        for nr, a in autos:                                             # dort könnte ein bekanntes gerade sein
            for h in (a.annahmen or ())[1:] if nr is not None and not fehlt else ():
                um = (int(round(h.s * N)) + np.arange(-14, 15)) % N
                z[h.gleis, um] = erlaubt[h.gleis, um] = False

        def eins(g, i):
            return any(self.ein_auto(g, r, int(i)) for r in [*(int(round(a.s * N)) for _, a in autos if a.gleis == g), *(int(round(s * N)) for s, q in gut if q == g)])

        def nimm(g, i, w):
            """Auto auf Spur g um Zeile i: Daneben und in seinem Schatten steht kein zweites"""
            gut.append((float(i / N % 1), g))
            um = np.arange(int(i) - 6, int(i) + 7) % N
            erlaubt[g, um] = z[g, um] = False
            if g < 2:
                um = (int(i) + np.arange(-20, 21)) % N; frei = self._wirft(g, int(i)) < SCHATTIG
                erlaubt[1 - g, um] &= frei; z[1 - g, um] &= frei
        ganz, viel = self.kern & ~self.zu, lambda g, i: float(self.e[g, (int(i) + np.arange(-6, 7)) % N].sum())
        for _ in range(0 if alle else 8):                                              # das Deutlichste zuerst: hinten ist wieder Bahn zu sehen, und auf der ganzen Länge ist etwas im Weg
            w = np.where(erlaubt & (self.e > .75), self.wert, 0)
            g, i = np.unravel_index(int(np.argmax(w)), w.shape)
            if w[g, i] < NEU:
                break
            um = (i + np.arange(-4, 5)) % N
            j = next((j for j, (s, q) in enumerate(gut) if q == g and self.ein_auto(g, int(round(s * N)), int(i))), None)
            if j is not None and self.kern[g, um].sum() >= 3 and viel(g, i) > 1.25 * viel(g, int(round(gut[j][0] * N))):
                gut[j] = float(i / N % 1), g                            # zwei deutliche Stellen an einem langen Auto: Es zählt die, an der mehr Auto zu sehen ist (Weiß in der Kurve, 26.12.2026)
            vor = next((j for j in range(1, 15) if any(q == g and int(r * N) == (i - j) % N for r, q in [*gut, *((a.s, a.gleis) for _, a in autos)])), None)      # knapp vor einem anderen: Ist das nur dessen Licht?
            if self.kern[g, um].sum() >= 3 and not eins(g, i) and (vor is None or fehlt or not ganz[g, (i - np.arange(0, vor)) % N].all()):
                nimm(g, i, w[g, i])
            else:
                erlaubt[g, (i + np.arange(-2, 3)) % N] = False
        for g in (0, 1, 2):
            for von, lang in self._stuecke(z[g]):
                if lang < 5 or lang * takt > ZU:
                    continue
                n = 1 if lang <= 12 else int(round(lang / 8.0))
                for j in range(n):
                    i = von + (j + .5) * lang / n - .5
                    dahinter = any(q == g and 0 < (i - r * N) % N < 18 for r, q in [*gut, *((a.s, a.gleis) for _, a in autos)])      # dann ist es wohl dessen Licht
                    if z[g, int(i) % N] and not eins(g, i) and not (dahinter and self.wert[g, (int(i) + np.arange(-4, 5)) % N].max() < NEU): nimm(g, i, 0)
        return gut

    def sicher_leer(self, t, autos, alle):
        """[Spur, Ort]: Hier sieht es noch nach einem Auto aus, aber es kann keins da sein: Gerade ist eins durchgefahren oder von dort losgefahren, und
        durch ein anderes kann keins hindurch. alle: Alle Teilnehmer sind woanders zu sehen. Dann stimmt das gemerkte Bild der leeren Bahn nicht."""
        N, L, erg = self.N, self.L, np.zeros((3, self.N), bool)
        for nr, a in autos:
            if a.gesehen != t or nr is None and a.gefahren * L < .6:
                continue
            v = a.verlauf = getattr(a, 'verlauf', None) or collections.deque(maxlen=70)
            if v and v[-1][1] == a.gleis and abs(self.weit(v[-1][2], a.ms)) < .02:
                v[-1] = t, a.gleis, v[-1][2]
            else:
                v.append((t, a.gleis, a.ms))
            if a.vs_gemessen < .2:
                continue
            for (t1, g1, s1), (t2, g2, s2) in zip(v, list(v)[1:]):
                d = self.weit(s1, s2)
                if g1 != g2 or not 0 <= d < .35 or t2 - t1 > 1 or not .45 < self.weit(s2, a.ms) < 1.5:
                    continue
                erg[g1, np.arange(int(s1 * N) - 5, int(s1 * N) + int(d / L * N) + 6) % N] = True
        if alle:                                                        # was dann noch reglos dasteht, ist keins
            for nr, b in autos:
                if nr is None and self._reglos(b, t - .5):
                    erg[b.gleis, (int(b.ms * N) + np.arange(-7, 8)) % N] = True
        for nr, a in autos:                                             # nicht, wo gerade ein anderes ist oder hinleuchtet
            if nr is not None or not self._reglos(a, t):
                erg[:, (int(a.s * N) + np.arange(-12, 30)) % N] = False
        erg &= ~self.unten & ~self.zu & ~self.grell
        stark = erg & (self.e > .25)
        return erg & np.any([np.roll(stark, j, 1) for j in range(-6, 7)], 0)      # gleich die ganze Stelle, sonst bleibt ein Rand übrig

    def _stuecke(self, z):
        """[(erste Zeile, Länge)] der zusammenhängenden Stücke ringsherum"""
        if not z.any() or z.all():
            return []
        r = int(np.argmin(z)); k = np.flatnonzero(np.diff(np.r_[0, np.roll(z, -r).astype(int), 0]))
        return [(int(von + r) % self.N, int(bis - von)) for von, bis in zip(k[::2], k[1::2])]


class Leute:
    """Findet Menschen im Bild: große Flächen, die anders aussehen als sonst. Arbeitet mit einem Viertel der Auflösung."""
    RUHIG = 100                                                         # so viele Bilder ohne Änderung, bis etwas zum Hintergrund gehört. Führt das Netz, sind es mehr: Auch wer still dasteht, verdeckt Autos
    ANDERS, GROSS = 16, .025                                            # Helligkeitsunterschied; Anteil am Bild. Der größte Lichtkegel hatte 1,2 %, Beine 6 bis 20 %

    def __init__(self):
        self.grund = self.letztes = self.ruhig = self.davor = self.lage = self.vorher = self.farbe = None
        self.bahn = np.zeros((90, 120), bool)

    def _ist_licht(self, wo, g, blau):
        """Scheinwerfer an Wand oder Boden machen die Fläche nur heller, und zwar bläulich. Ein Bein ist meist dunkler, eine Hand oder ein heller Ärmel nicht
        blau. Am 27.12.2026 hielten im dunklen Zimmer alle Autos 37 Mal an, weil das Licht von Hellblau als Mensch galt."""
        return (g[wo] > self.grund[wo]).mean() > .85 and (blau[wo] - self.farbe[wo]).mean() > 0

    def nimm(self, bild, lage=None):
        """Maske in 120 × 90 oder None"""
        if lage is not None and lage is not self.lage:
            self.lage, m = lage, np.zeros((90, 120), np.uint8)
            for g in (0, 1, 2): cv2.polylines(m, [np.round(lage.schlitze[g] / 4).astype(np.int32)], True, 1, 5)
            self.bahn = m > 0
        klein = cv2.resize(bild, (120, 90), interpolation=cv2.INTER_AREA); g = cv2.cvtColor(klein, cv2.COLOR_BGR2GRAY).astype(np.float32)
        blau = klein[..., 0].astype(np.float32) - klein[..., 2]
        if self.grund is None:
            self.grund, self.letztes, self.ruhig, self.vorher, self.farbe = g, g, np.zeros(g.shape, np.int32), g.copy(), blau
            return None
        self.ruhig = np.where(np.abs(g - self.letztes) < 6, self.ruhig + 1, 0)
        self.letztes += .2 * (g - self.letztes)
        neu = self.ruhig > self.RUHIG                                   # steht seit 4 s so da: gehört jetzt dazu, Menschen bewegen sich
        self.vorher = np.where(self.ruhig == self.RUHIG + 1, self.grund, self.vorher)      # so sah es aus, bevor etwas stehen blieb, etwa ein Scheinwerfer an der Wand
        self.grund = np.where(neu, self.grund + .1 * (g - self.grund), self.grund)
        self.grund = np.where((np.abs(g - self.grund) > self.ANDERS) & (np.abs(g - self.vorher) < .6 * self.ANDERS), self.vorher, self.grund)      # es ist wieder weg
        anders = np.abs(g - self.grund) > self.ANDERS
        if self.davor is not None and (np.abs(g - self.davor) > self.ANDERS).mean() < anders.mean():
            self.grund, self.davor = self.davor, None                   # wieder wie zuvor
            anders = np.abs(g - self.grund) > self.ANDERS
        if anders.mean() > .6:                                          # Licht an oder aus, Kamera verrückt
            self.grund, self.davor, self.vorher, self.farbe = g, self.grund, g.copy(), blau
            return None
        self.grund += np.where(anders, .0015, .03) * (g - self.grund)
        self.farbe += np.where(anders, .0015, .03) * (blau - self.farbe)
        if anders.mean() < self.GROSS:
            return None
        n, m, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(anders.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)))
        k = [j for j in range(1, n) if st[j, 4] > self.GROSS * g.size and ((m == j) & ~self.bahn).sum() > max(.6 * self.GROSS * g.size, .4 * st[j, 4])]      # auf der Bahn sind es Autos mit ihrem Licht
        k = [j for j in k if not self._ist_licht(m == j, g, blau)]
        return cv2.dilate(np.isin(m, k).astype(np.uint8), np.ones((3, 3), np.uint8)) if k else None


def ruest_aus(a, gleis, t):
    """Einer Spur (auge.Spur) mitgeben, was die Verfolgung am Schlitz braucht"""
    a.gleis, a.ms, a.gesehen, a.vs_gemessen, a.fehlt, a.zuletzt_da, a.darf_box, a.taste, a.annahmen, a.stand, a.an, a.geburt, a.menge = gleis, a.s, t, 0.0, 0.0, t, True, None, None, None, t, a.s, 4.0      # menge: wie viel es auf ganzer Autolänge verdeckt; Autos 5 bis 17, Geister 1 bis 5 (27.12.2026)
    return a
