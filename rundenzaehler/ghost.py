"""Ghostcar der Control Unit (Nummer 7): Tempo stellen und messen, wie schnell es je Stufe fährt.

Die Control Unit kennt je Auto ein Grundtempo von 0 bis 15 (an ihren Tasten 10 Stufen). Ob das Ghostcar während der Fahrt
darauf reagiert, sagt die Anleitung nicht; das klärt der Tempotest.
"""
import statistics
import time

NR = 7
STUFEN = (7, 9, 11, 13, 15)     # Tempotest, von langsam nach schnell: So fällt ein Abflug als Letztes auf
WIRKUNG = 0.05                  # so viel schneller müssen die hohen Stufen im Mittel sein als die niedrigen
STILLSTAND_S = 25               # so lange ohne Überfahrt: Auto steht oder ist abgeflogen


class Ghost:
    def __init__(self, sende, melde, uhr=time.monotonic):
        self.sende, self.melde, self.uhr = sende, melde, uhr
        self.stufe = None       # zuletzt gesendet; None = wie von Hand programmiert
        self.messung = {}       # Stufe -> Rundenzeit in ms, None = kam nicht herum
        self.schritt = None     # laufender Test: Index in STUFEN
        self.fertig = False     # Messung vollständig
        self.bei_ende = lambda messung: None

    @property
    def testet(self):
        return self.schritt is not None

    @property
    def wirkt(self):
        """True/False nach einem Test mit mindestens zwei Zeiten, sonst None.

        Verglichen werden die niedrigen mit den hohen Stufen. Der größte Unterschied allein taugt nicht: Runden schwanken
        auch bei gleichem Tempo um mehrere Prozent.
        """
        z = [t for _, t in sorted(self.messung.items()) if t]
        if self.testet or len(z) < 2:
            return None
        n = len(z) // 2
        return statistics.mean(z[:n]) / statistics.mean(z[-n:]) - 1 >= WIRKUNG

    def setze(self, stufe):
        if isinstance(stufe, bool) or not isinstance(stufe, int) or not 1 <= stufe <= 15:
            raise ValueError('Tempo muss zwischen 1 und 15 liegen')
        self.stufe = stufe
        self.sende(stufe)

    # ---- Tempotest ----

    def starte(self, letzte_zeiten):
        if self.testet:
            raise ValueError('Der Tempotest läuft schon')
        if not letzte_zeiten:
            raise ValueError('Das Ghostcar muss erst eine ganze Runde fahren')
        self.vorher = statistics.median(letzte_zeiten[-3:])
        self.messung, self.fertig = {}, False
        self.melde('info', 'Tempotest läuft, bitte nur zuschauen', 'Tempotest')
        self._gehe_zu(0)

    def _gehe_zu(self, schritt):
        self.schritt, self.ueberspringen, self.seit = schritt, 1, self.uhr()
        self.setze(STUFEN[schritt])

    def runde(self, zeit_ms):
        """Eine Runde des Ghostcars. Die erste nach einem Wechsel enthält beide Tempi und zählt nicht."""
        if not self.testet:
            return
        self.seit = self.uhr()
        if self.ueberspringen:
            self.ueberspringen -= 1
            return
        self.messung[STUFEN[self.schritt]] = zeit_ms
        self._weiter()

    def _weiter(self):
        if self.schritt + 1 < len(STUFEN):
            self._gehe_zu(self.schritt + 1)
        else:
            self._ende()

    def takt(self, strom=True):
        if not self.testet:
            return
        if not strom:                                   # Ampel an: Alle stehen, das ist kein Abflug
            self.seit = self.uhr()
        elif self.uhr() - self.seit > STILLSTAND_S:
            stufe = STUFEN[self.schritt]
            self.messung[stufe] = None
            if any(self.messung.values()):              # langsamer ging es noch: vermutlich abgeflogen
                self.melde('warnung', 'Ghostcar kommt bei Tempo %d nicht herum. Ist es abgeflogen?' % stufe,
                           'Ghostcar fehlt')
                self._ende()
            else:                                       # zu langsam zum Fahren
                self._weiter()

    def _ende(self):
        self.schritt, self.fertig = None, True
        gut = {s: t for s, t in self.messung.items() if t}
        if gut:                                         # wieder so schnell wie vor dem Test
            self.setze(min(gut, key=lambda s: (abs(gut[s] - self.vorher), s)))
        if self.wirkt:
            self.melde('info', 'Tempotest fertig: Das Ghostcar reagiert', 'Tempotest fertig. Das Ghostcar reagiert.')
        elif self.wirkt is False:
            self.melde('info', 'Tempotest fertig: Das Tempo ändert sich nicht', 'Tempotest fertig. Keine Wirkung.')
        else:
            self.melde('warnung', 'Tempotest ohne Ergebnis', None)
        self.bei_ende(self.messung)

    def abbruch(self):
        """Test beenden, ohne zu werten; zurück zum langsamsten Tempo, das sicher lief."""
        if not self.testet:
            return
        self.schritt = None
        gut = [s for s, t in self.messung.items() if t]
        if gut:
            self.setze(min(gut))
        self.melde('info', 'Tempotest abgebrochen')

    def stand(self):
        return {'stufe': self.stufe, 'testet': self.testet, 'schritt': self.schritt, 'schritte': len(STUFEN),
                'wirkt': self.wirkt, 'messung': [{'stufe': s, 'ms': t} for s, t in sorted(self.messung.items())]}
