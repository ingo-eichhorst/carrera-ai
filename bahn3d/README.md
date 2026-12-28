# 3D-Abbild der echten Bahn

Zimmerecke, Bahn, Autos und Christbaum in Blender, vermessen am Foto vom 27.12.2026, 19:38. [Übersicht](bilder/uebersicht.png) · Blender-Datei `bahn.blend`

| Datei | Aufgabe |
|---|---|
| `einmessen.py` | Kameralage, Linsenfehler und wirkliche Lage der Bahn aus dem Foto |
| `vermessen.py` | Wände (erster Entwurf, Randstreifen macht inzwischen `texturen.py`) |
| `texturen.py`, `boden.py` | Fahrbahn 1 mm genau gezeichnet, Boden aus dem Foto |
| `szene.py` | baut alles auf: `baue()`, `stelle(auto, ort, quer, dreh)`, `setze_licht()`, `stelle_kamera()`, `rendere()`, `kennung()` für Masken je Material |
| `licht_rechnen.py`, `licht_messen.py` | jede Lampe einzeln rechnen, dann am Foto ausgleichen, samt Tonkurve des iPhones |
| `kamerabild.py` | Belichtungsautomatik, Tonkurve, Schärfung, Rauschen |
| `situationen.py NAME …` | `abend`, `dunkel`, `tag`, `unfall`, `seitlich`; neue Fälle in `FALL` eintragen |
| `licht_vier.py` | Abend, Nacht, Tag und Dämmerung aus vier echten Aufnahmen: Stärke und Farbe je Lampe, Ergebnis `vorlage/licht-vier.json` |
| `daten.py ORDNER START ANZAHL` | Trainingsbilder mit Beschriftung: Licht, Kameralage, Autos, Lackton, Beine und Arm gewürfelt |
| `daten2.py ORDNER START ANZAHL` | wie `daten.py`, dazu Autos in fremden Farben, mehr Abflüge und Leute im Bild |
| `netz.py`, `trainiere.py`, `ausgeben.py` | das Netz, das Training, Ausgabe als ONNX für OpenCV (läuft im Cockpit ohne PyTorch) |
| `pruefe_netz.py NETZ [--zwei]`, `messlatte.py [--zwei]` | Netz und alte Erkennung auf denselben von Hand beschrifteten echten Bildern. `--zwei`: zweiter Satz aus einem anderen Rennen |
| `verfolgen.py`, `rennen_pruefen.py` | Netz + gebaute Bahn → Ort, Spur, Tempo; ganze Aufnahmen gegen die Zähllinie der Control Unit |
| `echt.py` | beschriftet echte Aufnahmen selbst, wo das Netz sicher ist (ohne die Prüfrennen) |
| `bilddienst.py`, `rennen3d.py`, `rennen3d_auswerten.py`, `fahrt_pruefen.py` | ganze Rennen mit 3D-Bildern und Prüfung gegen die wahren Orte |
| `bilddienst2.py LICHT SAAT WER` | Bilder für gemischte Spiele (`../rundenzaehler/testdaten/spielsim.py --licht abend`): beliebige Autos, bis zu zwei Leute |
| `pruefe_erkennung.py`, `tempo.py` | alte Erkennung auf gerechneten Bildern; Rechenzeit |

Aufruf: `.venv/bin/python situationen.py abend`. Nach einer Blender-Neuinstallation übersetzt der erste Lauf einige Minuten lang Grafikprogramme.

## Gemessen

- **Lage:** Mittellinie im Median 2 mm neben dem Plan, höchstens 12 mm. Diese Abweichung ist eingebaut, der Rest liegt unter 1 mm (90 %).
- **Aussehen:** Bahn, Boden und Wand weichen im Median 8 von 255 Stufen vom Foto ab, im Mittel 16. Gemessen bei halber Auflösung vor den letzten Änderungen an Scheinwerfern und Schärfung.
- **Alte Streckensuche ohne Startwert:** findet die Bahn im Foto und im 3D-Bild in je 2,9 s, die Kamerastandorte liegen 1 cm auseinander. Tageslicht 3,8 s. Im dunklen Bild findet sie nichts.
- **Alte Autoerkennung:** alle vier Autos an der richtigen Stelle, aber mehr falsche Belege auf leerer Bahn als im Foto. Sie vergleicht mit dem echten Bild der leeren Bahn.
- **Zeit auf dem M4:** 480 × 360 schnell (Eevee) 0,7 s, genau (Cycles) 3,2 s; 960 × 720 in guter Qualität 20 bis 37 s.

## Fahrsimulation mit 3D-Bildern

`../rundenzaehler/.venv/bin/python -B rennen3d.py abend 4 40 NAME --aussetzer 0`: ein ganzes Rennen über 40 Runden mit vier KI-Autos, gesehen durch diese Szene (`abend`, `nacht`, `tag`, `daemmerung`), erkannt vom Netz.
Ein Bild dauert 0,3 bis 0,5 s, ein Rennen etwa 50 min, drei gleichzeitig sind kaum langsamer. Ablage `training/fahrt/NAME`, auswerten mit `rennen3d_auswerten.py NAME`. `--aussetzer 0`: Weichen ohne lange Kontaktaussetzer.
Zum Entwickeln gibt es die schnelle Fassung ohne Bilder: `../rundenzaehler/testdaten/bahnsim.py 4 --3d funde --netz ja --runden 40`.

## Training wiederholen

Trainingsbilder, echte Aufnahmen und die Zwischenstände in `netze/` sind nicht im Repo. Das fertige Netz liegt in `../rundenzaehler/netz.onnx`.

1. `daten.py training/neu1 300000 1600` (und ein zweiter Lauf mit anderem Start): etwa 250 Bilder je Minute zu zweit.
2. `trainiere.py netze/A.pt 14 neu1 neu2`: nur gerechnete Bilder. Das allein genügte für Weiß und Rot (29 von 29), nicht für Dunkelblau (8) und Hellblau (19).
3. `echt.py netze/A.pt echt1`: echte Bilder selbst beschriften, Kontaktbogen ansehen. Dann `trainiere.py netze/B.pt 5 --weiter netze/A.pt neu1 neu2 echt1`, und beides noch einmal.
4. `pruefe_netz.py netze/B.pt`, `ausgeben.py netze/B.pt ../rundenzaehler/netz.onnx`, `../rundenzaehler/testdaten/netz_vergleich.py`.

Eine Runde dauert 30 bis 60 s, bei vollem Rechner bis 100 s.

Seit dem 28.12.2026 hat das Netz eine fünfte Karte „irgendein Auto“ (`netz.lade` erweitert alte Dateien ohne Verlust). `sechs.pt` lernte aus `bunt1`, `bunt2` (je 5000 Bilder aus `daten2.py`) und `echt3`, 14 Runden zu je etwa 220 s. `sieben.pt` lernte danach 6 Runden mit allen Sätzen weiter und läuft im Cockpit (`../rundenzaehler/netz.onnx`).

## Noch nicht wie echt

Die Autos (1 und 2 Cheetah, 5 Porsche, 6 Morgan) sind vereinfacht, ebenso Control Unit, Regler, Weichen, Baum und Menschen. In den schnellen Bildern spiegelt die Goldkugel nichts.
Die vier Lichtlagen weichen im schnellen Verfahren im Median 12 (Abend), 18 (Nacht), 25 (Tag) und 20 (Dämmerung) von 255 Stufen vom Foto ab.
