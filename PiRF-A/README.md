# PiRF A · Funkadapter für Raspberry Pi 2 Model B und 3 Model B

Stand 28.12.2026 · Für Carrera DIGITAL 132/124 Wireless+ 10111 und 10112

Ein Raspberry Pi mit einem nRF24L01+ gibt sich gegenüber dem Wireless+ Empfänger als Handregler aus, auf Wunsch als mehrere zugleich. Die Bahn bleibt elektrisch unangetastet.

| Teil | Stand |
|---|---|
| Aufbau auf dem Steckbrett, Pi 3B | in Betrieb seit 25.12.2026, siehe [Steckplan](../docs/steckplan/PiRF-Steckplan.pdf) |
| Funkprotokoll | Takt, Kanalsprünge, Gas und Weichentaste gemessen, siehe [Funkprotokoll](../docs/funkprotokoll.md) |
| Senden | vier virtuelle Regler gleichzeitig im Rennen, sechs im Trockenlauf |
| Anmelden eines neuen Reglers (Binding) | nicht nachgebaut |
| Aufsteckplatine Rev. A | nur entworfen und rechnerisch geprüft, **nie gefertigt** |
| Wireless 2.0 | anderes System, nicht vorgesehen |

## Software

Alle Programme sprechen nur mit dem eigenen Empfänger. Was sendet, steht dabei. Beim ersten Mal das Auto aufbocken.

| Datei | Läuft auf | Aufgabe | Sendet |
|---|---|---|---|
| `pirf.py` | Pi | Treiber und Selbsttest des Funkmoduls | nur Testdaten (`tx`) |
| `paar.py` | Mac | Funkstrecke zwischen zwei Pis prüfen | Testdaten |
| `lausch.py`, `zerlege.py` | Pi, Mac | unbekannte Absender mitschneiden und auswerten | nein |
| `folge.py` | Pi | dem Empfänger durch die Kanalsprünge folgen | nein |
| `regler.py` | Pi | ein virtueller Handregler (`--trocken`: ohne Senden) | ja |
| `fahrtest.py`, `ausfalltest.py`, `runde.py` | Mac | erster Fahrversuch, Ausfall des Senders, gezählte Runden | ja |
| `funkplaetze.py` | Pi | bis zu sechs virtuelle Regler für das [Renn-Cockpit](../rundenzaehler/README.md) (`--trocken`: ohne Senden) | ja |
| `sd/` | SD-Karte | Ersteinrichtung des Pi: `user-data.beispiel` mit eigenem Schlüssel als `user-data` speichern, dann `wlan.py` | nein |

Die Programme auf dem Mac nehmen das SSH-Ziel mit `--pi benutzer@name` entgegen.

Die folgenden Abschnitte beschreiben Aufbau und Prüfung der Hardware. Bebildert steht das in [PiRF-Aufbau.pdf](PiRF-Aufbau.pdf), dort noch mit dem Stand vor der ersten Messung.

## 1 · Aufbau wählen

| Variante | Pro Pi erforderlich | Geeignet für |
|---|---|---|
| Direktverkabelung | 1 Standardmodul nRF24L01+ mit 2 × 4 Stiften und Leiterbahnantenne, 8 kurze Kabel Buchse/Buchse, 10 µF und 100 nF zur lokalen Pufferung | Erster Funktionstest vor Fertigung |
| Aufsteckplatine | 1 Platine, dasselbe Funkmodul, 2 Buchsen, 2 Widerstände und 2 Kondensatoren | Wiederholbare Messungen, fester Einbau |

Im [Einkaufszettel](Stueckliste.csv) stehen die Mengen für einen und zwei Pis mit Händlerbeispielen. Die Angebote illustrieren die Bauformen. Vor einer Bestellung Abmessungen, Pins und Verfügbarkeit am konkreten Produkt prüfen. Wer die Kondensatoren für den Kabeltest direkt am Modul belässt, plant je Platine einen weiteren Satz ein. Die Drähte müssen isoliert sein und dürfen das spätere Einstecken nicht behindern. Für den ersten kurzen Registertest kann man die Leitungen direkt aufstecken. Für einen zuverlässigen Funkversuch die Abblockung gleich vorsehen. Der zweite Pi kann dauerhaft mit Kabeln betrieben werden.

Beide Pis brauchen eigene Stromversorgung, microSD und Netzwerk. Für die Funkmessung ist Ethernet zweckmäßig. Der Pi 3 kann durch sein eigenes WLAN oder Bluetooth die Energiemessung beeinflussen. Vor dem Aufbau alle Stromquellen trennen. Nur 3,3 V verwenden. Die 5-V-Anschlüsse 2 und 4 bleiben unbenutzt. Die GPIOs ausschließlich für diesen Versuch verwenden.

### Verbindungen

Von oben auf die Bauteile sehen. Am Pi liegen die USB-Buchsen rechts. Am Modul die Leiterbahnantenne nach oben orientieren. Die Stiftleiste zeigt nach unten durch die Modulplatine. Links unten an dieser Leiste ist beim vorgesehenen Modul GND, direkt darüber 3V3. Diese Lage am konkreten Modul nachprüfen. Beim Umdrehen vertauschen sich die Seiten. Ein übliches Steckbrett verbindet im Innenbereich mehrere Löcher einer Reihe miteinander. Das zweireihige Modul dort nur mit geeignetem Breakout verwenden.

| J2-Pin | Signal | J1 physisch | GPIO nach BCM |
|---:|---|---:|---|
| 1 | GND | 20 | Masse |
| 2 | VCC | 17 | 3,3 V |
| 3 | CE | 15 | 22 |
| 4 | CSN | 24 | 8 · SPI0 CE0 |
| 5 | SCK | 23 | 11 |
| 6 | MOSI | 19 | 10 |
| 7 | MISO | 21 | 9 |
| 8 | IRQ | 22 | 25 |

Auf der Platine sind zusätzlich die Massepins 6, 9, 14, 25, 30, 34 und 39 verbunden. Pin 1 von J1 bleibt offen. Der Chip-Enable-Eingang CE des Funkmoduls ist GPIO22. Der ähnlich benannte SPI-Chip-Select CE0 des Raspberry Pi steuert CSN an GPIO8. IRQ ist für den Registertest entbehrlich und wird für den vollständigen Funkstreckentest ausgewertet.

R1 hält CE mit 10 kΩ an Masse. R2 zieht CSN mit 10 kΩ an 3,3 V. C1 und C2 liegen parallel zwischen 3,3 V und GND. Die Antenne zeigt vom Raspberry Pi weg. Ein Modul mit externem Leistungsverstärker oder einem Adapter für 5 V ist für diese Schaltung nicht vorgesehen.

## 2 · Platine fertigen und prüfen

Das [KiCad-Projekt](KiCad/PiRF-A.kicad_pro) für KiCad 10 enthält Schaltplan, Layout und einen lokalen Footprint für die 2 × 4-Buchse. Deren Nummerierung folgt dem von oben betrachteten Funkmodul. Beim Bearbeiten den Ordner PiRF.pretty und fp-lib-table beibehalten. Die übrigen Bauteile stammen aus der KiCad-Standardbibliothek. Die Bezeichnung PiRF A ist eine Projektbezeichnung. Die Platine ist eine passive GPIO-Erweiterung ohne HAT-ID-EEPROM. [Schaltplan als PDF](Schaltplan.pdf).

Die Platine ragt gegenüber dem Pi am GPIO-Rand um 17 mm über. Das externe Antennenende benötigt weiteren Freiraum. Vor einer Bestellung Druckansicht auf Seite 3 bei 100 % kontrollieren. Für den Prototyp zuerst ohne Gehäuse arbeiten und eine kleine Stückzahl wählen. Die Bohrungen H1 und H2 liegen über den beiden GPIO-seitigen Befestigungslöchern. Die Unterseite der Buchse steht auf dem Kunststoff der Stiftleiste. Die nötige Länge der Abstandshalter ergibt sich aus der realen Steckerpaarung.

Dem Leiterplattenfertiger ausschließlich [PiRF-A-Gerber.zip](PiRF-A-Gerber.zip) übergeben. Im Vorschaubild beide Bohrdateien, die geschlossene Außenkontur und die getrennten Kupferlagen prüfen. Für unbestückte Fertigung FR4 mit 1,6 mm Dicke, 2 Lagen, 35 µm Kupfer, bleifreie Oberfläche nach Wahl, Lötstopp und Aufdruck auf beiden Seiten wählen. Keine Pastenschablone erforderlich.

| Merkmal | Sollwert |
|---|---|
| Außenmaß und Ecken | 65 × 27 mm, Radius 2 mm |
| Leiterbahnen und Mindestabstand | mindestens 0,25 mm Breite, 0,20 mm Kupferabstand laut Designregeln |
| Stecker | 48 durchkontaktierte Bohrungen mit 1,0 mm |
| Widerstände und Kondensatoren | 8 durchkontaktierte Bohrungen mit 0,8 mm |
| Befestigung | 2 unplattierte Bohrungen mit 2,7 mm, Abstand 58 mm |
| Fertigungsdateien | 7 RS-274X-Gerber mit X2-Attributen und 2 metrische Excellon-Dateien, absoluter gemeinsamer Ursprung |

Zuerst die passiven Bauteile, dann die beiden Buchsen montieren. Die Öffnungen J1 und J2 zeigen in entgegengesetzte Richtungen. C2 hat den Minusstreifen links und Plus rechts, wenn die Schrift auf der Oberseite richtig herum steht. Kompletten Messablauf der PDF auf Seite 3 beachten. Elektrische Messungen am leeren Funksockel vornehmen, damit die Polarität vor Einsetzen des Moduls feststeht. Vor jedem Umstecken herunterfahren und stromlos machen.

## 3 · Software einrichten

Raspberry Pi OS Lite 32 Bit eignet sich als gemeinsame Basis auch für einen frühen Pi 2. Bei vorhandenem System ist keine Neuinstallation nötig. Bei frischer Installation im Raspberry Pi Imager verschiedene Hostnamen, Benutzer und SSH-Zugang anlegen. In den Beispielen heißen die Rechner pi3.local und pi2.local, der Benutzer `benutzer`. Eigene Benutzernamen und gegebenenfalls IP-Adressen einsetzen. Bei der ersten Verbindung den SSH-Hostschlüssel prüfen. Das automatische Skript braucht Anmeldung per SSH-Schlüssel oder SSH-Agent. Die manuelle Variante funktioniert auch mit Passwort.

Auf **jedem Pi** nach der Anmeldung ausführen. Den Neustart erst bei gesicherter Arbeit durchführen. Alternativ SPI im Menü von raspi-config unter den Schnittstellen aktivieren.

```bash
sudo raspi-config nonint do_spi 0
sudo apt update
sudo apt install -y python3-spidev python3-gpiozero
sudo reboot
```

Danach auf dem jeweiligen Pi prüfen, ob der reguläre Benutzer Zugriff hat.

```bash
ls -l /dev/spidev0.0 /dev/gpiochip*
id
python3 -c 'import spidev, gpiozero'
```

Die folgenden Befehle laufen auf dem **Mac** im entpackten Ordner Software. Die Pi-Programme werden per Standardeingabe an Python übergeben. Sie legen auf den Pis keinen Dienst an. Der Mac benötigt für den Paartest Python 3.9 oder neuer und OpenSSH, keine zusätzlichen Python-Pakete.

```bash
ssh benutzer@pi3.local python3 - check < pirf.py
ssh benutzer@pi2.local python3 - check < pirf.py
python3 paar.py benutzer@pi3.local benutzer@pi2.local
python3 paar.py benutzer@pi3.local benutzer@pi2.local --alle
```

Das erste Kommando je Pi testet bei CE Low die SPI-Register mit verschiedenen Werten. Die bestätigten Bitmuster allein belegen keine echte Funkübertragung. Der Paartest startet zunächst RX und wartet auf die Bereitschaft. Dann sendet TX 200 nummerierte Pakete im Sollabstand 16 ms. Der erste Lauf verwendet 1 Mbit/s. Die Option `--alle` prüft 1 Mbit/s, 250 kbit/s und 2 Mbit/s in beiden Richtungen. Bei einem Fehler ohne empfangene Pakete hält das Programm an. Zur Fehlersuche die jeweilige Rate manuell prüfen.

Für den Test die Carrera-Bahn ausschalten und etwa einen Meter Abstand zwischen den Modulen einhalten. Als Laborformat dienen 8 Byte Nutzdaten, ein fester 5-Byte-Adresswert und eine 16-Bit-CRC. Der gemeinsame Kanal 40 liegt bei 2440 MHz. Die niedrigste nominelle Sendeleistung ist eingestellt. Es gibt keine automatische Bestätigung oder Wiederholung. Eine erfolgreiche TX-Anzeige bestätigt nur den lokalen Sendevorgang. Ziel auf der Empfangsseite ist `RX 200/200`. Bei echter Funkübertragung sind Verluste möglich. Die angezeigte Verspätung betrifft den Start der Python-Sendefunktion und sagt nichts über die genaue Lage eines Funkimpulses aus.

### Manuell in zwei Mac-Terminals

In Terminal 1 den Empfänger starten. Innerhalb von 15 Sekunden nach der Meldung `RX BEREIT` in Terminal 2 den Sender starten. Beide Befehle müssen dieselbe Rate, Kanalnummer und Anzahl verwenden.

```bash
ssh benutzer@pi2.local python3 - rx --rate 1000 --channel 40 --count 200 < pirf.py
```

```bash
ssh benutzer@pi3.local python3 - tx --rate 1000 --channel 40 --count 200 < pirf.py
```

### Umgebung passiv vergleichen

Die beiden folgenden Befehle einzeln mit ausgeschalteter bzw. eingeschalteter Bahn ausführen, ohne parallelen Paartest. Für eine dritte Messung einen gekoppelten Originalregler einschalten. Während der Versuche keine Autos auf die Schiene setzen.

```bash
ssh benutzer@pi3.local python3 - scan --rounds 500 < pirf.py > aus.csv
ssh benutzer@pi3.local python3 - scan --rounds 500 < pirf.py > ein.csv
ssh benutzer@pi3.local python3 - scan --rounds 500 < pirf.py > regler.csv
```

Der Scan aktiviert ausschließlich den Empfang mit ausgeschaltetem Auto-ACK. Er besucht die 32 geraden Kanäle 10 bis 72 in wechselnder Reihenfolge. Die Spalte RPD_hits zählt Abtastungen über der Schwelle des Empfängers, nominell etwa −64 dBm. Das Verhältnis RPD_hits/samples vergleicht Energiebeobachtungen je Kanal. WLAN, Bluetooth und andere Geräte können die Messung beeinflussen. Bei kurzen, springenden Sendungen sind auch Nullwerte möglich. Die Werte enthalten weder Paketadressen noch Nutzdaten.

## 4 · Fehler eingrenzen

| Symptom | Nächster Test |
|---|---|
| Keine SSH-Verbindung | Benutzer, Hostnamen und Ethernet prüfen. Bei BatchMode zuerst den direkten SSH-Zugang mit Schlüssel testen. |
| Kein spidev0.0 | SPI aktivieren, neu starten, konkurrierende Overlays und Rechte kontrollieren. |
| Zugriff verweigert | Zugehörigkeit zu spi und gpio prüfen. Nach einer Gruppenänderung neu anmelden. |
| SPI-Fehler, 00 oder FF | Ausschalten, Spannung und Ausrichtung kontrollieren. MOSI, MISO, Pin 24 und Masse durchmessen. Leitungen kürzen. |
| Nur 250 kbit/s fällt aus | Plus-Version und Modulqualität prüfen. Registertest und tatsächliche Funkdaten getrennt bewerten. |
| Kein TX_DS | CE an GPIO22 auf Pin 15 prüfen. CSN muss an Pin 24 liegen. |
| Pakete vorhanden, kein IRQ | J2.8 muss mit dem physischen Pin 22, also GPIO25 verbunden sein. |
| RX verliert Pakete | Beide Seiten vertauschen. 3,3 V, Abblockung, Abstand und Kanal prüfen. Zum Vergleich einen anderen geraden Labor-Kanal probieren. |
| Programm endet mit Code 3 | Mindestens ein Testpaket fehlt. 0 bedeutet vollständiger Lauf, 2 bedeutet Bedien- oder Hardwarefehler. |

## 5 · Prüfnachweise und Grenzen

KiCad 10.0.8 führte ERC, DRC und den Schaltplanabgleich durch. Die Prüfberichte einschließlich der aktiven Standardausnahmen liegen im Verzeichnis Tests. Ein zusätzlicher Test vergleicht die Padattribute und Bohrdaten des Fertigungsarchivs mit den vorgesehenen Pinpositionen. Die Softwaretests verwenden simulierte SPI- und GPIO-Geräte. Der Ablaufversuch ersetzt SSH durch lokale Prozesse und den Funkweg durch eine Datei. Alle darin angegebenen Zeiten gehören zum Testrechner. Für eine Wiederholung aus dem Projektverzeichnis folgende Kommandos verwenden.

```bash
python3 Tests/fertigung.py
(cd Software && python3 -B -m unittest -v)
python3 -B Tests/ablauf.py
kicad-cli sch erc KiCad/PiRF-A.kicad_sch
kicad-cli pcb drc --refill-zones --schematic-parity KiCad/PiRF-A.kicad_pcb
```

**Seit dem 25.12.2026 geklärt:** Datenrate, Adresse, Paketformat und Kanalvorschau sind an der eigenen Anlage gemessen. Ein teures Messgerät war dafür nicht nötig, das Funkmodul selbst hat mitgehört. Linux auf dem Pi ist pünktlich genug: Im Trockenlauf mit sechs Plätzen lag die größte Verspätung bei 43 µs. Verstummt der Sender, bleiben die Räder gleich stehen. Offen bleiben der Bindevorgang und die Frage, ob andere Empfänger dieselbe Adresse benutzen.

## Technische Quellen

- [Mechanik des Raspberry Pi 3B](https://pip-assets.raspberrypi.com/categories/520-raspberry-pi-3-model-b/documents/RP-008335-DS-1-raspberry-pi-3-b-mechanical-drawing.pdf) und [Schaltung des Pi 2B](https://pip-assets.raspberrypi.com/categories/506-raspberry-pi-2-model-b/documents/RP-008327-DS-1-raspberry-pi-2-b-reduced-schematics.pdf)
- [Raspberry Pi GPIO und SPI0](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) und [Konfiguration](https://www.raspberrypi.com/documentation/computers/configuration.html)
- [Modulansicht oben und unten](https://www.arduino-direct.com/docs/nRF24L01-Modules-connection-diagram.pdf), [RF24-Beispielverdrahtung](https://rf24.readthedocs.io/en/v1.5.0/md_docs_2rpi__general.html) und [Nordic nRF24L01+ Datenblatt](https://cdn.sparkfun.com/assets/3/d/8/5/1/nRF24L01P_Product_Specification_1_0.pdf), Kapitel 6 bis 9
- [Handregler 20010111, TÜV Rheinland 14031101 002](https://fccid.io/YFA200201210111/Test-Report/test-report-1977150), Seite 8, und [Empfänger 20010112, TÜV Rheinland 14031380 001](https://fccid.io/YFA200201210112/Test-Report/Test-Report-1826387), Seiten 9 bis 10
- [GPIO Zero](https://gpiozero.readthedocs.io/en/stable/api_input.html) und [Python spidev](https://pypi.org/project/spidev/)
