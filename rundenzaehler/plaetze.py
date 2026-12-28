"""Die sechs Reglerplätze: Wer fährt auf welchem, Handy oder KI? Liefert dem Draht 50-mal je Sekunde, was gesendet werden soll.

Alle Methoden außer befehle(), gebraucht() und zustand() erwarten, dass der Aufrufer die Sperre des Cockpits hält.
Sicherheit: Ein Handy muss sich mindestens alle 0,25 s melden, sonst Gas 0; nach 10 s ist sein Platz wieder frei. Die KI fährt nur
mit Fahrstrom und laufender Abfrage der Control Unit. Funkt ein echter Handregler, gehört der Platz sofort ihm.
"""
import time

import ki
import wege

REGLER = 6
FRISCH = .25                    # so lange gilt ein Befehl vom Handy
WEG = 10.0
BAHN_FRISCH = 1.5               # so alt darf die letzte Antwort der Control Unit sein, damit die KI fährt
SEITE_OFFEN = 90.0              # so lange bleibt der Funk an, nachdem sich zuletzt eine Regler-Seite gemeldet hat
HOECHST = {'sanft': 60, 'mittel': 90, 'voll': 127}
ZIEL_MS = 10000
HANDY, KI = 'handy', 'ki'
STARTPLAETZE = ((-1, .22), (1, .22), (-1, 1.0), (1, 1.0), (-1, 1.35), (1, 1.35))      # Spur (1 innen), Meter vor der Linie: immer zwei nebeneinander.
                                                                    # Innen liegt von .17 bis .48 m vor der Linie die Boxeneinfahrt, zum Teil ohne Strom
STOCKT_FUNK, STOCKT_WLAN = 700, 300                 # ms ohne Lebenszeichen der Bahn und ohne Zeile vom Mac: Der Pi nimmt nach 1 s und nach 0,2 s das Gas weg
KENNENLERNEN, RUHIG = 3.5, 2.0                       # so lange (s) bekommt nur ein Auto ohne Namen Gas; so lange muss es vorher gestanden haben
TIPPEN_AB, TIPPEN_JE_S, TIPPEN_BIS = 2.0, 2.5, 8.5  # Gasstufen beim Antippen: Anfang, je Sekunde mehr, Schluss
TIPPVERSUCHE = 3                            # je Auto, über alle Suchläufe einer Aufstellung
PARKEN = tuple((s, g) for s in (.24, .42, .52, .66, .80) for g in (1, -1))      # hier wartet ein Auto notfalls kurz, bis der Weg frei ist: weder Weiche noch Brücke
OHNE_HALT = (.942, .058)                                                # Boxeneinfahrt und -ausfahrt: Dort hält sie so wenig an wie auf einer Weiche
GAENSEMARSCH = .5                                   # so viele Meter mehr Abstand beim Aufstellen
VERDECKT, VERDECKT_WENIG = 1.5, .5                  # so viele Meter Fahrspur muss jemand verdecken, damit alle halten: viel sofort, wenig erst nach einer Sekunde.
                                                    # Ein Fuß neben der Bahn kam am 27.12.2026 kurz auf 1,0 m, wer hineingriff, auf 6 bis 14 m
ROLLT_WEITER, ROLLT_BLIND = 1.35, .5                # höchstens so lange (s) darf ein Auto beim Halt noch von der Weiche rollen; ohne Bild kürzer. Verdeckt jemand die Bahn,
                                                    # weiß die Kamera nicht mehr, wo es ist
AUSLAUF = .62                                       # Ort, bis zu dem ein Auto im Ziel noch ausrollt: Hinter der Linie versperrt es den anderen den Weg, dort liegen Boxenausfahrt und Weichen.
                                                    # Wer noch nicht im Ziel ist, fährt vor ihm auf die Linie zu
WEG_NETZ = 1.3                                      # so lange (s) darf das Netz ein Auto nicht sehen, bis alle anhalten: In Lücken rechnet es mit dem Tempo der KI weiter
SUCHEN = 2                                          # so oft tippt sie im Rennen ein verschwundenes Auto an, bevor sie um Hilfe bittet
GEDULD = 6.0                                        # so lange (s) wartet die KI hinter etwas ohne Namen, das kaum wie ein Auto aussieht


class Platz:
    def __init__(self, nr):
        self.nr, self.hoechst = nr, 'sanft'
        self.leere()

    def leere(self):
        self.art = self.kennung = self.ki = self.lotse = None       # lotse: KI, die das Auto vom Handy nur an die Startlinie fährt
        self.gas, self.taste, self.zeit = 0.0, False, 0.0
        self.wartet = None                          # seit wann die KI hinter etwas steht
        self.halt_seit, self.rollt = None, False    # seit wann es halten soll; rollt dabei noch von der Weiche


class Plaetze:
    def __init__(self, neu, geaendert, melde, setze_typ, draht=None, uhr=time.monotonic):
        self.neu, self.geaendert, self.melde, self.setze_typ, self.draht, self.uhr = neu, geaendert, melde, setze_typ, draht, uhr
        self.p = {nr: Platz(nr) for nr in range(1, REGLER + 1)}
        self.funk, self.text, self.echt = 'aus' if draht else 'keiner', '', []
        self.wissen, self.merke = {}, lambda wissen: None           # was die KI je Platz über das Auto weiß; speichert das Cockpit
        self.offen_bis, self.auge = 0.0, None                       # auge: Kamera (auge.Auge), setzt das Cockpit
        self.ziel_seit = float('-inf')                              # zuletzt kam ein Auto ins Ziel
        self.bahn_zeit, self.los, self.fertig, self.leer = float('-inf'), False, frozenset(), frozenset()
        self.aufstellung = None                                     # Autos fahren an die Startlinie: {'dann': 'warte', 'los' oder 'ampel', 'fertig': …}
        self.strom, self.protokoll_naechstes, self.boxen = False, 0.0, {}
        self.gefahren = {}                                          # wann die Control Unit welches Auto zuletzt gemeldet hat
        self.gesendet = {}                                          # Gasstufe 0–15 je Platz, für die Anzeige
        self.rollt = {}                                             # mit Netz: (seit, bis) bekommt ein abgeflogenes Auto ohne Nummer kurz Gas
        self.fehlt_seit, self.gemeldet_seit = {}, {}                # mit Netz: seit wann ein KI-Auto nicht zu sehen ist; schon gemeldet
        self.probe = None                                           # alle Autos stehen, eins nach dem anderen wird angetippt: So erkennt sie, welches wo steht
        self.tippversuche, self.tippfehler = {}, None
        self.eingemessen = False                                    # alle Autos einmal angetippt, seitdem hält die Kamera ihre Namen
        self.gesucht, self.suche_ab, self.vermisst = {}, 0.0, False      # im Rennen verschwundene Autos: so oft schon angetippt; wann wieder; dem Nutzer gesagt
        self.viel_seit = None
        self.leute_seit, self.leute_zuletzt, self.leute_gesagt = None, float('-inf'), False      # steht jemand im Bild, halten die KI-Autos an
        self.gelb = None                                            # gelbe Flagge: (seit wann, wer verschwunden ist)
        self.kennenlernen, self.gas_zuletzt, self.dran, self.dran_seit, self.dran_bis, self.war_dran = False, {}, None, 0.0, 0.0, []       # Kennenlernen: wer gerade allein losfährt und wer es schon versucht hat
        self.schreibe_funk, self.funk_gut, self.funk_gemeldet = lambda zeile: None, 0, float('-inf')      # Protokolldatei, setzt das Cockpit
        if draht:
            draht.gebraucht, draht.befehle, draht.zustand, draht.protokoll = self.gebraucht, self.befehle, self.zustand, self.funkbericht

    # ---- für den Draht -------------------------------------------------------------------------

    def gebraucht(self):
        return self.uhr() < self.offen_bis or bool(self.probe) or any(p.art for p in self.p.values())

    def zustand(self, art, text, echt):
        with self.neu:
            for nr in echt:
                p = self.p[nr]
                if p.art:
                    self.melde('warnung', 'Auf Platz %d funkt ein echter Handregler, er übernimmt' % nr)
                    p.leere()
                    self.geaendert()
            if (art, text, echt) != (self.funk, self.text, self.echt):
                if art == 'fehler' and self.funk != 'fehler' and any(p.art for p in self.p.values()):
                    self.melde('fehler', 'Der Funk-Pi ist weg, die Autos halten an')
                self.funk, self.text, self.echt = art, text, list(echt)
                self.geaendert()

    def funkbericht(self, b):
        """Zweimal je Sekunde vom Funk-Pi. Bleiben alle Autos zugleich stehen, steht hier, warum: Hörte der Pi die Bahn nicht, kam vom Mac nichts
        an, oder war beides in Ordnung und der Strom auf der Bahn weg?"""
        with self.neu:
            jetzt = self.uhr()
            faehrt = [p.nr for p in self.p.values() if p.art and self.gesendet.get(p.nr)]
            b = {**b, 'los': self.los, 'cu_ms': round(min(jetzt - self.bahn_zeit, 999) * 1000), 'faehrt': faehrt}
            pause, zeile = b.get('pause_ms') or 0, b.get('zeile_ms') or 0
            if not b.get('beacon') and not pause:                   # eben erst eingeschaltet
                return self.schreibe_funk(b)
            grund = ('Der Funk-Pi hat die Bahn %.1f s lang nicht gehört' % (pause / 1000) if pause > STOCKT_FUNK or not b.get('beacon') else
                     'Der Funk-Pi hat %.1f s lang nichts vom Mac bekommen' % (zeile / 1000) if zeile > STOCKT_WLAN else None)
            schlecht = grund or b['cu_ms'] > 1000
            self.funk_gut = 0 if schlecht else self.funk_gut + 1
            if schlecht or self.funk_gut % 20 == 1:                 # ist alles in Ordnung, reicht alle 10 s eine Zeile
                self.schreibe_funk(b)
            if self.auge:
                self.auge.funk(jetzt, b)
            if grund and self.los and any(p.art == KI and p.ki.los is not None or p.art == HANDY for p in self.p.values()) and jetzt - self.funk_gemeldet > 15:
                self.funk_gemeldet = jetzt
                self.melde('warnung', grund + (' (er meldet Unterspannung)' if b.get('strom') is False else ''))
                if self.auge:
                    self.auge.merke('funkaussetzer', grund)
                self.geaendert()

    def befehle(self, jetzt):
        """{Platz: (gas 0–127, taste)} für alle Plätze, auf denen gefahren wird."""
        erg = {}
        with self.neu:
            if getattr(self.auge, 'v', None) is not None:
                self.auge.v.tippt = bool(self.probe)
            tippen = self._tippe_an(jetzt) if self.probe else {}
            warten = self.p if self.probe or self.tippfehler else self._lerne_kennen(jetzt) if self.auge else ()
            if self.aufstellung and not self.probe:                 # eine laufende Suche darf sich nicht selbst neu starten
                self._stelle_auf(jetzt)
            strom = (self.los or self.strom and self.aufstellung) and jetzt - self.bahn_zeit < BAHN_FRISCH
            bahn = strom and (not self.aufstellung or self.auge.sieht(jetzt))      # an den Start nie blind
            gelb = self._gelbe_flagge(jetzt, bahn)
            for p in self.p.values():
                if p.art == HANDY:
                    if jetzt - p.zeit > WEG:
                        p.leere()
                        self.geaendert()
                        continue
                    frisch = jetzt - p.zeit <= FRISCH
                    if p.lotse:                                     # die KI bringt auch das Auto vom Handy an die Linie, bis der Mensch Gas gibt
                        if frisch and p.gas > .12:
                            p.lotse = None
                        else:
                            vorher = p.lotse.zustand
                            p.lotse.gesehen_als = bool(getattr(self.auge, 'fuehrung', None))
                            erg[p.nr] = p.lotse.schritt(jetzt, bahn and self.funk == 'bereit', self.auge.blick(p.nr, jetzt))
                            if p.lotse.zustand == ki.STEHT != vorher:      # sagte bisher niemandem etwas: Das Aufstellen blieb ewig hängen (Simulation 28.12.2026, Fall 744)
                                self.melde('warnung', 'Das Auto vom Handy auf Platz %d %s' % (p.nr, 'ist abgeflogen. Setz es bitte wieder ein' if p.lotse.verschwunden else 'steht ohne Strom, bitte kurz anschieben'))
                            continue
                    erg[p.nr] = (round(p.gas * HOECHST[p.hoechst]), p.taste) if frisch else (0, False)
                elif p.art == KI:
                    vorher = p.ki.zustand
                    blick = self.auge and self.auge.blick(p.nr, jetzt)
                    if self.aufstellung and p.ki.start_ziel and blick and blick.lage:       # auf dem Weg zum Start im Gänsemarsch, nie nebeneinander: Dort verwechselt die Kamera sie
                        nr = self.aufstellung['vor'].get(p.nr)
                        davor = nr and self.auge.blick(nr, jetzt)
                        weg = (davor.s - blick.s) % 1 * blick.lage.laenge - GAENSEMARSCH if davor else 9.0
                        if weg < 2.5 and (not blick.vorn or weg < blick.vorn[0]):
                            blick = blick._replace(vorn=(max(0.0, weg), davor.tempo * blick.lage.laenge))
                    p.ki.gesehen_als = bool(getattr(self.auge, 'fuehrung', None))
                    p.ki.kamera = bool(self.auge and self.auge.sieht(jetzt) and (blick or not p.ki.zuletzt or not self.auge.im_pulk(p.nr, jetzt, p.ki.zuletzt)))
                    box = bool(blick and blick.lage and blick.lage.box)             # findet mit leerem Tank selbst zur Box
                    dran = not self.aufstellung or p.ki.aufgestellt or p.nr in self.aufstellung['dran'] or p.ki.zustand == ki.STEHT      # wer hängt, darf merken, dass jemand geholfen hat
                    im_ziel = p.nr in self.fertig and not (self.aufstellung and not self.los)
                    p.ki.auslauf = im_ziel and self._noch_unterwegs(jetzt)
                    if im_ziel and blick and blick.lage and (p.ki.auslauf or not AUSLAUF < blick.s < .94):
                        im_ziel = False
                    halt = p.nr in gelb or not dran or not bahn
                    if not halt:
                        p.halt_seit, p.rollt = None, False
                    elif p.halt_seit is None:                       # nie auf einer Weiche ohne Strom stehen bleiben, auch nicht, wenn nur kurz das Bild stockt
                        p.halt_seit, p.rollt = jetzt, p.ki._halt_auf_weiche()
                    else:
                        eng = blick and blick.vorn and blick.vorn[0] < .45      # dann lieber ohne Strom liegen bleiben als auffahren
                        p.rollt = p.rollt and not eng and (jetzt - p.halt_seit < ROLLT_WEITER and p.ki._halt_auf_weiche() if blick else jetzt - p.halt_seit < ROLLT_BLIND)
                    erg[p.nr] = p.ki.schritt(jetzt, (not halt or p.rollt) and p.nr not in warten and strom and self.funk == 'bereit' and not im_ziel and (box or p.nr not in self.leer), blick)
                    vor = blick and blick.lage and blick.vorn and blick.steht and bahn and p.ki.zustand == ki.FAEHRT and p.ki.box != 'drin'
                    if p.ki.start_ziel:                             # wollte noch tanken, aber das Auto davor steht schon am Start: bleibt dahinter, getankt wird nach dem Start
                        vor = (vor and p.ki.box == 'hin' and self.funk == 'bereit' and not p.ki.aufgestellt and blick.vorn[0] < 1.2 and blick.vorn[1] < .05 and
                               all(q.ki.aufgestellt for q in self.p.values() if q.art == KI and q is not p))
                    p.wartet = (p.wartet or jetzt) if vor else None
                    if p.wartet and p.ki.start_ziel:
                        if jetzt - p.wartet > GEDULD:
                            p.ki.aufgestellt, p.wartet = True, None
                    elif p.wartet and jetzt - p.wartet > GEDULD:    # steht da wirklich etwas?
                        p.wartet = jetzt - GEDULD + 1
                        if self.auge.zweifle(p.nr, jetzt):
                            self.auge.merke('ki wartet platz %d' % p.nr, 'Hindernis bei %.2f m, vermutlich keins' % blick.vorn[0])
                    if p.ki.verschwunden and not blick and bahn and self.los and getattr(self.auge, 'fuehrung', None) and not self.probe:
                        gas = self._rollt_es_hervor(p, jetzt)
                        if gas:
                            erg[p.nr] = gas, False
                    if p.ki.zustand == ki.STEHT != vorher and self.auge:
                        self.auge.merke('ki steht platz %d' % p.nr, 'Blick: %s' % (blick and tuple(blick)[:6],))
                    if p.ki.zustand == ki.HALT != vorher:       # ist über die Weiche gerollt und steht jetzt
                        self.geaendert()
                    elif p.ki.zustand != vorher and p.ki.wieder:    # probiert es gleich noch einmal
                        self.geaendert()
                    elif p.ki.zustand == ki.STEHT != vorher:
                        self.melde('warnung', 'Das KI-Auto auf Platz %d %s' % (p.nr, 'ist abgeflogen. Setz es wieder ein, dann fährt es von selbst weiter' if p.ki.verschwunden else 'steht ohne Strom auf einer Weiche, bitte kurz anschieben' if p.ki.ohne_strom else 'ist stehen geblieben' if p.ki.blick else 'kommt nicht mehr an der Linie an'),
                                   'KI-Auto %d hängt fest' % p.nr)
                        self.geaendert()
            erg.update(tippen)
            if self.tippfehler:
                for p in self.p.values():
                    if p.art == KI:
                        erg[p.nr] = (0, False)
            self.gesendet = {nr: gas // 8 for nr, (gas, _) in erg.items()}
            self.gas_zuletzt.update({nr: jetzt for nr, stufe in self.gesendet.items() if stufe})
            if self.auge:
                fest, dabei = self.teilnehmer()
                self.auge.setze_autos(dabei, fest)
                getattr(self.auge, 'setze_modell', lambda *x: None)({p.nr: p.ki.tempo if p.ki.zustand == ki.FAEHRT else 0.0 for p in self.p.values()
                                                                             if p.art == KI and (p.ki.zustand == ki.FAEHRT and p.ki.los is not None or p.ki.zustand == ki.STEHT)},
                                                                            {p.nr: p.ki.frei for p in self.p.values() if p.art == KI and p.ki.zustand == ki.FAEHRT and p.ki.los is not None and not p.ki.box and getattr(p.ki, 'frei', None)})      # ohne Strom fährt es nicht, auch wenn jemand es gerade schiebt
                getattr(self.auge, 'setze_absicht', lambda *x: None)([p.nr for p in self.p.values() if p.art == KI and p.ki.box], [nr for nr, (_, taste) in erg.items() if taste], jetzt)
                self.protokoll_naechstes, lage = (jetzt + .1, self.karte()) if jetzt >= self.protokoll_naechstes else (self.protokoll_naechstes, None)
                self.auge.gas(jetzt, self.gesendet, lage and {nr: {**x, 'taste': int(erg.get(nr, (0, False))[1])} for nr, x in lage.items()})
        return erg

    # ---- welches Auto ist welches? -------------------------------------------------------------

    def erkennen(self, nrn=None, danach=None):
        """Jeden Regler kurz antippen und sehen, was sich bewegt. nrn: nur diese Plätze, sonst alle; danach: was folgt, wenn alle bekannt sind."""
        if not self.auge or not self.auge.karte(self.uhr())['plan']:
            raise ValueError('Dafür muss die Kamera an sein und die Strecke sehen')
        if danach is None:
            self.tippversuche, self.tippfehler = {}, None
        self.probe = {'alle': nrn is None, 'offen': [nr for nr in (nrn or self.p) if nr not in self.echt], 'danach': danach, 'schritt': 'ruhe', 'bis': self.uhr() + 1.0, 'gefragt': list(nrn or ()),
                      'nr': None, 'orte': {}, 'nochmal': 0, 'doppelt': 0, 'vorher': None}
        self.geaendert()

    def _tippstopp(self, nr):
        self.probe = self.aufstellung = None
        self.eingemessen = False
        self.tippfehler = nr
        self.melde('warnung', 'Auto %d %s. Alle KI-Autos halten. Bitte prüfen und neu aufstellen.' % (nr, 'ist nicht zu sehen' if getattr(self.auge, 'fuehrung', None) else 'nach %d Versuchen nicht sicher erkannt' % TIPPVERSUCHE))
        self.geaendert()
        return {}

    def _frage_netz(self, jetzt):
        """Statt anzutippen: Das neuronale Netz erkennt jedes Auto an seinem Aussehen, auch im Stand. Nur wer nicht zu sehen ist, etwa unter der Brücke, bekommt
        kurz Gas und rollt hervor."""
        x, sicht = self.probe, self.auge.sieht(jetzt)
        if x['nr'] and x['schritt'] == 'gas' and sicht:                 # trägt eine fremde Farbe: Was jetzt losrollt, ist es
            self.auge.erkenne(x['nr'], jetzt, allein=True, seit=x['seit'])
        blick = {nr: self.auge.blick(nr, jetzt) for nr in (x['gefragt'] or self.p)} if sicht else {}
        da = {nr for nr, b in blick.items() if b and b.lage and not b.verdeckt}
        if x['nr'] and x['nr'] in da and x['schritt'] == 'gas':         # ist hervorgekommen: ausrollen lassen
            x['nr'], x['schritt'], x['bis'] = None, 'ruhe', jetzt + 1.0
        fehlt = [nr for nr in x['gefragt'] if nr not in da]
        if not sicht or fehlt and self.auge.jemand_davor() and jetzt < x['bis'] + 12:      # wer alle sieht, wartet nicht, auch wenn jemand im Bild steht
            x['nr'], x['schritt'], x['seit'] = None, 'ruhe', jetzt
            x['bis'] = max(x['bis'], jetzt + 1.0) if not sicht else x['bis']
            return {}
        if x['schritt'] == 'gas':
            stufe = TIPPEN_AB + TIPPEN_JE_S * (jetzt - x['seit'])
            if self.funk == 'bereit' and (self.los or self.strom) and stufe < 13:
                return {x['nr']: (int(stufe) * 8 + 4, False)}
            x['nr'], x['schritt'], x['bis'] = None, 'ruhe', jetzt + 1.0
        if jetzt < x['bis'] + (2.0 if fehlt else 0.0):                  # wer eben erst ins Bild kam, braucht ein paar Bilder
            return {}
        if fehlt:
            if self.funk != 'bereit' or not (self.los or self.strom):
                return {}
            nr = min(fehlt, key=lambda n: self.tippversuche.get(n, 0))
            if self.tippversuche.get(nr, 0) < TIPPVERSUCHE:
                self.tippversuche[nr] = self.tippversuche.get(nr, 0) + 1
                x['nr'], x['schritt'], x['seit'] = nr, 'gas', jetzt
                return {}
            if x['danach'] is not None:
                return self._tippstopp(nr)
        return self._erkannt(x, da, jetzt)

    def _erkannt(self, x, orte, jetzt):
        """Die Suche ist fertig, orte: Plätze der gefundenen Autos"""
        self.probe, self.eingemessen = None, x['danach'] is not None
        for nr in orte:                                             # galt als abgeflogen und ist wieder da
            if self.p[nr].art == KI and self.p[nr].ki.verschwunden:
                self.p[nr].ki.weiter()
        self.gas_zuletzt.update(dict.fromkeys(orte, jetzt))
        if x['alle']:
            self.wissen['bahn'] = sorted(orte)
            self.merke(self.wissen)
        self.melde('info', 'Erkannt: ' + (', '.join('Auto %d' % nr for nr in sorted(orte)) or 'kein Auto'))
        fehlt = [] if x['alle'] else sorted(set(x['gefragt']) - set(orte))
        if fehlt:
            self.melde('info', ' und '.join('Auto %d' % nr for nr in fehlt) + (' ist nicht zu sehen' if getattr(self.auge, 'fuehrung', None) else ' hat sich beim Antippen nicht bewegt'))
        self.geaendert()
        if x['danach'] is not None:
            self.aufstellen(x['danach'], erkannt=True)
        return {}

    def _tippe_an(self, jetzt):
        if getattr(self.auge, 'fuehrung', None):
            return self._frage_netz(jetzt)
        x = self.probe
        if self.funk != 'bereit' or not (self.los or self.strom) or not self.auge.sieht(jetzt):
            x['schritt'], x['bis'] = 'ruhe', jetzt + 1.6            # der Pi hört erst 1,5 s zu, bevor er sendet
            if x['nr']:
                x['offen'].insert(0, x['nr'])
                x['nr'] = None
            return {}
        if x['nr'] and self.auge.jemand_davor():
            x['gestoert'] = True                                    # Beine im Bild schieben Markierungen herum: Was sich dabei bewegt hat, beweist nichts
        if x['schritt'] == 'gas':
            stufe = TIPPEN_AB + TIPPEN_JE_S * (jetzt - x['seit'])
            if self.auge.bewegt(x['vorher']):
                x['schritt'], x['bis'] = 'rollt', jetzt + 1.4
            elif stufe >= (TIPPEN_BIS if x['alle'] else 13):                               # hier hört keins
                x['schritt'], x['bis'], x['nr'] = 'ruhe', jetzt + .4, None
            else:
                return {x['nr']: (int(stufe) * 8 + 4, False)}
        if jetzt < x['bis']:
            return {x['nr']: (0, False)} if x['nr'] else {}
        if self.auge.jemand_davor() and jetzt < x['bis'] + 12:      # Beine im Bild: warten, bis sie weg sind
            return {x['nr']: (0, False)} if x['nr'] else {}
        if x['schritt'] == 'rollt':
            o = self.auge.was_fuhr(x['vorher'], x['orte'])
            if o and o['neu'] is not None and ((o['neu'] - o['alt']) % 1 * self.auge.karte(jetzt)['laenge'] > .9 or x.get('gestoert')
                    or o.get('auto') is not None and (getattr(o['auto'], 'menge', 9) < 5.5 or (o['neu'] - o['alt']) % 1 * self.auge.karte(jetzt)['laenge'] < .07)):      # zu blass oder nur gezittert: Fehler im Bild der leeren Bahn
                o = None                                            # so weit rollt keins nach dem Antippen: Da stimmt etwas nicht
            doppelt = [n for n, q in x['orte'].items() if n != x['nr'] and o and o.get('auto') is not None and q.get('auto') is o['auto']]
            if doppelt and x['doppelt'] < 3:                        # dasselbe Auto fuhr schon einmal: Eins von beiden hat es nur angeschoben. Beide noch einmal, das frühere zuerst
                x['doppelt'] += 1
                del x['orte'][doppelt[0]]
                x['offen'][:0] = [doppelt[0], x['nr']]
            elif o and o['neu'] is not None:
                x['orte'][x['nr']] = o
            elif x['nochmal'] < 2:                                  # nicht eindeutig: noch einmal antippen
                x['nochmal'] += 1
                x['offen'].insert(0, x['nr'])
            x['nr'], x['schritt'] = None, 'ruhe'
        if x['offen']:
            x['vorher'] = self.auge.still()
            if x['vorher']:
                nr = x['offen'].pop(0)
                if self.tippversuche.get(nr, 0) >= TIPPVERSUCHE:
                    return self._tippstopp(nr)
                self.tippversuche[nr] = self.tippversuche.get(nr, 0) + 1
                x['nochmal'] = x['nochmal'] if nr == x.get('letzter') else 0
                x['nr'], x['letzter'], x['schritt'], x['seit'], x['gestoert'] = nr, nr, 'gas', jetzt, False
            return {}
        if x['danach'] is not None:
            for nr in x['gefragt']:
                if nr not in x['orte'] and self.tippversuche.get(nr, 0) >= TIPPVERSUCHE:
                    return self._tippstopp(nr)
        self.auge.setze_namen(x['orte'], jetzt)
        return self._erkannt(x, x['orte'], jetzt)

    def _gelbe_flagge(self, jetzt, bahn):
        """Im Rennen nur mit KI-Autos: Ist eins nicht mehr zu sehen, halten alle an, bis es wiedergefunden ist. Steht es irgendwo unerkannt, führe sonst das
        nächste auf. Das gilt auch, wenn es als abgeflogen gilt: Am 27.12.2026 um 17:52 endete der Halt genau dann, und Rot fuhr auf Hellblau auf.
        Liefert die Plätze, die so lange kein Gas bekommen."""
        fest, dabei = self.teilnehmer()
        faehrt = {p.nr for p in self.p.values() if p.art == KI and p.ki.zustand == ki.FAEHRT}      # auch wer im Ziel ist und ausrollt
        unsere = [p for p in self.p.values() if p.art == KI and p.ki.zustand != ki.HALT and p.nr not in self.fertig]
        if self.probe:                                              # tippt gerade an, dabei halten ohnehin alle
            return ()
        if getattr(self.auge, 'fuehrung', None):
            return self._melde_vermisste(jetzt, bahn, unsere)
        if not self.auge or not bahn or self.aufstellung or not self.los or not fest or any(self.p[nr].art != KI for nr in dabei) or not self.auge.sieht(jetzt):
            self.gelb = self.leute_seit = self.viel_seit = None
            return ()
        if self._jemand_greift_ein(jetzt):
            self.gelb, self.gesucht, self.vermisst = (jetzt, set()), {}, False      # wer danach fehlt, wird ab dann gesucht
            return faehrt
        def alter(p):
            b = self.auge.blick(p.nr, jetzt)
            return jetzt - (b.bild_t if b and b.lage else p.ki.gesehen if p.ki.gesehen is not None else jetzt)
        lange = WEG_NETZ if getattr(self.auge, 'fuehrung', None) else .9
        weg = {p.nr for p in unsere if alter(p) > (lange if self.gelb is None else .3)}
        self.gesucht = {nr: n for nr, n in self.gesucht.items() if nr in weg}
        if not weg:
            self.gelb, self.vermisst = None, False
            return ()
        if self.gelb is None:
            self.gelb = jetzt, weg
        if jetzt - self.gelb[0] > 3 and jetzt - self.leute_zuletzt > 2 and jetzt >= self.suche_ab:      # alle stehen: nur das verschwundene antippen, daran erkennt sie es
            dran = [nr for nr in sorted(weg) if self.gesucht.get(nr, 0) < SUCHEN]
            self.suche_ab = jetzt + 6
            if dran:
                self.gesucht.update({nr: self.gesucht.get(nr, 0) + 1 for nr in dran})
                self.erkennen(dran)
            elif not self.vermisst:
                self.vermisst = True
                self.melde('warnung', '%s sehe ich nicht mehr. Alle warten, bis es wieder auf der Bahn steht' % ' und '.join('Auto %d' % nr for nr in sorted(weg)))
        return faehrt

    def _noch_unterwegs(self, jetzt):
        """Fährt noch jemand das Rennen zu Ende? Dann rollen die Autos im Ziel gemütlich weiter: Eins, das nach einem Abflug noch eine Runde vor sich hatte, kam an denen nicht vorbei,
        die auf seiner Spur standen (Simulation 28.12.2026, Fall 106). Nach 90 s ist Schluss."""
        fest, dabei = self.teilnehmer()
        return bool(self.los and set(dabei) - self.fertig) and jetzt - self.ziel_seit < 90

    def _rollt_es_hervor(self, p, jetzt):
        """Ein KI-Auto ist abgeflogen und für das Netz nur ein Auto ohne Nummer, etwa in fremder Farbe. Steht so eins auf der Bahn, bekommt der Platz alle 4 s kurz etwas Gas:
        Was dann losrollt, ist es. Die anderen fahren währenddessen weiter."""
        if not self.auge.fuehrung.fremde:
            return 0
        seit, bis = self.rollt.get(p.nr, (0.0, 0.0))
        if jetzt > bis + 4:
            seit, bis = self.rollt[p.nr] = jetzt, jetzt + 1.6
            self.auge.gas_frage = None
        if jetzt > bis:
            return 0
        if self.auge.erkenne(p.nr, jetzt, allein=True, seit=seit):
            self.rollt[p.nr] = seit, jetzt
            return 0
        return int(TIPPEN_AB + 4 * (jetzt - seit)) * 8 + 4

    def _melde_vermisste(self, jetzt, bahn, unsere):
        """Mit Netz hält niemand an, nur weil jemand im Bild steht oder ein Auto fehlt (Wunsch vom 28.12.2026: Das Spiel soll weitergehen). Wer steht oder auf der Bahn
        liegt, ist als Hindernis zu sehen, wer verdeckt ist, bleibt an seinem Ort eins. Das fehlende Auto selbst bekommt kein Gas, bis es wieder zu sehen ist."""
        self.gelb = self.leute_seit = self.viel_seit = None
        if not self.los or not bahn or self.aufstellung or not self.auge.sieht(jetzt):
            self.fehlt_seit = {}
            return ()
        weg = {p.nr for p in unsere if not self.auge.blick(p.nr, jetzt)}
        self.fehlt_seit = {nr: self.fehlt_seit.get(nr, jetzt) for nr in weg}
        for nr, seit in self.fehlt_seit.items():
            if jetzt - seit > 5 and seit != self.gemeldet_seit.get(nr):
                self.gemeldet_seit[nr] = seit
                self.melde('warnung', 'Auto %d sehe ich nicht mehr. Die anderen fahren weiter. Setz es wieder ein, dann fährt es von selbst los' % nr)
        return ()

    def _jemand_greift_ein(self, jetzt):
        """Verdeckt jemand ein größeres Stück der Bahn? Am Rand eines Beins bleibt die Verfolgung kleben, und das Auto fährt blind weiter (Simulation 27.12.2026,
        Fall 548). Ein Fuß neben der Bahn zählt nicht: Am 27.12.2026 blieb Weiß deshalb auf der Weiche liegen."""
        if hasattr(self.auge, 'verdeckte_meter'):
            meter = self.auge.verdeckte_meter()
        else:
            meter = 99.0 if getattr(self.auge, 'jemand_davor', bool)() else 0.0
        if meter > VERDECKT_WENIG:
            self.leute_seit, self.leute_zuletzt = self.leute_seit or jetzt, jetzt
            if meter > VERDECKT:
                self.viel_seit = self.viel_seit or jetzt
        elif jetzt - self.leute_zuletzt > .5:
            self.leute_seit, self.viel_seit, self.leute_gesagt = None, None, False
        if not (self.viel_seit is not None and jetzt - self.viel_seit > .25 or self.leute_seit is not None and jetzt - self.leute_seit > 1):
            return False
        if jetzt - self.leute_seit > 1.5 and not self.leute_gesagt:
            self.leute_gesagt = True
            self.melde('info', 'Jemand steht im Bild. Die Autos warten, bis die Bahn wieder zu sehen ist')
        return True

    def _lerne_kennen(self, jetzt):
        """Autos ohne Namen am Losfahren erkennen, ganz ohne Farbe: Nur eins bekommt Gas, und was sich dann bewegt, ist es. Liefert die Plätze,
        die solange warten. Wer beim Fahren kurz nicht zu sehen ist, wartet nicht."""
        if self.gelb is not None or self.aufstellung and self._alle_unsere(None):      # dort fährt immer nur eins, und wer fehlt, wird angetippt
            self.kennenlernen, self.dran, self.war_dran = False, None, []
            return ()
        fremd = [p.nr for p in self.p.values() if p.art == KI and p.ki.zustand == ki.FAEHRT and not self.auge.blick(p.nr, jetzt)]
        if self.dran not in fremd:
            self.dran = None
        steht = lambda nr, dauer: jetzt - self.gas_zuletzt.get(nr, float('-inf')) > dauer
        if not fremd or not self.auge.sieht(jetzt) or not self.kennenlernen and not all(steht(nr, RUHIG) for nr in fremd):
            self.kennenlernen, self.dran, self.war_dran = False, None, []
            if len(fremd) == 1 and not steht(fremd[0], 1.0) and not getattr(self.auge, 'jemand_davor', bool)():      # ohne Gas fährt es nicht: Was sich da bewegt, ist etwas anderes
                self.auge.erkenne(fremd[0], jetzt)
            return ()
        self.kennenlernen = True
        darf = (self.los or self.strom and self.aufstellung) and self.funk == 'bereit'
        if self.dran is not None and not darf:                      # die Zeit läuft erst, wenn es Gas bekommt
            self.dran_seit, self.dran_bis = jetzt, jetzt + KENNENLERNEN
        elif self.dran is not None and jetzt > self.dran_bis:       # klappt es nicht, etwa weil es das Auto davor schiebt, kommt erst ein anderes dran
            fahrer = self.p[self.dran].ki
            fahrer.gas = min(ki.SCHWERGAENGIG, fahrer.gas + 12)     # am 26.12.2026 fuhr ein Auto erst mit Stufe 6 los, die anderen mit 3
            self.dran = None
        if self.dran is None:
            if self.auge.faehrt_vorbei(jetzt) or not all(steht(nr, 1.0) for nr in fremd):
                return fremd                                        # erst muss Ruhe sein
            self.war_dran = [nr for nr in self.war_dran if nr in fremd]
            if len(self.war_dran) >= len(fremd):
                self.war_dran = []
            self.dran = next(nr for nr in self.auge.wer_zuerst(fremd, jetzt) if nr not in self.war_dran)
            self.war_dran.append(self.dran)
            self.dran_seit, self.dran_bis = jetzt, jetzt + KENNENLERNEN
        allein = all(self.p[nr].art == KI for nr in self.teilnehmer()[1])
        if self.auge.erkenne(self.dran, jetzt, allein=allein, seit=self.dran_seit) == 'zwei':
            self.dran_bis = 0.0                                     # schiebt das Auto davor: Das muss zuerst weg
        return [nr for nr in fremd if nr != self.dran]

    # ---- für die Steuerung ---------------------------------------------------------------------

    # ---- an die Startlinie ---------------------------------------------------------------------

    def aufstellen(self, dann='warte', erkannt=False):
        """Alle Autos, die der Mac fährt, vor die Startlinie bringen, hinter die, die dort schon stehen. dann: 'warte' auf „Losfahren“,
        'los' (Training, Qualifying: sobald der Mensch losfährt, ohne Mensch nach 3 s) oder 'ampel'."""
        if not self.auge or not self.auge.karte(self.uhr())['plan'] or not getattr(self.auge, 'an', True):
            raise ValueError('Dafür muss die Kamera an sein und die Strecke sehen')
        self.losfahren()
        if not erkannt:
            self.tippversuche, self.tippfehler = {}, None
        if not erkannt and getattr(self.auge, 'fuehrung', None):        # das Netz kennt sie am Aussehen, auch wenn Menschen mitfahren
            unsere = [p.nr for p in self.p.values() if p.art == KI]
            if unsere:
                self.erkennen(unsere, danach=dann)
                return
        elif not erkannt and all(self.p[nr].art == KI for nr in self.teilnehmer()[1]):
            unsicher = self.auge.pruefe_namen(self.uhr()) or []
            if not self.eingemessen:                                # Wunsch vom 26.12.2026: antippen, bevor alle an den Start gehen
                unsicher = self.teilnehmer()[1]
            if unsicher:
                self.erkennen(sorted(set(unsicher)), danach=dann)
                return
        self.aufstellung = {'dann': dann, 'fertig': False, 'seit': self.uhr(), 'naechste': 0.0, 'platz': {}, 'dran': set(), 'ab': {}, 'vor': {}, 'runde': None, 'nah': False, 'ziele': []}
        for p in self.p.values():
            if p.art == HANDY and self.auge.blick(p.nr, self.uhr()):
                p.lotse = ki.Ki(ZIEL_MS, wissen=self.wissen.get(str(p.nr)))
        self.geaendert()

    def losfahren(self):
        if self.aufstellung:
            self.aufstellung = None
            for p in self.p.values():
                p.lotse = None
                if p.ki:
                    p.ki.starte()
            self.geaendert()

    def _stelle_auf(self, jetzt):
        auf = self.aufstellung
        if jetzt < auf['naechste']:
            return
        auf['naechste'] = jetzt + .2
        karte = self.auge.karte(jetzt)
        if auf['fertig']:                                           # Wer einmal steht, bleibt stehen, was auch immer die Kamera danach glaubt. Am 27.12.2026 um 13:03 plante sie neu, und Dunkel fuhr in Hellblau
            auf['dran'], auf['vor'] = set(), {}
            for p in self.p.values():
                k = p.lotse or p.ki
                if k and k.start_ziel:
                    k.aufgestellt = True
            if auf['dann'] == 'los':
                self._los_mit_dem_menschen(jetzt, karte, auf)
            return
        fahrer = {p.nr: p.lotse or p.ki for p in self.p.values() if p.lotse or p.art == KI and (p.ki.zustand != ki.STEHT or not p.ki.start_ziel)}
        einzeln = karte['plan'] and self._alle_unsere(karte)
        if einzeln:
            self._eins_nach_dem_anderen(jetzt, karte, fahrer, auf)
            if self.tippfehler:
                return
        elif karte['plan']:
            da = {a['nr'] for a in karte['autos'] if a['art'] != 'daneben'} & set(fahrer)
            if auf['runde'] is None and (len(da) == len(fahrer) or jetzt - auf['seit'] > 2):
                auf['runde'] = self._einfuehrungsrunde(karte, fahrer)
            if auf['runde'] is not None:
                self._verteile(karte, fahrer, auf['platz'], auf['runde'])
                self._wer_faehrt(karte, fahrer, auf)
            if auf['runde'] is not None and self._sucht_vermisste(jetzt, fahrer, da, auf):
                return
        fehlt = any(p.art == KI and p.ki.zustand == ki.STEHT and p.ki.start_ziel for p in self.p.values())      # abgeflogen: Da muss erst jemand helfen
        fertig = bool(fahrer) and not fehlt and all(k.aufgestellt for k in fahrer.values())
        if fertig != auf['fertig']:
            auf['fertig'], auf['seit'] = fertig, jetzt
            if fertig:
                self.melde('info', 'Die Autos stehen am Start')
            self.geaendert()

    def _los_mit_dem_menschen(self, jetzt, karte, auf):
        fahrer = {p.nr for p in self.p.values() if p.lotse or p.art == KI}
        mensch = [a for a in karte['autos'] if a['nr'] not in fahrer and a['art'] != 'daneben'] + karte['fremd']
        if any(a['v'] > .3 for a in mensch) if mensch else jetzt - auf['seit'] > 3:
            self.losfahren()

    def _alle_unsere(self, karte):
        """Fährt der Mac alle Autos auf der Bahn? Dann plant er ihre Wege."""
        fest, dabei = self.teilnehmer()
        if getattr(self.auge, 'fuehrung', None) and any(z.neben is None for z in self.auge.fuehrung.fremde):      # da steht noch eins, das niemand von uns fährt
            return False
        return fest and all(self.p[nr].art == KI or self.p[nr].lotse for nr in dabei) and 1 < len(dabei) <= 4

    def _eins_nach_dem_anderen(self, jetzt, karte, fahrer, auf):
        """Wunsch vom 27.12.2026: Erst steht der Weg fest, dann fährt genau ein Auto an den Start. Das nächste fährt, wenn es steht. Rot war am selben Tag in
        Weiß gefahren, als mehrere zugleich unterwegs waren."""
        L, auf['dran'], auf['vor'] = karte['laenge'], set(), {}
        autos = {a['nr']: a for a in karte['autos'] if a['art'] != 'daneben'}
        spur = lambda a: 2 if a['quer'] > .09 else 1 if a['quer'] > 0 else -1
        alle = [p.nr for p in self.p.values() if p.art == KI or p.lotse]
        netz = wege.Netz(L, karte['weichen'])
        zug = auf.get('zug')
        if zug:
            nr, ziel = zug
            k = self.p[nr].lotse or self.p[nr].ki
            if nr not in fahrer or k.zustand == ki.STEHT:           # hängt oder ist abgeflogen: Alle warten, bis jemand geholfen hat
                auf['nah'] = False
                return
            if k.aufgestellt:
                auf['zug'], auf['ruhig_seit'], auf['fort'] = None, jetzt, None
                if ziel not in auf['ziele']:                        # nur zur Seite gefahren
                    k.start_ziel, k.aufgestellt = None, False
            else:
                a, weg = autos.get(nr), [n for n in alle if n != nr and (n not in autos or autos[n].get('alter', 0) > 1.5)]
                auf['weg_seit'] = (auf.get('weg_seit') or jetzt) if weg else None
                heikel = a and any(-.6 < ((a['s'] - w + .5) % 1 - .5) * L < .7 for w in (*karte['weichen'], *OHNE_HALT))
                if weg and not heikel:                              # ein anderes ist nicht zu sehen: anhalten. In der Simulation schob sonst eins ein unsichtbares vor sich her
                    auf['fort'] = None
                    if jetzt - auf['weg_seit'] > 5:
                        k.start_ziel, auf['zug'], auf['ruhig_seit'] = None, None, jetzt
                    return
                auf['dran'] = {nr}
                wo, seit = auf.get('fort') or (None, jetzt)
                if a and (wo is None or abs((a['s'] - wo + .5) % 1 - .5) * L > .08):
                    auf['fort'] = a['s'], jetzt
                elif jetzt - seit > 9:                              # kommt nicht voran: neu nachsehen, wer wo steht, und neu planen; beim zweiten Mal um Hilfe bitten
                    k.start_ziel, auf['zug'], auf['fort'], auf['dran'], auf['fest'] = None, None, None, set(), auf.get('fest', 0) + 1
                    if auf['fest'] % 2 == 0:
                        self.melde('warnung', 'Auto %d kommt nicht weiter. Schieb es bitte ein Stück, oder räum weg, was davor steht' % nr, 'Auto %d kommt nicht weiter' % nr)
                    return
                if a and not auf['nah']:
                    vor = (ziel[0] - a['s']) % 1 * L
                    w = netz.weg((a['s'], spur(a)), ziel, [(b['s'], spur(b)) for n, b in autos.items() if n != nr])
                    if w:
                        self._gib_weg(k, a['s'], spur(a), vor, w, L, auf)
                    elif a['v'] < .1:                               # inzwischen steht etwas im Weg: neu planen
                        k.start_ziel, auf['zug'] = None, None
                return
        fehlt = [nr for nr in alle if nr not in autos or autos[nr].get('alter', 0) > 1.0]
        if fehlt:
            auf.setdefault('ruhig_seit', jetzt)
            self._sucht_vermisste(jetzt, {nr: self.p[nr].lotse or self.p[nr].ki for nr in alle}, set(alle) - set(fehlt), auf, any(autos[nr]['v'] > .1 for nr in alle if nr not in fehlt))      # was rollt, sagt die Kamera, nicht das Modell der KI, das bleibt beim Anhalten stehen. Auch eins, das eben noch ohne Strom lag
            return
        ort, ref = {nr: autos[nr]['s'] for nr in alle}, auf.get('ref')
        if not ref or any(abs((ort[nr] - ref.get(nr, 9) + .5) % 1 - .5) * L > .10 for nr in alle) or any(self.p[nr].ki and self.p[nr].ki.zustand == ki.STEHT for nr in alle):
            auf['ref'], auf['ruhig_seit'] = ort, jetzt               # es zählt, ob sich etwas bewegt, nicht das geschätzte Tempo
        if any(autos[nr].get('alter', 0) > .35 for nr in alle):     # losgefahren wird nur, wenn jetzt gerade alle zu sehen sind
            auf['ruhig_seit'] = jetzt
        if jetzt - auf.get('ruhig_seit', -9) < .6:
            return
        orte = {nr: (autos[nr]['s'], spur(autos[nr])) for nr in alle}
        auf['ziele'] = [((-m / L) % 1, g) for g, m in STARTPLAETZE[:len(alle)]]
        plan = netz.plan(orte, auf['ziele'], PARKEN)
        if plan is None:                                            # lieber etwas ungenauer nebeneinander als gar nicht
            plan = netz.plan(orte, auf['ziele'], PARKEN, genau=.26)
        if plan is None:
            if not auf.get('gesagt'):
                auf['gesagt'] = True
                self.melde('warnung', 'Für die Autos gibt es so keinen freien Weg an den Start. Setz bitte eins an eine andere Stelle')
            auf['ruhig_seit'] = jetzt + 2
            return
        auf['gesagt'] = False
        if not plan:                                                # alle stehen richtig
            for nr in alle:
                k = self.p[nr].lotse or self.p[nr].ki
                if not k.aufgestellt:
                    ziel = min(auf['ziele'], key=lambda z: abs((z[0] - orte[nr][0] + .5) % 1 - .5) + (z[1] != orte[nr][1]))
                    k.stelle_auf(*ziel)
                    k.aufgestellt = True
            return
        nr, ziel = plan[0]
        k = self.p[nr].lotse or self.p[nr].ki
        k.start_ziel, k.aufgestellt = None, False
        k.stelle_auf(*ziel)
        auf['zug'], auf['nah'], auf['dran'], auf['fort'] = (nr, ziel), False, {nr}, (orte[nr][0], jetzt)
        w = netz.weg(orte[nr], ziel, [o for n, o in orte.items() if n != nr])
        if w:                                                       # gleich mitgeben, sonst hält es sich auf der falschen Spur schon für angekommen
            self._gib_weg(k, *orte[nr], (ziel[0] - orte[nr][0]) % 1 * L, w, L, auf)

    def _gib_weg(self, k, ort, spur, vor, w, L, auf):
        auf['weg'] = w
        k.runde = 2 if w[0] > vor + L / 2 else 1 if vor > .7 * L else 0
        k.weiche_soll = next((g for s, g in w[1] if (s - ort) % 1 * L < 1.5), spur)
        auf['nah'] = w[0] < .8

    def _sucht_vermisste(self, jetzt, fahrer, da, auf, rollt=None):
        """Weiß die Kamera von einem Auto nicht mehr, welches es ist, und alle anderen stehen, wird es noch einmal angetippt."""
        weg = [nr for nr in fahrer if nr not in da and self.p[nr].art == KI and not self.auge.blick(nr, jetzt)]
        if not weg or (any(k.tempo > .06 for nr, k in fahrer.items() if nr in da) if rollt is None else rollt):
            auf['ruhig_seit'] = jetzt
            return False
        for nr in sorted(weg):
            if self.tippversuche.get(nr, 0) >= TIPPVERSUCHE:
                self._tippstopp(nr)
                return True
        if jetzt - auf.get('ruhig_seit', jetzt) < 2.5:
            return False
        self.erkennen(sorted(weg), danach=auf['dann'])
        return True

    def _wer_faehrt(self, karte, fahrer, auf):
        """Nicht alle auf einmal: Losfahren darf, wer voraus zwei Meter Luft hat, und nicht, während gerade ein anderes vorbeikommt.
        Dicht beieinander verwechselt die Kamera sie."""
        L, ort = karte['laenge'], {a['nr']: a['s'] for a in karte['autos'] if a['nr'] in fahrer and not fahrer[a['nr']].aufgestellt}
        luft = {nr: min(((q - s) % 1 * L for n, q in ort.items() if n != nr), default=L) for nr, s in ort.items()}
        davor = {nr: min(((q - s) % 1 * L, n) for n, q in ort.items() if n != nr) for nr, s in ort.items() if len(ort) > 1}
        auf['vor'] = {nr: n for nr, (weg, n) in davor.items() if weg < 3}      # keins fährt neben ein anderes, das auch noch unterwegs ist
        jetzt, ab = self.uhr(), auf['ab']
        # wer einmal dran ist, bleibt dran, auch wenn die Kamera ihn kurz nicht sieht: nie auf einer Weiche oder unter der Brücke halten
        dran = {nr for nr in auf['dran'] if nr in fahrer and not fahrer[nr].aufgestellt}
        rollt = {nr for nr in dran & set(ort) if fahrer[nr].tempo > .1 or jetzt - ab.get(nr, 0) < 1.5}
        for nr in sorted(set(ort) - dran, key=luft.get, reverse=True):
            if luft[nr] > 2 and not any((ort[nr] - ort[n]) % 1 * L < 2 for n in rollt) or not rollt:
                dran.add(nr)
                rollt.add(nr)
                ab[nr] = jetzt
        auf['dran'] = dran or set(fahrer)

    @staticmethod
    def _weg(a, fahrer, L):
        """Meter bis zur Linie, mit der Einführungsrunde"""
        vor, runde = (-a['s']) % 1 * L, fahrer.runde
        return vor + (L if runde == 2 and vor < L - 1.6 or runde == 1 and vor < 1.6 else 0)

    def _fremde(self, karte, fahrer):
        """Autos, die hier niemand steuert: (Spur, Meter bis zur Linie). Fahren alle Teilnehmer von selbst, gibt es keine, dann sind es Lichtflecken."""
        fest, dabei = self.teilnehmer()
        netz = getattr(self.auge, 'fuehrung', None)                 # es sieht nur wirkliche Autos: Auch ein Ghostcar, das niemand gemeldet hat, steht auf seinem Startplatz
        andere = [] if fest and dabei and set(dabei) <= set(fahrer) and not netz else [*(a for a in karte['autos'] if a['nr'] not in fahrer and a['art'] != 'daneben'), *karte['fremd']]
        vor = lambda a: (-a['s']) % 1 * karte['laenge']
        return [(1 if a['quer'] > 0 else -1, vor(a)) for a in andere if a['v'] < .15 and vor(a) < 4]

    def _einfuehrungsrunde(self, karte, fahrer):
        """Welche Autos erst noch eine Runde drehen, damit am Ende je zwei nebeneinander stehen: so wenige wie möglich, und immer die vordersten,
        denn an denen kämen die anderen nicht vorbei."""
        L, weiche = karte['laenge'], max(karte['weichen'])
        box = {a['nr'] for a in karte['autos'] if a['nr'] in fahrer and a['quer'] > .09 and (-a['s']) % 1 * L < .6}      # aus der Boxengasse geht es nur mit einer Runde
        if self._fremde(karte, fahrer):                             # dort steht schon jemand: nur noch dahinter, vorbei kommt keins
            return box
        autos = sorted((a for a in karte['autos'] if a['nr'] in fahrer and a['art'] != 'daneben' and a['nr'] not in box), key=lambda a: (-a['s']) % 1 * L)
        schoen = set(STARTPLAETZE[:len(autos)])
        for k in range(len(autos)):
            reihe = [(a['nr'], (-a['s']) % 1 * L, (1, -1) if a['s'] < weiche - .08 else (1 if a['quer'] > 0 else -1,)) for a in autos[k:]]
            reihe += [(a['nr'], 2 * L, (1, -1)) for a in autos[:k]]
            plan = self._plane(reihe, {1: [], -1: []}, [], {}, .1)
            if set(plan.values()) == schoen and all(plan[nr][1] < weg + .1 for nr, weg, _ in reihe):
                return box | {a['nr'] for a in autos[:k]}
        return box | {a['nr'] for a in autos}

    @staticmethod
    def _plane(reihe, belegt, steht, platz, zurueck=.16):
        """Vorn zuerst: Jedes Auto bekommt den vordersten freien Startplatz, den es erreicht, ohne ein anderes zu überholen.
        reihe: [(Platz, Meter bis zur Linie, Spuren, die es noch erreicht)]"""
        plan = {}
        for nr, weg, spuren in reihe:
            frei = lambda spur, m: (spur in spuren and m < weg + zurueck and all(m > b + .25 for b in belegt[spur]) and
                                    not any(sp == spur and m - .28 < b < weg for sp, b in steht))
            wahl = platz.get(nr)                                    # einmal zugeteilt, bleibt es dabei, solange der Platz frei ist
            vorn = STARTPLAETZE[:len(reihe) + len(steht)]            # es sei denn, weiter vorn ist inzwischen einer frei geworden
            if not wahl or not frei(*wahl) or wahl not in vorn and any(frei(*p) and p[1] < wahl[1] for p in vorn):
                dahinter = {spur: max([b + .30 for b in belegt[spur]] + [b + .30 for sp, b in steht if sp == spur and b < weg] + [.14]) for spur in spuren}
                wahl = next((p for p in STARTPLAETZE if frei(*p)), None) or min(((spur, m if spur < 0 else max(1.0, m)) for spur, m in dahinter.items()), key=lambda p: p[1])
            plan[nr] = wahl
            belegt[wahl[0]].append(wahl[1])
        return plan

    def _verteile(self, karte, fahrer, platz, runde):
        L, weiche = karte['laenge'], max(karte['weichen'])
        ort = {a['nr']: a for a in karte['autos'] if a['art'] != 'daneben' and a['nr'] in fahrer}
        steht, reihe = self._fremde(karte, fahrer), []
        steht_fremd = bool(steht)
        for nr, a in ort.items():
            if nr in runde and fahrer[nr].start_ziel is None:
                fahrer[nr].stelle_auf(0.0, -1, True)                # den genauen Platz gibt es gleich
            weg, hier = self._weg(a, fahrer[nr], L), 1 if a['quer'] > 0 else -1
            if fahrer[nr].aufgestellt and weg < 4 and not steht_fremd and any(p[0] == hier and p[1] < weg - .4 and p not in platz.values() for p in STARTPLAETZE[:len(ort)]) and \
                    not any(n != nr and (b['quer'] > 0) == (hier > 0) and (-b['s']) % 1 * L < weg for n, b in ort.items()):
                platz.pop(nr, None)                                 # vor ihm ist ein Startplatz frei geblieben: aufrücken
                fahrer[nr].aufgestellt = False
                reihe.append((nr, weg, (hier,)))
            elif fahrer[nr].aufgestellt:
                steht.append((hier, weg if weg < L / 2 else 0))
            else:
                reihe.append((nr, weg, (1, -1) if weg > L or a['s'] < weiche + (.015 if nr in platz else -.08) else (hier,)))      # hinter der letzten Weiche bleibt sie auf ihrer Spur
        for nr, wahl in self._plane(sorted(reihe, key=lambda r: r[1]), {1: [], -1: []}, steht, platz).items():
            platz[nr] = wahl
            fahrer[nr].stelle_auf((-wahl[1] / L) % 1, wahl[0])

    def bahn(self, los, fertig=(), leer=(), tank=None, strom=None, noch=None):
        """Nach jeder Antwort der Control Unit. los: Strom an und es darf gefahren werden; fertig: Autos im Ziel; leer: Tank leer,
        solche Autos hält die Control Unit an; tank: {Platz: (Stand 0–15 oder None, in der Box)};
        noch: {Platz: höchstens so viele Runden bis ins Ziel}"""
        for nr, (stand, box) in (tank or {}).items():
            alt, self.boxen[nr] = self.boxen.get(nr), (stand, box)
            if self.auge and alt and (box and not alt[1] or box and None not in (stand, alt[0]) and stand > alt[0]):
                self.auge.in_der_box(nr, self.uhr())                    # ist gerade am Tanksensor oder tankt
            if self.p[nr].art == KI:
                self.p[nr].ki.betanke(stand, box, (noch or {}).get(nr))
        self.strom = los if strom is None else strom
        if self.auge:                                               # auch bevor die KI einen Platz hat: Davon hängt ab, was ein Geist ist
            fest, dabei = self.teilnehmer()
            self.auge.setze_autos(dabei, fest)
        if los and not self.los:                                    # die Ampel ist aus: Rennen läuft
            self.losfahren()
        if frozenset(fertig) - self.fertig:
            self.ziel_seit = self.uhr()
        self.bahn_zeit, self.los, self.fertig, vorher, self.leer = self.uhr(), los, frozenset(fertig), self.leer, frozenset(leer)
        for nr in self.leer ^ vorher:
            if nr in self.p and self.p[nr].art == KI:
                if nr in self.leer:
                    self.melde('warnung', 'Das KI-Auto auf Platz %d hat einen leeren Tank' % nr, 'KI-Auto %d hat keinen Sprit' % nr)
                self.geaendert()

    def teilnehmer(self):
        """(von Hand festgelegt, [Plätze der Autos auf der Bahn]). Ohne Festlegung: was der Mac fährt und was in den letzten Minuten über die Linie kam."""
        bahn, faehrt = self.wissen.get('bahn'), {p.nr for p in self.p.values() if p.art}
        if isinstance(bahn, list):
            return True, sorted(faehrt | {nr for nr in bahn if nr in self.p})
        return False, sorted(faehrt | {nr for nr, t in self.gefahren.items() if self.uhr() - t < 600})

    def linie(self, nr, ts_ms):
        if nr in self.p:
            self.gefahren[nr] = self.uhr()
            fest, dabei = self.teilnehmer()
            if fest and nr not in dabei:                            # die Control Unit irrt sich nicht: Es fährt doch mit
                self.wissen['bahn'] = sorted([*dabei, nr])
                self.merke(self.wissen)
                self.melde('info', 'Auto %d ist auch auf der Bahn' % nr)
                self.geaendert()
        if self.auge:
            self.auge.linie(nr, self.uhr())
        p = self.p.get(nr)
        if p and p.art == KI:
            p.ki.linie(self.uhr(), ts_ms)
            w = p.ki.wissen()
            if w:
                w['farbe'] = self.auge.farbe(nr) if self.auge else None
                self.wissen[str(nr)] = w
                self.merke(self.wissen)
            self.geaendert()

    # ---- für Handy und Webseite ----------------------------------------------------------------

    def fahre(self, kennung, nr, gas, taste):
        """Gas (0 bis 1) und Weichentaste vom Handy. False: Der Platz gehört diesem Handy nicht (mehr)."""
        p = self.p.get(nr)
        if not p or p.art != HANDY or p.kennung != kennung:
            return False
        gas = float(gas)
        p.gas, p.taste, p.zeit = gas if 0 <= gas <= 1 else 0.0, bool(taste), self.uhr()      # auch NaN wird 0
        if self.draht:
            self.draht.anstoss.set()
        return True

    def weg(self, kennung):
        """Leitung zum Handy abgerissen: sofort Gas weg, der Platz bleibt noch kurz reserviert."""
        for p in self.p.values():
            if p.art == HANDY and p.kennung == kennung:
                p.gas, p.taste = 0.0, False

    def _platz(self, b):
        nr = b.get('nr')
        if isinstance(nr, bool) or not isinstance(nr, int) or nr not in self.p:
            raise ValueError('Diesen Platz gibt es nicht')
        return self.p[nr]

    def _nehmbar(self, p, kennung):
        if not self.draht:
            raise ValueError('Dieses Cockpit läuft ohne Funk')
        if p.nr in self.echt:
            raise ValueError('Auf Platz %d funkt gerade ein echter Handregler' % p.nr)
        if p.art == HANDY and p.kennung != kennung and self.uhr() - p.zeit < 2:
            raise ValueError('Auf Platz %d fährt schon ein anderes Handy' % p.nr)

    def befehl(self, art, b):
        kennung = b.get('kennung')
        if art == 'regler_da':                          # Seite offen: Funk an, damit belegte Plätze zu sehen sind
            self.offen_bis = self.uhr() + SEITE_OFFEN
            return
        if art == 'regler_halt':
            self.aufstellung = self.probe = None                    # sonst führen sie beim nächsten Strom von selbst weiter (27.12.2026)
            for p in self.p.values():
                p.lotse = None
                if p.art == KI:
                    p.ki.start_ziel, p.ki.aufgestellt = None, False
                    p.ki.halt()
        elif art == 'regler_halt_platz':
            p = self._platz(b)
            if p.art == KI:
                p.ki.halt()
        elif art == 'regler_nimm':
            p = self._platz(b)
            if not isinstance(kennung, str) or not 8 <= len(kennung) <= 64:
                raise ValueError('Kennung fehlt')
            self._nehmbar(p, kennung)
            for q in self.p.values():                   # ein Handy fährt nur ein Auto
                if q.kennung == kennung:
                    q.leere()
            p.leere()
            p.art, p.kennung, p.zeit = HANDY, kennung, self.uhr()
            self.setze_typ(p.nr, 'mensch')
        elif art == 'regler_frei':
            self._platz(b).leere()
            self.eingemessen = False
        elif art == 'regler_hoechst':
            if b.get('wert') not in HOECHST:
                raise ValueError('Unbekanntes Höchsttempo')
            self._platz(b).hoechst = b['wert']
        elif art == 'regler_ki':
            p, ziel = self._platz(b), b.get('ziel_ms', ZIEL_MS)
            if isinstance(ziel, bool) or not isinstance(ziel, int) or not ki.ZIEL_VON <= ziel <= ki.ZIEL_BIS:
                raise ValueError('Die Rundenzeit der KI muss zwischen %d und %d s liegen' % (ki.ZIEL_VON / 1000, ki.ZIEL_BIS / 1000))
            if p.art == KI:                             # nur schneller oder langsamer: Gelerntes behalten
                p.ki.ziel_ms = ziel
            else:
                self._nehmbar(p, kennung)
                p.leere()
                w = self.wissen.get(str(p.nr))
                p.art, p.ki = KI, ki.Ki(ziel, wissen=w)
                if self.auge and isinstance(w, dict) and w.get('farbe'):
                    self.auge.farbe(p.nr, w['farbe'])
                self.setze_typ(p.nr, 'ki')
        elif art == 'regler_aufstellen':
            if not any(p.art for p in self.p.values()):
                raise ValueError('Noch fährt keine KI. Wähle unter „Regler“ einen Platz für sie.')
            self.aufstellen()
        elif art == 'regler_bahn':                      # welche Autos sind auf der Bahn? an: True, False oder None (wieder von selbst)
            if b.get('an') is None:
                self.wissen.pop('bahn', None)
                self.gefahren.clear()
            else:
                p, dabei = self._platz(b), set(self.teilnehmer()[1])
                if p.art and not b['an']:
                    raise ValueError('Auf Platz %d fährt gerade %s. Nimm das Auto zuerst unter „Regler“ heraus.' % (p.nr, 'die KI' if p.art == KI else 'ein Handy'))
                self.wissen['bahn'] = sorted(dabei | {p.nr} if b['an'] else dabei - {p.nr})
            self.merke(self.wissen)
        elif art == 'regler_erkennen':
            self.aufstellung = None
            self.erkennen()
        elif art == 'regler_benennen':                  # jemand sagt, welches Auto wo steht, statt sie anzutippen: autos: [[Platz, Ort 0–1, Spur 0 innen, 1 außen]]
            autos = b.get('autos')
            if not self.auge or not isinstance(autos, list) or not all(isinstance(a, list) and len(a) == 3 and a[0] in self.p and isinstance(a[1], (int, float)) and 0 <= a[1] < 1 and a[2] in (0, 1) for a in autos):
                raise ValueError('Unbekannter Ort')
            self.auge.setze_namen({nr: {'neu': float(ort), 'alt': float(ort), 'spur': int(spur), 'farbe': None} for nr, ort, spur in autos}, self.uhr())
            self.eingemessen = True
        elif art == 'regler_los':
            self.losfahren()
        elif art == 'regler_weiter':
            p = self._platz(b)
            if p.art != KI:
                raise ValueError('Auf Platz %d fährt keine KI' % p.nr)
            p.ki.weiter()
        else:
            raise ValueError('Unbekannter Befehl')
        self.geaendert()

    def karte(self):
        """{Platz: was dort gerade geschieht} für die Anzeige von oben"""
        jetzt = self.uhr()
        return {p.nr: {'art': p.art, 'gas': self.gesendet.get(p.nr, 0), **((p.ki or p.lotse).lage(jetzt) if p.ki or p.lotse else {})} for p in self.p.values() if p.art}

    def stand(self):
        """Ändert sich nicht mit jedem Gasstoß, sonst käme die Anzeige nicht zur Ruhe."""
        fest, dabei = self.teilnehmer()
        return {'funk': self.funk, 'text': self.text, 'tippfehler': self.tippfehler, 'bahn': {'fest': fest, 'autos': dabei}, 'aufstellung': self.aufstellung and {k: self.aufstellung[k] for k in ('dann', 'fertig')}, 'plaetze': [
            {'nr': p.nr, 'art': p.art, 'wer': p.kennung[:8] if p.kennung else None, 'echt': p.nr in self.echt and not p.art,
             'hoechst': p.hoechst, 'ki': {**p.ki.stand(), 'leer': p.nr in self.leer} if p.ki else None} for p in self.p.values()]}
