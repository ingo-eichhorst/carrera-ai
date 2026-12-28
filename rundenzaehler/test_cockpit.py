"""Tests des Renn-Cockpits ohne Bahn: Rennlogik mit gestellter Uhr, dann Server mit Demo-Bahn und nachgebildeter Control Unit.

  .venv/bin/python -m unittest -v test_cockpit
"""
import http.client
import json
import os
import tempfile
import time
import tty
import unittest

from carreralib import ControlUnit, connection

import cockpit
import ghost
import quelle
import rennen
from test_runden import FalscheCU


class Uhr:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Logik(unittest.TestCase):
    def setUp(self):
        self.uhr = Uhr()
        self.r = rennen.Rennen(uhr=self.uhr)
        self.r.setze_einstellungen({'runden': 3})

    def fahre(self, nr, *sekunden):
        """Überfahrten zu diesen Zeiten (s); Control-Unit-Uhr und eigene Uhr laufen gleich."""
        erg = []
        for s in sekunden:
            self.uhr.t = 100.0 + s
            erg.append(self.r.durchfahrt(nr, round(s * 1000)))
        return erg

    def starte(self):
        self.r.vorbereiten()
        for a in (0, 1, 2, 6, 7, 0):
            self.r.status(a)
        self.assertEqual(self.r.phase, rennen.LAEUFT)

    def texte(self):
        return [m['text'] for m in self.r.meldungen]

    def test_training_zaehlt_und_ordnet_nach_bestzeit(self):
        self.assertEqual(self.fahre(1, 0, 5, 10.2), ['los', 'runde', 'runde'])
        self.fahre(5, 1, 5.8)
        z = self.r.stand()['zeilen']
        self.assertEqual([(x['nr'], x['runden'], x['beste_ms']) for x in z], [(5, 1, 4800), (1, 2, 5000)])
        self.assertEqual(z[1]['abstand_ms'], 200)
        self.assertIn('Bestzeit Fahrer 5: 4,800 s', self.texte())

    def test_mindestzeit(self):
        """Zwei Autos auf einem Regler: Die zu frühe Überfahrt zählt nicht und verschiebt die Messung nicht."""
        self.assertEqual(self.fahre(5, 0, 2.5, 5, 7.5, 10), ['los', 'zu_schnell', 'runde', 'zu_schnell', 'runde'])
        f = self.r.fahrer[5]
        self.assertEqual((f.zeiten, f.zu_schnell), ([5000, 5000], 2))
        self.assertEqual(sum('Zwei Autos auf Regler 5' in t for t in self.texte()), 1)

    def test_doppelt_gemeldet_und_check_lane(self):
        self.fahre(1, 0, 5)
        self.assertIsNone(self.r.durchfahrt(1, 5000))
        self.assertIsNone(self.r.durchfahrt(1, 7000, sektor=2))
        self.assertEqual(self.r.fahrer[1].runden, 1)

    def test_rennen_bis_ins_ziel(self):
        ergebnisse = []
        self.r.bei_ende = ergebnisse.append
        self.starte()
        for nr, s in [(1, .3), (2, .5), (1, 5.3), (2, 5.4), (2, 10.2), (1, 10.6), (2, 15.2)]:
            self.fahre(nr, s)
        self.assertEqual((self.r.sieger, self.r.phase), (2, rennen.LAEUFT))
        self.r.takt()
        self.assertEqual(self.r.phase, rennen.LAEUFT)       # Auto 1 ist noch unterwegs
        self.fahre(1, 15.9)
        self.r.takt()
        self.assertEqual(self.r.phase, rennen.ZIEL)
        self.assertEqual([(e['platz'], e['nr'], e['runden'], e['gesamt_ms']) for e in ergebnisse[0]['ergebnis']],
                         [(1, 2, 3, 14900), (2, 1, 3, 15600)])
        self.assertFalse(ergebnisse[0]['vorzeitig'])
        for t in ('Fahrer 2 führt', 'Letzte Runde', 'Fahrer 2 gewinnt!'):
            self.assertEqual(self.texte().count(t), 1, t)
        self.assertIsNone(self.r.durchfahrt(1, 21000))      # nach dem Ziel zählt nichts mehr

    def test_abstand_und_ueberrundung(self):
        self.starte()
        for nr, s in [(1, 0), (2, .4), (1, 5), (2, 6), (1, 10)]:
            self.fahre(nr, s)
        z = {x['nr']: x for x in self.r.stand()['zeilen']}
        self.assertEqual((z[2]['abstand_ms'], z[2]['abstand_runden']), (1000, 0))   # gemessen an Runde 1, nicht „1 Runde“
        self.r.ziel_runden = 9
        self.fahre(1, 15, 20)
        self.assertEqual({x['nr']: x for x in self.r.stand()['zeilen']}[2]['abstand_runden'], 2)

    def test_ausgefallenes_auto_haelt_das_ziel_nicht_auf(self):
        self.starte()
        self.fahre(2, .5)
        self.fahre(1, .3, 5, 10, 15)
        self.r.takt()
        self.assertEqual(self.r.phase, rennen.LAEUFT)
        self.uhr.t += rennen.NACHLAUF_S + .1
        self.r.takt()
        self.assertEqual(self.r.phase, rennen.ZIEL)
        self.assertEqual([(e['nr'], e['im_ziel']) for e in self.r.ergebnis], [(1, True), (2, False)])

    def test_pause(self):
        self.starte()
        self.fahre(1, 0)
        self.uhr.t = 102.0
        self.r.status(1)
        self.uhr.t = 112.0
        self.assertEqual((self.r.phase, self.r.stand()['rennzeit_ms']), (rennen.PAUSE, 2000))
        self.r.status(2)
        self.r.status(0)
        self.uhr.t = 113.0
        self.assertEqual((self.r.phase, self.r.stand()['rennzeit_ms']), (rennen.LAEUFT, 3000))

    def test_ueberfahrt_kurz_vor_der_meldung_ampel_aus(self):
        """Die Control Unit meldet Durchfahrten vor dem Status: Die erste darf nicht verloren gehen."""
        self.r.vorbereiten()
        self.r.status(7)
        self.fahre(4, 0)
        self.uhr.t += 5
        self.fahre(3, 5.1)
        self.uhr.t += .1
        self.r.status(0)
        self.assertEqual(list(self.r.fahrer), [3])          # die alte (Auto von Hand geschoben) zählt nicht

    def test_uhr_der_control_unit_springt_zurueck(self):
        self.fahre(1, 0, 5)
        self.uhr.t = 110.0
        self.assertEqual(self.r.durchfahrt(1, 40), 'runde')
        self.assertEqual(self.r.fahrer[1].zeiten, [5000, 5000])

    def test_pace_car_ausser_wertung(self):
        self.starte()
        self.fahre(8, 0, 4, 8, 12, 16)
        self.fahre(1, 16.5)
        self.assertIsNone(self.r.sieger)
        self.assertEqual([(x['nr'], x['platz']) for x in self.r.stand()['zeilen']], [(1, 1), (8, None)])

    def test_tank(self):
        self.fahre(1, 0)
        self.r.status(0, [3] + [15] * 7, [False] * 8, True)
        self.r.status(0, [2] + [15] * 7, [True] + [False] * 7, True)
        self.r.status(0, [1] + [15] * 7, [True] + [False] * 7, True)
        self.assertEqual(self.texte().count('Fahrer 1: Tank fast leer'), 1)
        z = self.r.stand()['zeilen'][0]
        self.assertEqual((z['tank'], z['boxen'], z['in_box']), (1, 1, True))

    def test_ghostcar_hat_keinen_tank(self):
        self.fahre(7, 0)
        self.r.status(0, [15] * 6 + [0, 0], [False] * 8, True)
        self.assertIsNone(self.r.stand()['zeilen'][0]['tank'])
        self.assertEqual(self.texte(), [])

    def test_lange_pause_im_training_ist_keine_runde(self):
        self.assertEqual(self.fahre(2, 0, 5, 2000, 2006), ['los', 'runde', 'los', 'runde'])
        self.assertEqual(self.r.fahrer[2].zeiten, [5000, 6000])

    def test_einstellungen(self):
        for falsch in ({'runden': 0}, {'runden': 2.5}, {'runden': True}, {'mindest_s': 'x'}, {'mindest_s': float('nan')},
                       {'fahrer': {'9': {}}}, {'fahrer': {'1': {'farbe': 'red;'}}}, {'fahrer': {'1': {'typ': 'x'}}}, None):
            with self.assertRaises(ValueError, msg=str(falsch)):
                self.r.setze_einstellungen(falsch)
        self.r.setze_einstellungen({'fahrer': {'1': {'name': '  Ingo  '}, '2': {'name': ''}}})
        self.assertEqual((self.r.name(1), self.r.name(2), self.r.einst['runden']), ('Ingo', 'Fahrer 2', 3))


class GhostTest(unittest.TestCase):
    def setUp(self):
        self.uhr, self.gesendet, self.texte, self.ende = Uhr(), [], [], []
        self.g = ghost.Ghost(self.gesendet.append, lambda art, text, s=None: self.texte.append(text), self.uhr)
        self.g.bei_ende = self.ende.append

    def fahre(self, zeit):
        """Zwei Runden je Stufe mit zeit(stufe) in ms, bis der Test endet."""
        while self.g.testet:
            for _ in range(2):
                t = zeit(self.g.stufe)
                self.uhr.t += t / 1000
                self.g.runde(t)

    def test_wirkt(self):
        self.g.starte([9000, 8400, 8420])
        self.fahre(lambda s: 12000 - 400 * s)
        self.assertEqual(self.ende, [{7: 9200, 9: 8400, 11: 7600, 13: 6800, 15: 6000}])
        self.assertTrue(self.g.wirkt)
        self.assertEqual(self.gesendet, [7, 9, 11, 13, 15, 9])      # zuletzt wieder wie vorher

    def test_wirkt_nicht(self):
        self.g.starte([7500])
        self.fahre(lambda s: 7500 + s)
        self.assertIs(self.g.wirkt, False)

    def test_schwankung_ist_keine_wirkung(self):
        """Messung an der echten Bahn vom 25.12.2026: 6 % Unterschied, aber ohne Zusammenhang mit der Stufe."""
        zeiten = {7: 7068, 9: 6860, 11: 6897, 13: 7028, 15: 7295}
        self.g.starte([7228, 7548, 7368])
        self.fahre(zeiten.get)
        self.assertIs(self.g.wirkt, False)

    def test_zu_langsam_dann_abflug(self):
        self.g.starte([7000])
        self.uhr.t += ghost.STILLSTAND_S + 1
        self.g.takt(strom=False)                                    # Strom aus zählt nicht als Stillstand
        self.assertEqual(self.g.stufe, 7)
        self.uhr.t += ghost.STILLSTAND_S + 1
        self.g.takt()
        self.assertEqual(self.g.stufe, 9)
        for t in (8000, 7900):
            self.g.runde(t)
        self.assertEqual(self.g.stufe, 11)
        self.uhr.t += ghost.STILLSTAND_S + 1
        self.g.takt()
        self.assertEqual((self.g.testet, self.g.stufe, self.ende), (False, 9, [{7: None, 9: 7900, 11: None}]))
        self.assertIn('Ghostcar kommt bei Tempo 11 nicht herum. Ist es abgeflogen?', self.texte)

    def test_grenzen(self):
        for falsch in (0, 16, 7.5, True, None, '9'):
            with self.assertRaises(ValueError):
                self.g.setze(falsch)
        with self.assertRaises(ValueError):
            self.g.starte([])


class ServerTest(unittest.TestCase):
    def starte(self, oeffne, demo=True):
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.st = cockpit.Steuerung(cockpit.Ablage(self.ordner.name, demo), oeffne)
        self.server = cockpit.starte_server(self.st, '127.0.0.1', 0)
        self.port = self.server.server_address[1]
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.st.join, 5)
        self.addCleanup(self.st.schluss.set)
        self.st.start()

    def frage(self, art, pfad, koerper=None, kopf=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            c.request(art, pfad, None if koerper is None else json.dumps(koerper), kopf or {})
            a = c.getresponse()
            return a.status, a.read()
        finally:
            c.close()

    def befehl(self, befehl, **mehr):
        return self.frage('POST', '/api/befehl', {'befehl': befehl, **mehr})[0]

    def warte(self, bedingung, dauer=15):
        ende = time.monotonic() + dauer
        while time.monotonic() < ende:
            s = json.loads(self.frage('GET', '/api/stand')[1])
            if bedingung(s):
                return s
            time.sleep(.02)
        self.fail('Zeit abgelaufen, letzter Stand: %s' % s)

    def test_demorennen_vom_start_bis_zum_siegerbild(self):
        """Neue Firmware: Das Cockpit drückt START selbst. 10 Runden mit 12-facher Geschwindigkeit."""
        self.starte(lambda: quelle.DemoCU(tempo=12, saat=3))
        self.warte(lambda s: s['verbindung'] == 'verbunden')
        self.assertEqual(self.befehl('rennen'), 200)
        self.assertEqual(self.befehl('rennen'), 200)        # doppelt getippt: schadet nicht
        self.warte(lambda s: s['phase'] == 'laeuft')
        self.assertEqual(self.befehl('rennen'), 400)
        s = self.warte(lambda s: s['phase'] == 'ziel', 25)
        self.assertEqual((len(s['ergebnis']), s['ergebnis'][0]['runden'], s['ergebnis'][0]['nr']), (4, 10, s['sieger']))
        self.assertEqual(len(json.loads(self.frage('GET', '/api/ergebnisse')[1])), 1)
        self.assertFalse(os.path.exists(os.path.join(self.ordner.name, 'ergebnisse')))      # Demo speichert keine Rennen

    def test_tempotest_auf_der_demobahn(self):
        self.starte(lambda: quelle.DemoCU(tempo=20, saat=5, autos={7: (7.5, .05, 0)}))
        self.assertEqual(self.befehl('ghost_test'), 400)    # noch keine Runde gefahren
        self.warte(lambda s: s['zeilen'] and s['zeilen'][0]['runden'])
        self.assertEqual(self.befehl('ghost_test'), 200)
        g = self.warte(lambda s: not s['ghost']['testet'], 20)['ghost']
        self.assertEqual((g['wirkt'], g['stufe'], len(g['messung'])), (True, 15, 5))
        self.assertEqual(self.befehl('ghost_tempo', stufe=99), 400)
        self.assertEqual(self.befehl('ghost_tempo', stufe=8), 200)

    def test_alte_firmware_start_von_hand(self):
        """Firmware 5326: Das Cockpit drückt nichts, das Rennen beginnt mit START an der Control Unit."""
        demo = quelle.DemoCU(tempo=10, saat=1, version='5326')
        self.starte(lambda: demo)
        self.warte(lambda s: s['verbindung'] == 'verbunden')
        self.befehl('einstellungen', werte={'runden': 2})
        self.befehl('rennen')
        time.sleep(.4)
        s = self.warte(lambda s: True)
        self.assertEqual((s['phase'], s['ampel'], s['tasten']), ('ampel', 0, False))
        demo.start()
        self.warte(lambda s: s['ampel'] == 1)
        self.assertEqual(self.befehl('ohne_ampel'), 400)
        demo.start()
        self.warte(lambda s: s['phase'] == 'ziel')

    def test_echtes_protokoll_mit_abriss(self):
        """carreralib über ein Pseudo-Terminal; mitten im Training reißt die Verbindung ab, die Runden bleiben."""
        master, slave = os.openpty()
        tty.setraw(master)
        cu_sim = FalscheCU(master, [(3, 900, 1)])           # alte Durchfahrt, muss verworfen werden
        cu_sim.start()
        versuche = []

        def oeffne():
            versuche.append(1)
            cu = ControlUnit(os.ttyname(slave), timeout=1.0)
            if len(versuche) == 1:
                orig, zaehler = cu.poll, [0]

                def poll():
                    zaehler[0] += 1
                    if zaehler[0] == 30:
                        raise connection.TimeoutError('gestellt')
                    if zaehler[0] == 3:
                        self.befehl_ghost = self.befehl('ghost_tempo', stufe=9)
                    if zaehler[0] == 5:
                        cu_sim.ereignisse += [(1, 1000, 1), (2, 1100, 1), (1, 6000, 1), (1, 6000, 1)]
                    return orig()
                cu.poll = poll
            else:
                cu_sim.ereignisse += [(1, 10900, 1), (2, 11100, 1)]
            return cu
        self.starte(oeffne, demo=False)
        s = self.warte(lambda s: sum(z['runden'] for z in s['zeilen']) == 3)
        self.assertEqual({z['nr']: (z['runden'], z['beste_ms']) for z in s['zeilen']}, {1: (2, 4900), 2: (1, 10000)})
        self.assertEqual((len(versuche), s['firmware'], s['tasten']), (2, '5337', True))
        self.assertEqual((self.befehl_ghost, cu_sim.befehle.count(b'J')), (200, 1))     # Tempo kam über das Protokoll an
        self.assertEqual(cu_sim.befehle.count(b'='), 1)     # nur beim ersten Verbinden auf null
        with open(self.st.ablage.csv_pfad, encoding='utf-8') as f:
            self.assertEqual([z.split(',')[2] for z in f.read().splitlines()], ['auto', '1', '1', '2'])

    def test_einstellungen_bleiben_und_kaputte_datei_schadet_nicht(self):
        self.starte(lambda: quelle.DemoCU(saat=1))
        self.assertEqual(self.befehl('einstellungen', werte={'fahrer': {'1': {'name': 'Zoë <b>'}}}), 200)
        a = cockpit.Ablage(self.ordner.name)
        self.assertEqual(a.lade_einstellungen()['fahrer']['1']['name'], 'Zoë <b>')
        with open(os.path.join(self.ordner.name, 'einstellungen.json'), 'w') as f:
            f.write('{halb')
        self.assertEqual(a.lade_einstellungen()['fahrer']['1']['name'], 'Fahrer 1')

    def test_schutz(self):
        self.starte(lambda: None)
        self.assertEqual(self.frage('GET', '/')[0], 200)
        self.assertEqual(self.frage('GET', '/schriften/shrikhand.woff2')[0], 200)
        for pfad in ('/../cockpit.py', '/..%2fcockpit.py', '/schriften', '/gibtsnicht.js'):
            self.assertEqual(self.frage('GET', pfad)[0], 404, pfad)
        self.assertEqual(self.frage('GET', '/', kopf={'Host': 'boese.example'})[0], 403)
        self.assertEqual(self.frage('POST', '/api/befehl', {'befehl': 'training'}, {'Origin': 'http://boese.example'})[0], 403)
        self.assertEqual(self.befehl('quatsch'), 400)
        self.assertEqual(self.befehl('rennen'), 400)        # ohne Bahn kein Rennen

    def test_ereignisstrom(self):
        self.starte(lambda: quelle.DemoCU(tempo=10, saat=2))
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        self.addCleanup(c.close)
        c.request('GET', '/ereignisse')
        a = c.getresponse()
        staende = []
        while len(staende) < 5:
            z = a.readline()
            if z.startswith(b'data: '):
                staende.append(json.loads(z[6:]))
        v = [s['version'] for s in staende]
        self.assertEqual(v, sorted(set(v)))


if __name__ == '__main__':
    unittest.main()
