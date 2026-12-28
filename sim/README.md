# KI-Fahrer · Simulation

Simulierte Carrera-Bahn in 3D (three.js). Ein virtuelles Smartphone auf einem Stativ oder Galgen liefert das Kamerabild
(480p, 720p oder 1080p, einstellbar direkt am Kamerabild). Die KI bekommt **nur diese Pixel**, keine Wahrheitsdaten aus der Simulation.

- **Strecken:** acht zur Auswahl.
  - Der „Kurs mit Schikane“ ist flach.
  - Der „Plan 2,60 × 1,50 m“ ist aus Carrera-Teilen nach dem Streckenplan nachgebaut und hat eine Brücke mit 8 cm Höhe.
  - „Drei Etagen mit Wendel und Tunnel“ (Tisch 2,90 × 2,60 m, 14,9 m Fahrstrecke): Eine Wendel aus fünf Halbkreisen (Radius 2) steigt vom Boden auf 8 und 16 cm, oben läuft eine lange Gerade über alles hinweg, danach geht es in einer Kehre wieder hinunter. 71 % der Fahrbahn liegen über oder unter einem anderen Teil. Von der Kamera vorn aus sind 40 % der Spurlänge unsichtbar, der längste Tunnel (beide Spuren verdeckt) ist 5,9 m lang. Eine der zwei Weichen liegt ganz im Tunnel. Bodenfreiheit mindestens 7,4 cm, Steigung bis 10,6 %.
  - „Doppelacht mit Steilkurve und zwei Brücken“ (Tisch 4,10 × 1,90 m, 10,4 m Fahrstrecke): drei Schleifen in einer Reihe, die Diagonalen kreuzen sich zweimal. Links liegt Start-Ziel auf dem Boden. In der Kehre danach steigt die Bahn auf 8 cm, läuft über zwei Überführungen und rechts durch die Steilkurve: Radius 1, 180° aus sechs 30°-Teilen wie das Carrera-Set 20574 („Steilkurve 1/30°“), um 20° überhöht. Danach geht es hinunter und unter beiden Brücken zurück; die zweite Weiche liegt auf der unteren Diagonale. In der Steilkurve wirkt quer zur Fahrbahn nur v²/r·cos 20° − g·sin 20°, und das Auto wird stärker angedrückt; die KI fährt dort gut 20 % schneller als in einer flachen Kurve mit Radius 1 (KI 1: 2,0 statt 1,65 m/s). Die Fahrbahn ist um die Innenkante geneigt, die Außenkante liegt 17 cm hoch; Autos, Kamerabild, Kalibrierung, Rückrechnung vom Bild auf die Bahn und Sichtbarkeitskarte rechnen mit der Neigung.
  - „NASCAR-Tri-Oval mit zwei Steilkurven“ (Tisch 3,40 × 1,70 m, 7,26 m Fahrstrecke): ein Oval wie bei NASCAR. Beide Kurven sind Steilkurven mit Radius 2 aus je einem Set „Steilkurve 2/30°“ (Carrera 20575: sechs 30°-Teile für 180°), um 20° überhöht (geschätzt). Auf der Start-Ziel-Seite sitzt eine flache Spitze nach außen aus drei Radius-2-Kurven (−30°, +60°, −30°), 13 cm tief. Die braucht es nicht nur für die Optik: Ein reines Oval sieht um 180° gedreht genauso aus, und die Kalibrierung ohne Marken fand die Kamera dann auf der falschen Seite (im Browser 563 px daneben bei 0,8 px Restfehler). Alles liegt auf dem Boden, Start-Ziel auf der Seite der Kamera; je eine Weiche auf der Start-Ziel- und auf der Gegengeraden. Das Feld fährt dicht beieinander mit Vollgas bis in die Kurven: der Test für viele Autos neben- und hintereinander.
  - „Plan 2,20 × 1,80 m mit Steilkurve und Brücke“ (9,31 m Fahrstrecke), nach einem Streckenplan: eine Acht. Start-Ziel unten (3 Geraden + ¼, nach links gefahren), links die Gerade mit der Doppelweiche (X) hinauf, links oben eine Kehre, dann die Diagonale nach rechts oben unter der Brücke durch. Rechts oben die Steilkurve: Radius 1 über 270° (neun 30°-Teile, also anderthalb Sets 20574), um 20° überhöht (geschätzt); in ihr steigt die Bahn auf 8 cm. Die andere Diagonale ist die Brücke, links fällt die Bahn in einer Schleife (210°) wieder auf den Boden, über eine S-Kurve aus zwei Radius-2-Kurven und rechts eine Kehre geht es zurück auf Start-Ziel. Aus dem Plan vermessen (850 Pixel je Meter); die zwei Ausgleichsgeraden ergeben sich zu 0,338 m und 0,804 m, im Plan 1 und 2⅓ Geraden (0,345 und 0,805 m).
  - „Plan 2,20 × 1,40 m mit zwei Ebenen übereinander“ (8,37 m Fahrstrecke), nach einem Streckenplan: eine Wendel mit zwei Runden. Von Start-Ziel (3⅓ Geraden, nach links gefahren) geht es links hinauf und oben auf der unteren Ebene nach rechts („Unten“), rechts herum und durch das innere Oval (Radius 1, 2 Geraden). Dort steigt die Bahn auf 8 cm und läuft „Oben“ genau über der ersten Runde zurück, rechts fällt sie wieder zu Start-Ziel. Ein Viertel der Strecke liegt so unter der oberen Ebene. Im Plan gibt es keine Weiche.
  - „Aktuelle Bahn 2,20 × 1,80 m mit zwei Doppelweichen und Brücke“ (8,85 m Fahrstrecke). Sie ist Teil für Teil aus dem Softy-Plan
    [`strecken/softyroyal/aktuelle_bahn_20261220.sbp`](../strecken/softyroyal/aktuelle_bahn_20261220.sbp) übernommen,
    umgerechnet mit `sbp_sim.py`. Radien und Längen sind die der Carrera-Teile, nicht aus einem Bild vermessen. Beim Öffnen ist diese Strecke ausgewählt.
    - Form: eine Acht. Start-Ziel liegt unten mit Boxengasse und Control Unit, gefahren wird nach links. Links geht es über
      Doppelweiche 1 hinauf, in der Kehre links oben steigt die Bahn auf 8 cm.
    - Brücke: Die Diagonale mit Doppelweiche 2 führt über die S-Kurve aus K2 und K3. Doppelweiche 2 liegt flach auf der Brücke.
    - Rückweg: In der 270°-Schleife rechts oben fällt die Bahn wieder auf den Boden. Über die Kehre in der Mitte, zwei K4 und die
      Kehre rechts unten geht es zurück.
    - Steigung bis 12,6 %.
    - Im Plan sind zwei Stöße offen, 4,1 mm (K3 → 1/4-Gerade) und 4,4 mm (1/4-Gerade → Boxeneinfahrt). Damit die Runde schließt,
      ist Start-Ziel hier 7 mm kürzer und die linke Gerade 2 mm länger.
    - Boxengasse 30356 wie im Plan: neben Spur 1 der unteren Geraden, 1,03 m lang (Einfahrt, Boxenspur mit Control Unit,
      Ausfahrt je ein Drittel). Siehe „Boxengasse und Tankmodus“.
- **Autos:** bunt wie echte Carrera-Autos, zehn Lackierungen vereinfacht nach Modellen aus dem DIGITAL-132-Programm (siehe unten).
- **Anzahl:** 0–5 KI-Autos und 0–5 Gegner. Gegner fahren mit festem Gas und drücken vor jeder Weiche zufällig die Weichentaste; die Wahrscheinlichkeit ist einstellbar.
- **Bildrate:** 1–60 ausgewertete Bilder pro Sekunde. Die Regelung läuft davon unabhängig mit 60 Hz und rechnet zwischen den Bildern mit dem Fahrzeugmodell weiter.
- **Kamera:** sieben Positionen: Stativ vorn (normal, flach, steil), an der Schmalseite, an der Ecke, hinten versetzt, Galgen über der Bahn. Jede wird ohne Marken an der Strecke kalibriert.
- **Rennleitung:** erkennt im Kamerabild Abflüge und Unfälle, stoppt das Rennen über die Control Unit, wartet auf das Wiedereinsetzen und startet mit der Startampel neu. Bei Unfällen bekommt der Schuldige einen Strafpunkt. Gegner 1 kann man selbst per Tastatur fahren. Siehe „Rennleitung“.
- **Fahrverhalten:** je Auto einstellbar (Karosserie, Masse, Schwerpunkthöhe, Spurweite, Radstand, Gewichtsverteilung, Reifen, Magnet, Blei, Kiel-Anschlag, Kielhalt, Höchsttempo). Das Heck bricht aus, prallt am Kiel-Anschlag zurück oder hebelt den Kiel heraus; hohe Autos ohne Magnet kippen. Siehe „Fahrzeugmodell“.

**Starten**

```sh
cd sim && python3 -m http.server 8931
```

Dann im Browser `http://127.0.0.1:8931/` öffnen. three.js wird aus dem Internet (cdnjs) geladen.

## Die Kette Bild für Bild

| Schritt | Umsetzung | Datei |
|---|---|---|
| 1. Kamera | Bild der Stativkamera rendern und auslesen, Bildrauschen dazu. Bei weniger als 60 Bildern/s gilt: Die Auswertung dauert die ganze Bildperiode (langsame Hardware). | `szene.js` `capture()`, `kern.js` `frame()` |
| 2. Erkennung | Vordergrund: Unterschied zum leeren Bahnbild, nur im Bahnband aus der Kalibrierung (Fahrbahn bis Dachhöhe). Schatten (gleiche Farbe, nur dunkler) auf hellem Grund werden abgezogen. Flecken mit ±2 px Nachbarschaft. Hängen zwei vorhergesagte Autos in einem Fleck, wird er geteilt: nebeneinander an der Bahnmitte, hintereinander quer zur Fahrtrichtung. Ohne Vorhersage (Start) wird ein Fleck mit doppelter Autogröße mitten auf der Bahn an der Bahnmitte geteilt. Je Fleck: Farbhistogramm (12 Klassen: schwarz, drei Grautöne, acht Farbtöne) für hinten, Mitte, vorn und gesamt. | `buildRoi()`, `detectCars()`, `describe()` |
| 2b. Zuordnung | Welches Auto ist welcher Fleck? Ungarische Methode über Kosten aus Vorhersage (Abstand zur vorhergesagten Lage, Spur, Unsicherheit) und Aussehen (Abstand zum angelernten Histogramm dieser Lackierung an diesem Streckenabschnitt und in dieser Spur). Passt ein Fleck nicht zur Vorhersage, aber eindeutig zu genau einer Lackierung, setzt das die Spur dieses Autos neu (Wiedererkennung). Angelernt wird vor dem Rennen: jedes Auto einmal an 12 Abschnitten in beiden Spuren. | `assign()`, `appCost()`, `hungarian()` |
| 3. Lokalisierung | Kalibrierung ohne Marken: Beim Start wird die Kameralage (Position, Blickrichtung, Rollwinkel, Bildwinkel) gesucht, bei der die hellen Ränder und Linien des bekannten Streckenmodells auf den hellen Kanten im Bild liegen. Neigung und Rollwinkel liefert der Lagesensor des Telefons, den Bildwinkel die Kameradaten (simuliert mit 0,6° bzw. 1,5 % Fehler); sie dienen als Startwert und weiche Vorgabe. Ablauf: Bildpyramide (halbe Größe, hellster Pixel je Block, bis unter 400 px Breite), Rastersuche ringsum in 15°-Schritten, feines Raster um die besten Kandidaten, Nelder-Mead auf einem Kantenabstandsbild (erst nur Zielpunkt, Maßstab und Richtung, dann alle sieben Größen), Gauss-Newton auf die nächsten Kantenpixel für jeden Kandidaten, zum Schluss Nelder-Mead im vollen Bild. Dauer im Browser 1–3 s. Danach wird für jede Stelle der Strecke berechnet, ob die Kamera ein Auto dort sieht (Sichtbarkeitskarte: 5 Punkte des Autos, Sichtstrahl gegen höher liegende Fahrbahnplatten). Der Schwerpunkt einer Auto-Silhouette liegt je nach Blickwinkel nicht über der Fahrzeugmitte; der Versatz wird aus dem Umriss eines 1:32-Autos (Kasten plus Kabine) für jede Stelle vorab berechnet und abgezogen. Zum Fleckschwerpunkt wird der Sichtstrahl berechnet und mit der Strecke in Fahrzeughöhe geschnitten. An der Brücke gibt es zwei Kandidaten (oben und unten). | `calibrateFromTrack()`, `sensorHint()`, `buildVis()`, `buildBias()`, `rayFrom()`, `localize()` |
| 4. Verfolgung | Ein Filter je Auto. KI-Autos werden mit Fahrzeugmodell und gesendetem Gas vorhergesagt, Gegner mit konstantem Tempo. Die Vorhersage wählt zwischen den Kandidaten. Nach langer Verdeckung wird eine weit von der Vorhersage entfernte Lage (meist dieselbe Bildstelle auf der anderen Ebene) erst übernommen, wenn sie mehrere Bilder in Folge bleibt; liegt ein Kandidat passend zur Vorhersage vor, gilt er, auch wenn die Sichtbarkeitskarte die Stelle am Rand einer Verdeckung für unsichtbar hält. Die Spur wechselt nur an Weichen, sonst erst nach mehreren übereinstimmenden Bildern. Plötzlich zu kleine Flecken (teilweise verdeckt) werden verworfen. Verdeckte Autos werden weiter vorhergesagt, mit wachsender Unsicherheit (KI-Autos 2 cm + 8 cm/s, Gegner 3 cm + 20 cm/s); die KI hält um diese Unsicherheit mehr Abstand. In bekannten Tunneln (Sichtbarkeitskarte) bleibt eine Spur bis 10 s gültig, sonst 3 s. Eigene Autos rechnet die KI mit ihrem Fahrzeugmodell und dem gesendeten Gas weiter. Gegner fahren mit ihrem Durchschnittstempo der letzten Sekunde und stauen sich hinter dem Auto vor ihnen in derselben Spur. Fährt ein Gegner unbeobachtet über eine Weiche, ist seine Spur unklar: Er zählt als Hindernis in beiden Spuren, und beim Auftauchen wird die Spur sofort übernommen. Kandidaten auf Etagen, die die Kamera an dieser Stelle gar nicht sehen kann, werden verworfen. Angezeigt als Geisterauto in 3D, gestrichelte Box im Kamerabild und Strich auf der Karte; unsichtbare Abschnitte sind auf der Karte gestrichelt. | `perceive()`, `predictCar()`, `predictAll()` |
| 5. Entscheidung | Für jedes KI-Auto im 60-Hz-Takt:<br>• Sollprofil je Spur (Haftgrenze × Risiko)<br>• Vorhersage bis zum Wirkzeitpunkt des Befehls<br>• höchste Gasstufe unter dem Profil<br>• Abstand zum Vordermann (auch bei gedrückter Weichentaste, solange er vor der Stelle ist, an der die Spuren auseinander sind, und das Auto ihm bis dahin zu nahe käme)<br>• Überholen an der nächsten passenden Weiche, wenn die Nachbarspur frei ist; Abbruch, wenn die Lücke verschwindet. Frei heißt: neben dem Weichenanfang niemand, und ein Auto vorn auf der Zielspur so weit hinter dem Weichenende, dass man noch auf sein Tempo herunterbremsen kann. Eigene KI-Autos, die an derselben Weiche wechseln, zählen schon zur Zielspur<br>• Boxenstopp im Tankmodus (siehe unten)<br>• Sollprofil aus den Grenzen des eigenen Autos (Rutschen, Kippen, Kiel)<br>• im bekannten Tunnel: nach Modell weiter, mit höchstens 80 % Risiko<br>• sonst verdeckt: zunächst Vorhersage (0,4 s, bei unter 6 Bildern/s länger), danach bis 3 s langsam mit Gasstufe 4 | `think()`, `profFor()` |
| 6. Steuersignal | BLE-Paket `[Folgenummer, Anzahl, je Auto: Regler-ID, Gas + Bit 7 Weichentaste]` | `control()` |
| 7. Übertragung | BLE-Verbindungsraster, Adapter sendet im 16-ms-Funkrahmen, Failsafe nach 100 ms ohne Befehl | `stepAdapter()` |
| 8. Rennleitung | Abflug erkennen: Ein Auto fehlt in mindestens 3 Bildern und 0,12 s, obwohl seine vorhergesagte Lage samt Unsicherheit laut Sichtbarkeitskarte zu sehen ist, kein anderes Auto direkt daneben gesehen wird und dort kein freier Fleck liegt. Dann Fahrstrom aus über die Control Unit, warten bis das Auto ruhig in der Spur steht und nichts Fremdes im Bild ist, Startampel, weiter. Unfall beurteilen: Schuld hat, wer in der Weiche zur anderen Spur zog oder schneller auffuhr. | `watch()`, `judge()`, `referee()`, `stepCU()` |

## Fahrzeugmodell

Das Auto hängt vorn mit dem Leitkiel (5,5 cm vor der Mitte) im Schlitz und dreht sich um ihn. Hinten hält es nur die Haftung der Reifen: μ × (Achslast hinten + 80 % der Magnetkraft). Gas kostet Seitenhaftung (Kammscher Kreis), deshalb bricht das Heck beim Herausbeschleunigen früher aus.

- **Haften:** Der Schwimmwinkel folgt der Kurve mit Verzögerung wie ein Anhänger.
- **Rutschen:** Reicht die Haftung nicht, dreht das Heck mit Gleitreibung nach außen, das Auto verliert Tempo.
- **Kiel-Anschlag:** Der Kiel lässt nur einen begrenzten Winkel zu (Standard 35°). Trifft das Heck dort mit hoher Drehgeschwindigkeit auf, hebt es den Kiel aus dem Schlitz (Abflug „Anschlag“). Sonst prallt es zurück (Drehung × −0,35, Tempo × 0,94) und fängt sich wieder.
- **Kiel ausgehebelt:** Übersteigt die Seitenkraft vorn den Kielhalt (Seitenkraft je Newton Achslast), fliegt das Auto ab („Kiel“).
- **Kippen:** Querbeschleunigung × Schwerpunkthöhe größer als halbe Spurweite × (Gewicht + Magnet): Das Auto kippt („gekippt“).
- **Masse:** Schwerere Autos beschleunigen träger.

Startwerte (Schätzungen, nicht gemessen):

| Karosserie | Masse | Schwerpunkt | Spurweite | Kiel bis Hinterachse | Lackierungen |
|---|---|---|---|---|---|
| Gruppe 5, breit und flach | 88 g | 13 mm | 60 mm | 90 mm | Lancia 14, 31, 54 |
| GT3, flach | 92 g | 14 mm | 58 mm | 95 mm | Ferrari, Porsche, Mustang 64 |
| NASCAR, hoch und lang | 106 g | 18 mm | 60 mm | 102 mm | Camaro 48 |
| Muscle-Car, hoch | 98 g | 16 mm | 59 mm | 97 mm | Mustang Crow |

Serienzustand für alle: 55 % Gewicht hinten, Serienreifen μ 0,6 (Silikon 0,9, abgefahren 0,45), Magnet 45 g Anpresskraft, kein Blei, Kiel-Anschlag 35°, Kielhalt 2,5, Höchsttempo 3,4 m/s. Damit bricht das Heck eines GT3 ab 10,1 m/s² aus (in der 30-cm-Kurve ab 1,7 m/s); mit 20 g Blei statt Magnet schon ab 5,9 m/s².

Standard ist aber nicht der Serienzustand, sondern eine feste Streuung je Auto, wie bei Autos aus der Kiste (`SPREAD` in `kern.js`, geschätzt):

| Auto | Masse | Schwerpunkt | hinten | Reifen μ | Magnet | Blei | Kielhalt | Anschlag | Höchsttempo | Heck bricht aus ab |
|---|---|---|---|---|---|---|---|---|---|---|
| Lancia 14 (KI 1) | 86 g | 12,5 mm | 55 % | 0,61 | 48 g | – | 2,6 | 36° | 3,45 m/s | 10,8 m/s² |
| Ferrari 1 (KI 2) | 95 g | 13,5 mm | 57 % | 0,64 | 40 g | – | 2,4 | 33° | 3,55 m/s | 10,0 m/s² |
| Camaro 48 (KI 3) | 110 g | 19 mm | 53 % | 0,58 | 25 g | – | 2,5 | 40° | 3,25 m/s | 7,6 m/s² |
| Mustang 64 blau (KI 4) | 92 g | 14 mm | 56 % | 0,53 abgefahren | 50 g | 6 g | 2,6 | 35° | 3,40 m/s | 9,0 m/s² |
| Lancia 54 (KI 5) | 87 g | 13 mm | 57 % | 0,66 | 58 g | – | 2,8 | 37° | 3,50 m/s | 12,5 m/s² |
| Lancia 31 (Gegner 1) | 90 g | 13,5 mm | 53 % | 0,50 abgefahren | 35 g | – | 2,3 | 35° | 3,30 m/s | 7,8 m/s² |
| Porsche 14 (Gegner 2) | 90 g | 14,5 mm | 58 % | 0,48 abgefahren | 55 g | – | 2,2 | 38° | 3,35 m/s | 8,7 m/s² |
| Porsche 25 (Gegner 3) | 94 g | 14 mm | 55 % | 0,68 | 30 g | – | 2,7 | 32° | 3,40 m/s | 9,8 m/s² |
| Mustang Crow (Gegner 4) | 101 g | 17 mm | 56 % | 0,62 | 65 g | – | 2,9 | 34° | 3,30 m/s | 11,7 m/s² |
| Mustang 64 bunt (Gegner 5) | 89 g | 14 mm | 54 % | 0,63 | 70 g | – | 2,3 | 36° | 3,60 m/s | 13,4 m/s² |

Die Seite hat Schnellwahlen: Standard (gestreut), Serie (je Karosserie gleich), Gemischtes Feld, Blei statt Magnet, Silikonreifen, Abgefahrene Reifen. Die letzten vier setzen auf der Streuung auf. Die KI kennt die Werte ihrer eigenen Autos (an der echten Bahn: einmal einmessen) und rechnet ihr Sollprofil daraus; für Gegner nimmt sie Serienwerte an.

## Rennleitung: Abflüge, Unfälle, Strafpunkte, Startampel

**Ablauf**
1. **Erkennen** (`watch()`, bei jedem ausgewerteten Bild). Für jedes Auto prüft die Rennleitung, ob es da ist, wo die Verfolgung es vermutet. Ein Abflug liegt vor, wenn alles das gilt:
   - Das Auto fehlt in mindestens 3 Bildern hintereinander und mindestens 0,12 s.
   - Der ganze Bereich, in dem es laut Vorhersage und Unsicherheit sein kann, ist laut Sichtbarkeitskarte zu sehen.
   - Kein anderes Auto wurde in diesem Bild direkt davor, dahinter oder daneben gesehen (es könnte verdecken oder mit ihm zu einem Fleck verschmelzen). Hält das länger als 0,6 s an, zählt es trotzdem: Ein KI-Auto fährt sonst hinter der Vorhersage des Abgeflogenen her und verdeckt den Abflug.
   - An der Stelle liegt kein Fleck, den die Zuordnung keinem Auto gegeben hat (das Auto ist da, nur nicht zugeordnet).
   - Die Spur ist nicht gerade erst neu angesetzt (nach langer Verdeckung erst nach 3 passenden Bildern).
   - War das Auto eben noch teilweise verdeckt (fährt unter etwas hinein), müssen beide Spuren und ein längeres Stück voraus sichtbar sein. Beim Hineinfahren springt die gemessene Spur manchmal auf die falsche Seite.
   - Ohne Spur gilt ein Auto nach 12 s ohne Bild als abgeflogen (Rückfallregel für Tunnel).
   - **Liegt das Auto direkt neben der Bahn**, bleibt es im Bahnband sichtbar und wird weiter verfolgt. Dann gilt: Ein KI-Auto oder Gegner, das im laufenden Rennen 0,5 s auf der Stelle steht, ist abgeflogen (sie fahren mit Strom immer). Der Spieler darf anhalten; bei ihm zählt das nur, wenn er dabei schief neben seiner Spur steht.
   - Beim Stopp werden auch alle Autos gemeldet, die da schon standen oder direkt neben einem abgeflogenen Auto stark abgebremst haben (der Unfallgegner), außer KI-Autos, die selbst gebremst haben (z. B. hinter einem liegenden Auto; die KI kennt ihr Gas). Nach dem Stopp stehen alle, dann ist das nicht mehr zu unterscheiden.
   - Eigener Spurwechsel: Die KI weiß, dass sie die Weichentaste gedrückt hat. In der Weiche bestimmt die Messung die Spur; hat sie den Wechsel bis zum Ende der Weiche nicht gesehen (verdeckt oder mit einem anderen Auto zu einem Fleck verschmolzen), gilt dort die Zielspur.
2. **Beurteilen** (`judge()`, 0,5 s nach dem ersten Alarm, damit ein zweites abfliegendes Auto dazukommt). Aus der Spur der letzten halben Sekunde:
   - **Weiche:** Beide Autos sind weg, standen direkt nebeneinander, mindestens eines war in einer Weiche. Schuld hat, wessen gemessene Querlage deutlich zur anderen Spur gewandert ist (Mittel der letzten 3 Bilder gegen das Mittel davor; eine einzelne Messung streut je nach Entfernung um mehrere Zentimeter). Ist das nicht eindeutig: „Schuld unklar“, kein Strafpunkt.
   - **Auffahren:** Ein Auto ist weg, ein anderes war in den letzten 0,7 s direkt dahinter in derselben Spur und mindestens 0,5 m/s schneller. Der Auffahrende bekommt den Strafpunkt. Das ganze Fenster zählt, weil beide Autos kurz vor dem Stoß im Bild zu einem Fleck verschmelzen und die Verfolgung dann eine Weile am falschen Auto hängt. Der Vordermann muss selbst vermisst werden (beim Auffahren fliegt er immer ab). Liegen die Autos auf verschiedenen Spuren, müssen ihre Querlagen mindestens 3 Bilder in Folge beieinander liegen; eine einzelne Messung streut um einige Zentimeter.
   - Ein KI-Auto kann nur Schuld an einem Weichenunfall haben, wenn die KI an dieser Weiche die Taste gedrückt hat. Sonst wandert seine Querlage, weil es ausrutscht.
   - Standen zwei vermisste Autos nebeneinander in der Weiche, ist es ein Weichenunfall, auch wenn ein drittes Auto dahinter schneller war: Der Getroffene bremst schon, daher wirkt der Hintermann schneller.
   - Sonst: einfacher Abflug, kein Strafpunkt.
3. **Stoppen** (`referee()`, im Regeltakt). Befehl „Stopp“ an die Control Unit (50 ms über Bluetooth), Fahrstrom aus, alle Autos rollen aus. Die Verfolgung weiß das: Stehende Autos veralten nicht (auch im Tunnel), Gegner fahren nach dem Start mit ihrem üblichen Renntempo weiter. Die Spur des Abgeflogenen wird verworfen; nach dem Einsetzen wird es am Aussehen neu gefunden.
4. **Weiter.** Ein Auto, das gleich nach dem Alarm (0,6 s) wieder gefunden wird, ist das liegende Wrack; so schnell ist kein Streckenposten. Es zählt erst als eingesetzt, wenn dieser Fleck verschwunden ist (aufgehoben) und das Auto woanders steht. Wenn jedes abgeflogene Auto 0,6 s ruhig in der Spur gesehen wurde und seit 0,5 s kein fremder Fleck in Autogröße im Bild ist (Hand, liegendes Auto), sendet die Rennleitung „Start“. Die Control Unit lässt die Ampel laufen: alle 1 s ein rotes Licht, nach dem fünften 0,2–0,8 s Pause, dann gehen alle aus und der Strom ist wieder da. Menschen am Regler reagieren nach 0,2–0,4 s. Die Standzeit zählt nicht zur Rundenzeit. Wird ein Auto 15 s nicht gefunden (z. B. im Tunnel eingesetzt), geht es ohne Bestätigung weiter; der Knopf „Auto ist eingesetzt: weiter“ tut das sofort. Wird ein gemeldetes Auto während des Stopps länger als 0,5 s nicht gesehen, wird es neu am Aussehen gesucht; ebenso ein nicht gemeldetes, dessen Spur an der Unfallstelle eines gemeldeten hängt (es lag verdeckt daneben und wurde mit eingesetzt). Sonst hängt seine Spur an einer leeren Stelle, und das eingesetzte Auto gilt als fremder Fleck.

**In der Simulation**
- **Streckenposten:** Er setzt das Auto nach einer einstellbaren Zeit (Standard 3 s ± 20 %) an der Abflugstelle ein. Ist die von der Kamera aus nicht gut zu sehen oder steht dort ein Auto (auch auf der Nachbarspur), geht er zurück bis zur nächsten freien, sichtbaren Stelle. Ohne Rennleitung setzt er nach 1,8 s ein, während das Rennen weiterläuft.
- **Unfälle** (abschaltbar):
  - Zieht ein Auto in der Weiche seitlich in ein Auto auf der Zielspur, fliegen beide ab.
  - Fährt eines mit mehr als 0,9 m/s Differenz auf, fliegt der Vordermann ab; ab 1,44 m/s auch der Auffahrende.
  - Leichtes Auffahren schiebt wie bisher nur.
- **Spieler:** Gegner 1 kann man selbst fahren. Gas mit ↑, W oder Leertaste halten (Stufe einstellbar), Weichentaste mit ↓ oder S, auf dem Touchscreen mit dem Knopf „Gas halten“.

**Gemessen**

| Test | Ergebnis |
|---|---|
| Normale Rennen, Kern (plan 5 + 5, turm 5 + 5, kurs 3 + 3 mit 10 Bildern/s, turm 2 + 2 von hinten und von der Seite, turm 3 + 3 mit 10 Bildern/s, Doppelacht 3 + 3 vorn, 2 + 2 von der Seite und flach, NASCAR 5 + 5 und 3 + 3 von der Ecke mit 10 Bildern/s, Plan 2,20 × 1,80 5 + 5 und 2 + 2 von der Seite, Plan 2,20 × 1,40 5 + 5 und 3 + 3 von der Ecke mit 10 Bildern/s, aktuelle Bahn 5 + 5 und 2 + 2 von der Seite) | 0 Fehlalarme |
| Erzwungene Abflüge, Kern (kurs, turm, plan, Doppelacht, NASCAR, beide Pläne, aktuelle Bahn, Risiko 120–160 %) | 89 Abflüge, 78 einzeln erkannt, spätestens nach 0,53 s, 11 lagen im schon gestoppten Rennen (dazu zählen auch Autos, die erst nach dem Stopp beim Ausrollen abfliegen; ihre Meldung ist kein Fehlalarm, ihre Verzögerung keine Reaktionszeit); 0 Strafpunkte ohne Unfall (zwei Autos, die gleichzeitig an derselben Stelle selbst abfliegen, bekamen vorher einmal „Weiche“ und einmal „Auffahren“); 52 Stopps, 45 per Ampel wieder gestartet, die übrigen 7 begannen in den letzten 10 s des Tests |
| Gestellte Unfälle, Kern mit Lochkamera (Weiche auf kurs, plan, Doppelacht, NASCAR, Plan 2,20 × 1,80 und der aktuellen Bahn (dort auf der Brücke), Auffahren auf kurs, plan, turm, Doppelacht, NASCAR, beiden Plänen und der aktuellen Bahn) | 16 von 16 dem richtigen Auto angelastet, kein Strafpunkt ohne Unfall |
| Unfall in der verdeckten Weiche (turm) | nicht gesehen, kein Strafpunkt |
| Boxengasse und Tankmodus, Kern (aktuelle Bahn, Tanks gestaffelt fast leer: 5 + 5 ohne Unfälle 100 s, 2 + 2 von der Seite und 3 + 3 von der Ecke je 80 s, 5 + 5 mit Unfällen 100 s) | Jedes KI-Auto tankt (1–2 Stopps), keines fährt leer (KI-Tank mindestens 1,0 von 15), 0 eigene Abflüge, 0 Unfälle mit KI-Schuld (die 6 KI-Abflüge mit Unfällen gehen auf Gegner, die in der Weiche hineinziehen), 0 Fehlalarme; Unfall an der Boxenausfahrt: Strafpunkt für den Einfädelnden; KI in der Box wartet bei 4 von 4 Abständen und fädelt ohne Unfall ein |
| Boxengasse im Pixelbild (`test_bild.js`, 3 + 3, 50 s) | alle 6 Autos an der Box, 0 Abflüge, 0 Fehlalarme, 1 Verwechslung in 8 511 Zuordnungen |
| Boxengasse im Browser (2 + 2, 720p, 30 Bilder/s, Tanks fast leer, 39 s, ein Startwert) | Kalibrierung 0,76 px RMS mit der breiteren Fahrbahn; alle vier Autos an der Box, 0 Fehlalarme, 6 Verwechslungen in 4 529 Zuordnungen. Vorher gesehen und behoben: zwei Autos hintereinander an der Tankstelle verschmolzen zu einem Fleck, der verdeckte Gegner wurde mit Tempo weiter vorhergesagt und als abgeflogen gemeldet |
| Pixelbild (`test_bild.js`, 480p; abgeflogene Autos liegen sichtbar neben der Bahn; alle acht Strecken je 3 + 3 normal und 2 + 2 bzw. 2 + 3 mit 150–160 %) | 0 Fehlalarme; 50 von 65 Abflügen erkannt (9 lagen im schon gestoppten Rennen), spätestens nach 2,9 s (aktuelle Bahn, sonst 1,3 s); aktuelle Bahn 7 von 9 (1 im gestoppten Rennen), NASCAR 9 von 9, Plan 2,20 × 1,80 7 von 10 (3 im gestoppten Rennen), Plan 2,20 × 1,40 6 von 10 (3 im gestoppten Rennen; Doppelabflüge auf der oberen Ebene, siehe Grenzen). Nicht erkannt: meist der zweite Wagen einer Kollision, der erst nach dem Stopp liegen bleibt |
| Gestellte Unfälle im Pixelbild | Auffahren 4 von 6 richtig angelastet (turm und Doppelacht: nur „Abflug“, kein Strafpunkt; das Ergebnis kippt hier mit kleinen Änderungen); Weiche 3-mal „Schuld unklar“; 0 falsche Strafpunkte |
| Im Browser (3D-Bild, 480p, 30 Bilder/s, je 60 s): Kurs 2 + 3 mit 150 %, Plan 2 + 4 Kamera am Rand, Drei Etagen 3 + 3 Kamera an der Ecke (30 s) | 0 Fehlalarme; Kurs 6 von 6 Abflügen erkannt (einer lag im schon gestoppten Rennen), im Mittel nach 1,0 s, höchstens 2,6 s; Drei Etagen: Weichenunfall, ein Auto erkannt, das zweite nicht |
| Gestellte Unfälle im Browser (Kurs) | Auffahren: Strafpunkt für den Auffahrenden; Weiche: Strafpunkt für den Spurwechsler |
| Beide Pläne im Browser (30 Bilder/s, 720p, nur kurz geprüft: 3 + 3 vorn, 8 s, in der richtigen Fahrtrichtung) | Plan 2,20 × 1,80: Kalibrierung 1,0 px (max 1,7) gegen die wahre Kamera, 3 Verwechslungen in 1 071 Zuordnungen, 0 Fehlalarme, 2 Abflüge. Plan 2,20 × 1,40: 1,1 px (max 1,9), 0 Verwechslungen in 1 206, 0 Fehlalarme |
| NASCAR im Browser (30 Bilder/s, 720p, nur kurz geprüft: 3 + 3 vorn, 8 s) | Kalibrierung 0,9 px gegen die wahre Kamera, 0 Verwechslungen, 0 Fehlalarme; ein Gegner flog in der Spitze ab und wurde richtig gemeldet |
| Doppelacht im Browser (30 Bilder/s): 3 + 3 vorn (30 s, zwei Startwerte), 2 + 3 vorn mit 150 % (40 s), 2 + 2 aus allen sechs übrigen Positionen (20–30 s) | 0 Fehlalarme; 6 von 6 Abflügen mit 150 % erkannt, höchstens nach 0,57 s; Weichenunfälle: einmal Strafpunkt richtig (von hinten), einmal „Schuld unklar“, in einem früheren Lauf einmal ein falscher Strafpunkt (siehe Grenzen); 0–5 Verwechslungen auf je über 2 000 Zuordnungen, von hinten 12 |

**Grenzen**
- Abflüge im Tunnel oder kurz davor sieht die Kamera nicht. Die Rennleitung merkt sie erst, wenn das Auto laut Vorhersage am Ausgang auftauchen müsste. Bei Gegnern mit unbekanntem Tempo dauert das bis zu 12 s. Setzt der Streckenposten früher ein, bleibt der Abflug unbemerkt.
- Weichenunfälle im Tunnel lassen sich nicht beurteilen.
- Wird der zweite Wagen einer Weichenkollision erst nach dem Urteil vermisst (er rutscht spät aus dem Bild), kann ein Hintermann, der nur schneller wirkt, weil der Getroffene schon bremst, fälschlich einen Strafpunkt für Auffahren bekommen. Einmal im Browser auf der Doppelacht gesehen; Versuche, das abzufangen, kosteten richtige Urteile bei echten Auffahrunfällen.
- Browserläufe sind mit gleichem Startwert nicht genau wiederholbar (Bildtakt hängt an der Rechenzeit); die Browserzahlen sind Einzelproben.
- Doppelacht von der Schmalseite: Die Kamera blickt längs über 4 m Bahn; Autos am fernen Ende sind nur wenige Pixel groß und überdecken sich in der Startweiche. Vor der letzten Korrektur gab es dort 11 % Verwechslungen und einen Fehlalarm, danach 3 Verwechslungen auf 3 420 und keinen Fehlalarm. Geprüft ist das nur mit einem Startwert; die Kamera vorn, an der Ecke oder über der Bahn bleibt für diese Strecke die bessere Wahl.
- Weichenunfälle im Pixelbild: Der Spurwechsler hat beim Kontakt erst 1–2 cm seitlich gezogen, das geht im Messrauschen unter. Die Rennleitung meldet dann „Schuld unklar“ und vergibt keinen Strafpunkt. Mit dem genaueren Kamerabild im Kerntest (Lochkamera, 1,5 px Rauschen) gelingt es 3 von 3.
- Ein Auto, das direkt neben der Bahn liegen bleibt, wird erst nach 0,5 s Stillstand gemeldet. Weil es vorher noch ausrutscht, dauert das bis 1,3 s.
- Bei Gegnern kennt die Rennleitung das Gas nicht. Ein Gegner, der kurz nach dem Start in einen langen Tunnel fährt, wird mit dem Tempo vor dem letzten Stopp vorhergesagt.
- Echte Bahn: Den Fahrstrom für alle (auch Menschen am Originalregler) kann nur die Control Unit abschalten, also braucht es Zugriff auf die Control Unit. Ob die Start-Taste ein laufendes Rennen unterbricht, muss an der echten Bahn gemessen werden.

## Boxengasse und Tankmodus

Nur die aktuelle Bahn hat eine Boxengasse (Carrera 30356, wie im Plan). Mit „Tankmodus (Boxengasse)“ unter der Rennleitung
(Standard: an) verbrauchen die Autos Tank und müssen zum Nachtanken hinein.

**Strecke**
- Die Boxenspur liegt 15 cm neben der Bahnmitte, also eine Spurbreite neben Spur 1 der unteren Geraden (in Fahrtrichtung
  rechts). Die Fahrbahn ist dort um 10 cm breiter; Rand, Kalibrierung, Bahnband der Erkennung und Rückrechnung vom Bild
  rechnen damit.
- Einfahrt und Ausfahrt sind S-Kurven über je ein Drittel der 1,03 m. Die Ziellinie liegt am Anfang der Einfahrt, Runden
  zählen also auch durch die Boxengasse (wie bei der echten 30356, die selbst zählt).
- Hinein kommt nur, wer auf Spur 1 an der Einfahrt die Weichentaste drückt (auch ohne Tankmodus). Die Ausfahrt führt
  immer zurück auf Spur 1. Die Tankstelle liegt vorn in der Boxenspur; dahinter hat ein zweites Auto Platz.

**Tank** (Werte angenommen, nicht gemessen)
- 15 Stufen wie in der Control Unit. Vollgas leert den Tank in 40 s, im Rennen reicht er hier etwa zehn Runden.
- Leer: höchstens Gasstufe 5.
- Nachtanken: 3 Stufen je Sekunde (leer → voll in 5 s), nur wenn das Auto in der Boxenspur steht und kein Gas gibt.
- Die Control Unit meldet Tankstand (ganze Stufen) und „in der Boxengasse“ je Auto. Die KI fragt das alle 50 ms ab und
  bekommt es mit der Verzögerung der Bluetooth-Strecke.

**KI**
- Verbrauch je Runde aus dem Tankstand an der Ziellinie, anfangs mit 1,5 Stufen geschätzt. Geplant wird der Stopp mit einer
  Runde Reserve.
- Ist sie auf Spur 2, wechselt sie an einer Weiche vor der Einfahrt auf Spur 1 (mit Vorrang vor dem Überholen) und
  überholt dort nicht mehr.
- Sie drückt die Taste nur, wenn höchstens ein Auto in der Box ist und keines am Anfang der Boxenspur steht. Sonst fährt
  sie eine Runde weiter, auch mit fast leerem Tank: Wer in der Einfahrt warten müsste, stünde halb auf der Spur.
- Meldet die Control Unit sie danach nicht in der Boxengasse (Taste zu spät), plant sie neu.
- In der Boxenspur rollt sie mit Gas 0 bis zur Tankstelle oder hinter das Auto dort, tankt voll und fährt hinaus.
- An der Ausfahrt rechnet sie aus, wann sie mit Vollgas am Anfang und am Ende der Ausfahrt wäre und wann das nächste Auto
  auf Spur 1 dort ankommt. Reicht die Lücke nicht, wartet sie vor der Ausfahrt.
- Steht sie schon in der Box, ohne es geplant zu haben (hineingesetzt), macht sie dort weiter.

**Gegner** tanken bei 3 von 15. Sie wechseln dazu auf Spur 1, lassen eine volle Box aus, halten an der Tankstelle bis voll
und warten an der Ausfahrt, bis auf Spur 1 niemand kommt (wie ein vorsichtiger Mensch). Der Spieler drückt die
Weichentaste selbst und hält mit Gas 0 an der Tankstelle.

**Erkennung und Rennleitung**
- Die Verfolgung nimmt die Querlage aus dem Bild: Ein Auto, das in der Boxengasse deutlich neben Spur 1 liegt, ist in der
  Boxenspur. Zusammen mit der Meldung der Control Unit hält die Vorhersage es dort und nicht auf Spur 1.
- Zwei Autos nebeneinander (Spur 1 und Boxenspur) in einem Fleck teilt die Erkennung zwischen beiden Querlagen.
- Wer an der Tankstelle steht, gilt nicht als abgeflogen. Fehlt ein Auto, das laut Control Unit in der Boxengasse ist,
  vor der Ausfahrt im Bild, ist das Verdeckung (zwei Autos hintereinander an der Tankstelle verschmelzen zu einem Fleck).
  Einen verdeckten Gegner dort sagt die Verfolgung an der Tankstelle stehend voraus. An der Ausfahrt gilt die normale
  Abflugerkennung.
- Autos in der Boxenspur sind für Autos auf Spur 1 nur in Einfahrt und Ausfahrt ein Hindernis.
- Unfälle an der Ausfahrt beurteilt die Rennleitung wie an einer Weiche: Schuld hat das einfädelnde Auto
  („Unfall an der Boxenausfahrt: …“). Als Spurwechsel zählt das nur für Autos, die dort wirklich neben ihrer Spur zur
  Boxenspur hin lagen; wer auf den Spuren daran vorbeifährt und ausrutscht, hat nicht gewechselt.

**Anzeige**
- 3D: Boxenspur mit Schlitz und Stromschienen, Tankstelle gelb markiert.
- Karte: Boxengasse und Tankstelle.
- Rangliste: Tank x/15, „Box“, Zahl der Stopps.

## Lackierungen

Vorbild sind Autos aus dem Carrera-DIGITAL-132-Programm (Übersicht: https://carrera-toys.com/collections/digital-132-cars). Die Muster sind auf Grundfarbe, Streifen, Felder und Startnummer vereinfacht, keine Logos.

| In der Simulation | Vorbild (Carrera-Nr.) | Fährt als |
|---|---|---|
| Lancia 14 | Lancia Beta Montecarlo No.14 (20031064) | KI 1 |
| Lancia 31 | Lancia Beta Montecarlo No.31 (20032081) | Gegner 1 |
| Lancia 54 | Lancia Beta Montecarlo No.54 (20032030) | KI 5 |
| Ferrari 1 | Ferrari 296 GT3 „Frikadelli“ No.1 (20032054) | KI 2 |
| Porsche 14 | Porsche 911 GT3 R „Razoon“ No.14 (20032111) | Gegner 2 |
| Porsche 25 | Porsche 911 GT3 R „Absolute Racing“ No.25 (20032065) | Gegner 3 |
| Camaro 48 | NASCAR Camaro No.48 (20032092) | KI 3 |
| Mustang Crow | Mustang GTY „New Crow“ (20032066) | Gegner 4 |
| Mustang 64 blau | Mustang GT3 No.64 „Ford Performance“ (20032051) | KI 4 |
| Mustang 64 bunt | Mustang GT3 No.64 „Champion Spirit“ (20032050) | Gegner 5 |

Absichtlich ähnlich: Lancia 14 und 31, Ferrari 1 und Porsche 14 (beide rot-weiß), die zwei Mustang 64.

## Gemessen

### Sieben Kamerapositionen, neue Drei-Etagen-Strecke

Headless-Chromium mit derselben Seite (das Chrome-Fenster lud die lokale Seite zuletzt nicht), 720p, 30 Bilder/s, Gegner mit Gas 6 und Weichentaste 40 %.

Kalibrierung in der Szene, Fehler gegen die wahre Kamera (Mittel / max in px):

| Strecke | vorn | flach | steil | Schmalseite | Ecke | hinten | Galgen |
|---|---|---|---|---|---|---|---|
| Kurs | 1,2 / 2,1 | 1,2 / 2,3 | 1,0 / 1,6 | 1,1 / 1,9 | 1,8 / 3,2 | 1,2 / 1,8 | 0,8 / 1,5 |
| Plan | 1,3 / 2,3 | 1,1 / 1,9 | 1,2 / 1,7 | 1,4 / 2,2 | 1,9 / 3,8 | 1,5 / 2,3 | 0,9 / 1,3 |
| Drei Etagen | 0,9 / 1,3 | 0,8 / 1,5 | 1,3 / 1,7 | 1,5 / 2,6 | 1,4 / 2,4 | 1,8 / 4,1 | 0,9 / 1,2 |

Dauer 1,1–3,0 s. Ohne Startwerte vom Telefon fand die Suche von der Schmalseite und von hinten nicht immer die richtige Lage.

Drei Etagen, 3 KI + 3 Gegner, je 30 s, 0 Abflüge in allen Läufen:

| Kamera | Fahrzeuge | Verwechslungen |
|---|---|---|
| Ecke | Serie | 21 von 2 972 |
| Ecke | Gemischtes Feld, Risiko 108 % | 12 von 2 986 |
| vorn | Gemischtes Feld, Risiko 108 % | 2 von 3 067 |

Von der Ecke aus überdecken sich die Etagen schräger, deshalb mehr Verwechslungen. Mit gemischtem Feld und 108 % Risiko bricht bei den KI-Autos das Heck mehrmals pro Runde aus (bis 29°), ohne Abflug.

### Im Browser, bunte Autos, Erkennung am Aussehen (alte Drei-Etagen-Strecke mit Doppelschleife)

Chrome, 40–60 s je Lauf, Gegner mit Gas 6 und Weichentaste 40 %, 30 Bilder/s, wenn nicht anders angegeben. „Verwechslungen“ zählt Bilder, in denen ein Fleck einem falschen Auto zugeordnet wurde.

| Strecke | Kamera | Auflösung | Autos | Abflüge KI | Verwechslungen | Lagefehler längs (RMS) | Vorhersage verdeckt (RMS / max) |
|---|---|---|---|---|---|---|---|
| Drei Etagen | Stativ am Rand | 720p | 5 + 5 | 0 | 36 von 16 261 | 0,7 cm | 2,6 / 45 cm |
| Drei Etagen | Stativ am Rand | 480p | 5 + 5 | 0 | 16 von 12 040 | 0,7 cm | 2,6 / 47 cm |
| Drei Etagen | Stativ am Rand | 1080p | 5 + 5 | 0 | 8 von 10 875 | 0,7 cm | 4,4 / 48 cm |
| Drei Etagen | über der Bahn | 720p | 5 + 5 | 0 | 7 von 12 412 | 0,7 cm | 2,4 / 20 cm |
| Drei Etagen | Stativ am Rand | 720p, 10 Bilder/s | 3 + 3 | 0 | 20 von 2 419 | 0,7 cm | 6,4 / 50 cm |
| Plan mit Brücke | Stativ am Rand | 720p | 2 + 2 | 0 | 6 von 7 244 | 0,6 cm | 1,6 / 10 cm |
| Plan mit Brücke | Stativ am Rand | 720p | 5 + 5, drei Startwerte | 1, 1, 0 | 17–28 von je ~10 700 | 2–8 cm | 21–29 / ~200 cm |
| Kurs | Stativ am Rand | 720p | 5 + 5 | 0 | 104 von 14 282 | 0,9 cm | 12 / 50 cm |

Kalibrierung ohne Marken: 0,8–1,0 px mittlerer Fehler. Am Aussehen allein (Probebilder nach dem Anlernen) werden 58 von 59 (Drei Etagen) bis 64 von 64 (Plan) Autos richtig erkannt. Ein Auto bedeckt bei 720p etwa 600–1000 Pixel, die Startnummer ist 3,5 Pixel breit.

**Schwachstelle Plan mit 5 + 5:** Im dichten Startpulk drückt ein Gegner die Weiche, sein Spurwechsel wird im Bild nicht sofort erkannt, seine Spur bleibt hängen. Kurz darauf fährt eine KI verdeckt unter der Brücke und übernimmt den Fleck dieses Gegners. Mit der Wiedererkennung am Aussehen fängt sich die Verfolgung meist wieder, aber nicht immer rechtzeitig: In zwei von drei Läufen flog eine KI einmal ab. Ohne Wiedererkennung waren es bis zu 7 Abflüge. Zwei Gegenmittel (Spursperre nach eigenem Weichenwechsel, strengere Zuordnung unter der Brücke) haben in wiederholbaren Läufen nicht geholfen und wurden wieder entfernt.

Wiederholbare Läufe: `window.sim.reset(startwert)` legt Rauschen und Gegner fest und rechnet mit fester Auswertezeit. Dann ergibt derselbe Startwert genau dasselbe Ergebnis.

### Im Browser, ohne Marken (einfarbige Autos, Vorgängerversion)

Chrome, gerenderte Kamerabilder mit Rauschen, Kamera an der Strecke kalibriert, Gegner mit Gas 6, Weichentaste 40 %:

| Strecke | Kamera | Bilder/s | Autos | Zeit | Abflüge KI | Kalibrierung: Fehler gegen wahre Kamera (Mittel / max) | Lagefehler längs (RMS) | Vorhersage verdeckter Autos (RMS / max) | Latenz |
|---|---|---|---|---|---|---|---|---|---|
| Plan mit Brücke | Stativ am Rand | 30 | 5 + 5 | 60 s | 0 | 1,6 / 3,6 px | 2,2 cm | 2,7 / 28,5 cm | 68 ms |
| Kurs | Stativ am Rand | 30 | 5 + 5 | 40 s | 0 | 1,1 / 1,7 px | 1,8 cm | 3,6 / 13,1 cm | 69 ms |
| Plan mit Brücke | Stativ am Rand | 5 | 2 + 2 | 40 s | 0 | 1,6 / 3,7 px | 2,1 cm | 6,1 / 39,2 cm | 327 ms |
| Plan mit Brücke | über der Bahn | 30 | 3 + 3 | 40 s | 0 | 1,0 / 1,2 px | 0,7 cm | 1,4 / 7,7 cm | 70 ms |

Ohne Marken ist die Lage etwa doppelt so ungenau wie mit Marken (2 statt 1 cm), für die Regelung reicht das. Die großen Höchstwerte der Vorhersage kommen von Gegnern, die verdeckt die Weichentaste drücken: Das ist nicht vorhersehbar, die KI rechnet deshalb mit wachsender Unsicherheit.

### Im Browser, Vorgängerversion mit 8 Kalibriermarken

Gleiche Bedingungen, Stativ am Rand:

| Strecke | Bilder/s | Autos (KI + Gegner) | Zeit | Abflüge KI | Beste Runde KI / Gegner | Lagefehler längs / quer (RMS) | Latenz Bild → Gas |
|---|---|---|---|---|---|---|---|
| Plan mit Brücke | 30 | 5 + 5 | 90 s | 0 | 6,51 / 8,29 s | 1,1 / 1,2 cm | 70 ms |
| Plan mit Brücke | 60 | 5 + 5 | 60 s | 0 | 6,56 / 8,29 s | 1,1 / 1,2 cm | 50 ms |
| Kurs | 30 | 5 + 5 | 60 s | 0 | 5,23 / 6,67 s | 1,1 / 1,1 cm | 71 ms |
| Plan mit Brücke | 10 | 2 + 2 | 60 s | 0 | 6,79 / 8,29 s | 1,1 / 1,1 cm | 175 ms |
| Plan mit Brücke | 5 | 2 + 2 | 60 s | 0 | 6,91 / 8,29 s | 1,2 / 1,1 cm | 326 ms |
| Plan mit Brücke | 1 | 1 + 1 | 60 s | 0 | 7,02 / 8,29 s | 1,1 / 1,2 cm | 1716 ms |

Die Spur wurde in 0,1 % der Bilder falsch bestimmt. Teilweise verdeckte Autos werden an der Brücke und bei dichtem Verkehr erkannt und verworfen. Bei 5–10 Bildern/s verwirft die Prüfung auch abseits der Brücke einige Bilder, weil sich die Fleckgröße zwischen zwei Bildern stark ändert. Während der Entwicklung gab es bei 5 Bildern/s noch vereinzelte Abflüge. Unter etwa 10 Bildern/s ist der Spielraum also knapp.

### Tests ohne Grafik

`node sim/test_kern.js` prüft den Kern mit festem Zufallsstartwert:
- Geometrie aller sieben Strecken:
  - Strecken geschlossen
  - Weichen auf Geraden
  - Überschneidungen nur mit Höhenunterschied, Bodenfreiheit mindestens 6 cm
- Kalibrierung ohne Marken (alle Strecken, alle sieben Kamerapositionen, mit Sensorwerten) und Sichtstrahl:
  - Rückrechnung auf und unter der Brücke
- Regelkreis mit Lochkamera, 1,5 px Rauschen und Verdeckung unter der Brücke:
  - KI ohne Abflug und schneller als jedes konstante Gas
  - 5 KI gegen 5 Gegner
  - 1 bis 60 Bilder/s
  - Vorhersage verdeckter Autos gegen die wahre Lage
  - Beide Pläne: 1 KI, 5 KI + 5 Gegner (Vorhersage verdeckt 1,6 bzw. 8,7 cm RMS), 2 + 2 aus allen sieben Kamerapositionen; Pixelbild 5 + 5 (0 % bzw. 0,03 % Verwechslungen); Kalibrierung aus allen sieben Positionen 0,2–1,1 px im Mittel
  - NASCAR-Tri-Oval: Steilkurven (Neigung, erlaubtes Tempo gegen flache Kurven), 1 KI, 5 KI + 5 Gegner, 2 + 2 aus allen sieben Kamerapositionen; Pixelbild 5 + 5 (0,35 % Verwechslungen)
  - Doppelacht: Steilkurve (Neigung, Höhe der Außenkante, erlaubtes Tempo gegen eine flache Kurve), 1 KI, 5 KI + 5 Gegner, 2 + 2 aus allen sieben Kamerapositionen
  - Drei Etagen: Tunnellänge und verdeckte Weiche, 1 KI (bis 3,2 s am Stück unsichtbar), 5 KI + 5 Gegner mit 50 % Weichentaste (Spur sichtbarer Gegner danach richtig), 2 + 2 aus allen sieben Kamerapositionen; zum Vergleich ohne Sichtbarkeitskarte (dann kommt die KI nicht herum)
- Fahrzeugmodell auf einer Kreisbahn: Serienauto ruhig bei 90 % der Rutschgrenze, bei 150 % Heck bis 35° und zurück in die Spur, bei 240 % Abflug am Anschlag; Blei statt Magnet rutscht früher; hohes Auto kippt; auf einem um 20° überhöhten Kreis bleibt das Auto bei 140 % der flachen Rutschgrenze ruhig und im Stand in der Spur
- Risikoregler (50–200 % der Rutschgrenze), gemessen mit 1 KI, 30 s auf Kurs und Plan: bis 110 % kein Abflug (das Heck driftet nur), 120 % fast nie, 130 % 0–6 Abflüge, ab 140 % fast jede Runde. Ein hohes Auto ohne Magnet kippt schon bei 110 %. Über 160 % ändert sich wenig, weil das Höchsttempo begrenzt.
- KI mit vier Setups (Serie 5,03 s, Blei 6,38 s, abgefahrene Reifen 5,62 s, hohes Auto 5,42 s je Runde), jeweils ohne Abflug; Risiko 110 %: Heck bricht aus, kein Abflug; 150 %: Abflüge
- Failsafe
- Rennleitung (Lochkamera): keine Fehlalarme in normalen Rennen (15 Läufe, auch 10 Bilder/s und schräge Kameras), erzwungene Abflüge erkannt und per Ampel neu gestartet, 14 gestellte Unfälle mit richtigem Strafpunkt, Unfall in der Tunnelweiche ohne Strafpunkt, Spieler mit Vollgas, Control Unit (Stopp, Ampel 1-2-3-4-5, Standzeit nicht in der Rundenzeit)
- Boxengasse und Tankmodus (aktuelle Bahn):
  - Lage der Boxenspur, Abstand zu anderen Teilen
  - Gegner mit Tank 2/15 hält an der Tankstelle und tankt voll; mit vollem Tank fährt er vorbei; ohne Tankmodus kein Stopp
  - vier Rennen mit gestaffelt fast leeren Tanks (5 + 5, 2 + 2 von der Seite, 3 + 3 von der Ecke, 5 + 5 mit Unfällen): alle KI-Autos tanken, keines fährt leer, kein eigener Abflug, nie KI-Schuld an einem Unfall, kein Fehlalarm
  - gestellter Unfall an der Boxenausfahrt: Strafpunkt für das einfädelnde Auto
  - KI in der Box, Gegner kommt auf Spur 1 (5–100 cm Abstand): wartet und fädelt ohne Unfall ein

`node sim/test_bild.js` (mit `--schnell` kürzer) prüft die Bildkette mit einem eigenen kleinen Software-Renderer (bunte Autos als Punktwolke, Rauschen, Schatten):
- Erkennung nur am Aussehen bei 360p, 480p, 720p und 1080p
- geschlossener Regelkreis nur aus Bildern: 2 + 2 und 5 + 5 Autos auf dem Plan, 5 + 5 auf drei Etagen, 5 + 5 auf der Doppelacht (geneigte Autos in der Steilkurve)
- Ferrari 1 und Porsche 14 nebeneinander durch die Brücke
- Rennleitung im Pixelbild: Fehlalarme und erkannte Abflüge auf allen sieben Strecken, abgeflogene Autos liegen sichtbar neben der Bahn; neun gestellte Unfälle (kein falscher Strafpunkt erlaubt)
- Tankmodus auf der aktuellen Bahn im Pixelbild (Boxengasse im Hintergrundbild): 3 + 3 mit fast leeren Tanks, alle an der Box, kein Abflug, kein Fehlalarm, Verwechslungen unter 1 %

In der Browserseite steht `window.sim.advance(sekunden)` für automatische Tests bereit.

## Grenzen

- **Fahrphysik:** Alle Fahrzeugwerte sind geschätzt und müssen an der echten Bahn gemessen werden (Masse und Schwerpunkt wiegen, Magnetkraft mit Federwaage, Rutschgrenze mit langsam steigendem Gas in einer Kurve). Steigungen ändern das Tempo nicht, Bahnfugen fehlen, die Reifen werden nicht warm. Die Überhöhung der Steilkurve (20°) ist geschätzt: Weder Hersteller- noch Händlerseiten nennen den Winkel. Sie muss an echten Teilen gemessen werden (Höhe der Außenkante über der Innenkante).
- **KI und fremde Autos:** Die KI kennt die Werte ihrer eigenen Autos genau. Gegner rechnet sie mit Serienwerten; ein Gegner, der verdeckt rutscht, bremst oder abfliegt, ist erst beim Auftauchen wieder richtig erfasst. Gegner, die im Tunnel durch Verkehr gebremst werden, sagt sie zu schnell voraus (bis gut 1 m Fehler).
- **Regler:** Er kennt das Fahrzeugmodell der Simulation genau. Deshalb schafft er hier sogar 1 Bild/s. An der echten Bahn weichen Autos vom Modell ab, dort braucht es deutlich mehr Bilder; wie viele, muss gemessen werden.
- **Kalibrierung ohne Marken:** Sie setzt voraus, dass die Strecke bekannt ist und ihre Ränder hell und gut zu sehen sind. Neigung und Bildwinkel vom Telefon werden gebraucht; ohne sie findet die Suche von schrägen Positionen aus nicht immer die richtige Lage. Linsenverzeichnung, Gegenlicht, Spiegelungen und helle Gegenstände neben der Bahn sind nicht simuliert.
- **Tunnel:** Im Tunnel fährt das eigene Auto blind nach Modell. An der echten Bahn weicht das Auto vom Modell ab; wie lange ein Tunnel blind gefahren werden kann, muss man messen. Die KI fährt hinter verdeckten Gegnern vorsichtig, weil sie deren Lage nur schätzt.
- **Vorhersage verdeckter Autos:** Ein Gegner, der verdeckt die Weichentaste drückt, bremst oder abfliegt, wird erst wieder richtig erfasst, wenn er auftaucht.
- **Erkennung:**
  - Hintergrund ist hier das Bild der leeren Bahn. An der echten Bahn muss er laufend nachgeführt werden (Median über viele Bilder), Licht und Schatten von Personen ändern ihn.
  - Startnummern sind selbst bei 1080p nur 4–5 Pixel breit und nicht lesbar. Unterschieden wird an Farbflächen.
  - Ähnliche Lackierungen (Lancia 14 und 31, Ferrari 1 und Porsche 14, die beiden Mustang 64) trennt das Aussehen allein nicht sicher; dort hält die Vorhersage die Zuordnung.
  - Schwarze Teile auf dunklem Asphalt heben sich schlecht ab.
  - Später kann ein trainiertes Netz Fleckensuche und Aussehen ersetzen.
- **Doppelacht:** Die Neigung der Steilkurve (20°) ist geschätzt. Die Bahn ist auf der ganzen Breite um die Innenkante gekippt; die Übergänge (je 15 cm) sind weich gerechnet, bei Carrera sind sie in die Teile eingebaut. Der Tisch ist mit 4,10 × 1,90 m lang.
- **Pläne 2,20 × 1,80 und 2,20 × 1,40:** Die Boxengassen dieser Pläne fehlen (nur die aktuelle Bahn hat eine). Auf dem zweiten Plan gibt es keine Weiche, also kann die KI dort nicht überholen. Dort bremsen Gegner in der verdeckten Kurve unter der oberen Ebene; die Vorhersage rechnet für Gegner mit festem Tempo und liegt dann im Mittel 8,7 cm daneben (vorher 4 cm). Die Gegner stehen beim Start so, dass keiner verdeckt anfährt. Fliegen zwei Autos gleichzeitig an derselben Stelle der oberen Ebene ab, hält die Erkennung das eine Wrack oft für ein fahrendes Auto an etwas anderer Stelle der Bahn und meldet nur einen Abflug (oder keinen, bis ein weiterer folgt). Beim Stopp werden dann trotzdem alle liegenden Autos eingesetzt. Die Steilkurve im ersten Plan steigt über ihre 270° um 8 cm; ob das mit echten Steilkurven-Teilen und Stützen so geht, ist nicht geprüft. Im zweiten Plan liegt die obere Ebene 8 cm über der unteren; für echte Autos mit Heckspoiler kann das knapp werden.
- **NASCAR-Tri-Oval:** Die Neigung der Steilkurven 2/30° (20°) ist ebenfalls geschätzt. Ein echtes, symmetrisches Oval braucht für die Kalibrierung ohne Marken einen Hinweis, auf welcher Seite die Kamera steht (z. B. Start-Ziel antippen); das ist nicht umgesetzt.
- **Drei Etagen:** Steigungen bis 10,6 % sind steiler als bei Carrera üblich, die Stützen sind vereinfacht. Der Tisch ist mit 2,90 × 2,60 m groß.
- **Plan-Strecke:**
  - Brückenhöhe und Rampen sind angenommen.
  - Die Boxengasse fehlt.
  - Die Kurven stehen wie im Plan etwas über den Tisch.
- **Boxengasse und Tank:** Verbrauch, Nachtanken und das Verhalten mit leerem Tank sind angenommen, nicht an der
  Control Unit gemessen. Ob die echte Control Unit den Boxenstatus genau so meldet, wie die Simulation ihn nutzt, muss
  an der Bahn geprüft werden (carreralib liefert Tankstand je Auto und eine Bitmaske „in der Boxengasse“).
- **Zahl der Autos:** Zehn Autos gibt es nur in der Simulation. Die echte Control Unit verwaltet höchstens sechs Regler.
- **Funk zur Bahn:** Das Paket ist ein Platzhalter, denn das Carrera-Protokoll ist noch nicht entschlüsselt. Simuliert ist nur der Zeitablauf.
