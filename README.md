# carrera-ai: KI-Gegner für die Carrera-Bahn

Ein iPhone schaut auf eine Carrera DIGITAL 132, ein MacBook erkennt die Autos und fährt bis zu vier davon selbst. Gas und Weichentaste
gehen per Funk an die Bahn: Ein Raspberry Pi mit einem nRF24L01+ gibt sich gegenüber dem Wireless+ Empfänger als Handregler aus. An der
Bahn selbst wird nichts umgebaut.

![Links das Foto der echten Bahn, rechts dieselbe Szene in Blender gerechnet](bahn3d/bilder/echt-gegen-3d.png)

*Links die echte Bahn, rechts ihr Nachbau in Blender. An solchen Bildern hat das neuronale Netz gelernt, die Autos zu erkennen.*

**In English:** An iPhone watches a Carrera DIGITAL 132 slot car track, a MacBook tracks the cars and drives up to four of them. Throttle
and lane-change commands are sent over the air by a Raspberry Pi with an nRF24L01+ that emulates several Carrera Wireless+ hand
controllers at once. The measured radio protocol is documented in [docs/funkprotokoll.md](docs/funkprotokoll.md) (German).

## So hängt alles zusammen

```text
iPhone (Kamera) → MacBook (Autos erkennen, Gas und Spur entscheiden) → WLAN → Raspberry Pi + nRF24L01+ → Funk → Wireless+ Empfänger → Autos
                        ↑                                                                                                            |
                        └──────────────────── Control Unit meldet jede Überfahrt an der Ziellinie (USB oder Bluetooth) ──────────────┘
```

Das neuronale Netz sagt nur, wo welches Auto ist. Gas, Bremse und Spurwechsel folgen Regeln: Tempoprofil aus dem Streckenplan, Abstand,
Überholen an Weichen.

## Stand (28.12.2026)

| Was | Ergebnis an der echten Bahn |
|---|---|
| Virtuelle Handregler | vier gleichzeitig im Rennen, bis zu sechs im Trockenlauf |
| Vier KI-Autos, 40 Runden | alle im Ziel |
| Beste KI-Runde | 5,39 s (Ghostcar: 6,79 s, Mensch: 4,49 s) |
| Mensch gegen KI | die KI hat ein Rennen über 20 Runden gewonnen, über 40 Runden noch keines |

Alles ist an **einer** Bahn mit **einem** Empfänger entstanden. Ob die Funkadresse bei anderen Empfängern gleich ist, ist offen. Das Netz kennt
vier bestimmte Autos und dieses eine Zimmer, für eine andere Bahn muss es neu lernen.

## Ohne Bahn ausprobieren

**Simulation im Browser** (acht Strecken, bis zu fünf KI-Autos, simulierte Kamera):

```sh
cd sim && python3 -m http.server 8931     # dann http://127.0.0.1:8931/ öffnen
```

**Renn-Cockpit mit erfundenen Autos** (macOS, Python 3.14):

```sh
git clone --recurse-submodules https://github.com/ingo-eichhorst/carrera-ai.git
cd carrera-ai/rundenzaehler
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python -e ./carreralib bleak pyserial numpy opencv-python-headless
.venv/bin/python cockpit.py --demo        # dann http://127.0.0.1:8132/ öffnen
```

## Mit echter Bahn

1. Raspberry Pi 3B und Funkmodul verkabeln: [Steckplan](docs/steckplan/PiRF-Steckplan.pdf), Hinweise und Prüfungen in [PiRF-A](PiRF-A/README.md).
2. Zuerst nur zuhören (`folge.py`), dann mit **aufgebocktem** Auto senden (`fahrtest.py`). Reihenfolge und Grenzen stehen im [Funkprotokoll](docs/funkprotokoll.md).
3. Cockpit starten: `.venv/bin/python cockpit.py --netz --pi benutzer@mein-pi.local`. Alles Weitere steht in [rundenzaehler/README.md](rundenzaehler/README.md).

Für die Kamera braucht es ein iPhone am selben Apple-Account und `ffmpeg`. Gesendet wird mit der kleinsten Leistung und nur in Zeitfenstern, in
denen kein echter Handregler funkt. Bleiben Befehle aus, geht das Gas auf null.

## Ordner

| Pfad | Inhalt |
|---|---|
| [`PiRF-A/`](PiRF-A/README.md) | Funk: Software für den Pi, Messungen, Entwurf einer Aufsteckplatine (KiCad, Gerber) |
| [`rundenzaehler/`](rundenzaehler/README.md) | Renn-Cockpit im Browser, Kameraverfolgung, KI-Fahrer, Netz (`netz.onnx`), Fahrsimulation, Tests |
| [`bahn3d/`](bahn3d/README.md) | Bahn und Zimmer in Blender, Trainingsbilder, Training des Netzes |
| [`sim/`](sim/README.md) | erste 3D-Simulation im Browser |
| [`strecken/softyroyal/`](strecken/softyroyal/LIESMICH.md) | Streckenpläne für den Softy-Bahnplaner und ihre Umrechnung |
| [`docs/`](docs/) | Funkprotokoll, Recherche zu Wireless+, Steckplan |

Nicht im Repo sind die Kameraaufnahmen, die Trainingsbilder und die Rundenlisten, weil sie eine Wohnung und Mitspieler zeigen. Prüfungen, die
Aufnahmen brauchen (`testaufnahmen.py`, `bahn3d/pruefe_netz.py`), laufen deshalb erst mit eigenen.

## Vorgänger und Bausteine

- **dtm541** hat 2015 einen Arduino mit Pistolenregler direkt mit dem Wireless+ Empfänger sprechen lassen: [Video](https://www.youtube.com/watch?v=VciNq6-L96M), [GitHub](https://github.com/dtm541/Arduino-Hacking-Carrera-Wireless-). Ein Paketformat ist dort nicht veröffentlicht.
- **[Laser Drift](https://github.com/buntine/laser-drift)** (2017) steuert Autos vom Rechner aus über die älteren Infrarotregler.
- **[Hasso-Plattner-Institut](https://osm.hpi.de/carrera/)**: Adapter, über die ein PC alle sechs Autos per Kabel an der Control Unit steuert.
- **[carrera-control](https://github.com/maximkrebs/carrera-control)** (2026) fährt ein Auto nach Kamerabild, ebenfalls per Kabel an der Control Unit.
- **[carreralib](https://github.com/tkem/carreralib)** von Thomas Kemmer (MIT) liest die Control Unit und ist hier als Submodul eingebunden.
- Schriften im Cockpit: Shrikhand und Sofia Sans Extra Condensed (SIL Open Font License).

Geschrieben haben den Code zum größten Teil Claude Code und zum kleineren Codex, nach Vorgaben von [Ingo Eichhorst](https://github.com/ingo-eichhorst).

## Lizenz

[MIT](LICENSE). Ausgenommen sind die Schriften in `rundenzaehler/web/schriften/` (SIL Open Font License) und das Submodul carreralib (eigene MIT-Lizenz von Thomas Kemmer).

Dies ist ein privates Bastelprojekt. Mit Carrera hat es nichts zu tun, Carrera und Wireless+ sind Marken ihrer Inhaber.
