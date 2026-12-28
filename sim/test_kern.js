// Tests für kern.js:  node sim/test_kern.js
'use strict';
const K = require('./kern.js');
const P = K.P;
let fail = 0;
const ok = (cond, msg) => { console.log((cond ? 'OK   ' : 'FEHLER ') + msg); if (!cond) fail++; };

// ---------- 1. Strecken ----------
for (const key of ['kurs', 'plan', 'turm', 'acht', 'nascar', 'plan2', 'deck', 'aktuell']) {
  const tr = K.makeTrack(key);
  let kmax = 0;
  for (let i = 0; i < tr.N; i++) kmax = Math.max(kmax, Math.abs(tr.k[i]));
  ok(tr.closeErr < 1e-6 && tr.headErr < 1e-6, `${key}: Strecke geschlossen, Länge ${tr.L.toFixed(2)} m, engster Radius ${(1 / kmax).toFixed(2)} m`);
  for (const sw of tr.sw) {
    // flach = ohne Steigung; auf dem Boden oder auf einer Brücke (aktuelle Bahn: Doppelweiche 2 liegt auf der Brücke)
    let km = 0, hm = 0, hn = Infinity;
    for (let d = -0.1; d <= P.SWL + 0.1; d += 0.01) { const a = K.at(tr, sw.s + d); km = Math.max(km, Math.abs(a.k)); hm = Math.max(hm, a.h); hn = Math.min(hn, a.h); }
    ok(km < 0.6 && hm - hn < 0.001, `${key}: Weiche bei s=${sw.s.toFixed(2)} liegt flach auf einer Geraden${hn > 0.001 ? ' (auf der Brücke, ' + (hn * 100).toFixed(0) + ' cm hoch)' : ''}${sw.from != null ? ' (nur von Spur ' + (sw.from + 1) + ')' : ''}`);
  }
  // Überschneidungen: nicht benachbarte Teile, die sich näher als eine Bahnbreite kommen, müssen übereinander liegen
  let clash = 0, crossings = 0, dmin = Infinity;
  for (let i = 0; i < tr.N; i += 3) for (let j = i + 3; j < tr.N; j += 3) {
    if (Math.min(j - i, tr.N - j + i) * tr.ds < 0.6) continue;
    const d = Math.hypot(tr.x[i] - tr.x[j], tr.z[i] - tr.z[j]);
    if (Math.abs(tr.h[i] - tr.h[j]) >= 0.06) { if (d < 2 * P.HALF - 0.01) crossings++; continue; }
    dmin = Math.min(dmin, d);
    if (d < 2 * P.HALF - 0.005) clash++;
  }
  ok(clash === 0, `${key}: keine Kollision von Streckenteilen auf gleicher Höhe (kleinster Abstand ${dmin.toFixed(3)} m)${crossings ? ', Brücke mit ' + (tr.h.reduce((a, b) => Math.max(a, b)) * 100).toFixed(0) + ' cm Höhe' : ''}`);
  // Bodenfreiheit: wo sich Fahrbahnen überdecken, mindestens 6 cm Höhenunterschied (Auto 4,5 cm plus Brückendecke)
  let minDh = Infinity, over = 0;
  for (let i = 0; i < tr.N; i += 2) { let ov = false;
    for (let j = 0; j < tr.N; j += 2) { if (Math.min(Math.abs(i - j), tr.N - Math.abs(i - j)) * tr.ds < 0.5) continue;
      if (Math.hypot(tr.x[i] - tr.x[j], tr.z[i] - tr.z[j]) < 2 * P.HALF - 0.005) { ov = true; minDh = Math.min(minDh, Math.abs(tr.h[i] - tr.h[j])); } }
    if (ov) over++; }
  if (over) ok(minDh >= 0.06, `${key}: ${(over / (tr.N / 2) * 100).toFixed(0)} % der Strecke liegen über oder unter einem anderen Teil, Bodenfreiheit mindestens ${(minDh * 100).toFixed(1)} cm, ${new Set(Array.from(tr.h, v => Math.round(v / P.BRIDGE_H))).size} Etagen`);
}
const plan = K.makeTrack('plan');
ok(plan.bbox[1] - plan.bbox[0] + 2 * P.HALF < 2.8 && plan.bbox[3] - plan.bbox[2] + 2 * P.HALF < 1.5,
  `Plan: Bahn ${(plan.bbox[1] - plan.bbox[0] + 2 * P.HALF).toFixed(2)} × ${(plan.bbox[3] - plan.bbox[2] + 2 * P.HALF).toFixed(2)} m (Tisch 2,60 × 1,50 m, Kurven stehen wie im Plan etwas über)`);

// ---------- 2. Kalibrierung und Sichtstrahl ----------
// Lochkamera mit Blickrichtung, wie ein Telefon auf dem Stativ
// Wahre Kamera auch als Kern-Kamera (für die wahre Sichtbarkeit: was das Telefon wirklich sieht)
const camOf = (pos, look, fovDeg, W, H) => { const d = look.map((v, i) => v - pos[i]), l = Math.hypot(...d);
  return K.camFromPose({ pos, yaw: Math.atan2(d[0], -d[2]), pitch: Math.asin(-d[1] / l), roll: 0, fov: fovDeg * Math.PI / 180 }, W, H); };
function pinhole(pos, look, fovDeg, W, H, up = [0, 1, 0]) {
  const sub = (a, b) => a.map((v, i) => v - b[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const nrm = a => { const l = Math.hypot(...a); return a.map(v => v / l); };
  const f = nrm(sub(look, pos)), r = nrm(cross(f, up)), u = cross(r, f);
  const fl = H / 2 / Math.tan(fovDeg * Math.PI / 360);
  const pj = (X, Y, Z) => { const d = sub([X, Y, Z], pos), zc = dot(d, f); return [W / 2 + fl * dot(d, r) / zc, H / 2 - fl * dot(d, u) / zc]; };
  pj.q = { pos, yaw: Math.atan2(f[0], -f[2]), pitch: Math.asin(-f[1]), roll: 0, fov: fovDeg * Math.PI / 180 }; // für die Sensorwerte des Telefons
  return pj;
}
const CW = 512, CH = 288;
const proj = pinhole([0, 1.25, 1.55], [0, 0, 0.1], 54, CW, CH);
// Kalibrierung ohne Marken: synthetisches Bild nur mit den hellen Streifen der Strecke (Linie + Rand)
function trackImage(tr, pj) {
  const img = new Uint8ClampedArray(CW * CH * 4);
  for (let i = 0; i < CW * CH; i++) { const g = 90 + K.rand() * 30; img.set([g * 1.05, g, g * 0.9, 255], i * 4); }
  for (let i = 0; i < tr.N; i++) for (const sg of [1, -1]) for (let o = P.HALF - 0.011; o <= P.HALF + 0.03; o += 0.003) {
    if (o > P.HALF - 0.006 && o < P.HALF) continue;
    const oo = sg * (o + (sg > 0 ? tr.wR[i] : tr.wL[i])), [u, v] = pj(...K.lanePt(tr, i, oo, 0.002)), x = Math.round(u), y = Math.round(v); // an der Boxengasse weiter außen
    if (x >= 0 && y >= 0 && x < CW && y < CH) img.set([215, 218, 222, 255], (y * CW + x) * 4);
  }
  return img;
}
const reproj = (tr, pj, cam) => { let e = 0, m = 0;
  for (let k = 0; k < 400; k++) { const i = Math.floor(K.rand() * tr.N), o = (K.rand() - 0.5) * 0.2, [X, Y, Z] = K.lanePt(tr, i, o, P.CAR_H);
    const a = pj(X, Y, Z), b = K.project(cam, X, Y, Z), d = Math.hypot(a[0] - b[0], a[1] - b[1]); e += d; m = Math.max(m, d); }
  return [e / 400, m]; };
const calCache = {};
function selfCal(key, pj, kind = 'rand') {
  if (!calCache[key + kind]) { const tr = K.makeTrack(key); calCache[key + kind] = K.calibrateFromTrack(tr, trackImage(tr, pj), CW, CH, kind === 'oben' ? 'oben' : 'stativ', null, K.sensorHint(pj.q)); }
  return calCache[key + kind];
}
const projKurs = pinhole([0.1, 1.6, 1.9], [0, 0, 0.15], 54, CW, CH);
const projTurm = pinhole([0, 1.75, 2.0], [0, 0, 0.1], 54, CW, CH);
const TRUE = { plan: camOf([0, 1.25, 1.55], [0, 0, 0.1], 54, CW, CH), kurs: camOf([0.1, 1.6, 1.9], [0, 0, 0.15], 54, CW, CH), turm: camOf([0, 1.75, 2.0], [0, 0, 0.1], 54, CW, CH) };
const projOben = pinhole([0.05, 2.0, 0.02], [0, 0, 0], 46, CW, CH, [0, 0, -1]);
for (const [key, pj, kind] of [['plan', proj, 'rand'], ['kurs', projKurs, 'rand'], ['turm', projTurm, 'rand'], ['plan', projOben, 'oben']]) {
  const r = selfCal(key, pj, kind), [me, mx] = reproj(K.makeTrack(key), pj, r.cam);
  ok(me < 2 && mx < 5, `Kalibrierung ohne Marken (${key}, ${kind === 'rand' ? 'Stativ am Rand' : 'über der Bahn'}): Bildfehler im Mittel ${me.toFixed(2)} px, max ${mx.toFixed(2)} px, Bildwinkel ${(r.pose.fov * 180 / Math.PI).toFixed(1)}°, ${r.ms} ms`);
}
const cam = selfCal('plan', proj).cam;
// Alle Kamerapositionen auf allen Strecken: Die Kalibrierung bekommt Neigung und Bildwinkel vom Telefon (mit Sensorfehler)
const camPj = q => { const fl = CH / 2 / Math.tan(q.fov / 2); return (X, Y, Z) => { const d = [X - q.pos[0], Y - q.pos[1], Z - q.pos[2]], zc = d[0] * q.f[0] + d[1] * q.f[1] + d[2] * q.f[2];
  return [CW / 2 + fl * (d[0] * q.r[0] + d[1] * q.r[1] + d[2] * q.r[2]) / zc, CH / 2 - fl * (d[0] * q.u[0] + d[1] * q.u[1] + d[2] * q.u[2]) / zc]; }; };
for (const key of ['kurs', 'plan', 'turm', 'acht', 'nascar', 'plan2', 'deck', 'aktuell']) {
  const tr = K.makeTrack(key), res = [];
  let worst = 0, slow = 0;
  for (const ck of Object.keys(K.CAMS)) {
    const q = K.placeCamera(tr, ck, CW, CH), pj = camPj(q), t0 = Date.now();
    const r = K.calibrateFromTrack(tr, trackImage(tr, pj), CW, CH, ck === 'oben' ? 'oben' : 'stativ', null, K.sensorHint(q)), [me, mx] = reproj(tr, pj, r.cam);
    worst = Math.max(worst, mx); slow = Math.max(slow, Date.now() - t0); res.push(`${ck} ${me.toFixed(1)}/${mx.toFixed(1)}`);
  }
  ok(worst < 5, `${key}: Kalibrierung aus ${Object.keys(K.CAMS).length} Kamerapositionen, Bildfehler Mittel/max in px: ${res.join(', ')} (längste ${slow} ms)`);
}

// Lokalisierung über den Sichtstrahl, auch auf und unter der Brücke
{
  let maxE = 0, wrong = 0, two = 0, n = 0;
  for (let s = 0; s < plan.L; s += 0.05) for (const lane of [0, 1]) {
    const c = K.makeCar('x', 'ki', 0, lane, s), p = K.pose(plan, c);
    const [u, v] = proj(p.x, p.y + P.CAR_H, p.z);
    const cands = K.localize(plan, K.rayFrom(cam, u, v));
    if (cands.length > 1) two++;
    // Wahl wie in der Verfolgung: Kandidat am nächsten an der Vorhersage (hier: 5 cm daneben)
    let best = null, bd = Infinity;
    for (const q of cands) { const d = Math.abs(K.wrapSigned(q.s - (s + 0.05), plan.L)); if (d < bd) { bd = d; best = q; } }
    n++;
    if (!best || (best.o >= 0 ? 0 : 1) !== lane) { wrong++; continue; }
    maxE = Math.max(maxE, Math.abs(K.wrapSigned(best.s - s, plan.L)), Math.abs(best.o - c.o));
  }
  ok(wrong === 0 && maxE < 0.025, `Plan, Kamera ohne Marken kalibriert: ${n} Positionen zurückgerechnet, Fehler max ${(maxE * 1000).toFixed(1)} mm, ${two} mit zwei Kandidaten (Brücke), falsch ${wrong}`);
}

// ---------- 3. Erkennung bunter Autos: siehe test_bild.js ----------

// ---------- 4. Geschlossener Regelkreis: Kamera, Verfolgung, Regler, BLE, Adapter ----------
// Messung: wahre Lage über die Lochkamera ins Bild, 1,5 px Rauschen, zurück über den Sichtstrahl.
// Verdeckt ist ein Auto, wenn von der wahren Kamera aus weniger als die Hälfte seiner Karosserie zu sehen ist
// (Fahrbahndecken höherer Etagen). Die KI rechnet mit derselben Karte, aber aus ihrer eigenen Kalibrierung.
const visCache = {};
// Dachmitte eines Autos: in der Steilkurve senkrecht zur geneigten Fahrbahn
const roof = (tr, c, p) => { const b = p.roll || 0, a = K.at(tr, c.s), sb = Math.sin(b);
  return [p.x - a.tz * sb * P.CAR_H, p.y + Math.cos(b) * P.CAR_H, p.z + a.tx * sb * P.CAR_H]; };
const trueVis = key => visCache[key] || (visCache[key] = K.buildVis(K.makeTrack(key), TRUE[key], CW, CH));
const hiddenTrue = (tr, V, c) => V.v[c.lane][Math.floor(c.s / tr.ds / V.step) % V.n] < 0.5;
function run(S, secs = 60) {
  K.seed(42);
  const w = K.makeWorld(S.track, S.nKI, S.nOpp, S.vehOf, { player: S.player }), b = K.makeBrain(w.tr, S.risk, w.cars);
  if (S.setup) S.setup(w);
  // Kamera je Strecke wie in der Szene: Stativ vorn, Blick schräg auf den Tisch
  let pj = { plan: proj, kurs: projKurs, turm: projTurm }[S.track], c2, TV;
  if (!pj && !S.cam) S = { ...S, cam: 'rand' }; // weitere Strecken: Stativ vorn wie in der Szene
  if (S.cam) { // andere Kameraposition: selbst kalibrieren (mit Sensorwerten), wahre Sichtbarkeit aus der wahren Lage
    const q = K.placeCamera(w.tr, S.cam, CW, CH); pj = camPj(q);
    c2 = K.calibrateFromTrack(w.tr, trackImage(w.tr, pj), CW, CH, S.cam === 'oben' ? 'oben' : 'stativ', null, K.sensorHint(q)).cam;
    TV = K.buildVis(w.tr, K.camFromPose(q, CW, CH), CW, CH); K.seed(42);
  } else { c2 = selfCal(S.track, pj).cam; TV = trueVis(S.track); }
  if (!S.noVis) b.vis = K.buildVis(w.tr, c2, CW, CH);
  w.visT = TV; // Streckenposten setzt an einer Stelle ein, die die Kamera sieht
  let nextCap = 0, nextCtl = 0, hidden = 0, pe2 = 0, pn = 0, pmax = 0, laneN = 0, laneBad = 0, hidRun = {}, hidMax = 0;
  const gauss = () => (K.rand() + K.rand() + K.rand() - 1.5) * 1.5 * 2;
  while (w.t < secs) {
    if (w.t >= nextCap) {
      nextCap += 1 / S.fps;
      const meas = {};
      for (const c of w.cars) {
        const p = K.pose(w.tr, c);
        if (c.off || hiddenTrue(w.tr, TV, c)) { meas[c.id] = null; if (!c.off) { hidden++; if (c.kind === 'ki') { hidRun[c.id] = (hidRun[c.id] ?? w.t); hidMax = Math.max(hidMax, w.t - hidRun[c.id]); } } continue; }
        hidRun[c.id] = null;
        const [u, v] = pj(...roof(w.tr, c, p));
        meas[c.id] = K.localize(w.tr, K.rayFrom(c2, u + gauss(), v + gauss()));
      }
      K.frame(w, meas, w.t, Math.max(0.006, 1 / S.fps - P.READOUT));
      if (process.env.PDBG2 && S.track === process.env.PDBG2 && w.t > +process.env.T0 && w.t < +process.env.T1) { const id = process.env.ID, c = w.cars.find(x => x.id === id), f = b.f[id]; if (c)
        console.log('F', w.t.toFixed(2), id, 'wahr', c.s.toFixed(2), c.lane, 'meas', meas[id] ? meas[id].map(q => q.s.toFixed(2) + '/' + q.h.toFixed(2)).join(' ') : '-', 'f', f ? f.s.toFixed(2) + ' L' + f.lane + ' miss ' + f.miss + (f.laneUnknown ? ' unklar' : '') : '-'); }
    }
    if (w.t >= nextCtl) {
      nextCtl += P.CTRL_DT; K.control(w, b, w.t, S);
      // Vorhersage für Autos, die gerade nicht zu sehen sind, gegen die Wahrheit
      // Spur der Gegner, wenn sie zu sehen sind (nach verdecktem Spurwechsel muss sie stimmen)
      for (const c of w.cars) { const p = K.predictCar(b, c.id, w.t); if (!p || p.hidden || c.off || c.lc || c.kind === 'ki' || p.age > 0.2) continue;
        laneN++; if (p.lane !== c.lane) laneBad++; }
      for (const c of w.cars) { const p = K.predictCar(b, c.id, w.t); if (!p || !p.hidden || c.off) continue;
        const e = Math.abs(K.wrapSigned(p.s - c.s, w.tr.L)); pe2 += e * e; pn++; pmax = Math.max(pmax, e);
        if (process.env.PDBG && e > 0.5) console.log('PRED', S.track, w.t.toFixed(2), c.id, 'wahr', c.s.toFixed(2), c.lane, 'vorh', p.s.toFixed(2), p.lane, p.laneUnknown ? 'unklar' : '', 'alter', p.age.toFixed(2), 'v', p.v.toFixed(2), c.v.toFixed(2)); }
    }
    K.stepWorld(w, 0.001, S);
  }
  const ki = w.cars.filter(c => c.kind === 'ki'), op = w.cars.filter(c => c.kind === 'gegner');
  const sum = (a, k) => a.reduce((x, c) => x + c[k], 0);
  return { w, ki, op, k: ki[0], hidden, visShare: (() => { let n = 0; for (const l of [0, 1]) for (let k = 0; k < TV.n; k++) if (TV.v[l][k] < 0.5) n++; return n / (2 * TV.n); })(), laneN, laneBad, hidMax, slidesKI: sum(ki, 'slides'), knocksKI: sum(ki, 'knocks'), slidesOp: sum(op, 'slides'), predRms: Math.sqrt(pe2 / Math.max(1, pn)), predMax: pmax, predN: pn, slipsKI: sum(ki, 'slips'), slipsOp: sum(op, 'slips'),
    lapsKI: Math.min(...ki.map(c => c.lap)), lapsOp: op.length ? Math.max(...op.map(c => c.lap)) : 0,
    chKI: sum(ki, 'changes'), chOp: sum(op, 'changes'), rl: K.rlScore(w, b), b };
}
const base = { track: 'kurs', nKI: 1, nOpp: 0, mode: 'ki', konst: 8, risk: 0.85, ble: 0.015, drop: false, oppGas: 6, oppSw: 0.4, fps: 60 };
let r = run(base);
ok(r.slipsKI === 0 && r.k.lap >= 6, `Kurs, 1 KI, 60 Bilder/s: ${r.k.lap} Runden, beste ${r.k.best?.toFixed(2)} s, Abflüge ${r.slipsKI}, Latenz ${(r.w.ad.lat * 1000).toFixed(0)} ms`);
const lapKI = r.k.best;
r = run({ ...base, mode: 'konst', konst: 15 });
ok(r.k.slips > 3, `Vollgas ohne KI: ${r.k.slips} Abflüge`);
let bestK = Infinity, bestL = 0;
for (let L = 4; L <= 15; L++) {
  const q = run({ ...base, mode: 'konst', konst: L }, 40);
  if (q.k.slips === 0 && q.k.best && q.k.best < bestK) { bestK = q.k.best; bestL = L; }
}
ok(lapKI < bestK, `KI schneller als bestes konstantes Gas ohne Abflug (Stufe ${bestL}: ${bestK.toFixed(2)} s vs. KI ${lapKI.toFixed(2)} s)`);
r = run({ ...base, nOpp: 1 }, 90);
ok(r.slipsKI === 0 && r.k.lap > r.op[0].lap && r.chKI > 0, `Kurs mit 1 Gegner: KI ${r.k.lap} Runden, Gegner ${r.op[0].lap}, Abflüge ${r.slipsKI}, Spurwechsel KI ${r.chKI}, Gegner ${r.chOp}, Berührungen ${r.w.bumps}`);
r = run({ ...base, ble: 0.05 });
ok(r.slipsKI === 0, `BLE-Intervall 50 ms: Latenz ${(r.w.ad.lat * 1000).toFixed(0)} ms, beste ${r.k.best?.toFixed(2)} s, Abflüge ${r.slipsKI}`);
r = run({ ...base, risk: 1.1 });
ok(r.slidesKI > 0, `Risiko 110 % der Haftgrenze: Heck bricht ${r.slidesKI}-mal aus, ${r.knocksKI}-mal am Kielanschlag, Abflüge ${r.slipsKI}`);
r = run({ ...base, risk: 1.5 });
ok(r.slipsKI > 0, `Risiko 150 %: ${r.slipsKI} Abflüge (erwartet), Heck ${r.slidesKI}-mal ausgebrochen, ${r.knocksKI}-mal am Anschlag`);

// Plan-Strecke mit Brücke
const pbase = { ...base, track: 'plan' };
r = run(pbase);
ok(r.slipsKI === 0 && r.k.lap >= 5 && r.hidden > 0, `Plan, 1 KI: ${r.k.lap} Runden, beste ${r.k.best?.toFixed(2)} s, Abflüge ${r.slipsKI}, ${r.hidden} Bilder verdeckt unter der Brücke`);
ok(r.predRms < 0.03, `Vorhersage verdeckter KI-Autos: Fehler ${(r.predRms * 100).toFixed(1)} cm (RMS), max ${(r.predMax * 100).toFixed(1)} cm`);
const planBest = r.k.best;
r = run({ ...pbase, nKI: 5, nOpp: 5 }, 90);
ok(r.predRms < 0.1, `Vorhersage verdeckter Autos bei 5 KI + 5 Gegnern: Fehler ${(r.predRms * 100).toFixed(1)} cm (RMS), max ${(r.predMax * 100).toFixed(1)} cm`);
ok(r.slipsKI === 0 && r.lapsKI > r.lapsOp && r.chOp > 0, `Plan, 5 KI + 5 Gegner: KI mind. ${r.lapsKI} Runden, Gegner höchstens ${r.lapsOp}, Abflüge KI ${r.slipsKI} / Gegner ${r.slipsOp}, Spurwechsel KI ${r.chKI} / Gegner ${r.chOp} (zufällig), Berührungen ${r.w.bumps}`);

// Bildrate
for (const fps of [30, 10, 5, 2, 1]) {
  r = run({ ...pbase, fps }, 60);
  const msg = `Plan, 1 KI, ${fps} Bild${fps > 1 ? 'er' : ''}/s: ${r.k.lap} Runden, beste ${r.k.best ? r.k.best.toFixed(2) + ' s' : '–'}, Abflüge ${r.slipsKI}, Latenz ${(r.w.ad.lat * 1000).toFixed(0)} ms`;
  ok(fps >= 5 ? r.slipsKI === 0 : r.k.lap >= 1, msg);
}
r = run({ ...pbase, fps: 5, nKI: 3, nOpp: 3 }, 60);
console.log(`INFO Plan, 3 KI + 3 Gegner, 5 Bilder/s: Abflüge KI ${r.slipsKI}, Berührungen ${r.w.bumps}, KI mind. ${r.lapsKI} Runden`);

// Drei Etagen mit Doppelschleife: Autos lange verdeckt, drei Kandidaten übereinander
// Drei Etagen mit Wendel: fast 6 m Tunnel, eine Weiche darin
{
  const tr = K.makeTrack('turm'), V = trueVis('turm'), cov = (s, l) => V.v[l][Math.floor(K.wrap(s, tr.L) / tr.ds / V.step) % V.n] < 0.5;
  const sw = tr.sw[1]; let all = true; for (let d = 0; d <= P.SWL; d += 0.02) for (const l of [0, 1]) if (!cov(sw.s + d, l)) all = false;
  let run0 = 0, best = 0; for (let s = 0; s < 2 * tr.L; s += 0.02) { if (cov(s, 0) && cov(s, 1)) { run0 += 0.02; best = Math.max(best, run0); } else run0 = 0; }
  ok(all && best > 4, `Drei Etagen: längster Tunnel (beide Spuren unsichtbar) ${best.toFixed(1)} m, Weiche bei s=${sw.s.toFixed(2)} ganz verdeckt`);
}
const tbase = { ...base, track: 'turm' };
r = run(tbase, 60);
ok(r.slipsKI === 0 && r.k.lap >= 4 && r.predRms < 0.1, `Drei Etagen, 1 KI: ${r.k.lap} Runden, beste ${r.k.best?.toFixed(2)} s, Abflüge ${r.slipsKI}, bis ${r.hidMax.toFixed(1)} s am Stück unsichtbar, Vorhersage verdeckt ${(r.predRms * 100).toFixed(1)} cm (RMS), max ${(r.predMax * 100).toFixed(0)} cm`);
r = run({ ...tbase, nKI: 5, nOpp: 5, oppSw: 0.5 }, 90);
ok(r.slipsKI === 0 && r.lapsKI >= r.lapsOp && r.laneBad / Math.max(1, r.laneN) < 0.03, `Drei Etagen, 5 KI + 5 Gegner: KI mind. ${r.lapsKI} Runden, Gegner höchstens ${r.lapsOp}, Abflüge KI ${r.slipsKI} / Gegner ${r.slipsOp}, Spurwechsel Gegner ${r.chOp} (auch verdeckt), Spur sichtbarer Gegner falsch in ${(100 * r.laneBad / Math.max(1, r.laneN)).toFixed(1)} %, Vorhersage ${(r.predRms * 100).toFixed(1)} cm (RMS), max ${(r.predMax * 100).toFixed(0)} cm`);
r = run({ ...tbase, nKI: 2, nOpp: 2, noVis: true }, 60);
{ // jede Kameraposition im Regelkreis: andere Winkel, andere verdeckte Stellen
  const res = []; let bad = 0;
  for (const ck of Object.keys(K.CAMS)) {
    const q = run({ ...tbase, nKI: 2, nOpp: 2, cam: ck }, 40);
    res.push(`${ck}: ${q.lapsKI} Rd., ${Math.round(q.visShare * 100)} % unsichtbar, ${q.slipsKI} Abfl.`);
    if (q.slipsKI > 0 || q.lapsKI < 4) bad++;
  }
  ok(bad === 0, `Drei Etagen, 2 KI + 2 Gegner aus allen ${Object.keys(K.CAMS).length} Kamerapositionen: ${res.join(' · ')}`);
}
console.log(`INFO Drei Etagen, 2 + 2 ohne Sichtbarkeitskarte (zum Vergleich): KI mind. ${r.lapsKI} Runden, Abflüge KI ${r.slipsKI}, Vorhersage ${(r.predRms * 100).toFixed(1)} cm (RMS), max ${(r.predMax * 100).toFixed(0)} cm`);

// Doppelacht mit Steilkurve und zwei Brücken
{
  const tr = K.makeTrack('acht'), bmax = Math.max(...Array.from(tr.bk, Math.abs)) * 180 / Math.PI;
  const D = K.vehDyn(K.defaultVeh(0)), prB = K.profile(tr, P.LANE, D.aLim, 0.7, D.vTop, D.tauB, D.wShare);
  const flat = { ...tr, bk: new Float64Array(tr.N) }, prF = K.profile(flat, P.LANE, D.aLim, 0.7, D.vTop, D.tauB, D.wShare);
  let vB = Infinity, vF = Infinity; for (let i = 0; i < tr.N; i++) if (Math.abs(tr.bk[i]) > 0.9 * bmax * Math.PI / 180) { vB = Math.min(vB, prB[i]); vF = Math.min(vF, prF[i]); }
  ok(bmax > 15 && K.topH(tr) > 0.15 && vB > 1.2 * vF, `Doppelacht: Steilkurve ${bmax.toFixed(0)}° geneigt, Außenkante ${(K.topH(tr) * 100).toFixed(0)} cm hoch; KI 1 darf dort ${vB.toFixed(2)} statt ${vF.toFixed(2)} m/s fahren`);
}
const abase = { ...base, track: 'acht' };
r = run(abase, 60);
ok(r.slipsKI === 0 && r.k.lap >= 4 && r.hidden > 0, `Doppelacht, 1 KI: ${r.k.lap} Runden, beste ${r.k.best?.toFixed(2)} s, Abflüge ${r.slipsKI}, ${r.hidden} Bilder verdeckt unter den Brücken, Vorhersage verdeckt ${(r.predRms * 100).toFixed(1)} cm (RMS)`);
r = run({ ...abase, nKI: 5, nOpp: 5, oppSw: 0.5 }, 90);
ok(r.slipsKI === 0 && r.lapsKI >= r.lapsOp && r.predRms < 0.1, `Doppelacht, 5 KI + 5 Gegner: KI mind. ${r.lapsKI} Runden, Gegner höchstens ${r.lapsOp}, Abflüge KI ${r.slipsKI} / Gegner ${r.slipsOp}, Vorhersage verdeckt ${(r.predRms * 100).toFixed(1)} cm (RMS), max ${(r.predMax * 100).toFixed(0)} cm`);
{
  const res = []; let bad = 0;
  for (const ck of Object.keys(K.CAMS)) {
    const q = run({ ...abase, nKI: 2, nOpp: 2, cam: ck }, 40);
    res.push(`${ck}: ${q.lapsKI} Rd., ${Math.round(q.visShare * 100)} % unsichtbar, ${q.slipsKI} Abfl.`);
    if (q.slipsKI > 0 || q.lapsKI < 4) bad++;
  }
  ok(bad === 0, `Doppelacht, 2 KI + 2 Gegner aus allen ${Object.keys(K.CAMS).length} Kamerapositionen: ${res.join(' · ')}`);
}

// NASCAR-Tri-Oval: zwei Steilkurven Radius 2, flache Spitze, viele Autos dicht beieinander
{
  const tr = K.makeTrack('nascar'), bmax = Math.max(...Array.from(tr.bk, Math.abs)) * 180 / Math.PI;
  const D = K.vehDyn(K.defaultVeh(0)), prB = K.profile(tr, P.LANE, D.aLim, 0.7, D.vTop, D.tauB, D.wShare);
  const flat = { ...tr, bk: new Float64Array(tr.N) }, prF = K.profile(flat, P.LANE, D.aLim, 0.7, D.vTop, D.tauB, D.wShare);
  let vB = Infinity, vF = Infinity, nB = 0; for (let i = 0; i < tr.N; i++) if (Math.abs(tr.bk[i]) > 0.9 * bmax * Math.PI / 180) { nB++; vB = Math.min(vB, prB[i]); vF = Math.min(vF, prF[i]); }
  ok(bmax > 15 && nB * tr.ds > 2 * 1.2 && vB > 1.15 * vF, `NASCAR: zwei Steilkurven ${bmax.toFixed(0)}° geneigt (zusammen ${(nB * tr.ds).toFixed(2)} m), Außenkante ${(K.topH(tr) * 100).toFixed(0)} cm hoch; KI 1 darf dort ${vB.toFixed(2)} statt ${vF.toFixed(2)} m/s fahren`);
}
const nbase = { ...base, track: 'nascar' };
r = run(nbase, 60);
ok(r.slipsKI === 0 && r.k.lap >= 8, `NASCAR, 1 KI: ${r.k.lap} Runden, beste ${r.k.best?.toFixed(2)} s, Abflüge ${r.slipsKI}`);
r = run({ ...nbase, nKI: 5, nOpp: 5, oppSw: 0.5 }, 90);
ok(r.slipsKI === 0 && r.lapsKI >= r.lapsOp && r.predRms < 0.1, `NASCAR, 5 KI + 5 Gegner: KI mind. ${r.lapsKI} Runden, Gegner höchstens ${r.lapsOp}, Abflüge KI ${r.slipsKI} / Gegner ${r.slipsOp}, Vorhersage verdeckt ${(r.predRms * 100).toFixed(1)} cm (RMS), max ${(r.predMax * 100).toFixed(0)} cm`);
{
  const res = []; let bad = 0;
  for (const ck of Object.keys(K.CAMS)) {
    const q = run({ ...nbase, nKI: 2, nOpp: 2, cam: ck }, 40);
    res.push(`${ck}: ${q.lapsKI} Rd., ${Math.round(q.visShare * 100)} % unsichtbar, ${q.slipsKI} Abfl.`);
    if (q.slipsKI > 0 || q.lapsKI < 6) bad++;
  }
  ok(bad === 0, `NASCAR, 2 KI + 2 Gegner aus allen ${Object.keys(K.CAMS).length} Kamerapositionen: ${res.join(' · ')}`);
}

// Nach Plänen: 2,20 × 1,80 m (Acht mit Brücke und ansteigender Steilkurve) und 2,20 × 1,40 m (zwei Ebenen übereinander)
for (const [key, name] of [['plan2', 'Plan 2,20 × 1,80'], ['deck', 'Plan 2,20 × 1,40'], ['aktuell', 'Aktuelle Bahn']]) {
  const pb = { ...base, track: key };
  r = run(pb, 60);
  ok(r.slipsKI === 0 && r.k.lap >= 5 && r.hidden > 0, `${name}, 1 KI: ${r.k.lap} Runden, beste ${r.k.best?.toFixed(2)} s, Abflüge ${r.slipsKI}, ${r.hidden} Bilder verdeckt, Vorhersage verdeckt ${(r.predRms * 100).toFixed(1)} cm (RMS)`);
  r = run({ ...pb, nKI: 5, nOpp: 5, oppSw: 0.5 }, 90);
  // ohne Weiche (Plan 2,20 × 1,40) kann die KI nicht überholen: hinter einem langsamen Gegner bleibt sie es auch
  const swN = K.TRACKS[key].switches.length;
  ok(r.slipsKI === 0 && (!swN || r.lapsKI >= r.lapsOp) && r.predRms < 0.1, `${name}, 5 KI + 5 Gegner${swN ? '' : ' (keine Weiche, kein Überholen)'}: KI mind. ${r.lapsKI} Runden, Gegner höchstens ${r.lapsOp}, Abflüge KI ${r.slipsKI} / Gegner ${r.slipsOp}, Vorhersage verdeckt ${(r.predRms * 100).toFixed(1)} cm (RMS), max ${(r.predMax * 100).toFixed(0)} cm`);
  const res = []; let bad = 0;
  for (const ck of Object.keys(K.CAMS)) {
    const q = run({ ...pb, nKI: 2, nOpp: 2, cam: ck }, 40);
    res.push(`${ck}: ${q.lapsKI} Rd., ${Math.round(q.visShare * 100)} % unsichtbar, ${q.slipsKI} Abfl., Vorh. ${(q.predRms * 100).toFixed(1)} cm`);
    if (q.slipsKI > 0 || q.lapsKI < 3 || q.predRms > 0.15) bad++;
  }
  ok(bad === 0, `${name}, 2 KI + 2 Gegner aus allen ${Object.keys(K.CAMS).length} Kamerapositionen: ${res.join(' · ')}`);
}

// Streuung ab Werk: jedes Auto anders
{
  const lim = Array.from({ length: 10 }, (_, c) => K.vehDyn(K.defaultVeh(c)).aSlide), mn = Math.min(...lim), mx = Math.max(...lim);
  const r = run({ ...base, nKI: 5, nOpp: 0 }, 40), best = r.ki.map(c => c.best || 99), spread = Math.max(...best) - Math.min(...best);
  ok(mx / mn > 1.5 && r.slipsKI === 0 && spread > 0.2, `Streuung ab Werk: Heck bricht je nach Auto ab ${mn.toFixed(1)} bis ${mx.toFixed(1)} m/s² aus; 5 KI-Autos, beste Runden ${best.map(b => b.toFixed(2)).join(' / ')} s, Abflüge ${r.slipsKI}`);
}

// ---------- 4b. Fahrverhalten: Heck, Kielanschlag, Kippen, verschiedene Autos ----------
{
  for (const r0 of [0.3, 0.5]) K.TRACKS['kreis' + r0] = { name: 'Kreis', table: [2, 2], layout: [{ r: r0, deg: 360 }], switches: [], ramps: [] };
  // Auto mit festem Tempo auf einem Kreis (innere Spur): was passiert bei welcher Querbeschleunigung?
  const circle = (veh, a, r0 = 0.5, secs = 3) => { const v = Math.sqrt(a * (r0 - P.LANE)), w = K.makeWorld('kreis' + r0, 0, 0);
    const vv = { ...veh, vTop: Math.max(veh.vTop, v + 0.01), ver: Math.random() }, c = K.makeCar('X', 'gegner', 3, 0, 0, 'x', vv); w.cars = [c];
    const S = { oppGas: v / vv.vTop * 15, oppSw: 0 }; let bm = 0; c.v = 1;
    while (w.t < secs && !c.off) { K.stepWorld(w, 0.001, S); bm = Math.max(bm, Math.abs(c.beta)); }
    return { c, bm: bm * 180 / Math.PI }; };
  const ref = K.serieVeh(3), D = K.vehDyn(ref);
  const lo = circle(ref, 0.9 * D.aSlide), mid = circle(ref, 1.5 * D.aSlide), hi = circle(ref, 2.4 * D.aSlide);
  ok(lo.c.slides === 0 && mid.c.slides > 0 && !mid.c.off && mid.c.knocks > 0 && hi.c.off,
    `GT3 mit Magnet, Heck bricht aus ab ${D.aSlide.toFixed(1)} m/s²: bei 90 % ruhig; bei 150 % ${mid.c.slides}-mal ausgebrochen, bis ${mid.bm.toFixed(0)}°, ${mid.c.knocks}-mal am Kielanschlag zurück in die Spur; bei 240 % raus (${hi.c.offWhy})`);
  const lead = { ...K.serieVeh(3), mag: 0, lead: 0.02, ver: 1 }, DL = K.vehDyn(lead), q = circle(lead, D.aSlide);
  ok(DL.aSlide < 0.7 * D.aSlide && q.c.slides > 0, `Blei statt Magnet: Heck schon ab ${DL.aSlide.toFixed(1)} m/s², bei ${D.aSlide.toFixed(1)} m/s² ${q.c.off ? 'raus (' + q.c.offWhy + ')' : 'ausgebrochen bis ' + q.bm.toFixed(0) + '°'}`);
  const tall = { ...K.serieVeh(6), h: 0.035, mag: 0, mu: 0.9, ver: 2 }, DT = K.vehDyn(tall), qt = circle(tall, 1.15 * DT.aTip);
  ok(DT.aTip < DT.aSlide && qt.c.offWhy === 'gekippt', `Hohes Auto ohne Magnet mit Silikonreifen: kippt ab ${DT.aTip.toFixed(1)} m/s² (vor dem Rutschen bei ${DT.aSlide.toFixed(1)}), Test: ${qt.c.offWhy}`);
  // Steilkurve (Kreis mit 20° Neigung): dasselbe Tempo, das flach weit über der Grenze liegt, hält das Auto ruhig;
  // im Stand (Rennen gestoppt) rutscht und kippt es nicht nach innen
  K.TRACKS.steil03 = { name: 'Steilkreis', table: [2, 2], layout: [{ r: 0.3, deg: 360 }], switches: [], ramps: [], bank: [{ seg: 0, deg: 20, ramp: 0 }] };
  const bankC = (veh, a, secs = 3) => { const v = Math.sqrt(a * (0.3 - P.LANE)), w = K.makeWorld('steil03', 0, 0);
    const vv = { ...veh, vTop: Math.max(veh.vTop, v + 0.01), ver: Math.random() }, c = K.makeCar('X', 'gegner', 3, 0, 0, 'x', vv); w.cars = [c];
    const S = { oppGas: v / vv.vTop * 15, oppSw: 0 }; c.v = v;
    while (w.t < secs && !c.off) K.stepWorld(w, 0.001, S);
    return c; };
  const fl = circle(ref, 1.4 * D.aSlide, 0.3), bk = bankC(ref, 1.4 * D.aSlide), st = bankC(ref, 0);
  ok((fl.c.slides > 0 || fl.c.off) && bk.slides === 0 && !bk.off && st.slides === 0 && !st.off,
    `Steilkurve 20°: bei ${(1.4 * D.aSlide).toFixed(1)} m/s² flach ${fl.c.off ? 'raus (' + fl.c.offWhy + ')' : fl.c.slides + '-mal ausgebrochen'}, überhöht ruhig; im Stand bleibt das Auto in der Spur`);
  // Die KI fährt jedes Auto an seiner eigenen Grenze
  const kinds = [['Serie mit Magnet', () => K.serieVeh(3)], ['Blei statt Magnet', c => ({ ...K.serieVeh(c), mag: 0, lead: 0.02 })],
    ['abgefahrene Reifen', c => ({ ...K.serieVeh(c), mu: 0.45 })], ['hohes Auto, kippt', c => ({ ...K.serieVeh(c), h: 0.035, mag: 0, mu: 0.9 })]];
  const laps = [];
  for (const [name, vf] of kinds) {
    const q2 = run({ ...base, vehOf: vf }, 40);
    laps.push(q2.k.best);
    ok(q2.slipsKI === 0 && q2.k.lap >= 3, `KI mit „${name}“ (Grenze ${K.vehDyn(q2.k.veh).aLim.toFixed(1)} m/s²): beste Runde ${q2.k.best?.toFixed(2)} s, Abflüge ${q2.slipsKI}, Heck ausgebrochen ${q2.slidesKI}-mal`);
  }
  ok(laps[1] > laps[0] && laps[2] > laps[0], `Weniger Haftung, langsamere Runde: ${laps.map(x => x?.toFixed(2)).join(' / ')} s`);
}

// ---------- 5. Failsafe: keine Befehle mehr → nach 100 ms Gas 0 ----------
{
  const w = K.makeWorld('kurs', 1, 0), S = { ...base };
  w.q.push({ tCap: 0, tAvail: 0, tDecide: 0, tArr: 0.01, cmds: { K1: { gas: 12, btn: false } } });
  let tOff = null;
  while (w.t < 0.5) { K.stepWorld(w, 0.001, S); if (tOff === null && w.t > 0.02 && !(w.ad.out.K1 && w.ad.out.K1.gas)) tOff = w.t; }
  ok(tOff !== null && tOff > 0.1 && tOff < 0.13, `Failsafe greift nach ${(tOff * 1000).toFixed(0)} ms`);
}
// ---------- 6. Rennleitung: Abflug und Unfall im Kamerabild erkennen, Rennen stoppen, Ampel ----------
// Die Rennleitung kennt nur Messungen, Vorhersage und Sichtbarkeitskarte; die Wahrheit (w.crashes, w.accLog) dient
// nur zur Bewertung. Abflüge, die die Kamera nicht sehen kann (im Tunnel), zählen extra.
{
  const RL = { ...base, rl: true, unfall: true };
  // a) normale Rennen: kein Fehlalarm, auch mit vielen Autos, wenig Bildern und schrägen Kameras
  const quiet = [['plan', 5, 5, 60, null, 60], ['turm', 5, 5, 60, null, 60], ['kurs', 3, 3, 10, null, 60], ['turm', 2, 2, 60, 'hinten', 40], ['turm', 2, 2, 60, 'seite', 40], ['turm', 3, 3, 10, null, 60],
    ['acht', 3, 3, 60, null, 60], ['acht', 2, 2, 60, 'seite', 40], ['acht', 2, 2, 60, 'flach', 40],
    ['nascar', 5, 5, 60, null, 60], ['nascar', 3, 3, 10, 'ecke', 40],
    ['plan2', 5, 5, 60, null, 60], ['plan2', 2, 2, 60, 'seite', 40], ['deck', 5, 5, 60, null, 60], ['deck', 3, 3, 10, 'ecke', 40],
    ['aktuell', 5, 5, 60, null, 60], ['aktuell', 2, 2, 60, 'seite', 40]];
  let fa = 0, runs = [];
  for (const [track, nKI, nOpp, fps, cam, secs] of quiet) {
    const q = run({ ...RL, track, nKI, nOpp, fps, cam: cam || undefined }, secs);
    fa += q.rl.falseAlarms; runs.push(`${track} ${nKI}+${nOpp}${cam ? ' ' + cam : ''} ${fps}/s: ${q.rl.falseAlarms}`);
  }
  ok(fa === 0, `Rennleitung, normale Rennen (KI 85 %, Gegner wechseln zufällig): Fehlalarme ${runs.join(', ')}`);
  // b) erzwungene Abflüge (Risiko 150–160 %, Gegner zu schnell): erkennen, stoppen, nach dem Einsetzen per Ampel weiter
  let det = 0, all = 0, cov = 0, mis = 0, fal = 0, lat = [], stops = 0, resumed = 0, wpen = 0, stuck = 0;
  for (const [track, nKI, nOpp, risk, oppGas, secs] of [['kurs', 2, 4, 1.2, 9, 90], ['turm', 2, 2, 1.6, 6, 90], ['plan', 2, 2, 1.5, 10, 60], ['acht', 2, 2, 1.6, 10, 60], ['nascar', 2, 3, 1.6, 10, 60], ['plan2', 2, 2, 1.6, 10, 60], ['deck', 2, 2, 1.6, 10, 60], ['aktuell', 2, 2, 1.6, 10, 60]]) {
    const q = run({ ...RL, track, nKI, nOpp, risk, oppGas, oppSw: 0.5 }, secs), r = q.rl;
    det += r.detected; all += r.crashes; cov += r.covered; mis += r.missed; fal += r.falseAlarms; if (r.latMean) lat.push(r.latMax);
    stops += r.stops; resumed += q.b.rl.stops.filter(x => x.tGo).length; wpen += r.wrongPen;
    stuck += q.b.rl.stops.filter(x => !x.tGo && x.t < secs - 10).length; // länger als Einsetzen + Ampel und trotzdem nicht weiter
  }
  ok(wpen === 0 && fal === 0 && det >= 0.9 * (all - cov) && Math.max(...lat) < 0.6 && stuck === 0,
    `Rennleitung, erzwungene Abflüge: ${all} Abflüge, ${det} einzeln erkannt (spätestens nach ${Math.max(...lat).toFixed(2)} s), ${cov} lagen im ohnehin gestoppten Rennen, ${mis} nicht bemerkt (im Tunnel), Fehlalarme ${fal}, Strafpunkte ohne Unfall ${wpen}; ${stops} Stopps, ${resumed} per Ampel wieder gestartet, ${stops - resumed - stuck} liefen bei Testende noch, ${stuck} hängen`);
  // c) Unfälle: Schuld richtig verteilt
  const same = () => K.serieVeh(3);
  const side = (swI, dist) => w => { const sw = w.tr.sw[swI], [a, b] = w.cars.filter(c => c.kind === 'gegner');
    for (const [c, lane] of [[a, 0], [b, 1]]) { c.lane = lane; c.o = K.laneOff(lane); c.s = K.wrap(sw.s - dist, w.tr.L); } };
  const rear = gap => w => { const [a, b] = w.cars.filter(c => c.kind === 'gegner'); a.lane = b.lane = 0; a.o = b.o = K.laneOff(0); b.s = K.wrap(a.s - gap, w.tr.L); };
  const SC = [
    ['kurs, Weiche, G1 zieht', { track: 'kurs', nKI: 0, oppGas: 8, oppSwBy: { G1: 1, G2: 0 }, setup: side(1, 1.2) }],
    ['kurs, Weiche, G2 zieht', { track: 'kurs', nKI: 0, oppGas: 8, oppSwBy: { G1: 0, G2: 1 }, setup: side(1, 1.2) }],
    ['plan, Weiche, G2 zieht', { track: 'plan', nKI: 0, oppGas: 7, oppSwBy: { G1: 0, G2: 1 }, setup: side(0, 0.5) }],
    ['kurs, Auffahren stark', { track: 'kurs', nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 13 }, setup: rear(0.8) }],
    ['kurs, Auffahren mittel', { track: 'kurs', nKI: 0, oppSw: 0, oppGasBy: { G1: 5, G2: 10 }, setup: rear(0.8) }],
    ['plan, Auffahren mit 2 KI', { track: 'plan', nKI: 2, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['turm, Auffahren', { track: 'turm', nKI: 1, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['acht, Weiche, G1 zieht', { track: 'acht', nKI: 0, oppGas: 7, oppSwBy: { G1: 1, G2: 0 }, setup: side(1, 0.5) }],
    ['acht, Auffahren', { track: 'acht', nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['nascar, Weiche, G2 zieht', { track: 'nascar', nKI: 0, oppGas: 7, oppSwBy: { G1: 0, G2: 1 }, setup: side(1, 0.5) }],
    ['nascar, Auffahren', { track: 'nascar', nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['plan2, Weiche, G1 zieht', { track: 'plan2', nKI: 0, oppGas: 7, oppSwBy: { G1: 1, G2: 0 }, setup: side(0, 0.3) }],
    ['plan2, Auffahren', { track: 'plan2', nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['deck, Auffahren', { track: 'deck', nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['aktuell, Weiche auf der Brücke, G2 zieht', { track: 'aktuell', nKI: 0, oppGas: 7, oppSwBy: { G1: 0, G2: 1 }, setup: side(1, 0.5) }],
    ['aktuell, Auffahren', { track: 'aktuell', nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
  ];
  let good = 0, out = [];
  for (const [n, c] of SC) {
    const q = run({ ...RL, nOpp: 2, vehOf: same, ...c }, 6), r = q.rl, a = r.accLog[0], inc = q.b.rl.incidents[0];
    const fine = a && inc && r.blameOk === 1 && r.wrongPen === 0 && q.b.rl.pen[a.culprit] === 1;
    if (fine) good++;
    out.push(`${n}: ${inc ? inc.kind + ', Strafpunkt ' + (inc.culprit || '–') : 'nichts erkannt'}${fine ? '' : ' (wahr: ' + (a ? a.kind + ' ' + a.culprit : 'kein Unfall') + ')'}`);
  }
  ok(good === SC.length, `Unfälle, Schuld aus dem Kamerabild: ${good} von ${SC.length} richtig. ${out.join('; ')}`);
  // Weiche im Tunnel: die Kamera sieht den Unfall nicht, also kein Strafpunkt (ehrlich „unklar“ statt geraten)
  const qt = run({ ...RL, track: 'turm', nKI: 0, nOpp: 2, vehOf: same, oppGas: 7, oppSwBy: { G1: 1, G2: 0 }, setup: side(1, 0.5) }, 8);
  ok(qt.rl.accidents === 1 && Object.keys(qt.b.rl.pen).length === 0, `Unfall in der Tunnelweiche (turm): erkannt als ${qt.b.rl.incidents.map(x => x.kind).join(', ') || 'nichts'}, Strafpunkte ${JSON.stringify(qt.b.rl.pen)}`);
  // d) Spieler am Tastaturregler, zu schnell: fliegt ab, Rennen stoppt
  const qp = run({ ...RL, track: 'kurs', nKI: 1, nOpp: 1, player: true, plGas: 15, risk: 0.85 }, 20);
  const pc = qp.w.cars.find(c => c.player);
  ok(pc && pc.slips > 0 && qp.rl.detected >= 1 && qp.rl.falseAlarms === 0, `Spieler mit Vollgas: ${pc && pc.slips} Abflüge, ${qp.rl.detected} erkannt, Fehlalarme ${qp.rl.falseAlarms}`);
}
// e) Control Unit: Stopp schaltet den Fahrstrom ab, die Ampel zählt fünf Lichter im Sekundentakt, dann Strom an
{
  const w = K.makeWorld('kurs', 0, 1), S = { ...base, oppGas: 8 };
  while (w.t < 2) K.stepWorld(w, 0.001, S);
  K.cuSend(w, 'stop', w.t); const t0 = w.t;
  while (w.t < t0 + 1.5) K.stepWorld(w, 0.001, S);
  w.cars[0].lapStart = 1.0; const v0 = w.cars[0].v, lap0 = w.cars[0].lapStart;
  K.cuSend(w, 'start', w.t); const t1 = w.t, seen = [];
  while (w.cu.lights || !w.cu.power) { K.stepWorld(w, 0.001, S); if (w.cu.lights && seen[seen.length - 1] !== w.cu.lights) seen.push(w.cu.lights); }
  const tGo = w.t - t1 - P.CU_LAT;
  ok(v0 < 0.05 && seen.join('') === '12345' && tGo > 5 && tGo < 6 && w.cars[0].lapStart > lap0, `Control Unit: Stopp → Auto steht (${v0.toFixed(2)} m/s), Ampel ${seen.join('-')}, Start nach ${tGo.toFixed(2)} s, Standzeit zählt nicht zur Runde`);
}
// ---------- 7. Boxengasse und Tankmodus (aktuelle Bahn) ----------
{
  // a) Lage: Boxenspur 30356 neben Spur 1 der unteren Geraden, Einfahrt und Ausfahrt als S-Kurve, Fahrbahn dort breiter
  const tr = K.makeTrack('aktuell'), q = tr.pit;
  let dmin = Infinity, n = 0;
  for (let i = 0; i < tr.N; i++) { if (tr.wR[i] <= 0 && tr.wL[i] <= 0) continue; n++;
    const sg = tr.wR[i] > 0 ? 1 : -1, o = sg * (P.HALF + 0.03 + (sg > 0 ? tr.wR[i] : tr.wL[i])), x = tr.x[i] - tr.tz[i] * o, z = tr.z[i] + tr.tx[i] * o;
    for (let j = 0; j < tr.N; j += 2) { if (Math.min(Math.abs(i - j), tr.N - Math.abs(i - j)) * tr.ds < 0.6 || Math.abs(tr.h[i] - tr.h[j]) >= 0.06) continue;
      dmin = Math.min(dmin, Math.hypot(x - tr.x[j], z - tr.z[j]) - P.HALF - 0.03); } }
  const os = [q.a, q.b, q.box, q.c, q.d].map(s => K.pitO(tr, s));
  ok(n > 0 && dmin > 0 && Math.abs(os[0] - K.laneOff(q.lane)) < 1e-9 && Math.abs(os[4] - K.laneOff(q.lane)) < 1e-9 && os.slice(1, 4).every(o => Math.abs(o - q.o) < 1e-9) && Math.abs(q.d - q.a - 1.028) < 0.01,
    `Boxengasse: ${(q.d - q.a).toFixed(2)} m neben Spur ${q.lane + 1}, Boxenspur ${(q.o * 100).toFixed(0)} cm neben der Bahnmitte, Ein- und Ausfahrt je ${((q.b - q.a) * 100).toFixed(0)} cm, ` +
    `Rand der Boxengasse mindestens ${(dmin * 100).toFixed(1)} cm von anderen Teilen`);
  // b) Mechanik: Gegner mit fast leerem Tank fährt hinein, hält an der Tankstelle, tankt voll, fährt hinaus; ohne Tankmodus nicht
  const res = [];
  for (const tank of [true, false]) {
    K.seed(42); const w = K.makeWorld('aktuell', 0, 2), S = { ...base, oppGas: 6, oppSw: 0, tank };
    const [g1, g2] = w.cars; g1.fuel = g1.fuelMin = 2; g1.lane = g2.lane = 0; g1.o = g2.o = K.laneOff(0);
    let stand = 0, fuel0 = null;
    while (w.t < 40) { K.stepWorld(w, 0.001, S); if (g1.pit && g1.v < 0.05) { stand += 0.001; if (fuel0 === null) fuel0 = g1.fuel; } }
    res.push({ tank, pits: g1.pits, fuel: g1.fuel, fuel0, empty: g1.empty, stand, g2: g2.pits, laps: g1.lap });
  }
  const [rt, rn] = res;
  ok(rt.pits === 1 && rt.fuel > 10 && rt.empty === 0 && rt.stand > 3 && rt.stand < 7 && rt.g2 === 0 && rt.laps >= 3 && rn.pits === 0 && rn.fuel === 2,
    `Tankmodus: Gegner mit Tank 2/15 fährt in die Boxengasse, steht ${rt.stand.toFixed(1)} s an der Tankstelle (Tank ${rt.fuel0.toFixed(1)} → 15), danach noch ${rt.fuel.toFixed(1)}/15; ` +
    `Gegner mit vollem Tank fährt vorbei (${rt.g2} Stopps); ohne Tankmodus kein Stopp und kein Verbrauch (${rn.pits} Stopps, Tank ${rn.fuel})`);
  // c) Rennen im Tankmodus: Tanks gestaffelt fast leer, alle müssen an die Box (höchstens zwei passen hinein).
  //    Die KI liest Tankstand und Boxenstatus verzögert von der CU, wechselt zur Spur der Boxengasse, fährt nicht in die volle
  //    Box und fädelt an der Ausfahrt erst ein, wenn die Spur frei ist. Kein leerer Tank, kein Abflug, kein Fehlalarm.
  const low = w => { let i = 0, j = 0; for (const c of w.cars) c.fuel = c.fuelMin = c.kind === 'ki' ? 4 + 2 * i++ : 3 + 2 * j++; };
  const out = []; let bad = 0;
  for (const [nKI, nOpp, cam, unfall, secs] of [[5, 5, null, false, 100], [2, 2, 'seite', true, 80], [3, 3, 'ecke', true, 80], [5, 5, null, true, 100]]) {
    const r = run({ ...base, track: 'aktuell', nKI, nOpp, cam: cam || undefined, tank: true, rl: true, unfall, oppSw: 0.5, setup: low }, secs), qq = r.rl;
    const kiAcc = qq.accLog.filter(a => a.culprit && a.culprit[0] === 'K').length, empty = r.ki.reduce((a, c) => a + c.empty, 0);
    const ownSlips = r.w.crashes.filter(c => c.id[0] === 'K' && c.why !== 'Unfall').length; // Abflüge ohne Unfall (Unfälle: Schuld siehe kiAcc)
    if (!r.ki.every(c => c.pits >= 1) || empty > 0 || ownSlips > 0 || kiAcc > 0 || qq.falseAlarms > 0 || qq.wrongPen > 0) bad++;
    out.push(`${nKI}+${nOpp}${cam ? ' ' + cam : ''}${unfall ? ' mit Unfällen' : ''}: Stopps KI ${r.ki.map(c => c.pits).join('/')}, Gegner ${r.op.map(c => c.pits).join('/')}, ` +
      `KI-Tank mind. ${Math.min(...r.ki.map(c => c.fuelMin)).toFixed(1)}, leer ${empty.toFixed(1)} s, Abflüge KI ${r.slipsKI}${unfall ? ' (Unfälle ' + qq.accLog.length + ', KI schuld ' + kiAcc + ')' : ''}, Fehlalarme ${qq.falseAlarms}`);
  }
  ok(bad === 0, `Rennen im Tankmodus: ${out.join(' · ')}`);
  // d) Unfall an der Boxenausfahrt: Der Spieler fährt aus der Box, während ein Gegner auf der Spur kommt → Strafpunkt für den Spieler
  const RL = { ...base, rl: true, unfall: true, tank: true };
  const exitSetup = gap => w => { const [a, b] = w.cars, p = w.tr.pit; a.pit = true; a.lane = 0; a.s = p.box; a.o = p.o; a.v = 0;
    b.lane = 0; b.o = K.laneOff(0); b.s = K.wrap(p.box - gap, w.tr.L); };
  const qe = run({ ...RL, track: 'aktuell', nKI: 0, nOpp: 2, player: true, plGas: 7, oppSw: 0, oppGasBy: { G2: 8 }, vehOf: () => K.serieVeh(3), setup: exitSetup(0.05) }, 6);
  const ie = qe.b.rl.incidents[0];
  ok(ie && ie.culprit === 'G1' && /Boxenausfahrt/.test(ie.text) && qe.rl.blameOk === 1 && qe.rl.wrongPen === 0, `Unfall an der Boxenausfahrt: ${ie ? ie.text : 'nichts erkannt'}`);
  // e) KI steht in der Box, ein Gegner kommt auf der Spur: Die KI wartet an der Ausfahrt und fädelt dahinter ein
  const ok2 = [];
  for (const gap of [0.05, 0.3, 0.6, 1.0]) {
    const qk = run({ ...RL, track: 'aktuell', nKI: 1, nOpp: 1, oppSw: 0, oppGasBy: { G1: 7 }, vehOf: () => K.serieVeh(3), setup: exitSetup(gap) }, 8);
    ok2.push(qk.rl.accLog.length === 0 && qk.ki[0].slips === 0 && !qk.ki[0].pit && qk.rl.falseAlarms === 0);
  }
  ok(ok2.every(Boolean), `KI in der Box, Gegner kommt auf Spur 1 (Abstand 5, 30, 60, 100 cm): ${ok2.filter(Boolean).length} von ${ok2.length} ohne Unfall eingefädelt`);
}
console.log(fail ? `\n${fail} Fehler` : '\nAlle Tests bestanden');
process.exit(fail ? 1 : 0);
