/* Geräusche des Renn-Cockpits. Der Browser erzeugt alle Klänge selbst, es gibt keine Tondateien.
   GERAEUSCHE   die Liste zum Ein- und Ausschalten
   KLANG        wie jedes Ereignis klingt
   ereignisse() liest aus zwei aufeinanderfolgenden Ständen ab, was gerade passiert ist */
'use strict';

const GERAEUSCHE = [            // bei: Ereignisse, die dieser Schalter betrifft; aus: anfangs ausgeschaltet
  { id: 'ampel', name: 'Startampel', text: 'Piep je Licht, langer Ton beim Start', bei: ['licht', 'los'] },
  { id: 'fehlstart', name: 'Fehlstart', text: 'Tiefer Summer', bei: ['fehlstart'] },
  { id: 'ueberfahrt', name: 'Zieldurchfahrt', text: 'Auto rauscht vorbei, jedes klingt etwas anders', bei: ['ueberfahrt'] },
  { id: 'bestzeit', name: 'Schnellste Runde', text: 'Helle Tonfolge bei neuer Bestzeit aller Fahrer', bei: ['bestzeit'] },
  { id: 'eigene', name: 'Persönliche Bestzeit', text: 'Zwei Glockentöne', bei: ['eigene'], aus: true },
  { id: 'fuehrung', name: 'Führungswechsel', text: 'Doppelhupe', bei: ['fuehrung'] },
  { id: 'letzte', name: 'Letzte Runde', text: 'Handglocke', bei: ['letzte'] },
  { id: 'sieg', name: 'Sieg', text: 'Fanfare und Jubel', bei: ['sieg'] },
  { id: 'ziel', name: 'Zieleinlauf', text: 'Drucklufthorn für jedes weitere Auto im Ziel', bei: ['ziel'] },
  { id: 'zeit', name: 'Qualifying-Ende', text: 'Langes Horn, wenn die Zeit um ist', bei: ['zeit'] },
  { id: 'bonus', name: 'Arcade-Bonus', text: 'Töne hüpfen nach oben', bei: ['bonus'] },
  { id: 'panne', name: 'Arcade-Panne', text: 'Trauriges Horn', bei: ['panne'] },
  { id: 'pause', name: 'Unterbrechung', text: 'Abwärts beim Anhalten, aufwärts beim Weiterfahren', bei: ['pause', 'weiter'] },
  { id: 'tank', name: 'Tank fast leer', text: 'Dreifacher Warnton', bei: ['tank'] },
  { id: 'box', name: 'Boxenstopp', text: 'Schlagschrauber', bei: ['box'] },
  { id: 'ansage', name: 'Ansage', text: 'Stimme nennt Bestzeiten, Führung und Sieger', bei: [] },
];
// Passiert mehreres auf einmal, klingen die zwei wichtigsten nacheinander. Die Zieldurchfahrt läuft immer mit.
const RANG = ['los', 'fehlstart', 'pause', 'weiter', 'licht', 'sieg', 'zeit', 'letzte', 'bonus', 'panne', 'bestzeit', 'ziel', 'fuehrung', 'eigene', 'tank', 'box'];

const lichter = a => a === 1 ? 5 : a > 1 && a < 7 ? a - 1 : 0;      // Ampelwerte der Control Unit, wie OpenLap sie liest

function ereignisse(alt, s) {
  const l = [], neu = (art, nr) => l.push({ art, nr });
  if (!alt) return l;
  const licht = lichter(s.ampel);
  if (alt.phase === 'ampel' && s.phase === 'laeuft') neu('los');
  else if (s.ampel === 9 && alt.ampel !== 9) neu('fehlstart');
  else if (s.phase === 'ampel' && licht && s.ampel !== alt.ampel && (licht > lichter(alt.ampel) || alt.ampel === 1)) neu('licht');
  if (alt.phase === 'laeuft' && s.phase === 'pause') neu('pause');
  if (alt.phase === 'pause' && s.phase === 'laeuft') neu('weiter');

  const gelesen = Math.max(0, ...(alt.meldungen || []).map(m => m.id));
  for (const m of s.meldungen || []) if (m.id > gelesen) {
    if (m.karte) neu(m.karte.gut ? 'bonus' : 'panne', m.karte.nr);
    else if (m.art === 'zeit') neu('zeit');
  }
  const gefahren = f => f.gefahren ?? f.runden;               // Arcade schenkt und streicht Runden, gefahren ist gefahren
  const vorher = new Map(alt.zeilen.map(f => [f.nr, f]));
  const rekord = Math.min(...alt.zeilen.filter(f => f.platz != null && f.beste_ms != null).map(f => f.beste_ms));   // ohne Pace-Car
  for (const f of s.zeilen) {
    const v = vorher.get(f.nr);
    if (!v || gefahren(f) > gefahren(v)) neu('ueberfahrt', f.nr);
    if (!v) continue;                                         // erste Überfahrt, startet nur die Zeit
    if (gefahren(f) > gefahren(v) && f.platz != null) {
      if (rekord < Infinity && f.letzte_ms < rekord) neu('bestzeit', f.nr);
      else if (v.beste_ms != null && f.letzte_ms < v.beste_ms) neu('eigene', f.nr);
    }
    if (f.fertig && !v.fertig && f.nr !== s.sieger && s.modus !== 'qualifying') neu('ziel', f.nr);
    if (f.tank != null && f.tank <= 2 && v.tank > 2) neu('tank', f.nr);
    if (f.in_box && !v.in_box) neu('box', f.nr);
  }
  if (s.sieger != null) {
    if (alt.sieger == null) neu('sieg', s.sieger);
  } else if (s.phase === 'laeuft' && alt.phase === 'laeuft' && s.modus !== 'qualifying') {
    const vorn = z => (z.zeilen.find(f => f.platz === 1 && f.runden > 0) || {}).nr;
    if (vorn(alt) && vorn(s) !== vorn(alt)) neu('fuehrung', vorn(s));
    if (s.ziel_runden > 1 && s.runde === s.ziel_runden && alt.runde < s.runde) neu('letzte');
  }
  return l;
}

/* ---- Bausteine: k ist der AudioContext, z das Ziel, t der Beginn in Sekunden ---- */
function huelle(k, z, t, dauer, laut, an = .008) {            // Lautstärke: schnell auf, langsam aus
  const g = k.createGain();
  g.gain.setValueAtTime(.0001, t);
  g.gain.exponentialRampToValueAtTime(laut, t + an);
  g.gain.exponentialRampToValueAtTime(.0001, t + dauer);
  g.connect(z);
  return g;
}
function halten(k, z, t, dauer, laut) {                       // Lautstärke: gleichbleibend, ohne Knacken
  const g = k.createGain();
  g.gain.setValueAtTime(0, t);
  g.gain.linearRampToValueAtTime(laut, t + .015);
  g.gain.setValueAtTime(laut, t + dauer - .04);
  g.gain.linearRampToValueAtTime(0, t + dauer);
  g.connect(z);
  return g;
}
function filter(k, z, art, hz, q = .7) {
  const f = k.createBiquadFilter();
  f.type = art;
  f.frequency.value = hz;
  f.Q.value = q;
  f.connect(z);
  return f;
}
function welle(k, z, t, dauer, hz, art = 'triangle', verstimmt = 0) {
  const o = k.createOscillator();
  o.type = art;
  o.frequency.setValueAtTime(hz, t);
  o.detune.value = verstimmt;
  o.connect(z);
  o.start(t);
  o.stop(t + dauer);
  return o;
}
const rauschpuffer = new WeakMap();
function rauschen(k, z, t, dauer) {
  let p = rauschpuffer.get(k);
  if (!p) {
    p = k.createBuffer(1, k.sampleRate * 2, k.sampleRate);
    const d = p.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    rauschpuffer.set(k, p);
  }
  const q = k.createBufferSource();
  q.buffer = p;
  q.loop = true;
  q.connect(z);
  q.start(t, Math.random());
  q.stop(t + dauer);
}
function glocke(k, z, t, hz, dauer, laut) {                   // unharmonische Teiltöne, hohe klingen schneller aus
  for (const [f, l, d] of [[1, 1, 1], [2, .6, .75], [2.76, .45, .5], [4.1, .25, .3], [5.4, .2, .18]])
    welle(k, huelle(k, z, t, dauer * d, laut * l, .003), t, dauer * d, hz * f, 'sine');
}
function blech(k, z, t, dauer, toene, laut, hell) {           // Hupe, Horn, Trompete: verstimmte Sägezähne
  const g = halten(k, z, t, dauer, laut), f = filter(k, g, 'lowpass', hell);
  f.frequency.setValueAtTime(hell * .5, t);
  f.frequency.linearRampToValueAtTime(hell, t + .05);
  for (const hz of toene) for (const v of [-7, 7]) welle(k, f, t, dauer, hz, 'sawtooth', v);
}

/* ---- Klänge. Rückgabe: Sekunden, nach denen die Ansage sprechen darf ---- */
const KLANG = {
  licht(k, z, t) { welle(k, filter(k, halten(k, z, t, .2, .24), 'lowpass', 2600), t, .2, 660, 'square'); return 0; },
  los(k, z, t) {
    const f = filter(k, halten(k, z, t, .75, .13), 'lowpass', 4200);
    welle(k, f, t, .75, 1320, 'square');
    welle(k, f, t, .75, 660, 'square');
    return .1;
  },
  fehlstart(k, z, t) {
    for (const d of [0, .38]) blech(k, z, t + d, .3, [98, 104], .24, 900);
    return .7;
  },
  ueberfahrt(k, z, t, nr = 1) {                               // Tonhöhe fällt beim Vorbeifahren, links nach rechts
    const dauer = .95, mitte = t + .36, hz = 165 * (1 + (nr - 1) * .08);
    let ziel = z;
    if (k.createStereoPanner) {
      ziel = k.createStereoPanner();
      ziel.pan.setValueAtTime(-.8, t);
      ziel.pan.linearRampToValueAtTime(.8, t + dauer);
      ziel.connect(z);
    }
    const g = k.createGain();
    g.gain.setValueAtTime(.0001, t);
    g.gain.exponentialRampToValueAtTime(.26, mitte);
    g.gain.exponentialRampToValueAtTime(.0001, t + dauer);
    g.connect(ziel);
    const motor = filter(k, g, 'lowpass', 700, 1.2);
    motor.frequency.setValueAtTime(700, t);
    motor.frequency.exponentialRampToValueAtTime(3000, mitte);
    motor.frequency.exponentialRampToValueAtTime(500, t + dauer);
    for (const [faktor, art] of [[1, 'sawtooth'], [2.01, 'sawtooth'], [.5, 'square']]) {
      const o = welle(k, motor, t, dauer, hz * faktor * 1.22, art);
      o.frequency.setValueAtTime(hz * faktor * 1.22, mitte - .1);
      o.frequency.exponentialRampToValueAtTime(hz * faktor * .82, mitte + .16);
    }
    const wind = filter(k, g, 'bandpass', 1800, .8);
    wind.frequency.setValueAtTime(1800, t);
    wind.frequency.exponentialRampToValueAtTime(600, t + dauer);
    rauschen(k, wind, t, dauer);
    return .3;
  },
  bestzeit(k, z, t) {
    [1047, 1319, 1568].forEach((hz, i) => {
      welle(k, huelle(k, z, t + i * .075, .22, .28), t + i * .075, .22, hz);
      welle(k, huelle(k, z, t + i * .075, .12, .05), t + i * .075, .12, hz * 2, 'square');
    });
    glocke(k, z, t + .225, 2093, 1, .21);
    return .7;
  },
  eigene(k, z, t) {
    glocke(k, z, t, 784, .5, .2);
    glocke(k, z, t + .13, 1047, .8, .2);
    return .5;
  },
  fuehrung(k, z, t) {
    blech(k, z, t, .12, [415, 523], .14, 3000);
    blech(k, z, t + .18, .3, [415, 523], .14, 3000);
    return .5;
  },
  letzte(k, z, t) {
    for (let i = 0; i < 6; i++) glocke(k, z, t + i * .17, i % 2 ? 1290 : 1245, i === 5 ? 1.6 : .7, .15);
    return 1.3;
  },
  sieg(k, z, t) {
    for (const [ab, dauer, toene] of [[0, .13, [392, 523]], [.16, .13, [392, 523]], [.32, .13, [392, 523]], [.48, .36, [523, 659]],
      [.88, .16, [440, 587]], [1.08, 1.05, [523, 659, 784]]]) blech(k, z, t + ab, dauer, toene, .13, 3400);
    const g = k.createGain(), jubel = filter(k, g, 'bandpass', 1100, .6);      // Publikum: an- und abschwellendes Rauschen
    g.gain.setValueAtTime(.0001, t + .9);
    for (const [ab, laut] of [[1.4, .3], [1.75, .2], [2.1, .32], [2.6, .22], [3, .26], [4.4, .0001]]) g.gain.exponentialRampToValueAtTime(laut, t + ab);
    g.connect(z);
    rauschen(k, jubel, t + .9, 3.5);
    return 2.1;
  },
  ziel(k, z, t) { blech(k, z, t, .55, [311, 370, 466], .12, 2600); return .6; },
  zeit(k, z, t) { blech(k, z, t, 1.1, [233, 294, 349], .12, 2200); return 1.1; },
  bonus(k, z, t) {
    [523, 659, 784, 1047, 1319].forEach((hz, i) => {
      const f = filter(k, halten(k, z, t + i * .065, .09, i === 4 ? .2 : .14), 'lowpass', 3600);
      welle(k, f, t + i * .065, .09, hz, 'square');
    });
    glocke(k, z, t + .33, 1568, .6, .14);
    return .6;
  },
  panne(k, z, t) {                                            // drei fallende Töne, der letzte leiert
    [[0, .2, 311], [.24, .2, 277], [.48, .6, 247]].forEach(([ab, dauer, hz], i) => {
      const f = filter(k, halten(k, z, t + ab, dauer, .22), 'lowpass', 1300, 2);
      for (const v of [-6, 6]) {
        const o = welle(k, f, t + ab, dauer, hz, 'sawtooth', v);
        if (i < 2) continue;
        for (let n = 1; n <= 8; n++) o.frequency.linearRampToValueAtTime(hz * (1 - n * .012) * (n % 2 ? 1.025 : .985), t + ab + n * dauer / 8);
      }
    });
    return 1;
  },
  pause(k, z, t) {
    [660, 440].forEach((hz, i) => welle(k, huelle(k, z, t + i * .16, .5, .6), t + i * .16, .5, hz));
    return .4;
  },
  weiter(k, z, t) {
    [440, 660].forEach((hz, i) => welle(k, huelle(k, z, t + i * .16, .5, .6), t + i * .16, .5, hz));
    return .4;
  },
  tank(k, z, t) {
    for (let i = 0; i < 3; i++) welle(k, filter(k, halten(k, z, t + i * .16, .11, .24), 'lowpass', 3200), t + i * .16, .11, 932, 'square');
    return .5;
  },
  box(k, z, t) {                                              // Schlagschrauber: zweimal kurz rattern
    for (const ab of [0, .55]) {
      for (let i = 0; i < 11; i++) {
        const s = t + ab + i * .035;
        rauschen(k, filter(k, huelle(k, z, s, .034, 1.5, .002), 'bandpass', 2400, 1.2), s, .032);
      }
      const o = welle(k, filter(k, halten(k, z, t + ab, .42, .12), 'lowpass', 1800), t + ab, .42, 240, 'sawtooth');
      o.frequency.linearRampToValueAtTime(330, t + ab + .3);
    }
    return 1;
  },
};

/* Welcher von mehreren offenen Tabs macht Ton? Der zuletzt benutzte; bei Gleichstand entscheidet die Kennung, damit es immer genau einer ist. */
function tonHat(ich, andere) {
  for (const [id, zeit] of andere) if (zeit > ich.zeit || (zeit === ich.zeit && id > ich.id)) return false;
  return true;
}
