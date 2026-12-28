/* Regler-Seite. Der Stand kommt wie im Cockpit über /ereignisse; Gas und Weichentaste gehen 25-mal je Sekunde über einen WebSocket
   zum Mac. Lässt der Finger los, geht die Seite in den Hintergrund oder reißt die Leitung, steht das Auto. Das gilt auch beim Steuern
   mit dem Lagesensor: Gas gibt es nur, solange der Daumen aufliegt. */
'use strict';
const $ = id => document.getElementById(id);
const el = (art, klasse, text) => {
  const e = document.createElement(art);
  if (klasse) e.className = klasse;
  if (text !== undefined) e.textContent = text;
  return e;
};
const sek = (ms, stellen = 2) => ms == null ? '–' : (Math.floor(ms / 10 ** (3 - stellen)) / 10 ** stellen).toFixed(stellen).replace('.', ',');
const merke = (art, k, wert) => { try { return wert === undefined ? window[art].getItem(k) : window[art].setItem(k, wert); } catch { return null; } };
function schriftfarbe(hex) {
  const k = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4);
  const l = .2126 * k[0] + .7152 * k[1] + .0722 * k[2];
  return (l + .05) / .058 > 1.05 / (l + .05) ? '#1D1712' : '#FFFFFF';
}
function faerbe(e, farbe) {
  e.style.setProperty('--farbe', farbe);
  e.style.setProperty('--schrift', schriftfarbe(farbe));
}

let kennung = merke('sessionStorage', 'regler-kennung');      // daran erkennt der Mac dieses Handy nach einem Abriss wieder
if (!kennung) {
  kennung = [...crypto.getRandomValues(new Uint8Array(12))].map(b => b.toString(16).padStart(2, '0')).join('');
  merke('sessionStorage', 'regler-kennung', kennung);
}
let stand = null, ansicht = 'wahl', schritt = 0;
let meiner = null;                                            // Platz, den dieses Handy hält (Fahren oder Programmieren)
let offen = null;                                             // Platz im Dialog
let zielMs = +merke('localStorage', 'regler-ki-ziel') || 10000;

/* ---- Befehle ---- */
async function sende(befehl, mehr = {}) {
  try {
    const a = await fetch('/api/befehl', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ befehl, kennung, ...mehr }) });
    return a.ok ? null : (await a.json()).fehler || 'Das hat nicht geklappt';
  } catch {
    return 'Der Mac ist nicht erreichbar';
  }
}

/* ---- Draht: Gas und Weichentaste zum Mac ---- */
const jetzt = { gas: 0, taste: false };
let einzeln = false, unterwegs = false, wartet = false;       // einzeln: jeder Befehl als eigene Anfrage statt über den WebSocket
let ws = null, n = 0, gesendet = new Map(), laufzeiten = [], zuletzt = 0, versuch = 0;
function verbindeDraht() {
  if (meiner === null || ws || einzeln || performance.now() < versuch) return;
  versuch = performance.now() + 700;
  const w = ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/regler-draht');
  gesendet.clear();
  let offenGewesen = false;
  w.onopen = () => { offenGewesen = true; funke(); };
  w.onclose = w.onerror = () => {
    if (ws === w) ws = null;
    if (!offenGewesen && location.protocol === 'https:') einzeln = true;       // Safari lehnt WebSockets mit selbst ausgestelltem Zertifikat ab
  };
  w.onmessage = e => { if (ws === w) quittung(JSON.parse(e.data)); };
}
function quittung(a) {
  const ab = gesendet.get(a.n);
  gesendet.delete(a.n);
  if (ab) laufzeiten = [...laufzeiten.slice(-24), performance.now() - ab];
  if (!a.mein && meiner !== null) verloren();
}
function funke() {
  if (meiner === null) return;
  if (einzeln ? unterwegs : !ws || ws.readyState !== 1 || ws.bufferedAmount > 500) { wartet = true; return; }    // staut es sich, gilt nur der neueste Befehl
  wartet = false;
  zuletzt = performance.now();
  gesendet.set(++n, zuletzt);
  const b = JSON.stringify({ k: kennung, nr: meiner, gas: Math.round(jetzt.gas * 1000) / 1000, taste: jetzt.taste, n });
  if (einzeln) funkeEinzeln(b); else ws.send(b);
}
async function funkeEinzeln(b) {
  unterwegs = true;
  const nr = meiner, ab = new AbortController(), wecker = setTimeout(() => ab.abort(), 1000);
  try {
    const a = await fetch('/regler-draht', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: b, keepalive: true, signal: ab.signal });
    if (a.ok && nr === meiner) quittung(await a.json());
  } catch { /* WLAN weg: der Mac nimmt nach 0,25 s selbst das Gas weg */ }
  clearTimeout(wecker);
  unterwegs = false;
  if (wartet) funke();
}
setInterval(() => {
  if (meiner === null || document.hidden) return;
  verbindeDraht();
  if (performance.now() - zuletzt > 35) funke();
}, 20);
function stelle(gas, taste) {
  if (gas === jetzt.gas && taste === jetzt.taste) return;
  const wichtig = taste !== jetzt.taste || gas === 0;
  jetzt.gas = gas;
  jetzt.taste = taste;
  if (wichtig || performance.now() - zuletzt > 12) funke();
  $('gas').style.setProperty('--gas', gas);
  $('gas').setAttribute('aria-valuenow', Math.round(gas * 100));
  $('prozent').textContent = Math.round(gas * 100);
  $('weiche').classList.toggle('an', taste);
}
async function nimm(nr) {
  const fehler = await sende('regler_nimm', { nr });
  if (fehler) return fehler;
  stelle(0, false);
  meiner = nr;
  verbindeDraht();
  return null;
}
function gibFrei() {
  if (meiner === null) return;
  const nr = meiner;
  loslassen();
  meiner = null;
  if (ws) ws.close();
  ws = null;
  return sende('regler_frei', { nr });
}
function verloren() {                                         // Der Platz gehört jemand anderem oder war zu lange still
  meiner = null;
  loslassen();
  if (ws) ws.close();
  ws = null;
  zeige('wahl');
  hinweis('Dein Platz ist weg. Ein echter Handregler hat ihn übernommen, oder das Handy war zu lange still.');
}

/* ---- Finger ---- */
function halten(knopf, an, aus) {                             // mehrere Finger gleichzeitig: jeder Knopf merkt sich seinen
  let finger = null;
  const los = e => { if (e.pointerId === finger) { finger = null; aus(); } };
  knopf.addEventListener('pointerdown', e => {
    if (finger !== null || e.button) return;
    e.preventDefault();
    finger = e.pointerId;
    knopf.setPointerCapture(finger);
    an(e);
  });
  knopf.addEventListener('pointermove', e => { if (e.pointerId === finger) an(e); });
  for (const art of ['pointerup', 'pointercancel', 'lostpointercapture']) knopf.addEventListener(art, los);
  loslasser.push(() => { finger = null; aus(); });
}
const loslasser = [];

/* ---- Lagesensor ---- */
let neigen = false, sensor = null;                            // sensor: letzte Lage {vor, seite} in Grad
let nullpunkt = null;                                         // Lage beim Auflegen des Daumens, dort ist Gas 0
let tippt = false, kippt = false;                             // Weiche per Finger, per Neigen
const VOLL = 30, RUHIG = 3, KIPP_AN = 20, KIPP_AUS = 13;      // Grad
function lageAus(e, drehung) {                                // unabhängig davon, wie herum das Handy gehalten wird
  const g = Math.PI / 180, b = e.beta * g, c = e.gamma * g, w = drehung * g;
  const x = -Math.cos(b) * Math.sin(c), y = Math.sin(b), z = Math.cos(b) * Math.cos(c);     // „oben“ aus Sicht des Handys
  const rechts = x * Math.cos(w) - y * Math.sin(w), hoch = x * Math.sin(w) + y * Math.cos(w);
  return { vor: Math.atan2(hoch, z) / g, seite: Math.asin(Math.max(-1, Math.min(1, rechts))) / g };
}
function neige() {
  if (!nullpunkt || !sensor) return;
  let vor = nullpunkt.vor - sensor.vor;
  vor = (vor + 540) % 360 - 180;
  const seite = Math.abs(sensor.seite - nullpunkt.seite);
  kippt = seite > (kippt ? KIPP_AUS : KIPP_AN);
  stelle(Math.min(1, Math.max(0, (vor - RUHIG) / (VOLL - RUHIG))), tippt || kippt);
}
addEventListener('deviceorientation', e => {
  if (e.beta === null || e.gamma === null) return;
  sensor = lageAus(e, window.orientation ?? screen.orientation?.angle ?? 0);
  if (neigen) neige();
});
function setzeNeigen(an) {
  loslassen();
  neigen = an;
  $('fahren').classList.toggle('neigen', an);
  $('k-neigen').setAttribute('aria-pressed', an);
}
let sensorFehler = '';
async function neigenAn() {
  sensorFehler = '';
  if (!isSecureContext) { loslassen(); $('d-sicher').showModal(); return; }
  try {
    const frage = window.DeviceOrientationEvent?.requestPermission;         // nur iPhone und iPad, und nur direkt nach einem Tipp
    if (frage && await frage.call(DeviceOrientationEvent) !== 'granted') throw 0;
  } catch {
    sensorFehler = 'Das Handy hat den Lagesensor gesperrt. Schließ den Tab, öffne die Seite neu und erlaube ihn.';
    zeichne();
    return;
  }
  for (let i = 0; i < 15 && !sensor; i++) await new Promise(r => setTimeout(r, 100));
  if (sensor) setzeNeigen(true); else sensorFehler = 'Dieses Gerät meldet keine Lage.';
  zeichne();
}
const loslassen = () => { loslasser.forEach(l => l()); stelle(0, false); };
halten($('gas'), e => {
  if (neigen) { if (e.type === 'pointerdown') { nullpunkt = sensor; $('gas').classList.add('drauf'); neige(); } return; }
  const r = $('gas').getBoundingClientRect(), fuss = Math.max(r.height * .12, 58);
  const v = (r.bottom - e.clientY - fuss) / (r.height * .9 - fuss);                    // oben und unten etwas Luft
  stelle(Math.min(1, Math.max(0, v)), jetzt.taste);
}, () => { nullpunkt = null; kippt = false; $('gas').classList.remove('drauf'); stelle(0, tippt); });
halten($('weiche'), () => { tippt = true; stelle(jetzt.gas, true); }, () => { tippt = false; stelle(jetzt.gas, kippt); });
let tasteBis = 0;
halten($('k-a-taste'), () => {
  if (!$('k-a-taste').classList.contains('an')) tasteBis = performance.now() + 300;     // kurzes Tippen sicher übertragen
  $('k-a-taste').classList.add('an');
  stelle(0, true);
}, () => {
  if (!$('k-a-taste').classList.contains('an')) return;
  $('k-a-taste').classList.remove('an');
  setTimeout(() => { stelle(0, false); if (ansicht === 'anlernen' && schritt === 2) zeigeSchritt(3); }, Math.max(0, tasteBis - performance.now()));
});
halten($('k-a-test'), () => { $('k-a-test').classList.add('an'); stelle(.7, false); },      // Höchsttempo steht hier auf „sanft“
  () => { $('k-a-test').classList.remove('an'); stelle(0, false); });
addEventListener('blur', loslassen);
addEventListener('orientationchange', loslassen);             // Bild gedreht: Daumen neu auflegen
document.addEventListener('visibilitychange', () => { if (document.hidden) loslassen(); else melde(); haltWach(); });
addEventListener('pagehide', loslassen);
for (const art of ['gesturestart', 'dblclick', 'contextmenu']) document.addEventListener(art, e => e.preventDefault());
document.addEventListener('touchmove', e => { if (ansicht === 'fahren') e.preventDefault(); }, { passive: false });
addEventListener('keydown', e => {                            // am Rechner: Pfeil hoch gibt halbes Gas, Leertaste ist die Weiche
  if (ansicht !== 'fahren' || e.repeat) return;
  if (e.key === 'ArrowUp') stelle(.5, jetzt.taste);
  else if (e.key === ' ') stelle(jetzt.gas, true);
  else return;
  e.preventDefault();
});
addEventListener('keyup', e => {
  if (ansicht !== 'fahren') return;
  if (e.key === 'ArrowUp') stelle(0, jetzt.taste);
  else if (e.key === ' ') { e.preventDefault(); stelle(jetzt.gas, false); }
});

/* ---- Ansichten ---- */
function zeige(neu) {
  ansicht = neu;
  document.body.dataset.ansicht = neu;
  for (const a of ['wahl', 'anlernen', 'fahren']) $(a).hidden = a !== neu;
  haltWach();
  if (stand) zeichne();
}
let wach = null;
async function haltWach() {                                   // Bildschirm nicht dunkel werden lassen, geht nur auf der verschlüsselten Seite
  const soll = ansicht === 'fahren' && !document.hidden;
  if (!soll) { if (wach) wach.release(); wach = null; return; }
  if (!wach || wach.released) try { wach = await navigator.wakeLock.request('screen'); } catch { wach = null; }
}
let hinweisBis = 0;
function hinweis(text) {
  hinweisBis = performance.now() + 8000;
  $('funkhinweis').textContent = text;
  $('funkhinweis').hidden = false;
}
const FUNK = {
  keiner: 'Dieses Cockpit läuft ohne Funk. Handy und KI können nicht fahren.', aus: 'Der Funk wacht auf …', sucht: 'Ich rufe den Funk-Pi …',
  stumm: 'Der Funk-Pi hört die Bahn nicht. Ist sie eingeschaltet?', fehler: 'Der Funk-Pi ist nicht erreichbar. Hat er Strom?',
};
const fahrer = nr => stand.einstellungen.fahrer[nr];
const platz = nr => stand.regler.plaetze[nr - 1];
const zeile = nr => stand.zeilen.find(z => z.nr === nr);
const istMeiner = p => p.art === 'handy' && p.wer === kennung.slice(0, 8);
function kiText(k) {
  if (k.zustand === 'halt') return 'KI angehalten';
  if (k.zustand === 'faehrt' && k.box) return { hin: 'KI will tanken', drin: 'KI tankt', raus: 'KI fährt aus der Box' }[k.box];
  if (k.leer) return 'Tank leer. Stell das Auto in die Box';
  if (k.zustand === 'steht') return 'KI kommt nicht mehr an. Auto zurückstellen';
  return 'KI fährt' + (k.letzte_ms ? `, letzte Runde ${sek(k.letzte_ms)} s` : '');
}
function lage(p) {
  if (p.echt) return 'Hier funkt ein echter Handregler';
  if (p.ki) return kiText(p.ki);
  if (istMeiner(p)) return 'Dein Platz';
  if (p.art === 'handy') return 'Fährt mit einem anderen Handy';
  return zeile(p.nr) ? 'Frei, ein Auto hört auf diese Nummer' : 'Frei';
}
function zeichneWahl() {
  const v = $('verbindung'), r = stand.regler;
  v.dataset.art = r.funk === 'bereit' ? 'verbunden' : r.funk === 'fehler' || r.funk === 'keiner' ? 'getrennt' : 'sucht';
  v.lastChild.textContent = stand.demo ? 'Demo ohne Bahn' : r.funk === 'bereit' ? 'Funk bereit' : FUNK[r.funk];
  if (performance.now() > hinweisBis) {
    $('funkhinweis').hidden = !(r.funk === 'fehler' && r.text);
    $('funkhinweis').textContent = r.text;
  }
  const ol = $('plaetze');
  if (!ol.children.length) ol.append(...r.plaetze.map(p => {
    const li = el('li'), k = el('button'), t = el('span');
    t.append(el('b'), el('small'));
    k.append(el('span', 'nummer', p.nr), t);
    k.onclick = () => oeffne(p.nr);
    li.append(k);
    return li;
  }));
  r.plaetze.forEach((p, i) => {
    const k = ol.children[i].firstChild;
    k.dataset.art = p.echt ? 'echt' : p.art || 'frei';
    faerbe(k, fahrer(p.nr).farbe);
    k.querySelector('b').textContent = fahrer(p.nr).name;
    k.querySelector('small').textContent = lage(p);
  });
  $('k-halt').hidden = !r.plaetze.some(p => p.ki && p.ki.zustand === 'faehrt');
  if (offen !== null) zeichneDialog();
}
function zeichneDialog() {
  const p = platz(offen), k = p.ki;
  $('p-titel').textContent = 'Platz ' + p.nr;
  $('p-text').textContent = p.echt ? 'Hier funkt gerade ein echter Handregler. Leg ihn weg, nach ein paar Sekunden ist der Platz frei.'
    : p.art ? lage(p) + '.' : zeile(p.nr) ? 'Ein Auto hört schon auf diese Nummer. Du kannst sofort losfahren.' : 'Hört dein Auto noch nicht auf diese Nummer? Dann programmiere es zuerst.';
  $('k-p-fahren').textContent = k ? 'KI ablösen und selbst fahren' : 'Selbst fahren';
  $('k-p-fahren').hidden = $('p-ki').hidden = $('k-p-programmieren').hidden = p.echt;
  $('p-ziel').textContent = sek(k ? k.ziel_ms : zielMs, 1) + ' s';
  $('k-p-ki').textContent = k ? 'Weiterfahren' : 'KI fahren lassen';
  $('k-p-ki').hidden = !!k && k.zustand === 'faehrt';
  $('k-p-halt').hidden = !k || k.zustand !== 'faehrt';
  $('p-kitext').textContent = !k ? 'Rundenzeit, an die sich die KI herantastet. Sie beginnt langsam.'
    : k.am_limit ? 'Schneller geht es nicht: Bei mehr Gas ist das Auto abgeflogen.' : 'Rundenzeit, an die sich die KI herantastet.';
  $('k-p-frei').hidden = !p.art;
}
const lichterListe = [...$('f-ampel').children];
function zeichneFahren() {
  const f = fahrer(meiner), z = zeile(meiner), p = platz(meiner), r = stand.regler;
  faerbe($('fahren'), f.farbe);
  $('f-nummer').textContent = meiner;
  $('f-name').textContent = f.name;
  $('f-lage').textContent = stand.phase === 'training' ? 'Training' : stand.phase === 'laeuft'
    ? (stand.modus === 'qualifying' ? 'Qualifying' : `Runde ${stand.runde}/${stand.ziel_runden}`) + (z && z.platz ? `, Platz ${z.platz}` : '')
    : { ampel: 'Startaufstellung', pause: 'Pause', ziel: 'Im Ziel' }[stand.phase];
  $('f-letzte').textContent = sek(z && z.letzte_ms);
  $('f-beste').textContent = z && z.beste_ms ? 'beste ' + sek(z.beste_ms) : 'letzte Runde';
  const w = r.funk !== 'bereit' ? FUNK[r.funk] : stand.phase === 'training' && stand.ampel ? 'Kein Fahrstrom. Drück START an der Control Unit.' : sensorFehler || (wollteNeigen && !neigen ? 'Tippe jetzt noch einmal auf „Neigen“.' : '');
  $('f-warnung').hidden = !w;
  $('f-warnung').textContent = w;
  $('f-ampel').hidden = stand.phase !== 'ampel';
  lichterListe.forEach((l, i) => l.classList.toggle('an', i < lichter(stand.ampel)));
  $('f-ampel').classList.toggle('blinkt', stand.ampel >= 8);
  for (const k of $('hoechst').children) k.setAttribute('aria-pressed', k.dataset.wert === p.hoechst);
}
function zeichne() {
  if (!stand.regler) { hinweis('Bitte das Cockpit auf dem Mac neu starten.'); return; }
  if (ansicht === 'wahl') zeichneWahl();
  else if (ansicht === 'fahren') zeichneFahren();
  else zeichneAnlernen();
}

/* ---- Platz wählen ---- */
function oeffne(nr) {
  if (istMeiner(platz(nr))) return steigeEin(nr);
  offen = nr;
  $('p-fehler').textContent = '';
  zeichneDialog();
  $('d-platz').showModal();
}
$('d-platz').onclose = () => { offen = null; };
$('k-p-zu').onclick = () => $('d-platz').close();
async function steigeEin(nr) {
  const fehler = await nimm(nr);
  if (fehler) { if (offen !== null) $('p-fehler').textContent = fehler; else hinweis(fehler); return; }
  $('d-platz').close();
  zeige('fahren');
}
const imDialog = async (befehl, mehr) => { $('p-fehler').textContent = await sende(befehl, { nr: offen, ...mehr }) || ''; };
$('k-p-fahren').onclick = () => steigeEin(offen);
$('k-p-ki').onclick = () => { const k = platz(offen).ki; if (k) imDialog('regler_weiter'); else imDialog('regler_ki', { ziel_ms: zielMs }); };
$('k-p-halt').onclick = () => imDialog('regler_halt_platz');
$('k-p-frei').onclick = () => imDialog('regler_frei');
function zielAendern(d) {
  const k = platz(offen).ki;
  zielMs = Math.min(30000, Math.max(4000, (k ? k.ziel_ms : zielMs) + d));
  merke('localStorage', 'regler-ki-ziel', zielMs);
  if (k) imDialog('regler_ki', { ziel_ms: zielMs }); else zeichneDialog();
}
$('k-p-schneller').onclick = () => zielAendern(-500);
$('k-p-langsamer').onclick = () => zielAendern(500);
$('k-halt').onclick = async () => { const f = await sende('regler_halt'); if (f) hinweis(f); };

/* ---- Auto programmieren ---- */
function zeichneAnlernen() {
  $('a-platz').textContent = meiner === null ? 'Ein Auto, eine Nummer' : 'Auto für Platz ' + meiner;
  document.querySelectorAll('[data-schritt]').forEach(d => { d.hidden = +d.dataset.schritt !== schritt; });
  if (schritt === 0) $('a-nummern').replaceChildren(...stand.regler.plaetze.map(p => {
    const k = el('button', '', p.nr);
    k.disabled = p.echt || (p.art === 'handy' && !istMeiner(p));
    faerbe(k, fahrer(p.nr).farbe);
    k.onclick = () => lerneAn(p.nr);
    return k;
  }));
  if (schritt > 0 && stand.regler.funk !== 'bereit') $('a-fehler').textContent = FUNK[stand.regler.funk];
  else if (Object.values(FUNK).includes($('a-fehler').textContent)) $('a-fehler').textContent = '';
}
function zeigeSchritt(s) { schritt = s; $('a-fehler').textContent = ''; zeige('anlernen'); }
async function lerneAn(nr) {
  await sende('regler_halt');                                 // Autos der KI müssen gleich von der Bahn
  const fehler = await nimm(nr) || await sende('regler_hoechst', { nr, wert: 'sanft' });
  if (fehler) { if (ansicht === 'anlernen') $('a-fehler').textContent = fehler; else $('p-fehler').textContent = fehler; return; }
  $('d-platz').close();
  zeigeSchritt(1);
}
$('k-neu').onclick = () => zeigeSchritt(0);
$('k-p-programmieren').onclick = () => lerneAn(offen);
$('k-a-allein').onclick = () => zeigeSchritt(2);
$('k-a-nochmal').onclick = () => zeigeSchritt(1);
$('k-a-abbrechen').onclick = () => { gibFrei(); zeige('wahl'); };
$('k-a-fahren').onclick = () => zeige('fahren');
$('k-a-ki').onclick = async () => {
  const nr = meiner;
  loslassen();
  meiner = null;
  if (ws) ws.close();
  ws = null;
  const fehler = await sende('regler_ki', { nr, ziel_ms: zielMs });
  zeige('wahl');
  if (fehler) hinweis(fehler); else oeffne(nr);
};

/* ---- Fahren ---- */
$('k-neigen').onclick = () => { if (neigen) { wollteNeigen = false; setzeNeigen(false); zeichne(); } else neigenAn(); };
$('k-s-zu').onclick = () => $('d-sicher').close();
$('k-s-weiter').onclick = async () => {                       // andere Adresse, anderes Gedächtnis: Platz abgeben und drüben neu nehmen
  const nr = meiner;
  await gibFrei();
  location.href = `https://${location.host}/regler?neigen=${nr}`;
};
$('k-aufhoeren').onclick = () => { gibFrei(); zeige('wahl'); };
$('hoechst').onclick = e => { const k = e.target.closest('button'); if (k && meiner !== null) sende('regler_hoechst', { nr: meiner, wert: k.dataset.wert }); };
$('fahren').classList.toggle('links', merke('localStorage', 'regler-seiten') === 'links');
$('k-seiten').onclick = () => merke('localStorage', 'regler-seiten', $('fahren').classList.toggle('links') ? 'links' : 'rechts');
setInterval(() => {
  if (ansicht !== 'fahren') return;
  const l = [...laufzeiten].sort((a, b) => a - b);
  $('laufzeit').textContent = !einzeln && (!ws || ws.readyState !== 1) ? 'Verbinde neu …' : l.length ? Math.round(l[l.length >> 1]) + ' ms' : '';
}, 1000);

/* ---- Stand vom Mac ---- */
let quelle = null, letztesZeichen = 0, seite = null;
let wollteNeigen = (location.search.match(/^\?neigen=([1-6])$/) || [])[1];     // kommt gerade von der unverschlüsselten Seite
if (wollteNeigen) history.replaceState(null, '', '/regler');
function empfange(s) {
  if (seite !== null && seite !== s.seite && meiner === null) { location.reload(); return; }
  if (seite === null) seite = s.seite;
  const erster = !stand;
  stand = s;
  if (erster && s.regler) {
    const p = s.regler.plaetze.find(istMeiner);               // Seite beim Fahren neu geladen: zurück ans Steuer
    if (p) { steigeEin(p.nr); return; }
    if (wollteNeigen) { steigeEin(+wollteNeigen); return; }
  }
  zeichne();
}
function verbinde() {
  if (quelle) quelle.close();
  letztesZeichen = performance.now();
  quelle = new EventSource('/ereignisse');
  quelle.onmessage = e => { letztesZeichen = performance.now(); empfange(JSON.parse(e.data)); };
  quelle.onerror = () => { $('verbindung').dataset.art = 'weg'; $('verbindung').lastChild.textContent = 'Der Mac antwortet nicht'; };
}
const melde = () => { if (!document.hidden) sende('regler_da'); };      // hält den Funk wach, solange die Seite offen ist
setInterval(melde, 30000);
setInterval(() => { if (!document.hidden && performance.now() - letztesZeichen > 12000) verbinde(); }, 3000);
melde();
verbinde();
