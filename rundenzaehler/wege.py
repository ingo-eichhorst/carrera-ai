"""Wege an den Start (Wunsch vom 27.12.2026): Die Bahn ist ein Graph aus Innenspur, Außenspur, Boxengasse und Weichen. Bevor ein Auto losfährt, steht
sein ganzer Weg fest, an allen stehenden Autos vorbei, und es fährt immer nur eins. Steht eins im Weg, fährt es zuerst.
Spuren: 1 innen, -1 außen, 2 Boxengasse. Orte: 0 bis 1 auf der Runde. Alles rechnet nur, hier fährt nichts."""
import heapq

AUTO = .15                                                              # so weit (m) sind zwei Mitten auf einer Spur mindestens auseinander
GENAU, STEHT_DORT = .12, .15                                            # so nah (m) fährt es an seinen Platz heran (ki.py); so weit daneben gilt es noch als angekommen
ABSTAND = .22                                                           # so weit bleibt sie hinter einem stehenden Auto
VOR_WEICHE, NACH_WEICHE = .30, .45                                      # so viel Anlauf braucht der Spurwechsel; so weit dahinter muss drüben frei sein
HERAUS = .42                                                            # und so weit die eigene Spur, sonst streift es beim Hinüberfahren das Auto, das dort steht
JE_FAHRT, JE_WECHSEL, DURCH_BOX = 3.0, .6, 6.0                          # Kosten in Metern: lieber wenige Fahrten, wenige Wechsel, und durch die Boxengasse nur zur Not


class Netz:
    def __init__(self, laenge, weichen, box=None):
        """box: (Einfahrt, Beginn, Ende, Ausfahrt) der Boxengasse oder None"""
        self.L, self.weichen, self.box = laenge, sorted(weichen), box

    def weg(self, von, nach, andere):
        """Billigster Weg von (Ort, Spur) nach (Ort, Spur), ohne durch eins der anderen [(Ort, Spur)] zu fahren.
        (Meter, [(Ort der Weiche, Spur danach), …], Kosten) oder None. Spur 2 in der Liste heißt: in die Boxengasse."""
        L = self.L
        vor = lambda s: (s - von[0]) % 1 * L
        ziel = vor(nach[0])
        if (ziel > L - STEHT_DORT or ziel < STEHT_DORT) and nach[1] == von[1]:
            return 0.0, [], 0.0                                         # steht schon dort
        stellen = sorted((vor(w) + r * L, w) for w in [*self.weichen, *(self.box[::3] if self.box else ())] for r in (0, 1))
        im_weg = {g: sorted(vor(s) + r * L for s, q in andere if q == g for r in (-1, 0, 1, 2)) for g in (1, -1, 2)}
        offen, beste = [(0.0, 0.0, von[1], 0, ())], None
        while offen:
            kosten, x, spur, i, wahl = heapq.heappop(offen)
            if beste and kosten >= beste[2]:
                break
            ende, w = stellen[i] if i < len(stellen) else (2 * L, None)
            stoppt = next((h for h in im_weg[spur] if h > x - (AUTO - .02 if x else -.01)), 9e9)      # das nächste Auto voraus
            for z in (ziel, ziel + L):
                if spur == nach[1] and x <= z <= ende and z + AUTO < stoppt:
                    k = kosten + z - x
                    if not beste or k < beste[2]:
                        beste = z, list(wahl), k
            if w is None or stoppt < ende + AUTO:
                continue
            weiter = [(spur, 0.0)]
            if self.box and w == self.box[0]:
                if spur == 1 and ende > VOR_WEICHE: weiter.append((2, DURCH_BOX))
            elif self.box and w == self.box[3]:
                if spur == 2: weiter = [(1, 0.0)]
            elif spur != 2 and ende > VOR_WEICHE:
                weiter.append((-spur, JE_WECHSEL))
            for neu, mehr in weiter:
                if neu != spur and w in self.weichen and stoppt < ende + HERAUS:
                    continue
                if neu != spur and any(ende - AUTO < h < ende + NACH_WEICHE for h in im_weg[neu]):
                    continue                                            # drüben steht eins
                heapq.heappush(offen, (kosten + ende - x + mehr, ende, neu, i + 1, wahl if neu == spur else (*wahl, (w, neu))))
        return beste

    def plan(self, orte, plaetze, parken=(), fest=(), genau=STEHT_DORT):
        """In welcher Reihenfolge und wohin? orte: {Auto: (Ort, Spur)}, plaetze: [(Ort, Spur)], vorn zuerst. parken: Stellen, an denen eins notfalls
        kurz zur Seite fährt. fest: [(Ort, Spur)] von Autos, die hier niemand steuert. Liefert [(Auto, Ziel), …] oder None, wenn es nicht geht."""
        autos, n = sorted(orte), len(orte)
        ziele = list(plaetze[:n])
        for stellen in ((), tuple(parken)):
            orte_ = [*ziele, *stellen]                                   # Nummer 0…n-1: Startplätze, danach Parkstellen; -1: wo es jetzt steht
            nah = lambda p, q: p[1] == q[1] and abs((p[0] - q[0] + .5) % 1 - .5) * self.L < genau
            steht = {}                                                  # Platz -> Auto: je Platz nur eins, das nächste (zwei Stoßstange an Stoßstange sind beide nah dran)
            for k, z in enumerate(ziele):
                k_ = [a for a in autos if nah(orte[a], z) and a not in steht.values()]
                if k_: steht[k] = min(k_, key=lambda a: abs((orte[a][0] - z[0] + .5) % 1 - .5))
            anfang = tuple(next((k for k, b in steht.items() if b == a), -1) for a in autos)
            wo = lambda k, a: orte[a] if k < 0 or k == anfang[autos.index(a)] else orte_[k]      # wer schon richtig steht, steht vielleicht ein paar Zentimeter daneben
            offen, gut, gemerkt = [(0.0, 0, anfang, ())], {anfang: 0.0}, {}
            lauf = 0
            while offen:
                kosten, _, stand, zuege = heapq.heappop(offen)
                if kosten > gut.get(stand, 9e9):
                    continue
                if all(0 <= k < n for k in stand):
                    return [(a, orte_[k]) for a, k in zuege]
                lauf += 1
                if lauf > 4000:
                    break
                for i, a in enumerate(autos):
                    if 0 <= stand[i] < n and all(stand[j] >= 0 for j in range(n)):
                        continue
                    andere = tuple(sorted([wo(k, b) for j, (b, k) in enumerate(zip(autos, stand)) if j != i] + list(fest)))
                    for k in range(len(orte_)):
                        if k in stand or any(nah(orte_[k], o) or o[1] == orte_[k][1] and abs((o[0] - orte_[k][0] + .5) % 1 - .5) * self.L < ABSTAND for o in andere):
                            continue
                        s = (wo(stand[i], a), k, andere)
                        if s not in gemerkt: gemerkt[s] = self.weg(s[0], orte_[k], andere)
                        w = gemerkt[s]
                        if w is None:
                            continue
                        neu, c = (*stand[:i], k, *stand[i + 1:]), kosten + w[2] + JE_FAHRT
                        if c < gut.get(neu, 9e9) - 1e-9:
                            gut[neu] = c
                            heapq.heappush(offen, (c, lauf * 100 + i * 20 + k, neu, (*zuege, (a, k))))
        return None
