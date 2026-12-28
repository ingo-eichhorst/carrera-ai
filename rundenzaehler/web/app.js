/* Renn-Cockpit, Anzeige. Der Mac schickt bei jeder Änderung den ganzen Stand, hier wird nur gezeichnet. */
'use strict';
const $ = id => document.getElementById(id);
const el = (art, klasse, text) => {
  const e = document.createElement(art);
  if (klasse) e.className = klasse;
  if (text !== undefined) e.textContent = text;
  return e;
};

let stand = null, empfangen = 0;          // letzter Stand und wann er ankam (performance.now)
let letzteMeldung = null;                 // Nummer der letzten gezeigten Meldung; null = Seite gerade geöffnet
const reihen = new Map();                 // Regler -> Zeile im Dokument

/* ---- Zahlen ---- */
const sek = (ms, stellen = 3) => ms == null ? '–' : (Math.floor(ms / 10 ** (3 - stellen)) / 10 ** stellen).toFixed(stellen).replace('.', ',');
const uhrzeit = (ms, stellen = 1) => {
  if (ms == null) return '';
  const m = Math.floor(ms / 60000), s = Math.floor(ms % 60000 / 1000);
  return m + ':' + String(s).padStart(2, '0') + ',' + String(Math.floor(ms % 1000 / 10 ** (3 - stellen))).padStart(stellen, '0');
};
const minuten = ms => { const s = Math.ceil(Math.max(0, ms) / 1000); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
const mehrzahl = (n, eins, viele) => n + ' ' + (n === 1 ? eins : viele);
function schriftfarbe(hex) {              // dunkle oder helle Schrift, je nachdem was besser zu lesen ist
  const k = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4);
  const l = .2126 * k[0] + .7152 * k[1] + .0722 * k[2];
  return (l + .05) / .058 > 1.05 / (l + .05) ? '#1D1712' : '#FFFFFF';
}
function faerbe(e, farbe) {
  e.style.setProperty('--farbe', farbe);
  e.style.setProperty('--schrift', schriftfarbe(farbe));
}

/* ---- Befehle an den Mac ---- */
async function sende(befehl, mehr = {}) {
  try {
    const a = await fetch('/api/befehl', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ befehl, ...mehr }) });
    if (a.ok) return null;
    return (await a.json()).fehler || 'Das hat nicht geklappt';
  } catch {
    return 'Der Mac ist nicht erreichbar';
  }
}
async function tue(befehl, mehr) {
  const fehler = await sende(befehl, mehr);
  if (fehler) zeigeMeldung('fehler', fehler);
}

/* ---- Meldungen, Ansage, Töne ---- */
function zeigeMeldung(art, text) {
  const p = el('p', '', text);
  p.dataset.art = art;
  $('meldungen').style.bottom = innerHeight - document.querySelector('main').getBoundingClientRect().bottom + 12 + 'px';   // über dem Pult
  $('meldungen').append(p);
  while ($('meldungen').children.length > 3) $('meldungen').firstChild.remove();
  setTimeout(() => p.remove(), art === 'warnung' || art === 'fehler' ? 6000 : 3500);
}

/* ---- Ton: gilt nur für dieses Gerät, die Klänge stehen in ton.js ---- */
const ton = { an: false, laut: 70, aus: GERAEUSCHE.filter(g => g.aus).map(g => g.id) };
try { Object.assign(ton, JSON.parse(localStorage.getItem('cockpit-ton'))); } catch { /* nichts oder Unlesbares gespeichert */ }
let audio = null, regler = null, spracheFrei = false;
const hoerbar = id => ton.an && tonTab && !ton.aus.includes(id);

/* Sind mehrere Cockpit-Tabs offen, macht je Browser nur der zuletzt benutzte Ton. Sonst liest jeder Tab jede Ansage vor. */
const speicher = (k, wert) => { try { return wert === undefined ? sessionStorage.getItem(k) : sessionStorage.setItem(k, wert); } catch { return null; } };
let tonTab = true;
const ich = { id: Math.random().toString(36).slice(2), zeit: +speicher('cockpit-benutzt') || Date.now() };    // bleibt beim Neuladen erhalten
const andereTabs = new Map(), tabFunk = window.BroadcastChannel ? new BroadcastChannel('cockpit-tabs') : null;
function pruefeTab() {
  const vorher = tonTab;
  tonTab = tonHat(ich, andereTabs);
  if (vorher !== tonTab) zeigeTon();
  if (document.hidden && !tonTab) ruhe(); else if (!quelle) verbinde();
}
function benutzt() {
  ich.zeit = Date.now();
  speicher('cockpit-benutzt', ich.zeit);
  if (tabFunk) tabFunk.postMessage(ich);
  pruefeTab();
}
if (tabFunk) tabFunk.onmessage = e => {
  const { id, zeit, weg } = e.data, neu = !weg && !andereTabs.has(id);
  if (weg) andereTabs.delete(id); else andereTabs.set(id, zeit);
  if (neu) tabFunk.postMessage(ich);                          // der Neue kennt uns noch nicht
  pruefeTab();
};

function merkeTon() {
  try { localStorage.setItem('cockpit-ton', JSON.stringify(ton)); } catch { /* privates Fenster: gilt bis zum Schließen */ }
  if (regler) regler.gain.value = (ton.laut / 100) ** 2 * 1.6;
  zeigeTon();
}
function zeigeTon() {
  const laeuft = audio && audio.state === 'running';
  $('k-ton').textContent = !ton.an ? 'Ton aus' : !tonTab ? 'Ton: anderer Tab' : laeuft ? 'Ton an' : 'Ton: tippen';
  $('k-ton').classList.toggle('an', ton.an && tonTab);
}
function weckeTon() {                                         // Browser erlauben Ton erst nach einem Tippen
  if (!audio) {
    if (navigator.audioSession) navigator.audioSession.type = 'playback';    // iPhone, iPad: auch bei Stummschalter
    audio = new (window.AudioContext || window.webkitAudioContext)();
    audio.onstatechange = zeigeTon;
    regler = audio.createGain();
    const bremse = audio.createDynamicsCompressor();          // fängt Spitzen ab, wenn mehrere Autos zugleich kommen
    regler.connect(bremse).connect(audio.destination);
    merkeTon();
  }
  if (audio.state !== 'running') audio.resume();
}
for (const art of ['pointerup', 'touchend', 'keydown']) document.addEventListener(art, () => {
  if (Date.now() - ich.zeit > 1000 || !tonTab) benutzt();
  if (!ton.an) return;
  weckeTon();
  if (spracheFrei || !window.speechSynthesis) return;         // iPhone, iPad: Sprache einmal beim Tippen freischalten
  const s = new SpeechSynthesisUtterance(' ');
  s.volume = 0;
  speechSynthesis.speak(s);
  spracheFrei = true;
}, true);

function sprich(text) {
  if (!window.speechSynthesis) return;
  if (speechSynthesis.pending) speechSynthesis.cancel();      // lieber aktuell als vollständig
  const s = new SpeechSynthesisUtterance(text);
  s.lang = 'de-DE';
  s.rate = 1.1;
  s.volume = Math.min(1, ton.laut / 70);
  speechSynthesis.speak(s);
}
const klinge = (art, nr, ab = 0) => KLANG[art](audio, regler, audio.currentTime + .02 + ab, nr);
function spiele(liste) {                                      // Rückgabe: Sekunden, die die Ansage warten soll
  const schalter = art => GERAEUSCHE.find(g => g.bei.includes(art)).id;
  liste = liste.filter(e => hoerbar(schalter(e.art)));
  if (!liste.length || !audio || audio.state !== 'running') return 0;
  const autos = liste.filter(e => e.art === 'ueberfahrt').slice(0, 3);
  autos.forEach((e, i) => klinge(e.art, e.nr, i * .12));
  let ab = autos.length ? .15 : 0;
  for (const art of RANG.filter(a => liste.some(e => e.art === a)).slice(0, 2)) ab += klinge(art, 0, ab);
  return ab;
}
function probe(id) {
  weckeTon();
  audio.resume().then(() => {
    if (id === 'ansage') return sprich('Bestzeit, ' + (stand ? stand.einstellungen.fahrer[1].name : 'Fahrer 1') + ', 4,82');
    if (id === 'ueberfahrt') return klinge(id, 1 + Math.floor(Math.random() * 6));
    if (id === 'ampel') { [0, .5, 1].forEach(ab => klinge('licht', 0, ab)); return klinge('los', 0, 1.6); }
    GERAEUSCHE.find(g => g.id === id).bei.forEach((art, i) => klinge(art, 0, i * .8));
  });
}

/* ---- Ampel ---- */
function zeichneAmpel(a) {
  for (const box of [$('ampel'), $('ampel-gross')]) {
    [...box.children].forEach((l, i) => l.classList.toggle('an', i < lichter(a)));
    box.classList.toggle('blinkt', a >= 8);
  }
  $('ampel').setAttribute('aria-label', 'Startampel: ' + mehrzahl(lichter(a), 'Licht', 'Lichter') + ' an');
}

/* ---- Rennstand ---- */
const AUTO = '<svg viewBox="0 0 66 30" aria-hidden="true"><path fill="#0b0908" d="M8 1h11v28H8zM45 1h11v28H45z"/><path fill="currentColor" stroke="#0b0908" stroke-width="1.500" d="M3 5h42q14 1 19 6v8q-5 5-19 6H3z"/><path fill="#0b0908" d="M20 8h6v14h-6zM35 7q6 8 0 16l-4-2V9z"/><path fill="#F3E9D2" d="M1 3h4v24H1z"/></svg>';
function neueZeile(nr) {
  const z = el('li', 'zeile'), band = el('div', 'band');
  const wert = (k, t) => { const w = el('span', 'wert ' + k), b = el('b', '', '–'); w.append(b, el('small', '', t)); band.append(w); return b; };
  const t = { z, platz: el('span', 'platz'), nummer: el('span', 'nummer', nr), name: el('b'), info: el('small') };
  const f = el('div', 'fahrer');
  t.regler = el('div', 'regler');                             // was der Regler gerade tut; füllt karte.js, solange die Karte offen ist
  t.regler.hidden = true;
  t.tut = el('strong');
  t.wer = el('span', 'wer');
  t.gas = el('span', 'gas');
  t.gas.append(el('i'));
  t.tempo = el('em');
  t.regler.append(t.tut, t.wer, t.gas, t.tempo);
  f.append(t.name, t.info, t.regler);
  band.append(t.platz, t.nummer, f);
  t.runden = wert('runden', 'Runden');
  t.letzte = wert('letzte', 'letzte Runde');
  t.beste = wert('beste', 'beste');
  t.abstand = wert('abstand', 'Abstand');
  t.tank = el('span', 'tank');
  t.tank.title = 'Tank';
  t.tank.append(el('i'));
  band.append(t.tank);
  const spur = el('div', 'spur');
  spur.innerHTML = AUTO;
  t.auto = spur.firstChild;
  t.spur = spur;
  t.ruf = el('p', 'ruf');                                     // Warnung über der Fahrspur: was jetzt zu tun ist
  t.ruf.hidden = true;
  spur.append(t.ruf);
  z.append(band, spur);
  t.rundenzahl = null;
  return t;
}
function info(f, live) {
  const l = [];
  if (f.nr === 8) l.push('außer Wertung');
  if (f.typ === 'ki' && !live) l.push('KI');                  // sonst steht es am Gasbalken
  if (f.vor) l.push('noch keine Runde');
  if (f.fertig) l.push('im Ziel');
  if (f.in_box) l.push('in der Box');
  else if (f.boxen) l.push(mehrzahl(f.boxen, 'Boxenstopp', 'Boxenstopps'));
  if (f.zu_schnell) l.push(mehrzahl(f.zu_schnell, 'Überfahrt', 'Überfahrten') + ' zu schnell, nicht gezählt');
  return l.join(' · ');
}
function zeichneZeilen(s) {
  const ol = $('zeilen'), vorher = new Map([...reihen].map(([nr, t]) => [nr, t.z.offsetTop]));
  const liste = [...s.zeilen, ...(typeof vorkarten === 'function' ? vorkarten(s) : [])];
  ol.style.setProperty('--n', Math.max(1, liste.length));
  const tankDa = s.zeilen.some(f => f.tank != null);
  const da = new Set(liste.map(f => f.nr));
  for (const [nr, t] of reihen) if (!da.has(nr)) { t.z.remove(); reihen.delete(nr); }
  liste.forEach((f, i) => {
    let t = reihen.get(f.nr);
    if (!t) reihen.set(f.nr, t = neueZeile(f.nr));
    if (ol.children[i] !== t.z) ol.insertBefore(t.z, ol.children[i] || null);
    faerbe(t.z, f.farbe);
    t.platz.textContent = f.platz ?? '';
    t.name.textContent = f.name;
    t.info.replaceChildren(...(f.effekte || []).map(w => el('span', w.gut ? 'effekt gut' : 'effekt', (w.gut ? '▲ ' : '▼ ') + w.name)), info(f, !t.regler.hidden));
    t.z.classList.toggle('vor', !!f.vor);
    t.runden.textContent = f.runden;
    t.letzte.textContent = sek(f.letzte_ms);
    t.beste.textContent = sek(f.beste_ms);
    t.abstand.textContent = f.abstand_runden ? '+' + mehrzahl(f.abstand_runden, 'Rd.', 'Rd.') : f.abstand_ms == null ? (f.platz === 1 && f.runden ? 'vorn' : '–') : '+' + sek(f.abstand_ms, 2);
    t.z.classList.toggle('ist-bestzeit', f.ist_bestzeit);
    t.z.classList.toggle('fertig', f.fertig);
    t.tank.hidden = !tankDa;                                  // Platz freihalten, damit die Spalten fluchten
    t.tank.style.visibility = f.tank == null ? 'hidden' : '';
    if (f.tank != null) {
      t.tank.firstChild.style.setProperty('--f', f.tank / 15);
      t.tank.classList.toggle('leer', f.tank <= 2);
    }
    const gefahren = f.gefahren ?? f.runden;
    if (t.rundenzahl !== null && gefahren > t.rundenzahl) {
      t.z.classList.remove('runde-neu');
      void t.z.offsetWidth;                                   // Animation neu starten
      t.z.classList.add('runde-neu');
    }
    t.rundenzahl = f.vor ? null : gefahren;
    t.daten = f;
  });
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) for (const [nr, t] of reihen) {   // Platztausch zeigen
    const d = vorher.has(nr) ? vorher.get(nr) - t.z.offsetTop : 0;
    if (d) t.z.animate([{ transform: `translateY(${d}px)` }, { transform: 'none' }], { duration: 450, easing: 'cubic-bezier(.2,.8,.2,1)' });
  }
}

/* ---- Alles andere ---- */
function zeichneVerbindung(s) {
  const v = $('verbindung');
  v.dataset.art = s ? s.verbindung : 'weg';
  v.lastChild.textContent = !s ? 'Der Mac antwortet nicht' : s.demo ? 'Demo ohne Bahn' : {
    verbunden: 'Bahn verbunden', sucht: 'Suche die Control Unit …', getrennt: 'Bahn getrennt, verbinde neu …' }[s.verbindung];
}
function zeichneLeer(s) {
  $('leer').hidden = reihen.size > 0;
  const ok = s.verbindung === 'verbunden';
  $('leer-titel').textContent = ok ? 'Bahn frei!' : 'Wo ist die Bahn?';
  $('leer-text').textContent = !ok
    ? 'Ist die Bahn eingeschaltet und aus dem Standby aufgewacht?\nIst OpenLap oder die Carrera-App auf allen Geräten geschlossen?'
    : s.modus === 'qualifying' ? 'Fahr los. Die Uhr startet mit der ersten Überfahrt.'
    : s.phase === 'laeuft' ? 'Gleich kommt das erste Auto über die Linie.' : 'Fahr los. Jedes Auto erscheint hier nach der ersten Überfahrt.';
}
function zeichneStart(s) {
  $('startwand').hidden = s.phase !== 'ampel';
  if (s.phase !== 'ampel') return;
  const a = s.ampel;
  $('start-ueber').textContent = (s.modus === 'arcade' ? 'Arcade-Rennen über ' : 'Rennen über ') + mehrzahl(s.ziel_runden, 'Runde', 'Runden');
  $('start-plaetze').textContent = s.startplaetze.length ? 'Startplätze: ' + s.startplaetze.map((n, i) => `${i + 1}. ${n}`).join(' · ') : '';
  $('start-plaetze').hidden = !s.startplaetze.length;
  const [titel, text] = s.verbindung !== 'verbunden' ? ['Bahn getrennt', 'Ich verbinde neu. Danach geht es hier weiter.']
    : a >= 8 ? ['Fehlstart!', 'Alle zurück vor die Linie.']
    : a > 1 ? ['Achtung …', 'Das Rennen beginnt, wenn die Lichter ausgehen.']
    : a <= 1 && s.regler && s.regler.aufstellung && !s.regler.aufstellung.fertig ? ['Aufstellung', 'Die KI-Autos fahren an die Startlinie. Stell dein Auto dazu.' + (s.tasten ? '' : ' Drück erst danach START an der Control Unit.')]
    : s.tasten ? ['Autos vor die Linie', 'Die Ampel startet von selbst.']
    : a === 1 ? ['Alle bereit?', 'Drück noch einmal START an der Control Unit. Dann läuft die Ampel.']
    : ['Autos vor die Linie', 'Drück START an der Control Unit. Dann gehen die Lichter an und die Autos bleiben stehen.'];
  $('start-titel').textContent = titel;
  $('start-text').textContent = text;
  $('k-ohne-ampel').hidden = a !== 0 || s.tasten || s.verbindung !== 'verbunden';
}
function tabelle(ziel, liste) {
  ziel.replaceChildren(...liste.map(e => {
    const tr = el('tr'), name = el('td');
    faerbe(tr, e.farbe);
    name.append(el('span', 'punkt'), e.name);
    tr.append(el('td', '', e.im_ziel || e.runden ? e.platz : '–'), name, el('td', '', e.runden), el('td', '', uhrzeit(e.gesamt_ms, 3)), el('td', '', sek(e.beste_ms)));
    return tr;
  }));
}
function zeichneZiel(s) {
  const e = s.phase === 'ziel' && s.ergebnis;
  $('zielwand').hidden = !e;
  if (!e) return;
  const erster = e[0], z = $('zielwand'), quali = s.modus === 'qualifying';
  $('ziel-wort').textContent = !erster ? 'Kein Ergebnis' : quali ? 'Pole-Position' : s.sieger ? 'Sieger' : 'Vorzeitig beendet, vorn:';
  $('ziel-nummer').hidden = $('ziel-zeile').hidden = !erster;
  faerbe(z, erster ? erster.farbe : '#E9E4D8');
  $('ziel-nummer').textContent = erster ? erster.nr : '';
  $('ziel-name').textContent = erster ? erster.name : 'Kein Auto ist gefahren';
  $('k-revanche').textContent = quali ? 'Rennen starten' : 'Revanche';
  $('k-ziel-arcade').hidden = !quali;
  z.classList.toggle('quali', quali);
  if (erster && quali) $('ziel-zeile').textContent = erster.beste_ms ? 'beste Runde ' + sek(erster.beste_ms) + ' s' : 'ohne gezeitete Runde';
  else if (erster) $('ziel-zeile').textContent = mehrzahl(erster.runden, 'Runde', 'Runden') + ' in ' + uhrzeit(erster.gesamt_ms, 3) + (erster.beste_ms ? ' · beste Runde ' + sek(erster.beste_ms) + ' s' : '');
  tabelle($('ziel-tabelle'), e);
}
function zeichneGhost(s) {
  const g = s.ghost;
  if (!g) return;                                             // Server ist noch der alte
  const da = s.zeilen.some(f => f.nr === 7);
  $('ghosttempo').textContent = g.stufe ?? '?';
  $('k-tempotest').textContent = g.testet ? 'Test abbrechen' : 'Tempotest';
  $('ghosttext').textContent = g.testet ? `Test ${g.schritt + 1} von ${g.schritte}: messe Tempo ${g.stufe} …`
    : g.wirkt === true ? 'Das Ghostcar reagiert auf das Tempo.'
    : g.wirkt === false ? 'Das Ghostcar fährt auf jeder Stufe gleich schnell. Das Tempo lässt sich so nicht regeln.'
    : !da ? 'Das Ghostcar ist noch nicht über die Linie gefahren.'
    : g.stufe === null ? 'Fährt so schnell wie programmiert. Der Tempotest misst fünf Stufen, das dauert etwa zwei Minuten.' : '';
  $('ghostmessung').replaceChildren(...g.messung.map(m => {
    const li = el('li', '', m.ms == null ? 'steht' : sek(m.ms, 2) + ' s');
    li.prepend(el('small', '', 'Tempo ' + m.stufe));
    return li;
  }));
}
const MODUS = { training: 'Training', qualifying: 'Qualifying', rennen: 'Rennen', arcade: 'Arcade' };
let bandZeit = 0;
function zeichneBand(s) {                                     // Arcade: letztes Ereignis; nach 8 s wieder frei
  const da = s.modus === 'arcade' && (s.phase === 'laeuft' || s.phase === 'pause');
  $('band').hidden = !da;
  if (!da) { bandZeit = 0; $('band').dataset.art = ''; }
  else if (!$('band').dataset.art || performance.now() - bandZeit > 8000) {
    $('band').dataset.art = 'frei';
    $('band-nummer').hidden = true;
    $('band-titel').textContent = 'Freie Fahrt';
    $('band-text').textContent = s.runde >= s.ziel_runden ? 'In der letzten Runde passiert nichts mehr.' : 'Noch. Wer vorn liegt, lebt gefährlich.';
    $('band-art').textContent = '';
  }
}
function zeigeKarte(k) {
  bandZeit = performance.now();
  const b = $('band');
  b.dataset.art = k.gut ? 'bonus' : 'panne';
  b.style.setProperty('--farbe', k.farbe);
  $('band-nummer').hidden = false;
  $('band-nummer').textContent = k.nr;
  $('band-titel').textContent = k.titel;
  $('band-text').textContent = k.fahrer + ': ' + k.text;
  $('band-art').textContent = k.gut ? 'Bonus' : 'Panne';
  b.classList.remove('neu');
  void b.offsetWidth;                                         // Animation neu starten
  b.classList.add('neu');
}
function zeichnePult(s) {
  const m = s.phase === 'training' ? s.einstellungen.modus : s.modus, quali = m === 'qualifying';
  document.body.dataset.modus = m;
  for (const k of $('modi').children) k.setAttribute('aria-pressed', k.dataset.modus === m);
  $('rundenzahl').textContent = quali ? s.einstellungen.quali_min : s.einstellungen.runden;
  $('rundenzahl').dataset.einheit = quali ? 'Minuten' : 'Runden';
  if ($('k-rennen').dataset.modus !== m) {
    $('k-rennen').dataset.modus = m;
    $('k-rennen').replaceChildren(el('span', 'lang', MODUS[m] + ' starten'), el('span', 'kurz', 'Start'));
  }
  if (!sicher) $('k-beenden').textContent = beendenText(s);
}
const beendenText = s => (s.modus === 'qualifying' ? 'Qualifying' : 'Rennen') + ' beenden';
// Fassung der Seite neuer als das laufende Programm auf dem Mac: mit Vorgaben weiterarbeiten
const VORGABE = { modus: 'rennen', quali_min: 3, arcade: { haeufigkeit: 'normal', tempo: 15, aus: [] } };
function empfange(s) {
  if (!s.modus) s = { ...s, modus: s.phase === 'training' ? 'training' : 'rennen', startplaetze: [], einstellungen: { ...VORGABE, ...s.einstellungen } };
  const alt = stand, frisch = performance.now() - empfangen < 8000;     // der Mac meldet sich alle 5 s
  if (alt && alt.seite !== s.seite) { location.reload(); return; }     // neue Fassung der Seite auf dem Mac
  stand = s;
  empfangen = performance.now();
  document.body.dataset.phase = s.phase;
  zeichnePult(s);
  $('lage').textContent = s.phase === 'training' ? (s.ampel ? 'Gestoppt' : 'Training') : s.phase === 'pause' ? 'Pause' : s.phase === 'ziel' ? 'Ziel'
    : s.modus === 'qualifying' ? (s.zeit_um ? 'Zeit um' : minuten(s.rest_ms))
    : s.phase === 'ampel' ? mehrzahl(s.ziel_runden, 'Runde', 'Runden') : s.sieger ? 'Zieleinlauf' : 'Runde ' + s.runde + '/' + s.ziel_runden;
  $('k-rennen').disabled = s.verbindung !== 'verbunden';
  zeichneVerbindung(s);
  zeichneAmpel(s.ampel);
  zeichneZeilen(s);
  zeichneLeer(s);
  zeichneStart(s);
  zeichneZiel(s);
  zeichneGhost(s);
  zeichneBand(s);
  if (typeof karteStand === 'function') karteStand(s);
  if ($('d-arcade').open) zeichneArcadeKopf();
  if ($('d-regler').open) zeichneRegler();
  if (alt && alt.phase === 'ampel' && s.phase === 'laeuft') {
    $('los').classList.remove('an');
    void $('los').offsetWidth;
    $('los').classList.add('an');
  }
  const warten = frisch ? spiele(ereignisse(alt, s)) : 0;               // nach dem Ruhezustand nichts nachholen
  for (const m of s.meldungen) {
    if (letzteMeldung === null || m.id <= letzteMeldung) continue;
    if (m.karte) zeigeKarte(m.karte);
    else if (m.art !== 'start') zeigeMeldung(m.art, m.text);
    if (m.sprich && hoerbar('ansage')) setTimeout(() => hoerbar('ansage') && sprich(m.sprich), warten * 1000);
  }
  // Nach einem Neustart des Servers beginnt die Zählung von vorn, deshalb immer den letzten Wert nehmen
  letzteMeldung = s.meldungen.length ? s.meldungen[s.meldungen.length - 1].id : 0;
}

function bild() {                                             // laufende Uhr und fahrende Autos
  if (stand) {
    const d = performance.now() - empfangen;
    if (stand.modus === 'qualifying' && stand.phase === 'laeuft') {
      $('rennzeit').textContent = stand.zeit_um ? 'letzte Runde zu Ende fahren' : stand.uhr_laeuft ? 'Qualifying' : 'startet mit der ersten Überfahrt';
      if (!stand.zeit_um) $('lage').textContent = minuten(stand.rest_ms - (stand.uhr_laeuft ? d : 0));
    } else $('rennzeit').textContent = stand.rennzeit_ms == null ? (stand.phase === 'training' && stand.ampel ? 'weiter mit START an der Control Unit' : '') : uhrzeit(stand.rennzeit_ms + (stand.uhr_laeuft ? d : 0));
    const faehrt = stand.phase === 'training' ? !stand.ampel : stand.phase === 'laeuft';
    for (const t of reihen.values()) {
      const f = t.daten, dauer = f.beste_ms || 6000;
      const anteil = f.laeuft_ms == null ? 1 : Math.min(1, (f.laeuft_ms + (faehrt ? d : 0)) / dauer);
      // nach der eigenen Bestzeit geschätzt; ist die Zeit um, wartet das Auto kurz vor der Linie auf die echte Überfahrt
      t.auto.style.transform = `translate(${anteil * (t.spur.clientWidth - t.auto.clientWidth - 18)}px, -50%)`;
    }
  }
  requestAnimationFrame(bild);
}

/* ---- Bedienung ---- */
$('k-training').onclick = () => tue('training');
$('k-zum-training').onclick = $('k-abbrechen').onclick = () => tue('training');
$('k-rennen').onclick = () => stand && tue('rennen', { modus: stand.einstellungen.modus });
$('k-revanche').onclick = () => stand && tue('rennen', { modus: stand.modus === 'arcade' ? 'arcade' : 'rennen' });
$('k-ziel-arcade').onclick = () => tue('rennen', { modus: 'arcade' });
$('modi').onclick = e => { const k = e.target.closest('button'); if (k) tue('einstellungen', { werte: { modus: k.dataset.modus } }); };
$('k-ohne-ampel').onclick = () => tue('ohne_ampel');
function rundenAendern(d) {
  if (!stand) return;
  if (stand.einstellungen.modus === 'qualifying') {
    tue('einstellungen', { werte: { quali_min: Math.min(60, Math.max(1, stand.einstellungen.quali_min + d)) } });
    return;
  }
  const n = stand.einstellungen.runden, schritt = d > 0 ? (n >= 10 ? 5 : 1) : (n > 10 ? 5 : 1);
  tue('einstellungen', { werte: { runden: Math.min(250, Math.max(1, n + d * schritt)) } });
}
$('k-weniger').onclick = () => rundenAendern(-1);
$('k-mehr').onclick = () => rundenAendern(1);
$('k-ghost').onclick = () => {
  const auf = $('ghostpult').hidden;
  $('ghostpult').hidden = !auf;
  $('k-ghost').setAttribute('aria-pressed', auf);
};
// Ohne bekannte Stufe in der Mitte anfangen, damit das Auto nicht plötzlich aus der Kurve fliegt
const ghostTempo = d => stand && tue('ghost_tempo', { stufe: stand.ghost.stufe === null ? 10 : Math.min(15, Math.max(1, stand.ghost.stufe + d)) });
$('k-langsamer').onclick = () => ghostTempo(-1);
$('k-schneller').onclick = () => ghostTempo(1);
$('k-tempotest').onclick = () => stand && tue(stand.ghost.testet ? 'ghost_stopp' : 'ghost_test');
let sicher = 0;
$('k-beenden').onclick = () => {                              // zweimal drücken, damit niemand das Rennen aus Versehen beendet
  if (Date.now() - sicher < 3000) { sicher = 0; $('k-beenden').textContent = beendenText(stand); tue('beenden'); return; }
  sicher = Date.now();
  $('k-beenden').textContent = 'Wirklich beenden?';
  setTimeout(() => { sicher = 0; $('k-beenden').textContent = beendenText(stand); }, 3000);
};
$('k-ton').onclick = () => $('d-ton').showModal();
function schalterZeile(id, name, text, an, beiWechsel) {
  const z = el('div', 'schalterzeile'), l = el('label'), s = el('input', 'schalter');
  s.type = 'checkbox';
  s.checked = an;
  s.dataset.id = id;
  s.onchange = beiWechsel;
  const t = el('span'), b = el('b', '', name);
  t.append(b, el('small', '', text));
  l.append(s, t);
  z.append(l);
  return z;
}
const abgeschaltet = liste => [...$(liste).querySelectorAll('.schalter:not(:checked)')].map(s => s.dataset.id);
$('tonliste').replaceChildren(...GERAEUSCHE.map(g => {
  const z = schalterZeile(g.id, g.name, g.text, !ton.aus.includes(g.id), () => { ton.aus = abgeschaltet('tonliste'); merkeTon(); });
  const k = el('button', 'leise', '▶');
  k.type = 'button';
  k.setAttribute('aria-label', g.name + ' anhören');
  k.onclick = () => probe(g.id);
  z.append(k);
  return z;
}));
$('ton-an').checked = ton.an;
$('ton-an').onchange = () => {
  ton.an = $('ton-an').checked;
  merkeTon();
  if (ton.an) probe('eigene');
  else if (window.speechSynthesis) speechSynthesis.cancel();
};
$('ton-laut').value = ton.laut;
$('ton-laut').oninput = () => { ton.laut = $('ton-laut').valueAsNumber; merkeTon(); };
$('ton-laut').onchange = () => probe('eigene');
if (ton.an) weckeTon();                                       // klappt nach einem Neuladen oft ohne Tippen
zeigeTon();

/* ---- Arcade-Ereignisse: gelten für alle Geräte, der Mac merkt sie sich ---- */
const BRAUCHT = { tempo: 'Tempo', tank: 'Tank', box: 'Box' };
let ereignisListe = null;
const stelleArcade = werte => sende('einstellungen', { werte: { arcade: werte } }).then(f => { $('arcadetext').textContent = f || ''; });
function zeichneArcadeKopf() {
  const a = stand.einstellungen.arcade;
  for (const k of $('haeufigkeit').children) k.setAttribute('aria-pressed', k.dataset.wert === a.haeufigkeit);
  $('normaltempo').textContent = a.tempo;
}
$('k-arcade').onclick = async () => {
  if (!stand) return;
  try {
    ereignisListe = ereignisListe || await (await fetch('/api/arcade')).json();
    if (!Array.isArray(ereignisListe)) throw 0;
  } catch {
    ereignisListe = null;
    zeigeMeldung('fehler', 'Bitte das Cockpit auf dem Mac neu starten');
    return;
  }
  const aus = stand.einstellungen.arcade.aus;
  [true, false].forEach((gut, i) => $('ereignisliste').children[i].lastElementChild.replaceChildren(...ereignisListe.filter(e => e.gut === gut).map(e => {
    const z = schalterZeile(e.id, e.name, e.text, !aus.includes(e.id), () => stelleArcade({ aus: abgeschaltet('ereignisliste') }));
    if (e.braucht) z.querySelector('b').append(' ', el('em', 'braucht', BRAUCHT[e.braucht]));
    return z;
  })));
  $('arcadetext').textContent = '';
  zeichneArcadeKopf();
  $('d-arcade').showModal();
};
$('haeufigkeit').onclick = e => { const k = e.target.closest('button'); if (k) stelleArcade({ haeufigkeit: k.dataset.wert }); };
const tempoAendern = d => stand && stelleArcade({ tempo: Math.min(15, Math.max(5, stand.einstellungen.arcade.tempo + d)) });
$('k-tempo-weniger').onclick = () => tempoAendern(-1);
$('k-tempo-mehr').onclick = () => tempoAendern(1);
$('k-tempo-normal').onclick = async () => { $('arcadetext').textContent = await sende('tempo_normal') || 'Gestellt. Autos, die nicht auf der Bahn stehen, bekommen davon nichts mit.'; };
$('k-tempo-test').onclick = async () => { $('arcadetext').textContent = await sende('tempo_test') || 'Das Auto, das zuletzt über die Linie fuhr, müsste jetzt 8 Sekunden lang deutlich langsamer sein.'; };
document.querySelectorAll('[data-zu]').forEach(k => { k.onclick = () => k.closest('dialog').close(); });

$('k-fahrer').onclick = () => {
  if (!stand) return;
  $('fahrerliste').replaceChildren(...[1, 2, 3, 4, 5, 6].map(nr => {
    const f = stand.einstellungen.fahrer[nr], z = el('div', 'fahrerzeile'), name = el('input'), farbe = el('input'), typ = el('select');
    z.dataset.nr = nr;
    name.value = f.name; name.maxLength = 18; name.name = 'name'; name.setAttribute('aria-label', 'Name an Regler ' + nr);
    farbe.type = 'color'; farbe.value = f.farbe; farbe.name = 'farbe'; farbe.setAttribute('aria-label', 'Farbe an Regler ' + nr);
    typ.name = 'typ'; typ.setAttribute('aria-label', 'Wer fährt an Regler ' + nr);
    typ.append(new Option('Mensch', 'mensch'), new Option('KI', 'ki'));
    typ.value = f.typ;
    z.append(el('b', '', nr), name, farbe, typ);
    return z;
  }));
  $('mindest').value = stand.einstellungen.mindest_s;
  $('fahrerfehler').textContent = '';
  $('d-fahrer').showModal();
};
$('fahrerform').onsubmit = async e => {
  e.preventDefault();
  const fahrer = {};
  for (const z of $('fahrerliste').children) {
    const wert = n => z.querySelector(`[name=${n}]`).value;
    fahrer[z.dataset.nr] = { name: wert('name'), farbe: wert('farbe'), typ: wert('typ') };
  }
  const fehler = await sende('einstellungen', { werte: { fahrer, mindest_s: $('mindest').valueAsNumber || 0 } });
  if (fehler) $('fahrerfehler').textContent = fehler;
  else $('d-fahrer').close();
};
/* ---- Virtuelle Regler: Handy und KI. Gewählt und programmiert wird auf der eigenen Seite /regler ---- */
const FUNK = {
  keiner: 'Dieses Cockpit läuft ohne Funk, Handy und KI können nicht fahren.', aus: '', sucht: 'Ich rufe den Funk-Pi …', bereit: '',
  stumm: 'Der Funk-Pi hört die Bahn nicht. Ist sie eingeschaltet?', fehler: 'Der Funk-Pi ist nicht erreichbar. Hat er Strom?',
};
const KIZUSTAND = { faehrt: 'KI fährt', halt: 'KI angehalten', steht: 'KI hängt fest, Auto zurückstellen' };
const stelleRegler = (befehl, mehr) => sende(befehl, mehr).then(f => { $('reglerfehler').textContent = f || ''; });
function zeichneRegler() {
  zeichneAuge();
  const r = stand.regler, belegt = r.plaetze.filter(p => p.art || p.echt);
  $('reglerfunk').textContent = FUNK[r.funk] || (belegt.length ? '' : 'Noch fährt niemand mit Handy oder KI.');
  $('k-ki-halt').hidden = !r.plaetze.some(p => p.ki && p.ki.zustand === 'faehrt');
  $('k-ki-start').hidden = !(r.plaetze.some(p => p.ki) && stand.auge && stand.auge.plan);
  $('reglerliste').replaceChildren(...belegt.map(p => {
    const li = el('li'), t = el('span', 'wer'), f = stand.einstellungen.fahrer[p.nr];
    faerbe(li, f.farbe);
    t.append(el('b', '', f.name), el('small', '', p.ki ? (p.ki.zustand === 'faehrt' && p.ki.box ? { hin: 'KI will tanken', drin: 'KI tankt', raus: 'KI fährt aus der Box' }[p.ki.box] : p.ki.leer ? 'Tank leer' : KIZUSTAND[p.ki.zustand]) + `, Ziel ${sek(p.ki.ziel_ms, 1)} s` : p.echt ? 'Echter Handregler' : 'Handy'));
    li.append(el('span', 'nummer', p.nr), t);
    if (p.ki) {
      const faehrt = p.ki.zustand === 'faehrt', k = el('button', 'leise', faehrt ? 'Anhalten' : 'Weiter');
      k.onclick = () => stelleRegler(faehrt ? 'regler_halt_platz' : 'regler_weiter', { nr: p.nr });
      li.append(k);
    }
    if (p.art) {
      const k = el('button', 'leise', 'Beenden');
      k.onclick = () => stelleRegler('regler_frei', { nr: p.nr });
      li.append(k);
    }
    return li;
  }));
}
const amMac = ['localhost', '127.0.0.1'].includes(location.hostname);       // nur dort gibt der Server das Kamerabild heraus
function zeichneAuge() {
  const a = stand.auge;
  $('auge').hidden = !a;
  if (!a) return;
  $('auge-text').textContent = {
    aus: amMac ? 'Aus. Mit einem iPhone über der Bahn sieht die KI, wo ihr Auto ist.' : 'Aus. Einschalten geht nur auf dem Mac.',
    sucht: 'Die Kamera geht an …', lernt: 'Sucht die Strecke im Bild. Findet es sie nicht, lass ein Auto allein zwei Runden fahren.',
    sieht: (a.plan ? 'Strecke erkannt. ' : 'Strecke gelernt. ') + (a.autos.length ? 'Sieht Auto ' + a.autos.join(', ') + '.' : 'Wartet auf ein Auto an der Zähllinie.'), fehler: a.text,
  }[a.art];
  $('k-auge').textContent = a.art === 'aus' ? 'Einschalten' : 'Ausschalten';
  $('k-auge').hidden = a.art === 'aus' && !amMac;
  $('auge-bild').hidden = !amMac || !['lernt', 'sieht'].includes(a.art);
}
$('k-auge').onclick = () => stelleRegler('auge', { an: stand.auge.art === 'aus' });
setInterval(() => { if ($('d-regler').open && !$('auge-bild').hidden) $('auge-bild').src = '/api/auge.jpg?' + Date.now(); }, 400);
$('k-ki-halt').onclick = () => stelleRegler('regler_halt');
$('k-ki-start').onclick = () => stelleRegler('regler_aufstellen');
$('k-regler').onclick = async () => {
  if (!stand) return;
  if (!stand.regler) { zeigeMeldung('fehler', 'Bitte das Cockpit auf dem Mac neu starten'); return; }
  $('reglerfehler').textContent = '';
  zeichneRegler();
  $('d-regler').showModal();
  sende('regler_da');                                         // Funk an: zeigt, wo echte Handregler hängen
  try {
    const l = await (await fetch('/api/adressen')).json(), a = l[l.length - 1];     // die Zahlenadresse versteht jedes Handy
    const bild = a && qrBild(a);
    $('regler-qr').replaceChildren(...(bild ? [bild] : []));
    $('regler-adresse').textContent = a ? 'Handy ins selbe WLAN, dann den Code scannen oder ' + a.replace('http://', '') + ' öffnen.' : 'Dieses Cockpit ist nur auf diesem Mac erreichbar. Starte es ohne „--nur-mac“, dann geht es auch vom Handy.';
  } catch { $('regler-adresse').textContent = 'Die Adresse ließ sich nicht laden.'; }
};
$('k-ergebnisse').onclick = async () => {
  const ziel = $('ergebnisliste');
  ziel.replaceChildren(el('p', 'hinweis', 'Lade …'));
  $('d-ergebnisse').showModal();
  try {
    const l = await (await fetch('/api/ergebnisse')).json();
    ziel.replaceChildren(...(l.length ? l.map(r => {
      const a = el('article'), t = el('table'), k = el('tbody');
      const wann = new Date(r.datum).toLocaleString('de-DE', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
      const quali = r.modus === 'qualifying';
      a.append(el('h3', '', wann + ' · ' + (MODUS[r.modus] || 'Rennen') + ', ' + (quali ? r.dauer_s / 60 + ' min' : mehrzahl(r.ziel_runden, 'Runde', 'Runden'))
        + (r.modus === 'arcade' ? ', ' + mehrzahl(r.ereignisse.length, 'Ereignis', 'Ereignisse') : '') + (r.vorzeitig ? ' (vorzeitig beendet)' : '')));
      a.classList.toggle('quali', quali);
      tabelle(k, r.ergebnis);
      t.append(k);
      a.append(t);
      return a;
    }) : [el('p', 'hinweis', 'Noch kein Rennen gefahren.')]));
  } catch {
    ziel.replaceChildren(el('p', 'fehler', 'Die Ergebnisse ließen sich nicht laden.'));
  }
};

/* ---- Verbindung zum Mac: Der Browser verbindet sich von selbst neu ---- */
let letztesZeichen = performance.now(), quelle = null;
function ruhe() {                                             // stiller Tab im Hintergrund: Leitung frei, Browser erlauben nur sechs je Adresse
  if (quelle) quelle.close();
  quelle = null;
}
function verbinde() {
  if (quelle) quelle.close();
  letztesZeichen = performance.now();
  quelle = new EventSource('/ereignisse');
  quelle.onmessage = e => { letztesZeichen = performance.now(); empfange(JSON.parse(e.data)); };
  quelle.onerror = () => zeichneVerbindung(null);
}
setInterval(() => {                                           // nichts gehört (Tablet war im Ruhezustand): neu verbinden
  if (quelle && performance.now() - letztesZeichen > 12000) { zeichneVerbindung(null); verbinde(); }
}, 3000);
verbinde();
document.addEventListener('visibilitychange', () => { if (document.hidden) pruefeTab(); else benutzt(); });
addEventListener('pagehide', () => { if (tabFunk) tabFunk.postMessage({ id: ich.id, weg: true }); });
addEventListener('pageshow', e => { if (e.persisted) benutzt(); });
if (document.hidden || speicher('cockpit-benutzt')) { if (tabFunk) tabFunk.postMessage(ich); } else benutzt();
requestAnimationFrame(bild);
