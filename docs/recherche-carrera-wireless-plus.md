# Carrera Wireless+ vom Mac aus steuern

> **Hinweis:** Frühe Recherche-Phase (USB-Adapter mit Raspberry Pi Pico). Der aktuelle Ansatz nutzt Raspberry Pi 3B/2B, siehe [../PiRF-A/README.md](../PiRF-A/README.md). Teileliste und Preise hier sind überholt; Das damals offene Paketformat ist inzwischen gemessen, siehe [funkprotokoll.md](funkprotokoll.md).

**Versuchsplan für DIGITAL 132/124 · 17. Dezember 2026**

Ziel ist ein USB-Funkadapter, den der Carrera-Empfänger wie einen zusätzlichen Handregler behandelt. Die Bahn, die Control Unit und die vorhandenen Regler bleiben unverändert. Die Untersuchung bezieht sich auf Wireless+ der Baureihen 10111 und 10112. Wireless 2.0 ist ein anderes System.

**Stand der Recherche.** Die Funkhardware und die zeitliche Abfolge sind für die geprüften Geräte von 2012 und 2013 belegt. Das konkrete Paketformat und die Kopplung sind offen. Die vorgeschlagene Schaltung ist ein Versuchsaufbau. Ich habe den Aufbau noch nicht an einer realen Bahn getestet. Vor einer Bestellung die Teilenummern am eigenen Set abgleichen.

## Was bereits dokumentiert ist

Auf den Platinenfotos der US-Zulassung ist auf beiden Seiten die Chipfamilie Nordic nRF24LE1 zu erkennen. Laut Nordic verwendet dieser Baustein den gleichen Funkteil wie der nRF24L01+. Beim Original läuft die Kommunikation zwischen Prozessor und Funkteil intern. Ein externer Logikanalysator an den Kontakten des Handreglers bietet deshalb keinen einfachen Zugriff auf diesen Datenverkehr.

| Beobachtung | Konsequenz für die Entwicklung |
|---|---|
| Der Empfänger sendet alle 16 ms ein Synchronisationspaket, auch Beacon genannt. | Der Pico muss zuhören und sich am Empfänger orientieren. Pro Adresse ergeben sich rechnerisch 62,5 Antwortfenster pro Sekunde. |
| Der Beacon nennt die nächsten vier Frequenzsprünge. | Sobald wir diese Felder verstehen, können wir den Kanalwechseln folgen. Der Empfänger wählt die Frequenzen nach dem Zufallsprinzip. |
| 32 Mittenfrequenzen von 2410 bis 2472 MHz in 2-MHz-Schritten, GFSK | Beim nRF24L01+ entsprechen diese Frequenzen den geraden Registerwerten für `RF_CH` von 10 bis 72. Die Reihenfolge ist offen. |
| Ein Regler meldet Gasstellung und Weichentaste in seinem Zeitfenster. | Bremsen beim Loslassen und die programmierte Bremswirkung getrennt behandeln. Die Auflösung der Funkdaten muss gemessen werden. |
| Der Prüfbericht nennt für den Regler 0,566 ms und für den Empfänger 0,570 ms je gemessenem Sendeimpuls. | 250 kbit/s als erste Hypothese prüfen. Auch 1 und 2 Mbit/s testen. Impulsdauer und Länge eines einzelnen Datenpakets können sich unterscheiden. |

### Timing laut TÜV Rheinland

| Fahreradresse | 1 | 2 | 3 | 4 | 5 | 6 | Nächster Beacon |
|---|---:|---:|---:|---:|---:|---:|---:|
| Versatz zum Beacon | +2 ms | +4 ms | +6 ms | +8 ms | +10 ms | +12 ms | +16 ms |

Der exakte Zeitbezug zum Anfang oder Ende des Beacons muss am Original geprüft werden. Der Empfangsinterrupt des Funkmoduls kommt nach dem Paketempfang. Beim Wechsel in den Sendemodus sind zusätzlich bis zu 130 µs Anlaufzeit einzuplanen. Den Zeitversatz für die Firmware erst nach einer Vergleichsmessung festlegen.

## Teile für einen Adapter

Preisbeispiele inkl. MwSt. für Deutschland. Bei vorhandener Bahn mit Wireless+ reicht für die Referenzmessung ein funktionierendes Paar aus Handregler und Empfänger.

| Händler | Teil | Preis |
|---|---|---:|
| BerryBase | [Raspberry Pi Pico H mit verlöteten Stiftleisten, RP2040](https://www.berrybase.de/raspberry-pi-pico-rp2040-mikrocontroller-board-mit-headern) | 5,50 € |
| BerryBase | [USB-C auf Micro-B, 20 cm, Datenkabel](https://www.berrybase.de/usb-2.0-kabel-c-stecker-micro-b-2.0-stecker-schwarz/laenge-0-20m) | 3,10 € |
| BerryBase | [10-µF-Elko](https://www.berrybase.de/elektrolytkondensator-10-f-50v-1050c-1-radial-tht) | 0,08 € |
| komputer.de | [nRF24L01+-kompatibles Modul EF03065](https://www.komputer.de/zen/index.php?language=de&main_page=product_info&products_id=331) | 1,00 € |
| komputer.de | [10 Jumperkabel Buchse auf Buchse, 10 cm](https://www.komputer.de/zen/index.php?language=de&main_page=product_info&products_id=680) | 0,20 € |
| | **Material für einen Aufbau** | **9,88 €** |
| | [BerryBase DHL](https://www.berrybase.de/versand-und-zahlungsbedingungen) und [komputer.de](https://www.komputer.de/zen/index.php?language=de&main_page=shippinginfo) | 4,95 € + 3,50 € |
| | **Ein Aufbau inkl. Versand** | **18,33 €** |
| | **Zwei vollständige Aufbauten bei gemeinsamer Bestellung je Händler** | **28,21 €** |

Der zweite Aufbau dient als Gegenstelle für kontrollierte Funktionstests. Das günstige Modul ist als kompatibel gelistet. Die Leistungsangaben auf der Händlerseite passen nicht zum dort verlinkten [Schaltplan](https://www.komputer.de/wordpress/wp-content/uploads/2015/03/SCH_IM120606002_nRF24L01_module.pdf) ohne externen Verstärker. Am gelieferten Exemplar die Unterstützung aller drei Datenraten prüfen. Ein weiteres Beispiel für das gesuchte Standardmodul mit 2×4 Stiften und Leiterbahnantenne gibt es bei [Botland](https://botland.de/funkmodule/1687-funkmodul-nrf24l01-24-ghz-tht-transceiver-schwarz-5903351242721.html). Für eine erste Messung unbekannter Pakete zusätzlich ein 2,4-GHz-fähiges Software Defined Radio (SDR) mit passender Antenne ausleihen. Dessen Kosten sind in der Tabelle nicht enthalten.

## Verdrahtung des Prototyps

Bei abgezogenem USB-Kabel verbinden. Die Beschriftung am Funkmodul hat Vorrang vor der üblichen Pinreihenfolge. Den Kondensator möglichst dicht am Funkmodul mit Plus an VCC und Minus an GND anschließen. Für einen festen Sitz kann man ihn an die Versorgungspins löten. Nur 3,3 V an VCC anlegen.

| Funkmodul | Pico H | Physischer Pico-Pin |
|---|---|---:|
| 1 · GND | GND | 23 |
| 2 · VCC | 3V3 OUT | 36 |
| 3 · CE | GP20 | 26 |
| 4 · CSN | GP17 | 22 |
| 5 · SCK | GP18 | 24 |
| 6 · MOSI | GP19 / SPI0 TX | 25 |
| 7 · MISO | GP16 / SPI0 RX | 21 |
| 8 · IRQ | GP21 | 27 |

Die Belegung ist ein Vorschlag. CE, CSN und IRQ in der Firmware entsprechend festlegen. Der Pico wird vom Mac über USB versorgt. Es gibt keine Kabelverbindung zwischen Adapter und Bahn.

## Messplan und Erfolgskriterien

1. **Hardware prüfen.** Revisionsnummern von Originalregler und Empfänger notieren. Bei zwei Adaptern zuerst bekannte Testdaten zwischen den beiden eigenen Aufbauten austauschen. Die drei Datenraten getrennt prüfen.
2. **Den Originalempfänger identifizieren.** Mit einem geliehenen SDR zunächst einen Teilbereich um einen bekannten Kanal aufzeichnen. Messungen bei ausgeschalteter Bahn, eingeschaltetem Empfänger und angeschaltetem Regler vergleichen. Ein HackRF One erfasst mit bis zu 20 MS/s jeweils einen Ausschnitt der 62 MHz zwischen den äußeren Kanalmitten. Auf einem festen Kanal sind wegen der Frequenzsprünge Lücken zu erwarten. Bei gleichmäßiger Verteilung wären es im Mittel knapp zwei Beacons pro Sekunde und Kanal.
3. **Auf der eigenen Bahn Referenzdaten aufnehmen.** Bei identischer Adresse erst Leerlauf, dann mehrere feste Gasstellungen und jeweils die Weichentaste einzeln aufzeichnen. Danach den regulären Bindevorgang am eigenen Empfänger separat erfassen. Beim Wiederholen nur eine Größe ändern. Während der Aufnahme keine Autos auf die Schiene setzen.
4. **Das Paketformat prüfen.** Datenrate, Adresslänge, Prüfsummenverfahren, Nutzdatenlänge und mögliche Bestätigungen je Richtung ermitteln. Die Fahreradresse 1–6 und die Funkadresse getrennt betrachten. Aufnahmen zurückhalten, an denen sich die Zuordnung unabhängig prüfen lässt.
5. **Dem Empfänger folgen.** Zuerst nur empfangen. Aus einem Beacon die folgenden Kanäle ableiten und durch den Empfang der nächsten Beacons verifizieren. Als Testziel 1.000 aufeinanderfolgende Zyklen (16 Sekunden) protokollieren und sämtliche Aussetzer zählen. Eine erfolgreiche Neu-Synchronisierung nach einem Aussetzer separat prüfen.
6. **Einen eigenen Regler anmelden.** Nur eine freie Fahreradresse am eigenen Empfänger verwenden. Zuerst bei Gas null prüfen, ob der reguläre Bindevorgang und die Weichentaste funktionieren. Erst danach mit einem Fahrzeug bei niedriger Fahrstufe starten. Verbindungsverlust, Neustart und Ausfall des Mac-Prozesses testen.

### Aufgabenteilung

- **Mac** berechnet Fahrbefehle und sendet über USB-CDC die letzte gewünschte Stellung, den Tastenzustand und eine laufende Nummer. Den Sollwert unabhängig von Änderungen zyklisch erneuern.
- **Pico** verarbeitet Beacons, hält die Uhr für die Antwortfenster und steuert den Kanalwechsel. Als ersten Vorschlag nach 100 ms ohne frischen Mac-Befehl bei bestehender Synchronisation Gas null und Taste aus senden. Bei verlorener Funksynchronisation keine veralteten Befehle senden. Das reale Verhalten der Bahn bei Funkverlust ist separat zu testen.
- **Messgerät** wird für die Bestimmung unbekannter Funkparameter gebraucht. Der nRF24L01+ prüft im normalen Empfangsmodus die Paketadresse. Eine bloße Anzeige von Funkenergie liefert weder Adresse noch Nutzdaten.

## Primärquellen und Werkzeuge

- [Handregler, Innenfotos 2012](https://fccid.io/YFA200201210111/Internal-Photos/Int-Photos-1826360) und [Revision 2013](https://fccid.io/YFA200201210111/Internal-Photos/internal-photos-1977149), jeweils zweite Bildseite. [Empfänger, Innenfotos 2013](https://fccid.io/YFA200201210112/Internal-Photos/internal-photos-1979397), zweite Bildseite.
- [TÜV Rheinland 14031101 001](https://fccid.io/YFA200201210111/Test-Report/Test-Report-1826361), S. 7–8, und [14031101 002](https://fccid.io/YFA200201210111/Test-Report/test-report-1977150), S. 4–5 und 8. Auf Seite 8 steht unter „Hopping sequence“ die entscheidende Beschreibung.
- [TÜV Rheinland 14031380 001](https://fccid.io/YFA200201210112/Test-Report/Test-Report-1826387), S. 9–10, und [14031380 002](https://fccid.io/YFA200201210112/Test-Report/test-report-1979398), S. 4, zum Empfänger.
- [Carrera Wireless+ Set Duo 10109](https://backend.carrera-revell-toys.com/var/assets/_default_upload_bucket/20010109_Digi124-132_Wireless_WEB_GB-US.pdf), Abschnitt „Binding process“.
- Nordic Semiconductor [nRF24LE1, Kap. 3](https://www.mouser.com/datasheet/2/297/nRF24LE1_Product_Specification_rev1_6-6439.pdf) und [nRF24L01+, Kap. 6–7](https://docs-be.nordicsemi.com/bundle/nRF24L01P_PS_v1.0/raw/resource/enus/nRF24L01P_PS_v1.0.pdf).
- [Pico-Pinout](https://datasheets.raspberrypi.com/pico/Pico-R3-A4-Pinout.pdf), [SPI0 im Pico SDK](https://github.com/raspberrypi/pico-sdk/blob/master/src/boards/include/boards/pico.h), [USB-CDC im Pico SDK](https://www.raspberrypi.com/documentation/pico-sdk/runtime.html), [RF24-Pinbelegung](https://rf24.readthedocs.io/en/latest/) und [RF24 für Pico SDK](https://rf24.readthedocs.io/en/v1.5.0/md_docs_2pico__sdk.html).
- [HackRF One](https://greatscottgadgets.com/hackrf/one/) und [HackRF-Werkzeuge für Apple Silicon](https://formulae.brew.sh/formula/hackrf). Als Referenz für die Auswertung bietet sich [gr-nrf24-sniffer](https://github.com/kittennbfive/gr-nrf24-sniffer) an. Der Autor unterstützt Linux. Eine macOS-Portierung oder eine getrennte Auswertung der Messdaten ist einzuplanen.
