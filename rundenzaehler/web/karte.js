/* Karte: die Bahn von oben, live. Zeigt, wo die Kamera jedes Auto sieht und was es gerade tut. Daten kommen 20-mal je Sekunde von /karte. */
'use strict';
const TUT = {                              // was die KI gerade tut -> [Wort für den Rennstand, Art, Warnung]; Art färbt den Ring auf der Karte: gut, acht (gelb), not (rot)
  faehrt: ['fährt', ''], bremst: ['fährt', ''], lernt: ['lernt noch', ''], folgt: ['folgt', 'acht'], wartet: ['wartet', 'acht'],                  // „bremst“ kommt in jeder Kurve, das zeigt der Gasbalken
  ueberholt: ['überholt', 'gut'], wechselt: ['wechselt Spur', 'gut'], zur_box: ['will tanken', 'acht'], in_der_box: ['in der Box', 'acht'], tankt: ['tankt', 'acht'],
  aus_der_box: ['verlässt Box', 'acht'], bereit: ['bereit', 'acht'], angehalten: ['angehalten', ''], zum_start: ['fährt zum Start', 'acht'], am_start: ['am Start', 'gut'],
  blind: ['fährt blind', 'acht', 'Die Kamera erkennt das Auto noch nicht'], steht: ['hängt fest', 'not', 'Bitte zurückstellen'], abgeflogen: ['abgeflogen', 'not', 'Bitte wieder einsetzen'],
  ohne_strom: ['ohne Strom', 'not', 'Steht auf einer Weiche: bitte anschieben'], daneben: ['neben der Bahn', 'not', 'Bitte wieder einsetzen'],
  mensch: ['fährt', ''], ruht: ['steht', ''], weg: ['nicht zu sehen', ''],
};
const FARBE = { papier: '#F3E9D2', tief: '#E6D8B8', tinte: '#1D1712', asphalt: '#2C2825', oben: '#3D3732', schiene: '#8F877C', rot: '#D92B1F', gelb: '#F5B700' };
const merk = (k, w) => { try { return w === undefined ? localStorage.getItem(k) : localStorage.setItem(k, w); } catch { return null; } };
const karte = { plan: null, daten: null, strom: null, autos: new Map(), zeit: 0, gesehen: new Map(), vor: '', unten: null, oben: null, mass: '', kamera: false, liste: 0 };

/* ---- Ort auf der Bahn ---- */
function ort(s, quer) {                    // s: Anteil der Runde ab Zähllinie, quer: Meter neben der Mitte -> {x, z, winkel, h}
  const { L, zaehler, punkte: P } = karte.plan, n = P.length, f = (((s * L + zaehler) % L + L) % L) / L * n, i = Math.floor(f) % n, t = f - Math.floor(f);
  const a = P[i], b = P[(i + 1) % n], m = k => a[k] + (b[k] - a[k]) * t;
  return { x: m(0) + m(2) * quer, z: m(1) + m(3) * quer, h: m(4), winkel: Math.atan2(b[1] - a[1], b[0] - a[0]) };
}
const anteil = m => ((m - karte.plan.zaehler) / karte.plan.L % 1 + 1) % 1;       // Meter im Plan -> Anteil ab Zähllinie

/* ---- Bahn: wird nur neu gemalt, wenn sich die Größe ändert ---- */
function richteEin(cv) {
  const dpr = Math.min(3, devicePixelRatio || 1), w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
  if (karte.mass === w + 'x' + h || !w || !h) return;
  karte.mass = w + 'x' + h;
  cv.width = w; cv.height = h;
  const P = karte.plan.punkte, xs = P.map(p => p[0]), zs = P.map(p => p[1]), rand = .18;
  const x0 = Math.min(...xs) - rand, x1 = Math.max(...xs) + rand, z0 = Math.min(...zs) - rand, z1 = Math.max(...zs) + rand, m = Math.min(w / (x1 - x0), h / (z1 - z0));
  Object.assign(karte, { m, dpr, X: x => (w - m * (x1 - x0)) / 2 + (x - x0) * m, Z: z => (h - m * (z1 - z0)) / 2 + (z - z0) * m });
  [karte.unten, karte.oben] = [false, true].map(hoch => {
    const l = document.createElement('canvas');
    l.width = w; l.height = h;
    maleBahn(l.getContext('2d'), hoch);
    return l;
  });
}
function maleBahn(c, hoch) {
  const { m, dpr, X, Z, plan } = karte, P = plan.punkte, n = P.length, HOCH = .03;
  const hier = j => hoch ? P.some((p, i) => p[4] > HOCH && Math.min((i - j + n) % n, (j - i + n) % n) < 3) : P[j][4] <= HOCH;       // die Brücke überlappt etwas, sonst bliebe eine Fuge
  const etage = P.map((p, j) => hier(j));
  const linie = (quer, farbe, breite, strich) => {       // quer: Zahl oder Funktion(Index); nur die Punkte dieser Etage, null lässt aus
    c.strokeStyle = farbe; c.lineWidth = breite; c.setLineDash(strich || []); c.beginPath();
    let an = false;
    for (let j = 0; j <= n; j++) {
      const p = P[j % n], q = typeof quer === 'function' ? quer(j % n) : quer;
      if (q == null || !etage[j % n]) { an = false; continue; }
      const x = X(p[0] + p[2] * q), z = Z(p[1] + p[3] * q);
      an ? c.lineTo(x, z) : c.moveTo(x, z);
      an = true;
    }
    c.stroke(); c.setLineDash([]);
  };
  c.lineJoin = 'round';
  const box = j => P[j][5], boxbahn = j => P[j][5] == null || P[j][5] < .055 ? null : P[j][5];
  if (hoch) { c.save(); c.shadowColor = '#0009'; c.shadowBlur = .035 * m; linie(0, FARBE.tinte, .215 * m); c.restore(); }
  linie(0, FARBE.tinte, .212 * m);
  if (!hoch) linie(boxbahn, FARBE.tinte, .108 * m);
  linie(0, hoch ? FARBE.oben : FARBE.asphalt, .198 * m);
  if (!hoch) linie(boxbahn, FARBE.asphalt, .094 * m);
  linie(0, '#F3E9D2b0', .005 * m, [.035 * m, .035 * m]);
  for (const o of [plan.spur, -plan.spur]) linie(o, FARBE.schiene, Math.max(1.2 * dpr, .007 * m));
  if (!hoch) linie(box, FARBE.schiene, Math.max(1.2 * dpr, .007 * m));
  for (const w of plan.weichen) {                        // Doppelweiche: von jeder Spur auf die andere
    if ((ort(anteil(w + .2), 0).h > HOCH) !== hoch) continue;
    for (const v of [1, -1]) {
      c.strokeStyle = FARBE.gelb; c.lineWidth = Math.max(1.4 * dpr, .008 * m); c.beginPath();
      for (let i = 0; i <= 12; i++) { const t = i / 12, o = ort(anteil(w + .44 * t), v * plan.spur * Math.cos(Math.PI * t)); i ? c.lineTo(X(o.x), Z(o.z)) : c.moveTo(X(o.x), Z(o.z)); }
      c.stroke();
    }
  }
  if (hoch) return;
  const a = ort(0, 0);                                   // Zähllinie: zwei Reihen Karos
  c.save(); c.translate(X(a.x), Z(a.z)); c.rotate(a.winkel);
  const k = .198 * m / 8;
  for (let r = 0; r < 2; r++) for (let i = 0; i < 8; i++) { c.fillStyle = (r + i) % 2 ? FARBE.papier : FARBE.tinte; c.fillRect((r - 1) * k, (i - 4) * k, k + .5, k + .5); }
  c.restore();
  if (plan.box) {                                        // Tankstelle
    const t = ort(.012, .235);
    c.fillStyle = FARBE.tinte; c.font = `italic 900 ${.062 * m}px Sofia, sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle';
    c.save(); c.translate(X(t.x), Z(t.z)); c.rotate(ort(.012, 0).winkel + (Math.abs(ort(.012, 0).winkel) > Math.PI / 2 ? Math.PI : 0)); c.fillText('BOX', 0, 0); c.restore();
  }
}

/* ---- Autos ---- */
const fahrerfarbe = nr => (stand && stand.einstellungen.fahrer[nr] || { farbe: '#888888' }).farbe;
function maleAuto(c, a, jetzt) {
  const { m, dpr, X, Z } = karte, o = ort(a.s, a.quer), farbe = a.nr ? fahrerfarbe(a.nr) : '#9A9186', lg = Math.max(.15 * m, 26 * dpr), br = lg * .46, p = TUT[a.tut] || ['', ''];
  c.save();
  if (a.v > .15) {                                       // Schweif: der Weg der letzten halben Sekunde, je schneller, desto länger
    c.lineCap = 'round';
    for (let i = 8; i > 0; i--) {
      const u = ort(a.s - a.v * .5 * i / 8 / karte.plan.L, a.quer), w = ort(a.s - a.v * .5 * (i - 1) / 8 / karte.plan.L, a.quer);
      if ((u.h > .03) !== (o.h > .03)) continue;
      c.globalAlpha = .55 * (1 - i / 9); c.strokeStyle = farbe; c.lineWidth = br * .62; c.beginPath(); c.moveTo(X(u.x), Z(u.z)); c.lineTo(X(w.x), Z(w.z)); c.stroke();
    }
    c.globalAlpha = 1;
  }
  c.translate(X(o.x), Z(o.z));
  if (p[1] === 'not' || p[1] === 'acht') {
    c.strokeStyle = p[1] === 'not' ? FARBE.rot : FARBE.gelb; c.lineWidth = 3.5 * dpr; c.globalAlpha = p[1] === 'not' ? .55 + .45 * Math.sin(jetzt / 160) : .95;
    c.beginPath(); c.arc(0, 0, lg * .78, 0, 7); c.stroke(); c.globalAlpha = 1;
  }
  c.save(); c.rotate(o.winkel);
  const geschaetzt = a.art === 'verdeckt';
  c.globalAlpha = geschaetzt ? .45 : 1;
  c.fillStyle = farbe; c.strokeStyle = FARBE.papier; c.lineWidth = 2 * dpr; c.setLineDash(geschaetzt ? [4 * dpr, 3 * dpr] : []);
  c.beginPath(); c.roundRect(-lg / 2, -br / 2, lg, br, [br * .22, br * .42, br * .42, br * .22]); c.fill(); c.stroke();
  c.setLineDash([]); c.fillStyle = '#FFF6D8';
  for (const y of [-1, 1]) c.fillRect(lg * .43, y * br * .28 - br * .09, lg * .05, br * .18);        // Scheinwerfer: Da ist vorn
  c.restore();
  c.globalAlpha = 1;
  const r = br * .46;                                    // Startnummer, immer aufrecht
  c.fillStyle = FARBE.papier; c.beginPath(); c.arc(0, 0, r, 0, 7); c.fill();
  c.fillStyle = FARBE.tinte; c.font = `italic 900 ${r * 1.75}px Sofia, sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(a.nr || '?', -r * .06, r * .1);
  c.restore();
}

/* ---- Zustand je Auto ---- */
function wasTut(a, p) {                    // a: was die Kamera sieht, p: Reglerplatz; beides kann fehlen
  if (a && a.art === 'daneben') return 'daneben';
  if (p && p.tut) return p.tut;
  return !a ? 'weg' : a.art === 'steht' || a.v < .05 ? 'ruht' : 'mensch';
}
function uebernimm(d) {
  const da = new Set(), jetzt = performance.now();
  karte.daten = d; karte.zeit = jetzt;
  for (const x of d.autos) {
    const p = d.plaetze[x.nr], a = karte.autos.get(x.nr) || { nr: x.nr, s: x.s, quer: x.quer };
    const e = ((x.s - a.s + .5) % 1 + 1) % 1 - .5;
    a.s = Math.abs(e) > .05 ? x.s : ((a.s + e * .4) % 1 + 1) % 1;                                // kleine Abweichung sanft, große sofort
    a.quer += (x.quer - a.quer) * .3; a.v = x.v; a.art = x.art; a.zeit = jetzt;
    beruhige(a, wasTut(x, p), jetzt);
    karte.autos.set(x.nr, a); da.add(x.nr);
  }
  for (const nr of karte.autos.keys()) if (!da.has(nr)) karte.autos.delete(nr);
  if (jetzt - karte.liste > 160) { karte.liste = jetzt; zeichneKartentext(d); zeichneZustaende(jetzt); }
}
function beruhige(a, tut, jetzt) {         // „bremst“ und „fährt“ wechseln in jeder Kurve: erst zeigen, wenn es kurz so bleibt
  if (tut !== a.neu) { a.neu = tut; a.neuSeit = jetzt; }
  if (!a.tut || jetzt - a.neuSeit > (TUT[tut] && TUT[tut][1] ? 60 : 260)) a.tut = a.neu;
}

/* ---- Was die Regler tun: steht im Rennstand beim jeweiligen Auto, damit die Karte ihren Platz behält ---- */
const HALTE = 1200, WARNT = 1500;          // so lange bleibt ein Wort, eine Warnung mindestens stehen (ms)
function zeigeWort(z, tut, jetzt) {        // Warnungen sofort, alles andere ohne Flackern
  if (tut !== z.neu) { z.neu = tut; z.neuSeit = jetzt; }
  const [wort, , ruf] = TUT[tut] || TUT.weg;
  if (z.wort !== undefined) {
    if (wort === z.wort) { if (z.ruf) z.seit = jetzt; return false; }
    if (!ruf && (jetzt - z.seit < (z.ruf ? WARNT : HALTE) || jetzt - z.neuSeit < (tut === 'weg' ? 1500 : 250))) return false;
  }
  Object.assign(z, { wort, ruf, tut, seit: jetzt });
  return true;
}
const kartenLive = () => !!karte.daten && !!karte.strom && performance.now() - karte.zeit < 4000;
function vorkarten(s) {                    // Autos auf der Bahn, die noch nicht über die Linie gefahren sind: schon im Rennstand zeigen, ohne Zeiten
  if (!kartenLive() || s.verbindung !== 'verbunden') return [];
  const nrn = new Set([...karte.gesehen.keys(), ...(karte.daten.art === 'sieht' && s.regler && s.regler.bahn ? s.regler.bahn.autos : [])]);
  for (const f of s.zeilen) nrn.delete(f.nr);
  return [...nrn].filter(nr => s.einstellungen.fahrer[nr]).sort((a, b) => a - b).map(nr => ({ nr, ...s.einstellungen.fahrer[nr], vor: true }));
}
const komma = (x, n) => x.toFixed(n).replace('.', ',');
function zeichneZustaende(jetzt) {
  if (!stand) return;
  const d = karte.daten, live = kartenLive();
  if (live) for (const nr of [...d.autos.map(a => a.nr), ...Object.keys(d.plaetze).map(Number)]) karte.gesehen.set(nr, jetzt);
  for (const [nr, zeit] of karte.gesehen) if (!live || jetzt - zeit > 4000) karte.gesehen.delete(nr);             // kurz verloren: Zeile bleibt
  const vor = vorkarten(stand).map(f => f.nr).join();
  let neu = vor !== karte.vor;
  karte.vor = vor;
  if (neu) zeichneZeilen(stand);
  for (const [nr, t] of reihen) {
    const a = live && d.autos.find(x => x.nr === nr), p = live && d.plaetze[nr], da = !!(a || p || live && d.art === 'sieht' && nr <= 6);
    if (t.regler.hidden === da) { t.regler.hidden = !da; t.z.classList.toggle('live', da); neu = true; }
    if (!da) { t.lage = null; t.ruf.hidden = true; delete t.z.dataset.warnt; continue; }
    const z = t.lage = t.lage || { v: 0, gas: 0, zeit: 0 };
    if (zeigeWort(z, wasTut(a, p), jetzt)) {
      t.tut.textContent = z.wort;
      t.ruf.hidden = !z.ruf;
      t.ruf.textContent = z.ruf || '';
      if (z.ruf) t.z.dataset.warnt = TUT[z.tut][1]; else delete t.z.dataset.warnt;
    }
    z.v = !a || a.art === 'steht' ? 0 : z.v + (a.v - z.v) * .35;                                                    // Ziffern und Balken geglättet
    z.gas += ((p ? p.gas : 0) - z.gas) * .4;
    t.gas.firstChild.style.transform = `scaleX(${Math.min(1, z.gas / 15).toFixed(3)})`;
    if (jetzt - z.zeit < 500) continue;
    z.zeit = jetzt;
    t.wer.textContent = p ? (p.art === 'ki' ? 'KI' : 'Handy') : nr > 6 ? 'von selbst' : 'Handregler';
    t.gas.hidden = !p;                                                                                               // Gas kennt das Cockpit nur bei KI und Handy
    t.tempo.textContent = a ? komma(z.v, 1) : '–';
    const k = (stand.regler.plaetze.find(x => x.nr === nr) || {}).ki;
    t.regler.title = [k && `Ziel ${sek(k.ziel_ms, 1)} s je Runde`, p && 'Gas ' + p.gas + ' von 15', p && p.vorn != null && komma(p.vorn, 1) + ' m bis zum Vordermann', a && a.art === 'verdeckt' && 'gerade verdeckt'].filter(Boolean).join(' · ');
  }
  if (neu) { zeichneZeilen(stand); zeichneLeer(stand); }
}
function zeichneKartentext(d) {
  const n = d.autos.filter(a => a.art !== 'verdeckt').length, f = d.fremd.length;
  $('kartentext').textContent = d.art === 'sieht' && d.plan ? `Kamera sieht ${mehrzahl(n, 'Auto', 'Autos')}` + (f ? ` und ${mehrzahl(f, 'unbekanntes', 'unbekannte')}` : '') + ` · ${d.bilder} Bilder/s`
    : { aus: 'Die Kamera ist aus', keine: 'Dieses Cockpit hat keine Kamera', sucht: 'Die Kamera geht an …', lernt: 'Die Kamera sucht die Strecke …', fehler: stand && stand.auge ? stand.auge.text : 'Kamerafehler', sieht: 'Die Strecke passt nicht zum Plan' }[d.art] || '';
  $('karte-ein').hidden = !(d.art === 'aus' && amMac);
}

/* ---- Bild für Bild ---- */
let kartenzeit = 0;
function kartenbild(jetzt) {
  const cv = $('kartenbild'), dt = Math.min(.1, (jetzt - kartenzeit) / 1000);
  kartenzeit = jetzt;
  if (!$('karte').hidden && !karte.kamera && karte.plan) {
    richteEin(cv);
    if (karte.unten) {
      const c = cv.getContext('2d'), autos = [];
      c.clearRect(0, 0, cv.width, cv.height);
      for (const a of karte.autos.values()) { if (a.art !== 'steht' && jetzt - a.zeit < 400) a.s = (a.s + a.v * dt / karte.plan.L) % 1; autos.push(a); }
      for (const f of karte.daten ? karte.daten.fremd : []) autos.push({ ...f, tut: '' });
      const hoch = a => ort(a.s, a.quer).h > .03;
      c.drawImage(karte.unten, 0, 0);
      autos.filter(a => !hoch(a)).forEach(a => maleAuto(c, a, jetzt));
      c.drawImage(karte.oben, 0, 0);
      autos.filter(hoch).forEach(a => maleAuto(c, a, jetzt));
    }
  }
  requestAnimationFrame(kartenbild);
}

/* ---- An, aus, Kamerabild ---- */
function karteStand(s) {                   // ruft app.js bei jedem neuen Stand
  const wunsch = merk('cockpit-karte'), an = wunsch ? wunsch === 'an' : !!s.auge && s.auge.art !== 'aus';
  $('k-karte').setAttribute('aria-pressed', an);
  $('karte').hidden = !an;
  document.querySelector('main').classList.toggle('mit-karte', an);
  const ki = s.regler && s.regler.plaetze.some(p => p.ki), auf = s.regler && s.regler.aufstellung;
  karteBahn(s);
  zeichneZustaende(performance.now());
  $('karte-merken').hidden = !s.auge || !s.auge.plan;
  $('karte-start').hidden = !ki || !s.auge || !s.auge.plan || s.phase === 'ampel';
  $('karte-start').textContent = !auf ? 'Alle an die Startlinie' : auf.fertig ? 'KI losfahren lassen' : 'Aufstellung abbrechen';
}
$('k-karte').onclick = () => { merk('cockpit-karte', $('karte').hidden ? 'an' : 'aus'); if (stand) karteStand(stand); karteLeitung(); };
$('karte-start').onclick = () => stand && stelleRegler(stand.regler.aufstellung ? 'regler_los' : 'regler_aufstellen');
/* Welche Autos sind auf der Bahn? Sind alle erkannt, kann alles Weitere nur ein Irrtum der Kamera sein. */
function karteBahn(s) {
  const box = $('karte-bahn'), b = s.regler && s.regler.bahn;
  box.hidden = !b;
  if (!b) return;
  if (box.children.length < 2) for (let nr = 1; nr <= 6; nr++) {
    const k = document.createElement('button');
    k.textContent = nr;
    k.onclick = () => stelleRegler('regler_bahn', { nr, an: k.getAttribute('aria-pressed') !== 'true' });
    box.append(k);
  }
  [...box.children].slice(1).forEach((k, i) => {
    const f = s.einstellungen.fahrer[i + 1], an = b.autos.includes(i + 1);
    k.setAttribute('aria-pressed', an);
    k.setAttribute('aria-label', `Auto ${i + 1}, ${f.name}`);
    k.title = `${f.name}: ${an ? 'ist auf der Bahn' : 'ist nicht auf der Bahn'}`;
    k.style.setProperty('--auto', f.farbe);
  });
}
$('karte-merken').onclick = () => tue('auge_merken');
$('karte-ein').onclick = () => stelleRegler('auge', { an: true });
$('karte-wahl').hidden = !amMac;
$('karte-wahl').onclick = e => {
  const k = e.target.closest('button');
  if (!k) return;
  karte.kamera = k.dataset.sicht === 'kamera';
  for (const b of $('karte-wahl').children) b.setAttribute('aria-pressed', b === k);
  $('kartenbild').hidden = karte.kamera; $('kartenkamera').hidden = !karte.kamera;
  karte.mass = '';
  if (karte.kamera) naechstesFoto();
};
const naechstesFoto = () => { if (karte.kamera && !$('karte').hidden) $('kartenkamera').src = '/api/auge.jpg?' + Date.now(); };
$('kartenkamera').onload = () => setTimeout(naechstesFoto, 90);
$('kartenkamera').onerror = () => setTimeout(naechstesFoto, 1000);
async function karteLeitung() {            // Leitung nur, solange die Karte zu sehen ist: Browser erlauben sechs je Adresse
  const soll = !$('karte').hidden && !document.hidden && !!quelle;
  if (soll && !karte.plan) {
    try { karte.plan = await (await fetch('/api/strecke')).json(); if (!karte.plan.punkte) karte.plan = null; } catch { return; }
  }
  if (soll && !karte.strom && karte.plan) {
    karte.strom = new EventSource('/karte');
    karte.strom.onmessage = e => uebernimm(JSON.parse(e.data));
  } else if (!soll && karte.strom) { karte.strom.close(); karte.strom = null; }
  if (!kartenLive()) zeichneZustaende(performance.now());        // Leitung zu oder still: Zustände wieder ausblenden
}
setInterval(karteLeitung, 700);
if (stand) karteStand(stand);
requestAnimationFrame(kartenbild);
