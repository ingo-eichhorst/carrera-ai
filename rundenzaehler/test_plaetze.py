"""Tests für Handy und KI an virtuellen Reglern, ohne Bahn und ohne Funk.

  .venv/bin/python -m unittest -v test_plaetze
"""
import http.client
import contextlib
import json
import io
import os
import random
import socket
import ssl
import struct
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from unittest.mock import Mock

import cockpit
import draht
import ki
import plaetze
import quelle
import test_cockpit
from test_cockpit import Uhr

HANDY = 'handy-0001'


class KiTest(unittest.TestCase):
    def fahre(self, k, sekunden, runde, ab=0.0, darf=True, takt=.02):
        """Bahn: runde(gas) liefert die Rundenzeit bei diesem Gas, None = bewegt sich nicht, 0 = Abflug, liegt bis zum Ende daneben."""
        t, weg, spur, traege, raus = ab, 0.98, [], 0.0, False
        while t < ab + sekunden:
            gas, taste = k.schritt(t, darf)
            spur.append((t, gas, taste))
            traege += (gas - traege) * takt / .3                                # das Auto folgt dem Gas nicht sofort
            dauer = runde(traege) if traege > 2 else None
            raus = raus or dauer == 0
            if dauer and not raus:
                weg += takt / dauer
            if weg >= 1:
                weg -= 1
                k.linie(t, round(t * 1000))
            t += takt
        return spur

    def test_naehert_sich_der_rundenzeit(self):
        k = ki.Ki(9000, random.Random(1))
        self.fahre(k, 400, lambda gas: 560 / gas)
        self.assertAlmostEqual(k.letzte_ms, 9000, delta=700)
        self.assertFalse(k.stand()['am_limit'])
        gas_alt = k.gas
        k.ziel_ms = 14000                                                       # langsamer geht ebenso
        self.fahre(k, 400, lambda gas: 560 / gas, ab=400)
        self.assertLess(k.gas, gas_alt - 10)
        self.assertAlmostEqual(k.letzte_ms, 14000, delta=1100)

    def test_faehrt_sanft_an_und_steigert_nur_in_kleinen_schritten(self):
        k = ki.Ki(5000, random.Random(2))
        spur = self.fahre(k, 60, lambda gas: 200 / gas)
        self.assertEqual(spur[0][1], 0)
        self.assertLessEqual(max(g for t, g, _ in spur if t < 5), ki.ANFANG + 12)
        gas = [g for t, g, _ in spur if t > 1.2]
        self.assertLessEqual(max(abs(a - b) for a, b in zip(gas, gas[1:])), 8)      # höchstens eine Stufe
        self.assertLessEqual(max(gas), ki.GROESSTES)

    def test_schnelles_auto_faehrt_auch_langsam(self):
        """Wie am 25.12.2026 auf Platz 3: 6,2 s je Runde bei Stufe 3, gewünscht sind 13 s."""
        for ziel in (13000, 9000, 7000):
            k = ki.Ki(ziel, random.Random(8))
            self.fahre(k, 400, lambda gas: 174 / gas)
            self.assertAlmostEqual(k.letzte_ms, ziel, delta=ziel * .1)

    def test_langsames_auto_bekommt_anschub(self):
        """Bewegt sich erst ab Stufe 5: Die KI legt nach, statt aufzugeben."""
        k = ki.Ki(12000, random.Random(9))
        self.fahre(k, 200, lambda gas: 560 / gas if gas >= 40 else None)
        self.assertEqual(k.zustand, ki.FAEHRT)
        self.assertAlmostEqual(k.letzte_ms, 12000, delta=1500)

    def test_bleibt_beim_verlangsamen_stehen(self):
        """Unter Stufe 2 bleibt das Auto stehen: Die KI gibt wieder mehr Gas und geht nicht noch einmal so tief."""
        k = ki.Ki(30000, random.Random(10))
        self.fahre(k, 500, lambda gas: 174 / gas if gas >= 16 else None)
        self.assertEqual(k.zustand, ki.FAEHRT)
        self.assertGreater(k.unten, ki.KLEINSTES)

    def test_lernt_aus_einem_abflug(self):
        """Ab Gas 60 fliegt das Auto ab: Die KI hält an, wartet auf „Weiter“ und fährt danach langsamer."""
        k, t = ki.Ki(5000, random.Random(3)), 0.0
        for _ in range(6):
            self.fahre(k, 150, lambda gas: 560 / gas if gas < 60 else 0, ab=t)
            t += 150
            if k.zustand == ki.FAEHRT:
                break
            self.assertEqual((k.zustand, k.schritt(t, True)), (ki.STEHT, (0, False)))
            k.weiter()
        self.assertEqual(k.zustand, ki.FAEHRT)
        self.assertLess(k.grenze, 60)
        self.assertTrue(k.stand()['am_limit'])

    def test_steht_wenn_das_auto_gar_nicht_auf_den_regler_hoert(self):
        k = ki.Ki(9000, random.Random(4))
        spur = self.fahre(k, 40, lambda gas: None)
        self.assertEqual(k.zustand, ki.STEHT)
        self.assertAlmostEqual(max(t for t, g, _ in spur if g), 36, delta=.2)     # viermal 9 s mit je einer Stufe mehr
        self.assertLessEqual(max(g for _, g, _ in spur), ki.ANSCHUB_BIS + 8)
        self.assertEqual(k.grenze, ki.GROESSTES)                                # daraus ist nichts über das Tempo zu lernen

    def test_ohne_erlaubnis_kein_gas_und_die_runde_zaehlt_nicht(self):
        k = ki.Ki(9000, random.Random(5))
        self.fahre(k, 30, lambda gas: 560 / gas)
        letzte = k.letzte_ms
        self.assertFalse([1 for _, g, w in self.fahre(k, 60, lambda gas: None, ab=30, darf=False) if g or w])
        self.fahre(k, 14, lambda gas: 560 / gas, ab=90)
        self.assertEqual(k.zustand, ki.FAEHRT)
        self.assertLess(abs(k.letzte_ms - letzte), 3000)
        k.halt()
        self.assertEqual(k.schritt(200, True), (0, False))

    def test_weichenfenster(self):
        """Taste nur in der Nähe einer Doppelweiche, nie vor der Boxeneinfahrt bei .94."""
        k = ki.Ki(10000, random.Random(7))
        gedrueckt = []
        for runde in range(60):
            k.los, k.letzte_ms = 0, 10000
            k.linie_ts = None
            k.linie(runde * 10.0, runde * 10000)
            for i in range(500):
                t = runde * 10 + i * .02
                if k.schritt(t, True)[1]:
                    gedrueckt.append(i / 500)
        self.assertGreater(len(gedrueckt), 60)
        self.assertTrue(all(.03 <= a <= .40 for a in gedrueckt), (min(gedrueckt), max(gedrueckt)))


class PlaetzeTest(unittest.TestCase):
    def setUp(self):
        self.uhr, self.meldungen, self.typen, self.neu = Uhr(), [], [], threading.Condition()
        self.draht = draht.Draht(None)
        self.p = plaetze.Plaetze(self.neu, lambda: None, lambda *a: self.meldungen.append(a[1]), lambda *a: self.typen.append(a),
                                 self.draht, self.uhr)
        self.p.zustand('bereit', '', [])

    def b(self, art, **mehr):
        return self.p.befehl(art, {'kennung': HANDY, **mehr})

    def art(self, nr):
        return self.p.stand()['plaetze'][nr - 1]['art']

    def test_antippen_endet_auch_bei_bildwechsel(self):
        """Kein vierter Impuls, auch nach neuer Suche oder einer vermeintlichen Bewegung."""
        for bewegt, netz in ((False, None), (True, None), (False, object())):      # mit Netz: Auto 2 ist nie zu sehen und soll höchstens dreimal anrollen
            with self.subTest(bewegt=bewegt, netz=bool(netz)):
                p = self.p
                p.auge = Mock(fuehrung=netz)
                p.auge.karte.return_value = dict(plan=True, laenge=8.85, autos=[], fremd=[], weichen=[])
                p.auge.sieht.return_value = True
                p.auge.jemand_davor.return_value = False
                p.auge.blick.return_value = p.auge.was_fuhr.return_value = None
                p.auge.bewegt.side_effect = lambda vorher: bewegt and self.uhr() - vorher['t'] > .25
                p.auge.still.side_effect = lambda: {'t': self.uhr()}
                p.wissen['bahn'] = [2, 6]
                for nr in (2, 6):
                    self.b('regler_ki', nr=nr)
                p.bahn(False, strom=True)
                p.aufstellen('ampel')
                self.meldungen.clear()
                vorher, impulse = 0, 0
                for i in range(1500):
                    self.uhr.t += .05
                    p.bahn(False, strom=True)
                    gas = p.befehle(self.uhr())[2][0]
                    impulse += int(gas > 0 and not vorher)
                    vorher = gas
                    if p.tippfehler:
                        self.assertFalse(any(p.gesendet.values()))
                self.assertEqual(impulse, 3)
                self.assertEqual(p.stand()['tippfehler'], 2)
                self.assertEqual(sum('Alle KI-Autos halten' in m for m in self.meldungen), 1)
                self.assertIsNone(p.probe)
                self.assertIsNone(p.aufstellung)
                st = Mock(plaetze=p, ampel_wartet=1.0)
                st.r.phase = cockpit.rennen.AMPEL
                cockpit.Steuerung._starte_wenn_alle_stehen(st)
                self.assertIsNone(st.ampel_wartet)
                st.auftraege.put.assert_not_called()
                p.aufstellen()
                self.assertIsNone(p.tippfehler)
                self.assertEqual(p.tippversuche, {})

    def test_mit_netz_wird_nicht_angetippt(self):
        """Sieht das Netz alle Autos, gibt es keinen einzigen Gasstoß, und das Aufstellen beginnt gleich."""
        p = self.p
        p.auge = Mock(fuehrung=object())
        p.auge.karte.return_value = dict(plan=True, laenge=8.85, autos=[], fremd=[], weichen=[])
        p.auge.sieht.return_value, p.auge.jemand_davor.return_value = True, False
        p.auge.blick.return_value = Mock(verdeckt=False)
        p.wissen['bahn'] = [2, 6]
        for nr in (2, 6):
            self.b('regler_ki', nr=nr)
        p.bahn(False, strom=True)
        p.aufstellen('ampel')
        self.assertTrue(p.probe)
        for _ in range(60):
            self.uhr.t += .05
            p.bahn(False, strom=True)
            if not p.probe:
                break
            self.assertFalse(p.probe and any(g for g, _ in p._frage_netz(self.uhr()).values()))
        self.assertIsNone(p.probe)
        self.assertTrue(p.aufstellung)
        self.assertEqual(p.tippversuche, {})
        p.auge.was_fuhr.assert_not_called()
        self.assertTrue(any('Erkannt: Auto 2, Auto 6' in m for m in self.meldungen))

    def test_im_ziel_rollt_es_weiter_bis_alle_da_sind(self):
        """Simulation 28.12.2026, Fall 106: Zwei standen nach dem Ziel auf der Innenspur, und das letzte kam nicht mehr vorbei."""
        p = self.p; p.wissen['bahn'] = [1, 2]
        p.bahn(True); self.assertFalse(p._noch_unterwegs(self.uhr()) and p.fertig)
        p.bahn(True, fertig=(1,)); self.assertTrue(p._noch_unterwegs(self.uhr()))
        self.uhr.t += 100; p.bahn(True, fertig=(1,)); self.assertFalse(p._noch_unterwegs(self.uhr()))      # wer aufgibt, hält die anderen nicht ewig in Fahrt
        p.bahn(True, fertig=(1, 2)); self.assertFalse(p._noch_unterwegs(self.uhr()))

    def test_handy(self):
        self.assertFalse(self.p.fahre(HANDY, 5, 1, False))                      # erst Platz nehmen
        self.b('regler_nimm', nr=5)
        self.assertEqual(self.typen, [(5, 'mensch')])
        self.assertTrue(self.p.fahre(HANDY, 5, 1, True))
        self.assertTrue(self.draht.anstoss.is_set())
        self.assertEqual(self.p.befehle(self.uhr()), {5: (60, True)})           # „sanft“ ist voreingestellt
        self.b('regler_hoechst', nr=5, wert='voll')
        self.p.fahre(HANDY, 5, .5, False)
        self.assertEqual(self.p.befehle(self.uhr()), {5: (64, False)})
        self.uhr.t += .26
        self.assertEqual(self.p.befehle(self.uhr()), {5: (0, False)})           # Handy meldet sich nicht: Gas weg
        self.uhr.t += 10
        self.assertEqual((self.p.befehle(self.uhr()), self.art(5)), ({}, None))
        self.assertFalse(self.p.fahre(HANDY, 5, 1, False))

    def test_unsinniges_gas_ist_null(self):
        self.b('regler_nimm', nr=1)
        for gas in (float('nan'), float('inf'), -1, 1.01, 99):
            self.p.fahre(HANDY, 1, .5, False)
            self.p.fahre(HANDY, 1, gas, False)
            self.assertEqual(self.p.befehle(self.uhr()), {1: (0, False)}, gas)

    def test_abriss_nimmt_das_gas_sofort_weg(self):
        self.b('regler_nimm', nr=2)
        self.p.fahre(HANDY, 2, 1, True)
        self.p.weg(HANDY)
        self.assertEqual(self.p.befehle(self.uhr()), {2: (0, False)})
        self.assertEqual(self.art(2), 'handy')

    def test_ein_platz_ein_fahrer(self):
        self.b('regler_nimm', nr=1)
        with self.assertRaisesRegex(ValueError, 'anderes Handy'):
            self.p.befehl('regler_nimm', {'kennung': 'handy-0002', 'nr': 1})
        with self.assertRaisesRegex(ValueError, 'anderes Handy'):
            self.p.befehl('regler_ki', {'kennung': 'handy-0002', 'nr': 1})
        self.b('regler_nimm', nr=3)                                             # dasselbe Handy zieht um
        self.assertEqual((self.art(1), self.art(3)), (None, 'handy'))
        self.uhr.t += 3
        self.p.befehl('regler_nimm', {'kennung': 'handy-0002', 'nr': 3})        # still seit 3 s: übernehmen erlaubt
        self.assertFalse(self.p.fahre(HANDY, 3, 1, False))

    def test_funkaussetzer_werden_erklaert(self):
        gut = {'beacon': True, 'echt': [], 'beacons': 40, 'pause_ms': 14, 'pakete': 40, 'gas': 40, 'zeile_ms': 30, 'strom': True}
        zeilen = []
        self.p.schreibe_funk = zeilen.append
        self.b('regler_ki', nr=5)
        self.p.bahn(True)
        self.p.befehle(self.uhr())
        for _ in range(40):
            self.p.bahn(True)
            self.p.funkbericht(gut)
        self.assertEqual((len(zeilen), self.meldungen), (2, []))                # nur ab und zu eine Zeile
        self.p.funkbericht({**gut, 'pause_ms': 1500, 'strom': False})
        self.assertEqual(self.meldungen, ['Der Funk-Pi hat die Bahn 1.5 s lang nicht gehört (er meldet Unterspannung)'])
        self.p.funkbericht({**gut, 'zeile_ms': 900})
        self.assertEqual((len(zeilen), len(self.meldungen)), (4, 1))            # alles ins Protokoll, aber nicht jedes Mal eine Meldung
        self.uhr.t += 20
        self.p.bahn(True)
        self.p.funkbericht({**gut, 'zeile_ms': 900})
        self.assertIn('0.9 s lang nichts vom Mac', self.meldungen[-1])
        self.p.funkbericht({'beacon': True, 'echt': []})                        # ältere Fassung auf dem Pi

    def test_echter_handregler_hat_vorrang(self):
        self.b('regler_nimm', nr=2)
        self.p.fahre(HANDY, 2, 1, False)
        self.p.zustand('bereit', '', [2, 4])
        self.assertEqual(self.p.befehle(self.uhr()), {})
        self.assertIn('echter Handregler', self.meldungen[-1])
        for nr in (2, 4):
            with self.assertRaisesRegex(ValueError, 'echter Handregler'):
                self.b('regler_nimm', nr=nr)
            with self.assertRaisesRegex(ValueError, 'echter Handregler'):
                self.b('regler_ki', nr=nr)
        self.assertTrue(self.p.stand()['plaetze'][3]['echt'])

    def test_wer_ist_auf_der_bahn(self):
        p = self.p
        self.assertEqual(p.stand()['bahn'], {'fest': False, 'autos': []})
        p.linie(3, 1000)                                                        # die Control Unit meldet Auto 3
        self.assertEqual(p.stand()['bahn'], {'fest': False, 'autos': [3]})
        p.befehl('regler_bahn', {'nr': 1, 'an': True})
        p.befehl('regler_bahn', {'nr': 3, 'an': False})
        self.assertEqual(p.stand()['bahn'], {'fest': True, 'autos': [1]})
        p.befehl('regler_ki', {'nr': 2})                                        # die KI ist immer dabei
        self.assertEqual(p.stand()['bahn'], {'fest': True, 'autos': [1, 2]})
        with self.assertRaises(ValueError):
            p.befehl('regler_bahn', {'nr': 2, 'an': False})
        p.linie(5, 2000)                                                        # fährt doch mit
        self.assertEqual(p.stand()['bahn'], {'fest': True, 'autos': [1, 2, 5]})
        p.befehl('regler_bahn', {'an': None})
        self.assertEqual(p.stand()['bahn'], {'fest': False, 'autos': [2]})

    def test_ki_faehrt_nur_wenn_alles_stimmt(self):
        self.b('regler_ki', nr=6, ziel_ms=9000)
        self.assertEqual(self.typen, [(6, 'ki')])

        def gas(sekunden=1.5, bahn=True):
            for _ in range(round(sekunden / .1)):
                self.uhr.t += .1
                if bahn:
                    self.p.bahn(self.los, self.fertig, self.leer)
                erg = self.p.befehle(self.uhr())[6][0]
            return erg
        self.los, self.fertig, self.leer = False, [], []
        self.assertEqual(gas(), 0)                                              # Rot oder Pause
        self.los = True
        self.assertGreater(gas(), 15)
        self.fertig = [6]
        self.assertEqual(gas(.1), 0)                                            # im Ziel
        self.fertig = []
        self.assertGreater(gas(), 15)
        self.leer = [6]                                                         # Tank leer: warten, nicht „hängt fest“
        self.assertEqual(gas(40), 0)
        ki_stand = self.p.stand()['plaetze'][5]['ki']
        self.assertEqual((ki_stand['zustand'], ki_stand['leer'], len(self.meldungen)), ('faehrt', True, 1))
        self.assertIn('leeren Tank', self.meldungen[0])
        self.leer = []
        self.assertGreater(gas(), 15)
        self.assertEqual(gas(1.7, bahn=False), 0)                               # Control Unit antwortet nicht mehr
        self.assertGreater(gas(), 15)
        self.p.zustand('stumm', '', [])
        self.assertEqual(gas(.1), 0)                                            # Funk hört die Bahn nicht
        self.p.zustand('bereit', '', [])
        self.assertGreater(gas(), 15)
        self.b('regler_halt')
        self.assertEqual(gas(), 0)
        self.b('regler_weiter', nr=6)
        self.assertGreater(gas(), 15)
        self.b('regler_ki', nr=6, ziel_ms=7000)                                 # neues Ziel, die KI fährt einfach weiter
        self.assertGreater(gas(.1), 15)
        self.assertEqual(self.p.stand()['plaetze'][5]['ki']['ziel_ms'], 7000)
        gas(40)
        self.assertEqual(self.p.stand()['plaetze'][5]['ki']['zustand'], 'steht')
        self.assertIn('kommt nicht mehr', self.meldungen[-1])
        self.b('regler_nimm', nr=6)                                             # Mensch löst die KI ab
        self.assertEqual((self.art(6), self.typen[-1]), ('handy', (6, 'mensch')))

    def test_falsche_befehle(self):
        for art, mehr in (('regler_nimm', {'nr': 0}), ('regler_nimm', {'nr': 7}), ('regler_nimm', {'nr': True}), ('regler_nimm', {'nr': '1'}),
                          ('regler_nimm', {'nr': 1, 'kennung': None}), ('regler_nimm', {'nr': 1, 'kennung': 'x'}), ('regler_ki', {'nr': 1, 'ziel_ms': 100}),
                          ('regler_ki', {'nr': 1, 'ziel_ms': '9000'}), ('regler_hoechst', {'nr': 1, 'wert': 'irre'}), ('regler_weiter', {'nr': 1}),
                          ('regler_quatsch', {'nr': 1})):
            self.assertRaises(ValueError, self.b, art, **mehr)
        self.assertEqual(self.p.befehle(self.uhr()), {})

    def test_ohne_funk(self):
        p = plaetze.Plaetze(self.neu, lambda: None, lambda *a: None, lambda *a: None)
        self.assertEqual(p.stand()['funk'], 'keiner')
        self.assertRaises(ValueError, p.befehl, 'regler_nimm', {'nr': 1, 'kennung': HANDY})

    def test_funk_nur_bei_bedarf(self):
        self.assertFalse(self.p.gebraucht())
        self.b('regler_da')
        self.assertTrue(self.p.gebraucht())
        self.uhr.t += 91
        self.assertFalse(self.p.gebraucht())
        self.b('regler_ki', nr=1)
        self.assertTrue(self.p.gebraucht())


class DrahtTest(unittest.TestCase):
    """Statt ssh läuft hier ein kleines Python-Programm, das den Pi spielt."""

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.protokoll = os.path.join(self.ordner.name, 'zeilen')
        self.zustaende, self.ja, self.plaetze = [], True, {5: (40, False)}

    def starte(self, programm):
        d = draht.Draht([sys.executable, '-u', '-c', textwrap.dedent(programm), self.protokoll])
        d.gebraucht, d.befehle = lambda: self.ja, lambda jetzt: self.plaetze
        d.zustand = lambda *a: self.zustaende.append(a)
        d.start()
        self.addCleanup(d.beende)
        return d

    def warte(self, bedingung, dauer=8):
        ende = time.monotonic() + dauer
        while not bedingung():
            self.assertLess(time.monotonic(), ende, self.zustaende[-3:])
            time.sleep(.01)

    def zeilen(self):
        try:
            with open(self.protokoll) as f:
                return f.read().split('\n')
        except FileNotFoundError:
            return []

    PI = '''
        import json, sys
        with open(sys.argv[1], 'a') as f:
            print(json.dumps({'beacon': True, 'echt': [2]}))
            for z in sys.stdin:
                f.write(z)
                f.flush()
            f.write('ENDE\\n')
        '''

    def test_rechenfehler_legt_den_funk_nicht_lahm(self):
        """Echte Bahn, 28.12.2026, 16:05: Ein Fehler in der Berechnung beendete den Funk für immer. Alle Autos standen, und niemand erfuhr davon."""
        d = self.starte(self.PI); fehler = [6]
        self.warte(lambda: self.zeilen().count('5 40 0') > 5)
        def befehle(jetzt):
            if fehler[0]:
                fehler[0] -= 1
                raise AttributeError('Probe')
            return {5: (41, False)}
        with contextlib.redirect_stderr(io.StringIO()):
            d.befehle = befehle
            self.warte(lambda: self.zeilen().count('5 41 0') > 5)
        self.assertTrue(d.is_alive())

    def test_faehrt_und_hoert_auf(self):
        d = self.starte(self.PI)
        self.warte(lambda: ('bereit', '', [2]) in self.zustaende)
        self.warte(lambda: self.zeilen().count('5 40 0') > 10)
        self.plaetze = {1: (0, False), 5: (127, True)}
        d.anstoss.set()
        self.warte(lambda: '1 0 0 5 127 1' in self.zeilen())
        self.plaetze = {}
        self.warte(lambda: self.zeilen()[-3:-1] == ['', ''])                    # leere Zeile: Mac lebt, niemand fährt
        self.ja = False
        self.warte(lambda: self.zustaende[-1][0] == 'aus')
        self.assertIn('ENDE', self.zeilen())

    def test_jede_zeile_vom_pi_kommt_ins_protokoll(self):
        d, zeilen = draht.Draht([sys.executable, '-u', '-c', textwrap.dedent(self.PI), self.protokoll]), []
        d.gebraucht, d.befehle, d.zustand, d.protokoll = lambda: self.ja, lambda jetzt: self.plaetze, lambda *a: self.zustaende.append(a), zeilen.append
        d.start()
        self.addCleanup(d.beende)
        self.warte(lambda: zeilen)
        self.assertEqual(zeilen[0], {'beacon': True, 'echt': [2]})

    def test_takt(self):
        self.starte(self.PI)
        self.warte(lambda: len(self.zeilen()) > 5)
        n = len(self.zeilen())
        time.sleep(1)
        self.assertGreater(len(self.zeilen()) - n, 15)                          # sonst um 40; der Pi braucht mindestens 5 je Sekunde

    def test_beenden_legt_auf(self):
        d = self.starte(self.PI)
        self.warte(lambda: len(self.zeilen()) > 5)
        d.beende()
        self.assertFalse(d.is_alive())
        self.assertIn('ENDE', self.zeilen())

    def test_pi_nicht_erreichbar(self):
        self.starte("import sys; print('ssh: connect to host pirf1.local port 22: No route to host'); sys.exit(255)")
        self.warte(lambda: any(z[0] == 'fehler' for z in self.zustaende))
        self.assertIn('No route', [z for z in self.zustaende if z[0] == 'fehler'][0][1])

    def test_pi_hoert_die_bahn_nicht(self):
        self.starte("import sys; print('{\"beacon\": false, \"echt\": []}'); sys.stdin.read()")
        self.warte(lambda: ('stumm', '', []) in self.zustaende)


class ServerTest(test_cockpit.ServerTest):
    """Ganze Kette in der Demo: Seite, Leitung vom Handy, Plätze, Bahn."""
    test_demorennen_vom_start_bis_zum_siegerbild = test_tempotest_auf_der_demobahn = test_alte_firmware_start_von_hand = None
    test_echtes_protokoll_mit_abriss = test_einstellungen_bleiben_und_kaputte_datei_schadet_nicht = test_schutz = test_ereignisstrom = None

    def starte(self, tempo=8):
        demo = quelle.DemoCU(tempo=tempo, saat=1, autos={1: (5.0, .1, 0)})
        funk = draht.DemoDraht(demo)
        echte = cockpit.Steuerung
        cockpit.Steuerung = lambda ablage, oeffne: echte(ablage, oeffne, funk)
        try:
            super().starte(lambda: demo)
        finally:
            cockpit.Steuerung = echte
        funk.start()
        self.addCleanup(funk.beende)
        self.warte(lambda s: s['verbindung'] == 'verbunden')
        self.assertEqual(self.befehl('regler_da'), 200)
        self.warte(lambda s: s['regler']['funk'] == 'bereit')

    def handy(self, **kopf):
        s = socket.create_connection(('127.0.0.1', self.port), 5)
        self.addCleanup(s.close)
        k = {'Host': '127.0.0.1:%d' % self.port, 'Upgrade': 'websocket', 'Connection': 'Upgrade', 'Sec-WebSocket-Version': '13',
             'Sec-WebSocket-Key': 'dGhlIHNhbXBsZSBub25jZQ==', **kopf}
        s.sendall(('GET /regler-draht HTTP/1.1\r\n' + ''.join('%s: %s\r\n' % x for x in k.items()) + '\r\n').encode())
        antwort = b''
        while not antwort.endswith(b'\r\n\r\n'):
            neu = s.recv(1)
            if not neu:
                break
            antwort += neu
        return s, antwort

    def schicke(self, s, **b):
        d, maske = json.dumps(b).encode(), b'\x12\x34\x56\x78'
        laenge = bytes([128 | len(d)]) if len(d) < 126 else b'\xfe' + struct.pack('>H', len(d))
        s.sendall(b'\x81' + laenge + maske + bytes(x ^ maske[i % 4] for i, x in enumerate(d)))
        kopf = s.recv(2)
        return json.loads(s.recv(kopf[1]))

    def platz(self, s, nr):
        return s['regler']['plaetze'][nr - 1]

    def test_handy_faehrt_runden(self):
        self.starte()
        s, antwort = self.handy(Origin='http://127.0.0.1:%d' % self.port)
        self.assertIn(b's3pPLMBiTxaQ9kYGzzhZRbK+xOo=', antwort)                 # Beispiel aus RFC 6455
        self.assertEqual(self.schicke(s, k=HANDY, nr=3, gas=1, taste=False, n=1), {'n': 1, 'mein': False})
        self.assertEqual(self.befehl('regler_nimm', nr=1, kennung=HANDY), 400)  # Platz 1 gehört in der Demo einem Handregler
        self.assertEqual(self.befehl('regler_nimm', nr=3, kennung=HANDY), 200)
        self.assertEqual(self.befehl('regler_hoechst', nr=3, wert='voll'), 200)
        n, ende = 1, time.monotonic() + 8
        while time.monotonic() < ende:
            n += 1
            self.assertEqual(self.schicke(s, k=HANDY, nr=3, gas=.9, taste=False, n=n), {'n': n, 'mein': True})
            time.sleep(.03)
            if n % 20 == 0:
                z = [z for z in json.loads(self.frage('GET', '/api/stand')[1])['zeilen'] if z['nr'] == 3]
                if z and z[0]['runden'] >= 2:
                    break
        else:
            self.fail('keine Runden gezählt')
        s.close()                                                               # Handy weg: Auto bleibt stehen
        time.sleep(.4)
        self.assertEqual(self.st.plaetze.befehle(time.monotonic()), {3: (0, False)})

    def test_ohne_websocket(self):
        """Safari lässt bei selbst ausgestelltem Zertifikat keinen WebSocket zu, dann kommt jeder Befehl als eigene Anfrage."""
        self.starte()
        b = {'k': HANDY, 'nr': 3, 'gas': 1, 'taste': True, 'n': 7}
        self.assertEqual(json.loads(self.frage('POST', '/regler-draht', b)[1]), {'n': 7, 'mein': False})
        self.assertEqual(self.befehl('regler_nimm', nr=3, kennung=HANDY), 200)
        self.assertEqual(json.loads(self.frage('POST', '/regler-draht', b)[1]), {'n': 7, 'mein': True})
        self.assertEqual(self.st.plaetze.befehle(time.monotonic()), {3: (60, True)})
        time.sleep(.3)
        self.assertEqual(self.st.plaetze.befehle(time.monotonic()), {3: (0, False)})
        for falsch in ({}, {**b, 'gas': 'viel'}, {**b, 'gas': None}, {**b, 'nr': []}, {**b, 'n': 'x'}, []):
            self.assertEqual(self.frage('POST', '/regler-draht', falsch)[0], 400, falsch)
        self.assertEqual(self.frage('POST', '/regler-draht', b, {'Origin': 'http://boese.example'})[0], 403)

    def test_verschluesselt_auf_demselben_port(self):
        self.starte()
        zertifikat = os.path.join(self.ordner.name, 'zertifikat.pem')
        ohne_pruefung = ssl._create_unverified_context()
        c = http.client.HTTPSConnection('127.0.0.1', self.port, timeout=20, context=ohne_pruefung)
        self.addCleanup(c.close)
        for pfad in ('/regler', '/api/stand'):                                  # zwei Anfragen über eine Verbindung
            c.request('GET', pfad)
            a = c.getresponse()
            self.assertTrue(a.read())
            self.assertEqual(a.status, 200)
        self.assertEqual(os.stat(zertifikat).st_mode & 0o777, 0o600)
        self.assertEqual(sorted(os.listdir(self.ordner.name)).count('zertifikat.pem'), 1)
        geprueft = ssl.create_default_context(cafile=zertifikat)                # Name und Laufzeit stimmen
        c2 = http.client.HTTPSConnection('localhost', self.port, timeout=20, context=geprueft)
        self.addCleanup(c2.close)
        c2.request('GET', '/zeichen.svg')
        self.assertEqual(c2.getresponse().status, 200)
        self.assertEqual(self.frage('GET', '/zertifikat.pem')[0], 404)
        self.assertEqual(self.frage('GET', '/')[0], 200)                        # unverschlüsselt geht weiter

    def test_ki_faehrt_und_wird_abgeloest(self):
        self.starte()
        self.assertEqual(self.befehl('regler_ki', nr=4, ziel_ms=8000), 200)
        s = self.warte(lambda s: (self.platz(s, 4)['ki'] or {}).get('letzte_ms'), 10)
        self.assertEqual(s['einstellungen']['fahrer']['4']['typ'], 'ki')
        self.assertEqual(self.befehl('regler_nimm', nr=4, kennung=HANDY), 200)
        s = self.warte(lambda s: self.platz(s, 4)['art'] == 'handy')
        self.assertEqual((self.platz(s, 4)['wer'], s['einstellungen']['fahrer']['4']['typ']), (HANDY[:8], 'mensch'))
        self.assertNotIn(HANDY, json.dumps(s))                                  # sonst könnte jede Seite das Auto fahren
        self.assertEqual(self.befehl('regler_frei', nr=4), 200)
        self.warte(lambda s: self.platz(s, 4)['art'] is None)

    def test_schutz(self):
        self.starte()
        for kopf in ({'Origin': 'http://boese.example'}, {'Host': 'boese.example'}, {'Upgrade': 'nix'}):
            self.assertRegex(self.handy(**kopf)[1].split(b'\r\n')[0], b' 40[03] ', kopf)
        self.assertEqual(self.frage('POST', '/api/befehl', {'befehl': 'regler_halt'}, {'Origin': 'http://boese.example'})[0], 403)
        self.assertEqual(self.befehl('regler_quatsch'), 400)
        s, _ = self.handy()
        s.sendall(b'\x81\x85\0\0\0\0quats')                                     # kein JSON: Leitung zu, Server lebt
        self.assertEqual(s.recv(9), b'')
        self.assertEqual(self.frage('GET', '/regler')[0], 200)
        self.assertEqual(json.loads(self.frage('GET', '/api/adressen')[1]), [])

    def test_karte(self):
        """Bahn von oben: Plan einmal, danach laufend Orte und Zustand; auch ohne Kamera kommt eine Antwort."""
        self.starte()
        plan = json.loads(self.frage('GET', '/api/strecke')[1])
        self.assertGreater(len(plan['punkte']), 200)
        self.assertTrue(all(len(p) == 6 for p in plan['punkte']))
        self.befehl('regler_ki', nr=3, ziel_ms=9000)
        with socket.create_connection(('127.0.0.1', self.port), 5) as s:
            s.sendall(b'GET /karte HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n' % self.port)
            t = b''
            while t.count(b'data: ') < 2:
                t += s.recv(4096)
        k = json.loads(t.split(b'data: ')[1].split(b'\n\n')[0])
        self.assertEqual((k['art'], k['autos'], list(k['plaetze'])), ('keine', [], ['3']))
        self.assertIn(k['plaetze']['3']['tut'], ('blind', 'bereit'))


if __name__ == '__main__':
    unittest.main()
