# Carrera Wireless+ · Funkprotokoll (eigene Messung)

Stand 25.12.2026, gemessen an der eigenen Bahn mit nRF24L01+ am Raspberry Pi 3 (`pirf1`). Zwei Regler waren aktiv.

## Gemessen

| Größe | Wert |
|---|---|
| Datenrate | 250 kbit/s |
| Format | einfaches ShockBurst ohne Steuerfeld, CRC-16, keine Bestätigung nötig zum Mitlesen |
| Adresse in der Luft | `88 0f 4e` (als 3-Byte-Adresse; im Register umgekehrt), Empfänger und beide Regler gleich |
| Inhalt | 10 Byte |
| Takt | ein Beacon alle 16 ms, danach wechselt der Kanal |
| Kanäle | gerade Werte von 10 bis 72 (2410–2472 MHz) |

| Paket | Byte 0–2 | Byte 3–6 | Byte 7 | Byte 8–9 |
|---|---|---|---|---|
| Beacon (Empfänger) | `53 54 07` | die nächsten vier Kanäle | Quersumme der Bytes 2–6 | `00 00` |
| Regler | `53 52 07` | Nummer, Gasstufe 0–15, Taste (`01` = los, `00` = gedrückt), Gas fein 0–127 | Quersumme der Bytes 2–6 | `00 00` |

Mitschnitt über 20 s mit `folge.py`: 3486 Pakete, alle mit richtiger Quersumme. Die Kanalvorschau stimmte 1163 von 1163 Mal,
32 Beacons (knapp 3 %) wurden verpasst. Abstand zum Beacon (Median, Empfang bis Empfang): Regler-Nummer 0 nach 2,93 ms, Nummer 4 nach 11,00 ms.

- Nummer = Fahreradresse − 1 (Fahrer 1 und 5 waren an, vom Nutzer bestätigt). Die 8 ms Abstand passen zu den 2-ms-Zeitfenstern im TÜV-Bericht.
- Gasstufe = Gas fein geteilt durch 8, abgerundet. `regler.py` baut jedes aufgenommene Reglerpaket bytegenau nach (Test in `test_regler.py`).
- Mitschnitt `2026-12-25-folge-gas-taste.txt`: Gas langsam bis Anschlag, 5× Taste ohne Gas, 3× Taste bei Vollgas, alles eindeutig zu sehen.
- Ein unbenutzter Regler verstummt. Beim Aufwachen sendet er sofort normale Reglerpakete, ein anderer Pakettyp war dabei nicht zu sehen.

## Senden

Am 25.12.2026 um 17:47 hat `regler.py` erstmals ein Auto bewegt: als Fahrer 5, aufgebockt, zweimal von Gas 0 bis Stufe 5, vom Nutzer
gesehen. 1006 Pakete, alle im Zeitfenster, kleinste Sendeleistung (−18 dBm). Der echte Regler von Fahrer 5 war am Empfänger angemeldet
und schlief. Eine eigene Anmeldung des virtuellen Reglers war nicht nötig.

Um 17:54 folgten zwei Runden auf der Bahn mit `runde.py`, Fahrer 5, Gasstufe 5: 14,742 s ohne Weichentaste und 13,206 s mit Taste von
der Zähllinie bis 62 % der Runde. Das Renn-Cockpit hat beide gezählt. Der Spurwechsel an den Doppelweichen hat geklappt
(vom Nutzer gesehen, die Control Unit meldet keine Spur).

Ausfalltest um 17:58 (`ausfalltest.py`, aufgebockt, Gasstufe 5): Verstummt der Sender mitten in der Fahrt, bleiben die Räder gleich
stehen (vom Nutzer gesehen).

`funkplaetze.py` bedient bis zu sechs Plätze zugleich, für Handy und KI im Renn-Cockpit. Trockenlauf am 25.12.2026 mit sechs Plätzen über
30 s: größte Verspätung 43 µs, kein Paket ausgelassen, eine WLAN-Lücke über 0,2 s. Seit dem 28.12.2026 fahren
damit vier KI-Autos gleichzeitig ganze Rennen über 40 Runden.

## Offen

- Ist die Adresse je Empfänger verschieden, und wie läuft das Anmelden (Binding)?
- Nimmt der Empfänger auch eine Fahrernummer an, für die nie ein echter Regler angemeldet war?

## Werkzeuge

`PiRF-A/Software/`: `lausch.py` (unbekannte Absender, läuft auf dem Pi), `zerlege.py` (Auswertung am Mac), `folge.py` (folgt den Kanälen,
läuft auf dem Pi), `regler.py` (virtueller Handregler, sendet; mit `--trocken` nicht), `fahrtest.py` (Fahrversuch vom Mac aus), `runde.py` (Testrunden, gezählt über das Cockpit), `funkplaetze.py` (bis zu sechs virtuelle Regler für das Cockpit, läuft auf dem Pi, sendet). Mitschnitte: `PiRF-A/Messungen/`.
