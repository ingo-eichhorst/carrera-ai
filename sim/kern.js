/* Carrera-KI-Simulation · Kern
   Strecken, Fahrphysik, Adapter (BLE → Funk), Bildauswertung, Kalibrierung, Verfolgung und Regler.
   Reines JavaScript ohne Abhängigkeiten: läuft im Browser (window.Kern) und in Node (require).
   Die 3D-Darstellung und das Kamerabild liegen in szene.js. */
(function (root) {
  'use strict';

  // ---------- Parameter (Maßstab 1:32, Meter und Sekunden) ----------
  const P = {
    LANE: 0.05,     // Spurmitte zu Bahnmitte; Carrera 132: ca. 10 cm Spurabstand
    HALF: 0.1,      // halbe Bahnbreite
    CAR_LEN: 0.135, // Fahrzeuglänge
    CAR_H: 0.025,   // Höhe der sichtbaren Karosserie über der Fahrbahn
    V_TOP: 3.4,     // Geschwindigkeit bei Gasstufe 15
    TAU_A: 0.7,     // Zeitkonstante beim Beschleunigen
    TAU_B: 0.22,    // Zeitkonstante beim Bremsen (Gas weg = Motorbremse)
    BEACON: 0.016,  // Funkrahmen der Bahn: alle 16 ms ein Beacon
    FAILSAFE: 0.1,  // Adapter: ohne frischen Befehl nach 100 ms Gas 0
    SWL: 0.4,       // Länge einer Weiche
    LEVELS: 15,     // Carrera Digital: Fahrstufen 0–15
    READOUT: 1 / 60, // Belichtung und Auslesen eines Bildes
    CTRL_DT: 1 / 60, // Regeltakt auf dem Telefon (unabhängig von der Bildrate)
    BRIDGE_H: 0.08, // Fahrbahnhöhe auf der Brücke
    BLIND: 3.0,     // so lange gilt eine Spur ohne Bild (außerhalb bekannter Tunnel)
    TUNNEL: 10.0,   // in einem bekannten Tunnel (Sichtbarkeitskarte) gilt sie bis zu 10 s
    TUN_RISK: 0.8,  // im Tunnel fährt die KI blind nach Modell, mit höchstens 80 % der Haftgrenze
    CRAWL: 4,       // Gasstufe für Blindfahrt (überall unter der Haftgrenze)
    // Rennleitung: Abflug erkennen, Rennen über die Control Unit stoppen, nach dem Einsetzen mit der Startampel weiter
    CU_LAT: 0.05,   // Befehl und Status zur Control Unit (Bluetooth)
    AMPEL_DT: 1.0,  // Startampel: jede Sekunde ein weiteres rotes Licht, nach dem fünften gehen alle aus
    GONE_N: 3,      // Abflug: Auto fehlt in mindestens so vielen Bildern hintereinander ...
    GONE_T: 0.12,   // ... und mindestens so lange, obwohl es laut Sichtbarkeitskarte zu sehen sein müsste
    BACK_T: 0.6,    // eingesetztes Auto: so lange ruhig auf der Bahn gesehen, bevor die Ampel startet
    REACT: 0.25,    // Reaktionszeit der Menschen am Regler, wenn die Ampel ausgeht
    LOST: 12,       // Auto ohne Spur so lange nicht gesehen: gilt als abgeflogen
    STAND_T: 0.5,   // Rennleitung: so lange steht ein gesehenes Auto im laufenden Rennen, dann gilt es als abgeflogen
    RL_WAIT: 15,    // gestopptes Rennen: wird ein Auto so lange nicht gefunden, geht es ohne Bestätigung weiter
    CRASH_DV: 0.9,  // Auffahrunfall: ab dieser Differenzgeschwindigkeit fliegt der Vordermann ab
    // Tankmodus der Control Unit (Werte angenommen, nicht gemessen): Tank 0–15 wie in der CU, Verbrauch je Sekunde
    // bei Vollgas (anteilig zum Gas), Tanken nur stehend in der Boxengasse, mit leerem Tank höchstens Gasstufe 5
    FUEL_MAX: 15,
    FUEL_USE: 0.375, // voller Tank reicht 40 s Vollgas
    REFUEL: 3,       // Stufen je Sekunde: von leer auf voll in 5 s
    EMPTY_GAS: 5,
    OPP_PIT: 3,      // Gegner fahren mit so viel Rest im Tank in die Box
    CU_DT: 0.05,     // so oft fragt die App den Status der CU ab (Tank, wer in der Boxengasse ist)
  };

  // ---------- Strecken ----------
  // Bogen: { r, deg } (positiv = Drehung zu wachsendem Winkel in x/z), Gerade: { len }.
  // 'A' und 'C' werden so berechnet, dass sich die Strecke schließt.
  const ST = 0.345, R1 = 0.3, R2 = 0.5; // Carrera: Gerade 345 mm, Radius 1 und 2 (Bahnmitte)
  const TRACKS = {
    kurs: {
      name: 'Kurs mit Schikane', table: [4.3, 2.1],
      layout: [
        { len: 'A' }, { r: 0.45, deg: 90 }, { len: 'C' }, { r: 0.3, deg: 90 }, { len: 0.45 },
        { r: 0.3, deg: 70 }, { len: 0.3 }, { r: 0.3, deg: -140 }, { len: 0.3 }, { r: 0.3, deg: 70 },
        { len: 0.9 }, { r: 0.45, deg: 90 }, { len: 0.35 }, { r: 0.45, deg: 90 },
      ],
      // Weichen: Segment, Anteil der Segmentlänge, from = Spur, von der aus gewechselt werden kann (null = beide)
      switches: [{ seg: 0, f: 0.3, from: null }, { seg: 10, f: 0.25, from: null }],
      ramps: [],
    },
    // Nach dem Plan 2,60 × 1,50 m: Start-Ziel unten, Steilkurve links (Radius 2), oben die Gerade mit
    // Doppelweiche, rechts eine 240°-Schleife, die über die untere Schleife und die mittlere Gerade
    // auf einer Brücke zurückläuft. Gefahren wird auf der Start-Ziel-Geraden nach links.
    plan: {
      name: 'Plan 2,60 × 1,50 m mit Brücke', table: [2.6, 1.5], th0: Math.PI,
      layout: [
        { len: 0.875 },            // 0 Start-Ziel bis Kurve
        { r: R2, deg: 180 },       // 1 große Kurve links
        { len: 5 * ST },           // 2 obere Gerade mit Doppelweiche
        { r: R1, deg: 240 },       // 3 Schleife rechts (steigt zur Brücke)
        { r: R2, deg: -60 },       // 4 Brückenbogen über die mittlere Gerade
        { len: 3 * ST },           // 5 zweite Gerade mit Spurwechsel
        { r: R1, deg: -180 },      // 6 innere Kehre links
        { r: R2, deg: -60 },       // 7 S-Kurve
        { r: R1, deg: 60 },        // 8
        { len: 3 * ST },           // 9 mittlere Gerade (unter der Brücke)
        { r: R1, deg: 180 },       // 10 untere Schleife rechts
        { len: 5 * ST - 0.875 },   // 11 bis Start-Ziel
      ],
      switches: [{ seg: 2, f: 0.532 / (5 * ST), from: null }, { seg: 5, f: 0.538 / (3 * ST), from: 0 }],
      // Rampe: steigt von a bis b, oben bis c, fällt bis d (jeweils [Segment, Anteil])
      ramps: [{ a: [2, 0.785], b: [3, 0.4167], c: [4, 0.5], d: [5, 0.386], h: P.BRIDGE_H }],
    },
    // Drei Etagen mit Wendel: Start-Ziel auf dem Boden, dann eine Wendel aus zwei Windungen genau übereinander
    // (Boden → 8 cm → 16 cm; die Geraden der Wendel liegen flach, gestiegen wird in Kehre, Gerade, Kehre). Die untere Windung liegt ganz unter der mittleren, ihre Gerade zusätzlich unter der
    // Ausfahrt in 16 cm: ein Tunnel von fast 6 m mit einer Weiche darin. Oben geht es geradeaus über die Kehren
    // der Wendel und in einer weiten Kehre hinunter zum Start.
    turm: {
      name: 'Drei Etagen mit Wendel und Tunnel', table: [2.9, 2.6], th0: Math.PI,
      layout: [
        { len: 2 * ST },           // 0 Start-Ziel (Boden), Weiche im Blick
        { r: R2, deg: -180 },      // 1 Kehre zur Wendel
        { len: 2 * ST },           // 2 Wendel unten: Weiche unter zwei Etagen
        { r: R2, deg: 180 },       // 3
        { len: 2 * ST },           // 4
        { r: R2, deg: 180 },       // 5
        { len: 2 * ST },           // 6 Wendel Mitte, genau über 2
        { r: R2, deg: 180 },       // 7
        { len: 2 * ST },           // 8
        { r: R2, deg: 180 },       // 9
        { len: 4 * ST },           // 10 Ausfahrt oben, über 2 und 6 und quer über die Kehren 3 und 7
        { r: R2, deg: -180 },      // 11 Abfahrt
        { len: 2 * ST },           // 12 Rampe zum Start
      ],
      switches: [{ seg: 0, f: 0.2, from: null }, { seg: 2, f: 0.2, from: null }],
      ramps: [],
      // Höhenverlauf: Stützpunkte [Segment, Anteil, Höhe]; dazwischen weich übergeblendet
      heights: [[3, 0, 0], [6, 0, P.BRIDGE_H], [7, 0, P.BRIDGE_H], [10, 0, 2 * P.BRIDGE_H], [10, 1, 2 * P.BRIDGE_H], [12, 1, 0]],
      oppBack: 1.4, // Gegner starten hinter den KI-Autos (vorn liegt die Wendel, dort sieht die Kamera nichts)
    },
    // Doppelacht mit Steilkurve: drei Schleifen in einer Reihe, die Diagonalen kreuzen sich zweimal. Links liegt
    // Start-Ziel auf dem Boden; von dort steigt die Bahn auf 8 cm, läuft auf zwei Überführungen über die tiefer
    // liegenden Diagonalen und rechts durch die Steilkurve (Carrera 1/30°: Radius 1, 6 × 30° = 180°, überhöht), dann
    // hinunter und unter beiden Brücken zurück. Die Neigung der Steilkurve ist geschätzt (nicht gemessen).
    acht: {
      name: 'Doppelacht mit Steilkurve und zwei Brücken', table: [4.1, 1.9], th0: -Math.PI / 2,
      layout: [
        { len: 2 * ST },           // 0 Start-Ziel (links, Boden)
        { r: R2, deg: 135 },       // 1 Kehre, steigt
        { len: 'A' },              // 2 Diagonale, Brücke über 12
        { r: R2, deg: -90 },       // 3 Mitte oben
        { len: 0.45 },             // 4 Diagonale, Brücke über 10
        { r: R2, deg: 45 },        // 5
        { len: ST },               // 6
        { r: R1, deg: 180 },       // 7 Steilkurve
        { len: ST },               // 8 fällt
        { r: R2, deg: 45 },        // 9
        { len: 0.45 },             // 10 Diagonale unter der Brücke 4
        { r: R2, deg: -90 },       // 11 Mitte unten
        { len: 'C' },              // 12 Diagonale unter der Brücke 2, mit Weiche
        { r: R2, deg: 135 },       // 13 Kehre zu Start-Ziel
      ],
      switches: [{ seg: 0, f: 0.15, from: null }, { seg: 12, f: 0.5, from: null }],
      ramps: [],
      heights: [[1, 0.3, 0], [2, 0.4, P.BRIDGE_H], [8, 0, P.BRIDGE_H], [10, 0.1, 0]],
      // Überhöhung: Segment, Neigung (Grad, geschätzt), Übergang (m) an beiden Enden
      bank: [{ seg: 7, deg: 20, ramp: 0.15 }],
      oppS: [-1.33, -1.78, -2.63, -3.08, -3.83], // Gegner hinter den KI-Autos, aber nicht unter einer Brücke (dort zwei Kandidaten im Bild)
    },
    // Nach dem Plan 2,20 × 1,80 m: eine Acht. Start-Ziel unten (nach links gefahren), links die Gerade mit der
    // Doppelweiche (X) hinauf, links oben eine Kehre, dann die Diagonale nach rechts oben unter der Brücke durch. Rechts
    // oben die Steilkurve (Radius 1, 270° = 9 × 30°), in der die Bahn auf 8 cm steigt; die andere Diagonale führt als
    // Brücke darüber, links fällt die Bahn in einer Schleife wieder auf den Boden, über eine S-Kurve und rechts eine
    // Kehre geht es zurück auf Start-Ziel. Die Boxengasse des Plans fehlt. Die Neigung der Steilkurve ist geschätzt.
    plan2: {
      name: 'Plan 2,20 × 1,80 m mit Steilkurve und Brücke', table: [2.22, 1.8], th0: Math.PI,
      layout: [
        { len: 3 * ST + ST / 4 },  // 0 Start-Ziel (3 Geraden + 1/4), nach links
        { r: R1, deg: 90 },        // 1 links unten
        { len: 'C' },              // 2 linke Gerade mit Doppelweiche (Plan: 2 1/3 Geraden)
        { r: R1, deg: 120 },       // 3 Kehre links oben
        { len: 3 * ST },           // 4 Diagonale unter der Brücke durch
        { r: R1, deg: -270 },      // 5 Steilkurve rechts oben, steigt
        { len: 'A' },              // 6 Brücke (Plan: 1 Gerade)
        { r: R1, deg: 60 },        // 7
        { r: R1, deg: 30 },        // 8
        { r: R1, deg: -210 },      // 9 Schleife links, fällt
        { r: R2, deg: -30 },       // 10 S-Kurve (Radius 2)
        { len: ST },               // 11 Diagonale nach rechts
        { r: R2, deg: 30 },        // 12
        { len: ST / 3 },           // 13 1/3-Gerade
        { r: R1, deg: 180 },       // 14 Kehre rechts unten
      ],
      switches: [{ seg: 2, f: 0.36, from: null }],
      ramps: [],
      heights: [[5, 0, 0], [5, 1, P.BRIDGE_H], [7, 1, P.BRIDGE_H], [9, 0.95, 0]],
      bank: [{ seg: 5, deg: 20, ramp: 0.15 }],
    },
    // Nach dem Plan 2,20 × 1,40 m: eine Wendel mit zwei Runden auf zwei Ebenen. Von Start-Ziel (unten, nach links)
    // geht es links hinauf und oben auf der unteren Ebene nach rechts („Unten“), durch das innere Oval, in dem die
    // Bahn auf 8 cm steigt („Oben“), oben genau über der ersten Runde zurück nach rechts und rechts hinunter zu
    // Start-Ziel. Die Boxengasse des Plans fehlt.
    deck: {
      name: 'Plan 2,20 × 1,40 m mit zwei Ebenen übereinander', table: [2.2, 1.4], th0: Math.PI,
      layout: [
        { len: 3 * ST + ST / 3 },  // 0 Start-Ziel (3 1/3 Geraden), nach links
        { r: R1, deg: 90 },        // 1
        { len: ST + ST / 3 },      // 2 linke Seite
        { r: R1, deg: 90 },        // 3 links oben
        { len: 3 * ST + ST / 3 },  // 4 oben, untere Ebene (unter 9)
        { r: R1, deg: 90 },        // 5 rechts oben, untere Ebene (unter 10)
        { r: R1, deg: 90 },        // 6 unter 11 hindurch, Boden
        { len: 2 * ST },           // 7 inneres Oval unten
        { r: R1, deg: 180 },       // 8 inneres Oval links, steigt
        { len: 2 * ST },           // 9 oben, obere Ebene
        { r: R1, deg: 90 },        // 10 rechts oben, obere Ebene
        { len: ST + ST / 3 },      // 11 rechte Seite, fällt
        { r: R1, deg: 90 },        // 12
      ],
      switches: [], // im Plan keine Weiche (nur die Boxengasse, die hier fehlt)
      ramps: [],
      heights: [[0, 0.4, 0], [6, 0.88, 0], [8, 0.58, P.BRIDGE_H], [11, 0.65, P.BRIDGE_H]],
      // Gegner 3 bis 5 stünden in der Standardaufstellung kurz vor oder unter der oberen Ebene (s 2,6–4,5 m); dort führen
      // sie verdeckt aus dem Stand los, und die Vorhersage hätte nur ihr Anfahrtempo. Sie starten deshalb dahinter.
      oppS: [0.9, 1.45, 4.7, 5.25, 5.8],
    },
    // Die aktuelle Bahn, Teil für Teil aus dem Softy-Plan (strecken/softyroyal/aktuelle_bahn_20261220.sbp, umgerechnet
    // mit strecken/softyroyal/sbp_sim.py). Radien sind die Mittellinien der Carrera-Kurven (297, 495, 693, 891 mm).
    // Start-Ziel unten mit Boxengasse und Control Unit (nach links gefahren), links hinauf über Doppelweiche 1, oben die
    // Kehre, in der die Bahn auf 8 cm steigt. Die Diagonale mit Doppelweiche 2 ist die Brücke (im Plan oben gezeichnet)
    // über die K3 der S-Kurve. Rechts oben fällt die Bahn in der 270°-Schleife wieder auf den Boden, dann über K2, K3,
    // die Kehre in der Mitte, zwei K4 und die Kehre rechts unten zurück. Im Plan bleiben an der Boxeneinfahrt 4,4 mm
    // Lücke; hier gleichen die zwei Geraden 'A' und 'C' das aus.
    // Boxengasse (Carrera 30356): Die Einfahrt zweigt aus der inneren Spur (Spur 1, rechts in Fahrtrichtung) ab, die
    // Boxenspur läuft 99 mm daneben an der Control Unit vorbei, die Ausfahrt führt in dieselbe Spur zurück. Einfahrt,
    // Control Unit und Ausfahrt sind je eine Gerade lang (Abschnitt 0 in drei Dritteln).
    aktuell: {
      name: 'Aktuelle Bahn 2,20 × 1,80 m mit zwei Doppelweichen und Brücke', table: [2.22, 1.8], th0: Math.PI,
      layout: [
        { len: 'A' },              // 0 Start-Ziel: Boxeneinfahrt, Control Unit, Ausfahrt (Plan 1,035 m), nach links
        { r: 0.297, deg: 90 },     // 1 K1 + K1/30
        { len: 'C' },              // 2 links hinauf: 1/3 + Doppelweiche 1 (Plan 0,805 m)
        { r: 0.297, deg: 120 },    // 3 Kehre links oben (2 × K1), steigt
        { len: 3 * ST },           // 4 Diagonale: Gerade + Doppelweiche 2, Brücke
        { r: 0.297, deg: -270 },   // 5 Schleife rechts oben (4 × K1 + K1/30), fällt
        { r: 0.495, deg: 30 },     // 6 K2
        { r: 0.693, deg: 30 },     // 7 K3, unter der Brücke durch
        { len: ST / 4 },           // 8
        { r: 0.297, deg: -180 },   // 9 Kehre in der Mitte (3 × K1)
        { r: 0.891, deg: -30 },    // 10 2 × K4
        { r: 0.693, deg: 30 },     // 11 K3
        { r: 0.297, deg: 180 },    // 12 Kehre rechts unten (3 × K1)
        { len: ST / 4 },           // 13
      ],
      // Doppelweiche: das X liegt 39 mm im zweiten Teil; der Spurwechsel (P.SWL) ist darum zentriert
      switches: [{ seg: 2, f: 0.299 / 0.805, from: null }, { seg: 4, f: 0.529 / (3 * ST), from: null }],
      ramps: [],
      // steigt in der Kehre links oben (ab Ende Doppelweiche 1), flach über Doppelweiche 2, fällt in der Schleife rechts
      heights: [[3, 0.02, 0], [4, 1 / 3, P.BRIDGE_H], [5, 0, P.BRIDGE_H], [5, 0.85, 0]],
      // Boxengasse: zweigt von a bis b ab, liegt von b bis c neben der Bahn, führt von c bis d zurück (Segment, Anteil)
      pit: { a: [0, 0], b: [0, 1 / 3], c: [0, 2 / 3], d: [0, 1], lane: 0 },
    },
    // Tri-Oval wie bei NASCAR: zwei Steilkurven 2/30° (Radius 2, je ein Set aus 6 × 30° = 180°, überhöht), auf der
    // Start-Ziel-Seite eine flache Spitze nach außen (Radius 2: −30°, +60°, −30°). Die Spitze macht das Oval
    // unsymmetrisch; ein reines Oval sieht um 180° gedreht genauso aus, und die Kalibrierung ohne Marken könnte die
    // Kamera auf der falschen Seite finden. Alles auf dem Boden, Start-Ziel auf der Seite der Kamera.
    // Die Neigung der Steilkurven ist geschätzt (nicht gemessen).
    nascar: {
      name: 'NASCAR-Tri-Oval mit zwei Steilkurven', table: [3.4, 1.7], th0: Math.PI,
      layout: [
        { len: 2 * ST },           // 0 Start-Ziel (mit Weiche)
        { r: R2, deg: -30 },       // 1 Tri-Oval-Spitze, flach
        { r: R2, deg: 60 },        // 2
        { r: R2, deg: -30 },       // 3
        { len: ST },               // 4
        { r: R2, deg: 180 },       // 5 Steilkurve 1+2
        { len: 3 * ST + 2 * R2 },  // 6 Gegengerade (mit Weiche)
        { r: R2, deg: 180 },       // 7 Steilkurve 3+4
      ],
      switches: [{ seg: 0, f: 0.15, from: null }, { seg: 6, f: 0.4, from: null }],
      ramps: [],
      bank: [{ seg: 5, deg: 20, ramp: 0.15 }, { seg: 7, deg: 20, ramp: 0.15 }],
    },
  };

  const KI_CLS = [0, 3, 6, 8, 2];  // Lackierung je KI-Auto (Index in LIVERIES)
  const OPP_CLS = [1, 4, 5, 7, 9]; // je Gegner: bewusst mit ähnlichen Paaren (Lancia 14/31, Ferrari/Porsche 14, Mustang 64)

  // Reproduzierbarer Zufall (Mulberry32); Kern.seed(n) setzt ihn zurück
  let seedState = 12345;
  function rand() {
    seedState = (seedState + 0x6D2B79F5) | 0;
    let t = Math.imul(seedState ^ (seedState >>> 15), 1 | seedState);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  const seed = n => { seedState = n | 0; };

  const wrap = (s, L) => ((s % L) + L) % L;
  const wrapSigned = (d, L) => { d = wrap(d, L); return d > L / 2 ? d - L : d; };
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const smooth = u => u * u * (3 - 2 * u);
  const dsmooth = u => 6 * u * (1 - u);
  const laneOff = l => (l === 0 ? P.LANE : -P.LANE);

  function solveLayout(layout) {
    const disp = (len, k, th) => k === 0 ? [len * Math.cos(th), len * Math.sin(th)]
      : [(Math.sin(th + k * len) - Math.sin(th)) / k, (Math.cos(th) - Math.cos(th + k * len)) / k];
    const segs = layout.map(g => g.r ? { len: g.r * Math.abs(g.deg) * Math.PI / 180, k: Math.sign(g.deg) / g.r }
      : { len: g.len, k: 0 });
    if (!segs.some(g => typeof g.len === 'string')) return segs;
    let th = 0; const rest = [0, 0], dir = {};
    for (const g of segs) {
      if (typeof g.len === 'string') dir[g.len] = th;
      else { const d = disp(g.len, g.k, th); rest[0] += d[0]; rest[1] += d[1]; th += g.k * g.len; }
    }
    const a = [Math.cos(dir.A), Math.sin(dir.A)], c = [Math.cos(dir.C), Math.sin(dir.C)];
    const det = a[0] * c[1] - a[1] * c[0];
    const A = (-rest[0] * c[1] + rest[1] * c[0]) / det, C = (-a[0] * rest[1] + a[1] * rest[0]) / det;
    for (const g of segs) if (g.len === 'A') g.len = A; else if (g.len === 'C') g.len = C;
    return segs;
  }

  function makeTrack(key = 'kurs') {
    const def = TRACKS[key];
    const segs = solveLayout(def.layout);
    const L = segs.reduce((a, g) => a + g.len, 0), N = Math.round(L / 0.004), ds = L / N;
    const x = new Float64Array(N), z = new Float64Array(N), th = new Float64Array(N), h = new Float64Array(N);
    const tx = new Float64Array(N), tz = new Float64Array(N), k = new Float64Array(N);
    const starts = [];
    let gi = 0, s0 = 0, px = 0, pz = 0, ph = def.th0 || 0;
    for (const g of segs) { starts.push(s0); s0 += g.len; }
    for (let i = 0; i < N; i++) {
      const s = i * ds;
      while (gi < segs.length - 1 && s >= starts[gi + 1]) gi++;
      x[i] = px; z[i] = pz; th[i] = ph; k[i] = segs[gi].k;
      tx[i] = Math.cos(ph); tz[i] = Math.sin(ph);
      let rem = ds, s1 = s, gj = gi;
      while (rem > 1e-12) {
        const end = gj < segs.length - 1 ? starts[gj + 1] : L, hh = Math.min(rem, end - s1 || rem), kk = segs[gj].k;
        if (kk === 0) { px += hh * Math.cos(ph); pz += hh * Math.sin(ph); }
        else { px += (Math.sin(ph + kk * hh) - Math.sin(ph)) / kk; pz += (Math.cos(ph) - Math.cos(ph + kk * hh)) / kk; ph += kk * hh; }
        rem -= hh; s1 += hh; if (gj < segs.length - 1 && s1 >= starts[gj + 1] - 1e-12) gj++;
      }
    }
    const closeErr = Math.hypot(px, pz), headErr = Math.abs(wrapSigned(ph - (def.th0 || 0), 2 * Math.PI));
    let mx = Infinity, Mx = -Infinity, mz = Infinity, Mz = -Infinity;
    for (let i = 0; i < N; i++) { mx = Math.min(mx, x[i]); Mx = Math.max(Mx, x[i]); mz = Math.min(mz, z[i]); Mz = Math.max(Mz, z[i]); }
    for (let i = 0; i < N; i++) { x[i] -= (mx + Mx) / 2; z[i] -= (mz + Mz) / 2; }
    const sOf = ([g, f]) => starts[g] + f * segs[g].len;
    for (const r of def.ramps) {
      const a = sOf(r.a), b = sOf(r.b), c = sOf(r.c), d = sOf(r.d);
      for (let i = 0; i < N; i++) {
        const s = i * ds;
        if (s > a && s < b) h[i] = r.h * smooth((s - a) / (b - a));
        else if (s >= b && s <= c) h[i] = r.h;
        else if (s > c && s < d) h[i] = r.h * (1 - smooth((s - c) / (d - c)));
      }
    }
    if (def.heights) {
      const kp = def.heights.map(([g, f, hh]) => [sOf([g, f]), hh]);
      for (let i = 0; i < N; i++) {
        const s = i * ds;
        let j = kp.length - 1; while (j > 0 && kp[j][0] > s) j--;
        const [s0, h0] = kp[j], [s1, h1] = j + 1 < kp.length ? kp[j + 1] : [L + kp[0][0], kp[0][1]];
        h[i] = s1 > s0 ? h0 + (h1 - h0) * smooth(clamp((s - s0) / (s1 - s0), 0, 1)) : h0;
      }
    }
    // Querneigung (Steilkurve): zur Kurveninnenseite hin, an den Enden weich übergeblendet
    const bk = new Float64Array(N);
    for (const b of def.bank || []) {
      const a = starts[b.seg], e = a + segs[b.seg].len, r = b.ramp ?? 0.1, phi = Math.sign(segs[b.seg].k) * b.deg * Math.PI / 180;
      for (let i = 0; i < N; i++) {
        const s = i * ds, u = !r ? (s >= a && s <= e ? 1 : 0) : Math.min(clamp((s - (a - r / 2)) / r, 0, 1), clamp(((e + r / 2) - s) / r, 0, 1));
        if (u > 0) bk[i] = phi * smooth(u);
      }
    }
    const tr = { key, name: def.name, table: def.table, N, L, ds, x, z, th, tx, tz, k, h, bk, segs, starts,
      closeErr, headErr,
      bbox: [mx - (mx + Mx) / 2, Mx - (mx + Mx) / 2, mz - (mz + Mz) / 2, Mz - (mz + Mz) / 2] };
    tr.sw = def.switches.map(w => ({ s: sOf([w.seg, w.f]), from: w.from }));
    // Boxengasse: Boxenspur 2 Spurabstände neben ihrer Spur, die Fahrbahn wird dort auf dieser Seite um so viel breiter
    // (wR/wL: zusätzliche Breite rechts/links je Punkt; Ränder, Kalibrierung und Bildbereich rechnen damit)
    tr.wR = new Float64Array(N); tr.wL = new Float64Array(N);
    if (def.pit) {
      const q = def.pit, side = q.lane === 0 ? 1 : -1;
      tr.pit = { a: sOf(q.a), b: sOf(q.b), c: sOf(q.c), d: sOf(q.d), lane: q.lane, side, o: side * 3 * P.LANE };
      // Tankstelle: vorn in der Boxenspur (dahinter ist noch Platz für ein Auto, ohne dass es in der Einfahrt steht)
      tr.pit.box = tr.pit.c - 0.09;
      for (let i = 0; i < N; i++) (side > 0 ? tr.wR : tr.wL)[i] = 2 * P.LANE * pitShape(tr, i * ds);
    }
    return tr;
  }
  // 0 auf der Bahn, 1 in der Boxenspur, dazwischen die S-Kurven der Ein- und Ausfahrt
  function pitShape(tr, s) {
    const q = tr.pit; if (!q) return 0;
    const x = wrap(s - q.a, tr.L);
    if (x >= q.d - q.a) return 0;
    if (x < q.b - q.a) return smooth(x / (q.b - q.a));
    if (x <= q.c - q.a) return 1;
    return 1 - smooth((x - (q.c - q.a)) / (q.d - q.c));
  }
  // Querlage der Boxenspur bei s (außerhalb der Boxengasse: ihre Spur)
  const pitO = (tr, s) => tr.pit.side * (P.LANE + 2 * P.LANE * pitShape(tr, s));
  // Liegt s in der Boxengasse (mit Rand)?
  const inPitZone = (tr, s, m = 0) => !!tr.pit && wrap(s - tr.pit.a + m, tr.L) <= tr.pit.d - tr.pit.a + 2 * m;
  // Querlage eines Autos laut Verfolgung oder Vorhersage: Boxenspur oder eine der beiden Spuren
  const slotO = (tr, s, lane, pit) => pit && tr.pit ? pitO(tr, s) : laneOff(lane);

  // Interpolierter Streckenpunkt bei Bogenlänge s
  function at(tr, s) {
    const f = wrap(s, tr.L) / tr.ds, i = Math.floor(f) % tr.N, j = (i + 1) % tr.N, u = f - Math.floor(f);
    const tx = tr.tx[i] + (tr.tx[j] - tr.tx[i]) * u, tz = tr.tz[i] + (tr.tz[j] - tr.tz[i]) * u;
    const n = Math.hypot(tx, tz) || 1;
    return {
      x: tr.x[i] + (tr.x[j] - tr.x[i]) * u, z: tr.z[i] + (tr.z[j] - tr.z[i]) * u,
      tx: tx / n, tz: tz / n, k: tr.k[i] + (tr.k[j] - tr.k[i]) * u,
      h: tr.h[i] + (tr.h[j] - tr.h[i]) * u, slope: (tr.h[j] - tr.h[i]) / tr.ds, bk: tr.bk[i] + (tr.bk[j] - tr.bk[i]) * u,
    };
  }

  // Querschnitt: Punkt bei Querversatz o (in der Fahrbahnebene) und Höhe y über der Fahrbahn. In der Steilkurve ist
  // die Fahrbahn um bk geneigt; Drehpunkt ist die Innenkante mit Randstreifen, die Außenkante liegt höher.
  const EDGE = P.HALF + 0.03;
  function xsec(x, z, tx, tz, h, bk, o, y) {
    if (!bk) return [x - tz * o, h + y, z + tx * o];
    const cb = Math.cos(bk), sb = Math.sin(bk), q = o * cb + y * sb;
    return [x - tz * q, h + EDGE * Math.abs(sb) - o * sb + y * cb, z + tx * q];
  }
  const lanePt = (tr, i, o, y = 0) => xsec(tr.x[i], tr.z[i], tr.tx[i], tr.tz[i], tr.h[i], tr.bk[i], o, y);
  const laneAt = (a, o, y = 0) => xsec(a.x, a.z, a.tx, a.tz, a.h, a.bk || 0, o, y);
  // höchster Punkt der Fahrbahn (mit Außenkante der Steilkurve)
  const topH = tr => { let m = 0; for (let i = 0; i < tr.N; i++) m = Math.max(m, tr.h[i] + 2 * EDGE * Math.abs(Math.sin(tr.bk[i]))); return m; };

  // Punkt in der Ebene → Bogenlänge s und Querversatz o (nur für flache Strecken eindeutig)
  function locate(tr, px, pz) {
    let best = 0, bd = Infinity;
    for (let i = 0; i < tr.N; i++) {
      const dx = px - tr.x[i], dz = pz - tr.z[i], d = dx * dx + dz * dz;
      if (d < bd) { bd = d; best = i; }
    }
    const dx = px - tr.x[best], dz = pz - tr.z[best];
    const along = dx * tr.tx[best] + dz * tr.tz[best];
    const o = -dx * tr.tz[best] + dz * tr.tx[best];
    return { s: wrap(best * tr.ds + along, tr.L), o, lane: o >= 0 ? 0 : 1, on: Math.abs(o) < P.HALF + 0.03 };
  }

  // Sollgeschwindigkeit je Spur: Haftgrenze in Kurven, rückwärts mit Bremsweg verbunden
  // Steilkurve (Neigung b): quer in der Fahrbahn wirkt nur v²k·cos b − g·sin b, und die Achslast wächst mit
  // cos b + v²k·sin b / g (wShare: Anteil des Gewichts an der Andruckkraft, der Rest ist der Magnet).
  function profile(tr, o, aLim, brakeEff = 0.7, vTop = P.V_TOP, tauB = P.TAU_B, wShare = 0.6) {
    const N = tr.N, v = new Float64Array(N);
    for (let i = 0; i < N; i++) {
      const kl = Math.abs(tr.k[i] / (1 - tr.k[i] * o)), b = tr.bk[i] * Math.sign(tr.k[i]);
      if (!b) { v[i] = Math.min(vTop * 0.97, Math.sqrt(aLim / Math.max(kl, 1e-6))); continue; }
      const cb = Math.cos(b), sb = Math.sin(b), aW = aLim * wShare, aM = aLim - aW, den = cb - aW * sb / GRAV;
      // |v²k·cb − g·sb| ≤ aW·(cb + v²k·sb/g) + aM
      v[i] = den <= 0 ? vTop * 0.97 : Math.min(vTop * 0.97, Math.sqrt((aW * cb + aM + GRAV * sb) / den / Math.max(kl, 1e-6)));
    }
    for (let r = 0; r < 2 * N; r++) {
      const i = N - 1 - (r % N), n = (i + 1) % N;
      const dsl = tr.ds * (1 - tr.k[i] * o);
      v[i] = Math.min(v[i], v[n] + dsl * brakeEff / tauB);
    }
    return v;
  }
  const sample = (tr, arr, s) => arr[Math.floor(wrap(s, tr.L) / tr.ds) % tr.N];

  // Nächste Weiche voraus; mit lane nur Weichen, die von dieser Spur aus wechseln können
  function nextSwitch(tr, s, lane) {
    let best = null;
    tr.sw.forEach((w, i) => {
      if (lane != null && w.from != null && w.from !== lane) return;
      const d = wrap(w.s - s, tr.L);
      if (!best || d < best.d) best = { i, d, s: w.s };
    });
    return best;
  }

  // ---------- Fahrzeuge: Bauart und Fahrverhalten ----------
  // Das Auto hängt vorn mit dem Leitkiel im Schlitz und kann sich um ihn drehen. Hinten hält es nur die Haftung
  // der Reifen (Gewicht plus Magnet). Reicht sie nicht, bricht das Heck aus; der Kiel lässt nur einen begrenzten
  // Winkel zu. Schlägt das Heck dort an, wirft es das Auto heraus (Kiel hebt aus dem Schlitz) oder es prallt
  // zurück in die Spur. Hohe Autos ohne Magnet können kippen.
  const GRAV = 9.81, KEEL_DEPTH = 0.006, KEEL_LEAD = 0.055; // Kieltiefe; Kiel vor der Fahrzeugmitte
  const BODIES = {
    gt: { name: 'GT3, flach', h: 0.014, m: 0.092, track: 0.058, d: 0.095 },
    gr5: { name: 'Gruppe 5, breit und flach', h: 0.013, m: 0.088, track: 0.060, d: 0.090 },
    nascar: { name: 'NASCAR, hoch und lang', h: 0.018, m: 0.106, track: 0.060, d: 0.102 },
    muscle: { name: 'Muscle-Car, hoch', h: 0.016, m: 0.098, track: 0.059, d: 0.097 },
  };
  const TIRES = { serie: { name: 'Serienreifen', mu: 0.6 }, silikon: { name: 'Silikonreifen', mu: 0.9 }, alt: { name: 'abgefahren, staubig', mu: 0.45 } };
  // Karosserie je Lackierung: Lancia Beta Montecarlo = Gruppe 5, Ferrari/Porsche/Mustang GT3 = GT3,
  // Camaro = NASCAR, Mustang GTY = Muscle-Car
  const BODY_OF = ['gr5', 'gr5', 'gr5', 'gt', 'gt', 'gt', 'nascar', 'muscle', 'gt', 'gt'];
  // Werte in SI (kg, m); mag = Anpresskraft des Magneten in kg, keel = Haltekraft des Kiels je Newton Achslast vorn
  // Serienzustand: je Karosserie gleich
  function serieVeh(cls) {
    const body = BODY_OF[cls] || 'gt', B = BODIES[body];
    return { body, m: B.m, h: B.h, track: B.track, d: B.d, xcg: 0.55, tire: 'serie', mu: TIRES.serie.mu, mag: 0.045, lead: 0,
      keel: 2.5, bMax: 35, vTop: P.V_TOP, ver: 0 };
  }
  // Wie Autos aus der Kiste wirklich sind: Magnete unterschiedlich stark (25–70 g), Reifen frisch bis abgefahren,
  // Gewicht, Schwerpunkt, Motor und Leitkiel streuen. Feste Werte je Lackierung (geschätzt, nicht gemessen).
  const SPREAD = [
    { m: 0.086, h: 0.0125, xcg: 0.55, mu: 0.61, mag: 0.048, keel: 2.6, bMax: 36, vTop: 3.45 },                 // Lancia 14 (KI 1)
    { m: 0.090, h: 0.0135, xcg: 0.53, tire: 'alt', mu: 0.50, mag: 0.035, keel: 2.3, bMax: 35, vTop: 3.30 },    // Lancia 31 (G 1)
    { m: 0.087, h: 0.0130, xcg: 0.57, mu: 0.66, mag: 0.058, keel: 2.8, bMax: 37, vTop: 3.50 },                 // Lancia 54 (KI 5)
    { m: 0.095, h: 0.0135, xcg: 0.57, mu: 0.64, mag: 0.040, keel: 2.4, bMax: 33, vTop: 3.55 },                 // Ferrari 1 (KI 2)
    { m: 0.090, h: 0.0145, xcg: 0.58, tire: 'alt', mu: 0.48, mag: 0.055, keel: 2.2, bMax: 38, vTop: 3.35 },    // Porsche 14 (G 2)
    { m: 0.094, h: 0.0140, xcg: 0.55, mu: 0.68, mag: 0.030, keel: 2.7, bMax: 32, vTop: 3.40 },                 // Porsche 25 (G 3)
    { m: 0.110, h: 0.0190, xcg: 0.53, mu: 0.58, mag: 0.025, keel: 2.5, bMax: 40, vTop: 3.25 },                 // Camaro 48 (KI 3)
    { m: 0.101, h: 0.0170, xcg: 0.56, mu: 0.62, mag: 0.065, keel: 2.9, bMax: 34, vTop: 3.30 },                 // Mustang Crow (G 4)
    { m: 0.092, h: 0.0140, xcg: 0.56, tire: 'alt', mu: 0.53, mag: 0.050, lead: 0.006, keel: 2.6, bMax: 35, vTop: 3.40 }, // Mustang 64 blau (KI 4)
    { m: 0.089, h: 0.0140, xcg: 0.54, mu: 0.63, mag: 0.070, keel: 2.3, bMax: 36, vTop: 3.60 },                 // Mustang 64 bunt (G 5)
  ];
  function defaultVeh(cls) { return Object.assign(serieVeh(cls), SPREAD[cls] || {}); }
  // Abgeleitete Größen und Grenzen (zwischengespeichert, bis sich ein Wert ändert: veh.ver hochzählen)
  function vehDyn(v) {
    if (v._d && v._d.ver === v.ver) return v._d;
    const M = v.m + v.lead, hE = (v.m * v.h + v.lead * 0.004) / M, x = v.xcg * v.d; // Blei liegt 4 mm über der Bahn
    const Nr = (M * v.xcg + 0.8 * v.mag) * GRAV, Nf = (M * (1 - v.xcg) + 0.2 * v.mag) * GRAV, Fz = (M + v.mag) * GRAV;
    const I = M * ((P.CAR_LEN ** 2 + v.track ** 2) / 12 + x * x);  // Trägheit um den Kiel
    const aSlide = v.mu * Nr / (M * v.xcg);                         // ab hier bricht das Heck aus
    const aTip = Fz * v.track / 2 / (M * hE);                        // ab hier kippt das Auto
    const aKeel = v.keel * Nf / (M * (1 - v.xcg));                   // Kiel hebelt aus, Heck haftet noch
    const aKeelSlide = (v.keel * Nf + 0.9 * v.mu * Nr) / M;          // Kiel hebelt aus bei rutschendem Heck
    const ePop = Nf * KEEL_DEPTH;                                    // Aufprallenergie, die den Kiel heraushebt
    const tauA = P.TAU_A * M / 0.092;                                // schwerere Autos beschleunigen träger
    return v._d = { ver: v.ver, M, hE, x, Nr, Nf, Fz, I, aSlide, aTip, aKeel, aKeelSlide, ePop, tauA, tauB: P.TAU_B, vTop: v.vTop,
      aLim: Math.min(aSlide, aTip, aKeel), wShare: M * v.xcg / (M * v.xcg + 0.8 * v.mag), wCrit: Math.sqrt(2 * ePop / I), bMax: v.bMax * Math.PI / 180 };
  }
  const NOMINAL = vehDyn(serieVeh(3));

  function makeCar(id, kind, cls, lane, s, name, veh) {
    return { id, kind, cls, name, s, lane, o: laneOff(lane), v: 0, u: 0, btn: false, lc: null, off: null, veh: veh || defaultVeh(cls),
      beta: 0, dbeta: 0, slide: false, slides: 0, knocks: 0, betaMax: 0, offWhy: null,
      aLat: 0, changes: 0, lap: 0, lapStart: null, last: null, best: null, slips: 0, swIdx: -1, swPress: false,
      pit: false, pits: 0, fuel: P.FUEL_MAX, fuelMin: P.FUEL_MAX, empty: 0 }; // pit: fährt in der Boxenspur
  }

  function pose(tr, c) {
    if (c.off) return { x: c.off.x, z: c.off.z, yaw: c.off.h, y: c.off.y, pitch: 0 };
    const a = at(tr, c.s);
    let yaw = Math.atan2(a.tz, a.tx);
    if (c.lc) {
      const len = c.lc.len || P.SWL, d = wrap(c.s - c.lc.s0, tr.L) / len;
      yaw += Math.atan((c.lc.to - c.lc.from) * dsmooth(clamp(d, 0, 1)) / len);
    }
    let [x, y, z] = laneAt(a, c.o);
    if (c.beta) { // ausbrechendes Heck: Drehung um den Leitkiel vorn
      const kx = x + Math.cos(yaw) * KEEL_LEAD, kz = z + Math.sin(yaw) * KEEL_LEAD;
      yaw += c.beta; x = kx - Math.cos(yaw) * KEEL_LEAD; z = kz - Math.sin(yaw) * KEEL_LEAD;
    }
    return { x, z, yaw, y, pitch: Math.atan(a.slope), roll: a.bk, beta: c.beta || 0 };
  }

  const crossed = (prev, now, x, L) => {
    const d = wrap(x - prev, L), trav = wrap(now - prev, L);
    return trav < L / 2 && d > 0 && d <= trav;
  };

  function stepCar(w, c, dt) {
    const tr = w.tr;
    if (c.off) {
      const f = c.off;
      f.t += dt;
      if (f.t < 0.8) {
        const fr = Math.exp(-dt * 3.2);
        f.x += f.vx * dt; f.z += f.vz * dt; f.h += f.w * dt;
        f.vx *= fr; f.vz *= fr; f.w *= fr;
        f.y = Math.max(0, f.y0 * (1 - Math.min(1, f.t / 0.35)) + 0.06 * Math.sin(Math.min(1, f.t / 0.35) * Math.PI));
      }
      if (f.t > f.tIns) reinsert(w, c); // Streckenposten setzt ein
      return;
    }
    const D = vehDyn(c.veh), V = c.veh;
    const target = c.u * D.vTop, aLong = (target - c.v) / (target > c.v ? D.tauA : D.tauB);
    c.v += aLong * dt;
    const a = at(tr, c.s), sPrev = c.s;
    c.s = wrap(c.s + c.v * dt / Math.max(1 - a.k * c.o, 0.2), tr.L);

    if (crossed(sPrev, c.s, 0, tr.L)) {
      if (c.skipLap) c.skipLap = false; // hinter der Ziellinie wieder eingesetzt: diese Überfahrt zählt nicht
      else if (c.lapStart !== null) {
        c.last = w.t - c.lapStart; c.lap++;
        c.best = c.best === null ? c.last : Math.min(c.best, c.last);
      }
      c.lapStart = w.t;
    }
    for (const sw of tr.sw) {
      if (!c.lc && c.btn && crossed(sPrev, c.s, sw.s, tr.L) && (sw.from == null || sw.from === c.lane)) {
        c.lc = { s0: sw.s, from: c.o, to: laneOff(1 - c.lane) };
        c.lane = 1 - c.lane; c.changes++;
      }
    }
    // Boxengasse: mit gedrückter Weichentaste in ihrer Spur an der Einfahrt hinein, an der Ausfahrt immer zurück
    const pt = tr.pit;
    if (pt && !c.lc) {
      if (!c.pit && c.btn && c.lane === pt.lane && crossed(sPrev, c.s, pt.a, tr.L)) {
        c.pit = true; c.pits++; c.lc = { s0: pt.a, from: c.o, to: pt.o, len: pt.b - pt.a, pit: 1 };
      } else if (c.pit && crossed(sPrev, c.s, pt.c, tr.L)) c.lc = { s0: pt.c, from: c.o, to: laneOff(pt.lane), len: pt.d - pt.c, pit: -1 };
    }
    if (c.lc) {
      const d = wrap(c.s - c.lc.s0, tr.L), len = c.lc.len || P.SWL;
      if (d > len) { c.o = c.lc.to; if (c.lc.pit === -1) c.pit = false; c.lc = null; }
      else c.o = c.lc.from + (c.lc.to - c.lc.from) * smooth(d / len);
    }
    // Querbeschleunigung in der Spur (mit Vorzeichen: positiv = Linkskurve) und Heck
    const kl = a.k / Math.max(1 - a.k * c.o, 0.2), acH = c.v * c.v * kl;
    // Steilkurve: Querbeschleunigung in der geneigten Fahrbahn und höhere Achslasten (der Magnet zieht unverändert)
    let ac = acH, Nr = D.Nr, Nf = D.Nf, Fz = D.Fz;
    if (a.bk) {
      const cb = Math.cos(a.bk), sb = Math.sin(a.bk), fW = Math.max(0, cb + acH * sb / GRAV);
      ac = acH * cb - GRAV * sb;
      Nr = (D.M * V.xcg * fW + 0.8 * V.mag) * GRAV; Nf = (D.M * (1 - V.xcg) * fW + 0.2 * V.mag) * GRAV; Fz = (D.M * fW + V.mag) * GRAV;
    }
    c.aLat = Math.abs(ac);
    const Fx = aLong > 0 ? D.M * aLong : 0, muN = V.mu * Nr;
    const latMax = Math.sqrt(Math.max(0, muN * muN - Fx * Fx)); // Antrieb kostet Seitenhaftung (Gas gibt Heck)
    const req = D.M * ac * V.xcg * Math.cos(c.beta);               // Seitenkraft, die das Heck in der Spur hält
    let Fr = req, why = null;
    if (!c.slide && Math.abs(req) > latMax) { c.slide = true; c.slides++; }
    if (!c.slide) {
      // Heck haftet: läuft wie ein Anhänger hinter dem Kiel her und richtet sich auf
      c.beta *= Math.exp(-c.v * dt / V.d); c.dbeta = -c.v * Math.sin(c.beta) / V.d;
    } else {
      const u = -c.v * Math.sin(c.beta) - V.d * c.dbeta;          // seitliches Rutschen der Hinterachse
      Fr = Math.abs(u) < 0.01 ? clamp(req, -0.9 * latMax, 0.9 * latMax) : -0.9 * latMax * Math.sign(u); // Gleitreibung gegen das Rutschen
      c.dbeta += (D.x * D.M * ac * Math.cos(c.beta) - V.d * Fr) / D.I * dt - c.dbeta * 2 * dt;
      c.beta += c.dbeta * dt;
      c.v = Math.max(0, c.v - 0.9 * latMax * Math.abs(Math.sin(c.beta)) / D.M * dt); // Rutschen bremst
      if (Math.abs(u) < 0.03 && Math.abs(req) < 0.95 * latMax) c.slide = false;
      // Leitkiel am Anschlag: Aufprall hebt ihn heraus oder das Heck prallt zurück
      if (Math.abs(c.beta) >= D.bMax) {
        const sg = Math.sign(c.beta), wIn = c.dbeta * sg;
        if (wIn > 0) {
          if (wIn > D.wCrit) why = 'Anschlag';
          else { c.beta = sg * D.bMax; c.dbeta = -0.35 * c.dbeta; c.v *= 0.94; c.knocks++; }
        } else c.beta = sg * D.bMax;
      }
    }
    c.betaMax = Math.max(c.betaMax, Math.abs(c.beta));
    // Seitenkraft am Kiel: alles, was das Heck nicht hält
    if (!why && Math.abs(D.M * ac - Fr) > V.keel * Nf) why = 'Kiel';
    if (!why && c.aLat * D.M * D.hE > Fz * V.track / 2) why = 'gekippt';
    if (why) goOff(w, c, why, Math.sign(a.k) || 1);
  }

  // Auto fliegt aus dem Slot. side: Richtung des Drehimpulses; kick: seitlicher Stoß (Unfall)
  function goOff(w, c, why, sgn, kick = 0, rec = {}) {
    const p = pose(w.tr, c), v = c.v, yaw = p.yaw - c.beta;
    c.off = { x: p.x, z: p.z, y: p.y, y0: p.y, h: p.yaw, t: 0, w: why === 'gekippt' ? -sgn * 2 : c.dbeta - sgn * (5 + 4 * rand()),
      vx: Math.cos(yaw) * v - Math.sin(yaw) * kick, vz: Math.sin(yaw) * v + Math.cos(yaw) * kick, roll: why === 'gekippt' ? -sgn : 0 };
    c.slips++; c.offWhy = why; c.v = 0; c.u = 0; c.slide = false;
    // ohne Rennleitung setzt der Streckenposten nach 1,8 s ein, mit gestopptem Rennen lässt er sich Zeit
    c.off.tIns = w.rl ? Math.max(1, (w.marshalT ?? 3) * (0.8 + 0.4 * rand())) : 1.8;
    (w.crashes || (w.crashes = [])).push({ id: c.id, t: w.t, s: c.s, lane: c.lane, why, power: w.cu.power, ...rec });
  }

  // Streckenposten: Auto an der Abflugstelle in seine Spur setzen. Mit Rennleitung an einer Stelle, die die Kamera
  // sieht (so steht es auf dem Bildschirm), und nicht neben oder auf ein anderes Auto; sonst einfach dort, wo es abflog.
  function reinsert(w, c) {
    const tr = w.tr, L = tr.L, V = w.rl ? w.visT : null, o = laneOff(c.lane), s0 = c.s;
    const visOk = s => !V || V.v[c.lane][Math.floor(wrap(s, L) / tr.ds / V.step) % V.n] >= 0.8;
    // frei: auch auf der Nachbarspur kein Auto daneben (im Bild würden beide zu einem Fleck)
    const free = s => w.cars.every(x => x === c || x.off || Math.abs(wrapSigned(x.s - s, L)) > P.CAR_LEN + 0.08);
    let s = s0;
    if (w.rl) for (let k = 0; k < L / 0.02; k++) {
      const sx = wrap(s0 - 0.02 * k, L);
      if (visOk(sx) && visOk(sx - 0.08) && visOk(sx + 0.08) && free(sx) && !tr.sw.some(q => wrap(sx - q.s + 0.1, L) < P.SWL + 0.2)) { s = sx; break; }
    }
    if (crossed(s, s0, 0, L) && wrap(s0 - s, L) > 1e-6) c.skipLap = true;
    c.s = s; c.off = null; c.v = 0; c.o = o; c.lc = null; c.pit = false; c.beta = 0; c.dbeta = 0; c.slide = false;
    const r = (w.crashes || []).filter(x => x.id === c.id).pop(); if (r) { r.tIns = w.t; r.sIns = s; }
  }

  // Berührungen. Leichtes Auffahren: der hintere Wagen wird hinter den vorderen gesetzt und gebremst.
  // Mit Unfällen (w.accidents): Auffahren mit großer Differenzgeschwindigkeit schießt den Vordermann aus dem Slot
  // (bei sehr großer auch den Auffahrenden); wer in der Weiche seitlich in ein Auto auf der Zielspur zieht, fliegt
  // mit ihm ab. Schuld hat der Auffahrende bzw. der Spurwechsler (w.accLog, nur zum Vergleich mit der Rennleitung).
  function collide(w) {
    const cs = w.cars, L = w.tr.L;
    for (let i = 0; i < cs.length; i++) for (let j = i + 1; j < cs.length; j++) {
      const a = cs[i], b = cs[j];
      if (a.off || b.off) continue;
      const dO = Math.abs(a.o - b.o);
      if (dO > 0.06) continue;
      let g = wrap(b.s - a.s, L), front = b, rear = a;
      if (g > L / 2) { g = L - g; front = a; rear = b; }
      if (g >= P.CAR_LEN) continue;
      if (w.accidents && (a.lc || b.lc) && g < P.CAR_LEN * 0.85) {
        // seitlicher Zusammenstoß in der Weiche: Spurwechsler (bei beiden: der hintere) ist schuld
        const cul = a.lc && b.lc ? rear : a.lc ? a : b, oth = cul === a ? b : a, sg = Math.sign(cul.o - oth.o) || 1;
        const rec = { acc: 'Weiche', culprit: cul.id, other: oth.id, tAcc: w.t };
        w.accLog.push({ t: w.t, kind: 'Weiche', culprit: cul.id, ids: [cul.id, oth.id] });
        goOff(w, oth, 'Unfall', -sg, -sg * 0.6 * Math.max(cul.v, 0.5), rec);
        goOff(w, cul, 'Unfall', sg, sg * 0.4 * Math.max(cul.v, 0.5), rec);
        continue;
      }
      const dv = rear.v - front.v;
      if (w.accidents && dv > P.CRASH_DV && dO < 0.03) {
        const rec = { acc: 'Auffahren', culprit: rear.id, other: front.id, tAcc: w.t }, sg = rand() < 0.5 ? 1 : -1;
        w.accLog.push({ t: w.t, kind: 'Auffahren', culprit: rear.id, ids: dv > 1.6 * P.CRASH_DV ? [rear.id, front.id] : [front.id] });
        front.v = Math.max(front.v, rear.v * 0.8);
        goOff(w, front, 'Unfall', sg, sg * 0.5 * dv, rec);
        if (dv > 1.6 * P.CRASH_DV) goOff(w, rear, 'Unfall', -sg, -sg * 0.3 * dv, rec);
        else { rear.s = wrap(front.s - P.CAR_LEN, L); rear.v *= 0.5; }
        continue;
      }
      rear.s = wrap(front.s - P.CAR_LEN, L);
      if (rear.v > front.v + 0.05) w.bumps++; // nur echtes Auffahren zählen, nicht das Anstehen
      if (rear.v > front.v) rear.v = front.v * 0.9;
    }
  }

  // ---------- Welt mit Adapter ----------
  // vehOf(cls): Fahrzeugwerte je Lackierung (Standard: defaultVeh)
  // opt: { player } Gegner 1 fährt ein Mensch (Tastatur)
  function makeWorld(key = 'kurs', nKI = 1, nOpp = 1, vehOf = defaultVeh, opt = {}) {
    const tr = makeTrack(key), cars = [];
    for (let i = 0; i < nKI; i++)
      cars.push(makeCar('K' + (i + 1), 'ki', KI_CLS[i], i % 2 ? 0 : 1, wrap(tr.L - 0.35 - 0.32 * Math.floor(i / 2), tr.L), 'KI ' + (i + 1), vehOf(KI_CLS[i])));
    for (let j = 0; j < nOpp; j++)
      cars.push(makeCar('G' + (j + 1), 'gegner', OPP_CLS[j], (j + 1) % 2,
        TRACKS[key].oppS ? wrap(TRACKS[key].oppS[j], tr.L) : TRACKS[key].oppBack ? wrap(-TRACKS[key].oppBack - 0.55 * j, tr.L) : 0.9 + 0.55 * j, 'Gegner ' + (j + 1), vehOf(OPP_CLS[j])));
    cars.forEach((c, i) => { c.react = P.REACT * (0.7 + 0.12 * (i % 6)); });
    if (opt.player && nOpp) { const c = cars.find(x => x.id === 'G1'); c.player = true; c.name = 'Spieler'; }
    return {
      tr, t: 0, bumps: 0, cars, crashes: [], accLog: [],
      // Control Unit: Fahrstrom, Startampel; ev: Statusverlauf, den die Rennleitung abfragt
      cu: { power: true, lights: 0, seq: null, q: [], offT: null, goT: null, stopped: 0, ev: [{ t: 0, power: true, lights: 0, goT: null }], st: [], nextSt: 0 },
      q: [],       // Befehle unterwegs über BLE
      frames: [],  // Kamerabilder in Auswertung
      ad: { cmds: {}, lastRx: -1, out: {}, nextBeacon: 0, failsafe: true, cur: null, lat: 0, latN: 0, rx: 0, beacons: 0 },
    };
  }

  const ema = (a, x) => (a === undefined ? x : a * 0.95 + x * 0.05);
  function stepAdapter(w) {
    const ad = w.ad;
    while (w.q.length && w.q[0].tArr <= w.t) {
      const c = w.q.shift();
      ad.cmds = c.cmds; ad.lastRx = c.tArr; ad.cur = c; ad.rx++;
    }
    if (w.t >= ad.nextBeacon) {
      ad.nextBeacon += P.BEACON; ad.beacons++;
      const fresh = ad.lastRx >= 0 && w.t - ad.lastRx <= P.FAILSAFE;
      ad.failsafe = !fresh;
      ad.out = fresh ? ad.cmds : {};
      const c = ad.cur;
      if (fresh && c && !c.applied && c.tCap != null) {
        c.applied = true;
        const l = w.t - c.tCap; // Ende-zu-Ende: Belichtung des jüngsten Bildes bis Funkslot
        ad.lat = ad.latN ? ad.lat * 0.95 + l * 0.05 : l; ad.latN++;
        ad.wImg = ema(ad.wImg, c.tDecide - c.tAvail);   // Warten auf den Regeltakt (und ältere Bilder)
        ad.wBle = ema(ad.wBle, c.tArr - c.tDecide);     // Warten auf das BLE-Ereignis
        ad.wRadio = ema(ad.wRadio, w.t - c.tArr);       // Warten auf den Funkrahmen
      }
      if (fresh && c && c.tCap != null) ad.age = ema(ad.age, w.t - c.tCap);
    }
  }

  // Control Unit: Befehle der Rennleitung kommen nach CU_LAT an. 'stop' schaltet den Fahrstrom ab,
  // 'start' lässt die Startampel laufen: fünf rote Lichter, dann gehen alle aus und der Strom ist wieder da.
  function cuSend(w, cmd, t) { w.cu.q.push({ cmd, tArr: t + P.CU_LAT }); }
  function stepCU(w) {
    const cu = w.cu;
    while (cu.q.length && cu.q[0].tArr <= w.t) {
      const { cmd } = cu.q.shift();
      if (cmd === 'stop' && (cu.power || cu.seq)) { if (cu.power) cu.offT = w.t; cu.power = false; cu.seq = null; cu.lights = 0; }
      else if (cmd === 'start' && !cu.power && !cu.seq) cu.seq = { t0: w.t, hold: 0.2 + 0.6 * rand() };
    }
    if (cu.seq) {
      const k = (w.t - cu.seq.t0) / P.AMPEL_DT;
      cu.lights = Math.min(5, Math.floor(k) + 1);
      if (k >= 5 + cu.seq.hold / P.AMPEL_DT) {
        cu.power = true; cu.lights = 0; cu.seq = null; cu.goT = w.t;
        const dur = w.t - cu.offT; cu.stopped += dur;
        for (const c of w.cars) if (c.lapStart !== null) c.lapStart += dur; // Standzeit zählt nicht zur Rundenzeit
      }
    }
    const e = cu.ev[cu.ev.length - 1];
    if (e.power !== cu.power || e.lights !== cu.lights) cu.ev.push({ t: w.t, power: cu.power, lights: cu.lights, goT: cu.goT });
    // Status wie bei carreralib (Status.fuel, Status.mode, Status.pit): Tank je Regler (ganze Stufen), Tankmodus an/aus,
    // wer gerade in der Boxengasse ist (Sensoren in Ein- und Ausfahrt)
    if (w.t >= cu.nextSt) {
      cu.nextSt += P.CU_DT;
      cu.st.push({ t: w.t, tank: !!w.tank, fuel: Object.fromEntries(w.cars.map(c => [c.id, Math.floor(c.fuel + 1e-9)])), pit: Object.fromEntries(w.cars.map(c => [c.id, c.pit])) });
      if (cu.st.length > 40) cu.st.shift();
    }
  }
  // Status, wie ihn die Rennleitung zur Zeit t kennt (Abfrage über Bluetooth)
  function cuStatus(w, t) { const ev = w.cu.ev; let k = ev.length - 1; while (k > 0 && ev[k].t > t - P.CU_LAT) k--; return ev[k]; }
  function cuInfo(w, t) { const st = w.cu.st; let k = st.length - 1; while (k > 0 && st[k].t > t - P.CU_LAT) k--; return st[k] || null; }

  // Gegner: festes Gas wie ein Mensch am Originalregler; vor jeder Weiche wird gewürfelt, ob er die Taste drückt
  function oppDrive(w, c, S) {
    c.u = ((S.oppGasBy && S.oppGasBy[c.id]) ?? S.oppGas) / P.LEVELS;
    if (c.player) { c.u = (S.plGas || 0) / P.LEVELS; c.btn = !!S.plBtn; return; }
    const nx = nextSwitch(w.tr, c.s, null);
    if (!nx) { c.btn = false; if (w.tank && w.tr.pit) oppPit(w, c, null); return; }
    // neu würfeln an jeder neuen Weiche und nach jeder Durchfahrt (bei nur einer Weiche bliebe der Index sonst gleich, und
    // ein Gegner wechselte entweder jede Runde oder nie)
    if (nx.i !== c.swIdx || nx.d > (c.swD ?? Infinity) + 0.2) { c.swIdx = nx.i; c.swPress = rand() < ((S.oppSwBy && S.oppSwBy[c.id]) ?? S.oppSw ?? 0.4); }
    c.swD = nx.d;
    c.btn = c.swPress && nx.d < 0.5;
    if (w.tank && w.tr.pit) oppPit(w, c, nx);
  }
  // Gegner im Tankmodus: mit Reserve in die Box (vorher an einer Weiche in die Spur der Boxengasse), langsam zur
  // Tankstelle, stehen bis voll, raus, wenn auf der Spur gerade keiner kommt (Menschen schauen nur kurz hin)
  function oppPit(w, c, nx) {
    const pt = w.tr.pit, L = w.tr.L;
    if (!c.pit) {
      c.pitStop = false; c.pitFull = false;
      if (!c.pitPlan && c.fuel <= P.OPP_PIT) c.pitPlan = true;
      if (!c.pitPlan) return;
      const dA = wrap(pt.a - c.s, L);
      // Box voll (zwei drin, oder einer steht noch am Anfang): diesmal vorbei
      const inPit = w.cars.filter(o => o !== c && o.pit && !o.off && wrap(o.s - pt.a, L) < pt.c - pt.a);
      const full = inPit.length >= 2 || inPit.some(o => wrap(o.s - pt.a, L) < pt.b - pt.a + 0.15);
      if (dA > 1) c.pitGo = !full; // vor der Einfahrt entschieden
      c.btn = c.lane !== pt.lane ? !!nx && nx.d < 0.5 && nx.d < dA : dA < 0.5 && c.pitGo;
      if (c.lane === pt.lane && dA < 0.8 && c.pitGo) c.u = Math.min(c.u, 6 / P.LEVELS); // vor der Einfahrt vom Gas
      return;
    }
    c.pitPlan = false; c.btn = false;
    // vor der Tankstelle halten, oder hinter einem, der dort steht
    const ahead = w.cars.filter(o => o !== c && o.pit && !o.off).map(o => wrapSigned(o.s - c.s, L)).filter(d => d > 0 && d < 0.6);
    const dBox = Math.min(wrapSigned(pt.box - c.s, L), ...ahead.map(d => d - P.CAR_LEN - 0.03));
    if (!c.pitFull) {
      if (c.fuel >= P.FUEL_MAX - 1e-6 || (!c.pitStop && dBox < -0.08)) c.pitFull = true; // voll (oder an der Tankstelle vorbei)
      else if (c.pitStop || dBox <= c.v * P.TAU_B + 0.03) { c.u = 0; if (c.v < 0.1) c.pitStop = true; }
      else c.u = Math.min(c.u, 6 / P.LEVELS);
    }
    if (c.pitFull && wrapSigned(pt.c - c.s, L) > 0.03) {
      const busy = w.cars.some(o => o !== c && !o.off && !o.pit && o.lane === pt.lane &&
        (wrap(pt.d - o.s, L) < 0.4 + 0.5 * o.v || wrap(o.s - pt.d, L) < P.CAR_LEN));
      if (busy) c.u = 0;
    }
  }

  // S: Einstellungen { oppGas, oppSw }
  function stepWorld(w, dt, S) {
    w.t += dt;
    w.rl = !!S.rl; w.marshalT = S.marshal; w.accidents = !!S.unfall; w.tank = !!S.tank && !!w.tr.pit;
    stepAdapter(w);
    stepCU(w);
    for (const c of w.cars) {
      if (c.kind === 'ki') { const o = w.ad.out[c.id]; c.u = o ? o.gas / P.LEVELS : 0; c.btn = !!(o && o.btn); }
      else {
        oppDrive(w, c, S);
        if (!c.player && w.cu.goT !== null && w.t < w.cu.goT + c.react) c.u = 0; // Menschen reagieren auf die Ampel
      }
      if (!w.cu.power) { c.u = 0; c.btn = false; } // Fahrstrom aus: alle Autos rollen aus
      if (w.tank && c.fuel <= 0 && !c.off) { c.u = Math.min(c.u, P.EMPTY_GAS / P.LEVELS); c.empty += dt; } // Tank leer
    }
    for (const c of w.cars) stepCar(w, c, dt);
    // Tankmodus: Verbrauch nach Gas; getankt wird, solange das Auto in der Boxengasse ohne Gas steht
    if (w.tank) for (const c of w.cars) {
      if (c.off) continue;
      if (c.pit && !c.lc && c.u === 0 && c.v < 0.1 && w.cu.power) c.fuel = Math.min(P.FUEL_MAX, c.fuel + P.REFUEL * dt);
      else c.fuel = Math.max(0, c.fuel - P.FUEL_USE * c.u * dt);
      c.fuelMin = Math.min(c.fuelMin, c.fuel);
    }
    collide(w);
  }

  // Zeitpunkt, an dem ein Befehl beim Adapter ankommt: nächstes BLE-Verbindungsereignis
  function bleArrival(tDecide, interval, phase) {
    return Math.ceil((tDecide - phase) / interval) * interval + phase + 0.0015;
  }

  function solveLin(A, b) {
    const n = b.length;
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
      [A[c], A[p]] = [A[p], A[c]]; [b[c], b[p]] = [b[p], b[c]];
      for (let r = 0; r < n; r++) {
        if (r === c) continue;
        const f = A[r][c] / A[c][c]; if (!f) continue;
        for (let k = c; k < n; k++) A[r][k] -= f * A[c][k];
        b[r] -= f * b[c];
      }
    }
    return b.map((v, i) => v / A[i][i]);
  }
  function inv3(m) {
    const [a, b, c] = m[0], [d, e, f] = m[1], [g, h, i] = m[2];
    const A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g, det = a * A + b * B + c * C;
    return [[A / det, -(b * i - c * h) / det, (b * f - c * e) / det],
      [B / det, (a * i - c * g) / det, -(a * f - c * d) / det],
      [C / det, -(a * h - b * g) / det, (a * e - b * d) / det]];
  }
  const mul3 = (m, v) => m.map(r => r[0] * v[0] + r[1] * v[1] + r[2] * v[2]);
  // world: [[X,Y,Z]...] (mindestens 6, nicht alle in einer Ebene), pix: [[u,v]...], scale: Bildbreite
  function calibrate(world, pix, scale) {
    const n = 11, A = Array.from({ length: n }, () => new Array(n).fill(0)), b = new Array(n).fill(0);
    const add = (r, y) => { for (let i = 0; i < n; i++) { b[i] += r[i] * y; for (let j = 0; j < n; j++) A[i][j] += r[i] * r[j]; } };
    world.forEach(([X, Y, Z], i) => {
      const u = pix[i][0] / scale, v = pix[i][1] / scale;
      add([X, Y, Z, 1, 0, 0, 0, 0, -u * X, -u * Y, -u * Z], u);
      add([0, 0, 0, 0, X, Y, Z, 1, -v * X, -v * Y, -v * Z], v);
    });
    const p = solveLin(A, b); p.push(1);
    const M = [[p[0], p[1], p[2]], [p[4], p[5], p[6]], [p[8], p[9], p[10]]];
    const Mi = inv3(M), C = mul3(Mi, [p[3], p[7], p[11]]).map(v => -v);
    return { p, Mi, C, scale };
  }
  function project(cam, X, Y, Z) {
    const p = cam.p, q = p[8] * X + p[9] * Y + p[10] * Z + p[11];
    return [(p[0] * X + p[1] * Y + p[2] * Z + p[3]) / q * cam.scale, (p[4] * X + p[5] * Y + p[6] * Z + p[7]) / q * cam.scale];
  }
  const rayFrom = (cam, u, v) => ({ C: cam.C, d: mul3(cam.Mi, [u / cam.scale, v / cam.scale, 1]) });

  // ---------- Kalibrierung ohne Marken: Kameralage aus dem Bild der Strecke ----------
  // Die Streckenform ist bekannt. Gesucht ist die Kameralage (Position, Blickrichtung, Bildwinkel), bei der die
  // hellen Ränder und Linien des Streckenmodells im Bild auf hellen Pixeln liegen und umgekehrt (Chamfer-Abgleich).
  const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  // Lage: { pos:[x,y,z], yaw, pitch (nach unten positiv), roll, fov (vertikal, rad) }
  function poseAxes(q) {
    const cy = Math.cos(q.yaw), sy = Math.sin(q.yaw), cp = Math.cos(q.pitch), sp = Math.sin(q.pitch);
    const f = [cp * sy, -sp, -cp * cy], r0 = [cy, 0, sy], u0 = cross3(r0, f);
    const cr = Math.cos(q.roll), sr = Math.sin(q.roll);
    return { f, r: r0.map((v, i) => v * cr + u0[i] * sr), u: u0.map((v, i) => v * cr - r0[i] * sr) };
  }
  function camFromPose(q, W, H) {
    const { f, r, u } = poseAxes(q), fl = H / 2 / Math.tan(q.fov / 2), C = q.pos;
    const m1 = r.map((v, i) => (fl * v + W / 2 * f[i]) / W), m2 = u.map((v, i) => (-fl * v + H / 2 * f[i]) / W);
    const p34 = -dot3(f, C);
    const p = [...m1, -dot3(m1, C), ...m2, -dot3(m2, C), ...f, p34].map(v => v / p34);
    return { p, Mi: inv3([[p[0], p[1], p[2]], [p[4], p[5], p[6]], [p[8], p[9], p[10]]]), C: C.slice(), scale: W, pose: q };
  }
  // Kamerapositionen der Simulation: Stativ aus verschiedenen Richtungen (az: 0 = vor der langen Tischseite,
  // 90 = an der Schmalseite) und Höhen (el: Blickwinkel nach unten), oder ein Galgen über der Bahn.
  // Die KI kennt nur, ob das Telefon nach unten schaut (Lagesensor); Richtung und Abstand findet die Kalibrierung.
  const CAMS = {
    rand: { name: 'Stativ vorn', az: 0, el: 42, fov: 54 },
    flach: { name: 'Stativ vorn, flach', az: 0, el: 24, fov: 54 },
    steil: { name: 'Stativ vorn, steil', az: 0, el: 64, fov: 54 },
    seite: { name: 'Stativ an der Schmalseite', az: 90, el: 38, fov: 54 },
    ecke: { name: 'Stativ an der Ecke', az: 45, el: 32, fov: 54 },
    hinten: { name: 'Stativ hinten, versetzt', az: 200, el: 48, fov: 60 },
    oben: { name: 'Galgen über der Bahn', top: true, fov: 46 },
  };
  // Lage so weit zurück bzw. hoch, dass die ganze Bahn ins Bild passt
  function placeCamera(tr, key, W, H) {
    const C = CAMS[key] || CAMS.rand, rad = Math.PI / 180, hMax = Math.max(0.1, topH(tr) + 0.02), pts = [];
    for (const x of [tr.bbox[0] - 0.13, tr.bbox[1] + 0.13]) for (const z of [tr.bbox[2] - 0.13, tr.bbox[3] + 0.13]) pts.push([x, 0, z], [x, hMax, z]);
    const fits = q => { const cam = camFromPose(q, W, H), { f } = poseAxes(q);
      return pts.every(p => { const zc = f[0] * (p[0] - q.pos[0]) + f[1] * (p[1] - q.pos[1]) + f[2] * (p[2] - q.pos[2]); if (zc < 0.1) return false;
        const [u, v] = project(cam, ...p); return u > 6 && u < W - 6 && v > 6 && v < H - 6; }); };
    let q;
    if (C.top) for (let h = 1; h < 9; h += 0.02) { q = { pos: [0, h, 0.02], yaw: 0, pitch: 89.5 * rad, roll: 0, fov: C.fov * rad }; if (fits(q)) break; }
    else {
      const a = C.az * rad, el = C.el * rad, look = [0.12 * Math.sin(a), 0, 0.12 * Math.cos(a)];
      for (let d = 1; d < 9; d += 0.02) {
        const pos = [look[0] + d * Math.cos(el) * Math.sin(a), d * Math.sin(el), look[2] + d * Math.cos(el) * Math.cos(a)];
        const dd = look.map((v, i) => v - pos[i]), l = Math.hypot(...dd);
        q = { pos, yaw: Math.atan2(dd[0], -dd[2]), pitch: Math.asin(-dd[1] / l), roll: 0, fov: C.fov * rad };
        if (fits(q)) break;
      }
    }
    return Object.assign(q, poseAxes(q));
  }
  // Was das Telefon selbst weiß: Neigung und Drehung aus dem Lagesensor, Bildwinkel aus den Kameradaten.
  // Simuliert mit kleinen Fehlern (Sensor ±0,5°, Bildwinkel ±1,5 %), damit die Kalibrierung sie nachgleichen muss.
  const sensorHint = q => ({ pitch: q.pitch + 0.6 * Math.PI / 180, roll: q.roll - 0.4 * Math.PI / 180, fov: q.fov * 1.015 });
  // Abstandstransformation (Chamfer 1 / √2) einer Maske
  function distTransform(mask, W, H, D) {
    const n = W * H, R2 = 1.4142;
    for (let i = 0; i < n; i++) D[i] = mask[i] ? 0 : 1e6;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = y * W + x; let d = D[i];
      if (x > 0 && D[i - 1] + 1 < d) d = D[i - 1] + 1;
      if (y > 0) {
        if (D[i - W] + 1 < d) d = D[i - W] + 1;
        if (x > 0 && D[i - W - 1] + R2 < d) d = D[i - W - 1] + R2;
        if (x < W - 1 && D[i - W + 1] + R2 < d) d = D[i - W + 1] + R2;
      }
      D[i] = d;
    }
    for (let y = H - 1; y >= 0; y--) for (let x = W - 1; x >= 0; x--) {
      const i = y * W + x; let d = D[i];
      if (x < W - 1 && D[i + 1] + 1 < d) d = D[i + 1] + 1;
      if (y < H - 1) {
        if (D[i + W] + 1 < d) d = D[i + W] + 1;
        if (x < W - 1 && D[i + W + 1] + R2 < d) d = D[i + W + 1] + R2;
        if (x > 0 && D[i + W - 1] + R2 < d) d = D[i + W - 1] + R2;
      }
      D[i] = d;
    }
    return D;
  }
  function nelderMead(fn, x0, step, iters) {
    const n = x0.length;
    let S = [x0.slice()];
    for (let i = 0; i < n; i++) { const x = x0.slice(); x[i] += step[i]; S.push(x); }
    let F = S.map(fn);
    for (let it = 0; it < iters; it++) {
      const ord = F.map((v, i) => i).sort((a, b) => F[a] - F[b]); S = ord.map(i => S[i]); F = ord.map(i => F[i]);
      const c = new Array(n).fill(0);
      for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) c[j] += S[i][j] / n;
      const pt = a => c.map((v, j) => v + a * (S[n][j] - v));
      const xr = pt(-1), fr = fn(xr);
      if (fr < F[0]) { const xe = pt(-2), fe = fn(xe); if (fe < fr) { S[n] = xe; F[n] = fe; } else { S[n] = xr; F[n] = fr; } }
      else if (fr < F[n - 1]) { S[n] = xr; F[n] = fr; }
      else {
        const xc = pt(0.5), fc = fn(xc);
        if (fc < F[n]) { S[n] = xc; F[n] = fc; }
        else for (let i = 1; i <= n; i++) { S[i] = S[i].map((v, j) => S[0][j] + 0.5 * (v - S[0][j])); F[i] = fn(S[i]); }
      }
    }
    const b = F.indexOf(Math.min(...F));
    return { x: S[b], f: F[b] };
  }
  // Abstandstransformation mit nächstem Kantenpixel (für Abgleich und Feinanpassung)
  function nearestTransform(mask, W, H, D, I) {
    const n = W * H;
    for (let i = 0; i < n; i++) { D[i] = mask[i] ? 0 : 1e9; I[i] = mask[i] ? i : -1; }
    const relax = (i, j, x, y) => { const s = I[j]; if (s < 0) return; const dx = x - s % W, dy = y - ((s / W) | 0), d = dx * dx + dy * dy; if (d < D[i]) { D[i] = d; I[i] = s; } };
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = y * W + x;
      if (x > 0) relax(i, i - 1, x, y);
      if (y > 0) { relax(i, i - W, x, y); if (x > 0) relax(i, i - W - 1, x, y); if (x < W - 1) relax(i, i - W + 1, x, y); }
    }
    for (let y = H - 1; y >= 0; y--) for (let x = W - 1; x >= 0; x--) {
      const i = y * W + x;
      if (x < W - 1) relax(i, i + 1, x, y);
      if (y < H - 1) { relax(i, i + W, x, y); if (x < W - 1) relax(i, i + W + 1, x, y); if (x > 0) relax(i, i + W - 1, x, y); }
    }
    for (let i = 0; i < n; i++) D[i] = Math.sqrt(D[i]);
  }
  // img: RGBA (Zeilen von oben). kind: 'oben' (Telefon schaut senkrecht nach unten, das sagt der Lagesensor)
  // oder sonst Stativ irgendwo um den Tisch: Richtung, Abstand und Höhe sucht die Kalibrierung selbst.
  // hint (wie ein echtes Telefon): { pitch, roll } aus dem Lagesensor, { fov } aus den Kameradaten, jeweils mit
  // kleinen Fehlern. Dann sucht die Kalibrierung nur noch Richtung und Abstand und gleicht die Hinweise fein nach.
  function calibrateFromTrack(tr, img, W, H, kind, init, hint) {
    // Bildpyramide: grob auf einer halb so großen Kopie suchen (dort verschmelzen eng liegende Linien und die
    // Suche findet leichter ins richtige Tal), dann Stufe für Stufe im größeren Bild nachführen.
    // Verkleinert wird mit dem hellsten Pixel je Block, damit dünne helle Linien nicht verschwinden.
    if (!init && W > 400) {
      const t0 = Date.now(), w2 = Math.round(W / 2), h2 = Math.round(H / 2), small = new Uint8ClampedArray(w2 * h2 * 4), f = W / w2;
      for (let y = 0; y < h2; y++) for (let x = 0; x < w2; x++) {
        let bp = -1, bl = -1;
        for (let yy = Math.floor(y * f); yy < Math.min(H, Math.floor((y + 1) * f)); yy++) for (let xx = Math.floor(x * f); xx < Math.min(W, Math.floor((x + 1) * f)); xx++) {
          const p = (yy * W + xx) * 4, l = img[p] + img[p + 1] + img[p + 2]; if (l > bl) { bl = l; bp = p; } }
        small.set([img[bp], img[bp + 1], img[bp + 2], 255], (y * w2 + x) * 4);
      }
      const coarse = calibrateFromTrack(tr, small, w2, h2, kind, null, hint);
      const fine = calibrateFromTrack(tr, img, W, H, kind, coarse.pose, hint);
      return Object.assign(fine, { ms: Date.now() - t0, evals: coarse.evals + fine.evals, coarseRms: coarse.rms * f });
    }
    const t0 = Date.now(), n = W * H, bright = new Uint8Array(n), edge = new Uint8Array(n);
    for (let i = 0, p = 0; i < n; i++, p += 4) {
      const r = img[p], g = img[p + 1], b = img[p + 2], mx = Math.max(r, g, b), mn = Math.min(r, g, b);
      if ((r + g + b) / 3 > 150 && mx - mn < 0.25 * mx) bright[i] = 1;
    }
    const ePts = [];
    for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) {
      const i = y * W + x;
      if (bright[i] && (!bright[i - 1] || !bright[i + 1] || !bright[i - W] || !bright[i + W])) { edge[i] = 1; ePts.push(i); }
    }
    const D = new Float32Array(n), NI = new Int32Array(n);
    nearestTransform(edge, W, H, D, NI);
    // Modell: Innen- und Außenkante der hellen Streifen (Linie + Rand) auf beiden Seiten, alle 2 cm
    const mp = [];
    // (an der Boxengasse liegt der Rand auf ihrer Seite um ihre Breite weiter außen)
    for (let i = 0; i < tr.N; i += 5) for (const o of [P.HALF - 0.011 + tr.wR[i], -(P.HALF - 0.011 + tr.wL[i]), P.HALF + 0.03 + tr.wR[i], -(P.HALF + 0.03 + tr.wL[i])])
      mp.push(...lanePt(tr, i, o, 0.002));
    const nm = mp.length / 3;
    // grobes Raster für die Gegenrichtung: Kanten im Bild, die das Modell nicht erklärt
    const GX = 32, GY = 18, cellOf = i => Math.floor((i % W) / W * GX) + GX * Math.floor(((i / W) | 0) / H * GY);
    const eCells = new Int32Array(GX * GY); for (const i of ePts) eCells[cellOf(i)]++;
    const occ = new Uint8Array(GX * GY);
    let evals = 0;
    const projAll = (q, out, stride = 1) => {
      const { f, r, u } = poseAxes(q), fl = H / 2 / Math.tan(q.fov / 2), C = q.pos;
      for (let k = 0, j = 0; k < mp.length; k += 3 * stride, j += 2 * stride) {
        const dx = mp[k] - C[0], dy = mp[k + 1] - C[1], dz = mp[k + 2] - C[2], zc = f[0] * dx + f[1] * dy + f[2] * dz;
        if (zc < 0.05) { out[j] = -1e4; out[j + 1] = -1e4; continue; }
        out[j] = W / 2 + fl * (r[0] * dx + r[1] * dy + r[2] * dz) / zc; out[j + 1] = H / 2 - fl * (u[0] * dx + u[1] * dy + u[2] * dz) / zc;
      }
      return out;
    };
    const buf = new Float64Array(nm * 2);
    // Abweichung von den Sensorwerten kostet etwas (wenig: im vollen Bild entscheiden die Kanten)
    const prior = q => !hint ? 0 : 0.08 * (((q.pitch - hint.pitch) / 0.0175) ** 2 + ((q.roll - hint.roll) / 0.0175) ** 2 + ((q.fov / hint.fov - 1) / 0.02) ** 2);
    const cost = (q, cap, stride = 1) => {
      evals++;
      if (!(q.fov > 0.3 && q.fov < 2) || q.pos[1] < 0.2) return 1e3;
      const pr = prior(q);
      projAll(q, buf, stride); occ.fill(0);
      let s1 = 0;
      for (let j = 0; j < buf.length; j += 2 * stride) {
        const x = Math.round(buf[j]), y = Math.round(buf[j + 1]);
        if (x < 0 || y < 0 || x >= W || y >= H) { s1 += cap; continue; }
        const i = y * W + x; s1 += Math.min(cap, D[i]); occ[cellOf(i)] = 1;
      }
      let miss = 0;
      for (let c = 0; c < GX * GY; c++) if (eCells[c] && !occ[c]) miss += eCells[c];
      return s1 * stride / nm + cap * miss / Math.max(1, ePts.length) + pr;
    };
    const rad = Math.PI / 180;
    const lookQ = (pos, tgt, fov) => { const d = tgt.map((v, i) => v - pos[i]), l = Math.hypot(...d);
      return { pos, yaw: Math.atan2(d[0], -d[2]), pitch: Math.asin(-d[1] / l), roll: 0, fov }; };
    const toQ = x => ({ pos: [x[0], x[1], x[2]], yaw: x[3], pitch: x[4], roll: x[5], fov: x[6] });
    const toX = q => [...q.pos, q.yaw, q.pitch, q.roll, q.fov];
    // 1. Grobsuche: Telefon schaut ungefähr auf die Tischmitte
    const starts = [];
    if (hint && kind !== 'oben') {
      // Neigung und Bildwinkel bekannt: nur noch Richtung (15°-Schritte), Abstand und Zielpunkt
      for (let az = 0; az < 360; az += 15) { const a = az * rad, ca = Math.cos(a), sa = Math.sin(a), el = hint.pitch;
        for (let d = 1.0; d <= 5.01; d += 0.1) for (const off of [-0.25, 0, 0.25]) for (const dep of [-0.2, 0, 0.2]) {
          const tgt = [off * ca + dep * sa, 0, -off * sa + dep * ca], q = lookQ([tgt[0] + d * Math.cos(el) * sa, d * Math.sin(el), tgt[2] + d * Math.cos(el) * ca], tgt, hint.fov);
          q.roll = hint.roll; starts.push(q);
        } }
    } else if (kind === 'oben') {
      for (let hgt = 1.2; hgt <= 4.01; hgt += 0.1) for (const fv of hint ? [hint.fov / rad] : [36, 42, 48, 54, 60, 66, 72]) for (const yw of [0, 90, 180, 270])
        starts.push({ pos: [0, hgt, 0.01], yaw: yw * rad, pitch: 89.5 * rad, roll: 0, fov: fv * rad });
    } else {
      // ringsum in 15°-Schritten, Blick auf die Tischmitte oder etwas daneben
      for (let az = 0; az < 360; az += 15) { const a = az * rad, ca = Math.cos(a), sa = Math.sin(a);
        for (let d = 1.2; d <= 4.41; d += 0.25) for (let el = 20; el <= 72; el += 6) for (const fv of [40, 52, 64]) for (const off of [-0.2, 0, 0.2]) {
          const tgt = [off * ca, 0, -off * sa];
          starts.push(lookQ([tgt[0] + d * Math.cos(el * rad) * sa, d * Math.sin(el * rad), tgt[2] + d * Math.cos(el * rad) * ca], tgt, fv * rad));
        } }
    }
    // Grobsuche mit jedem vierten Modellpunkt; von den besten verschiedene Richtungen behalten
    let top = [];
    if (!init) {
      const seen = new Set();
      for (const c of starts.map(q => ({ q, f: cost(q, 20, 4) })).sort((a, b) => a.f - b.f)) {
        const k = Math.round(c.q.yaw / (20 * rad)) + ':' + Math.round(c.q.pitch / (12 * rad));
        if (seen.has(k)) continue; seen.add(k); top.push(c); if (top.length >= 10) break;
      }
    }
    // 2. Nelder-Mead von den besten Startpunkten
    let best = init ? { x: toX(init), f: 0 } : null;
    const fin = [];
    // Suche in Größen, die das Bild getrennt verändern: Zielpunkt auf dem Tisch, Bildmaßstab (Abstand × tan(Bildwinkel/2)),
    // Blickrichtung, Bildwinkel. Abstand und Bildwinkel allein bilden ein langes Tal, in dem die Suche stehen bleibt.
    const toQ2 = x => { const fov = x[6], d = Math.exp(x[2]) / Math.tan(fov / 2), cp = Math.cos(x[4]), sp = Math.sin(x[4]), cy = Math.cos(x[3]), sy = Math.sin(x[3]);
      return { pos: [x[0] - d * cp * sy, d * sp, x[1] + d * cp * cy], yaw: x[3], pitch: x[4], roll: x[5], fov }; };
    const toX2 = q => { const { f } = poseAxes(q), t = -q.pos[1] / f[1], d = t;
      return [q.pos[0] + f[0] * t, q.pos[2] + f[2] * t, Math.log(d * Math.tan(q.fov / 2)), q.yaw, q.pitch, q.roll, q.fov]; };
    // Sensorwerte bekannt: um jeden Grob-Kandidaten ein feines Gitter in Zielpunkt, Maßstab und Richtung
    if (hint && top.length) {
      const fine = [];
      for (const c of top) { const x0 = toX2(c.q); let bestL = null;
        for (let a = -3; a <= 3; a++) for (let b = -3; b <= 3; b++) for (let m = -3; m <= 3; m++) for (let y = -3; y <= 3; y++) {
          const x = x0.slice(); x[0] += a * 0.05; x[1] += b * 0.05; x[2] += m * 0.04; x[3] += y * 3 * rad;
          const f = cost(toQ2(x), 20, 2); if (!bestL || f < bestL.f) bestL = { q: toQ2(x), f };
        }
        fine.push(bestL); }
      top = fine.sort((a, b) => a.f - b.f);
    }
    const coarseTop = top.slice();
    // erst alle Kandidaten kurz verbessern, dann die drei besten gründlich
    // Mit Sensorwerten: Neigung, Drehung und Bildwinkel festhalten und nur Zielpunkt, Maßstab, Richtung suchen
    const nmS = (x0, cap, step, it) => {
      if (!hint) return nelderMead(x => cost(toQ2(x), cap), x0, step, it);
      const fix = x => [x[0], x[1], x[2], x[3], hint.pitch, hint.roll, hint.fov];
      const r = nelderMead(x => cost(toQ2(fix(x)), cap), x0.slice(0, 4), step.slice(0, 4), it);
      return { x: fix(r.x), f: r.f };
    };
    top = top.map(c => nmS(toX2(c.q), 20, [0.05, 0.05, 0.05, 0.04, 0.04, 0.02, 0.08], 220))
      .sort((a, b) => a.f - b.f).slice(0, 3);
    for (const s of top) {
      let r = nmS(s.x, 20, [0.04, 0.04, 0.04, 0.02, 0.02, 0.015, 0.06], 300);
      r = nmS(r.x, 6, [0.02, 0.02, 0.02, 0.01, 0.01, 0.006, 0.04], 400);
      r = nelderMead(x => cost(toQ2(x), 6), r.x, [0.01, 0.01, 0.01, 0.005, 0.005, 0.004, 0.03], 300);
      r = { x: toX(toQ2(r.x)), f: r.f };
      fin.push(r);
      if (!best || r.f < best.f) best = r;
    }
    if (init) fin.push(best);
    // dazu die Grob-Kandidaten direkt: die Kantenzuordnung (ICP) zieht von weit her besser als die Simplex-Suche
    for (const c of coarseTop) fin.push({ x: toX(c.q), wide: true });
    // 3. Feinanpassung (Gauss-Newton mit Dämpfung) auf die nächsten Kantenpixel, für jeden Kandidaten; der beste gewinnt
    const eps = [1e-3, 1e-3, 1e-3, 2e-4, 2e-4, 2e-4, 2e-4], pj = new Float64Array(nm * 2), pk = new Float64Array(nm * 2);
    const ts = Math.max(1, W / 640);
    const refine = (x0, wide) => {
    let x = x0.slice(), rms = 0, used = 0;
    for (const thr0 of (wide ? [40, 28, 20, 14, 10, 7, 5, 4, 3, 2.5, 2, 2, 1.5, 1.5, 1.5, 1.5] : [10, 6, 4, 3, 2.5, 2, 2, 1.5, 1.5, 1.5, 1.5, 1.5, 1.5])) {
      const thr = thr0 * (init ? ts : 1);
      projAll(toQ(x), pj);
      const idx = [], tx = [], ty = [];
      for (let j = 0; j < pj.length; j += 2) {
        const u = Math.round(pj[j]), v = Math.round(pj[j + 1]);
        if (u < 0 || v < 0 || u >= W || v >= H || D[v * W + u] > thr) continue;
        const e = NI[v * W + u]; idx.push(j); tx.push(e % W); ty.push((e / W) | 0);
      }
      if (idx.length < 30) break;
      const J = idx.map(() => [new Float64Array(7), new Float64Array(7)]);
      for (let p = 0; p < 7; p++) {
        const x2 = x.slice(); x2[p] += eps[p]; projAll(toQ(x2), pk);
        idx.forEach((j, k) => { J[k][0][p] = (pk[j] - pj[j]) / eps[p]; J[k][1][p] = (pk[j + 1] - pj[j + 1]) / eps[p]; });
      }
      const A = Array.from({ length: 7 }, () => new Array(7).fill(0)), g = new Array(7).fill(0);
      let ss = 0;
      idx.forEach((j, k) => {
        const r0 = pj[j] - tx[k], r1 = pj[j + 1] - ty[k]; ss += r0 * r0 + r1 * r1;
        for (let a = 0; a < 7; a++) { g[a] -= J[k][0][a] * r0 + J[k][1][a] * r1; for (let b = 0; b < 7; b++) A[a][b] += J[k][0][a] * J[k][0][b] + J[k][1][a] * J[k][1][b]; }
      });
      for (let a = 0; a < 7; a++) A[a][a] *= 1.05;
      if (hint) { // Sensorwerte als weiche Vorgabe
        const n = idx.length;
        for (const [k, hv, sg] of [[4, hint.pitch, 0.0175], [5, hint.roll, 0.0175], [6, hint.fov, 0.02 * hint.fov]]) { const wp = n * 0.05 / (sg * sg); A[k][k] += wp; g[k] -= wp * (x[k] - hv); }
      }
      const dx = solveLin(A, g);
      if (dx.some(v => !isFinite(v))) break;
      x = x.map((v, i) => v + dx[i]);
      rms = Math.sqrt(ss / idx.length); used = idx.length;
    }
    return { x, rms, used, f: cost(toQ(x), 6) };
    };
    const all = fin.map(r => Object.assign(refine(r.x, r.wide), { from: r }));
    let res = all.sort((a, b) => a.f - b.f)[0];
    // zum Schluss: Simplex-Feinsuche im vollen Bild (Bildwinkel und Abstand gegeneinander), dann noch einmal Kanten
    { let r = nelderMead(x => cost(toQ2(x), 10), toX2(toQ(res.x)), [0.03, 0.03, 0.025, 0.012, 0.012, 0.006, 0.03], 300);
      r = nelderMead(x => cost(toQ2(x), 4), r.x, [0.006, 0.006, 0.006, 0.003, 0.003, 0.002, 0.01], 350);
      const r2 = refine(toX(toQ2(r.x)), false); if (r2.f < res.f) res = r2; }
    const { rms, used } = res, q = toQ(res.x);
    return { cam: camFromPose(q, W, H), pose: q, rms, used, model: nm, evals, ms: Date.now() - t0, edgePx: ePts.length, costFn: cost };
  }

  // Sichtstrahl → alle Stellen der Strecke, an denen ein Auto (Karosserie in CAR_H über der Fahrbahn)
  // diesen Bildpunkt erzeugen kann. Auf flacher Strecke genau eine, an der Brücke zwei (oben und unten).
  function localize(tr, ray) {
    const { C, d } = ray, out = [];
    let cur = null, lastI = -2;
    for (let i = 0; i < tr.N; i++) {
      let t = (tr.h[i] + P.CAR_H - C[1]) / d[1];
      let dx = C[0] + d[0] * t - tr.x[i], dz = C[2] + d[2] * t - tr.z[i];
      const bk = tr.bk[i];
      let dy = 0;
      if (bk) { // Steilkurve: Schnitt mit der geneigten Ebene in Dachhöhe
        const sb = Math.sin(bk), nb = [-tr.tz[i] * sb, Math.cos(bk), tr.tx[i] * sb], y0 = tr.h[i] + EDGE * Math.abs(sb);
        t = (P.CAR_H - (nb[0] * (C[0] - tr.x[i]) + nb[1] * (C[1] - y0) + nb[2] * (C[2] - tr.z[i]))) / (nb[0] * d[0] + nb[1] * d[1] + nb[2] * d[2]);
        dx = C[0] + d[0] * t - tr.x[i]; dz = C[2] + d[2] * t - tr.z[i]; dy = C[1] + d[1] * t - y0;
      }
      const wide = tr.wR[i] + tr.wL[i]; // Boxengasse: Fahrbahn dort breiter
      if (dx * dx + dz * dz > (wide ? 0.06 : 0.03)) continue;
      const along = dx * tr.tx[i] + dz * tr.tz[i];
      let o = -dx * tr.tz[i] + dz * tr.tx[i];
      if (bk) o = o * Math.cos(bk) - dy * Math.sin(bk);
      if (Math.abs(along) > tr.ds || o > P.HALF + 0.03 + tr.wR[i] || o < -(P.HALF + 0.03 + tr.wL[i])) continue;
      const q = Math.abs(along);
      if (cur && i === lastI + 1) { if (q < cur.q) Object.assign(cur, { i, along, o, q }); cur.i1 = i; }
      else { cur = { i0: i, i1: i, i, along, o, q }; out.push(cur); }
      lastI = i;
    }
    if (out.length > 1 && out[0].i0 === 0 && out[out.length - 1].i1 === tr.N - 1) {
      const a = out.shift(), b = out[out.length - 1];
      if (a.q < b.q) Object.assign(b, { i: a.i, along: a.along, o: a.o, q: a.q });
    }
    return out.map(c => ({ s: wrap(c.i * tr.ds + c.along, tr.L), o: c.o, h: tr.h[c.i] }));
  }


  // ---------- Bunte Autos: Lackierungen, Vordergrund, Aussehen, Zuordnung ----------
  // Lackierungen vereinfacht nach Carrera-DIGITAL-132-Modellen (nur Farbflächen, keine Logos).
  // Flächen: top (Draufsicht, u = hinten→vorn, v = rechts→links), side (u = hinten→vorn, v = unten→oben).
  // Ops: ['fill',c] ['rect',u0,u1,v0,v1,c] ['rays',cu,cv,n,c] ['num',cu,cv,r(m),c,text,textColor]
  //      ['streak',u0,v0,u1,v1,w(m),c] ['checker',u0,u1,c1,c2,k] ['txt',cu,cv,h(m),text,c]
  const W_ = 0xf2f2f2, BK = 0x151515;
  const LIVERIES = [
    { name: 'Lancia Beta Montecarlo Nr. 14', short: 'Lancia 14', art: '20031064', ui: '#ff5a5a', roof: 0xd81e28, wing: 0xd81e28,
      top: [['fill', W_], ['rays', 0.72, 0.5, 9, 0xd81e28], ['rect', 0, 0.12, 0, 1, 0xd81e28]],
      side: [['fill', W_], ['rays', 0.5, 0.6, 9, 0xd81e28], ['rect', 0, 1, 0, 0.22, 0xd81e28], ['num', 0.47, 0.58, 0.0065, W_, '14', BK]] },
    { name: 'Lancia Beta Montecarlo Nr. 31', short: 'Lancia 31', art: '20032081', ui: '#ff9a3c', roof: 0xdcdcdc, wing: BK,
      top: [['fill', 0xe0301e], ['rays', 0.72, 0.5, 9, BK], ['rect', 0.9, 1, 0, 1, BK]],
      side: [['fill', 0xe0301e], ['rays', 0.5, 0.6, 9, BK], ['rect', 0, 1, 0, 0.22, BK], ['num', 0.47, 0.58, 0.0065, W_, '31', BK]] },
    { name: 'Lancia Beta Montecarlo Nr. 54', short: 'Lancia 54', art: '20032030', ui: '#5b8cff', roof: 0x1f4fb8, wing: 0x1f4fb8,
      top: [['fill', 0x1f4fb8], ['rays', 0.72, 0.5, 9, 0xd8e8f6]],
      side: [['fill', 0x1f4fb8], ['rays', 0.5, 0.6, 9, 0xd8e8f6], ['num', 0.47, 0.58, 0.0065, W_, '54', BK]] },
    { name: 'Ferrari 296 GT3 Nr. 1', short: 'Ferrari 1', art: '20032054', ui: '#f4f4f4', roof: BK, wing: BK,
      top: [['fill', W_], ['rect', 0, 0.38, 0, 1, 0xd8202a], ['rect', 0.68, 0.9, 0.3, 0.7, BK], ['rect', 0.96, 1, 0, 1, 0x3aa04a]],
      side: [['fill', 0xd8202a], ['rect', 0.5, 1, 0.4, 1, W_], ['rect', 0, 1, 0, 0.14, 0x3aa04a], ['num', 0.66, 0.62, 0.006, W_, '1', 0xd8202a]] },
    { name: 'Porsche 911 GT3 R Nr. 14', short: 'Porsche 14', art: '20032111', ui: '#ff9fb0', roof: BK, wing: BK,
      top: [['fill', W_], ['rect', 0, 0.5, 0, 1, 0xd01c24], ['rect', 0.42, 0.5, 0, 1, BK]],
      side: [['fill', W_], ['rect', 0, 0.55, 0.3, 1, 0xd01c24], ['rect', 0, 1, 0, 0.22, BK], ['num', 0.72, 0.62, 0.006, W_, '14', BK]] },
    { name: 'Porsche 911 GT3 R Nr. 25', short: 'Porsche 25', art: '20032065', ui: '#ffb347', roof: 0xe5481c, wing: 0xe5481c,
      top: [['fill', 0xe5481c], ['streak', 0.15, 0.2, 0.45, 0.8, 0.004, 0xc9a43a], ['streak', 0.55, 0.75, 0.85, 0.25, 0.004, 0xc9a43a], ['rect', 0.6, 0.66, 0, 1, 0xf5d21c]],
      side: [['fill', 0xe5481c], ['streak', 0.1, 0.3, 0.5, 0.9, 0.003, 0xc9a43a], ['streak', 0.6, 0.2, 0.95, 0.7, 0.003, 0xc9a43a], ['num', 0.5, 0.6, 0.006, 0xf5d21c, '25', BK]] },
    { name: 'NASCAR Camaro Nr. 48', short: 'Camaro 48', art: '20032092', ui: '#e05aa0', roof: BK, wing: 0xa8286c,
      top: [['fill', BK], ['rect', 0, 0.45, 0, 1, 0xa8286c], ['txt', 0.55, 0.5, 0.03, '48', W_]],
      side: [['fill', 0xa8286c], ['rect', 0.62, 1, 0, 1, BK], ['txt', 0.4, 0.55, 0.016, '48', W_]] },
    { name: 'Ford Mustang GTY „New Crow“', short: 'Mustang Crow', art: '20032066', ui: '#b8c0c8', roof: BK, wing: 0xd8261e,
      top: [['fill', 0xa9aeb4], ['rect', 0.6, 0.97, 0, 1, 0x3f7d2a], ['checker', 0.92, 1, 0xf2c41a, 0xd8261e, 14]],
      side: [['fill', 0xa9aeb4], ['rect', 0, 0.5, 0, 0.25, 0x2a2a2a], ['checker', 0.9, 1, 0xf2c41a, 0xd8261e, 10]] },
    { name: 'Ford Mustang GT3 Nr. 64 (blau)', short: 'Mustang 64 blau', art: '20032051', ui: '#7fb2ff', roof: 0xeeeeee, wing: BK,
      top: [['fill', 0x1a2766], ['streak', 0.62, 0.22, 0.95, 0.05, 0.004, 0x4ea6e6], ['streak', 0.62, 0.78, 0.95, 0.95, 0.004, 0x4ea6e6], ['rect', 0, 0.1, 0, 1, 0xc8202a]],
      side: [['fill', 0x1a2766], ['streak', 0.55, 0.25, 1, 0.65, 0.003, 0x4ea6e6], ['rect', 0, 0.12, 0.3, 1, W_], ['num', 0.62, 0.55, 0.006, W_, '64', 0xc8202a]] },
    { name: 'Ford Mustang GT3 Nr. 64 (bunt)', short: 'Mustang 64 bunt', art: '20032050', ui: '#ffd23c', roof: 0xeeeeee, wing: BK,
      top: [['fill', 0xd8261e], ['rect', 0, 0.3, 0, 1, 0x2a6fd0], ['rect', 0.8, 1, 0, 1, W_], ['rect', 0.88, 1, 0, 0.5, 0xf2c41a]],
      side: [['fill', 0xd8261e], ['rect', 0, 0.3, 0, 1, 0x4ea6e6], ['rect', 0.6, 0.82, 0, 1, 0xf2c41a], ['rect', 0.82, 1, 0, 1, W_], ['num', 0.45, 0.6, 0.006, W_, '64', BK]] },
  ];
  const BODY = { len: 0.135, wid: 0.058, y0: 0.006, y1: 0.026 }; // Karosseriemaße (m)
  // Farbe einer Fläche an (u, v); für Texturen und synthetische Testbilder
  function liveryAt(liv, face, u, v) {
    const L = BODY.len, Wd = face === 'top' ? BODY.wid : BODY.y1 - BODY.y0;
    let col = 0;
    for (const op of liv[face]) {
      const k = op[0];
      if (k === 'fill') col = op[1];
      else if (k === 'rect') { if (u >= op[1] && u <= op[2] && v >= op[3] && v <= op[4]) col = op[5]; }
      else if (k === 'rays') { const a = Math.atan2((v - op[2]) * Wd, (u - op[1]) * L); if (Math.floor((a + Math.PI) / (2 * Math.PI) * 2 * op[3]) % 2 === 0) col = op[4]; }
      else if (k === 'num') { if (Math.hypot((u - op[1]) * L, (v - op[2]) * Wd) < op[3]) col = op[4]; }
      else if (k === 'streak') {
        const ax = op[1] * L, ay = op[2] * Wd, bx = op[3] * L, by = op[4] * Wd, px = u * L, py = v * Wd;
        const t = clamp(((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1);
        if (Math.hypot(px - ax - t * (bx - ax), py - ay - t * (by - ay)) < op[5]) col = op[6];
      } else if (k === 'checker') { if (u >= op[1] && u <= op[2]) col = (Math.floor(u * op[5] * 3) + Math.floor(v * op[5])) % 2 ? op[3] : op[4]; }
      else if (k === 'txt') { // Ziffern als grobe Fläche (die Szene malt echte Ziffern)
        const hw = op[3] * 0.32 * op[4].length / L, hh = op[3] * 0.5 / Wd;
        if (Math.abs(u - op[1]) < hw && Math.abs(v - op[2]) < hh && (Math.floor((u - op[1] + hw) * L / 0.003) % 2 === 0)) col = op[5];
      }
    }
    return col;
  }

  // Farbklasse eines Pixels: 0 schwarz, 1 dunkelgrau, 2 hellgrau, 3 weiß, 4–11 Farbton in 45°-Schritten
  const NB = 12;
  function colorBin(r, g, b) {
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    if (mx < 50) return 0;
    if (mx - mn < 0.25 * mx) return mx < 115 ? 1 : mx < 190 ? 2 : 3;
    const d = mx - mn;
    let h = mx === r ? (g - b) / d : mx === g ? 2 + (b - r) / d : 4 + (r - g) / d;
    h = (h * 60 + 360 + 22.5) % 360;
    return 4 + Math.floor(h / 45);
  }

  // Bildbereich, in dem Autos sein können: Bahnband in Fahrbahn- bis Dachhöhe, aus der Kalibrierung
  function buildRoi(tr, cam, W, H) {
    const m = new Uint8Array(W * H), wB = P.HALF + 0.04, step = Math.max(1, Math.round(0.008 / tr.ds));
    const quad = q => {
      let x0 = W, x1 = -1, y0 = H, y1 = -1;
      for (const [x, y] of q) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
      x0 = Math.max(0, Math.floor(x0)); x1 = Math.min(W - 1, Math.ceil(x1)); y0 = Math.max(0, Math.floor(y0)); y1 = Math.min(H - 1, Math.ceil(y1));
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
        let pos = 0, neg = 0;
        for (let k = 0; k < 4; k++) { const a = q[k], b = q[(k + 1) & 3], cr = (b[0] - a[0]) * (y + 0.5 - a[1]) - (b[1] - a[1]) * (x + 0.5 - a[0]); if (cr >= 0) pos++; if (cr <= 0) neg++; }
        if (pos === 4 || neg === 4) m[y * W + x] = 1;
      }
    };
    for (const hh of [0, 0.03, 0.055]) for (let i = 0; i < tr.N; i += step) {
      const j = (i + step) % tr.N, P4 = [[i, wB + tr.wR[i]], [j, wB + tr.wR[j]], [j, -wB - tr.wL[j]], [i, -wB - tr.wL[i]]].map(([k, o]) => project(cam, ...lanePt(tr, k, o, hh)));
      if (P4.some(p => !isFinite(p[0]))) continue;
      quad(P4);
    }
    const idx = []; for (let i = 0; i < W * H; i++) if (m[i]) idx.push(i);
    return { mask: m, idx: Int32Array.from(idx), W, H, bias: buildBias(tr, cam) };
  }

  // Wie viele Pixel ein Auto an dieser Stelle ungefähr bedeckt (Dach plus die zur Kamera gewandte Seite)
  function carAreaPx(tr, cam, s, o) {
    const a = at(tr, s), B = BODY, pt = (al, la, y) => { const q = laneAt(a, o + la, y); return project(cam, q[0] + a.tx * al, q[1], q[2] + a.tz * al); };
    const area = q => Math.abs(q.reduce((acc, p, k) => { const r = q[(k + 1) % q.length]; return acc + p[0] * r[1] - r[0] * p[1]; }, 0)) / 2;
    const top = area([pt(-B.len / 2, -B.wid / 2, B.y1), pt(B.len / 2, -B.wid / 2, B.y1), pt(B.len / 2, B.wid / 2, B.y1), pt(-B.len / 2, B.wid / 2, B.y1)]);
    const sd = sg => area([pt(-B.len / 2, sg * B.wid / 2, B.y0), pt(B.len / 2, sg * B.wid / 2, B.y0), pt(B.len / 2, sg * B.wid / 2, B.y1), pt(-B.len / 2, sg * B.wid / 2, B.y1)]);
    return top + Math.max(sd(1), sd(-1));
  }

  // Der Schwerpunkt der Silhouette liegt je nach Blickwinkel nicht über der Fahrzeugmitte. Aus dem
  // Umriss eines 1:32-Autos (Kasten plus Kabine) wird für jede Stelle der Versatz vorab berechnet.
  function buildBias(tr, cam) {
    const step = Math.max(1, Math.round(0.02 / tr.ds)), n = Math.ceil(tr.N / step), B = BODY;
    const out = [new Float32Array(n * 2), new Float32Array(n * 2)];
    const hull = pts => { pts.sort((a, b) => a[0] - b[0] || a[1] - b[1]); const cr = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
      const lo = [], up = []; for (const p of pts) { while (lo.length > 1 && cr(lo[lo.length - 2], lo[lo.length - 1], p) <= 0) lo.pop(); lo.push(p); }
      for (let i = pts.length - 1; i >= 0; i--) { const p = pts[i]; while (up.length > 1 && cr(up[up.length - 2], up[up.length - 1], p) <= 0) up.pop(); up.push(p); }
      return lo.slice(0, -1).concat(up.slice(0, -1)); };
    for (const lane of [0, 1]) for (let k = 0; k < n; k++) {
      const i = k * step, a = at(tr, i * tr.ds), o = laneOff(lane);
      const pt = (al, la, y) => { const q = laneAt(a, o + la, y); return project(cam, q[0] + a.tx * al, q[1], q[2] + a.tz * al); };
      const pts = [];
      for (const al of [-B.len / 2, B.len / 2]) for (const la of [-B.wid / 2, B.wid / 2]) for (const y of [B.y0, B.y1]) pts.push(pt(al, la, y));
      for (const al of [-0.033, 0.017]) for (const la of [-0.022, 0.022]) pts.push(pt(al, la, 0.0405));
      const h = hull(pts);
      let A = 0, cx = 0, cy = 0;
      for (let j = 0; j < h.length; j++) { const p = h[j], q = h[(j + 1) % h.length], c = p[0] * q[1] - q[0] * p[1]; A += c; cx += (p[0] + q[0]) * c; cy += (p[1] + q[1]) * c; }
      if (Math.abs(A) < 1e-9) continue;
      cx /= 3 * A; cy /= 3 * A;
      const cs = localize(tr, rayFrom(cam, cx, cy)), s0 = i * tr.ds;
      if (!cs.length) continue;
      const c = cs.reduce((x, y) => Math.abs(wrapSigned(y.s - s0, tr.L)) < Math.abs(wrapSigned(x.s - s0, tr.L)) ? y : x);
      const ds = wrapSigned(c.s - s0, tr.L), dO = c.o - o;
      if (Math.abs(ds) < 0.1 && Math.abs(dO) < 0.06) { out[lane][k * 2] = ds; out[lane][k * 2 + 1] = dO; }
    }
    return { step, n, t: out };
  }
  // Sichtbarkeit je Stelle und Spur, aus Kameralage und Streckenmodell: Anteil der Karosseriepunkte, die im Bild
  // liegen und nicht unter einem höheren Streckenteil (Fahrbahndecke mit Rand) verschwinden. Damit weiß die KI,
  // wo Tunnel sind: Dort fehlt ein Auto im Bild erwartungsgemäß, und es fährt mit dem Modell weiter.
  function buildVis(tr, cam, W, H) {
    const step = Math.max(1, Math.round(0.02 / tr.ds)), n = Math.ceil(tr.N / step), R = P.HALF + 0.035, G = 0.05;
    const v = [new Float32Array(n), new Float32Array(n)], cells = new Map(), key = (a, b) => a * 100003 + b;
    let hMax = 0;
    for (let i = 0; i < tr.N; i++) {
      if (tr.h[i] < 0.03) continue;
      hMax = Math.max(hMax, tr.h[i]);
      for (let a = Math.floor((tr.x[i] - R) / G); a <= Math.floor((tr.x[i] + R) / G); a++)
        for (let b = Math.floor((tr.z[i] - R) / G); b <= Math.floor((tr.z[i] + R) / G); b++) {
          const k = key(a, b); let l = cells.get(k); if (!l) cells.set(k, l = []); l.push(i);
        }
    }
    const C = cam.C, B = BODY;
    const covered = (x, y, z, hCar) => {
      const l = cells.get(key(Math.floor(x / G), Math.floor(z / G))); if (!l) return false;
      for (const j of l) if (tr.h[j] > hCar + 0.03 && y > tr.h[j] - 0.013 && y < tr.h[j] + 0.002 && (tr.x[j] - x) ** 2 + (tr.z[j] - z) ** 2 < R * R) return true;
      return false;
    };
    const pts = [[0, 0, 0.034], [0.05, 0, B.y1], [-0.05, 0, B.y1], [0, B.wid / 2, B.y1], [0, -B.wid / 2, B.y1]];
    for (const lane of [0, 1]) for (let k = 0; k < n; k++) {
      const i = k * step, o = laneOff(lane), hc = tr.h[i], bk = tr.bk[i];
      // Steilkurve: Normale der geneigten Fahrbahn; liegt die Kamera unter ihrer Ebene, verdeckt die Bahn das Auto
      const nb = bk ? [-tr.tz[i] * Math.sin(bk), Math.cos(bk), tr.tx[i] * Math.sin(bk)] : null;
      let seen = 0;
      for (const [al, la, y] of pts) {
        const q = lanePt(tr, i, o + la, y), X = q[0] + tr.tx[i] * al, Y = q[1], Z = q[2] + tr.tz[i] * al, [u, vv] = project(cam, X, Y, Z);
        if (!(u >= 0 && u < W && vv >= 0 && vv < H)) continue;
        const dx = C[0] - X, dy = C[1] - Y, dz = C[2] - Z, len = Math.hypot(dx, dy, dz);
        let hid = nb ? (nb[0] * dx + nb[1] * dy + nb[2] * dz) / len < 0.05 : false;
        if (hMax > hc + 0.03 && dy > 0) {
          const tEnd = Math.min(len, (hMax + 0.003 - Y) / dy * len);
          for (let t = 0.004; t < tEnd && !hid; t += 0.004) hid = covered(X + dx * t / len, Y + dy * t / len, Z + dz * t / len, hc);
        }
        if (!hid) seen++;
      }
      v[lane][k] = seen / pts.length;
    }
    return { step, n, v };
  }
  const visAt = (b, s, lane) => { const V = b.vis; if (!V) return 1; return V.v[lane][Math.floor(wrap(s, b.tr.L) / b.tr.ds / V.step) % V.n]; };
  // Liegt die Strecke zwischen s0 und s1 (in Fahrtrichtung) irgendwo im Verdeckten?
  const hiddenOn = (b, s0, s1, lane) => { if (!b.vis) return false; const d = wrap(s1 - s0, b.tr.L); if (d > b.tr.L / 2) return visAt(b, s1, lane) < 0.5;
    for (let x = 0; x <= d + 1e-9; x += 0.04) if (visAt(b, s0 + x, lane) < 0.5) return true; return visAt(b, s1, lane) < 0.5; };

  function unbias(tr, bias, c) {
    if (!bias) return c;
    const lane = c.o >= 0 ? 0 : 1, k = Math.round(c.s / tr.ds / bias.step) % bias.n, t = bias.t[lane];
    return { ...c, s: wrap(c.s - t[k * 2], tr.L), o: c.o - t[k * 2 + 1] };
  }

  // Vordergrund gegen das Hintergrundbild (Bahn ohne Autos), Schatten heraus, Flecken bilden.
  // preds: [{ id, u, v }] vorhergesagte Bildlage aller Autos: Liegen zwei in einem Fleck, wird er geteilt.
  function detectCars(img, bg, roi, cam, tr, opt = {}) {
    const { W, H, idx } = roi, n = W * H, sc = W / 854;
    const fg = opt.fg || new Uint8Array(n); fg.fill(0);
    const thr = opt.thr || 30;
    for (const i of idx) {
      const p = i * 4, r = img[p], g = img[p + 1], b = img[p + 2], R = bg[p], G = bg[p + 1], B_ = bg[p + 2];
      const d1 = Math.abs(r - R), d2 = Math.abs(g - G), d3 = Math.abs(b - B_);
      if (Math.max(d1, d2, d3) < thr && d1 + d2 + d3 < 2 * thr) continue; // auch schwarze Teile auf dunklem Asphalt
      // Schatten: gleiche Farbe, nur dunkler (nur auf hellem Untergrund deutlich zu sehen)
      const l = r + g + b, Lb = R + G + B_;
      if (Lb > 330 && l < Lb * 0.92 && l > Lb * 0.3) {
        const cd = Math.abs(r / l - R / Lb) + Math.abs(g / l - G / Lb) + Math.abs(b / l - B_ / Lb);
        if (cd < 0.07) { fg[i] = 2; continue; }
      }
      fg[i] = 1;
    }
    // zusammenhängende Flecken (Nachbarschaft ±2 px schließt Lücken)
    const lab = opt.lab || new Int32Array(n); lab.fill(0);
    const comps = [], minA = Math.max(12, Math.round((opt.minArea || 40) * sc * sc)), stack = [];
    let nl = 0;
    for (const i0 of idx) {
      if (fg[i0] !== 1 || lab[i0]) continue;
      nl++; lab[i0] = nl; stack.length = 0; stack.push(i0);
      const pix = [];
      while (stack.length) {
        const i = stack.pop(); pix.push(i);
        const x = i % W, y = (i / W) | 0;
        for (let dy = -2; dy <= 2; dy++) { const yy = y + dy; if (yy < 0 || yy >= H) continue;
          for (let dx = -2; dx <= 2; dx++) { const xx = x + dx; if (xx < 0 || xx >= W) continue;
            const j = yy * W + xx; if (fg[j] === 1 && !lab[j]) { lab[j] = nl; stack.push(j); } } }
      }
      if (pix.length >= minA) comps.push(pix);
    }
    // geteilte Flecken: zwei oder mehr vorhergesagte Autos im selben Fleck.
    // Jede Vorhersage gehört zu höchstens einem Fleck: dem, in dessen Rahmen sie liegt, sonst dem nächsten in der Nähe.
    const parts = [], boxes = comps.map(pix => { let x0 = W, x1 = 0, y0 = H, y1 = 0;
      for (const i of pix) { const x = i % W, y = (i / W) | 0; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } return [x0, y0, x1, y1]; });
    const owner = (opt.preds || []).map(p => {
      let best = -1, bd = Infinity;
      boxes.forEach(([x0, y0, x1, y1], k) => {
        const dx = Math.max(x0 - p.u, 0, p.u - x1), dy = Math.max(y0 - p.v, 0, p.v - y1), d = Math.hypot(dx, dy);
        if (d <= 3 + 0.35 * Math.max(x1 - x0, y1 - y0) && d < bd) { bd = d; best = k; }
      });
      return best;
    });
    for (let ci = 0; ci < comps.length; ci++) {
      const pix = comps[ci];
      let inside = (opt.preds || []).filter((p, k) => owner[k] === ci);
      if (inside.length < 2) {
        // ohne passende Vorhersage (z. B. Start nebeneinander): Schwerpunkt mitten auf der Bahn und außerhalb
        // einer Weiche heißt zwei Autos nebeneinander → an der Bahnmitte teilen
        let sx = 0, sy = 0; for (const i of pix) { sx += i % W; sy += (i / W) | 0; }
        const cs = localize(tr, rayFrom(cam, sx / pix.length + 0.5, sy / pix.length + 0.5));
        const c0 = cs.length === 1 ? cs[0] : null;
        const inSw = c0 && tr.sw.some(w => wrap(c0.s - w.s + 0.08, tr.L) < P.SWL + 0.2);
        if (!inside.length && c0 && !inSw && Math.abs(c0.o) < 0.03 && pix.length > 1.5 * carAreaPx(tr, cam, c0.s, c0.o)) {
          inside = [0, 1].map(lane => { const q = project(cam, ...laneAt(at(tr, c0.s), laneOff(lane), P.CAR_H));
            return { id: null, u: q[0], v: q[1], s: c0.s, lane }; });
        } else { parts.push({ pix, split: null }); continue; }
      }
      const groups = inside.map(() => []);
      // zwei Autos: an der Bahnmitte trennen (nebeneinander) oder quer zur Fahrtrichtung (hintereinander)
      let side = null;
      if (inside.length === 2 && inside[0].s != null && Math.abs(wrapSigned(inside[1].s - inside[0].s, tr.L)) < 0.3) {
        const [A, Bp] = inside, sm = A.s + wrapSigned(Bp.s - A.s, tr.L) / 2;
        // nebeneinander: zwei Spuren, oder Boxenspur neben ihrer Spur (dann liegt die Trennlinie zwischen beiden)
        const oA = A.o ?? laneOff(A.lane), oB = Bp.o ?? laneOff(Bp.lane), beside = A.lane !== Bp.lane || Math.abs(oA - oB) > 0.06;
        const om = A.lane !== Bp.lane ? 0 : (oA + oB) / 2, a0 = at(tr, sm - 0.06), a1 = at(tr, sm + 0.06);
        const q0 = om ? project(cam, ...laneAt(a0, om, 0.02)) : project(cam, a0.x, a0.h + 0.02, a0.z);
        const q1 = om ? project(cam, ...laneAt(a1, om, 0.02)) : project(cam, a1.x, a1.h + 0.02, a1.z);
        let dx = q1[0] - q0[0], dy = q1[1] - q0[1]; const l = Math.hypot(dx, dy) || 1; dx /= l; dy /= l;
        if (beside) side = (x, y) => dx * (y - q0[1]) - dy * (x - q0[0]);
        else { const mx = (A.u + Bp.u) / 2, my = (A.v + Bp.v) / 2; side = (x, y) => (x - mx) * dx + (y - my) * dy; }
        const sa = side(A.u, A.v), sb = side(Bp.u, Bp.v);
        if (sa * sb >= 0) side = null; else side.pos = sa > 0 ? 0 : 1;
      }
      for (const i of pix) {
        const x = i % W, y = (i / W) | 0; let bk = 0, bd = Infinity;
        if (side) bk = side(x + 0.5, y + 0.5) > 0 ? side.pos : 1 - side.pos;
        else inside.forEach((p, k) => { const d = (x - p.u) ** 2 + (y - p.v) ** 2; if (d < bd) { bd = d; bk = k; } });
        groups[bk].push(i);
      }
      groups.forEach((g, k) => { if (g.length >= minA / 2) parts.push({ pix: g, split: inside.map(p => p.id).filter(Boolean), seed: inside[k].id }); });
    }
    return parts.map(({ pix, split, seed }) => {
      let sx = 0, sy = 0, x0 = W, x1 = 0, y0 = H, y1 = 0;
      for (const i of pix) { const x = i % W, y = (i / W) | 0; sx += x; sy += y; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
      const cx = sx / pix.length + 0.5, cy = sy / pix.length + 0.5;
      const cands = localize(tr, rayFrom(cam, cx, cy)).map(c => unbias(tr, roi.bias, c));
      // Fahrtrichtung im Bild an dieser Stelle → Aussehen in drei Abschnitten (hinten, Mitte, vorn)
      let ax = 1, ay = 0;
      if (cands.length) {
        const s = cands[0].s, a0 = at(tr, s - 0.03), a1 = at(tr, s + 0.03), o = cands[0].o;
        const p0 = project(cam, ...laneAt(a0, o, P.CAR_H)), p1 = project(cam, ...laneAt(a1, o, P.CAR_H));
        const l = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]) || 1; ax = (p1[0] - p0[0]) / l; ay = (p1[1] - p0[1]) / l;
      }
      return { pix, area: pix.length, cx, cy, box: [x0, y0, x1, y1], cands, split, seed, desc: describe(img, pix, W, cx, cy, ax, ay) };
    });
  }

  // Aussehen: Farbhistogramm für hinten, Mitte, vorn und gesamt (je 12 Klassen)
  function describe(img, pix, W, cx, cy, ax, ay) {
    const h = new Float32Array(4 * NB);
    let tmin = Infinity, tmax = -Infinity;
    const ts = new Float32Array(pix.length);
    pix.forEach((i, k) => { const t = (i % W - cx) * ax + (((i / W) | 0) - cy) * ay; ts[k] = t; if (t < tmin) tmin = t; if (t > tmax) tmax = t; });
    const span = Math.max(1e-6, tmax - tmin);
    pix.forEach((i, k) => {
      const p = i * 4, bin = colorBin(img[p], img[p + 1], img[p + 2]), sec = Math.min(2, Math.floor((ts[k] - tmin) / span * 3));
      h[sec * NB + bin]++; h[3 * NB + bin]++;
    });
    for (let s = 0; s < 4; s++) { let sum = 0; for (let k = 0; k < NB; k++) sum += h[s * NB + k]; if (sum) for (let k = 0; k < NB; k++) h[s * NB + k] /= sum; }
    return h;
  }
  // Abstand zweier Beschreibungen: 1 − Bhattacharyya-Koeffizient, Abschnitte und Gesamtbild gleich gewichtet
  function appDist(a, b) {
    if (!a || !b) return 1;
    let d = 0;
    for (let s = 0; s < 4; s++) { let bc = 0; for (let k = 0; k < NB; k++) bc += Math.sqrt(a[s * NB + k] * b[s * NB + k]); d += 1 - bc; }
    return d / 4;
  }
  // Gelerntes Aussehen je Lackierung, Streckenabschnitt und Spur (das Auto sieht von jeder Seite anders aus)
  const N_SEC = 12;
  const secOf = (tr, s) => Math.floor(wrap(s, tr.L) / tr.L * N_SEC) % N_SEC;
  function appCost(b, cls, det) {
    const T = b.tmpl && b.tmpl[cls]; if (!T) return 0.5;
    let best = 1;
    for (const c of det.cands.length ? det.cands : [{ s: 0, o: 0 }]) {
      const sec = secOf(b.tr, c.s), lane = c.o >= 0 ? 0 : 1;
      for (const [ds, dl] of [[0, 0], [0, 1], [1, 0], [-1, 0]]) {
        const t = T[(sec + ds + N_SEC) % N_SEC] && T[(sec + ds + N_SEC) % N_SEC][lane ^ dl];
        if (t) best = Math.min(best, appDist(det.desc, t) + (ds || dl ? 0.02 : 0));
      }
    }
    return best;
  }

  // Ungarische Methode (quadratische Kostenmatrix), liefert Spalte je Zeile
  function hungarian(C) {
    const n = C.length, INF = 1e18, u = new Float64Array(n + 1), v = new Float64Array(n + 1), p = new Int32Array(n + 1), way = new Int32Array(n + 1);
    for (let i = 1; i <= n; i++) {
      p[0] = i; let j0 = 0; const minv = new Float64Array(n + 1).fill(INF), used = new Uint8Array(n + 1);
      do {
        used[j0] = 1; const i0 = p[j0]; let delta = INF, j1 = 0;
        for (let j = 1; j <= n; j++) if (!used[j]) {
          const cur = C[i0 - 1][j - 1] - u[i0] - v[j];
          if (cur < minv[j]) { minv[j] = cur; way[j] = j0; }
          if (minv[j] < delta) { delta = minv[j]; j1 = j; }
        }
        for (let j = 0; j <= n; j++) if (used[j]) { u[p[j]] += delta; v[j] -= delta; } else minv[j] -= delta;
        j0 = j1;
      } while (p[j0] !== 0);
      do { const j1 = way[j0]; p[j0] = p[j1]; j0 = j1; } while (j0);
    }
    const res = new Int32Array(n); for (let j = 1; j <= n; j++) if (p[j]) res[p[j] - 1] = j - 1;
    return res;
  }

  // Flecken den Autos zuordnen: Vorhersage (wo müsste es sein?) und Aussehen (wie sieht es aus?) gemeinsam.
  // Ergebnis wie bisher: { id: Kandidaten mit area } für perceive
  const MISS_COST = 14;
  function assign(b, dets, tCap) {
    const tr = b.tr, L = tr.L, cars = b.cars, nC = cars.length, nD = dets.length, N = nC + nD;
    const C = Array.from({ length: N }, () => new Float64Array(N).fill(0)), reinit = new Uint8Array(N * N);
    const info = cars.map(c => {
      const f = b.f[c.id];
      if (!f) return null;
      const hist = c.kind === 'ki' ? b.ctl[c.id].hist : null, p = propagate(tr, f, tCap, hist, b.offs), age = runAge(b, f.t, tCap);
      if (stale(b, f, tCap, p)) return null;
      const sig = 0.02 + (hist ? 0.08 : 0.25) * age;
      // Spur offen: an einer Weiche oder seit der letzten Messung (auch verdeckt) über eine gefahren
      return { p, sig, gate: 0.1 + 3 * sig, lane: f.lane, inSw: f.laneUnknown || passedSw(tr, f, p.s) || tr.sw.some(w => (w.from == null || w.from === f.lane) && wrap(p.s - w.s + 0.05, L) < P.SWL + 0.35) };
    });
    const app = cars.map(c => dets.map(d => appCost(b, c.cls, d)));
    // eindeutig am Aussehen: bestes Auto deutlich besser als jedes andere (nur dann darf das Aussehen eine Spur neu setzen)
    const sure = dets.map((d, j) => { if (d.split || !b.tmpl) return -1; let i1 = -1, a1 = 1, a2 = 1;
      for (let i = 0; i < nC; i++) { const a = app[i][j]; if (a < a1) { a2 = a1; a1 = a; i1 = i; } else if (a < a2) a2 = a; }
      return a1 < 0.06 && a2 - a1 > 0.05 ? i1 : -1; });
    for (let i = 0; i < nC; i++) for (let j = 0; j < N; j++) {
      if (j >= nD) { C[i][j] = MISS_COST; continue; }
      const d = dets[j], I = info[i], a = app[i][j];
      if (!d.cands.length) { C[i][j] = 1e6; continue; } // Fleck neben der Bahn (z. B. abgeflogenes Auto): keine Messung
      // Aussehen zählt stark, bei geteilten Flecken (Mischbild) weniger
      const aC = Math.min(40, (a / (d.split ? 0.045 : 0.03)) ** 2);
      if (!I) { C[i][j] = a < 0.3 ? 4 + aC : 1e6; continue; }
      let best = Infinity;
      for (const c of seeable(b, d.cands)) {
        const ds = Math.abs(wrapSigned(c.s - I.p.s, L)); if (ds > I.gate) continue;
        const laneC = (c.o >= 0 ? 0 : 1) !== I.lane && !I.inSw && Math.abs(c.o) > 0.02 ? 3 : 0;
        best = Math.min(best, (ds / (0.025 + I.sig)) ** 2 + laneC);
      }
      // geteilter Fleck: der Teil um die eigene Vorhersage gehört eher zu diesem Auto
      if (d.split && d.split.includes(cars[i].id) && d.seed !== cars[i].id) best += 5;
      // passt nicht zur Vorhersage, aber eindeutig dieses Auto: Spur neu setzen (Wiedererkennung)
      if (best === Infinity && sure[j] === i && !b.noReinit) { C[i][j] = 11 + aC; reinit[i * N + j] = 1; continue; }
      C[i][j] = best === Infinity ? 1e6 : best + aC;
    }
    const col = hungarian(C), out = {}, pairs = [];
    for (let i = 0; i < nC; i++) {
      const j = col[i];
      if (j < nD && C[i][j] < 1e5) { const d = dets[j], re = !!reinit[i * N + j]; out[cars[i].id] = Object.assign(d.cands.slice(), { area: d.area, reinit: re }); pairs.push({ id: cars[i].id, det: j, cost: C[i][j], app: app[i][j], reinit: re }); }
      else out[cars[i].id] = null;
    }
    return { meas: out, pairs, app };
  }

  // ---------- Verfolgung (alle Autos) und Regler (KI-Autos) ----------
  const gasAt = (hist, tt) => { let g = 0; for (const e of hist) if (e.t <= tt) g = e.gas; else break; return g; };

  // Zustand von f.t bis t1 fortschreiben: KI-Autos mit dem Fahrzeugmodell und dem gesendeten Gas,
  // Gegner mit konstantem Tempo auf ihrer Spur
  // offs: Zeiten ohne Fahrstrom [[aus, an], ...] (Rennen gestoppt): alle Autos rollen aus. Gegner fahren nach dem
  // Ampelstart mit Reaktionszeit wieder auf ihr Tempo von vorher (f.vc) hoch.
  function propagate(tr, f, t1, hist, offs) {
    const D = hist && hist.veh ? vehDyn(hist.veh) : NOMINAL; // KI-Autos: eingestellte (in echt: gemessene) Fahrzeugwerte
    let s = f.s, v = f.v, t = f.t;
    const o = laneOff(f.lane);
    let oi = offs && offs.length && t1 > offs[0][0] ? 0 : -1;
    while (t < t1 - 1e-9) {
      const h = Math.min(0.004, t1 - t);
      let off = false, restart = false;
      if (oi >= 0) {
        while (oi < offs.length - 1 && t >= offs[oi + 1][0]) oi++;
        const [a, z] = offs[oi], zz = hist ? z : z + P.REACT;
        off = t >= a && t < zz;
        restart = !hist && f.vc != null && t >= zz && t < zz + 3;
      }
      if (off || restart) {
        const tg = off ? 0 : f.vc, vn = v + (tg - v) * (1 - Math.exp(-h / (tg > v ? D.tauA : D.tauB)));
        s += (v + vn) / 2 * h / Math.max(0.3, 1 - at(tr, s).k * o); v = vn;
      } else if (hist) {
        const tg = gasAt(hist, t) / P.LEVELS * D.vTop;
        const vn = v + (tg - v) * (1 - Math.exp(-h / (tg > v ? D.tauA : D.tauB)));
        s += (v + vn) / 2 * h / Math.max(0.3, 1 - at(tr, s).k * o); v = vn;
      } else s += v * h / Math.max(0.3, 1 - at(tr, s).k * o);
      t += h;
    }
    return { s: wrap(s, tr.L), v };
  }

  // Eine Spur ohne neues Bild ist veraltet nach 3 s, außer das Auto steckt laut Sichtbarkeitskarte in einem Tunnel
  // Zeit zwischen t0 und t1 ohne die Standzeiten (Rennen gestoppt): stehende Autos veralten nicht
  function offIn(offs, t0, t1) { let d = 0; if (offs) for (const [a, z] of offs) d += Math.max(0, Math.min(t1, z) - Math.max(t0, a)); return d; }
  const runAge = (b, t0, t1) => t1 - t0 - offIn(b.offs, t0, t1);
  function stale(b, f, t, p) {
    const age = runAge(b, f.t, t);
    if (age <= P.BLIND) return false;
    if (age > P.TUNNEL || !b.vis) return true;
    // im Tunnel oder gerade heraus (das Bild dazu ist noch in Auswertung)
    return !(hiddenOn(b, p.s - 0.8, p.s, f.lane) || (f.laneUnknown && hiddenOn(b, p.s - 0.8, p.s, 1 - f.lane)));
  }
  // Kandidaten eines Sichtstrahls, die die Kamera gar nicht sehen kann (unter einer höheren Etage), fallen weg
  const seeable = (b, cands) => { if (!b.vis || cands.length < 2) return cands;
    const k = cands.filter(c => visAt(b, c.s, c.o >= 0 ? 0 : 1) >= 0.3); return k.length ? k : cands; };
  // Ist das Auto seit der letzten Messung über eine Weiche gefahren, die es von seiner Spur aus nehmen kann?
  const passedSw = (tr, f, s1) => { const d = wrap(s1 - f.s, tr.L);
    return d < tr.L / 2 && tr.sw.some(w => (w.from == null || w.from === f.lane) && wrap(w.s - f.s, tr.L) <= d + 0.05); };

  const newRl = () => ({ on: false, phase: 'race', ms: {}, gone: new Set(), alarms: [], stops: [], incidents: [], pen: {}, junkT: -1, msg: '' });
  function makeBrain(tr, risk, cars) {
    const b = { tr, risk, f: {}, ctl: {}, cars: cars.map(c => ({ id: c.id, kind: c.kind, cls: c.cls, player: !!c.player })), fps: 60, ar: {}, partial: {},
      offs: [], trail: {}, cruise: {}, rl: newRl() };
    // Die KI kennt die Fahrzeugwerte ihrer eigenen Autos (in echt: in Einführungsrunden gemessen); Gegner nicht
    for (const c of cars) if (c.kind === 'ki') { const hist = []; hist.veh = c.veh; b.ctl[c.id] = { hist, btnUntil: null, profs: {} }; }
    return b;
  }
  // Sollgeschwindigkeit je Spur für ein KI-Auto: seine Grenze (Heck bricht aus, Kippen, Kiel) mal Risiko
  function profFor(b, id, risk) {
    const ctl = b.ctl[id], D = vehDyn(ctl.hist.veh), key = risk.toFixed(3) + '|' + D.aLim.toFixed(4) + '|' + D.vTop + '|' + D.tauB;
    if (!ctl.profs[key]) {
      if (Object.keys(ctl.profs).length > 6) ctl.profs = {};
      ctl.profs[key] = [profile(b.tr, P.LANE, D.aLim * risk, 0.7, D.vTop, D.tauB, D.wShare), profile(b.tr, -P.LANE, D.aLim * risk, 0.7, D.vTop, D.tauB, D.wShare)];
    }
    return ctl.profs[key];
  }
  const keepFor = fps => Math.max(0.4, 2.2 / fps); // so lange gilt eine Spur ohne neues Bild

  // Ein ausgewertetes Bild (Aufnahmezeit tCap) in die Verfolgung einrechnen.
  // meas: { id: [Kandidaten {s,o,h}] | null }
  function perceive(b, meas, tCap) {
    const tr = b.tr, L = tr.L, hadDets = !!(meas && meas.dets);
    if (!b.rl) Object.assign(b, { rl: newRl(), offs: b.offs || [], trail: b.trail || {}, cruise: b.cruise || {} }); // von Hand gebautes Hirn (Tests)
    if (meas && meas.dets) { const r = assign(b, meas.dets, tCap); b.lastAssign = { tCap, pairs: r.pairs, dets: meas.dets, app: r.app }; meas = r.meas; }
    for (const { id, kind } of b.cars) {
      let f = b.f[id];
      const hist = kind === 'ki' ? b.ctl[id].hist : null;
      let pred = f ? propagate(tr, f, tCap, hist, b.offs) : null;
      if (f && stale(b, f, tCap, pred)) { f = null; pred = null; }
      if (meas[id] && meas[id].reinit) { f = null; pred = null; b.reinits = (b.reinits || 0) + 1; }
      let cands = meas[id];
      const raw = cands;
      if (cands && cands.length > 1) cands = Object.assign(seeable(b, cands), { area: cands.area, reinit: cands.reinit });
      // Teilweise verdeckt (Brücke, anderes Auto): Fleck plötzlich viel kleiner als zuletzt. Sein Schwerpunkt
      // liegt dann daneben, also lieber vorhersagen. Hält das länger an, ist das Auto wirklich kleiner (weiter weg).
      const ar = b.ar[id] || (b.ar[id] = { ref: 0, t: -1 });
      b.partial[id] = false;
      if (cands && cands.area != null) {
        if (ar.ref && cands.area < 0.72 * ar.ref && tCap - ar.t < 0.5) { cands = null; b.partial[id] = true; }
        else { ar.ref = ar.ref && cands.area >= 0.72 * ar.ref ? ar.ref * 0.85 + cands.area * 0.15 : cands.area; ar.t = tCap; }
      }
      let pick = null;
      if (cands && cands.length) {
        if (pred) {
          let bd = Infinity;
          for (const c of cands) { const d = Math.abs(wrapSigned(c.s - pred.s, L)); if (d < bd) { bd = d; pick = c; } }
          // passt nicht zur Vorhersage: verwerfen (nach längerer Verdeckung wird neu angesetzt)
          const dt = tCap - f.t, gw = kind === 'ki' ? 0.25 : 0.5;
          if (bd > 0.3 + 0.5 * dt && dt <= keepFor(b.fps)) pick = null;
          else if (bd > 0.3 + gw * dt && raw) {
            // Nach langer Verdeckung: Die Vorhersage ist meist gut (KI-Autos aus den eigenen Gasbefehlen, Gegner mit festem
            // Gas, daher mit weiterem Fenster). Eine weit entfernte Lage
            // ist eher die gleiche Bildstelle auf einer anderen Ebene; die richtige kann die Sichtbarkeitskarte am Rand
            // einer Verdeckung fälschlich als unsichtbar aussortiert haben. Neu ansetzen erst, wenn die ferne Lage mehrere
            // Bilder in Folge bleibt (z. B. vom Streckenposten woanders eingesetzt).
            let rb = Infinity, rp = null;
            for (const c of raw) { const d = Math.abs(wrapSigned(c.s - pred.s, L)); if (d < rb) { rb = d; rp = c; } }
            if (rb <= 0.3 + gw * dt) pick = rp;
            else if ((f.rej = (f.rej || 0) + 1) < Math.max(3, Math.round(0.25 * b.fps))) pick = null;
          }
        } else pick = cands.reduce((a, c) => (Math.abs(c.o) < Math.abs(a.o) ? c : a));
      }
      if (pick && f) f.rej = 0;
      if (!pick) {
        if (f) { f.miss = (f.miss || 0) + 1;
          // Gegner verdeckt über eine Weiche gefahren: Spur unbekannt, bis er wieder zu sehen ist
          if (kind !== 'ki' && pred && passedSw(tr, f, pred.s)) f.laneUnknown = true; }
        b.f[id] = f; b.fVer = (b.fVer || 0) + 1; continue;
      }
      // Spur: Autos im Slot wechseln nur an Weichen. Außerhalb davon braucht ein Spurwechsel mehrere
      // übereinstimmende Bilder (in Blickrichtung ist ein Pixel bis zu 2 cm, der Spurabstand nur ±5 cm)
      let lane, oF, cnt = 0;
      if (!f) { oF = pick.o; lane = oF >= 0 ? 0 : 1; }
      else {
        const sp = pred ? pred.s : f.s;
        // seit der letzten Messung über eine Weiche gefahren (z. B. verdeckt): Spur aus diesem Bild übernehmen
        const jump = f.laneUnknown || (f.miss > 0 && passedSw(tr, f, sp));
        const inSw = jump || tr.sw.some(w => (w.from == null || w.from === f.lane) && wrap(sp - w.s + 0.05, L) < P.SWL + 0.35);
        const pzF = inPitZone(tr, sp, 0.05) && f.lane === tr.pit.lane; // Ein- und Ausfahrt: Querlage wandert schnell
        oF = jump ? pick.o : f.oF + (inSw || pzF ? 0.5 : 0.3) * (pick.o - f.oF);
        const want = oF >= 0 ? 0 : 1;
        lane = f.lane;
        if (want !== f.lane) {
          if (inSw && Math.abs(oF) > 0.01) lane = want;
          else { cnt = (f.cnt || 0) + 1; if (cnt >= 6 && Math.abs(oF) > 0.025) { lane = want; cnt = 0; } }
        }
      }
      // Boxenspur: Querlage deutlich außerhalb der Spur, in der Boxengasse (mit etwas Abstand zur Spurmitte als Hysterese)
      const pz = inPitZone(tr, pred ? pred.s : pick.s, 0.05) && lane === tr.pit.lane;
      const pit = pz && Math.abs(oF) > P.LANE + (f && f.pit ? 0.03 : 0.05);
      let s, v, conf = f ? (f.conf || 0) + 1 : 0;
      if (!f || !pred) { s = pick.s; v = f ? f.v : 0; conf = 0; }
      else if (tCap - f.t > keepFor(b.fps)) { s = pick.s; v = pred.v; if (Math.abs(wrapSigned(pick.s - pred.s, L)) > 0.3) conf = 0; }
      else {
        const dt = tCap - f.t, r = wrapSigned(pick.s - pred.s, L);
        const fac = Math.max(0.3, 1 - at(tr, pred.s).k * laneOff(lane));
        // Tempokorrektur je Sekunde statt je Bild: bei hoher Bildrate sonst zu nervös
        // Bei großem Bildabstand der Messung mehr trauen: Rempler zwischen zwei Bildern kennt das Modell nicht
        const beta = clamp(1.5 * dt, 0.025, 0.3), alpha = clamp(0.45 + 0.5 * dt, 0.45, 0.9);
        if (kind === 'ki') { s = pred.s + alpha * r; v = pred.v + beta * r * fac / Math.max(dt, 0.016); }
        else { s = pred.s + 0.5 * r; v = pred.v + 1.7 * beta * r * fac / Math.max(dt, 0.016); }
      }
      b.fVer = (b.fVer || 0) + 1;
      // Messpunkte der letzten Sekunde: daraus ein ruhiges Durchschnittstempo für die Fahrt durch einen Tunnel
      const hs = (f && f.hs ? f.hs.filter(e => tCap - e[0] < 1.0) : []); hs.push([tCap, pick.s]);
      b.f[id] = { hs, s: wrap(s, L), v: clamp(v, 0, 5), t: tCap, lane, o: pick.o, oF, cnt, cand: pick, nc: cands.length, miss: 0, area: cands.area, laneMeas: lane, vc: f ? f.vc : undefined, conf, pit };
    }
    for (const { id } of b.cars) { const f = b.f[id]; if (!f || f.t !== tCap) continue;
      const tl = b.trail[id] || (b.trail[id] = []); tl.push({ t: tCap, s: f.s, v: f.v, lane: f.lane, o: f.o });
      // übliches Renntempo (nicht beim Anfahren nach der Ampel): damit fährt ein Gegner nach dem nächsten Stopp weiter
      if (b.rl.phase === 'race' && (b.rl.goT == null || tCap > b.rl.goT + 3) && f.v > 0.5) b.cruise[id] = b.cruise[id] == null ? f.v : b.cruise[id] * 0.98 + f.v * 0.02;
      while (tl.length && tl[0].t < tCap - 1.5) tl.shift(); }
    watch(b, tCap, hadDets ? b.lastAssign : null);
  }

  // ---------- Rennleitung: Abflug im Kamerabild erkennen ----------
  // Ein Auto gilt als abgeflogen, wenn es in mehreren Bildern hintereinander fehlt, obwohl seine vorhergesagte Lage
  // (samt Unsicherheit) laut Sichtbarkeitskarte gut zu sehen ist und kein anderes Auto daneben steht, das es
  // verdecken oder mit ihm zu einem Fleck verschmelzen könnte. Kommt es aus einem Tunnel nicht wieder heraus, greift
  // dieselbe Regel, sobald die Vorhersage den Ausgang hinter sich hat.
  // eigenes KI-Auto, das in den letzten dt Sekunden selbst nur wenig Gas gegeben hat (z. B. hinter einem liegenden
  // Auto gebremst): steht oder bremst mit Absicht, das ist kein Abflug
  function kiBraking(b, id, t, dt) {
    const ctl = b.ctl[id], hh = ctl ? ctl.hist : null; if (!hh || !hh.length) return false;
    let gMax = -1;
    for (let k = 0; k < hh.length; k++) if (hh[k].t <= t && (hh[k].t >= t - dt || !hh[k + 1] || hh[k + 1].t > t - dt)) gMax = Math.max(gMax, hh[k].gas);
    return gMax >= 0 && gMax < P.CRAWL;
  }
  function watch(b, tCap, la) {
    const rl = b.rl, L = b.tr.L;
    if (la) { // Flecken in Autogröße, die keinem Auto gehören (liegendes Auto, Hand im Bild): Rennen noch nicht frei
      const used = new Set(la.pairs.map(p => p.det)), ref = la.pairs.length ? la.pairs.reduce((a, p) => a + la.dets[p.det].area, 0) / la.pairs.length : 0;
      if (la.dets.some((d, j) => !used.has(j) && d.area > 0.4 * ref && ref)) rl.junkT = tCap;
    }
    const preds = {};
    for (const { id } of b.cars) preds[id] = predictCar(b, id, tCap);
    // Flecken auf der Bahn, die die Verfolgung diesmal keinem Auto zugeordnet hat: dort steht womöglich das fehlende Auto
    const free = [];
    // (nur in Spurlage: ein abgeflogenes Auto, das am Bahnrand liegt, zählt nicht)
    // (auch in der Boxenspur)
    const onSlot = c => Math.abs(c.o) < P.LANE + 0.025 || (inPitZone(b.tr, c.s) && Math.abs(c.o - pitO(b.tr, c.s)) < 0.025);
    if (la) { const used = new Set(la.pairs.map(p => p.det)); la.dets.forEach((d, j) => { if (!used.has(j)) for (const c of d.cands) if (onSlot(c)) free.push(c.s); }); }
    for (const { id } of b.cars) {
      const ms = rl.ms[id] || (rl.ms[id] = { n: 0, t0: null, seen: null, s: null, back: null, backS: null });
      let f = b.f[id];
      // liegt das abgeflogene Auto noch im Bild, ist das nicht das wieder eingesetzte. Erst wenn der Fleck dort weg ist
      // (Streckenposten hebt es auf), wird das Auto neu am Aussehen gesucht.
      const wr = rl.gone.has(id) && ms.wreck && !ms.wreck.clear ? ms.wreck : null;
      const other = la ? new Set(la.pairs.filter(q => q.id !== id).map(q => q.det)) : null; // Flecken anderer Autos zählen nicht
      if (wr && la && !la.dets.some((d, j) => !other.has(j) && d.cands.some(c => Math.abs(wrapSigned(c.s - wr.s, L)) < 0.15))) {
        wr.clear = true; if (f && Math.abs(wrapSigned(f.s - wr.s, L)) < 0.2) { f = b.f[id] = null; b.fVer = (b.fVer || 0) + 1; }
      }
      // Während des Stopps eine Weile nicht mehr gesehen: Ist das Auto als abgeflogen gemeldet oder hängt seine Spur an der
      // Unfallstelle eines gemeldeten (lag verdeckt daneben und wurde mit aufgehoben), steht sie an einer leeren Stelle.
      // Neu am Aussehen suchen, sonst bleibt das eingesetzte Auto ein fremder Fleck.
      if (f && rl.phase === 'stop' && tCap - f.t > 0.5 && (rl.gone.has(id) ||
          rl.alarms.some(a => a.id !== id && a.t >= rl.tStop - 1 && Math.abs(wrapSigned(a.s - f.s, L)) < 0.3))) { f = b.f[id] = null; b.fVer = (b.fVer || 0) + 1; }
      if (f && f.t === tCap) {
        ms.n = 0; ms.t0 = null; ms.seen = tCap; ms.s = f.s; ms.nearT = null;
        // wieder da: ruhig an einer Stelle (Messrauschen im Bild einige Zentimeter, ein fahrendes Auto ist schnell weiter)
        if (rl.gone.has(id)) {
          // gleich nach dem Alarm wieder gefunden: das ist das liegende Auto, kein Streckenposten ist so schnell
          if (!ms.wreck && ms.alarmT != null && tCap - ms.alarmT < 0.6) ms.wreck = { s: f.s, clear: false };
          const wr = ms.wreck && !ms.wreck.clear ? ms.wreck : null;
          if (wr && Math.abs(wrapSigned(f.s - wr.s, L)) < 0.15) { ms.back = null; }
          else if (ms.back === null || Math.abs(wrapSigned(f.s - ms.backS, L)) > 0.12) { ms.back = tCap; ms.backS = f.s; }
        }
        // gesehen, steht aber im laufenden Rennen: liegt neben der Bahn (Fleck noch im Bahnband) oder steckt fest.
        // KI und Gegner fahren mit Strom immer; der Spieler darf anhalten, außer er steht schief neben der Spur.
        // In der Boxengasse (laut CU oder Kamera) darf jeder stehen: Er tankt.
        else if (rl.phase === 'race' && tCap > 1.5 && (rl.goT == null || tCap > rl.goT + P.STAND_T + 1) && !pitOf(b, id)) {
          const tl = (b.trail[id] || []).filter(e => e.t >= tCap - P.STAND_T - 1e-6), me = b.cars.find(c => c.id === id);
          if (tl.length >= 4 && tCap - tl[0].t >= P.STAND_T - 0.05 && tl.every(e => Math.abs(wrapSigned(e.s - f.s, L)) < 0.04)) {
            const dO = tl.reduce((a, e) => a + Math.abs(e.o - laneOff(e.lane)), 0) / tl.length;
            if (!me.player || dO > 0.02) {
              // Zeitpunkt des Abflugs: zuletzt mit Renntempo unterwegs (danach rutscht das Auto aus)
              const all = b.trail[id] || [], vmax = Math.max(...all.map(e => e.v));
              let lossT = tl[0].t; for (const e of all) if (e.v > 0.6 * vmax) lossT = e.t;
              rl.gone.add(id); ms.back = null; ms.backS = null; ms.alarmT = tCap; ms.wreck = { s: f.s, clear: false }; ms.lossT = lossT;
              rl.alarms.push({ id, t: tCap, s: f.s, lane: f.lane, phase: rl.phase, stand: true, lossT }); rl.newAlarm = true;
            }
          }
        }
        continue;
      }
      if (b.partial[id]) ms.partT = tCap;
      if (b.partial[id] || rl.gone.has(id)) continue;
      // neu angesetzte Spur (nach langer Verdeckung woanders gefunden) erst nach einigen passenden Bildern ernst nehmen
      if (f && (f.conf || 0) < 3) { ms.n = 0; ms.t0 = null; continue; }
      const p = preds[id];
      if (!p) {
        // keine Spur mehr (oder nie gesehen): fehlt das Auto im laufenden Rennen länger als LOST, ist es abgeflogen
        // (z. B. im Tunnel, wo die Vorhersage zu ungenau ist, um es früher zu bemerken)
        if (rl.phase === 'race' && !f && runAge(b, ms.seen ?? 0, tCap) > P.LOST) {
          rl.gone.add(id); ms.back = null; ms.backS = null; ms.alarmT = tCap; ms.wreck = null; ms.lossT = null;
          rl.alarms.push({ id, t: tCap, s: ms.s ?? 0, lane: 0, phase: rl.phase, lost: true }); rl.newAlarm = true;
        }
        continue;
      }
      // laut CU in der Boxengasse und vor der Ausfahrt: Dort fährt man langsam und steht zum Tanken, dicht hintereinander
      // verschmelzen zwei Autos im Bild zu einem Fleck. Fehlen ist dort Verdeckung, kein Abflug. (An der Ausfahrt zählt es
      // wie überall: Dort fädelt man ein, dort passieren Unfälle.)
      const pq = b.tr.pit;
      if (pq && b.cu && b.cu.pit && b.cu.pit[id] && wrap(p.s - pq.a, L) < pq.c - pq.a) { ms.n = 0; ms.t0 = null; continue; }
      // ganzer Bereich, in dem das Auto sein kann, deutlich sichtbar (Rand zum Tunnel: Karte aus der eigenen Kalibrierung)
      // eben noch teilweise verdeckt gesehen: fährt gerade unter etwas hinein, die Spur kann dabei falsch sein
      const entering = ms.partT != null && tCap - ms.partT < 0.6;
      const lanes = p.laneUnknown || entering ? [0, 1] : [p.lane], back = 0.06 + 2 * p.sigma, fwd = entering ? 0.25 : 0.04;
      let visible = true;
      for (const l of lanes) for (let d = -back; d <= fwd && visible; d += 0.02) if (visAt(b, p.s + d, l) < 0.6) visible = false;
      if (!visible) {
        // nur eine kurze Sichtlücke (Bildrand, Stütze; im Umkreis von 40 cm höchstens 25 cm verdeckt): die Zählung nur
        // anhalten, nicht verwerfen. Sonst fände die Rennleitung ein Auto, das kurz davor abgeflogen ist, erst viel später.
        const short = ms.n > 0 && lanes.every(l => { let h = 0; for (let d = -0.4; d <= 0.4; d += 0.02) if (visAt(b, p.s + d, l) < 0.6) h += 0.02; return h <= 0.25; });
        if (!short) { ms.n = 0; ms.t0 = null; }
        continue;
      }
      // ein anderes Auto, das in diesem Bild direkt daneben oder davor/dahinter gesehen wurde: Fehlen kann Verdeckung
      // sein (beide in einem Fleck). Fehlen beide, verdeckt keiner den anderen.
      // Hält das länger als 0,6 s an, zählt es doch (z. B. ein KI-Auto, das hinter der Vorhersage des Abgeflogenen herfährt).
      const near = b.cars.some(o => o.id !== id && b.f[o.id] && b.f[o.id].t === tCap && Math.abs(wrapSigned(b.f[o.id].s - p.s, L)) < P.CAR_LEN + 0.03);
      if (near) { if (ms.nearT == null) ms.nearT = tCap; if (tCap - ms.nearT < 0.6) continue; } else ms.nearT = null;
      if (free.some(fs => Math.abs(wrapSigned(fs - p.s, L)) < 0.25 + p.sigma)) continue; // Fleck da, nur nicht zugeordnet
      ms.n++; if (ms.t0 === null) ms.t0 = tCap;
      if (ms.n >= P.GONE_N && tCap - ms.t0 >= P.GONE_T) {
        rl.gone.add(id); ms.back = null; ms.backS = null; ms.alarmT = tCap; ms.wreck = null; ms.lossT = null;
        rl.alarms.push({ id, t: tCap, s: p.s, lane: p.lane, phase: rl.phase, tunnel: !!(b.vis && hiddenOn(b, p.s - 0.8, p.s, p.lane)) });
        rl.newAlarm = true;
      }
    }
  }

  // Unfall oder Abflug? Aus der Verfolgung kurz vor dem Verschwinden: Stand ein anderes Auto direkt daneben, wer hat
  // die Spur gewechselt (gemessene Querlage wandert in einer Weiche zur anderen Spur), wer ist schneller von hinten
  // gekommen? Der Spurwechsler bzw. der Auffahrende bekommt einen Strafpunkt.
  function judge(b, alarms) {
    const L = b.tr.L, ids = alarms.map(a => a.id);
    const stateAt = (id, t) => { const tl = b.trail[id] || []; let e = null; for (const x of tl) if (x.t <= t + 1e-6) e = x; return e; };
    // Wie weit ist die Querlage zuletzt zur Bahnmitte gewandert? Mittel der letzten Bilder gegen das Mittel davor
    // (eine einzelne Messung streut je nach Entfernung um mehrere Zentimeter). null: nicht in einer Weiche
    // Boxengasse: Ein- und Ausfahrt sind wie Weichen; aus der Box fährt jeder ohne Taste wieder in die Spur
    const zones = b.tr.sw.map(q => ({ s: q.s, len: P.SWL, btn: true }));
    if (b.tr.pit) { const q = b.tr.pit; zones.push({ s: q.a, len: q.b - q.a, btn: true, pit: true }, { s: q.c, len: q.d - q.c, btn: false, pit: true }); }
    const shift = (id, t) => {
      const tl = (b.trail[id] || []).filter(e => e.t >= t - 0.5 && e.t <= t + 1e-6);
      // Ein- und Ausfahrt der Boxengasse nur für Autos, die dort wirklich neben ihrer Spur in Richtung Boxenspur waren
      // (wer auf den Spuren daran vorbeifährt und dabei ausrutscht, wechselt nicht)
      const near = (e, q) => wrap(e.s - q.s + 0.05, L) < q.len + 0.15;
      const sws = zones.filter(q => tl.some(e => near(e, q)) && (!q.pit || tl.some(e => near(e, q) && b.tr.pit.side * e.o > P.LANE + 0.025)));
      if (!sws.length) return null;
      // Ein KI-Auto wechselt die Spur nur, wenn die KI die Weichentaste gedrückt hat; sonst war es kein Spurwechsel
      // (die Querlage wandert dann, weil das Auto ausrutscht)
      if (b.ctl && b.ctl[id] && sws.every(q => q.btn)) { const r = b.swReq && b.swReq[id]; if (!r || t - r.t > 3 || !sws.some(q => Math.abs(wrapSigned(q.s - r.s, L)) < 0.05)) return 0; }
      const late = tl.slice(-3).filter(e => e.t > t - 0.1), early = tl.filter(e => e.t <= t - 0.15);
      if (!late.length || !early.length) return null;
      const m = a => a.reduce((x, e) => x + e.o, 0) / a.length, oe = m(early);
      // Weiche: zur Bahnmitte hin gewandert; Boxengasse: in die Boxenspur hinein oder aus ihr heraus
      return sws.every(q => q.pit) ? Math.abs(oe - m(late)) : Math.sign(oe) * (oe - m(late));
    };
    // verschiedene Spuren, oder in der Boxengasse eines in der Boxenspur und eines daneben
    const apart = (e, g) => g.lane !== e.lane || (inPitZone(b.tr, e.s, 0.1) && Math.abs(g.o - e.o) > 0.07);
    let best = null;
    for (const A of ids) {
      const aA = alarms.find(a => a.id === A), ta = aA.lossT ?? (b.rl.ms[A] && b.rl.ms[A].seen), ea = ta != null && stateAt(A, ta);
      if (!ea) continue;
      for (const { id: X } of b.cars) {
        if (X === A) continue;
        const ex = stateAt(X, ta);
        if (!ex || ta - ex.t > 0.25) continue;
        const d = wrapSigned(ex.s + ex.v * (ta - ex.t) - ea.s, L); // X relativ zu A
        const close = Math.abs(d) <= 0.3;
        // seitlich in der Weiche: beide fliegen ab (fliegt nur einer, war es sein eigener Fehler). Schuld hat, wessen
        // Querlage deutlich zur anderen Spur gewandert ist.
        const hA = shift(A, ta), hX = shift(X, ta);
        if (close && ids.includes(X) && Math.abs(d) < P.CAR_LEN + 0.03 && (hA !== null || hX !== null)) {
          const a = hA ?? 0, x = hX ?? 0, hi = Math.max(a, x);
          const where = !inPitZone(b.tr, ea.s, 0.15) ? null : wrap(ea.s - b.tr.pit.a + 0.15, L) < (b.tr.pit.b - b.tr.pit.a) + 0.3 ? 'Boxeneinfahrt' : 'Boxenausfahrt';
          if (hi > 0.012 && Math.abs(a - x) > 0.01) { best = { kind: 'Weiche', culprit: a > x ? A : X, ids: [A, X], where }; break; }
          // beide vermisst und nebeneinander in der Weiche: stärker als ein Auffahren durch ein drittes Auto, das selbst
          // weiterfährt (es wirkt nur schneller, weil der Getroffene schon bremst)
          if (!best || best.kind === 'Auffahren') best = { kind: 'Weiche', culprit: null, ids: [A, X], unclear: true };
          continue;
        }
        // Auffahren: in den letzten 0,7 s dicht hintereinander in derselben Spur, der Hintere deutlich schneller. Im Bild
        // verschmelzen beide Autos kurz vor dem Stoß zu einem Fleck; die Verfolgung hängt dann eine Weile am falschen
        // Auto, deshalb das ganze Fenster und nicht nur der letzte Moment.
        if (!best) {
          let hit = null, near = 0;
          for (const e of b.trail[A] || []) { if (e.t < ta - 0.7 || e.t > ta + 1e-6) continue;
            const g = (b.trail[X] || []).find(q => Math.abs(q.t - e.t) < 0.04); if (!g) continue;
            const dd = wrapSigned(g.s - e.s, L);
            // verschiedene Spuren: nur wenn die Querlagen mehrere Bilder in Folge beieinander liegen (eine einzelne
            // Messung streut um einige Zentimeter)
            near = apart(e, g) && Math.abs(g.o - e.o) <= 0.045 ? near + 1 : 0;
            if (Math.abs(dd) > P.CAR_LEN + 0.06 || (apart(e, g) && near < 3)) continue;
            const [rr, rv, fv] = dd < 0 ? [X, g.v, e.v] : [A, e.v, g.v];
            // der Vordermann fliegt beim Auffahren immer ab: Wird er nicht vermisst, war es kein Auffahrunfall
            if (rv - fv > 0.5 && (!hit || rv - fv > hit.dv) && ids.includes(rr === X ? A : X)) hit = { dv: rv - fv, culprit: rr, front: rr === X ? A : X };
          }
          // oder: zuletzt (auf den Moment des Verschwindens hochgerechnet) dicht dran, schneller und in derselben Spur
          if (!hit && close && Math.abs(d) < P.CAR_LEN + 0.06 && (!apart(ea, ex) || Math.abs(ex.o - ea.o) < 0.045)) {
            const [rr, er, ef] = d < 0 ? [X, ex, ea] : [A, ea, ex];
            if (er.v - ef.v > 0.5 && ids.includes(rr === X ? A : X)) hit = { culprit: rr, front: rr === X ? A : X };
          }
          if (hit) best = { kind: 'Auffahren', culprit: hit.culprit, ids: [hit.culprit, hit.front] };
        }
      }
      if (best && best.kind === 'Weiche') break;
    }
    return best || { kind: 'Abflug', culprit: null, ids };
  }

  // Rennleitung im Regeltakt: bei Abflug Fahrstrom aus; sind alle abgeflogenen Autos wieder ruhig auf der Bahn
  // zu sehen und liegt nichts Fremdes im Bild, startet die Ampel; geht sie aus, läuft das Rennen weiter.
  function referee(w, b, t, S) {
    const rl = b.rl, st = cuStatus(w, t), name = id => (w.cars.find(c => c.id === id) || {}).name || id;
    rl.on = !!S.rl; rl.lights = st.lights;
    if (rl.newAlarm && rl.judgeAt == null) rl.judgeAt = t + 0.5; // kurz warten: fliegt ein zweites Auto mit ab?
    if (rl.judgeAt != null && t >= rl.judgeAt) {
      rl.judgeAt = null;
      const al = rl.alarms.filter(a => !a.judged); al.forEach(a => { a.judged = true; });
      // gehört zu einem gerade beurteilten Unfall (zweites Auto später erkannt): kein neuer Strafpunkt
      const prev = rl.incidents[rl.incidents.length - 1];
      if (al.length && prev && al[0].t - prev.t < 1.5 && al.every(a => prev.ids.includes(a.id) || Math.abs(wrapSigned(a.s - prev.s, b.tr.L)) < 0.6)) {
        for (const a of al) if (!prev.ids.includes(a.id)) prev.ids.push(a.id);
      } else if (al.length) {
        const inc = judge(b, al); inc.t = al[0].t; inc.s = al[0].s;
        rl.incidents.push(inc);
        if (inc.culprit) rl.pen[inc.culprit] = (rl.pen[inc.culprit] || 0) + 1;
        const o = inc.ids.find(x => x !== inc.culprit);
        const wo = inc.where ? `an der ${inc.where}` : 'in der Weiche';
        inc.text = inc.kind === 'Weiche' && !inc.culprit ? `Unfall ${wo} zwischen ${inc.ids.map(name).join(' und ')} · Schuld unklar, kein Strafpunkt` :
          inc.kind === 'Weiche' ? `Unfall ${wo}: ${name(inc.culprit)} zieht in ${name(o)} · Strafpunkt für ${name(inc.culprit)}` :
          inc.kind === 'Auffahren' ? `Auffahrunfall: ${name(inc.culprit)} fährt auf ${name(o)} auf · Strafpunkt für ${name(inc.culprit)}` :
          `Abflug: ${al.map(a => name(a.id)).join(', ')}`;
      }
    }
    if (rl.newAlarm) {
      rl.newAlarm = false;
      if (rl.on && rl.phase !== 'stop') {
        if (rl.phase === 'race' && (rl.goT == null || t > rl.goT + P.STAND_T + 1)) {
          // Wer im laufenden Rennen schon steht, ist auch abgeflogen (z. B. der zweite Wagen einer Weichenkollision,
          // der neben der Bahn liegt). Nach dem Stopp stehen alle, dann ist das nicht mehr zu unterscheiden.
          for (const { id } of b.cars) {
            const f = b.f[id], ms = rl.ms[id];
            if (rl.gone.has(id) || !f || !ms || t - f.t > 0.2) continue;
            const tl = (b.trail[id] || []).filter(e => e.t >= f.t - 0.45 - 1e-6);
            const still = tl.length >= 3 && f.t - tl[0].t >= 0.3 && tl.every(e => Math.abs(wrapSigned(e.s - f.s, b.tr.L)) < 0.04);
            const slow = f.v < 0.25 && (b.cruise[id] || 0) > 0.8; // Verfolgung sieht das Auto schon fast stehen
            // stark abgebremst direkt neben einem gerade abgeflogenen Auto: der Unfallgegner
            const e0 = (b.trail[id] || []).find(e => e.t >= f.t - 0.45), gone = [...rl.gone].map(g => rl.ms[g] && rl.ms[g].s).filter(x => x != null);
            const partner = e0 && f.v < 0.5 * e0.v && e0.v > 0.8 && gone.some(gs => Math.abs(wrapSigned(gs - f.s, b.tr.L)) < 0.5);
            if (!still && !slow && !partner) continue;
            if (b.cars.find(c => c.id === id).player || kiBraking(b, id, f.t, 0.15) || pitOf(b, id)) continue;
            const all = b.trail[id] || [], vmax = Math.max(...all.map(e => e.v));
            let lossT = tl[0].t; for (const e of all) if (e.v > 0.6 * vmax) lossT = e.t;
            rl.gone.add(id); ms.back = null; ms.backS = null; ms.alarmT = f.t; ms.wreck = { s: f.s, clear: false }; ms.lossT = lossT;
            rl.alarms.push({ id, t: f.t, s: f.s, lane: f.lane, phase: 'race', stand: true, lossT });
          }
        }
        if (rl.phase === 'race') {
          // Tempo vor dem Stopp merken: damit fahren verdeckte Gegner nach dem Ampelstart weiter
          for (const id in b.f) { const f = b.f[id]; if (f) f.vc = Math.max(f.v, b.cruise[id] || 0) || undefined; }
          b.offs.push([t + P.CU_LAT, Infinity]); b.fVer = (b.fVer || 0) + 1;
        }
        rl.phase = 'stop'; rl.tStop = t; rl.release = false;
        cuSend(w, 'stop', t);
        rl.stops.push({ t, ids: [...rl.gone] });
      }
      // die alte Spur passt nach dem Einsetzen nicht mehr: am Aussehen neu finden
      if (rl.on) for (const id of rl.gone) if (b.f[id] && b.f[id].t < t - 0.05) { b.f[id] = null; b.fVer = (b.fVer || 0) + 1; }
    }
    // eingesetzt: wieder auf der Bahn, ruhig an einer Stelle
    for (const id of [...rl.gone]) {
      const ms = rl.ms[id], f = b.f[id];
      const ok = rl.release || (rl.phase === 'stop' && t - rl.tStop > P.RL_WAIT) || (ms.back !== null && f && t - f.t < Math.max(0.3, 2.5 / b.fps) && ms.seen - ms.back >= (rl.on ? P.BACK_T : 0));
      if (ok) { rl.gone.delete(id); ms.back = null; }
    }
    // Rennleitung abgeschaltet, während das Rennen steht: Ampel laufen lassen
    if (!rl.on && rl.phase === 'stop') { rl.phase = 'ampel'; cuSend(w, 'start', t); rl.tAmpel = t; }
    if (rl.phase === 'stop') {
      const wait = t - rl.tStop, quiet = t - rl.junkT > 0.5 || wait > 12;
      if (!rl.gone.size && wait > 1.0 && quiet) { rl.phase = 'ampel'; cuSend(w, 'start', t); rl.tAmpel = t; rl.release = false; if (wait > P.RL_WAIT) rl.timeouts = (rl.timeouts || 0) + 1; }
      const inc = rl.incidents[rl.incidents.length - 1], head = inc && inc.t >= rl.tStop - 0.5 ? inc.text : rl.judgeAt != null ? 'Abflug erkannt' : `Abflug: ${[...rl.gone].map(name).join(', ')}`;
      rl.msg = rl.gone.size ? `${head} · Rennen gestoppt · bitte ${[...rl.gone].map(name).join(' und ')} an einer freien, sichtbaren Stelle einsetzen` :
        !quiet ? 'Rennen gestoppt · etwas Fremdes im Bild' : 'Rennen gestoppt · alle Autos auf der Bahn';
    } else if (rl.phase === 'ampel') {
      if (st.power && st.goT !== null && st.goT >= rl.tAmpel) {
        rl.phase = 'race'; const o = b.offs[b.offs.length - 1]; if (o && o[1] === Infinity) o[1] = st.goT; b.fVer = (b.fVer || 0) + 1;
        rl.stops[rl.stops.length - 1].tGo = st.goT; rl.goT = st.goT;
      }
      rl.msg = rl.phase === 'race' ? 'Los!' : `Startampel ${st.lights} von 5`;
    } else rl.msg = !rl.on ? (rl.gone.size ? `Abflug erkannt: ${[...rl.gone].map(name).join(', ')} (Rennleitung aus)` : 'Rennleitung aus') :
      rl.goT != null && t - rl.goT < 1.5 ? 'Los!' : 'Rennen läuft';
  }
  // Auswertung gegen die Wahrheit (nur Tests und Anzeige): jeder echte Abflug sollte zu einem Alarm passen
  function rlScore(w, b) {
    const used = new Set(), lat = [];
    let missed = 0, covered = 0;
    for (const c of w.crashes || []) {
      const k = b.rl.alarms.findIndex((a, i) => !used.has(i) && a.id === c.id && a.t >= c.t - 0.05 && a.t <= c.t + 4);
      // erst abgeflogen, als die Rennleitung schon gestoppt hatte (rollt nach dem Stopp aus): Das Rennen steht ohnehin,
      // eine Meldung dazu ist kein Fehlalarm, ihre Verzögerung zählt aber nicht als Reaktionszeit
      if (b.rl.stops.some(x => x.t < c.t - 0.02 && (x.tGo == null || x.tGo > c.t))) { if (k >= 0) used.add(k); covered++; continue; }
      if (k < 0) {
        // nicht einzeln erkannt, aber das Rennen stand ohnehin, bis das Auto wieder eingesetzt war
        const st = b.rl.stops.find(x => x.t <= c.t + 0.5 && (x.tGo == null || x.tGo >= (c.tIns ?? Infinity)));
        if (st && c.tIns != null && st.t <= c.tIns) covered++; else missed++;
        continue;
      }
      used.add(k); lat.push(b.rl.alarms[k].t - c.t);
    }
    const falseA = b.rl.alarms.filter((a, i) => !used.has(i));
    // Schuld: jeder echte Unfall gegen den beurteilten Vorfall zur gleichen Zeit mit denselben Autos
    let blameOk = 0, blameBad = 0, blameMiss = 0, blameUnclear = 0;
    const accIds = new Set();
    for (const a of w.accLog || []) {
      const inc = b.rl.incidents.find(x => x.t >= a.t - 0.05 && x.t <= a.t + 4 && x.ids.some(id => a.ids.includes(id)));
      if (!inc) { blameMiss++; continue; }
      accIds.add(inc);
      if (inc.culprit === a.culprit) blameOk++; else if (inc.culprit) blameBad++; else blameUnclear++;
    }
    const wrongPen = b.rl.incidents.filter(x => x.culprit && !accIds.has(x)).length; // Strafpunkt ohne Unfall
    return { accidents: (w.accLog || []).length, blameOk, blameBad, blameMiss, blameUnclear, wrongPen, incidents: b.rl.incidents.map(x => ({ t: +x.t.toFixed(2), kind: x.kind, culprit: x.culprit, ids: x.ids })), accLog: (w.accLog || []).map(x => ({ t: +x.t.toFixed(2), kind: x.kind, culprit: x.culprit })), crashes: (w.crashes || []).length, detected: lat.length, missed, covered, falseAlarms: falseA.length, falseList: falseA,
      latMean: lat.length ? lat.reduce((a, x) => a + x, 0) / lat.length : null, latMax: lat.length ? Math.max(...lat) : null,
      stops: b.rl.stops.length, stopTime: w.cu.stopped };
  }

  // Wo ist ein Auto jetzt? Aus der letzten Messung fortgeschrieben, auch wenn es gerade nicht zu sehen ist.
  // hidden: im letzten ausgewerteten Bild nicht gefunden; sigma: Unsicherheit der Position längs der Strecke
  function predictCar(b, id, t) {
    if (!b.pc || b.pc.t !== t || b.pc.ver !== b.fVer) predictAll(b, t);
    return b.pc.map[id] || null;
  }
  // Alle Autos auf einmal: Ein verdeckter Gegner kann das Auto vor ihm in derselben Spur nicht durchfahren.
  // Er staut sich dahinter (wichtig in langen Tunneln, wo niemand überholen kann außer an einer Weiche).
  function predictAll(b, t) {
    const map = {}, L = b.tr.L;
    for (const c of b.cars) map[c.id] = predictOne(b, c.id, t);
    for (let pass = 0; pass < 2; pass++) for (const c of b.cars) {
      const po = map[c.id], fo = b.f[c.id];
      if (!po || !po.hidden || po.kind === 'ki' || po.laneUnknown) continue;
      for (const x of b.cars) {
        const px = map[x.id]; if (x.id === c.id || !px || px.laneUnknown || px.lane !== po.lane || px.pit !== po.pit) continue;
        // nur wenn er ihn in der verdeckten Zeit überhaupt erreichen konnte (sonst ist "dahinter" ein Umlauf-Artefakt)
        const sxThen = px.s - px.v * (t - fo.t), was = wrap(sxThen - fo.s, L), now = wrap(px.s - po.s, L), trav = wrap(po.s - fo.s, L);
        if (trav < L / 2 && was > 0.05 && was < trav + P.CAR_LEN && (now > L - trav - P.CAR_LEN || now < P.CAR_LEN)) {
          po.s = wrap(px.s - P.CAR_LEN, L); po.v = Math.min(po.v, px.v); po.queued = x.id;
        }
      }
    }
    b.pc = { t, ver: b.fVer, map };
  }
  function predictOne(b, id, t) {
    const f = b.f[id];
    if (!f) return null;
    const c = b.cars.find(x => x.id === id), hist = c.kind === 'ki' ? b.ctl[id].hist : null, hidden = f.miss > 0;
    // verdeckter Gegner: mit dem Durchschnittstempo der letzten Sekunde weiter (das Filtertempo schwankt am Tunnelrand)
    let fp = f;
    if (!hist && hidden && f.hs && f.hs.length > 4 && !offIn(b.offs, f.hs[0][0] - 3, t)) { const a = f.hs[0], z = f.hs[f.hs.length - 1], dt = z[0] - a[0], ds = wrap(z[1] - a[1], b.tr.L);
      if (dt > 0.4 && ds < b.tr.L / 2) fp = { ...f, v: 0.5 * f.v + 0.5 * ds / dt }; }
    let p = propagate(b.tr, fp, t, hist, b.offs); const age = runAge(b, f.t, t);
    if (stale(b, f, t, p)) return null;
    // verdeckter Gegner in der Boxengasse (laut CU): hält an der Tankstelle, statt mit seinem Tempo weiterzufahren
    if (!hist && hidden && b.tr.pit && b.cu && b.cu.pit && b.cu.pit[id]) {
      const q = b.tr.pit, L = b.tr.L, x0 = wrap(f.s - q.a, L), x1 = wrap(p.s - q.a, L), xb = q.box - q.a;
      if (x0 <= xb + 0.02 && x1 > xb && x1 < L / 2) p = { ...p, s: q.box, v: 0 };
    }
    // Gegner, der verdeckt über eine Weiche fährt: kann auf beiden Spuren sein
    const laneUnknown = c.kind !== 'ki' && (f.laneUnknown || (hidden && passedSw(b.tr, f, p.s)));
    // KI-Autos: eigenes Gas bekannt, Unsicherheit klein; Gegner: Tempo geschätzt, wächst schneller
    const sigma = hidden ? (hist ? 0.02 + 0.08 * age : 0.03 + 0.2 * age) : 0;
    // in der Boxenspur (laut CU oder Kamera), solange die Vorhersage noch in der Boxengasse liegt
    const pit = pitOf(b, id) && inPitZone(b.tr, p.s, 0.05);
    return { s: p.s, v: p.v, lane: f.lane, laneUnknown, age, hidden, sigma, kind: c.kind, pit, o: slotO(b.tr, p.s, f.lane, pit) };
  }
  // In der Boxengasse? Laut CU (Sensoren in Ein- und Ausfahrt, Status per Bluetooth) oder laut Kamera (Querlage)
  const pitOf = (b, id) => !!(b.tr.pit && ((b.cu && b.cu.pit && b.cu.pit[id]) || (b.f[id] && b.f[id].pit)));

  // Entscheidung für ein KI-Auto im Regeltakt t; S: { mode, konst, risk, ble, tEff }
  function think(b, id, t, S) {
    const tr = b.tr, L = tr.L, out = { gas: 0, btn: false, info: {} }, I = out.info, ctl = b.ctl[id], D = vehDyn(ctl.hist.veh);
    b.risk = S.risk;
    let risk = S.risk;
    const f = b.f[id];
    // gesendetes Gas aufheben, solange es für die Fortschreibung ab der letzten Messung gebraucht wird (lange Tunnel)
    const keepFrom = Math.min(t - 2.5, f ? f.t - 0.05 : t);
    while (ctl.hist.length > 1 && ctl.hist[1].t <= keepFrom) ctl.hist.shift();
    if (b.rl.phase !== 'race') {
      I.note = b.rl.phase === 'stop' ? 'Rennen gestoppt: Gas 0' : `Startampel ${b.rl.lights || 0} von 5: Gas 0`;
      if (f) { const p = propagate(tr, f, t, ctl.hist, b.offs); Object.assign(I, { s: p.s, v: p.v, lane: f.lane, age: t - f.t }); }
      return out;
    }
    if (S.mode === 'konst') {
      out.gas = S.konst; I.note = 'Konstantes Gas, keine KI';
      if (f) { const p = propagate(tr, f, t, ctl.hist, b.offs); Object.assign(I, { s: p.s, v: p.v, lane: f.lane, age: t - f.t }); }
      return out;
    }
    if (!f) { I.note = 'Auto nicht im Bild: Gas 0'; return out; }
    if (t - f.t > keepFor(b.fps)) {
      const p = propagate(tr, f, t, ctl.hist, b.offs), back = Math.min(wrap(p.s - f.s, L), 0.6);
      if (b.vis && hiddenOn(b, p.s - back, p.s, f.lane)) {
        // in einem bekannten Tunnel: weiter nach Modell und eigenem Gas, mit weniger Risiko
        risk = Math.min(risk, P.TUN_RISK); I.tunnel = true;
      } else {
        // länger nicht gesehen, wo es zu sehen sein müsste: langsam weiter, damit es nicht verdeckt liegen bleibt
        out.gas = P.CRAWL;
        Object.assign(I, { s: p.s, v: p.v, lane: f.lane, age: t - f.t, blind: true,
          note: `seit ${Math.round((t - f.t) * 1000)} ms nicht gesehen: langsam weiter` });
        return out;
      }
    }
    const prof = profFor(b, id, risk);
    // Eigener Spurwechsel ist bekannt: Taste rechtzeitig gesendet und Weiche ganz durchfahren → neue Spur annehmen.
    // In der Weiche bestimmt die Messung die Spur (dort liegt das Auto noch halb auf der alten Seite); hat sie den
    // Wechsel bis zum Ende nicht gesehen (z. B. verdeckt oder mit einem anderen Auto zu einem Fleck verschmolzen),
    // gilt hier die Zielspur.
    if (ctl.swS != null && !ctl.didSw) {
      const pNow = propagate(tr, f, t, ctl.hist, b.offs), d = wrap(pNow.s - ctl.swS, L);
      if (d < P.SWL + 0.5 && d > P.SWL) {
        ctl.didSw = true;
        if (f.lane === ctl.fromLane) { f.lane = 1 - f.lane; f.oF = laneOff(f.lane) * 0.6; f.cnt = 0; b.fVer = (b.fVer || 0) + 1; }
      }
    }
    const lane = f.lane, now = propagate(tr, f, t, ctl.hist, b.offs), v = now.v, s = now.s;
    const age = t - f.t;
    // Bis der neue Befehl wirkt, fahren die schon gesendeten Befehle das Auto
    const p1 = propagate(tr, { ...f }, Math.max(S.tEff, f.t), ctl.hist, b.offs), s1 = p1.s, v1 = p1.v;
    const look = wrap(s1 - s, L);

    // Boxenstopp im Tankmodus. Tankstand und wer in der Boxengasse ist, meldet die CU (ganze Stufen, mit Verzögerung).
    // Phasen: plan (Tank wird knapp) → in (eingefahren, zur Tankstelle) → box (steht und tankt) → out (hinaus, an der
    // Ausfahrt erst, wenn auf der Spur keiner kommt)
    const pt = tr.pit, cu = b.cu, tank = !!(pt && cu && cu.tank);
    if (!tank) ctl.pit = null;
    let stopAt = null, pitBtn = false, pitNote = null;
    if (tank) {
      const fuel = cu.fuel[id], xA = wrap(s - pt.a, L);
      // Verbrauch je Runde aus dem Tankstand an der Ziellinie (bis dahin geschätzt)
      if (ctl.lastS != null && ctl.lastS > 0.75 * L && s < 0.25 * L) (ctl.fuelLog || (ctl.fuelLog = [])).push(fuel);
      ctl.lastS = s;
      const fl = ctl.fuelLog || [], perLap = fl.length >= 3 ? Math.max(0.5, (fl[0] - fl[fl.length - 1]) / (fl.length - 1)) : 1.5;
      // eine Runde Reserve, falls die Box beim ersten Mal voll ist
      if (!ctl.pit && fuel <= Math.ceil(2.5 * perLap) + 1) ctl.pit = { phase: 'plan', t };
      // schon in der Boxengasse, ohne dass die KI es geplant hat (hineingesetzt): wie nach der Einfahrt weiter
      if ((!ctl.pit || ctl.pit.phase === 'plan') && cu.pit[id] && wrap(s - pt.a, L) < pt.c - pt.a - 0.02) ctl.pit = { phase: 'in', t, tIn: t };
      const q = ctl.pit;
      if (q && q.phase === 'plan') {
        pitNote = `Tank ${fuel}/${P.FUEL_MAX}: Boxenstopp geplant${lane !== pt.lane ? ', erst in Spur ' + (pt.lane + 1) : ''}`;
        if (lane === pt.lane) {
          const dA = wrap(pt.a - s, L);
          if (dA < L / 2) {
            // Box voll (zwei Autos drin, oder eines steht noch am Anfang der Boxenspur): eine Runde später, auch mit fast leerem
            // Tank (wer in der Einfahrt warten müsste, stünde halb auf der Spur). Einmal entschieden, bleibt die Taste bis zur
            // Einfahrt gedrückt.
            let n = 0, near = false;
            for (const o of b.cars) { if (o.id === id || !pitOf(b, o.id)) continue; const po = predictCar(b, o.id, t); if (!po) continue;
              const x = wrap(po.s - pt.a, L); if (x < pt.c - pt.a) { n++; if (x < pt.b - pt.a + 0.15) near = true; } }
            // Taste rechtzeitig vor der Einfahrt, und nur wenn das Auto vor der Ausfahrt sicher steht
            if (!q.commit && dA < look + 0.6 && wrap(pt.c - 0.05 - s, L) > v * D.tauB + 0.05 && n < 2 && !near) q.commit = true;
            if (q.commit) { pitBtn = true; q.btnT = t; pitNote = 'Weichentaste: in die Boxengasse'; }
          } else if (q.commit && xA < 0.3 && t - q.btnT < 0.3) { q.phase = 'in'; q.tIn = t; (b.swReq || (b.swReq = {}))[id] = { s: pt.a, t }; }
          else q.commit = false;
        }
      }
      if (q && q.phase === 'in') {
        stopAt = pt.box; pitNote = 'Boxengasse: zur Tankstelle';
        // nicht hineingekommen (Taste zu spät): die CU meldet das Auto nicht in der Boxengasse (Abfrage alle 50 ms)
        if (t - q.tIn > 0.2 && !pitOf(b, id)) { ctl.pit = { phase: 'plan', t }; stopAt = null; }
        else if (xA >= pt.c - pt.a - 0.02 && xA < L / 2) q.phase = 'out'; // an der Tankstelle vorbei: ohne Tanken weiter
        else if (v < 0.12 && xA > 0.1) { q.phase = 'box'; q.tBox = t; }
      }
      if (q && q.phase === 'box') {
        stopAt = s; pitNote = `tankt: ${fuel}/${P.FUEL_MAX}`;
        if ((fuel >= P.FUEL_MAX && t - q.tBox > 0.4) || t - q.tBox > 12) q.phase = 'out';
      }
      if (q && q.phase === 'out') {
        pitNote = 'fährt aus der Box';
        if (xA > pt.d - pt.a + 0.05 && xA < L / 2) { ctl.pit = null; ctl.fuelLog = []; }
        else if (xA < pt.c - pt.a - 0.02) {
          // Einfädeln: Wann wäre das Auto mit Vollgas am Anfang und am Ende der Ausfahrt, wann der Nächste auf der Spur?
          const tR = dist => { let x = 0, vv = v, tt = 0; while (x < dist && tt < 4) { vv += (D.vTop - vv) * 0.01 / D.tauA; x += vv * 0.01; tt += 0.01; } return tt; };
          const tC = tR(wrap(pt.c - s, L)), tD = tR(wrap(pt.d - s, L));
          const unsafe = b.cars.some(o => {
            if (o.id === id) return false;
            const po = predictCar(b, o.id, t);
            if (!po || po.pit || (po.lane !== pt.lane && !po.laneUnknown)) return false;
            if (wrap(po.s - pt.c + P.CAR_LEN, L) < pt.d - pt.c + 2 * P.CAR_LEN) return true; // gerade in der Ausfahrt
            const x = wrap(pt.d - po.s, L), vq = Math.max(po.v, 0.3);
            if (x > L / 2) return false;
            // er darf nicht in die Ausfahrt kommen, solange das Auto dort ist, und nicht so dicht dahinter, dass er auffährt
            return (x + po.sigma) / vq > tC - 0.25 && (x - po.sigma) / vq < tD + (0.9 + P.CAR_LEN) / vq;
          });
          if (unsafe) { stopAt = wrap(pt.c - 0.04, L); pitNote = `wartet an der Ausfahrt: Verkehr auf Spur ${pt.lane + 1}`; }
        }
      }
    }
    const mePit = !!(ctl.pit && ctl.pit.phase !== 'plan'), planPit = !!(ctl.pit && ctl.pit.phase === 'plan');
    // Boxenspur und ihre Spur berühren sich nur in Ein- und Ausfahrt: ein Auto in der Box ist sonst kein Hindernis
    // (und umgekehrt), außer es fährt gleich aus der Box heraus
    const meets = po => {
      if (!pt || po.lane !== pt.lane || !!po.pit === mePit) return true;
      const xq = wrap(po.s - pt.a, L), xm = wrap(s - pt.a, L);
      if (po.pit) return xq < pt.b - pt.a || (xq >= pt.c - pt.a - 0.25 && xq < pt.d - pt.a && po.v > 0.2);
      return xm < pt.b - pt.a || (xm >= pt.c - pt.a && xm < pt.d - pt.a);
    };

    // Andere Autos aus der Verfolgung, auf jetzt fortgeschrieben
    let gap = null, vS = null;
    const others = [];
    for (const o of b.cars) {
      if (o.id === id) continue;
      const po = predictCar(b, o.id, t);
      if (!po) continue;
      // Verdeckte Autos bleiben Hindernisse, nur mit wachsender Unsicherheit (zur sicheren Seite gerechnet)
      // eigene KI-Autos, die an einer Weiche die Spur wechseln wollen: dort sind sie danach auf der anderen Spur
      const oc = b.ctl[o.id], oSw = oc && oc.btnUntil != null && oc.swS != null ? oc.swS : null;
      others.push({ s: po.s, v: po.v, lane: po.lane, sig: po.sigma, sw: oSw });
      if (po.laneUnknown) others.push({ s: po.s, v: po.v, lane: 1 - po.lane, sig: po.sigma }); // auf beiden Spuren rechnen
      const g = Math.max(0, wrap(po.s - s, L) - po.sigma);
      if ((po.lane === lane || po.laneUnknown) && meets(po) && wrap(po.s - s, L) < L / 2 + 0.5 && (gap === null || g < gap)) { gap = g; vS = po.v; }
    }
    const nx = nextSwitch(tr, s, lane), dSw = nx ? nx.d : Infinity;

    // Überholen: Weichentaste vor der nächsten passenden Weiche, wenn vorn einer bremst und die Nachbarspur frei ist
    // Ein Auto vorn auf der Zielspur: Am Weichenende muss noch Platz sein, um auf sein Tempo herunterzubremsen
    // (sonst fährt man beim Einfädeln auf, z. B. nach dem Neustart, wenn es in der Weiche steht)
    const freeAt = d => { const tSw = d / Math.max(v, 0.3), vSw = Math.max(v, 1);
      return others.every(o => { const same = o.lane === lane; if (same && !(nx && o.sw === nx.s)) return true;
        const x = wrapSigned(o.s + o.v * tSw - (s + d), L);
        if (same && x <= 0) return true; // eigenes Auto dahinter, das auch wechselt: fährt hinterher (Abstand hält es selbst)
        if (Math.abs(x) <= 0.35 + o.sig) return false;
        return x < 0 || x + o.v * P.SWL / vSw - P.SWL - P.CAR_LEN - o.sig > Math.max(0, vSw - o.v) * D.tauB; }); };
    const slowAhead = (gl, vl) => gap !== null && gap < gl && vS < v + vl;
    if (ctl.btnUntil !== null && wrap(ctl.btnUntil - s, L) > L / 2) ctl.btnUntil = null;
    if (ctl.safeUntil != null && wrap(ctl.safeUntil - s, L) > L / 2) ctl.safeUntil = null;
    if (ctl.btnUntil !== null && ctl.swS != null) {
      // Noch vor der Weiche und der Befehl käme rechtzeitig: abbrechen, wenn die Lücke weg ist
      const d = wrap(ctl.swS - s, L);
      if (d < L / 2 && d > look + 0.02 && (!(slowAhead(1.5, 0.5) || ctl.swPit) || !freeAt(d))) { ctl.btnUntil = null; ctl.safeUntil = null; ctl.swS = null; if (b.swReq) delete b.swReq[id]; }
    }
    // Boxenstopp geplant: in die Spur der Boxengasse wechseln (an einer Weiche vor der Einfahrt), dort nicht mehr überholen
    const toPit = planPit && lane !== pt.lane && dSw < wrap(pt.a - s, L);
    if (ctl.btnUntil === null && ((slowAhead(1.3, 0.4) && !mePit && !(planPit && lane === pt.lane)) || toPit) && dSw > look + 0.02 && dSw < look + 0.9 && freeAt(dSw)) {
      ctl.swS = nx.s; ctl.btnUntil = wrap(nx.s + 0.1, L); ctl.fromLane = lane; ctl.didSw = false; ctl.swPit = toPit;
      (b.swReq || (b.swReq = {}))[id] = { s: nx.s, t }; // für die Rennleitung: diese Weiche hat die KI selbst gestellt
      ctl.safeUntil = wrap(nx.s + P.SWL + 0.45, L); // bis hierhin kann das Auto auf beiden Spuren sein
    }
    out.btn = ctl.btnUntil !== null || pitBtn;

    const profs = ctl.safeUntil != null ? prof : [prof[lane]];
    // Halten an der Tankstelle oder vor der Ausfahrt: so schnell, dass das Auto mit Gas 0 bis dorthin ausrollt
    const stopLim = d => { if (stopAt == null) return Infinity; const x = wrap(stopAt - (s1 + d), L); return x < L / 2 ? Math.max(0, x - 0.02) / D.tauB : 0; };
    let vRef = Infinity;
    for (let d = 0; d <= v1 * P.CTRL_DT * 2 + 0.03; d += 0.01) {
      for (const p of profs) vRef = Math.min(vRef, sample(tr, p, s1 + d));
      vRef = Math.min(vRef, stopLim(d));
    }
    let why = 'Kurvenprofil', vf = null;
    // Kurz vor dem Spurwechsel zählt der Vordermann nicht mehr, außer er ist noch vor der Stelle, an der die beiden Spuren
    // auseinander sind, und das Auto käme ihm bis dahin zu nahe (z. B. nach dem Neustart, wenn er noch steht)
    const leaving = out.btn && ctl.btnUntil !== null && wrap(ctl.btnUntil - s, L) < 0.5 && (() => {
      if (ctl.swS == null || gap === null) return true;
      const dSep = wrapSigned(ctl.swS - s, L) + 0.6 * P.SWL; if (dSep <= 0) return true;
      return gap + vS * dSep / Math.max(v, 0.5) - dSep > P.CAR_LEN + 0.03; })();
    if (gap !== null && gap < 0.5 && !leaving) {
      vf = vS * (gap < (mePit ? 0.17 : 0.25) ? 0.8 : 1); // in der Boxenspur dichter auffahren (dort fährt man langsam)
      if (vf < vRef) { vRef = vf; why = 'Abstand zum Vordermann'; } else vf = null;
    }
    // Vorausschauende Gaswahl: höchste Stufe, bei der das Auto bis zum nächsten wirksamen Befehl unter dem
    // Sollprofil bleibt. Der Sicherheitsabstand wächst mit dem BLE-Raster und mit dem Alter des letzten Bildes.
    const H = Math.max(P.CTRL_DT, S.ble || 0) + 0.006;
    const vLim = d => { let m = stopLim(d); for (const p of profs) m = Math.min(m, sample(tr, p, s1 + d)); return m; };
    const margin = 0.09 + 1.0 * (S.ble || 0) + 0.12 * Math.min(1, age);
    for (let g = P.LEVELS; g >= 0; g--) {
      const tg = g / P.LEVELS * D.vTop;
      let vv = v1, d = 0, okk = true;
      for (let h = 0; h < H; h += 0.004) {
        vv += (tg - vv) * 0.004 / (tg > vv ? D.tauA : D.tauB);
        d += vv * 0.004 / Math.max(0.3, 1 - at(tr, s1 + d).k * laneOff(lane));
        if (vv + margin > vLim(d)) { okk = false; break; }
      }
      if (okk) { out.gas = g; break; }
    }
    if (out.gas === 0) why += ', bremsen';
    if (vf !== null) out.gas = Math.min(out.gas, clamp(Math.round(vf / D.vTop * P.LEVELS), 0, P.LEVELS));
    if (stopAt != null && out.gas === 0) why = 'hält in der Boxengasse';
    Object.assign(I, { s, v, v1, s1, lane, vRef, look, gap, dSw, why, age, tunnel: !!I.tunnel, pit: ctl.pit ? ctl.pit.phase : null, fuel: tank ? cu.fuel[id] : null,
      note: pitBtn || (pitNote && !out.btn) ? pitNote : out.btn ? (ctl.swPit ? 'Weichentaste: Spurwechsel zur Boxengasse' : 'Weichentaste: Überholen an der nächsten Weiche') : I.tunnel ? 'im Tunnel: fährt nach Modell und eigenem Gas' : why });
    return out;
  }

  // Kamerabild aufgenommen (tCap) und ausgewertet: Ergebnis steht nach Auslesen und Auswertung bereit.
  // tProc: Auswertezeit (s). Langsame Hardware: die Auswertung belegt die ganze Bildperiode.
  function frame(w, meas, tCap, tProc) {
    const tAvail = tCap + P.READOUT + tProc;
    w.frames.push({ tCap, tAvail, tProc, meas });
    return tAvail;
  }

  // Regeltakt: fertige Bilder einrechnen, für alle KI-Autos entscheiden, Befehl per BLE schicken.
  // S: { mode, konst, risk, ble, drop, fps }
  function control(w, b, t, S) {
    b.fps = S.fps || 60;
    b.cu = cuInfo(w, t); // Tank und Boxengasse laut CU (Bluetooth-Abfrage)
    let lastCap = null, lastAvail = null;
    while (w.frames.length && w.frames[0].tAvail <= t) {
      const fr = w.frames.shift();
      perceive(b, fr.meas, fr.tCap);
      w.lastCap = fr.tCap; w.lastAvail = fr.tAvail; w.lastProc = fr.tProc;
    }
    lastCap = w.lastCap ?? null; lastAvail = w.lastAvail ?? null;
    referee(w, b, t, S);
    const tDecide = t + 0.001;
    if (w.bleI !== S.ble) { w.bleI = S.ble; w.blePhase = rand() * S.ble; }
    const tArr = bleArrival(tDecide, S.ble, w.blePhase);
    const tEff = tArr + P.BEACON / 2;
    const res = {}, cmds = {}, payload = [];
    w.seq = ((w.seq || 0) + 1) & 255;
    payload.push(w.seq);
    let n = 0;
    for (const c of w.cars) if (c.kind === 'ki') {
      const r = think(b, c.id, t, { ...S, tEff });
      res[c.id] = r; cmds[c.id] = { gas: r.gas, btn: r.btn };
      payload.push(+c.id.slice(1), r.gas | (r.btn ? 0x80 : 0)); n++;
    }
    payload.splice(1, 0, n); // Folgenummer, Anzahl, je Auto: Regler-ID, Gas (Bit 7 = Weichentaste)
    if (!S.drop && n) {
      w.q.push({ tCap: lastCap, tAvail: lastAvail, tDecide, tArr, cmds });
      for (const id in cmds) b.ctl[id].hist.push({ t: tEff, gas: cmds[id].gas });
    }
    return { res, cmds, payload, tDecide, tArr, tEff };
  }

  const Kern = { P, TRACKS, KI_CLS, OPP_CLS, rand, seed, makeTrack, at, locate, profile, sample, nextSwitch,
    makeCar, pose, lanePt, laneAt, topH, makeWorld, BODIES, TIRES, BODY_OF, defaultVeh, serieVeh, vehDyn, profFor, stepWorld, bleArrival, calibrate, calibrateFromTrack, camFromPose, distTransform, project, rayFrom, localize,
    CAMS, placeCamera, poseAxes, sensorHint, makeBrain, cuSend, cuStatus, cuInfo, pitShape, pitO, inPitZone, slotO, rlScore, runAge, buildVis, visAt, perceive, think, frame, control, propagate, predictCar, LIVERIES, BODY, liveryAt, colorBin, buildRoi, detectCars, carAreaPx, buildBias, describe, appDist, appCost, assign, hungarian, N_SEC, secOf, wrap, wrapSigned, laneOff };
  if (typeof module !== 'undefined' && module.exports) module.exports = Kern;
  else root.Kern = Kern;
})(typeof self !== 'undefined' ? self : this);
