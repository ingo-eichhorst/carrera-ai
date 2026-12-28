"""Tests für Qualifying und Arcade.   .venv/bin/python -m unittest -v test_modi"""
import json
import random
import tempfile
import time
import unittest

import arcade
import cockpit
import quelle
import rennen
from test_cockpit import Uhr


class Basis(unittest.TestCase):
    def setUp(self):
        self.uhr = Uhr()
        self.r = rennen.Rennen(uhr=self.uhr, zufall=random.Random(1))
        self.a = self.r.arcade

    def fahre(self, nr, *sekunden):
        for s in sekunden:
            self.zeit(s)
            erg = self.r.durchfahrt(nr, round(s * 1000))
        return erg

    def zeit(self, s):
        self.uhr.t = 100.0 + s
        self.r.takt()

    def texte(self):
        return [m['text'] for m in self.r.meldungen]


class Qualifying(Basis):
    def setUp(self):
        super().setUp()
        self.r.setze_einstellungen({'quali_min': 1})
        self.r.qualifying()

    def test_ablauf(self):
        self.zeit(50)                                       # Uhr steht, bis das erste Auto kommt
        self.assertEqual((self.r.phase, self.r.rest_ms(), self.r.stand()['uhr_laeuft']), ('laeuft', 60000, False))
        self.fahre(1, 60, 66, 71)
        self.fahre(2, 72, 77.5)
        self.zeit(119)
        self.assertEqual((self.r.rest_ms(), self.r.zeit_um), (1000, False))
        self.fahre(1, 119.5)
        self.zeit(121)
        self.assertTrue(self.r.zeit_um)
        self.fahre(2, 121.5, 126)                           # die erste zählt noch, danach ist Schluss
        self.assertEqual(self.r.fahrer[2].runden, 2)
        self.assertEqual(self.r.phase, 'laeuft')
        self.fahre(1, 124)
        self.r.takt()
        s = self.r.stand()
        self.assertEqual((s['phase'], s['modus'], s['sieger'], s['startplaetze']), ('ziel', 'qualifying', 1, ['Fahrer 1', 'Fahrer 2']))
        self.assertEqual([(e['nr'], e['beste_ms']) for e in s['ergebnis']], [(1, 4500), (2, 5500)])

    def test_startplaetze_gelten_fuer_ein_rennen(self):
        self.fahre(1, 1, 7)
        self.fahre(2, 8, 13)
        self.r.beenden()
        self.assertEqual(self.r.startplaetze, [2, 1])
        self.r.setze_einstellungen({'runden': 1})
        self.r.vorbereiten()
        self.assertEqual(self.r.stand()['startplaetze'], ['Fahrer 2', 'Fahrer 1'])
        self.r.losfahren()
        self.fahre(1, 20, 26)
        self.r.takt()
        self.assertEqual((self.r.phase, self.r.startplaetze), ('ziel', []))

    def test_auto_bleibt_nach_ablauf_weg(self):
        self.fahre(1, 0, 5)
        self.zeit(61)
        self.zeit(80)
        self.assertEqual(self.r.phase, 'laeuft')
        self.zeit(82)
        self.assertEqual((self.r.phase, self.r.sieger), ('ziel', 1))

    def test_unterbrechung_haelt_die_uhr_an(self):
        self.r.status(0)
        self.fahre(1, 0, 5)
        self.r.status(1)
        self.assertIn('Qualifying unterbrochen', self.texte())
        self.zeit(300)
        self.r.status(0)
        self.zeit(301)
        self.assertEqual((self.r.phase, self.r.rest_ms()), ('laeuft', 54000))

    def test_ohne_zeiten(self):
        self.r.beenden()
        self.assertEqual((self.r.phase, self.r.sieger, self.r.ergebnis), ('ziel', None, []))


class Arcade(Basis):
    """Rennen mit Regler 1 vorn und 2 dahinter; Ereignisse werden von Hand ausgelöst."""

    def setUp(self):
        super().setUp()
        self.r.setze_einstellungen({'runden': 20})
        self.r.vorbereiten('arcade')
        self.r.losfahren()
        self.r.status(0, [15] * 8, [False] * 8, True, True)
        self.a.naechstes = 1e9                              # keine Verlosung
        self.fahre(1, 0)
        self.fahre(2, 1)
        for i in range(1, 5):
            self.fahre(1, 5 * i)
            self.fahre(2, 1 + 5.2 * i)                      # 1: vier Runden, 2: vier Runden, 1,8 s dahinter
        self.r.status(0, [10] * 8, [False] * 8, True, True)

    def gib(self, id, nr):
        reihe = self.r.wertung()
        self.a.ausloesen(arcade.NACH_ID[id], self.r.fahrer[nr], reihe)
        self.a.naechstes = 1e9

    def runden(self):
        return self.r.fahrer[1].runden, self.r.fahrer[2].runden

    def test_liste(self):
        self.assertEqual((len(arcade.EREIGNISSE), len(arcade.NACH_ID), sum(e.gut for e in arcade.EREIGNISSE)), (20, 20, 10))
        for gut in (True, False):                           # ohne Tempo, Tank und Box bleibt genug übrig
            self.assertGreaterEqual(sum(e.gut == gut and not e.braucht for e in arcade.EREIGNISSE), 4)

    def test_runde_geschenkt_und_gestrichen(self):
        self.gib('abkuerzung', 2)
        self.assertEqual(self.runden(), (4, 5))
        self.assertEqual(self.r.wertung()[0].nr, 2)
        self.gib('zaehler', 2)
        self.assertEqual((self.runden(), self.r.wertung()[0].nr), ((4, 4), 1))
        self.assertEqual(self.r.fahrer[2].beste, 5200)      # Bestzeiten bleiben

    def test_rundenklau_und_schutzengel(self):
        self.gib('klau', 2)
        self.assertEqual(self.runden(), (3, 5))
        self.gib('schutz', 2)
        self.gib('klau', 1)                                 # jetzt führt die 2, aber mit Schutzengel
        self.assertEqual(self.runden(), (3, 5))
        self.assertIsNone(self.a.hat(2, 'schutz'))
        self.gib('schutz', 1)
        self.gib('zaehler', 1)
        self.assertEqual((self.runden(), self.r.meldungen[-1]['karte']['text']), ((3, 5), 'Hält „Zählerdefekt“ von dir ab.'))

    def test_verwechslung(self):
        self.gib('verwechslung', 1)
        self.assertEqual([f.nr for f in self.r.wertung()], [2, 1])
        self.fahre(1, 25)
        self.assertEqual(self.runden(), (5, 4))

    def test_naechste_runde_zaehlt_doppelt_oder_gar_nicht(self):
        for id, dauer, mal in [('doppelt', 5.5, 2), ('attacke', 5.1, 2), ('attacke', 5.3, 1), ('oelspur', 5.5, 0), ('oelspur', 6.3, 1),
                               ('kontrolle', 5.6, 1), ('kontrolle', 5.8, 0)]:
            with self.subTest(id=id, dauer=dauer):
                self.setUp()
                self.gib(id, 2)
                self.fahre(2, 21.8 + dauer)
                self.assertEqual(self.runden(), (4, 4 + mal))
                self.fahre(2, 21.8 + dauer + 5.3)           # danach wieder normal
                self.assertEqual(self.runden(), (4, 5 + mal))

    def test_boxenstrafe(self):
        self.gib('strafe', 1)
        self.fahre(1, 25, 30)
        self.assertEqual(self.runden()[0], 6)
        self.fahre(1, 35)
        self.assertEqual(self.runden()[0], 6)               # nicht in der Box gewesen
        self.gib('strafe', 1)
        self.r.status(0, [10] * 8, [True] + [False] * 7, True, True)
        self.fahre(1, 45, 50, 55)
        self.assertEqual(self.runden()[0], 9)

    def test_boxengeschenk(self):
        self.gib('boxenbonus', 2)
        self.r.status(0, [10] * 8, [False, True] + [False] * 6, True, True)
        self.assertEqual(self.runden(), (4, 5))

    def box(self, tank, an=True):
        self.r.status(0, [tank] + [10] * 7, [an] + [False] * 7, True, True)
        f = self.r.fahrer[1]
        return f.boxen, f.in_box

    def test_box_signal_aus_dem_rennen_davor(self):
        self.assertEqual(self.box(15), (1, True))
        self.r.vorbereiten('arcade')
        self.r.status(0, [15] * 8, [True] + [False] * 7, True, True)
        self.r.losfahren()
        self.fahre(1, 30)
        self.assertEqual(self.box(15), (0, False))          # kein Stopp in diesem Rennen
        self.assertFalse(self.a._passt(arcade.NACH_ID['strafe'], self.r.fahrer[1], self.r.wertung()))
        self.assertEqual(self.box(14, False), (0, False))
        self.assertTrue(self.a._passt(arcade.NACH_ID['strafe'], self.r.fahrer[1], self.r.wertung()))
        self.assertEqual(self.box(14), (1, True))

    def test_zweiter_stopp_bei_stehendem_signal(self):
        self.assertEqual(self.box(10), (1, True))
        self.assertEqual(self.box(9), (1, True))            # letzter Verbrauch vor dem Tanken
        self.assertEqual(self.box(12), (1, True))
        self.assertEqual(self.box(11), (1, False))          # fährt wieder
        self.assertEqual(self.box(12), (1, False))          # kein neuer Stopp, das Auto kam nicht über die Linie
        self.fahre(1, 25)
        self.assertEqual(self.box(11), (1, False))
        self.fahre(1, 30)
        self.assertEqual(self.box(12), (2, True))
        self.assertEqual(self.box(15), (2, True))
        self.assertEqual(self.box(15, False), (2, False))

    def test_in_der_box_endet_ohne_tankmodus_an_der_linie(self):
        self.assertEqual(self.box(10), (1, True))
        self.fahre(1, 25)                                   # die Linie kann in der Boxengasse liegen
        self.assertTrue(self.r.fahrer[1].in_box)
        self.fahre(1, 30)
        self.assertEqual(self.box(10), (1, False))

    def test_wundersprit_ist_kein_boxenstopp(self):
        self.box(10)
        self.fahre(1, 25, 30)
        self.gib('wundersprit', 1)
        self.assertEqual(self.box(15), (1, False))

    def test_tempo_und_rueckkehr_zum_normalen(self):
        self.assertEqual(self.a.tempo_soll(), {n: 11 for n in range(1, 7)})
        self.gib('turbo', 2)
        self.gib('motor', 1)
        self.assertEqual([self.a.tempo_soll()[n] for n in (1, 2, 3)], [8, 15, 11])
        self.fahre(1, 25, 30)
        self.assertEqual(self.a.tempo_soll()[1], 11)        # zwei Runden vorbei
        self.zeit(70)
        self.assertEqual(self.a.tempo_soll()[2], 11)        # steht das Auto, endet der Turbo nach Zeit
        self.gib('freie_bahn', 2)
        self.assertEqual(self.a.tempo_soll()[1], 7)
        self.gib('wild', 1)
        self.assertEqual(self.a.tempo_soll()[1], 1)
        self.r.beenden()
        self.assertEqual(self.a.tempo_soll(), {n: 15 for n in range(1, 7)})

    def test_zuendaussetzer(self):
        self.gib('zuendung', 1)
        stufen = []
        for i in range(14):
            self.zeit(21.8 + i * .5 + .1)
            stufen.append(self.a.tempo_soll()[1])
        self.assertEqual(stufen, [1, 1, 11, 11, 11] * 2 + [1, 1, 11, 11])

    def test_ohne_tempo_ereignisse_bleibt_das_tempo_unberuehrt(self):
        r = rennen.Rennen(uhr=self.uhr)
        self.assertEqual(r.arcade.tempo_soll(), {})
        r.setze_einstellungen({'arcade': {'aus': [e.id for e in arcade.EREIGNISSE if e.braucht == 'tempo']}})
        r.vorbereiten('arcade')
        self.assertEqual(r.arcade.tempo_soll(), {})
        r.vorbereiten('rennen')
        self.assertEqual(r.arcade.tempo_soll(), {})

    def test_tank_wird_gestellt_und_geprueft(self):
        self.gib('leck', 1)
        self.assertEqual(self.a.tank_soll, {1: 5})
        self.r.status(0, [5] + [10] * 7, [False] * 8, True, True)
        self.assertIs(self.a.tank_wirkt, True)
        self.gib('wundersprit', 2)
        self.a.tank_soll.clear()
        self.r.status(0, [5, 13] + [10] * 6, [False] * 8, True, True)
        self.assertEqual(self.a.tank_soll, {2: 15})         # hält voll

    def test_tank_laesst_sich_nicht_stellen(self):
        self.gib('leck', 1)
        self.zeit(26)
        self.r.status(0, [10] * 8, [False] * 8, True, True)
        self.assertIs(self.a.tank_wirkt, False)
        f = self.r.fahrer[1]
        self.a.zuletzt.clear()
        self.assertFalse(self.a._passt(arcade.NACH_ID['leck'], f, self.r.wertung()))
        self.assertIn('Tank-Ereignisse fallen aus', self.texte()[-1])

    def test_tempotest_im_training(self):
        self.r.training()
        with self.assertRaises(ValueError):
            self.a.tempotest()
        self.fahre(3, 40, 45)
        self.a.tempotest()
        self.assertEqual(self.a.tempo_soll(), {3: 5})       # nur dieses Auto wird angefasst
        self.zeit(54)
        self.assertEqual(self.a.tempo_soll(), {3: 15})

    def test_einstellungen(self):
        for falsch in ({'modus': 'x'}, {'quali_min': 0}, {'quali_min': True}, {'arcade': 5}, {'arcade': {'tempo': 4}},
                       {'arcade': {'haeufigkeit': []}}, {'arcade': {'aus': ['gibtsnicht']}}, {'arcade': {'aus': [[]]}}):
            with self.assertRaises(ValueError, msg=falsch):
                self.r.setze_einstellungen(falsch)
        self.r.setze_einstellungen({'arcade': {'aus': ['turbo', 'turbo']}})
        self.assertEqual(self.r.einst['arcade'], {'haeufigkeit': 'normal', 'tempo': 15, 'aus': ['turbo']})


class Zufallsrennen(unittest.TestCase):
    def test_300_rennen(self):
        """Regeln, die in jedem Arcade-Rennen gelten müssen."""
        alle, je_rennen = set(), []
        for saat in range(300):
            z, uhr = random.Random(saat), Uhr()
            r = rennen.Rennen(uhr=uhr, zufall=random.Random(saat))
            autos = z.sample(range(1, 8), z.randint(1, 6))
            r.setze_einstellungen({'runden': z.choice([3, 10, 20, 40]), 'arcade': {'haeufigkeit': z.choice(['normal', 'oft'])}})
            tempo = {n: z.uniform(4.8, 6.5) for n in autos}
            kommt = {n: .5 + i * .2 for i, n in enumerate(autos)}
            tank, wirkt = {n: 15.0 for n in autos}, z.random() < .5
            r.vorbereiten('arcade')
            r.losfahren()
            t, ausgeloest = 0, []
            orig = r.arcade.ausloesen

            def ausloesen(e, f, reihe):
                platz = reihe.index(f)
                if len(reihe) > 1:
                    self.assertFalse(platz == 0 and e.gut, 'der Erste bekommt keinen Bonus')
                    self.assertFalse(platz == len(reihe) - 1 and not e.gut, 'der Letzte bekommt keine Panne')
                self.assertFalse(r.letzte_runde_gemeldet or r.sieger)
                ausgeloest.append(e.id)
                orig(e, f, reihe)
            r.arcade.ausloesen = ausloesen
            while r.phase != 'ziel' and t < 900:
                t += .1
                gefahren = False
                uhr.t = 100 + t
                box = [tank.get(n, 15) < 3 for n in range(1, 9)]
                r.status(0, [int(tank.get(n, 0)) for n in range(1, 9)], box, True, True)
                for n in autos:
                    if t >= kommt[n]:
                        vorher, gefahren = r.sieger, True
                        r.durchfahrt(n, round(kommt[n] * 1000))
                        kommt[n] += max(3.2, z.gauss(tempo[n], .3))
                        tank[n] = 15.0 if tank[n] < 3 else tank[n] - 1
                        if vorher is None and r.sieger is not None:
                            self.assertEqual(r.sieger, n, 'nur wer über die Linie fährt, gewinnt')
                r.takt()
                if wirkt:
                    for n, v in r.arcade.tank_soll.items():
                        tank[n] = float(v)
                r.arcade.tank_soll.clear()
                self.assertTrue(all(1 <= v <= 15 for v in r.arcade.tempo_soll().values()))
                for f in r.fahrer.values():
                    self.assertTrue(0 <= f.runden <= r.ziel_runden)
                if gefahren:
                    self.assertTrue(all(f.marken == sorted(f.marken) for f in r.fahrer.values()))
                    json.dumps(r.stand())
            self.assertEqual(r.phase, 'ziel', saat)
            self.assertEqual(r.ergebnis[0]['nr'], r.sieger)
            self.assertEqual(r.ergebnis[0]['runden'], r.ziel_runden)
            self.assertEqual(set(r.arcade.tempo_soll().values()), {15})
            alle |= set(ausgeloest)
            if r.ziel_runden == 20 and len(autos) > 1:
                je_rennen.append(len(ausgeloest))
        self.assertEqual(alle, set(arcade.NACH_ID))         # jedes Ereignis kommt vor
        self.assertGreater(sum(je_rennen) / len(je_rennen), 5)


class ServerModi(unittest.TestCase):
    def starte(self, **mehr):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.demo = quelle.DemoCU(tempo=12, saat=3, **mehr)
        self.st = cockpit.Steuerung(cockpit.Ablage(ordner.name, True), lambda: self.demo)
        self.addCleanup(self.st.join, 5)
        self.addCleanup(self.st.schluss.set)
        self.st.start()
        self.warte(lambda: self.st.verbindung == 'verbunden')

    def warte(self, bedingung, dauer=25):
        ende = time.monotonic() + dauer
        while not bedingung():
            self.assertLess(time.monotonic(), ende, 'Zeit abgelaufen')
            time.sleep(.01)

    def test_arcade_rennen_stellt_das_tempo_zurueck(self):
        self.starte()
        self.st.r.arcade.zufall = random.Random(31)         # lost das erste Ereignis gleich nach der ersten Runde aus
        self.st.befehl({'befehl': 'einstellungen', 'werte': {'runden': 8, 'arcade': {'haeufigkeit': 'oft'}}})
        self.st.befehl({'befehl': 'rennen', 'modus': 'arcade'})
        self.warte(lambda: self.demo.stufen.get(6) == 11)
        with self.assertRaises(ValueError):
            self.warte(lambda: self.st.r.phase == 'laeuft')
            self.st.befehl({'befehl': 'rennen', 'modus': 'qualifying'})
        self.warte(lambda: self.st.r.phase == 'ziel')
        self.warte(lambda: self.demo.stufen == {n: 15 for n in range(1, 7)})
        self.assertTrue(self.st.ablage.gemerkt[0]['ereignisse'])

    def test_beenden_mitten_im_arcade_rennen(self):
        self.starte()
        self.st.befehl({'befehl': 'rennen', 'modus': 'arcade'})
        self.warte(lambda: self.demo.stufen.get(6) == 11)
        self.st.schluss.set()
        self.st.join(5)
        self.assertEqual(self.demo.stufen, {n: 15 for n in range(1, 7)})

    def test_control_unit_nimmt_das_tempo_nicht_an(self):
        from carreralib.connection import TimeoutError as KeineAntwort

        def nein(*a):
            raise KeineAntwort('gestellt')
        self.starte()
        self.demo.setspeed = nein
        self.st.befehl({'befehl': 'einstellungen', 'werte': {'runden': 3}})
        self.st.befehl({'befehl': 'rennen', 'modus': 'arcade'})
        self.warte(lambda: self.st.r.phase == 'ziel')       # das Rennen läuft trotzdem durch



class Restrunden(Basis):
    def test_sagt_wie_viele_runden_noch_kommen(self):
        """Danach entscheidet die KI, ob sie noch tankt. Lieber eine Runde zu viel als eine zu wenig."""
        self.assertEqual(self.r.noch_runden(), {})                      # Training
        self.r.setze_einstellungen({'runden': 10}); self.r.vorbereiten('rennen'); self.r.losfahren()
        zeiten = sorted([(1 + 6 * i, 1) for i in range(7)] + [(2 + 9 * i, 2) for i in range(5)])
        for s, nr in zeiten:
            self.fahre(nr, s)
        noch = self.r.noch_runden()                                     # Auto 1 hat 6 Runden, Auto 2 vier und ist langsamer
        self.assertEqual(noch[1], 4)
        self.assertEqual(noch[2], 5)                                    # nicht 6: Ist Auto 1 nach vier Runden im Ziel, fährt Auto 2 nur noch seine Runde zu Ende
        self.r.beenden()
        self.assertEqual(self.r.noch_runden(), {})


if __name__ == '__main__':
    unittest.main()
