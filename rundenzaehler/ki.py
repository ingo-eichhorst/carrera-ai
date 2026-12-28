"""KI-Fahrer für ein Auto an einem virtuellen Regler. Reine Logik: bekommt Überfahrten und die Uhr, liefert Gas und Weichentaste.

Ohne Kamera sieht die KI ihr Auto nur an der Zähllinie. Sie fährt mit gleichmäßigem Gas, tastet sich Runde für Runde an die gewünschte
Rundenzeit heran und merkt sich, bei welchem Gas das Auto abgeflogen ist. Wo es zwischendurch steckt, schätzt sie aus der letzten
Rundenzeit. Mit Kamera (auge.py) kennt sie den Ort und merkt nach gut einer Sekunde, wenn das Auto stehen geblieben ist.

Hat die Kamera auch den Streckenplan erkannt, fährt die KI nach einem Tempoprofil (plan.Profil): in jeder Kurve so schnell, wie es der
Radius erlaubt, davor gebremst, auf Geraden schneller. Sie misst dabei, wie schnell dieses Auto bei welcher Gasstufe fährt.

Autos sind verschieden schnell: Am 25.12.2026 fuhr eins mit Gasstufe 3 schon 6,2 s je Runde, ein anderes brauchte mit Stufe 5 noch 14 s.
Die KI beginnt deshalb mit wenig Gas und legt nach, wenn sich nichts tut. Die Bahn kennt nur 16 Gasstufen; Werte dazwischen
entstehen durch schnellen Wechsel zwischen zwei Stufen.
"""
import collections
import random

import wege

ANFANG = 24                     # Gas 0–127, je 8 sind eine Stufe
KLEINSTES, GROESSTES = 10, 110
ANSCHUB, ANSCHUB_BIS = 8, 48    # so viel mehr Gas, wenn das Auto noch nie an der Linie war
SCHWERGAENGIG = 100             # so viel Gas bekommt ein unbekanntes Auto höchstens, um sich überhaupt zu rühren
ZU_SCHNELL = 2.5                # so viel kräftiger nimmt sie Gas weg, wenn sie schneller ist als geplant: Bei 5,5 s je Runde fehlen in den Kurven nur 10 % bis zum Abflug (28.12.2026)
AUSGANG = .25                  # m hinter der Kurve gibt sie wieder Gas: Vorher war sie am Ausgang .15 m/s zu schnell, und dort flog sie bei 5,5 s je Runde ab (Simulation 28.12.2026)
RUHIG = 1.15                    # m/s, so schnell fährt sie höchstens, solange nicht sicher ist, wo das Auto ist: langsam genug für jede Kurve, schnell genug für die Weichen
NACHLEGEN = .35                 # s, so schnell steigt das Gas, solange ein Auto noch steht: vorher .45 und erst nach 1,1 s, der Nutzer sah am 28.12.2026 ein zu zaghaftes Anfahren
KRAFT = 1.7                     # m/s, so viel Zug bekommt ein stehendes Auto höchstens, bis es sich rührt: mehr Stufen für ein schweres als für ein flinkes
SCHRITT = 4                     # so viel Gas höchstens mehr oder weniger je Runde
ZIEL_VON, ZIEL_BIS = 4000, 30000
WEICHEN = (.14, .33)            # Lage der Doppelweichen als Anteil der Runde ab Zähllinie; Boxeneinfahrt erst bei .94
WECHSEL = .35                   # in so vielen Runden wechselt sie die Spur
FAEHRT, STEHT, HALT = 'faehrt', 'steht', 'halt'
VERZUG = .20                    # vom Befehl bis das Auto reagiert (s), an einer Fahrt vom 25.12.2026 bestimmt
TRAEGE, BREMST = .22, .2        # so träge folgt das Tempo dem Gas; ohne Gas bremst der Motor (s), ebenso bestimmt
MEISTE_STUFEN = 13.0
TEILE = 32                      # Streckenteile, für die sie sich merkt, wie schwer das Auto dort läuft
RESERVE = .08                   # so viele Meter früher bremst sie, weil der gemessene Ort etwas zittert
KENNENLERNEN = .9               # höchstes Tempo (m/s), bis sie ein paar Sekunden lang gemessen hat, wie schnell das Auto wirklich ist
TANK_KNAPP, TANK_VOLL = 5, 14   # Tankanzeige der Control Unit, 0 bis 15
VERLOREN = 1.2                  # so lange (s) fährt sie weiter, wenn die Kamera das Auto plötzlich nicht mehr sieht; danach Gas weg
NOCHMAL = 3                     # so oft hintereinander versucht sie nach einem Halt von selbst weiterzufahren, langsam und nach ein paar Sekunden Pause
BOX_TEMPO, BOX_RAUS = .55, 1.1  # m/s in der Boxengasse bis zum Tanken und danach: Die Ausfahrt ist eine Weiche
BOX_LAST, BOX_KRAFT = .3, 2.8   # so viele m/s kostet die enge Gasse; mehr Gas als für dieses Tempo gibt sie auch im Stand nicht
BOX_NACH = .2                   # so viele Meter hinter der Ausfahrt gilt das noch
TANKSENSOR = .02                # Anteil der Runde, ab dem das Auto sicher über den Tanksensor ist; am 25.12.2026 lag er bei .015
UEBERHOLEN = 1.4                # so nah (m) muss ein langsameres Auto voraus sein, damit sie an der Weiche vorbeizieht
GROESSTES_KV = .5               # so viel bringt keins der vier Autos, das flinkste (Rot) liegt bei .35
HAFTUNG_MAX = 11.0             # m/s²; Rot hielt am 28.12.2026 in 175 Runden 10 bis 12, an einer Stelle 14, ohne Abflug
BEWAEHRT = 10.8                # m/s², so viel hielt Rot in den Kurven in 98 % der Bilder ohne Abflug
LAST_MAX = 1.1                  # m/s, so viel darf eine Stelle der Bahn bremsen oder schieben. Mit .25 standen am 28.12.2026 neun von 32 Stellen am Anschlag: Rot war hinten auf der Bahn .3 zu langsam, an der Linie .3 zu schnell
KLEINSTES_KV = .06             # m/s je Gasstufe: Hellblau brachte am 27.12.2026 abends nur .085, vermutlich mit schmutzigen Schleifern
WEICHE_HOECHST = 1.35          # m/s, schneller soll sie nicht auf eine Weiche: Bremsen müsste sie sonst darauf (27.12.2026: Rot kam mit 1,7 m/s und blieb liegen)
SCHWUNG_BOX = .9                # m/s über die Weichen der Boxengasse: Die ist eng
SCHWUNG = 1.15                  # m/s, so schnell muss sie über eine Weiche: Dort gibt es kurze Stellen ohne Strom
ANLAUF = .5                     # so viele Meter vorher holt sie Schwung: Auf der zweiten Weiche fuhr Hellblau 30 cm ohne Strom (27.12.2026, sechs von 201 Überfahrten endeten dort)
WEICHE = (-.35, .5)             # von so viel Metern vor bis hinter dem Anfang der Weiche gilt das; stehen bleiben darf sie dort nie
BLOCK = 1.2                     # m: Ist das Auto voraus noch auf der Weiche und näher als das, wartet sie davor. Dort kann es jederzeit ohne Strom stehen bleiben
EINFAHRT, AUSFAHRT = (-.35, .22), (-.3, .1)      # dasselbe für die Innenspur an der Box: um den Anfang der Einfahrt (ohne Strom lagen Autos dort 5 bis 17 cm dahinter) und das Ende der Ausfahrt
OHNE_STROM_BIS = .17            # so weit (m) hinter dem Anfang der Einfahrt hört die Stelle ohne Strom auf
NEBENAN = .20                   # zwei Autos, deren Mitten näher beieinander sind (m), fahren nebeneinander
ABSTAND = .25                   # Mitte bis Mitte zum Auto voraus (m), Autos sind gut 13 cm lang
WARTE_ABSTAND = .34             # dasselbe im Rennen: Unter 30 cm verschmelzen zwei Autos im Bild, und die Kamera ließ eins durchs andere hindurchfahren (Simulation 27.12.2026, Fall 903)
ANFAHRT = .75                     # so viel Platz (m) braucht sie voraus, um auf einer Weiche aus dem Stand loszufahren
FAHRT_LUFT = .60                # so viel mehr (m), wenn das Auto voraus fährt. Es kann auf der Weiche jederzeit ohne Kontakt stehen bleiben. Bis das im Bild zu sehen ist, vergehen .25 s, bis das nächste bremst .2 s,
                                # dann rollt es noch 15 cm: Mit .43 fuhr Weiß auf Hellblau auf (Simulation 28.12.2026, Rennen 166)


class Ki:
    WISSEN = ('kv', 'anspruch', 'ausgleich', 'haftung', 'last')         # was sie über ein Auto lernt und behalten soll

    def __init__(self, ziel_ms, zufall=None, wissen=None):
        self.zufall = zufall or random.Random()
        self.ziel_ms = ziel_ms
        self.gas, self.unten, self.grenze = float(ANFANG), float(KLEINSTES), float(GROESSTES)
        self.gut = None                                             # Gas der letzten Runde, wenn es danach gesenkt wurde
        self.rest, self.blick = 0.0, None
        self.hoechstens, self.kv_voll = None, None                  # m/s in der Box; m/s je Stufe, bevor der Tank leer war
        self.tank, self.in_box = None, False                        # von der Control Unit; None: Tankmodus ist aus
        self.versuch = None                                         # für diesen Halt auf der Weiche (still) hat sie es schon mit genug Gas versucht
        self.frei, self.zweifel, self.voraus, self.unsicher = 0.0, None, 0, -9.0      # Tempo allein aus dem Gas; seit wann das Bild viel weniger meldet; Bilder in Folge weit vor dem Modell; bis dahin fährt sie ruhig
        self.noch, self.verbrauch, self.getankt = None, None, None                    # Runden bis ins Ziel; Tankstufen je Runde; (Stand, Runden) seit dem letzten Tanken
        self.gestoert = [0.0, 0.0]                                  # so lange (s) hielt sie in dieser Runde ein anderes Auto auf; zuletzt geprüft
        self.stufen, self.zu_flott = collections.deque(), []        # (Zeit, wirksame Gasstufe) der letzten Sekunde; so viele Bilder in Folge fuhr es schneller, als der gelernte Wert erlaubt
        self.lernpause = 0.0                                        # bis dahin lernt sie nichts über das Auto
        self.auslauf = False                                        # im Ziel und rollt nur noch gemütlich mit
        self.box_schub, self.box_frei = 0.0, None                   # letzter Anschub vor dem Tanksensor; seit wann sie fertig getankt hat
        self.gas_seit, self.gas_letztes = None, float('-inf')       # seit wann sie ohne größere Pause Gas gibt
        self.box_zug = 0.0                                          # so viele m/s mehr Gas, weil die Gasse stärker bremst als gedacht
        self.box, self.box_seit, self.box_tank, self.box_alt = None, 0.0, 0, False       # Boxenstopp: hin, drin, raus
        self.kv, self.profil, self.vorsicht = .45, None, None       # m/s je Gasstufe; Solltempo; Streckenteile, auf denen es schon schiefging
        self.anspruch, self.ausgleich = None, 1.0                   # Rundenzeit, die sie sich gerade zutraut (s); Profilzeit je gefahrene Zeit
        self.befehle, self.stufe = collections.deque(), 0.0         # noch nicht wirksame Gasstufen, jetzt wirksame
        self.haftung = None                                         # größte Querbeschleunigung (m/s²), sobald es einmal schiefging
        self.kennt = 0.0                                            # so lange hat sie das Auto schon beim Fahren gemessen (s)
        self.probe = [0.0, 0.0]                                     # beim Kennenlernen: Summe der Tempi und der Gasstufen
        self.last = [0.0] * TEILE                                   # je Streckenteil: kostet Kraft (m/s), etwa am Berg
        self.karte = [0.0] * TEILE                                # so standen die Verluste je Stelle zu Beginn
        self.ort, self.tempo, self.modell_t = 0.0, 0.0, None        # mitgerechneter Ort und Tempo (m/s)
        self.verlauf, self.bild_t, self.daneben_seit = collections.deque(), None, None
        self.grund, self.soll_tempo, self.wechselt = '', 0.0, (0.0, False)      # für die Anzeige: warum so langsam; Wunschtempo; Spurwechsel bis, überholt
        self.kamera = False                                         # sieht die Kamera gerade die Bahn? Setzt der Aufrufer
        self.gesehen, self.zuletzt = None, None                     # wann sah sie das Auto zuletzt; der Blick davor
        self.davor = None                                           # was sie vor diesem Abflug wusste
        self.gesehen_als = False                                    # das neuronale Netz hat das Auto am Aussehen erkannt
        self.still = None                                           # seit wann es sich trotz Gas nicht rührt
        self.verschwunden, self.zurueck = False, None               # abgeflogen und nicht zu sehen; seit wann steht es wieder auf der Bahn
        self.rollt_seit = None                                      # seit wann das Auto ohne Halt fährt
        self.aufgegeben, self.ruht_seit = None, None                # wo sie aufgegeben hat, und seit wann das Auto woanders ruhig steht
        self.versuche, self.wieder = 0, None                        # so oft ist sie nach einem Halt schon von selbst weitergefahren; wann wieder
        self.runde = 0                                              # Einführungsrunde: 2 noch vor dem Startplatz, 1 schon daran vorbei, 0 keine
        self.weiche_soll = None                                     # auf dieser Spur soll sie nach der nächsten Weiche sein (1 innen, -1 außen); None: auf der des Startplatzes
        self.start_ziel, self.aufgestellt = None, False             # (Ort, Spur 1 innen, -1 außen) vor der Startlinie, wo sie warten soll; steht dort
        self.vor_weiche = None                                      # seit wann sie vor einer besetzten Weiche wartet
        self.anhalten = False                                       # soll stehen bleiben, sobald sie von der Weiche herunter ist
        self.zustand, self.ohne_strom = FAEHRT, False               # ohne_strom: steht, und zwar auf einer Weiche
        self.letzte_ms = None
        self.bekannt = self._lies(wissen) if wissen else None           # kv vom letzten Mal, bis geprüft ist, ob es noch dasselbe Auto ist
        self.genau, self.sauber, self.haft_deckel = [], 0, HAFTUNG_MAX      # gemessene Querbeschleunigung in den engen Kurven dieser Runde; Runden in Folge mit Reserve; so viel hält es höchstens
        self.vertraut = self.bekannt is not None                    # hat dieses Auto schon einmal richtig gekannt
        self.kv_alt = self.bekannt                                  # so kräftig war es, als sie es zuletzt sicher kannte
        self._unterbrich()

    def wissen(self):
        """Für das nächste Mal: einfache Werte, die sich speichern lassen. None, solange sie das Auto kaum kennt."""
        if self.kennt <= 2:
            return None
        return {**{n: getattr(self, n) for n in self.WISSEN}, 'vorsicht': None if self.vorsicht is None else [round(float(v), 3) for v in self.vorsicht]}

    def _lies(self, w):
        try:
            zahl = lambda n, von, bis: None if w.get(n) is None else max(von, min(bis, float(w[n])))
            self.kv, self.anspruch, self.ausgleich, self.haftung = zahl('kv', KLEINSTES_KV, 1.0) or self.kv, zahl('anspruch', 4.0, 60.0), zahl('ausgleich', .75, 1.3) or 1.0, zahl('haftung', 1.0, 20.0)
            if isinstance(w.get('last'), list) and len(w['last']) == TEILE:
                self.last = [max(-LAST_MAX, min(LAST_MAX, float(x))) for x in w['last']]
                self.karte = list(self.last)
            self.vorsicht = [max(.2, min(1.0, float(x))) for x in w['vorsicht']] if w.get('vorsicht') else None
        except (TypeError, ValueError, AttributeError):                 # Datei von Hand verändert: neu lernen
            self.kv, self.anspruch, self.ausgleich, self.haftung, self.last, self.vorsicht = .45, None, 1.0, None, [0.0] * TEILE, None
            return None
        self.gas = max(KLEINSTES, min(SCHWERGAENGIG, 8 / self.kv))   # etwa 1 m/s: langsamer bliebe es auf einer Weiche ohne Strom liegen
        self.anspruch = self.anspruch and max(self.anspruch, self.ziel_ms / 1000)
        return self.kv

    def _pruefe_auto(self, kv):
        """Nach zwei Sekunden Fahrt mit kv m/s je Stufe: Ist das ein anderes Auto als beim letzten Mal, gilt nichts mehr, was sie über das alte weiß."""
        self.probe = None
        # Das Netz erkennt das Auto am Aussehen, dann ist es dasselbe. Rollt es gerade über eine Stelle ohne Strom, wirkt es nur träge (Simulation 27.12.2026, Fall 35: zu viel Gas, Abflug)
        if self.bekannt and (.45 if self.gesehen_als else .75) < kv / self.bekannt < (2.2 if self.gesehen_als else 1.33):
            if self.gesehen_als and not .88 < kv / self.kv < 1.14:   # dasselbe Auto, aber der gespeicherte Wert stimmt nicht: Nach dem Rennen vom 27.12.2026 stand bei Dunkelblau .144 statt .30, es hätte doppelt so viel Gas bekommen
                self.kv = self.kv_alt = max(KLEINSTES_KV, min(1.0, kv))
            self.bekannt = None
            return
        self.kv = max(KLEINSTES_KV, min(1.0, kv))
        if self.bekannt:
            self.anspruch, self.ausgleich, self.haftung, self.vorsicht, self.profil = None, 1.0, None, None, None
            self.last = [0.0] * TEILE
        self.bekannt = None

    def _unterbrich(self):
        """Das Auto steht irgendwo auf der Strecke: Die angefangene Runde zählt nicht."""
        self.los = self.seit = self.linie_lokal = self.linie_ts = self.wechsel = None
        self.schub, self.hilfe, self.bewegt = 0.0, 0, False         # letzter Anschub, zusätzliches Gas zum Losfahren, fuhr schon
        self.zu_wenig = 0                                           # so oft blieb es beim Kennenlernen stehen
        self.laune = 0.0
        self.gleich = None                                          # seit wann mit gleichmäßigem Gas ohne Kamera

    def betanke(self, tank, in_box, noch=None):
        """Stand der Control Unit: Tank 0–15 (None: ohne Tankmodus) und ob das Auto in der Box steht. noch: höchstens so viele Runden bis ins Ziel, None: unbekannt"""
        self.noch = noch
        if tank == 0 and self.tank:                                 # mit leerem Tank fährt es langsamer: das nicht für später lernen
            self.kv_voll = self.kv
        elif tank and self.tank == 0 and self.kv_voll:
            self.kv = self.kv_voll
        self.tank, self.in_box = tank, in_box

    def halt(self):
        """Anhalten; käme sie dabei auf oder kurz vor einer Weiche zum Stehen, rollt sie erst darüber."""
        self.wieder = None
        self.anhalten = True
        if not self._halt_auf_weiche():
            self.zustand = HALT

    @staticmethod
    def _stromlos(lage, quer):
        """[(Ort, von, bis)]: Stellen auf dieser Spur, die sie nur mit Schwung befahren darf, in Metern um den Ort"""
        k = [(w, *WEICHE) for w in lage.weichen]
        return k + [(lage.box[0], *EINFAHRT), (lage.box[3], *AUSFAHRT)] if lage.box and quer > 0 else k

    def stelle_auf(self, ort, spur, runde=False):
        """An diese Stelle fahren und dort warten, bis starte() kommt. Darf sich ändern, solange sie noch unterwegs ist. runde: erst noch einmal herum"""
        if self.zustand != FAEHRT:
            self.weiter()
        if self.start_ziel is None:
            self.box, self.aufgestellt, self.runde, self.weiche_soll = None, False, 2 if runde else 0, None
        if not self.aufgestellt:
            self.start_ziel = (ort, spur)

    def starte(self):
        """Los geht’s: ab jetzt normal fahren, nach einer kurzen Reaktionszeit."""
        if self.start_ziel:
            los, seit = self.los, self.seit
            self.start_ziel, self.aufgestellt, self.runde = None, False, 0
            self._unterbrich()
            if los is not None and self.blick and self.blick.lage and self.tempo > .3:  # rollt noch: weiter mit vollem Gas, sonst bliebe sie womöglich in einer Weiche hängen
                self.los, self.seit, self.bewegt = los, seit, True

    def _rest(self, ort, blick):
        """Meter bis zum Startplatz; leicht negativ, wenn sie schon vorbei ist. Aus der Boxengasse ist es immer noch eine Runde."""
        L = blick.lage.laenge
        rest = (self.start_ziel[0] - ort) % 1 * L
        if self.runde:
            return rest + L if self.runde == 2 else rest
        if self.weiche_soll:                                        # der Weg ist geplant: Ob sie noch eine Runde braucht, weiß der Planer. Wer angekommen ist, hält, auch etwas dahinter
            return rest - L if rest > L - 1.0 and self._am_ziel_gleis(blick) else rest
        return rest - L if rest > L - .20 and blick.quer < .09 else rest

    def _am_ziel_gleis(self, blick):
        return not self.weiche_soll or blick.quer < .09 and blick.quer * self.start_ziel[1] > 0

    def _halt_auf_weiche(self):
        b = self.blick
        if self.zustand != FAEHRT or not b or not b.lage or b.steht or b.daneben:      # auch ohne Tempoprofil: An der Zähllinie plant sie es neu, und Rot blieb deshalb an der Boxenausfahrt liegen (Simulation 27.12.2026, Fall 13)
            return False
        L = b.lage.laenge
        tempo = max(self.tempo, b.tempo * L)
        if tempo < .15:
            return False
        # Wo sie ausrollt, weiß sie nicht genau. Am 27.12.2026 nahm sie Weiß mitten auf der Weiche das Gas weg, weil es angeblich noch 40 cm weit rollte;
        # es blieb nach 12 cm liegen. Deshalb zählt alles zwischen hier und dem längsten Ausrollweg.
        weg = tempo * (VERZUG + BREMST)
        return any(von - .12 - weg < ((ort - w + .5) % 1 - .5) * L < bis + .1 for w, von, bis in self._stromlos(b.lage, b.quer) for ort in (self.ort, b.s))

    def weiter(self):
        if self.zustand == STEHT and self.letzte_ms is None:
            self.gas = float(ANFANG)
        if self.kennt > 2:                                          # bis die Kamera das Auto wiedererkennt, mit etwa 1 m/s
            self.gas = max(KLEINSTES, 8 / self.kv)
        self.zustand, self.anhalten, self.verschwunden, self.zurueck, self.gesehen = FAEHRT, False, False, None, None

    def frist(self):
        """So lange darf keine Überfahrt kommen (s)."""
        return (9.0 if self.linie_ts is None else 25.0) if self.letzte_ms is None else max(8.0, 2.2 * self.letzte_ms / 1000)

    def anteil(self, jetzt):
        """Wo auf der Runde ist das Auto? 0 = Zähllinie, 1 = wieder dort; None = unbekannt."""
        if self.blick:
            return self.blick.s
        if self.linie_lokal is None or not self.letzte_ms:
            return None
        return (jetzt - self.linie_lokal) * 1000 / self.letzte_ms

    def linie(self, jetzt, ts_ms):
        """Das Auto ist über die Zähllinie gefahren; ts_ms ist die Uhr der Control Unit."""
        if self.zustand == STEHT:                                   # es fährt ja: Die Kamera hatte es verwechselt
            if self.verschwunden and self.davor:                    # war gar kein Abflug: nichts daraus lernen
                self.haftung, self.vorsicht, self.anspruch = self.davor
                self.profil = None
            self.weiter()
        self.versuche = max(0, self.versuche - 1)
        if self.linie_ts is not None and 0 <= ts_ms - self.linie_ts < 1500:
            pass                                                    # doppelt gemeldet
        elif self.tank is None or self.getankt is None or self.tank > self.getankt[2]:      # eben getankt: neu zählen
            self.getankt = None if self.tank is None else (self.tank, 0, self.tank)
        else:
            self.getankt = self.getankt[0], self.getankt[1] + 1, self.tank
            if self.getankt[1] >= 3:
                self.verbrauch = (self.getankt[0] - self.tank + 1) / self.getankt[1]      # die Anzeige kennt nur ganze Stufen: lieber eine zu viel
        if self.los is None:
            return
        if self.linie_ts is not None:
            ms = ts_ms - self.linie_ts
            if 0 <= ms < 1500:                                      # doppelt gemeldet
                return
            if ms > 0 and not (self.letzte_ms and ms > 1.5 * self.letzte_ms):    # sonst war jemand mit der Hand am Auto
                self.letzte_ms = ms
                if self.profil:
                    self._naechste_runde(ms / 1000)
                else:
                    self._lerne(ms / self.ziel_ms)
        self.linie_lokal, self.linie_ts, self.seit, self.gestoert[0] = jetzt, ts_ms, jetzt, 0.0
        self.laune = self.zufall.uniform(-1.5, 1.5)
        self.wechsel = None
        if self.zufall.random() < WECHSEL:
            w = self.zufall.choice(WEICHEN)
            self.wechsel = (w - .10, w + .06)

    def _lerne(self, verhaeltnis):
        vorher = self.gas
        if abs(verhaeltnis - 1) > .03:
            self.gas += max(-SCHRITT, min(SCHRITT, self.gas * (verhaeltnis - 1) * .5))
        self.gas = max(self.unten, min(self.grenze, self.gas))
        self.gut = vorher if self.gas < vorher else None

    # ---- Boxenstopp ----------------------------------------------------------------------------

    def _will_tanken(self):
        return self.tank is not None and self.tank <= TANK_KNAPP and not self._reicht()

    def _reicht(self):
        """Kommt sie ohne Tanken ins Ziel? Rot führte am 28.12.2026 in der letzten Runde, tankte bei Stand 5 und verlor."""
        return bool(self.noch is not None and self.verbrauch and self.tank and self.tank >= self.verbrauch * self.noch + 1)

    def _boxenstopp(self, jetzt, blick):
        """(Weichentaste oder None, Höchsttempo oder None). Getankt wird laut Anleitung 30352 hinter dem Tanksensor mit gehaltener Taste.
        Ob das Auto in der Boxengasse ist, sagt die Kamera: Die Control Unit meldet „in der Box“ noch viele Runden nach der Ausfahrt."""
        lage = blick.lage
        L, s = lage.laenge, blick.s
        vor = lambda ziel, ab, bis: -ab < ((s - ziel + .5) % 1 - .5) * L < bis       # von `ab` Metern davor bis `bis` Meter dahinter
        if self.box is None:
            if not self._will_tanken() or not lage.box:
                return None, None
            self.box = 'hin'
        lang = (lage.box[3] - lage.box[0]) % 1
        gasse = (s - lage.box[0]) % 1 < lang
        if self.box == 'hin':
            if gasse and blick.quer > .1:
                self.box, self.box_seit, self.box_tank, self.box_alt = 'drin', jetzt, self.tank or 0, self.in_box
                self.box_schub, self.box_frei = jetzt, None
            elif self.tank is None or self.tank > TANK_KNAPP + 2 or self._reicht():
                self.box = None                                     # jemand hat von Hand getankt
            elif blick.quer > 0:                                    # Innenspur: hier zweigt die Box ab
                hinaus = lambda weg, v: v > .4 and (s + weg / L - TANKSENSOR + .5) % 1 - .5 > .01      # hat getankt und fährt schon hinaus
                besetzt = any(q > .1 and not hinaus(weg, v) for weg, q, v in blick.andere) and self.tank > 1      # steht dort noch eins oder biegt gerade ein, lieber noch eine Runde fahren (Rennen 1043)
                return vor(lage.box[0], .6, .1) and not besetzt, 1.0 if vor(lage.box[0], .9, .4) and not besetzt else None
            else:
                neben = any(-.45 < (weg + L / 2) % L - L / 2 < (.45 if v > .8 * blick.tempo * L else 1.5) for weg, q, v in blick.andere if 0 < q < .1 or not self.gesehen_als)      # auf der Zielspur. Rot fuhr sonst den Tank leer, weil immer eins dicht hinter ihm war (Fall 346)
                gleichauf = neben and any(-.45 < (weg + L / 2) % L - L / 2 < .45 and v > .5 for weg, q, v in blick.andere if 0 < q < .1)      # lässt sich zurückfallen, um dahinter einzuscheren.
                bremst = gleichauf and any(vor(w, 2.2, .1) for w in lage.weichen)      # Weiß fuhr sonst drei Runden Seite an Seite und den Tank leer (Simulation 28.12.2026, Fall 529)
                return not neben and any(vor(w, .6, .1) for w in lage.weichen), .7 if bremst else None
        if self.box == 'drin':
            self.linie_ts = self.linie_lokal = None                 # diese Runde sagt nichts über das Tempo
            self.seit = self.schub = jetzt
            if not gasse or blick.quer < .06:                       # vorbeigerollt oder nicht erkannt: neue Runde, neuer Versuch
                self.box = 'hin'
                return False, BOX_TEMPO
            if not (self.in_box and not self.box_alt or vor(TANKSENSOR, 0, 2)) and jetzt - self.box_seit < 12:
                rest = -((s - TANKSENSOR + .5) % 1 - .5) * L        # knapp hinter dem Sensor halten: Bis zur Ausfahrt braucht sie Anlauf
                if blick.tempo * L > .1:                            # rollt: so viel Gas behalten, bis sie am Sensor ist, sonst klebt sie gleich wieder
                    self.hilfe, self.box_schub = self.hilfe if blick.tempo * L < .5 else 0, jetzt
                elif jetzt - self.box_schub > .8:                   # klebt vor dem Sensor: etwas mehr Gas
                    self.hilfe, self.box_schub = min(40, self.hilfe + 8), jetzt
                return rest < .3, max(.35, min(BOX_TEMPO, rest / .5))
            self.hilfe = 0
            if (self.tank or 0) > self.box_tank:
                self.box_seit, self.box_tank = jetzt, self.tank
            if self.tank is not None and self.tank < TANK_VOLL and jetzt - self.box_seit < 6:
                return True, 0.0
            self.box_frei = self.box_frei or jetzt
            if jetzt - self.box_frei < 10 and not self._ausfahrt_frei(blick):
                return True, 0.0                                    # wer aus der Box kommt, wartet
            self.box, self.bewegt, self.hilfe, self.box_schub, self.box_zug = 'raus', False, 0, jetzt, 0.0
        if (s - lage.box[0]) % 1 > lang + BOX_NACH / L or blick.quer < .02:
            self.box, self.hilfe = None, 0
            return None, None
        if blick.tempo * L > .1 or blick.vorn and blick.vorn[0] < ABSTAND + .2:
            self.hilfe, self.box_schub = 0, jetzt
        elif jetzt - self.box_schub > .7:                           # klebt nach dem Halt: mehr Gas
            self.hilfe, self.box_schub = min(24, self.hilfe + 8), jetzt
        self.linie_ts = self.linie_lokal = None
        return False, BOX_RAUS

    def _ausfahrt_frei(self, blick):
        """Kommt auf der Innenspur, in die die Boxengasse mündet, gerade jemand oder steht dort einer?"""
        L = blick.lage.laenge
        bis = (blick.lage.box[3] - blick.s) % 1 * L                 # Meter bis zur Ausfahrt
        for weg, quer, tempo in blick.andere:
            if not 0 < quer < .1:
                continue
            d = (weg - bis + L / 2) % L - L / 2                     # Meter hinter der Ausfahrt, davor negativ
            if -.35 - 2.6 * tempo < d < .3 and (tempo > .1 or d > -.35) or .3 <= d < .9 and tempo < .5:
                return False
        return True

    # ---- Fahren nach Plan ----------------------------------------------------------------------

    def _naechste_runde(self, sekunden):
        """Nach jeder Runde nach Plan: Abweichung ausgleichen und in Schritten schneller werden, bis die gewünschte Rundenzeit erreicht ist."""
        self._traut_sich_mehr()
        if self.gestoert[0] > .5:                                   # ein anderes Auto hielt sie auf: Das sagt nichts über ihr Tempo. Dunkelblau plante sonst nach einem Rennen im Verkehr ein
            return                                                  # Viertel zu schnell (.75, echtes Rennen vom 28.12.2026)
        self.ausgleich = max(.85, min(1.3, self.ausgleich * (self.anspruch / sekunden) ** .6))
        self.anspruch = max(self.ziel_ms / 1000, self.anspruch * (.9 if self.anspruch > 7.5 else .95))
        self.profil = None

    def _traut_sich_mehr(self):
        """Fährt am Limit: Nach drei Runden, in denen die gemessene Querbeschleunigung unter dem Bewährten blieb, 2 % mehr Kurventempo, bei zu viel gleich 3 % weniger. So findet sie selbst, was
        geht (Wunsch vom 28.12.2026: „so schwer wie es geht“). Es zählt, was das Auto wirklich tat: Nach dem Plan allein flog es in der Simulation achtmal statt zweimal ab."""
        a, self.genau = sorted(self.genau), []
        if not self.gesehen_als or not self.haftung or not self.profil or not self.profil.am_limit or len(a) < 25 or max(map(abs, self.karte)) <= .25:
            return                                                  # ohne vermessene Bahn trifft sie den Plan zu ungenau: Das kostete in der Simulation einen Abflug je Rennen
        viel = a[int(.95 * len(a))]
        self.sauber = self.sauber + 1 if viel < BEWAEHRT else 0
        if viel > 1.08 * BEWAEHRT and self.haftung > 8.0:
            self.haftung, self.profil = max(8.0, self.haftung * .97), None
        elif self.sauber >= 3 and self.haftung < self.haft_deckel:
            self.haftung, self.sauber, self.profil = min(self.haft_deckel, self.haftung * 1.02), 0, None

    def _plane(self, lage):
        import plan                                                 # braucht numpy, das gibt es nur mit Kamera
        if self.anspruch is None:
            self.anspruch = max(self.ziel_ms / 1000, 9.0)           # erst einmal ruhig
        if self.vorsicht is None or len(self.vorsicht) != len(lage.s):
            self.vorsicht = plan.np.ones(len(lage.s))
        self.vorsicht = plan.np.asarray(self.vorsicht, float)
        self.profil = plan.Profil(lage, self.anspruch * self.ausgleich, self.haftung or plan.Profil.A_MAX, self.vorsicht)
        if self.profil.am_limit:
            self.anspruch = max(self.anspruch, self.profil.zeit / self.ausgleich)

    def _modell(self, jetzt, blick):
        """Rechnet mit, wo das Auto gerade ist und wie schnell: aus den Befehlen, berichtigt durch jedes neue Bild. Einzelne Sprünge der
        Messung (Lichtkegel, Baum, Brücke) wirken nur schwach. Aus der bleibenden Abweichung lernt sie, wie viele m/s eine Gasstufe bringt."""
        L = blick.lage.laenge
        dt = 9.0 if self.modell_t is None else jetzt - self.modell_t
        self.modell_t = jetzt
        while self.befehle and self.befehle[0][0] <= jetzt - VERZUG:
            self.stufe = self.befehle.popleft()[1]
        if dt > .3:                                                 # neu dabei oder lange nichts gesehen
            self.ort, self.tempo, dt = blick.s, blick.tempo * L, 0.0
            self.frei, self.zweifel, self.voraus = self.tempo, None, 0
            self.verlauf.clear()
            if not self.kennt and not self.bekannt and self.tempo > .25 and self.gleich and jetzt - self.gleich > 1:      # fuhr bis eben blind mit gleichem Gas
                self.kv = max(.15, min(.8, self.tempo / (self.gas / 8)))
                self.stufe = self.gas / 8
        self.stufen.append((jetzt, self.stufe))
        while self.stufen[0][0] < jetzt - 1.2:
            self.stufen.popleft()
        neu = self._weiter(self.tempo, self.stufe, dt, self._kraft(self.ort))
        self.ort = (self.ort + (self.tempo + neu) / 2 * dt / L) % 1
        self.tempo = neu
        self.frei = self._weiter(self.frei, self.stufe, dt, self._kraft(self.ort))
        if self.gesehen_als:
            self._bin_ich_sicher(jetzt, blick)
        self.verlauf.append((jetzt, self.ort, self.stufe, self.frei))
        while len(self.verlauf) > 1 and self.verlauf[1][0] <= blick.bild_t:
            self.verlauf.popleft()
        if blick.bild_t == self.bild_t:
            return
        zuvor, self.bild_t = self.bild_t, blick.bild_t
        _, damals, stufe, frei = self.verlauf[0]
        if self.gesehen_als and any(L - .28 < weg and abs(quer - blick.quer) < .06 for weg, quer, _ in blick.andere):      # klebt eins direkt dahinter, schiebt es vielleicht: Das ist nicht
            self.lernpause, self.zu_flott = max(self.lernpause, jetzt + 1.0), []      # ihre Kraft. Dunkelblau schob Hellblau, dessen Wert stieg von .15 auf .53, es bekam viel zu wenig Gas und blieb viermal hängen (28.12.2026)
        elif self.gesehen_als and jetzt >= self.lernpause:                                        # schneller, als sein Gas hergibt, fährt kein Auto: Dann ist der gelernte Wert zu klein, und es bekommt zu viel Gas. Das gilt sofort, denn mit den
            hoch = max((u for wann, u in self.stufen if blick.bild_t - 1.0 <= wann <= blick.bild_t), default=0.0)      # verfälschten Werte vom 27.12.2026 flog Dunkelblau ab, bevor sie etwas lernen konnte
            unten = (blick.tempo * L + self._kraft(damals)) / hoch if hoch >= 1.5 and .4 < blick.tempo * L < 2.5 else 0.0
            self.zu_flott = [*self.zu_flott, unten] if unten > 1.35 * self.kv else []      # acht Bilder in Folge, und davon das kleinste: Echte Messwerte zappeln, nach dreien galt Dunkelblau als .38 statt .25 und kroch
            if len(self.zu_flott) >= 8:
                self.kv, self.zu_flott = max(self.kv, self._glaubhaft(min(GROESSTES_KV, *self.zu_flott))), []      # kam das Bild zu spät, hieß es bei Rot .93 statt .35, und es kroch (28.12.2026)
        e = ((blick.roh - damals + .5) % 1 - .5) * L
        self.voraus = self.voraus + 1 if self.gesehen_als and e > .30 and not self.start_ziel else 0
        if self.voraus >= 2:                                        # viel weiter, als sie dachte: Dann war es auch schneller. Gleich glauben und vom Gas
            self.ort, self.tempo, self.daneben_seit, self.voraus = blick.s, max(self.tempo, min(2.5, blick.tempo * L)), None, 0
            self.frei, self.unsicher = max(self.frei, self.tempo), jetzt + .8
            self.verlauf.clear()
            return
        self.daneben_seit = None if abs(e) < .35 else self.daneben_seit or jetzt
        if self.daneben_seit and jetzt - self.daneben_seit > .4:    # das Modell liegt falsch, nicht die Messung
            self.ort, self.tempo, self.daneben_seit = blick.s, blick.tempo * L, None
            self.verlauf.clear()
            return
        e = max(-.12, min(.12, e))
        self.ort = (self.ort + .25 * e / L) % 1
        self.verlauf = collections.deque((t, (o + .25 * e / L) % 1, *rest) for t, o, *rest in self.verlauf)
        self.tempo = max(0.0, self.tempo + e * min(1.0, max(.2, (self.bild_t - (zuvor if zuvor is not None else self.bild_t - .033)) / .033)))      # bei 60 Bildern je Sekunde zählt jedes halb so viel, sonst zappelt das Gas
        self.rollt_seit = None if blick.tempo * L < .25 else self.rollt_seit or jetzt
        if stufe > .8 and blick.tempo * L > .12:                    # aus Stillstand (Abflug, kein Strom) lernt sie nichts über das Auto
            self.kennt += .033 * (self.tempo > .3)
            if self.kennt > 2 and not self.vertraut:
                self.vertraut, self.kv_alt = True, self.kv

            def pruefe():
                self.probe[0] += max(0.0, blick.tempo * L + self._kraft(damals))
                # Mit Netz gegen das Tempo, das sie allein aus dem Gas errechnet: Darin steckt das Beschleunigen schon. Geteilt durch das Gas wirkte Rot beim Beschleunigen ein Achtel zu schwach,
                # bekam zu viel Gas und flog in der Kurve ab (Simulation 28.12.2026, Rennen 1142)
                self.probe[1] += max(0.0, frei + self._kraft(damals)) / self.kv if self.gesehen_als else stufe
                if self.kennt > 2 and self.probe[1] > 60:
                    self._pruefe_auto(self.probe[0] / self.probe[1])
            if not self.gesehen_als and self.probe and self.kennt > .5 and self.rollt_seit is not None and jetzt - self.rollt_seit > .8:      # beim Beschleunigen wirkt jedes Auto schwach
                pruefe()
            if self.box in ('drin', 'raus'):                        # die enge Gasse bremst, das sagt nichts über Auto und Strecke
                return
            if blick.tempo * L < .7 * self.tempo or self._auf_weiche(blick) and blick.tempo * L < .85 * self.tempo:
                self.lernpause = jetzt + 1.2                        # auch beim Wiederbeschleunigen hinkt das gemessene Tempo nach: Der Wert sank trotzdem weiter, von .14 auf .117 (Rennen 139)
            if jetzt < self.lernpause or self._auf_weiche(blick) or self.rollt_seit is None or jetzt - self.rollt_seit < .8:
                return                                              # reißt der Kontakt ab, wird es plötzlich langsam: Das sagt nichts über das Auto. Hellblau galt nach jedem Hänger als schwächer,
            if self.gesehen_als and self.probe and self.kennt > .5:  # mit Netz nur in sauberer Fahrt, dafür gilt der Wert dann auch
                pruefe()
            self.kv = self._glaubhaft(self.kv + .04 * e / stufe)  # bekam immer mehr Gas und flog nach sieben Minuten ab (Simulation 28.12.2026, Rennen 87 und 89)
            i = damals * TEILE - .5                                 # der Rest liegt an dieser Stelle der Bahn
            for j, w in ((int(i // 1), 1 - i % 1), (int(i // 1) + 1, i % 1)) if abs(e) < .1 else ():
                alt = self.karte[j % TEILE]                         # in einem Rennen nur ein Stück weg von der bekannten Karte: Hängt das Bild neben einem Helfer zurück, lernte sie dort sonst viel zu viel Gas
                self.last[j % TEILE] = max(alt - .25, min(alt + .25, self.last[j % TEILE] - .06 * w * e))

    def _ueber_weiche(self, w, bis, blick):
        """So schnell darf sie über diese Weiche: so schnell, wie es auch gleich dahinter noch erlaubt ist. Dann muss sie nicht darauf bremsen. Mit festen 1,35 m/s verlor Rot auf der Brücke
        0,35 s je Runde gegen den Nutzer, der dort 1,7 bis 1,9 fährt (28.12.2026)."""
        if not self.gesehen_als or self.tank is not None and self.tank <= 1:
            return WEICHE_HOECHST
        L, wechselt = blick.lage.laenge, self.wechselt and (self.modell_t or 0) < self.wechselt[0]      # auf der anderen Spur ist die Kurve dahinter vielleicht enger
        return max(WEICHE_HOECHST, min(self.profil.soll((w + (bis + x) / L) % 1, q)[0] for x in (0.0, .1, .2, .3, .4) for q in ((.05, -.05) if wechselt else (blick.quer,))) - .05)

    def _glaubhaft(self, kv):
        """Dasselbe Auto wird im Rennen nicht anderthalbmal so kräftig und nicht halb so schwach. Die kräftigen (Rot, Dunkelblau) lagen am 28.12.2026 in fünf Rennen höchstens 10 % auseinander, ihr
        Lernwert lief trotzdem bis .56 hoch, und sie bekamen zu wenig Gas. Bei den schwachen machen saubere Schleifer mehr aus."""
        if self.gesehen_als and self.kv_alt:
            unten, oben = (.85, 1.1) if self.kv_alt > .25 else (.6, 1.5)
            kv = max(unten * self.kv_alt, min(oben * self.kv_alt, kv))
        return max(KLEINSTES_KV, min(1.0, kv))

    def _bin_ich_sicher(self, jetzt, blick):
        """Meldet das Bild viel weniger Tempo, als das Gas hergibt, hat das Auto keinen Kontakt, oder die Kamera sucht es an der falschen Stelle. Im Rennen vom 28.12.2026 hing Rots Ort beim
        Vorbeifahren am Helfer 0,6 s lang zurück: gemeldet 0,9 m/s, wirklich 2,1. Sie gab noch mehr Gas, und Rot flog ab. Zu lange nicht zu sehen ist es genauso unsicher."""
        L = blick.lage.laenge
        lahm = self.frei > RUHIG + .1 and blick.tempo * L < .65 * self.frei and not self.box and not self.start_ziel
        self.zweifel = (self.zweifel or jetzt) if lahm else None
        dauer = .35 if self._auf_weiche(blick) else .2              # auf einer Weiche fehlt oft kurz der Strom, dann ist es wirklich langsamer. Hängt aber das Bild an der Boxeneinfahrt, kam sie sonst mit 14,8 m/s² in die Kurve hinter der Linie (28.12.2026)
        if self.zweifel and jetzt - self.zweifel > dauer or jetzt - blick.bild_t > .45 and not blick.lage.verschwindet(blick.s):
            self.unsicher = jetzt + .4

    def _kraft(self, ort):
        """Um so viele m/s bleibt das Auto an dieser Stelle hinter dem zurück, was die Gasstufe sonst bringt."""
        i = ort % 1 * TEILE - .5
        j, w = int(i // 1), i % 1
        last = self.last[j % TEILE] * (1 - w) + self.last[(j + 1) % TEILE] * w
        fest = max(-.25, min(.25, last))                            # was darüber hinausgeht, ist bei flotter Fahrt gemessen. Beim Aufstellen hieße „schiebt mit 1 m/s“, dass sie kein Gas gibt und stehen bleibt
        last = fest + (last - fest) * min(1.0, max(self.tempo, self.soll_tempo) / 1.4) ** 2
        return last + (self.profil.lage.steigung(ort) if self.profil else 0.0)

    def _weiter(self, v, stufe, dt, last):
        ziel = max(0.0, self.kv * stufe - last) if stufe else 0.0
        return max(0.0, v + min(1.0, dt / (TRAEGE if stufe else BREMST)) * (ziel - v))

    def _stufe(self, jetzt, blick):
        """Gasstufe (0–15, auch dazwischen) für den Ort, an dem das Auto sein wird, wenn der Befehl wirkt."""
        L = blick.lage.laenge
        if self.profil is None or self.profil.lage is not blick.lage:
            self._plane(blick.lage)
        self._modell(jetzt, blick)
        if self.profil is None:                                     # es ist ein anderes Auto als gedacht
            self._plane(blick.lage)
        v, weg, t = self.tempo, 0.0, jetzt - VERZUG                 # vorausrechnen, was die unterwegs befindlichen Befehle bewirken
        stufe = self.stufe
        for wann, naechste in [*self.befehle, (jetzt, None)]:
            neu = self._weiter(v, stufe, wann - t, self._kraft(self.ort + weg / L))
            weg += (v + neu) / 2 * (wann - t)
            v, t, stufe = neu, wann, naechste
        dort, kraft, hoechst = self.ort + weg / L, self._kraft, MEISTE_STUFEN if self.kennt > 2 else KENNENLERNEN / self.kv
        if self.box == 'raus':
            # Am 26.12.2026 kroch Auto 5 aus der Box und blieb in der Ausfahrt liegen: Das Modell hielt es für längst schnell genug und nahm
            # das Gas weg. Hier zählt deshalb das gemessene Tempo; es hinkt gut 0,3 s hinterher.
            echt, hoechst = blick.tempo * L, BOX_KRAFT / self.kv
            v = min(v, echt + .35)
            if echt > .05:                                          # rollt: reicht das Gas nicht, kommt laufend etwas dazu
                self.box_zug = max(0.0, min(.8, self.box_zug + .02 * (BOX_RAUS - .1 - echt)))
            kraft = lambda ort: max(BOX_LAST, self._kraft(ort)) + self.box_zug
        soll, beschl = self.profil.soll(dort % 1, blick.quer)
        if abs(blick.quer) < .09:                                   # wie stark belastet sie das Auto in engen Kurven wirklich?
            i, q = int(blick.s % 1 * len(blick.lage.k)) % len(blick.lage.k), blick.lage.halb if blick.quer >= 0 else -blick.lage.halb
            enge = abs(blick.lage.k[i] / (1 - blick.lage.k[i] * q))
            if enge > 2.5:
                self.genau.append((blick.tempo * L) ** 2 * enge)
        self.grund = ''
        soll = min(soll, self.profil.soll((dort + RESERVE / L) % 1, blick.quer)[0])
        hinten = self.profil.soll((dort - AUSGANG / L) % 1, blick.quer)
        if hinten[0] < soll:                                        # noch nicht ganz aus der Kurve heraus: erst dann Gas geben
            soll, beschl = hinten[0], min(beschl, hinten[1])
        if self.box == 'raus':                                      # auch wer gemütlich fährt, braucht hier Schwung
            soll, beschl = BOX_RAUS, 0.0
        if self.hoechstens is not None and soll > self.hoechstens:
            soll, beschl = self.hoechstens, 0.0
            if not soll:
                return 0.0
        if self.start_ziel and not self.box:                        # mit wenig Sprit fährt sie erst noch in die Box
            rest = self._rest(dort, blick)
            schnell = max(v, min(blick.tempo * L, v + .35))         # das Modell hinkt nach: Rot rollte am 27.12.2026 noch 18 cm
            if blick.steht and self.weiche_soll and not self.runde:  # steht kurz davor: Das Modell glaubt gern, es rolle schon
                rest, schnell, v = self._rest(blick.s, blick), 0.0, 0.0
            if rest < .5 * schnell * BREMST + .01:
                self.soll_tempo = 0.0
                return 0.0
            soll, beschl = min(soll, max(.32, rest / .7)), min(beschl, 0.0)
            if blick.lage.box and 0 < blick.quer < .09 and 0 < rest < .7 and EINFAHRT[0] < ((dort - blick.lage.box[0] + .5) % 1 - .5) * L < OHNE_STROM_BIS:
                soll = SCHWUNG_BOX                                   # der vordere Innenplatz liegt gleich hinter der Boxeneinfahrt: mit Schwung über die Stelle ohne Strom, die bremst genug
        if jetzt < self.unsicher and soll > RUHIG:
            soll, beschl = RUHIG, min(beschl, 0.0)
        if jetzt < self.unsicher:                                   # nur so viel Gas, wie dieses Tempo auf Dauer braucht: nicht aufholen, was das Bild vielleicht falsch meldet
            hoechst = min(hoechst, 1.15 * (soll + max(0.0, kraft(dort))) / self.kv)
        self.soll_tempo = soll
        mindestens = 0.0                                            # auf Weichen rollen, nie bremsen
        for w, von, bis in self._stromlos(blick.lage, blick.quer):
            d = ((dort - w + .5) % 1 - .5) * L
            doppel = w in blick.lage.weichen
            noch = doppel and ((self.ort - w + .5) % 1 - .5) * L < bis      # der Befehl wirkt erst dahinter, das Auto ist aber noch darauf
            voll = blick.vorn and blick.vorn[1] < .5 and blick.vorn[0] - weg < bis - d + ABSTAND + .1       # drüben ist kein Platz: davor warten
            if voll and w in blick.lage.weichen and self._drueben_frei(blick) and (blick.vorn[1] > .15 or blick.vorn[0] - weg + d > (.33 if self.weiche_soll else bis + .15)):
                voll = False                                        # sie wechselt hier die Spur und fährt vorbei
            if not self.start_ziel and w in blick.lage.weichen and any(tempo < max(.6, .65 * v) and (not self.gesehen_als or abs(q_ - blick.quer) < .06) and -.05 < (weg_ + L / 2) % L - L / 2 + d < bis + .1 for weg_, q_, tempo in [*blick.andere, *([(blick.vorn[0], blick.quer, blick.vorn[1])] if blick.vorn else [])]) and d < von:
                self.vor_weiche = self.vor_weiche or jetzt           # da liegt oder kriecht eins: davor warten, nicht darauf bremsen. Ohne Netz egal auf welcher Spur; das Netz sieht, ob es quer steht
                voll = voll or jetzt - self.vor_weiche < 20
            elif -1.7 < d < von:
                self.vor_weiche = None
            if voll and self.start_ziel and self.weiche_soll and not self.box and 0 < self._rest(blick.s, blick) < blick.vorn[0] - .18:
                voll = False                                        # ihr Startplatz liegt noch vor dem Auto da vorn
            if doppel and not self.start_ziel and blick.vorn and blick.vorn[0] < BLOCK and d < von and -.1 < ((blick.s - w + .5) % 1 - .5) * L + blick.vorn[0] < bis + .15:
                rollt = not voll and blick.vorn[1] > .8                   # es rollt zügig darüber: nur langsamer werden, nicht anhalten. Sonst staut es sich bis in die Boxenausfahrt (Simulation 27.12.2026, Fall 13)
                voll = True
            else:
                rollt = False
            if voll and -1.7 < d < (von + .2 if v < .5 else von):
                soll, beschl = min(soll, max(.5 if rollt else 0.0, (von - .2 - d) / .6)), min(beschl, 0.0)
                self.grund, self.soll_tempo = 'platz', soll
            elif (self.gesehen_als and doppel and not self.start_ziel and von < d and d + v * BREMST < .10 and blick.vorn and blick.vorn[0] < .75 and blick.vorn[1] < .5 * v + .1
                  and blick.vorn[0] - weg + d < bis + .15):
                self.grund = 'platz'; self.soll_tempo = soll = 0.0  # gleich hinter der Weiche bleibt eins stehen, und sie kommt noch davor zum Halten, ehe der Strom fehlt: Weiß fuhr sonst mit Schwung hinein (Rennen 110)
                self.vor_weiche = self.vor_weiche or jetzt
                return 0.0
            elif von < d < bis + (.5 if noch else 0.0) and self.box != 'drin':
                schwung = SCHWUNG if doppel and not self.start_ziel else SCHWUNG_BOX
                if not doppel:
                    schwung = max(SCHWUNG_BOX, schwung - max(0.0, v - schwung))      # hat sie genug Schwung, darf sie vor der nächsten Kurve wieder langsamer werden
                elif not self.start_ziel and soll > self._ueber_weiche(w, bis, blick):
                    soll, beschl = self._ueber_weiche(w, bis, blick), min(beschl, 0.0)
                mindestens = (schwung + max(0.0, schwung - v) + kraft(dort)) / self.kv      # aus dem Stand braucht es kurz mehr
                if doppel and not self.start_ziel and blick.tempo * L > schwung + .15:      # ist gemessen schon schnell genug, etwa weil sie das Auto noch kaum kennt: Rot flog sonst hinter der Weiche ab
                    mindestens *= max(.35, 1 - (blick.tempo * L - schwung - .15) / .5)      # (Simulation 27.12.2026, Fall 35)
            elif not voll and not self.start_ziel and w in blick.lage.weichen and von - ANLAUF < d <= von:
                soll, hoechst = min(self._ueber_weiche(w, bis, blick), max(soll, SCHWUNG)), 15.0      # hier wird gebremst, nicht erst auf der Weiche
        if soll < .03 and not mindestens:
            return 0.0
        if blick.vorn:                                              # nicht auffahren: Abstand wie eine Autolänge und 0,6 s Fahrt
            echt = blick.tempo * L                                  # Notbremse nach dem gemessenen Tempo: Das Modell kann falsch liegen
            if blick.vorn[0] < .14 + max(0.0, echt - blick.vorn[1]) * (VERZUG + BREMST) and echt > blick.vorn[1] + .05 and (not mindestens or min(echt, v + .3) > 1.3 * SCHWUNG or blick.vorn[0] < .18 or blick.vorn[1] < .2):      # auf der Weiche kein Gas wegzunehmen ist wichtiger als der Abstand, außer davor steht eins
                self.grund = self.grund or 'folgt'
                return 0.0
            rangiert = self.start_ziel or self.box and (self.box != 'hin' or blick.quer > .09)      # auf der Strecke zur Box gilt der normale Abstand: Rot fuhr dort mit 29 cm hinterher (Fall 202)
            luft = ABSTAND if rangiert else WARTE_ABSTAND + (FAHRT_LUFT - WARTE_ABSTAND + ABSTAND + .5 * max(0.0, v - 1.2)) * min(1.0, blick.vorn[1] / .5)      # wer schnell ist, braucht länger zum Anhalten
            frei = blick.vorn[0] - luft - max(0.0, v - blick.vorn[1]) * VERZUG
            zu = max(0.0, blick.vorn[1] + (frei / .6 if frei > 0 else 0.0 if rangiert else .8 * frei))      # zu dicht dran: langsamer als das Auto davor, bis der Abstand wieder stimmt
            if zu < soll:
                soll, beschl = zu, min(beschl, 0.0)
                self.grund = self.grund or 'folgt'
                if soll < .03:
                    return 0.0
            if not rangiert:
                # In der Kolonne zählt jedes Auto voraus: Steht das übernächste, bremst gleich auch das nächste. Weiß sah das sonst eine halbe Sekunde zu spät (Simulation 27.12.2026, Fall 22)
                for j, (d, _, tempo) in enumerate(sorted(x for x in blick.andere if abs(x[1] - blick.quer) < .06 and x[0] < 3)[1:], 1):
                    frei = max(0.0, d - luft - j * WARTE_ABSTAND - max(0.0, v - tempo) * VERZUG)
                    if tempo + frei / .6 < soll:
                        soll, beschl = max(.05, tempo + frei / .6), min(beschl, 0.0)
                        self.grund = self.grund or 'folgt'
                if mindestens and echt < .1 and v < .3 and blick.vorn[0] < ANFAHRT:      # steht im Stau auf der Weiche: Anfahren ginge dort nur mit Schwung, und das Auto davor rollt vielleicht gerade erst an
                    self.grund = 'platz'; self.soll_tempo = 0.0
                    return 0.0
        return max(mindestens if soll > .4 or blick.vorn and blick.vorn[0] > .2 and not self.start_ziel else 0.0, min(hoechst, (soll + TRAEGE * beschl + (ZU_SCHNELL if v > soll > RUHIG else 1.0) * (soll - v) + kraft(dort)) / self.kv))

    def _verloren(self):
        """Eben fuhr es noch, jetzt ist es nirgends zu sehen, auch nicht hinter der Brücke: War es schnell, ist es abgeflogen."""
        b = self.zuletzt
        schnell = b.tempo * b.lage.laenge > .5 and not b.lage.verschwindet(b.s) and not self._auf_weiche(b)
        self.zustand, self.verschwunden, self.zurueck, self.wieder, self.ohne_strom = STEHT, True, None, None, False
        self.davor = (self.haftung, None if self.vorsicht is None else list(self.vorsicht), self.anspruch) if schnell else None
        if schnell:
            self.blick = b
            if self.profil is None:
                self._plane(b.lage)
            self._merke_abflug()
            self.blick = None
        self._unterbrich()

    def _merke_abflug(self):
        """Mehr Querbeschleunigung als hier verträgt dieses Auto nicht, auch nicht anderswo. Vor dieser Stelle fährt sie zusätzlich ruhiger."""
        n, L = len(self.vorsicht), self.blick.lage.laenge
        if any(min(weg, L - weg) < .4 for weg, _, _ in self.blick.andere):       # angestoßen oder aufgelaufen: sagt nichts über die Kurve
            self.profil = None
            return
        i = int(self.blick.s * n)
        spur = 0 if self.blick.quer >= 0 else 1
        k = [abs(self.profil.lage.k[(i - j) % n]) * self.profil.v[spur, (i - j) % n] ** 2 for j in range(int(.06 * n))]
        if not self.blick.daneben and max(k) < .6 * self.profil.a:  # auf der Geraden stehen geblieben: kein Strom, kein Abflug
            self.profil = None
            return
        self.haft_deckel, self.sauber = min(self.haft_deckel, max(6.0, .95 * self.profil.a)), 0      # hier war es zu viel: in diesem Rennen nicht mehr so schnell
        self.haftung = max(1.0, (.92 if self.gesehen_als else .85) * self.profil.a)
        for j in range(int(.09 * n)):                               # 0,8 m davor bis kurz dahinter
            self.vorsicht[(i + 2 - j) % n] *= .92
        self.anspruch, self.profil = self.anspruch * 1.05, None

    def _braucht_schwung(self, blick):
        return any(von < ((blick.s - w + .5) % 1 - .5) * blick.lage.laenge < bis for w, von, bis in self._stromlos(blick.lage, blick.quer))

    def _angeschoben(self, jetzt, blick):
        """Sie hat aufgegeben, und jetzt steht das Auto woanders: Jemand hat geholfen, es geht weiter."""
        if not blick or not blick.lage or blick.verdeckt or blick.daneben:
            return False
        if self.aufgegeben is None:
            self.aufgegeben, self.ruht_seit = blick.s, None
        if abs((blick.s - self.aufgegeben + .5) % 1 - .5) * blick.lage.laenge < (.035 if self.gesehen_als else .05) or not blick.steht:
            self.ruht_seit = None
            return False
        self.ruht_seit = self.ruht_seit or jetzt
        return jetzt - self.ruht_seit > .8

    def _auf_weiche(self, blick):
        return any(von + .15 < ((blick.s - w + .5) % 1 - .5) * blick.lage.laenge < bis for w, von, bis in self._stromlos(blick.lage, blick.quer))

    def _spurwechsel(self, blick):
        """Weichentaste vor der Doppelweiche: um ein langsameres Auto zu überholen, sonst ab und zu aus Laune. Nie in ein anderes Auto hinein."""
        L = blick.lage.laenge
        if not any(-.6 < ((blick.s - w + .5) % 1 - .5) * L < .1 for w in blick.lage.weichen):
            return False
        will = blick.vorn and blick.vorn[0] < UEBERHOLEN and (blick.vorn[1] < self.tempo - .05 or blick.vorn[0] < .5)
        if not will and not (self.wechsel and self.wechsel[0] <= blick.s <= self.wechsel[1]):
            return False
        return self._drueben_frei(blick)

    def _zum_startplatz(self, blick):
        """Weichentaste, wenn der Startplatz auf der anderen Spur liegt"""
        if not blick or not blick.lage or blick.quer * (self.weiche_soll or self.start_ziel[1]) > 0:
            return False
        L = blick.lage.laenge
        return any(-.6 < ((blick.s - w + .5) % 1 - .5) * L < .1 for w in blick.lage.weichen) and self._drueben_frei(blick)

    def _drueben_frei(self, blick):
        L = blick.lage.laenge
        for weg, quer, tempo in blick.andere:
            weg = (weg + L / 2) % L - L / 2
            if abs(weg) < NEBENAN:                                  # so nah kann es nur daneben sein, auch wenn die Kamera es auf der eigenen Spur vermutet
                return False                                        # (26.12.2026: Beide wechselten zugleich, Weiß flog raus)
            hinten = .6 if self.start_ziel else max(.6, .3 + .7 * tempo)      # wer schnell von hinten kommt, braucht mehr Platz: Auf der Weiche kann sie hängen bleiben (Simulation 27.12.2026, Fall 7)
            if quer * blick.quer < 0 and (-hinten < weg < .6 or 0 < weg < (UEBERHOLEN if tempo > .15 else 2.5) and tempo < self.tempo + .15):
                return False
        return True

    def _schiebe_an(self):
        """Keine Überfahrt in der Frist: Liegt es wohl an zu wenig Gas, dann nachlegen. False, wenn es daran nicht liegen kann."""
        if self.letzte_ms is None:
            if self.gas + ANSCHUB > ANSCHUB_BIS:
                return False
            self.gas += ANSCHUB
        elif self.gut is not None:                                  # gerade erst langsamer geworden, dabei stehen geblieben
            self.unten = min(self.grenze, (self.gas + self.gut) / 2)
            self.gas, self.gut = self.gut, None
        else:
            return False
        return True

    def _haengt(self, jetzt):
        """Ist etwas schiefgegangen? Mit Kamera nach gut einer Sekunde Stillstand, sonst wenn die Überfahrt ausbleibt."""
        b = self.blick
        if self.box == 'drin':
            return False
        if b and b.daneben and self.bewegt and not b.verdeckt:
            return True
        if b and not b.verdeckt:
            if b.tempo > .02 and not b.steht:
                self.bewegt, self.hilfe, self.seit = True, 0, max(self.seit, jetzt - self.frist() + 3)     # fährt sichtbar
            elif b.steht and jetzt - max(self.los, self.schub) > 1.8:
                return True
        return jetzt - self.seit > self.frist()

    def schritt(self, jetzt, darf, blick=None):
        """(gas 0–127, taste). darf: Fahrstrom an und das Rennen läuft; blick: was die Kamera sieht (auge.Blick) oder None."""
        self.blick = blick
        if self.zustand == STEHT and self.verschwunden:             # abgeflogen: Steht es wieder ruhig auf der Bahn, geht es weiter
            auf_der_bahn = blick and blick.lage and not blick.daneben and not blick.verdeckt
            faehrt = auf_der_bahn and .2 < blick.tempo * blick.lage.laenge < 3                      # war gar nicht weg, nur im Pulk nicht zu erkennen
            weiche = bool(auf_der_bahn and self._auf_weiche(blick))    # genau auf einer Weiche eingesetzt: Das Netz sieht es dort sicher stehen, also versucht sie es. Sonst wartete sie ewig (Fall 346)
            self.zurueck = (self.zurueck or jetzt) if faehrt or auf_der_bahn and blick.steht and (not weiche or self.gesehen_als) else None
            if self.zurueck and jetzt - self.zurueck > (.8 if faehrt else 4.0 if weiche else 2.5) and darf:
                self.weiter()
                self.kennt = min(self.kennt, 1.0)
        if blick and blick.lage:
            self.gesehen, self.zuletzt = jetzt, blick
        if self.zustand != STEHT or self.verschwunden:
            self.aufgegeben = None
        elif self._angeschoben(jetzt, blick) and darf:
            self.versuche, self.wieder, self.aufgegeben = min(self.versuche, 1), None, None
            self.weiter()
        if self.zustand == STEHT and self.wieder is not None and jetzt > self.wieder and darf:
            self.wieder = None                                      # vielleicht war es nur ein Schubs oder ein Irrtum: vorsichtig noch einmal
            self.weiter()
            self.kennt = min(self.kennt, 1.0)
        if self.anhalten and self.zustand == FAEHRT and not self._halt_auf_weiche():
            self.zustand = HALT
        if self.zustand != FAEHRT or not darf:
            self._unterbrich()
            return 0, False
        if self.aufgestellt:                                        # steht am Start und wartet
            self.seit = self.schub = jetzt
            return 0, False
        if self.los is None:
            rollt = blick and blick.lage and not blick.steht and blick.tempo * blick.lage.laenge > .35 and not self.start_ziel      # nur kurz unterbrochen: gleich weiter, sonst bleibt es auf der nächsten Stelle ohne Strom liegen (Simulation 27.12.2026, Fall 7)
            self.los, self.seit = jetzt - .6 if rollt else jetzt + self.zufall.uniform(.15, .4), jetzt       # Reaktionszeit
            self.bewegt = self.bewegt or bool(rollt)
        if blick and blick.vorn and (blick.vorn[0] < ABSTAND + .2 or blick.vorn[0] < 1.5 and blick.vorn[1] < .1 and not self._auf_weiche(blick)):       # wartet hinter einem anderen Auto
            self.seit = self.schub = jetzt
        if self.grund == 'platz' and self.soll_tempo < .3:          # wartet mit Absicht vor einer besetzten Weiche: Sonst legt sie immer mehr Gas nach und schießt heraus, sobald frei ist
            self.seit, self.schub, self.hilfe = jetzt, jetzt, 0
        if self.start_ziel:
            self.linie_ts = self.linie_lokal = self.wechsel = None  # zählt nicht als Runde
            if self.runde and blick and blick.lage:
                rest = (self.start_ziel[0] - blick.s) % 1 * blick.lage.laenge
                if self.runde == 2 and blick.lage.laenge - 1.6 < rest < blick.lage.laenge - .2:
                    self.runde = 1
                elif self.runde == 1 and rest < .7 * blick.lage.laenge:
                    self.runde = 0
            if blick and blick.lage and not self.box and blick.tempo * blick.lage.laenge < .06 and not blick.verdeckt and not self._will_tanken():
                rest = self._rest(blick.s, blick)
                if rest < (.25 if self.grund and blick.steht and not self.weiche_soll else wege.GENAU if blick.steht else .08) and self.tempo < .15 and self._am_ziel_gleis(blick):       # knapp davor, und das Auto voraus lässt sie nicht weiter
                    self.aufgestellt = True
                    return 0, False
                if blick.steht:
                    self.bewegt = False                             # zu früh stehen geblieben: bekommt etwas mehr Gas
        if (blick and blick.lage and blick.steht and not blick.verdeckt and not blick.daneben and not self.aufgestellt and self.box is None and self.kv
                and not (self.still and jetzt - self.still > .8 and self._auf_weiche(blick)) and jetzt - max(self.los, self.schub) > (NACHLEGEN if self.hilfe else .6) and self.hilfe + 8 <= max(24, 8 * KRAFT / self.kv - 16)):
            self.hilfe, self.schub = self.hilfe + 8, jetzt          # die Kamera sieht es stehen: Schritt für Schritt mehr Gas, ein schwergängiges am Berg braucht viel
        haengt = self._haengt(jetzt)
        if haengt and blick and not self.bewegt and self.hilfe < 24:
            self.hilfe, self.schub = self.hilfe + 8, jetzt          # steht noch vom Anhalten: kommt mit wenig Gas nicht los
        elif haengt and blick and blick.lage and not blick.daneben and self.kennt < 2 and not self.bekannt and not (self.vertraut and self.gesehen_als) and self.zu_wenig < 3 and not self._auf_weiche(blick):
            self.zu_wenig, self.schub, self.kv = self.zu_wenig + 1, jetzt, max(.1, .8 * self.kv)       # kennt das Auto noch nicht: war wohl zu wenig Gas. Das Netz erkennt ein bekanntes wieder: Nach jedem Abflug galt es sonst als 20 % schwächer, bekam mehr Gas und flog wieder ab (Simulation 28.12.2026, Rennen 1343: .33 → .17)
        elif haengt and not (self.profil and self.bewegt) and self._schiebe_an():
            self.schub = jetzt
            self.seit, self.linie_lokal, self.linie_ts, self.wechsel = jetzt, None, None, None      # diese Runde zählt nicht
        elif haengt:                                                # abgeflogen, hängen geblieben oder nicht auf diesen Regler codiert
            self.versuche += 1
            self.wieder = jetzt + 1.5 + self.versuche if blick and blick.lage and self.versuche <= NOCHMAL else None
            self.zustand, self.ohne_strom = STEHT, bool(blick and blick.lage and not blick.daneben and self._auf_weiche(blick))
            if self.ohne_strom:
                self.wieder = None                                  # mehr Gas hilft dort nicht. Bekäme es weiter welches, schösse es los, sobald jemand schiebt (27.12.2026)
                self.profil = None                                  # Weichen haben kurze Stellen ohne Strom: kein Abflug, nichts daraus lernen
            elif self.profil and blick:
                if self.bewegt:
                    self._merke_abflug()
            elif self.letzte_ms is not None and (self.bewegt or not blick):
                self.grenze = max(KLEINSTES, self.gas - SCHRITT)
                self.gas, self.unten = self.grenze, min(self.unten, self.grenze)
            self._unterbrich()
            return 0, False
        taste, self.hoechstens = self._boxenstopp(jetzt, blick) if blick and blick.lage and not blick.verdeckt else (None, None if self.box is None else BOX_TEMPO)
        if self.auslauf and not self.box:                           # schon im Ziel, andere fahren noch
            self.hoechstens = min(self.hoechstens or 9.0, 1.0)
        if self.start_ziel and not self.box:
            taste, self.hoechstens = self._zum_startplatz(blick), 1.0
        if not blick and self.kamera and self.gesehen is not None and jetzt - self.gesehen > VERLOREN and self.zuletzt:
            if jetzt - self.gesehen > 2 * VERLOREN:                 # nicht wieder aufgetaucht: abgeflogen, und zwar weit
                self._verloren()
            self.befehle.clear()
            return 0, False
        rampe = max(0.0, min(1.0, (jetzt - self.los) / (.2 if blick and blick.lage and self._braucht_schwung(blick) else .3)))
        if blick and blick.lage:
            stufe = self._stufe(jetzt, blick)
            self.gestoert[0] += min(.1, jetzt - self.gestoert[1]) if self.grund else 0.0
            self.gestoert[1] = jetzt
            if blick.steht or blick.tempo * blick.lage.laenge < .05 and stufe:
                self.still = self.still or jetzt
            elif blick.tempo * blick.lage.laenge > .15 or not stufe:
                self.still = None
            hilfe = self.hilfe if stufe or self.box else 0                          # will sie stehen, hilft auch der Zusatz zum Losfahren nicht: Weiß fuhr sonst im Stau auf (Simulation 27.12.2026, Fall 5)
            if self.still and jetzt - self.still > .8 and self.kv and not self.box and self._auf_weiche(blick):       # Gas, und es rührt sich nicht: Der Schleifer hat keinen Kontakt. Mehr Gas
                fremd = self.kennt < 2 and not self.bekannt         # kennt das Auto noch nicht: tastet sich in 2 s bis Stufe 6 hoch, mehr wäre für ein kräftiges gefährlich
                genug = max((1.1 + KRAFT / 4) / self.kv, min(6.0, 3 + 1.5 * (jetzt - self.still)) if fremd else 0.0)                 # damit rollt auch ein schwergängiges an und fährt danach höchstens gut 1 m/s
                if stufe and self.versuch != self.still:            # einmal je Halt so viel versuchen, bevor jemand helfen muss: Hellblau hielt beim Aufstellen nur die Reibung (Fall 744)
                    self.versuch, self.schub = self.still, jetzt
                stufe, hilfe = genug if stufe and not (blick.vorn and blick.vorn[0] < 1.0) else min(stufe, genug), 0                            # hilft nicht, und beim Anschieben schösse es in die Kurve (Simulation 27.12.2026: Hellblau, elfmal)
            wunsch = min(124, stufe * 8 + hilfe) * rampe
            self.gas += .01 * (max(KLEINSTES, wunsch) - self.gas)   # fällt die Kamera aus, geht es mit dem mittleren Gas weiter
        else:
            self.profil, self.gleich = None, self.gleich or jetzt + .6
            wunsch = max(0.0, min(GROESSTES, self.gas + self.hilfe + self.laune)) * rampe
        self.rest = min(self.rest, 1.0) + wunsch / 8
        stufe = int(self.rest)
        self.rest -= stufe
        gas = stufe * 8 + 4 if stufe else 0                         # Mitte der Stufe
        if self.profil:
            self.befehle.append((jetzt, stufe))
        if stufe:
            self.gas_seit = self.gas_seit if self.gas_seit is not None and jetzt - self.gas_letztes < .5 else jetzt
            self.gas_letztes = jetzt
        faehrt = self.gas_seit is not None and jetzt - self.gas_letztes < .5 and jetzt - self.gas_seit > VERZUG     # sonst schiebt es jemand von Hand
        steht = blick and blick.lage and self.box != 'drin' and (blick.tempo * blick.lage.laenge < .35 or not faehrt)      # im Stand schaltet die Taste das Licht um
        if taste is not None:
            return gas, bool(taste and not steht)
        if self.profil:
            taste = not steht and self._spurwechsel(blick)
            if taste:
                self.wechselt = jetzt + 1.2, bool(blick.vorn and blick.vorn[0] < UEBERHOLEN)
            return gas, taste
        a = self.anteil(jetzt) if self.wechsel else None
        return gas, a is not None and self.wechsel[0] <= a <= self.wechsel[1]

    def lage(self, jetzt):
        """Für die Karte, ändert sich ständig: was sie gerade tut (ein Wort), Wunschtempo in m/s und Meter bis zum Auto voraus."""
        b, tempo = self.blick, self.tempo
        if self.zustand != FAEHRT:
            tut = 'angehalten' if self.zustand == HALT else 'abgeflogen' if self.verschwunden else 'ohne_strom' if self.ohne_strom else 'steht'
        elif self.aufgestellt:
            tut = 'am_start'
        elif self.los is None:
            tut = 'bereit'
        elif self.start_ziel and b:
            tut = 'zum_start'
        elif not b:
            tut = 'blind'
        elif self.box:
            tut = {'hin': 'zur_box', 'raus': 'aus_der_box'}.get(self.box, 'tankt' if tempo < .1 else 'in_der_box')
        elif jetzt < self.wechselt[0]:
            tut = 'ueberholt' if self.wechselt[1] else 'wechselt'
        elif self.grund:
            tut = 'wartet' if tempo < .1 else 'folgt'
        else:
            tut = 'lernt' if self.kennt < 2 else 'bremst' if tempo > self.soll_tempo + .15 else 'faehrt'
        return {'tut': tut, 'soll': round(self.soll_tempo, 2), 'vorn': round(b.vorn[0], 2) if b and b.vorn and b.vorn[0] < 2 else None}

    def stand(self):
        return {'zustand': self.zustand, 'ziel_ms': self.ziel_ms, 'letzte_ms': self.letzte_ms, 'gas': round(self.gas), 'plan': bool(self.profil), 'box': self.box,
                'am_limit': bool(self.profil.am_limit if self.profil else self.gas >= self.grenze and (self.letzte_ms or 0) > 1.03 * self.ziel_ms)}
