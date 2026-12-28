# Renn-Cockpit und Rundenzähler am Mac (USB oder AppConnect)

## Renn-Cockpit

Der Mac liest die Control Unit, die Anzeige läuft im Browser auf jedem Gerät im Heimnetz (Fernseher, iPad, Handy).

```sh
cd rundenzaehler
.venv/bin/python cockpit.py           # mit Bahn
.venv/bin/python cockpit.py --demo    # ohne Bahn, mit erfundenen Autos (--tempo 5 für Zeitraffer)
```

Die Adressen für die anderen Geräte stehen im Terminal (Port 8132). Beenden mit Strg+C.

Unten im Pult wählt man den Modus:

- **Freies Training:** Jedes Auto erscheint nach der ersten Überfahrt. Sortiert wird nach der besten Runde.
- **Qualifying:** Dauer in Minuten wählen und starten, die Ampel braucht es nicht. Die Uhr läuft ab der ersten Überfahrt. Ist die
  Zeit um, zählen angefangene Runden noch. Die Reihenfolge steht beim nächsten Rennen als Startplätze auf der Startwand.
- **Rennen:** Rundenzahl wählen, „Rennen starten“, Autos vor die Linie stellen, START an der Control Unit drücken. Beim ersten
  Druck gehen die Lichter an, beim zweiten läuft die Ampel. Das Rennen beginnt, wenn die Lichter ausgehen. Hat der Erste alle
  Runden geschafft, ist für jeden anderen bei der nächsten Überfahrt Schluss. Wer 20 s danach nicht da ist, wird trotzdem gewertet.
- **Arcade:** wie ein Rennen, dazu 20 Ereignisse (siehe unten).

Außerdem:

- **Firmware:** Tastendrücke per Funk nimmt die Control Unit laut OpenLap erst ab Firmware 5331 an. Dann drückt das Cockpit
  START selbst. Mit 5326 drückt man an der Control Unit. Das gilt auch für `runden.py --start`.
- **Lange Pause:** Dauert eine Runde im Training länger als 2 Minuten, zählt sie nicht, die Zeit startet neu.
- **Mindestrundenzeit** (Standard 3 s, unter „Fahrer“): Schnellere Überfahrten zählen nicht und werden angezeigt. So fallen zwei
  Autos auf demselben Regler auf.
- **Fahrer:** Regler 1–6 mit Name, Farbe und „Mensch“ oder „KI“. Das Ghostcar (7) wird gewertet, das Pace-Car (8) nicht.
- **Ghostcar programmieren** (Anleitung 30352): nur dieses Auto auf die Bahn, zweimal CODE an der Control Unit, einmal
  Weichentaste am Regler. Leuchtet die mittlere LED wieder, mit dem Regler auf Tempo bringen und noch einmal die Weichentaste drücken.
- **Ghostcar steuern** (Knopf „Ghostcar“): Tempo 1–15. Der **Tempotest** fährt die Stufen 7, 9, 11, 13 und 15, misst je eine Runde
  und stellt danach die Stufe ein, die dem Tempo vorher am nächsten kommt. Ergebnis in `ghost-tempo.json`.
- **Tank und Box:** Der Tank erscheint nur bei eingeschaltetem Tankmodus und angeschlossener Boxengasse. Die Control Unit meldet „in der
  Box“ noch Runden nach der Ausfahrt. Als Stopp zählt darum nur ein neu einsetzendes Signal oder erneutes Tanken.
- **Geräusche:** Knopf „Ton“ auf dem Gerät, das klingen soll. Dort lassen sich 16 Geräusche einzeln anhören, ein- und ausschalten,
  auch die gesprochene Ansage. Die Auswahl gilt je Gerät und bleibt gespeichert. Steht dort „Ton: tippen“, einmal irgendwo
  auf die Seite tippen: Browser erlauben Ton erst danach. Alle Klänge entstehen im Browser, es gibt keine Tondateien.
  Ist das Cockpit in mehreren Tabs offen, macht nur der zuletzt benutzte Ton.
- **Pause:** START während des Rennens hält es an. Die Rennuhr steht, die laufende Runde enthält die Pause.
- Das Auto auf der Fahrspur jeder Zeile ist aus der eigenen Bestzeit geschätzt, nicht gemessen.
- Reißt die Verbindung ab, verbindet sich das Cockpit selbst neu, die Runden bleiben. Solange OpenLap oder die Carrera-App
  verbunden ist, findet der Mac die AppConnect nicht.
- Jeder im Heimnetz kann die Seite öffnen und bedienen. `--nur-mac` schaltet das ab.

### Arcade

Ein Ereignis trifft ein Auto in dem Moment, in dem es über die Linie fährt. Der Erste bekommt immer eine Panne, der Letzte immer einen
Bonus, dazwischen entscheidet das Los nach Platz. Die erste und die letzte Runde bleiben ruhig. Der Knopf „Ereignisse“ schaltet
jedes einzeln ein und aus und stellt die Häufigkeit ein.

| Braucht | Boni | Pannen |
|---|---|---|
| nur die Wertung | Abkürzung, Doppelte Runde, Attacke, Rundenklau, Schutzengel | Zählerdefekt, Ölspur, Zeitkontrolle, Verwechslung |
| Tempo an der Control Unit (Regler 1–6) | Turbo, Windschatten, Freie Bahn | Motorschaden, Reifenplatzer, Zündaussetzer, Wildwechsel |
| Boxengasse | Boxengeschenk | Boxenstrafe |
| Tankmodus (Regler 1–4) | Wundersprit | Tankleck |

- **Tempo:** Im Arcade-Rennen fahren alle höchstens mit Stufe 11 von 15, damit der Turbo Luft hat. Danach stellt das Cockpit alle Autos
  auf das „normale Tempo“ (Standard 15). Die Control Unit verrät das vorher eingestellte Tempo nicht; war es niedriger, dort
  eintragen. Sind alle Tempo-Ereignisse aus, bleibt das Tempo unberührt. Autos, die beim Zurückstellen nicht auf der Bahn stehen,
  bleiben langsam: Knopf „Alle Autos darauf stellen“.
- **Tank:** Übernimmt die Control Unit den ersten gestellten Tankstand nicht binnen 4 s, fallen die Tank-Ereignisse von selbst aus.

| Pfad | Inhalt |
|---|---|
| `cockpit.py` | Server: liest die Control Unit, liefert die Seite, speichert |
| `rennen.py` | Rennlogik ohne Funk und Webseite; hier docken später die KI-Autos an |
| `arcade.py` | Arcade: Liste, Verlosung und Wirkung der Ereignisse |
| `ghost.py` | Ghostcar: Tempo stellen und messen |
| `quelle.py` | Verbindung zur Control Unit mit Zeitgrenzen, Demo-Bahn |
| `plaetze.py` | Wer fährt auf welchem Platz: Handy oder KI, mit Notstopp |
| `ki.py` | KI-Fahrer |
| `auge.py` | Kamera: verfolgt die Autos, erkennt Stillstand und Abflug |
| `schiene.py` | Kamera: Verfolgung entlang der Schlitze, mit mehreren Annahmen an Weichen |
| `wege.py` | Wege an den Start: welches Auto zuerst, auf welcher Spur, an welchen Autos vorbei |
| `plan.py`, `strecke.json` | Streckenplan im Kamerabild wiederfinden, Orte in Metern, Tempoprofil |
| `strecke_export.js` | schreibt `strecke.json` aus dem Plan der Simulation |
| `draht.py` | Leitung zum Funk-Pi (`PiRF-A/Software/funkplaetze.py`), in der Demo zur erfundenen Bahn |
| `ws.py`, `sicher.py` | WebSocket vom Handy, HTTPS auf demselben Port |
| `zertifikat.pem` | Schlüssel und Zertifikat für HTTPS (entsteht beim ersten Aufruf, nicht weitergeben) |
| `web/` | Anzeige, Klänge in `ton.js`. Schriften Shrikhand und Sofia Sans Extra Condensed (Google Fonts, SIL Open Font License) |
| `einstellungen.json` | Modus, Rundenzahl, Qualifying-Dauer, Fahrer, Mindestrundenzeit, Arcade (entsteht beim ersten Ändern) |
| `runden/cockpit-….csv` | jede Runde, auch im Training |
| `ergebnisse/rennen-….json` | jedes Rennen und Qualifying, bei Arcade mit allen Ereignissen. Die Demo speichert weder Runden noch Rennen |
| `test_cockpit.py` | 26 Tests: Rennlogik, Ghostcar, Server, Demo-Rennen, Protokoll über ein Pseudo-Terminal mit Verbindungsabriss |
| `test_modi.py` | 27 Tests: Qualifying, Boxenstopps, jedes Arcade-Ereignis, 300 ausgeloste Rennen, Tempo wird zurückgestellt |
| `test_plaetze.py` | 33 Tests: KI, Plätze, Notstopp, Leitung zum Pi, Handy über WebSocket und HTTPS |
| `test_schiene.py` | 22 Tests: Verfolgung an den Schlitzen mit Bildern der simulierten Kamera, auch wenn sie angestoßen wird |
| `test_wege.py` | 7 Tests: Wege an den Start, auch aus 250 zufälligen Ausgangslagen |
| `test_auge.py` | 49 Tests: Kamera mit gemalter Bahn, Verwechslungen, Hindernisse, KI mit Kamera |
| `test_plan.py` | 62 Tests: Strecke im Bild finden, stehende Autos, Aufstellen, Brücke, Tempoprofil, Fahren nach Plan, Verkehr, Weichen, Boxenstopp |
| `test_aufnahme.py` | 3 Tests: Flugschreiber |
| `testaufnahmen.py`, `aufnahme.py` | Flugschreiber und Prüfung mit echten Aufnahmen |
| `netzauge.py`, `netz.onnx`, `bahn-gebaut.json` | neuronales Netz für die vier Autos (`cockpit.py --netz`, sonst aus), gelernt in `../bahn3d`; Prüfung an Aufnahmen: `testdaten/netz_vergleich.py` |
| `test_ton.js` | 11 Tests: welches Geräusch zu welchem Ereignis, nur ein Tab macht Ton |
| `test_regler.js` | 2 Tests: Lagesensor hochkant und quer |

Tests: `.venv/bin/python -m unittest test_cockpit test_modi test_runden test_plaetze test_auge test_schiene test_wege test_plan test_aufnahme` und `node --test test_ton.js test_regler.js`

## Handy als Regler und KI-Gegner

Im Cockpit auf „Regler“ tippen und den QR-Code mit dem Handy öffnen (oder `/regler` hinter die Adresse setzen). Dort wählt man einen
der sechs Plätze und fährt selbst oder lässt die KI fahren. Der Weg: Handy → WLAN → Mac → ssh → Funk-Pi `pirf1` → Bahn.

- **Auto programmieren:** „Auto neu programmieren“, Platz wählen, nur dieses Auto auf die Bahn stellen, an der Control Unit einmal CODE
  drücken, dann am Handy die Weichentaste. Leuchtet die mittlere LED dauerhaft, ist das Auto auf den Platz programmiert.
- **Finger:** Gas ist der Schieber, dazu die Taste „Weiche“. „Sanft“ begrenzt das Gas auf 47 %, „Mittel“ auf 71 %.
- **Neigen:** Daumen auf das Gasfeld legen (dort ist Gas 0), Handy nach vorn kippen gibt Gas, 30° sind voll. Zur Seite kippen, ab 20°,
  drückt die Weichentaste. Daumen weg heißt Stopp. Den Lagesensor geben Handys nur auf verschlüsselten Seiten frei. Darum öffnet
  sich beim ersten Mal `https://…` auf demselben Port, und der Browser warnt vor dem Zertifikat, das der Mac sich selbst ausgestellt hat.
  Am besten vorher die Drehsperre des Handys einschalten.
- **KI:** Sie sieht ihr Auto nur an der Zähllinie, fährt mit gleichmäßigem Gas, beginnt langsam (Gasstufe 3 von 15) und tastet sich Runde für Runde an
  die eingestellte Rundenzeit heran. Kommt das Auto nicht mehr an, hält sie an und wartet auf „Weiterfahren“; danach fährt sie
  langsamer als beim Abflug. Sie wechselt manchmal die Spur, tankt aber nicht:
  Ist der Tank leer, wartet sie, bis das Auto wieder Sprit hat.
- **Kamera:** Ein iPhone schräg oder senkrecht über der Bahn (Kamera-Übergabe von macOS: gleicher Apple-Account, WLAN und Bluetooth an,
  iPhone gesperrt und ruhig). Im Cockpit auf dem Mac unter „Regler“ einschalten. Das Auge erkennt die Strecke in etwa 2 Sekunden am
  Bild, ohne Marken und ohne Lernrunde, und kennt dann Ort, Spur und Tempo jedes Autos. Grundlage ist der Streckenplan in
  `strecke.json`; nach einem Umbau der Bahn neu erzeugen (`node strecke_export.js`, Plan in `sim/kern.js`). Passt der Plan nicht, lernt
  das Auge die Strecke aus zwei Runden eines einzelnen Autos. Das Bild gibt es nur auf dem Mac. Die Kameralage steht in `kamera.json`. Braucht `ffmpeg` sowie `numpy` und `opencv-python-headless` in der `.venv`.
- **KI mit Kamera:** Sie fährt nach einem Tempoprofil: in Kurven so schnell, wie der Radius erlaubt, davor gebremst, auf Geraden
  schneller. Sie misst, wie schnell ihr Auto bei welcher Gasstufe ist, und steigert sich Runde für Runde bis zur gewünschten Rundenzeit.
  Nach einem Abflug kennt sie die Grenze des Autos. Verschwindet es bei voller Fahrt, nimmt sie das Gas weg. Steht es wieder auf der Bahn,
  fährt sie nach knapp 3 Sekunden von selbst weiter. Sie hält Abstand zum Auto voraus auf derselben Spur, wartet hinter stehenden Autos
  und überholt an der Weiche, wenn die andere Spur frei ist. Bei Tank 3 oder weniger fährt sie in die Box und tankt.
- **Karte:** „Karte“ zeigt die Bahn von oben, mit jedem Auto an seinem Ort. Was jedes Auto gerade tut (fährt, folgt, überholt, wartet, tankt …),
  steht dann links im Rennstand, mit Gas als Balken und Tempo. Muss jemand helfen (abgeflogen, ohne Strom, hängt fest), liegt über der Fahrspur ein gelber
  Streifen. Autos, die noch nicht über die Linie gefahren sind, stehen dort schon ohne Zeiten. Mehr verrät der Mauszeiger über dem Zustand.
  Durchscheinende Autos sind gerade verdeckt und ihr Ort ist geschätzt, „?“ ist ein Auto ohne Namen. Sie erscheint von selbst, sobald die Kamera läuft, auch auf Handy und Tablet. Das Kamerabild gibt es nur auf dem Mac.
- **Vorfahrt an der Box:** Wer fertig getankt hat, wartet in der Gasse, bis auf der Innenspur niemand kommt. Wer dort ankommt, bremst für ein
  Auto, das schon ausfährt.
- **An die Startlinie:** Der Knopf über der Karte bringt alle Autos, die der Mac fährt, vor die Zähllinie: je zwei nebeneinander,
  22 cm vor der Linie, damit keins schon beim Aufstellen eine Runde zählt, die zweite Reihe 1 m davor, weil an der Boxeneinfahrt kein Auto halten darf.
  Fährt der Mac alle Autos, steht der ganze Weg vorher fest: `wege.py` sucht ihn wie in einem Graphen, um stehende Autos herum und notfalls über eine Parkstelle.
  Dann fährt genau ein Auto, das nächste erst, wenn es steht. Findet die Kamera eins nicht, bittet das Cockpit, es ein Stück zu schieben, statt zu raten. Vorher tippt sie jedes Auto kurz an (siehe unten). Das geschieht auch von selbst, wenn ein Training, Qualifying oder Rennen beginnt.
  Im Rennen fahren sie los, wenn die Ampel ausgeht. Im Training und Qualifying fahren sie los, sobald der Mensch losfährt, ohne Mensch nach 3 s.
  Nach dem Knopf warten sie auf „KI losfahren lassen“. Autos mit wenig Sprit tanken vorher. Autos an echten Handreglern
  muss der Mensch selbst hinstellen.
- **Farben:** Nach der ersten Überfahrt bekommt jeder Platz im Cockpit die echte Farbe seines Autos. Wer sie unter „Fahrer“ ändert,
  behält seine Wahl, bis dort ein Auto in anderer Farbe fährt.
- **Flugschreiber:** Das Cockpit hält die letzte Minute der Kamera im Speicher. Bleibt ein KI-Auto stehen, war ein Name falsch, verrutscht die
  Kamera, verdeckt jemand die Bahn oder tippt man über der Karte auf „Problem merken“, speichert es sie in `aufnahmen/`, etwa 45 MB je Aufnahme,
  höchstens 3 GB von selbst. **Die Bilder zeigen auch den Raum und Menschen darin.** Sie bleiben auf diesem Mac. `--ohne-aufnahmen` schaltet das ab.
- **Gelbe Flagge:** Fahren nur KI-Autos und ist eins länger als 0,9 s nicht zu sehen, halten alle an, bis es wiedergefunden ist. Das gilt auch, wenn es als
  abgeflogen gilt. Nach 3 s tippt sie nur dieses Auto an, höchstens in zwei Anläufen. Findet sie es nicht, bittet sie um Hilfe und wartet weiter.
  Im Rennen halten sie außerdem mindestens 50 cm Abstand: Dichter verschmelzen zwei Autos im Bild zu einem.
- **Gleichmäßig fahren:** Ist die Rundenzeit bequem zu schaffen, plant die KI überall dasselbe Tempo und bremst nur, wo eine Kurve es verlangt.
- **Weichen:** 50 cm vorher holt sie Schwung (1,15 m/s) und nimmt auf der Weiche das Gas nicht weg, dort gibt es Stellen ohne Strom. Schneller als
  1,35 m/s fährt sie nicht hinein, sonst müsste sie darauf bremsen. Steht oder kriecht schon ein Auto darauf, wartet sie davor, höchstens 20 s.
  Ist das Auto voraus noch auf der Weiche und näher als 1,2 m, bleibt sie ebenfalls davor. Muss sie anhalten, rollt sie erst hinunter, höchstens 1,35 s lang.
- **Im Ziel:** Fahren nur KI-Autos, dreht jedes nach dem Ziel noch eine halbe Runde. Hinter der Linie versperrte es sonst den anderen den Weg.
- **Jemand im Bild:** Fahren nur KI-Autos und verdeckt jemand mehr als 1,5 m Fahrspur (oder länger als 1 s mehr als 0,5 m), halten alle an, bis die
  Sicht wieder frei ist. Ein Fuß neben der Bahn hält niemanden an. Sonst klebt die
  Verfolgung am Rand eines Beins, und das Auto fährt blind weiter.
- **Licht ist kein Mensch und kein Auto:** Scheinwerfer machen Wand und Boden nur heller und bläulich, dafür hält niemand an. Den Lichtfleck eines
  geparkten Autos auf der Nachbarspur lernt die Verfolgung nach einer Sekunde und lässt andere hindurchfahren.
- **Niemand überholt im Schlitz:** War die Kamera kurz weg, sucht das vordere Auto zuerst. So tauschen zwei Autos auf derselben Spur nie die Namen.
- **Aufgestellt heißt fertig:** Nach „Die Autos stehen am Start“ bewegt sich nichts mehr, bis jemand das Rennen startet oder neu aufstellt.
- **Zu langsam:** Kommen weniger als 5 Bilder je Sekunde, gilt die Kamera als blind, und beim Aufstellen gibt niemand Gas. Hält das iPhone die Kamera an, ebenso.
- **Kamera angestoßen:** Alle 0,35 s vergleicht das Auge die Kanten im Bild. Steht die Kamera anders, gibt niemand Gas, bis die Strecke wieder angelegt ist,
  meist nach 0,1 s. Was stand, behält seinen Namen, was fuhr, muss sie erst wieder erkennen.
- **Mit neuronalem Netz (`cockpit.py --netz`):** Dann sagt allein das Netz, wo welches Auto ist. Es braucht kein Bild der leeren Bahn und tippt nicht an; nur wer beim Aufstellen
  nicht zu sehen ist, etwa unter der Brücke, rollt kurz hervor. Die vier Autos 1, 2, 5 und 6 erkennt es am Aussehen. Jedes andere Auto sieht es auch, die Nummer bekommt es,
  wenn die Control Unit es an der Zähllinie zählt oder wenn es als einziges losrollt, sobald sein Platz Gas bekommt. Sieht eins aus wie der Porsche, zählt aber als Ghostcar 7, gilt nach zwei Überfahrten die Control Unit.
  - Fehlt ein Auto, fahren die anderen weiter; nach 5 s kommt eine Meldung. Leute im Bild halten niemanden an.
  - Ein Auto, das neben dem Schlitz oder zwischen den Spuren liegt, versperrt die Spuren, auf die es ragt. Greift jemand danach, sperrt es beide, denn gleich steht es vielleicht auf der anderen.
  - Wer unter der Brücke verschwindet und nicht wieder herauskommt, liegt dort: Die anderen halten davor.
  - Autos im Ziel rollen mit höchstens 1 m/s weiter, bis alle da sind, längstens 90 s.
- **Alte Fehler prüfen:** `.venv/bin/python testaufnahmen.py` spielt alle Aufnahmen und Fotos (`aufnahmen/`, `testdaten/`) durch die aktuelle Fassung.
  Als Wahrheit gilt die Zähllinie. `testaufnahmen.py --film NAME` macht aus einer Aufnahme ein Video. `testdaten/rennsim.py 45 1` fährt ein
  Rennen mit drei gemalten Autos.
- **Simulation:** `testdaten/bahnsim.py SAAT` fährt Antippen, Aufstellen und Rennen mit vier Autos durch, gesehen von einer simulierten Kamera aus
  echten Nachtbildern dieses Zimmers: Lichtkegel, schwaches Licht (`--hell .55`), Weichen ohne Strom, Bremsweg, Abflüge, Beine im Bild und jemand,
  der hängende Autos anschiebt. Mit `--runden 40` fährt sie ein ganzes Rennen; `bestanden` heißt: alle vier im Ziel, kein Anstoß, kein Abflug,
  keine Hilfe. Wie oft der Strom an Weichen aussetzt, ist an 341 echten Überfahrten geeicht. `testdaten/viele.py 1 61` rechnet viele Fälle und zählt, wie oft alles geklappt hat.
  `testdaten/nachspiel.py` zeichnet solche Fahrten auf und spielt sie der Verfolgung immer gleich vor. Damit misst man eine Änderung, ohne dass der Zufall mitspielt.
- **Gemischte Spiele:** `testdaten/spielsim.py SAAT --besetzung "k1 k2 r5 gx" --runden 20 [--tank] [--leute 2] [--licht abend]` spielt mit KI (k), Mensch am Handregler (r) oder Handy (h)
  und Ghostcar (g), Aussehen 1, 2, 5, 6 oder x für eine fremde Farbe. Menschen fliegen ab, Leute laufen am Rand und durchs Bild und setzen Autos wieder ein. `testdaten/spielreihe.py 1 61 DATEI.jsonl`
  würfelt 60 solche Spiele und rechnet sie nebeneinander, alle mit demselben eingefrorenen Stand. `gut` heißt: alle KI-Autos im Ziel, kein KI-Auto fuhr mit mehr als 0,3 m/s auf oder flog zu schnell ab, keins stand grundlos oder mit leerem Tank.
  Beide Simulationen starten mit `testdaten/sim-ki-wissen.json`; `WISSEN=ki-wissen.json` davor nimmt die echten gelernten Werte. Das vor jedem echten Rennen einmal tun.
- **Umgebungsvariablen für `spielsim.py`:** `ZIELE='{"2":5500}'` Zielzeit je KI-Auto (ms), `KV='{"1":0.33}'` wie kräftig ein Auto ist, `GRIP=1` Faktor für die Haftung,
  `HAND=.3` wie oft der gemeldete Ort eines Autos zurückhängt, `WISSEN=datei.json` gelernte Werte, `XWIE=1` ein fremdes Auto sieht in 65 % der Bilder aus wie Auto 1.
- **Echtes Rennen mit Wächter:** `werkzeug/rennen_sicher.py 1:6000,2:5500,6:9300 20 [--mensch]` stellt die genannten KI-Autos auf, startet das Rennen, hält bei Gefahr
  an und nimmt die KI danach von allen Plätzen. Mit `--mensch` fährt jemand am Handregler mit, dessen Auto nicht genannt wird. START drückt man an der Control Unit.
- **Buchse ist nicht Nummer** (Anleitungen 30352 und 10109). Mit dem Funkempfänger WIRELESS+ an Buchse 1 gilt: Kabelregler an Buchse 3 = **Nummer 5**, an Buchse 4 = **Nummer 6**, Buchse 2 bleibt frei
  (nur für den Tower 10108). Funkregler haben die Nummer, auf die sie am Empfänger angemeldet sind (1 bis 6). Jede Nummer darf nur einmal vorkommen, auch bei den KI-Autos: Sonst fahren zwei Autos mit einem Regler.
  - Funkregler neu anmelden: SET am Empfänger so oft drücken, bis die gewünschte Zahl erscheint, dann den Binding-Knopf oben am Regler. Ein Druck auf den Binding-Knopf zeigt später die Nummer: So oft blinkt die LED.
  - Auto programmieren: **nur dieses Auto** auf die Bahn, einmal CODE an der Control Unit, dann einmal die Weichentaste des Reglers. Fertig, wenn die mittlere LED dauerhaft leuchtet. Jedes andere Auto auf der Bahn bekäme die Nummer mit.
  - Prüfen: im Training mit einem Auto über die Linie fahren und die Nummer im Cockpit ablesen.
- **Vier Autos an beiden Weichen.** `.venv/bin/python -B testaufnahmen.py 1752-weiche` prüft die Originalbilder vom 27.12.2026.
  Der Test prüft Spur, Position und am Ende die Reihenfolge von Rot und Hellblau. Er übernimmt die Nummern bei 45,63 s.
  `.venv/bin/python -B testdaten/weichenfall.py -v` erzeugt dieselbe Szene mit der simulierten Kamera.
  Die Autos und ihre Scheinwerfer folgen beim Wechsel einer geschätzten 40 cm langen Diagonale.
  Bis 58,66 s folgen alle vier Autos den geschätzten Wegen aus der Aufnahme. Dann steuert die KI Rot anhand der Kamerabilder.
  Die übrigen Wege bleiben vorgegeben. `--namenlos` entfernt vor der Wiederanfahrt die Nummer von Hellblau.
  `--hell .55 --fps 20` simuliert wenig Licht und 20 Bilder je Sekunde.
  `ab_freigabe_m` ist der kleinste Abstand zwischen den Fahrzeugmitten von Rot und Hellblau ab der Wiederanfahrt.
  `kontakt` gilt für dieses Paar. Die Grenze liegt bei 14 cm.
- **Licht:** Im Stand schaltet die Weichentaste am Auto das Fahrlicht aus und an. Die KI drückt sie deshalb nur in Fahrt und beim Tanken.
- **Auf der Bahn:** An der Karte lässt sich antippen, welche Autos mitfahren. Autos der KI und jedes Auto, das die Control Unit an der Zähllinie
  meldet, sind von selbst dabei. Sind alle erkannt, ignoriert die Kamera alles Weitere, denn mehr Autos gibt es nicht. Ohne Festlegung ignoriert
  sie nur, was kaum wie ein Auto aussieht. Steht also ein Auto auf der Bahn, das nicht angetippt ist, fährt die KI womöglich auf.
- **Nachjustieren:** Alle 8 Sekunden prüft sie, ob Bahn oder Kamera um Millimeter verrutscht sind, und gleicht das aus.
- **Wer ist wer:** Die Kamera nimmt die Farbe und dazu alles, was die Control Unit und die KI sicher wissen: die Überfahrt an der Zähllinie, wer in
  der Box tankt und welches Auto gerade gar kein Gas bekommt.
- **Stehende Autos** erkennt die Kamera daran, dass die Bahn dort anders aussieht als leer. Gemerkt wird dafür in `bahn-aussehen.npz` nur der
  6 cm breite Streifen um jeden Schlitz, kein Bild vom Raum.
  Bei anderem Licht sieht die leere Bahn anders aus. Sind alle Teilnehmer gefunden, lernt die Kamera den Rest deshalb von selbst als leere Bahn
  neu (`bahn-aussehen.npz`), auch überall dort, wo gerade ein Auto durchgefahren ist. Die Fassung für reines Lampenlicht liegt daneben in
  `bahn-aussehen-nacht.npz`. Klappt es einmal gar nicht: `testdaten/aussehen-aus-aufnahme-lernen.py`.
- **Verfolgung an den Schlitzen** (`schiene.py`, seit 27.12.2026): Ein Auto verdeckt das Muster der Stromschienen, Licht macht es nur heller. Deshalb
  stören Lichtkegel, Schatten und Zimmerlicht kaum. Dazu gelten die Regeln der Bahn: Autos bleiben im Schlitz, fahren vorwärts, springen nicht und
  wechseln nur an Weichen. Dort verfolgt sie beide Spuren, bis die Bilder es entscheiden. Fährt ein Auto durch eine Stelle, an der angeblich eins steht, ist
  dort leere Bahn, und sie merkt sich das neu. Unsichtbar bleiben Autos unter der Brücke und hinter dem Tannenzweig.
- **Antippen:** Bevor alle an den Start fahren, bekommt jedes Auto nacheinander kurz Gas. Was sich bewegt, trägt dann diesen Namen. Schiebt eins ein
  anderes an, tippt sie beide noch einmal an. Weiß sie beim Aufstellen von einem Auto nicht mehr, welches es ist, tippt sie es erneut an.
- **Anhalten gilt, bis jemand etwas anderes sagt:** Nach „Alle anhalten“ fährt keine KI von selbst wieder los, auch nicht, wenn die Bahn aus und
  wieder an war. An den Start fährt sie nur, solange die Kamera Bilder liefert.
- **Hängt ein Auto,** meldet sie es. Wer es anschiebt, muss nichts drücken: Steht es woanders, versucht sie es von selbst wieder.
- **Erkennen am Losfahren:** Beim Aufstellen gibt die KI Autos, deren Name nicht bewiesen ist, nacheinander Gas. Was sich dann bewegt, ist dieses
  Auto; Farben braucht sie dafür nicht. Rührt sich eins nicht, bekommt es beim nächsten Versuch mehr Gas. Das gilt nur noch,
  solange die leere Bahn nicht bekannt ist; sonst tippt sie an.
- **Namen nach dem Einschalten:** Stehen alle Teilnehmer auf der Bahn, vergleicht die Kamera sie miteinander statt mit den gemerkten Farben; die
  stammen oft von anderem Licht. Bei der ersten Überfahrt zählt die Control Unit mehr als die Farbe. Erst danach gelten neue Farben.
- **Kamera hat gezoomt oder steht etwas anders:** Sie probiert nach dem Einschalten viermal die letzte Lage, das dauert je 1 s, und sucht dann überall.
  Was dabei herauskommt, steht im Terminal. `http://localhost:8132/api/auge.png` liefert das unveränderte Bild für Testfotos.
- **Funkaussetzer:** `funk-protokoll.jsonl` hält fest, wann der Funk stockte und warum: `pause_ms` (der Pi hörte die Bahn nicht), `zeile_ms` (vom Mac
  kam nichts an), `strom` (false: der Pi meldet Unterspannung), `cu_ms` (so alt war die letzte Antwort der Control Unit). Ist alles in Ordnung,
  steht dort nur alle 10 s eine Zeile. Fährt jemand, meldet das Cockpit den Aussetzer auch und speichert eine Aufnahme.
- **Weichen** haben kurze Stellen ohne Strom, auch die Ein- und Ausfahrt der Box. Die KI fährt mit gut 1,1 m/s darüber und hält nie
  darauf oder kurz davor. Ist dahinter kein Platz, wartet sie davor. Auch nach „Anhalten“ rollt sie erst darüber.
- **Was die KI lernt,** steht je Platz in `ki-wissen.json` und gilt auch nach einem Neustart: Kraft des Autos, Rundenzeit, Grenze, Farbe.
  Steht ein anderes Auto auf dem Platz, merkt sie das nach etwa 2 Sekunden Fahrt und lernt neu. An der Farbe erkennt die Kamera die
  Autos wieder, bestätigt wird sie an der Zähllinie. Haben zwei Autos dieselbe Farbe, zählen nur Ort und Zähllinie.
- **Sicherheit:** Ohne frischen Befehl geht das Gas nach 0,25 s weg (Handy) oder 0,2 s (Leitung zum Pi). Funkt auf einem Platz ein echter
  Handregler, gehört der Platz ihm.
- Schalter: `--ohne-funk` lässt virtuelle Regler weg, `--pi benutzer@name` wählt einen anderen Funk-Pi.

## Verbindung zur Control Unit

Grundlage ist **[carreralib](https://github.com/tkem/carreralib)** 2.0.0 von Thomas Kemmer, Open Source unter MIT-Lizenz.
Die Bibliothek spricht mit der Control Unit (CU) 30352 von Carrera DIGITAL 124/132 auf zwei Wegen:

- **USB:** ein USB-Seriell-Kabel an der PC-Buchse der CU. Es erscheint unter macOS als `/dev/cu.usbserial-…` oder `/dev/cu.usbmodem…`.
  carreralib stellt 19200 Baud selbst ein.
- **AppConnect (30369) per Bluetooth LE:** Das läuft über `bleak`/CoreBluetooth. Unter macOS ist die Adresse eine UUID, keine
  MAC-Adresse. Das Terminal braucht die Bluetooth-Erlaubnis (Systemeinstellungen → Datenschutz & Sicherheit → Bluetooth).

Einen Open-Source-Rundenzähler namens „RaceLab“ für Carrera habe ich nicht gefunden. Vom selben Autor gibt es
[OpenLap](https://github.com/tkem/openlap) (Apache-2.0), eine Renn-App nur für AppConnect. Sie läuft auch im Browser:
<https://tkem.github.io/openlap/>. Sie liegt nicht hier im Repo.

## Einfacher Rundenzähler im Terminal

| Pfad | Inhalt |
|---|---|
| `carreralib/` | Submodul, festgelegt auf Commit 894f88f vom 27.08.2026. Fehlt der Inhalt: `git submodule update --init` |
| `.venv/` | Python 3.14 mit carreralib (editierbar installiert), `bleak`, `pyserial`, `numpy`, `opencv-python-headless` (nicht im Repo) |
| `runden.py` | Rundenzähler: zeigt jede Runde je Auto an und schreibt sie in `runden/runden-DATUM-UHRZEIT.csv` |
| `test_runden.py` | Test mit einer nachgebildeten CU an einem Pseudo-Terminal (ersetzt den USB-Port) |

### Benutzen

```sh
cd rundenzaehler
.venv/bin/python runden.py            # sucht erst USB, dann AppConnect
.venv/bin/python runden.py --liste    # zeigt, welche Ports und Geräte gefunden werden
.venv/bin/python runden.py /dev/cu.usbserial-1410 --start   # bestimmter Port, Startampel auslösen
```

- Gezählt wird jede Durchfahrt an Start-Ziel, also an der CU. Die erste Durchfahrt eines Autos startet seine Zeit.
- Check Lanes (Sektor 2 und 3) zählen nicht als Runde.
- Beim Start wird die Uhr der CU zurückgesetzt. Beenden mit Strg+C.
- Jede Runde steht sofort in der CSV mit diesen Spalten: Uhrzeit, Auto, Runde, Rundenzeit, Bestzeit, Zeitstempel der CU in ms.

Beispiel:

```
21:14:03  Auto 1  Runde   1     8.500 s  (beste 8.500 s)  Bestzeit
21:14:03  Auto 2  Runde   1     8.700 s  (beste 8.700 s)  Bestzeit
```

Die Rennanzeige von carreralib selbst ist eine Vollbild-Tabelle im Terminal. Sie zeigt Position, Abstand, Rundenzeit,
Bestzeit und Runden; bei angeschlossener Boxengasse auch Tank und Boxenstopps. Sie speichert nichts:

```sh
.venv/bin/python -m carreralib /dev/cu.usbserial-1410
```

Bedienung: Leertaste Start/Pause, Esc Pace Car, R Reset, S/B/F Tempo/Bremse/Tank, Q Ende.

Neu einrichten: `uv venv .venv --python 3.14 && uv pip install --python .venv/bin/python -e ./carreralib bleak pyserial numpy opencv-python-headless`.
Danach testen: `.venv/bin/python -m unittest -v test_runden`.

## Stand (20.12.2026)

- carreralib installiert, eigene Tests bestanden (3 von 3), Tests für `runden.py` bestanden (2 von 2).
- Gesucht wurde nach USB-Ports und nach AppConnect. Gefunden wurden nur die Bluetooth-Ports des Macs, also keine CU.
- An einer echten CU ist noch nichts getestet. Offen ist, welches USB-Kabel an die PC-Buchse der CU passt.

## Stand (21.12.2026)

- AppConnect per Bluetooth verbunden: Sie meldet sich als `Control_Unit`, die Adresse ist auf jedem Mac eine andere
  UUID. CU-Firmware 5326.
- `runden.py` verbindet sich damit und meldet „Bereit“. Gezählte Runden auf der echten Bahn stehen noch aus.

## Stand (25.12.2026)

- Rundenzählung an der echten Bahn geprüft: Autos von Hand über die Linie gezogen, Regler 1 mit 10 von 10 Runden, Regler 5
  gleichzeitig mit zwei Autos belegt (21 Überfahrten). Echte Runden dauern um 5 s, Bestzeit bisher 4,8 s.
- Im Fahrbetrieb geprüft: Regler 2 und 6 im Training (beste Runden 5,308 und 5,891 s), Ghostcar als Nummer 7 mit Runden um
  7,5 s, Tankanzeige.
- **Tempotest: Das Ghostcar reagiert während der Fahrt nicht auf das Tempo.** Stufen 7/9/11/13/15 ergaben 7,07/6,86/6,90/7,03/7,30 s,
  ohne Tempobefehl fuhr es davor 7,10–7,55 s. Die Control Unit (Firmware 5326) hat die Befehle bestätigt. Sein Tempo lässt sich
  also nur durch neues Programmieren ändern.
- Abends mit drei Fahrern gefahren (Regler 1, 2 und 5): Training, Arcade über 15 Runden, Qualifying und ein Rennstart. Autos kurz
  hintereinander werden einzeln gezählt, der kleinste Abstand war 12 ms.
- **Offen an der echten Bahn:** ob die Control Unit Tempo und Tank
  der Autos während der Fahrt annimmt. Das klärt der Knopf „Testen“ unter Arcade → Ereignisse.
- Neu: Handy als Regler, KI-Gegner und Neigen. Geprüft mit der Demo-Bahn und im Trockenlauf auf dem Funk-Pi (alle sechs Plätze höchstens
  43 µs neben dem Zeitfenster). **Offen an der echten Bahn:** Programmieren über das Handy, Neigen auf iPhone und Android.
- KI an der echten Bahn: 37 Runden auf Platz 3, meist 6,0 bis 6,5 s bei Gasstufe 3, zum Teil per Kamera beobachtet. Danach war der Tank
  leer. Danach mit feineren
  Gasstufen nachgefahren: Ziel 13 s ergab 13,1 und 13,5 s, Ziel 9 s ergab 8,7 bis 8,9 s.
- Kamera an der echten Bahn geprüft (iPhone, 30 Bilder je Sekunde, ein Auto): in jedem Bild gefunden, Ort an der Zähllinie auf 0,3 % der Runde genau.
  Vom Befehl bis zur sichtbaren Reaktion vergehen etwa 0,23 s. Offen: mehrere Autos zugleich und die KI im Cockpit mit eingeschalteter Kamera.
- Fahren nach Plan an der echten Bahn (rotes Auto Nr. 8): Ziel 6 s ergab 5,77 bis 6,10 s ohne Abflug. Mit zwei KI-Autos zugleich fuhren
  beide mehrere Runden (9,2 und 10,3 s).
- Zwei KI-Autos zugleich, zweiter Abend-Versuch: 45 s ohne Abflug und ohne Verwechslung, Platz 2 bis 6,9 s, Platz 5 um 10 s, einmal Seite an
  Seite überholt. Allein kam Platz 2 von 7,7 auf 5,97 s (Ziel 6). Boxenstopp beider Autos klappte: gut 0,4 s Halt, Tank von 12 und 13 auf 15.
  Rot und Weiß starteten auch Stoßstange an Stoßstange, wurden sofort erkannt und überholten sich.
  Die Control Unit meldet „in der Box“ noch mehrere Runden nach der Ausfahrt. Danach im Cockpit selbst, zweimal gut 50 s ohne Hänger: Rot
  bis 5,74 s, Weiß bis 7,31 s, Tanken von 3 auf 14 mit sauberer Ausfahrt. **Offen an der echten Bahn:** Warten vor einer besetzten Weiche.
