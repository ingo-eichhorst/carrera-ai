// Bildtests mit bunten Autos:  node sim/test_bild.js
// Ein einfacher Software-Renderer malt die Lackierungen (Dach, Seiten, Kabine) auf ein Bahnbild.
// Geprüft wird die ganze Bildkette: Vordergrund, Flecken, Aussehen, Zuordnung zu den Autos.
'use strict';
const K = require('./kern.js');
const P = K.P;
let fail = 0;
const ok = (cond, msg) => { console.log((cond ? 'OK   ' : 'FEHLER ') + msg); if (!cond) fail++; };
const quick = process.argv.includes('--schnell');

// Lochkamera mit Tiefe
function pinhole(pos, look, fovDeg, W, H) {
  const sub = (a, b) => a.map((v, i) => v - b[i]), dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const nrm = a => { const l = Math.hypot(...a); return a.map(v => v / l); };
  const f = nrm(sub(look, pos)), r = nrm(cross(f, [0, 1, 0])), u = cross(r, f), fl = H / 2 / Math.tan(fovDeg * Math.PI / 360);
  const pj = (X, Y, Z) => { const d = [X - pos[0], Y - pos[1], Z - pos[2]], zc = dot(d, f); return [W / 2 + fl * dot(d, r) / zc, H / 2 - fl * dot(d, u) / zc, zc]; };
  pj.pos = pos;
  // dieselbe Lage im Format des Kerns (für Sensorwerte und die wahre Sichtbarkeit)
  pj.q = { pos, yaw: Math.atan2(f[0], -f[2]), pitch: Math.asin(-f[1]), roll: 0, fov: fovDeg * Math.PI / 180 };
  return pj;
}
const RES = { '360p': [640, 360], '480p': [854, 480], '720p': [1280, 720], '1080p': [1920, 1080] };

// Bahn ohne Autos: Asphalt, helle Ränder und Linien, Tisch
function background(tr, pj, W, H) {
  const img = new Uint8ClampedArray(W * H * 4);
  for (let i = 0; i < W * H; i++) img.set([107, 99, 88, 255], i * 4);
  // Kanten fest oder je Punkt (Boxengasse: dort ist die Fahrbahn auf ihrer Seite breiter)
  const paint = (O0, O1, rgb, step) => {
    for (let i = 0; i < tr.N; i++) { const o0 = typeof O0 === 'number' ? O0 : O0(i), o1 = typeof O1 === 'number' ? O1 : O1(i);
      for (let o = o0; o <= o1; o += step) {
        const [u, v] = pj(...K.lanePt(tr, i, o, 0.002)), x = Math.round(u), y = Math.round(v);
        if (x >= 0 && y >= 0 && x < W && y < H) img.set(rgb, (y * W + x) * 4);
      } }
  };
  const st = 0.0025 * 854 / W, R = d => i => P.HALF + tr.wR[i] + d, L = d => i => -P.HALF - tr.wL[i] - d;
  paint(L(0), R(0), [43, 45, 50, 255], st);
  paint(R(0), R(0.03), [191, 195, 200, 255], st); paint(L(0.03), L(0), [191, 195, 200, 255], st);
  paint(R(-0.011), R(-0.006), [242, 242, 242, 255], st); paint(L(-0.006), L(-0.011), [242, 242, 242, 255], st);
  return img;
}
let ns = 12345; const nr = () => { ns = (ns * 1103515245 + 12345) & 0x7fffffff; return ns / 0x7fffffff; };
const NOISE = new Int8Array(1 << 20).map(() => Math.round((nr() + nr() - 1) * 14));

// Auto als Punktwolke auf Dach, Seiten und Kabine; z-Puffer; id-Puffer für die Wahrheit
function drawCar(img, zb, idb, W, H, pj, tr, car, id) {
  // Lage wie in der 3D-Szene: Spurwechsel und ausbrechendes Heck drehen das Auto
  // abgeflogene Autos liegen neben der Bahn (Lage aus der Simulation, Höhe absolut)
  const liv = K.LIVERIES[car.cls], B = K.BODY, p = K.pose(tr, { s: car.s, o: car.o, lc: car.lc || null, beta: car.beta || 0, off: car.off || null });
  const a = car.off ? { h: p.y } : K.at(tr, car.s);
  // in der Steilkurve um die Längsachse geneigt (Querachse fällt zur Innenseite, Hochachse lehnt nach innen)
  const cx = p.x, cz = p.z, fx = Math.cos(p.yaw), fz = Math.sin(p.yaw), lx = -fz, lz = fx, rb = car.off ? 0 : p.roll || 0, cb = Math.cos(rb), sb = Math.sin(rb);
  const y0 = car.off ? a.h : p.y;
  const put = (al, la, y, col, shade) => {
    const q = la * cb + y * sb, X = cx + fx * al + lx * q, Z = cz + fz * al + lz * q, [u, v, d] = pj(X, y0 - la * sb + y * cb, Z);
    const x = Math.round(u - 0.5), yy = Math.round(v - 0.5);
    if (x < 0 || yy < 0 || x >= W || yy >= H) return;
    const i = yy * W + x; if (d >= zb[i]) return;
    zb[i] = d; idb[i] = id;
    img[i * 4] = ((col >> 16) & 255) * shade; img[i * 4 + 1] = ((col >> 8) & 255) * shade; img[i * 4 + 2] = (col & 255) * shade;
  };
  const st = Math.min(0.0015, 0.0015 * 854 / W * 1.4);
  for (let al = -B.len / 2; al <= B.len / 2; al += st) {
    const u = al / B.len + 0.5;
    for (let la = -B.wid / 2; la <= B.wid / 2; la += st) put(al, la, B.y1, K.liveryAt(liv, 'top', u, la / B.wid + 0.5), 1);
    for (const sg of [-1, 1]) for (let y = B.y0; y <= B.y1; y += st) put(al, sg * B.wid / 2, y, K.liveryAt(liv, 'side', u, (y - B.y0) / (B.y1 - B.y0)), 0.78);
  }
  for (let al = -0.033; al <= 0.017; al += st) for (let la = -0.022; la <= 0.022; la += st) put(al, la, 0.0405, al > 0.008 ? 0x16181c : liv.roof, 0.95);
  for (let al = -0.069; al <= -0.055; al += st) for (let la = -0.031; la <= 0.031; la += st) put(al, la, 0.038, liv.wing, 0.9);
}
// Wahrheit: ist das Auto von der wahren Kamera aus verdeckt (Tunnel, höhere Etage davor)?
const hiddenIn = (V, s, o) => K.visAt({ vis: V.visTrue, tr: V.tr }, s, o >= 0 ? 0 : 1) < 0.5;

// Szene je Auflösung: Kamera, Kalibrierung ohne Marken, Hintergrund, Bildbereich
function makeView(key, res) {
  const [W, H] = RES[res], tr = K.makeTrack(key);
  const pj = { plan: () => pinhole([0, 1.25, 1.55], [0, 0, 0.1], 54, W, H), kurs: () => pinhole([0.1, 1.6, 1.9], [0, 0, 0.15], 54, W, H),
    turm: () => pinhole([0, 1.75, 2.0], [0, 0, 0.1], 54, W, H),
    acht: () => { const q = K.placeCamera(tr, 'rand', W, H); return pinhole(q.pos, q.pos.map((v, i) => v + q.f[i]), q.fov * 180 / Math.PI, W, H); },
    nascar: () => { const q = K.placeCamera(tr, 'rand', W, H); return pinhole(q.pos, q.pos.map((v, i) => v + q.f[i]), q.fov * 180 / Math.PI, W, H); },
    plan2: () => { const q = K.placeCamera(tr, 'rand', W, H); return pinhole(q.pos, q.pos.map((v, i) => v + q.f[i]), q.fov * 180 / Math.PI, W, H); },
    deck: () => { const q = K.placeCamera(tr, 'rand', W, H); return pinhole(q.pos, q.pos.map((v, i) => v + q.f[i]), q.fov * 180 / Math.PI, W, H); },
    aktuell: () => { const q = K.placeCamera(tr, 'rand', W, H); return pinhole(q.pos, q.pos.map((v, i) => v + q.f[i]), q.fov * 180 / Math.PI, W, H); } }[key]();
  const bg = background(tr, pj, W, H);
  // Kalibrierung auf einer verkleinerten Kopie, Feinanpassung im vollen Bild; Neigung und Bildwinkel vom Telefon
  const cal = K.calibrateFromTrack(tr, bg, W, H, 'stativ', null, K.sensorHint(pj.q));
  const roi = K.buildRoi(tr, cal.cam, W, H);
  const visTrue = K.buildVis(tr, K.camFromPose(pj.q, W, H), W, H);
  return { key, res, W, H, tr, pj, bg, cal, cam: cal.cam, roi, visTrue, vis: K.buildVis(tr, cal.cam, W, H), img: new Uint8ClampedArray(W * H * 4), zb: new Float32Array(W * H), idb: new Int8Array(W * H),
    fg: new Uint8Array(W * H), lab: new Int32Array(W * H) };
}
function render(V, cars) {
  const { W, H, img, zb, idb, bg } = V;
  img.set(bg); zb.fill(1e9); idb.fill(-1);
  cars.forEach((c, k) => { if (!c.hidden) drawCar(img, zb, idb, W, H, V.pj, V.tr, c, k); });
  const off = (nr() * NOISE.length) | 0;
  for (let i = 0, n = W * H; i < n; i++) { const e = NOISE[(off + i) & (NOISE.length - 1)], p = i * 4; img[p] += e; img[p + 1] += e; img[p + 2] += e; }
}
const truthOf = (V, det) => { const cnt = {}; for (const i of det.pix) { const k = V.idb[i]; if (k >= 0) cnt[k] = (cnt[k] || 0) + 1; }
  let best = -1, bn = 0; for (const k in cnt) if (cnt[k] > bn) { bn = cnt[k]; best = +k; } return bn > det.area * 0.4 ? best : -1; };

// Anlernen: jedes Auto einzeln an jedem Streckenabschnitt in beiden Spuren (hier alle 10 gleichzeitig, weit auseinander)
function enroll(V) {
  const tr = V.tr, T = K.LIVERIES.map(() => Array.from({ length: K.N_SEC }, () => [null, null]));
  for (let shift = 0; shift < K.N_SEC; shift++) for (const lane of [0, 1]) {
    const cars = K.LIVERIES.map((_, j) => { const sec = (shift + j) % K.N_SEC; return { cls: j, s: (sec + 0.5) / K.N_SEC * tr.L, o: K.laneOff(lane), sec }; });
    cars.forEach(c => { c.hidden = hiddenIn(V, c.s, c.o); });
    render(V, cars);
    const dets = K.detectCars(V.img, V.bg, V.roi, V.cam, tr, { fg: V.fg, lab: V.lab });
    for (const d of dets) { const k = truthOf(V, d); if (k >= 0 && !d.split) T[k][cars[k].sec][lane] = d.desc; }
  }
  return T;
}

// ---------- 1. Nur am Aussehen: welches der 10 Autos ist das? ----------
const resList = quick ? ['480p'] : ['360p', '480p', '720p', '1080p'];
const views = {};
for (const res of resList) {
  const t0 = Date.now(), V = views[res] = makeView('plan', res);
  V.T = enroll(V);
  const brain = { tr: V.tr, tmpl: V.T };
  let n = 0, right = 0, area = 0, margin = 0;
  const conf = {};
  K.seed(5);
  for (let rep = 0; rep < 16; rep++) {
    const cars = K.LIVERIES.map((_, j) => ({ cls: j, s: ((j + rep * 0.37 + K.rand() * 0.6) / 10 % 1) * V.tr.L, o: K.laneOff(K.rand() < 0.5 ? 0 : 1) }));
    cars.forEach(c => { c.hidden = hiddenIn(V, c.s, c.o); });
    render(V, cars);
    for (const d of K.detectCars(V.img, V.bg, V.roi, V.cam, V.tr, { fg: V.fg, lab: V.lab })) {
      const k = truthOf(V, d); if (k < 0 || d.split || d.area < 0.5 * area / Math.max(1, n)) continue;
      const cost = K.LIVERIES.map((_, j) => K.appCost(brain, j, d)), best = cost.indexOf(Math.min(...cost));
      const sorted = cost.slice().sort((a, b) => a - b);
      n++; area += d.area; margin += sorted[1] - sorted[0];
      if (best === k) right++; else { const key = [K.LIVERIES[k].short, K.LIVERIES[best].short].join(' → '); conf[key] = (conf[key] || 0) + 1; }
    }
  }
  const top = Object.entries(conf).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, v]) => `${k} ${v}×`).join(', ');
  const numPx = (() => { const a = K.at(V.tr, V.tr.L * 0.3), [u0] = V.pj(a.x, 0.02, a.z), [u1] = V.pj(a.x + 0.012, 0.02, a.z); return Math.abs(u1 - u0); })();
  console.log(`INFO ${res}: nur am Aussehen ${right}/${n} richtig (${(100 * right / n).toFixed(0)} %), Auto im Mittel ${Math.round(area / n)} px, Startnummer ≈ ${numPx.toFixed(1)} px breit, ` +
    `Kalibrierung ${V.cal.rms.toFixed(2)} px · ${top ? 'Verwechslungen: ' + top : 'keine Verwechslung'} (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
  V.appRate = right / n;
}
ok(views['480p'].appRate > 0.85, `480p: Aussehen allein erkennt ${(views['480p'].appRate * 100).toFixed(0)} % der Autos richtig`);

// ---------- 2. Regelkreis mit Bildkette: Verwechslungen gegen die Wahrheit ----------
function runImg(V, S, secs) {
  K.seed(42);
  const w = K.makeWorld(V.key, S.nKI, S.nOpp, S.vehOf); if (S.setup) S.setup(w);
  const b = K.makeBrain(w.tr, S.risk, w.cars);
  b.tmpl = V.T; b.vis = V.vis; w.visT = V.visTrue;
  let nextCap = 0, nextCtl = 0, swaps = 0, pairs = 0, splits = 0, frames = 0, seen = null, swapLog = [];
  const eS = [], eO = [];
  const truthQ = [];
  while (w.t < secs) {
    if (w.t >= nextCap) {
      nextCap += 1 / S.fps;
      const cars = w.cars.map(c => ({ cls: c.cls, s: c.s, o: c.o, lc: c.lc, beta: c.beta, off: c.off && { ...c.off }, hidden: !c.off && hiddenIn(V, c.s, c.o) }));
      render(V, cars);
      const preds = [];
      for (const c of w.cars) { const p = K.predictCar(b, c.id, w.t); if (!p) continue; 
        const [u, v] = K.project(V.cam, ...K.laneAt(K.at(w.tr, p.s), p.o, P.CAR_H)); preds.push({ id: c.id, u, v, s: p.s, lane: p.lane, o: p.o }); }
      const dets = K.detectCars(V.img, V.bg, V.roi, V.cam, w.tr, { fg: V.fg, lab: V.lab, preds });
      dets.forEach(d => { const k = truthOf(V, d); d.truth = k >= 0 ? w.cars[k].id : null; if (k >= 0) { d.ts = w.cars[k].s; d.to = w.cars[k].o; } if (d.split) splits++; });
      K.frame(w, { dets }, w.t, Math.max(0.006, 1 / S.fps - P.READOUT));
      frames++;
    }
    if (w.t >= nextCtl) {
      nextCtl += P.CTRL_DT; K.control(w, b, w.t, S);
      if (b.lastAssign && b.lastAssign !== seen) {
        seen = b.lastAssign;
        for (const pr of seen.pairs) { const d = seen.dets[pr.det]; if (!d.truth) continue; pairs++;
          if (d.truth === pr.id && d.cands.length && !d.split) { const c = d.cands.reduce((a, q) => Math.abs(K.wrapSigned(q.s - d.ts, w.tr.L)) < Math.abs(K.wrapSigned(a.s - d.ts, w.tr.L)) ? q : a);
            const es = K.wrapSigned(c.s - d.ts, w.tr.L); eS.push(es); eO.push(c.o - d.to);
            if (process.env.DBG2 && Math.abs(es) > 0.04) console.log('ERR s', d.ts.toFixed(2), 'es', es.toFixed(3), 'eo', (c.o - d.to).toFixed(3), 'area', d.area, 'nc', d.cands.length, 'id', pr.id); }
          if (d.truth !== pr.id) { swaps++; if (swapLog.length < 4) swapLog.push(`${pr.id}→${d.truth}@${w.t.toFixed(1)}s`);
            if (process.env.DBG3 && (S.nKI === 5 || process.env.DBG3 === 'all') && w.t < (+process.env.TMAX || 1e9)) { const tc = w.cars.find(c => c.id === pr.id), tt = w.cars.find(c => c.id === d.truth);
              console.log('SW', w.t.toFixed(2), pr.id, '<-', d.truth, 'cost', pr.cost.toFixed(1), 'app', pr.app.toFixed(3), 'area', d.area, 'split', d.split ? d.split.join('/') + ' seed ' + d.seed : '-',
                'det s/o', d.cands.map(c => c.s.toFixed(2) + '/' + c.o.toFixed(3)).join(' '), 'true', pr.id, tc.s.toFixed(2), tc.lane, tc.off ? 'OFF' : '', d.truth, tt.s.toFixed(2), tt.lane,
                'f', b.f[pr.id] && b.f[pr.id].s.toFixed(2), b.f[pr.id] && b.f[pr.id].lane); } } }
      }
    }
    K.stepWorld(w, 0.001, S);
  }
  const ki = w.cars.filter(c => c.kind === 'ki');
  const st = a => { const m = a.reduce((x, y) => x + y, 0) / Math.max(1, a.length); return { mean: m, rms: Math.sqrt(a.reduce((x, y) => x + y * y, 0) / Math.max(1, a.length)) }; };
  console.log(`  Lage aus Flecken: längs ${(st(eS).mean * 100).toFixed(1)} cm Mittel / ${(st(eS).rms * 100).toFixed(1)} cm RMS, quer ${(st(eO).mean * 100).toFixed(1)} / ${(st(eO).rms * 100).toFixed(1)} cm, n=${eS.length}`);
  return { w, b, rl: K.rlScore(w, b), swaps, pairs, splits, frames, swapLog, slips: ki.reduce((a, c) => a + c.slips, 0), laps: Math.min(...ki.map(c => c.lap)),
    pits: ki.map(c => c.pits), fuelMin: Math.min(...ki.map(c => c.fuelMin)), empty: ki.reduce((a, c) => a + c.empty, 0) };
}
const base = { mode: 'ki', konst: 8, risk: 0.85, ble: 0.015, drop: false, oppGas: 6, oppSw: 0.4, fps: 30 };
{
  const V = views['480p'];
  // Standard 2 + 2: KI Lancia 14 und Ferrari 1 gegen Lancia 31 und Porsche 14 (ähnliche Paare)
  if (process.env.DBG2) { runImg(V, { ...base, nKI: 1, nOpp: 0 }, 20); process.exit(0); }
  let r = runImg(V, { ...base, nKI: 2, nOpp: 2 }, quick ? 20 : 45);
  ok(r.slips === 0 && r.swaps / Math.max(1, r.pairs) < 0.005, `480p, 2 KI + 2 Gegner mit ähnlichen Lackierungen: ${r.laps} Runden, Abflüge ${r.slips}, Verwechslungen ${r.swaps} von ${r.pairs} Zuordnungen, ${r.splits} geteilte Flecken${r.swapLog.length ? ' (' + r.swapLog.join(', ') + ')' : ''}`);
  r = runImg(V, { ...base, nKI: 5, nOpp: 5 }, quick ? 20 : 45);
  ok(r.slips === 0 && r.swaps / Math.max(1, r.pairs) < 0.01, `480p, 5 KI + 5 Gegner: ${r.laps} Runden, Abflüge ${r.slips}, Verwechslungen ${r.swaps} von ${r.pairs} (${(100 * r.swaps / Math.max(1, r.pairs)).toFixed(2)} %), ${r.splits} geteilte Flecken${r.swapLog.length ? ' (' + r.swapLog.join(', ') + ')' : ''}`);
}

// ---------- 2b. Drei Etagen: viel Überdeckung, Autos übereinander ----------
{
  const V = makeView('turm', '480p'); V.T = enroll(V);
  const r = runImg(V, { ...base, nKI: 5, nOpp: 5 }, quick ? 20 : 45);
  ok(r.slips === 0 && r.swaps / Math.max(1, r.pairs) < 0.01, `Drei Etagen, 480p, 5 KI + 5 Gegner: ${r.laps} Runden, Abflüge ${r.slips}, Verwechslungen ${r.swaps} von ${r.pairs} (${(100 * r.swaps / Math.max(1, r.pairs)).toFixed(2)} %), ${r.splits} geteilte Flecken${r.swapLog.length ? ' (' + r.swapLog.join(', ') + ')' : ''}`);
}

// ---------- 2b'. Doppelacht mit Steilkurve: Autos geneigt, zwei Brücken ----------
{
  const V = makeView('acht', '480p'); V.T = enroll(V); views.acht = V;
  const r = runImg(V, { ...base, nKI: 5, nOpp: 5 }, quick ? 20 : 45);
  ok(r.slips === 0 && r.swaps / Math.max(1, r.pairs) < 0.01, `Doppelacht, 480p, 5 KI + 5 Gegner: ${r.laps} Runden, Abflüge ${r.slips}, Verwechslungen ${r.swaps} von ${r.pairs} (${(100 * r.swaps / Math.max(1, r.pairs)).toFixed(2)} %), ${r.splits} geteilte Flecken${r.swapLog.length ? ' (' + r.swapLog.join(', ') + ')' : ''}`);
}

// ---------- 2b''. NASCAR-Tri-Oval: zwei Steilkurven, dichtes Feld ----------
{
  const V = makeView('nascar', '480p'); V.T = enroll(V); views.nascar = V;
  const r = runImg(V, { ...base, nKI: 5, nOpp: 5 }, quick ? 20 : 45);
  ok(r.slips === 0 && r.swaps / Math.max(1, r.pairs) < 0.01, `NASCAR, 480p, 5 KI + 5 Gegner: ${r.laps} Runden, Abflüge ${r.slips}, Verwechslungen ${r.swaps} von ${r.pairs} (${(100 * r.swaps / Math.max(1, r.pairs)).toFixed(2)} %), ${r.splits} geteilte Flecken`);
}

// ---------- 2b'''. Nach Plänen: Acht mit Brücke und Steilkurve, zwei Ebenen übereinander ----------
for (const [key, name] of [['plan2', 'Plan 2,20 × 1,80'], ['deck', 'Plan 2,20 × 1,40'], ['aktuell', 'Aktuelle Bahn']]) {
  const V = makeView(key, '480p'); V.T = enroll(V); views[key] = V;
  const r = runImg(V, { ...base, nKI: 5, nOpp: 5 }, quick ? 20 : 45);
  ok(r.slips === 0 && r.swaps / Math.max(1, r.pairs) < 0.01, `${name}, 480p, 5 KI + 5 Gegner: ${r.laps} Runden, Abflüge ${r.slips}, Verwechslungen ${r.swaps} von ${r.pairs} (${(100 * r.swaps / Math.max(1, r.pairs)).toFixed(2)} %), ${r.splits} geteilte Flecken`);
}

// ---------- 2b''''. Aktuelle Bahn im Tankmodus: Boxenstopps im Pixelbild ----------
{
  // Tanks fast leer, damit alle gleich in den ersten Runden an die Box müssen (die KI rechnet anfangs mit 1,5 Stufen je Runde).
  // Ohne Unfälle: Hier geht es um Erkennung und Boxenstopps, nicht um Gegner, die in der Weiche hineinziehen.
  const V = views.aktuell, low = w => w.cars.forEach((c, k) => { c.fuel = c.fuelMin = 3.5 + 0.4 * k; });
  const r = runImg(V, { ...base, nKI: 3, nOpp: 3, tank: true, rl: true, setup: low }, quick ? 30 : 50), q = r.rl;
  const opp = r.w.cars.filter(c => c.kind !== 'ki');
  ok(r.slips === 0 && r.pits.every(n => n >= 1) && r.empty === 0 && q.falseAlarms === 0 && r.swaps / Math.max(1, r.pairs) < 0.01,
    `Aktuelle Bahn im Tankmodus, 480p, 3 KI + 3 Gegner: Boxenstopps KI ${r.pits.join('/')}, Gegner ${opp.map(c => c.pits).join('/')}, KI-Tank mindestens ${r.fuelMin.toFixed(1)} von 15, ` +
    `Abflüge ${r.slips}, Fehlalarme ${q.falseAlarms}, Verwechslungen ${r.swaps} von ${r.pairs}`);
}

// ---------- 2c. Rennleitung im Pixelbild: kein Fehlalarm im normalen Rennen, Abflüge werden erkannt ----------
{
  const RL = { ...base, rl: true, unfall: true };
  const out = [];
  let fa = 0, det = 0, all = 0, cov = 0;
  const VT = makeView('turm', '480p'); VT.T = enroll(VT);
  const VK = makeView('kurs', '480p'); VK.T = enroll(VK); views.kurs = VK; views.turm = VT;
  const VA = views.acht, VN = views.nascar;
  for (const [V, nKI, nOpp, risk, oppGas, secs] of [[views['480p'], 3, 3, 0.85, 6, 30], [VT, 3, 3, 0.85, 6, 30], [VK, 3, 3, 0.85, 6, 30], [VA, 3, 3, 0.85, 6, 30],
    [views['480p'], 2, 2, 1.5, 9, 30], [VT, 2, 2, 1.5, 6, 30], [VK, 2, 3, 1.5, 8, 40], [VA, 2, 2, 1.6, 10, 40],
    [VN, 3, 3, 0.85, 6, 30], [VN, 2, 3, 1.6, 10, 40],
    [views.plan2, 3, 3, 0.85, 6, 30], [views.plan2, 2, 2, 1.6, 10, 40], [views.deck, 3, 3, 0.85, 6, 30], [views.deck, 2, 2, 1.6, 10, 40],
    [views.aktuell, 3, 3, 0.85, 6, 30], [views.aktuell, 2, 2, 1.6, 10, 40]]) {
    const r = runImg(V, { ...RL, nKI, nOpp, risk, oppGas }, quick ? 15 : secs), q = r.rl;
    fa += q.falseAlarms; if (risk > 1) { det += q.detected; all += q.crashes; cov += q.covered; }
    out.push(`${V.key} ${nKI}+${nOpp} ${Math.round(risk * 100)} %: ${q.crashes} Abflüge, ${q.detected} erkannt${q.latMax != null ? ' (≤ ' + q.latMax.toFixed(2) + ' s)' : ''}${q.covered ? ', ' + q.covered + ' verdeckt' : ''}, Fehlalarme ${q.falseAlarms}`);
  }
  ok(fa === 0 && det >= 0.8 * (all - cov), `Rennleitung im Pixelbild (abgeflogene Autos liegen sichtbar neben der Bahn): ${out.join('; ')}`);
  // gestellte Unfälle wie im Kerntest, hier nur mit Pixeln
  const same = () => K.serieVeh(3);
  const side = (swI, dist) => w => { const sw = w.tr.sw[swI], [a, b] = w.cars.filter(c => c.kind === 'gegner');
    for (const [c, lane] of [[a, 0], [b, 1]]) { c.lane = lane; c.o = K.laneOff(lane); c.s = K.wrap(sw.s - dist, w.tr.L); } };
  const rear = gap => w => { const [a, b] = w.cars.filter(c => c.kind === 'gegner'); a.lane = b.lane = 0; a.o = b.o = K.laneOff(0); b.s = K.wrap(a.s - gap, w.tr.L); };
  const SC = [
    ['kurs, Weiche, G1 zieht', VK, { nKI: 0, oppGas: 8, oppSwBy: { G1: 1, G2: 0 }, setup: side(1, 1.2) }],
    ['kurs, Weiche, G2 zieht', VK, { nKI: 0, oppGas: 8, oppSwBy: { G1: 0, G2: 1 }, setup: side(1, 1.2) }],
    ['plan, Weiche, G2 zieht', views['480p'], { nKI: 0, oppGas: 7, oppSwBy: { G1: 0, G2: 1 }, setup: side(0, 0.5) }],
    ['kurs, Auffahren stark', VK, { nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 13 }, setup: rear(0.8) }],
    ['kurs, Auffahren mittel', VK, { nKI: 0, oppSw: 0, oppGasBy: { G1: 5, G2: 10 }, setup: rear(0.8) }],
    ['plan, Auffahren mit 2 KI', views['480p'], { nKI: 2, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['turm, Auffahren', VT, { nKI: 1, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['acht, Auffahren', VA, { nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
    ['nascar, Auffahren', VN, { nKI: 0, oppSw: 0, oppGasBy: { G1: 4, G2: 12 }, setup: rear(1.0) }],
  ];
  let good = 0, wrong = 0; const res = [];
  for (const [n, V, c] of SC.filter((x, i) => !process.env.SCI || String(i) === process.env.SCI)) {
    const r = runImg(V, { ...RL, nOpp: 2, vehOf: same, ...c }, 6), a = r.rl.accLog[0], inc = r.b.rl.incidents[0];
    if (process.env.SCI) console.log('ACC', JSON.stringify(r.rl.accLog), JSON.stringify(r.w.crashes.map(x => [x.id, +x.t.toFixed(2)])), JSON.stringify(r.b.rl.alarms));
    const got = inc ? (inc.culprit ? `${inc.kind}, Strafpunkt ${inc.culprit}` : `${inc.kind}${inc.kind === 'Weiche' ? ', Schuld unklar' : ''}`) : 'nichts erkannt';
    if (a && inc && inc.culprit === a.culprit) good++;
    wrong += r.rl.wrongPen;
    res.push(`${n}: ${a ? a.kind + ' (' + a.culprit + ')' : 'kein Unfall'} → ${got}`);
  }
  // Die Schuld muss nicht immer zu klären sein, ein falscher Strafpunkt darf aber nie vergeben werden
  ok(wrong === 0 && good >= 4, `Gestellte Unfälle im Pixelbild: ${good} von ${SC.length} richtig angelastet, ${wrong} falsche Strafpunkte · ${res.join('; ')}`);
}

// ---------- 3. Zwei ähnliche Autos nebeneinander und gemeinsam unter der Brücke ----------
{
  const V = views['480p'], tr = V.tr;
  const b = { tr, tmpl: V.T, cars: [{ id: 'A', kind: 'gegner', cls: 3 }, { id: 'B', kind: 'gegner', cls: 4 }], f: {}, ctl: {}, ar: {}, partial: {}, fps: 30 };
  // Ferrari 1 (Spur 1) und Porsche 14 (Spur 2) fahren gleich schnell nebeneinander, dann gemeinsam durch die Unterführung
  let s0 = 8.6, ok1 = 0, bad = 0, merged = 0, hiddenFrames = 0;
  const v = 1.6;
  for (let k = 0; k < 160; k++) {
    const t = k / 30, s = K.wrap(s0 + v * t, tr.L);
    const cars = [{ cls: 3, s: s + 0.01 * Math.sin(t * 3), o: K.laneOff(0) }, { cls: 4, s: s - 0.01 * Math.sin(t * 3), o: K.laneOff(1) }];
    cars.forEach(c => { c.hidden = hiddenIn(V, c.s, c.o); }); if (cars.some(c => c.hidden)) hiddenFrames++;
    render(V, cars);
    const preds = [];
    for (const id of ['A', 'B']) { const p = K.predictCar(b, id, t); if (!p) continue; 
      const [u, vv] = K.project(V.cam, ...K.laneAt(K.at(tr, p.s), p.o, P.CAR_H)); preds.push({ id, u, v: vv, s: p.s, lane: p.lane, o: p.o }); }
    const dets = K.detectCars(V.img, V.bg, V.roi, V.cam, tr, { fg: V.fg, lab: V.lab, preds });
    dets.forEach(d => { const q = truthOf(V, d); d.truth = q === 0 ? 'A' : q === 1 ? 'B' : null; if (d.split) merged++; });
    K.perceive(b, { dets }, t);
    for (const pr of b.lastAssign.pairs) { const d = dets[pr.det]; if (!d.truth) continue; if (d.truth === pr.id) ok1++; else { bad++;
      if (process.env.DBG) console.log('SWAP t', t.toFixed(2), 's', s.toFixed(2), 'preds', JSON.stringify(preds.map(p => [p.id, p.u.toFixed(0), p.v.toFixed(0)])),
        'dets', JSON.stringify(dets.map(q => ({ tr: q.truth, a: q.area, sp: q.seed, c: q.cands.map(c => [c.s.toFixed(3), c.o.toFixed(3)]) }))),
        'pairs', JSON.stringify(b.lastAssign.pairs.map(p => [p.id, p.det, p.cost.toFixed(1), p.app.toFixed(3)])), 'app', JSON.stringify(b.lastAssign.app.map(r => r.map(x => x.toFixed(3)))),
        'f', JSON.stringify(Object.entries(b.f).map(([k, f]) => [k, f && f.s.toFixed(3), f && f.lane, f && f.v.toFixed(2)]))); } }
  }
  ok(bad === 0 && merged > 0 && hiddenFrames > 0, `Ferrari 1 und Porsche 14 nebeneinander (${merged} Bilder als ein Fleck, ${hiddenFrames} Bilder unter der Brücke): ${ok1} richtige Zuordnungen, ${bad} Verwechslungen`);
}
console.log(fail ? `\n${fail} Fehler` : '\nAlle Bildtests bestanden');
process.exit(fail ? 1 : 0);
