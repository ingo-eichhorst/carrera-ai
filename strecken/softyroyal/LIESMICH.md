# Streckenpläne für den Softy-Bahnplaner (softyroyal.de)

Öffnen: im Planer „Streckenpläne verwalten“ → „Datei öffnen…“ (englisch: „Manage track plans“ → „Open file…“) → Datei wählen.

Alle Pläne sind Achten mit einer Brücke: Innen- und Außenspur sind gleich lang. Alle haben Randstreifen, zwei Weichen
(links/rechts, je mit Gerade davor) und eine Control Unit. Die Randstreifen sind genau die, die „Automatisch ergänzen“
setzt (im Planer nachgeprüft).

## Aktuelle Bahn (Stand 20.12.2026, 22:51)

`aktuelle_bahn_20261220.sbp` ist der Plan, wie er aus dem Planer kam (vorher „Acht mit Doppelweiche (Plan 19.12.).sbp“ im
Hauptordner). Daneben liegt das Planer-Bild `aktuelle_bahn_20261220.png`.

- 31 Fahrbahnteile, Mittellinie 8,85 m.
- Teile: 13 × K1, 2 × K1/30, 1 × K2, 2 × K3, 2 × K4, 1 Standardgerade, 2 × 1/4, 1 × 1/3, 2 Doppelweichen 30347,
  Boxengasse 30356 mit Control Unit.
- Eine Kreuzung im Winkel von 55°. Die Diagonale mit Doppelweiche 2 liegt oben, der Planer zeichnet sie zuletzt. Darunter liegt die K3 der S-Kurve.
- Zwei Stöße sind offen: 4,1 mm zwischen K3 und 1/4-Gerade in der Mitte und 4,4 mm zwischen der 1/4-Geraden und der Boxeneinfahrt.
- In der KI-Simulation (`sim/`) ist sie die Strecke „Aktuelle Bahn“, mit der Boxengasse als dritter Spur neben Spur 1
  (Einfahrt, Boxenspur, Ausfahrt je ein Drittel der 1,03 m) und Tankmodus.

`sbp_sim.py` kettet die Teile eines Plans über ihre Enden zu einer Runde. Die Fahrtrichtung geht durch die Boxengasse,
von der Einfahrt zur Ausfahrt. Das Skript gibt die Teilefolge, die zusammengefassten Abschnitte, offene Stöße und
Kreuzungen aus; mit `--js` auch das `layout` für `sim/kern.js`:

```sh
python3 sbp_sim.py aktuelle_bahn_20261220.sbp --js
```

## Nachbau „Acht mit Doppelweiche“ (Plan vom 19.12.2026)

`nachbau1912.sbp.json` baut das Planer-Bild `nachbau1912_vorlage.png` (softyroyal-20261219-1821.png) Teil für Teil nach.
Jedes Teil liegt höchstens ±2 mm neben den Schleiflinien im Bild.

- Acht mit Brücke (Steilstück über der langen Diagonale), Spuren je 9,26 m, Maße 2,18 × 1,84 m (CU-Kasten ragt unten über den Tisch).
- Doppelweiche 30347 links, Boxengasse 30356 unten mit der Control Unit als mittlerem Fahrbahnteil.
- Randstreifen nur außen wie im Bild, dazu 3 Endstücke Kurvenaußenrand (20598).
- Der Boden ist wie im Bild gezeichnet: oben 2,20, unten 2,22, Seiten je 1,80 m.
- Wie das Original schließt die Strecke nicht exakt: Zwischen der 1/4-Geraden und der Boxengasse bleiben 3,1 mm Versatz und
  3,1 mm Überlappung (zusammen 4,4 mm). Mit diesen Teilen geht die Acht nicht exakt auf. Auf dem Tisch fangen das die Steckverbindungen auf.
- Neu rechnen: `python nachbau1912.py nachbau1912.sbp.json`.
- Der Planer zeichnet die Teile in der Reihenfolge der Datei. Deshalb stehen die Ränder der unteren rechten Schleife ganz vorn,
  damit sie wie im Bild unter der oberen Schleife liegen.
- Teilekatalog des Planers: `/systems/carrera_*_20260921.planer.json`. Das sind JWS-Dateien, die Teile stehen in `payload` (base64url).

## Tisch 2,20 × 1,80 m, mit Boxengasse (20.12.2026)

| Datei | Form | Maße mit Randstreifen | Überstand je Seite (Breite/Tiefe) | Spuren | Brücke: Weiche, Boxengasse oder CU frühestens nach |
|---|---|---|---|---|---|
| box1.sbp.json | Box 1 – Schlange (K1, K2) | 2,25 × 1,91 m | 2,8 / 5,3 cm | je 8,83 m | 1,14 m |
| box2.sbp.json | Box 2 – Bogen (K1, K2, K3) | 2,30 × 1,98 m | 4,8 / 9,0 cm | je 9,29 m | 1,26 m |
| box3.sbp.json | Box 3 – Schikane (K1, Schikanen) | 2,31 × 1,96 m | 5,6 / 8,1 cm | je 9,24 m | 1,03 m |

Alle drei sind zwei übereinanderliegende Schleifen mit Brücke. Sie unterscheiden sich in Radien und Schikanen.
Die Boxengasse (Carrera 30356) liegt rechts neben der Fahrbahn, mit Gerade davor. Die Control Unit ist ein eigenes
gerades Teil. Eine Fahrtrichtung ist für sie im Katalog nicht markiert; ob sie egal ist, ist nicht geprüft.

Brücke (oben / unten, Winkel, nächstes Teil, das nicht auf die Rampe darf, freie Spannweite der oberen Bahn):
- Box 1: K2 über 1/4-Gerade, 87°, Boxengasse 1,14 m vor der Brücke, 42 cm.
- Box 2: K3 über K1/30, 74°, Control Unit 1,26 m hinter der Brücke, 62 cm.
- Box 3: K1 über Standardgerade, 70°, Control Unit 1,03 m vor der Brücke, 66 cm.
Bei allen dreien liegt eine Fuge der oberen Bahn direkt über der unteren Fahrbahn, also ohne Stütze.

Engstellen (dort überlappen im Plan zwei Randstreifen, einen weglassen):
- Box 1: 1–2 Stellen, je höchstens 7,5 cm Überlappung.
- Box 2: neben der Boxenspur (Gerade und Control Unit). Zwischen den Fahrbahnen ist genau Platz für einen Randstreifen.
- Box 3: neben der Boxenspur auf etwa 73 cm Länge nur 8–10 cm zwischen den Fahrbahnen. Dort passt kein ganzer
  Randstreifen, also beide weglassen.
Die Pläne enthalten alle Randstreifen, die der Planer setzt. Die Stückzahlen sind deshalb Obergrenzen.

## Tisch 2,20 × 1,60 m, ohne Boxengasse (19.12.2026)

| Datei | Form | Maße mit Randstreifen | Spuren |
|---|---|---|---|
| acht1.sbp.json | Acht 1 – Schleife | 2,28 × 1,66 m | je 6,92 m |
| acht2.sbp.json | Acht 2 – Tropfen | 2,25 × 1,69 m | je 6,81 m |
| acht3.sbp.json | Acht 3 – Herz | 2,25 × 1,74 m | je 7,07 m |

## Brücke

Der Planer kennt keine Höhen. An der Kreuzung liegen die Teile im Plan übereinander, und die Stützen fehlen in den
Teilelisten. Brückenhöhe und Rampenlänge sind nicht geprüft; gerechnet ist mit etwa 10 cm Durchfahrt und rund 1,3 m
Rampe je Seite. Unter der Brücke die Randstreifen der unteren Bahn weglassen.

## Neu rechnen

Braucht Python mit numpy und Pillow.

- `acht.py`: Löser (exakter Schluss, Platz mit Randstreifen, Kreuzung, Rampen, Abwechslung).
- `suche.py`, `feinschliff.py`: Suchläufe (je ein paar Minuten Rechenzeit) und Nachbesserung eines Entwurfs.
- `export_box.py`: schreibt Pläne aus `*.folge.json`, z. B. `python export_box.py . box1.folge.json`.
  Die Randstreifen kommen aus `teile.json`, einem Auszug aus dem Teilekatalog des Planers.
- `zeichne.py`: Vorschaubilder.
- `pruef.py`: zeigt die Engstellen.
- `bahn.py`: setzt die Teile.

Der Ordner `erste_runde_ohne_randstreifen/` enthält die ersten drei Ovale (ohne Randstreifen, ungleiche Spuren).
Vorsicht: In „Vorschlag 1“ ist die Boxengasse unvollständig (eine Verlängerung fehlt, die Control Unit sitzt mitten
in der Boxengasse). Nicht nachbauen.
