/* Carrera-KI-Simulation · 3D-Szene, Kamerabild, Anzeige
   Die KI-Kette bekommt nur die gerenderten Pixel der Smartphone-Kamera. */
{
  'use strict';
  const $ = id => document.getElementById(id);
  if (!window.THREE) { $('loading').textContent = 'Die 3D-Bibliothek konnte nicht geladen werden (Internetverbindung nötig).'; throw new Error('three.js fehlt'); }
  $('loading').remove();
  const K = window.Kern, P = K.P;
  // Kameraauflösung, die die KI auswertet (480p ist heute das Minimum, meist mehr)
  const RES = [[854, 480, '480p'], [1280, 720, '720p'], [1920, 1080, '1080p']];
  let CW = 1280, CH = 720;
  const fmt = (x, d = 2) => x == null || !isFinite(x) ? '–' : x.toFixed(d).replace('.', ',');
  const LIV = K.LIVERIES;
  const hex = c => '#' + c.toString(16).padStart(6, '0');
  const cssCol = c => LIV[c].ui;
  // Farbchip: Grundfarbe und zweite Farbe der Lackierung
  const chipBg = c => { const t = LIV[c].top, a = t[0][1], b = (t.slice(1).find(o => o[o.length - 1] !== a && typeof o[o.length - 1] === 'number') || [a]).slice(-1)[0];
    return `linear-gradient(135deg, ${hex(a)} 0 55%, ${hex(b)} 55%)`; };

  // ---------- Einstellungen ----------
  const S = {};
  function readUI() {
    Object.assign(S, {
      track: $('track').value, nKI: +$('nKI').value, nOpp: +$('nOpp').value,
      oppGas: +$('oppGas').value, oppSw: +$('oppSw').value / 100, fps: +$('fps').value,
      mode: $('mode').value, konst: +$('konst').value, risk: +$('risk').value / 100,
      ble: +$('ble').value / 1000, noise: $('noise').checked, slow: $('slow').checked,
      view: $('view').value, cam: $('camPos').value, focus: $('focus').value, res: +$('res').value,
      rl: $('rl').checked, unfall: $('unfall').checked, marshal: +$('marshal').value, player: $('player').checked, plMax: +$('plGas').value,
      tank: $('tank').checked,
    });
    $('marshalV').textContent = fmt(S.marshal, 1) + ' s'; $('plGasV').textContent = S.plMax;
    $('resV').textContent = RES[S.res][2];
    $('nKIV').textContent = S.nKI; $('nOppV').textContent = S.nOpp;
    $('oppGasV').textContent = S.oppGas; $('oppSwV').textContent = Math.round(S.oppSw * 100) + ' %';
    $('fpsV').textContent = S.fps + ' /s';
    $('konstV').textContent = S.konst;
    $('riskV').textContent = Math.round(S.risk * 100) + ' %' + (S.risk > 1.37 ? ' · fliegt ab' : S.risk > 1.17 ? ' · Abflüge möglich' : S.risk > 1 ? ' · driftet' : '');
    $('bleV').textContent = Math.round(S.ble * 1000) + ' ms';
  }
  readUI();
  const orbit = { az: 0.75, el: 0.6, r: 4.4, tx: 0, tz: 0.05 };

  // ---------- Three.js: feste Teile ----------
  const renderer = new THREE.WebGLRenderer({ canvas: $('gl'), antialias: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x101215);
  scene.fog = new THREE.Fog(0x101215, 7, 16);
  const view = new THREE.PerspectiveCamera(42, 1.6, 0.02, 40);
  scene.add(new THREE.HemisphereLight(0xe8eef5, 0x3a3027, 0.62));
  const sun = new THREE.DirectionalLight(0xffffff, 0.85);
  sun.position.set(1.3, 4, 1.6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -2.6, right: 2.6, top: 1.6, bottom: -1.6, near: 1, far: 9 });
  sun.shadow.bias = -0.0004;
  scene.add(sun);
  const mat = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.8, metalness: 0, ...o });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), mat(0x1a1c20));
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.75; floor.receiveShadow = true; scene.add(floor);

  // Fahrzeuge 1:32 mit bunter Lackierung (vereinfacht nach Carrera-DIGITAL-132-Modellen)
  function livTex(liv, face, w, h, mirror) {
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const c = cv.getContext('2d'), im = c.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const u = (mirror ? w - 1 - x : x) / (w - 1), v = face === 'top' ? y / (h - 1) : 1 - y / (h - 1);
      const col = K.liveryAt(liv, face, u, v), p = (y * w + x) * 4;
      im.data[p] = col >> 16 & 255; im.data[p + 1] = col >> 8 & 255; im.data[p + 2] = col & 255; im.data[p + 3] = 255;
    }
    c.putImageData(im, 0, 0);
    // Startnummern und Schriftzüge als echte Ziffern
    const L = K.BODY.len, Wd = face === 'top' ? K.BODY.wid : K.BODY.y1 - K.BODY.y0;
    return finish();
    function finish() {
      for (const op of liv[face]) {
        if (op[0] !== 'num' && op[0] !== 'txt') continue;
        const u = mirror ? 1 - op[1] : op[1], x = u * (w - 1), y = face === 'top' ? op[2] * (h - 1) : (1 - op[2]) * (h - 1);
        const size = op[0] === 'num' ? op[3] * 1.5 / Wd * h : op[3] / Wd * h, txt = op[0] === 'num' ? op[5] : op[4], col = op[0] === 'num' ? op[6] : op[5];
        c.save(); c.translate(x, y); if (face === 'top') c.rotate(Math.PI / 2);
        c.font = `700 ${size}px Titillium Web, sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillStyle = hex(col); c.fillText(txt, 0, size * 0.05); c.restore();
      }
      const t = new THREE.CanvasTexture(cv); t.anisotropy = 4; return t;
    }
  }
  function carMesh(liv) {
    const g = new THREE.Group(), B = K.BODY, lm = (o = {}) => mat(0xffffff, { roughness: 0.45, ...o });
    const add = (geo, m, x, y, z) => { const o = new THREE.Mesh(geo, m); o.position.set(x, y, z); o.castShadow = true; g.add(o); return o; };
    const side = livTex(liv, 'side', 256, 40, false), sideM = livTex(liv, 'side', 256, 40, true), top = livTex(liv, 'top', 256, 110, false);
    const end = u => mat(K.liveryAt(liv, 'side', u, 0.5), { roughness: 0.45 });
    // Reihenfolge der Flächen: +x vorn, −x hinten, +y Dach, −y Boden, +z Seite, −z Seite
    add(new THREE.BoxGeometry(B.len, B.y1 - B.y0, B.wid), [end(0.98), end(0.02), lm({ map: top }), mat(0x111111), lm({ map: side }), lm({ map: sideM })], 0, (B.y0 + B.y1) / 2, 0);
    const glass = mat(0x16181c, { roughness: 0.25 });
    add(new THREE.BoxGeometry(0.05, 0.015, 0.044), [glass, glass, mat(liv.roof, { roughness: 0.45 }), glass, glass, glass], -0.008, 0.033, 0);
    add(new THREE.BoxGeometry(0.014, 0.004, 0.062), mat(liv.wing, { roughness: 0.45 }), -0.062, 0.036, 0);
    for (const [x, z] of [[0.043, 0.029], [0.043, -0.029], [-0.043, 0.029], [-0.043, -0.029]]) {
      const w = add(new THREE.CylinderGeometry(0.0115, 0.0115, 0.011, 16), mat(0x0b0b0b), x, 0.0115, z);
      w.rotation.x = Math.PI / 2;
    }
    g.rotation.order = 'YXZ';
    g.visible = false; scene.add(g);
    return g;
  }
  const meshes = LIV.map(l => carMesh(l));

  // Marker der KI-Schätzung (nur in der Übersicht, nicht im Kamerabild)
  const helpers = new THREE.Group(); scene.add(helpers);
  const estRing = LIV.map(l => { const m = new THREE.Mesh(new THREE.RingGeometry(0.07, 0.082, 40),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(l.ui), transparent: true, opacity: 0.9, side: THREE.DoubleSide }));
    m.rotation.x = -Math.PI / 2; m.visible = false; helpers.add(m); return m; });
  // Geister: wo die KI ein gerade verdecktes Auto vermutet
  const ghosts = LIV.map(l => { const g = carMesh(l);
    const ghostMat = m => { m = m.clone(); m.transparent = true; m.opacity = 0.38; m.depthWrite = false; return m; };
    g.traverse(o => { if (o.material) { o.material = Array.isArray(o.material) ? o.material.map(ghostMat) : ghostMat(o.material); o.castShadow = false; } });
    scene.remove(g); helpers.add(g); return g; });
  const lookM = new THREE.Mesh(new THREE.ConeGeometry(0.018, 0.05, 12), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  lookM.rotation.x = Math.PI; helpers.add(lookM);

  // ---------- Strecke (wird je nach Auswahl neu gebaut) ----------
  let tr, trackGroup = null, mapBox;
  // bks: Querneigung je Punkt (Steilkurve), Drehpunkt an der Innenkante wie im Kern
  // o1, o2: Querlage der beiden Kanten, fest oder je Punkt (Boxengasse: Fahrbahn dort breiter)
  function strip(pts, nrm, O1, O2, ys, color, closed, o = {}, bks = null) {
    const n = pts.length, cnt = closed ? n + 1 : n, EDGE = P.HALF + 0.03;
    const pos = new Float32Array(cnt * 6), nor = new Float32Array(cnt * 6), idx = [];
    for (let i = 0; i < cnt; i++) {
      const j = i % n, [x, z] = pts[j], [nx, nz] = nrm[j], y = typeof ys === 'number' ? ys : ys[j], b = bks ? bks[j] : 0;
      const o1 = typeof O1 === 'number' ? O1 : O1[j], o2 = typeof O2 === 'number' ? O2 : O2[j];
      if (!b) { pos.set([x + nx * o1, y, z + nz * o1, x + nx * o2, y, z + nz * o2], i * 6); nor.set([0, 1, 0, 0, 1, 0], i * 6); }
      else {
        const cb = Math.cos(b), sb = Math.sin(b), y0 = y + EDGE * Math.abs(sb);
        pos.set([x + nx * o1 * cb, y0 - o1 * sb, z + nz * o1 * cb, x + nx * o2 * cb, y0 - o2 * sb, z + nz * o2 * cb], i * 6);
        nor.set([nx * sb, cb, nz * sb, nx * sb, cb, nz * sb], i * 6);
      }
      if (i < cnt - 1) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
    g.setIndex(idx);
    const m = new THREE.Mesh(g, mat(color, { side: THREE.DoubleSide, ...o }));
    m.receiveShadow = true; trackGroup.add(m);
    return m;
  }
  // senkrechte Seitenwand der Brücke entlang der Bahnkante o
  function wall(run, o, color) {
    const pos = [], idx = [];
    run.forEach((i, k) => {
      pos.push(...K.lanePt(tr, i, o, 0.0015), ...K.lanePt(tr, i, o, -0.012));
      if (k < run.length - 1) { const a = k * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
    const m = new THREE.Mesh(g, mat(color, { side: THREE.DoubleSide })); m.castShadow = true; trackGroup.add(m);
  }
  function box(w, h, d, x, y, z, color) {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(color)); m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true; trackGroup.add(m); return m;
  }

  function buildTrack() {
    if (trackGroup) { trackGroup.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); }); scene.remove(trackGroup); }
    trackGroup = new THREE.Group(); scene.add(trackGroup);
    const [TW, TD] = tr.table;
    const table = box(TW, 0.05, TD, 0, -0.025, 0, 0x6b6358); table.castShadow = false;
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) box(0.07, 0.7, 0.07, sx * (TW / 2 - 0.1), -0.4, sz * (TD / 2 - 0.1), 0x4a3d31);

    const pts = [], nrm = [], hy = off => Array.from(tr.h, h => h + off);
    for (let i = 0; i < tr.N; i++) { pts.push([tr.x[i], tr.z[i]]); nrm.push([-tr.tz[i], tr.tx[i]]); }
    const H0 = P.HALF;
    const bk = tr.bk;
    // Kanten je Punkt: an der Boxengasse liegt der Rand auf ihrer Seite um ihre Breite weiter außen
    const R = d => Array.from(tr.wR, w => H0 + w + d), Lf = d => Array.from(tr.wL, w => -H0 - w - d);
    strip(pts, nrm, Lf(0), R(0), hy(0.002), 0x2b2d32, true, { roughness: 0.95 }, bk);
    strip(pts, nrm, R(0), R(0.03), hy(0.0015), 0xbfc3c8, true, {}, bk);
    strip(pts, nrm, Lf(0.03), Lf(0), hy(0.0015), 0xbfc3c8, true, {}, bk);
    strip(pts, nrm, R(-0.011), R(-0.006), hy(0.0025), 0xf2f2f2, true, {}, bk);
    strip(pts, nrm, Lf(-0.006), Lf(-0.011), hy(0.0025), 0xf2f2f2, true, {}, bk);
    for (const o of [P.LANE, -P.LANE]) {
      strip(pts, nrm, o - 0.002, o + 0.002, hy(0.003), 0x050505, true, {}, bk);
      for (const sg of [-1, 1]) strip(pts, nrm, o + sg * 0.006, o + sg * 0.0085, hy(0.0028), 0x9da3aa, true, { metalness: 0.6, roughness: 0.4 }, bk);
    }
    // Brücke: Unterseite, Seitenwände, Stützen (nicht auf der unteren Bahn)
    const runs = []; let run = null;
    for (let i = 0; i < tr.N; i++) { if (tr.h[i] > 0.004) { if (!run) runs.push(run = []); run.push(i); } else run = null; }
    for (const r of runs) {
      const rp = r.map(i => pts[i]), rn = r.map(i => nrm[i]), ry = r.map(i => tr.h[i] - 0.012);
      strip(rp, rn, -H0 - 0.03, H0 + 0.03, ry, 0x55585e, false, {}, r.map(i => bk[i])).castShadow = true;
      wall(r, H0 + 0.03, 0x8a8f96); wall(r, -H0 - 0.03, 0x8a8f96);
      for (let k = 0; k < r.length; k += 70) {
        const i = r[k]; if (tr.h[i] < 0.03) continue;
        for (const o of [H0 + 0.02, -H0 - 0.02]) {
          const [x, top, z] = K.lanePt(tr, i, o, -0.012);
          // steht über einer tieferen Etage: Stütze auf deren Rand (nicht auf der Fahrbahn)
          let base = 0, onLane = false;
          for (let j = 0; j < tr.N; j += 3) { if (tr.h[j] > tr.h[i] - 0.03) continue; const d = Math.hypot(tr.x[j] - x, tr.z[j] - z);
            if (d < H0 + 0.035) { base = Math.max(base, tr.h[j]); if (d < H0 - 0.005) onLane = true; } }
          if (onLane || top - base < 0.02) continue;
          box(0.022, top - base, 0.022, x, base + (top - base) / 2, z, 0x9aa0a8);
        }
      }
    }
    // Weichen: Platte und Schlitze (beide Richtungen oder nur von einer Spur)
    const sm = u => u * u * (3 - 2 * u);
    for (const sw of tr.sw) {
      const plate = [], pn = [];
      for (let d = -0.05; d <= P.SWL + 0.05; d += 0.01) { const a = K.at(tr, sw.s + d); plate.push([a.x, a.z]); pn.push([-a.tz, a.tx]); }
      strip(plate, pn, -H0 + 0.012, H0 - 0.012, 0.0029, 0x3b3e44, false);
      for (const from of sw.from == null ? [0, 1] : [sw.from]) {
        const dir = from === 0 ? 1 : -1, p2 = [];
        for (let d = 0; d <= P.SWL + 1e-9; d += 0.01) {
          const a = K.at(tr, sw.s + d), o = dir * (P.LANE - 2 * P.LANE * sm(d / P.SWL));
          p2.push([a.x - a.tz * o, a.z + a.tx * o]);
        }
        const n2 = p2.map((p, i) => { const q = p2[Math.min(i + 1, p2.length - 1)], r = p2[Math.max(i - 1, 0)];
          const dx = q[0] - r[0], dz = q[1] - r[1], l = Math.hypot(dx, dz); return [-dz / l, dx / l]; });
        strip(p2, n2, -0.002, 0.002, 0.0032, 0x050505, false);
      }
    }
    // Boxengasse: Schlitz der Boxenspur (zweigt aus ihrer Spur ab und führt zurück), gelbe Markierung der Tankstelle
    if (tr.pit) {
      const q = tr.pit, p2 = [], ys = [];
      for (let d = 0; d <= q.d - q.a + 1e-9; d += 0.01) { const a = K.at(tr, q.a + d), o = K.pitO(tr, q.a + d); p2.push([a.x - a.tz * o, a.z + a.tx * o]); ys.push(a.h); }
      const n2 = p2.map((p, i) => { const u = p2[Math.min(i + 1, p2.length - 1)], r = p2[Math.max(i - 1, 0)];
        const dx = u[0] - r[0], dz = u[1] - r[1], l = Math.hypot(dx, dz); return [-dz / l, dx / l]; });
      strip(p2, n2, -0.002, 0.002, ys.map(h => h + 0.003), 0x050505, false);
      for (const sg of [-1, 1]) strip(p2, n2, sg * 0.006, sg * 0.0085, ys.map(h => h + 0.0028), 0x9da3aa, false, { metalness: 0.6, roughness: 0.4 });
      for (const ds of [-0.085, 0.085]) {
        const a = K.at(tr, q.box + ds), o0 = q.side * (H0 + 0.006), o1 = q.side * (H0 + 2 * P.LANE - 0.014);
        strip([[a.x - a.tz * o0, a.z + a.tx * o0], [a.x - a.tz * o1, a.z + a.tx * o1]], [[a.tx, a.tz], [a.tx, a.tz]], -0.004, 0.004, a.h + 0.0026, 0xf2c200, false);
      }
    }
    // Start-Ziel-Linie
    {
      const a = K.at(tr, 0), geo = new THREE.PlaneGeometry(0.02, 0.0125);
      for (let r = 0; r < 2; r++) for (let c = 0; c < 10; c++) {
        const sq = new THREE.Mesh(geo, mat((r + c) % 2 ? 0x111111 : 0xf4f4f4));
        const o = -H0 + (c + 0.5) * 0.02, s = (r - 0.5) * 0.0125;
        sq.rotation.x = -Math.PI / 2; sq.rotation.z = -Math.atan2(a.tz, a.tx) + Math.PI / 2;
        sq.position.set(a.x + a.tx * s - a.tz * o, 0.0034, a.z + a.tz * s + a.tx * o);
        sq.receiveShadow = true; trackGroup.add(sq);
      }
    }
    mapBox = { x0: tr.bbox[0] - 0.15, x1: tr.bbox[1] + 0.15, z0: tr.bbox[2] - 0.15, z1: tr.bbox[3] + 0.15 };
    orbit.r = tr.key === 'plan' ? 3.3 : tr.key === 'acht' ? 4.6 : 4.4;
  }

  // ---------- Smartphone-Kamera auf Stativ ----------
  const camCam = new THREE.PerspectiveCamera(54, 16 / 9, 0.05, 20);
  const rig = new THREE.Group(); scene.add(rig);
  let rt, buf, img, bg, fg, lab, maskImg, roi = null, tmpl = null, appStats = null;
  const tmplCache = {};
  function allocBuffers() {
    if (rt) rt.dispose();
    rt = new THREE.WebGLRenderTarget(CW, CH);
    buf = new Uint8Array(CW * CH * 4); img = new ImageData(CW, CH); bg = new Uint8ClampedArray(CW * CH * 4);
    fg = new Uint8Array(CW * CH); lab = new Int32Array(CW * CH); maskImg = new ImageData(CW, CH);
    for (const id of ['camImg', 'maskC']) { $(id).width = CW; $(id).height = CH; }
  }
  [CW, CH] = RES[S.res]; allocBuffers();
  // Bildrauschen aus einer Tabelle (schnell genug auch für 1080p)
  const NOISE = new Int8Array(1 << 20);
  { let q = 7; for (let i = 0; i < NOISE.length; i++) { q = (q * 1103515245 + 12345) & 0x7fffffff; const a = q / 0x7fffffff; q = (q * 1103515245 + 12345) & 0x7fffffff; NOISE[i] = Math.round((a + q / 0x7fffffff - 1) * 14); } }
  let camK, laneImg = [], calInfo = null, visMap = null, visShare = 0, visTrue = null;
  const projPx = (x, y, z) => { const v = new THREE.Vector3(x, y, z).project(camCam); return [(v.x + 1) / 2 * CW, (1 - v.y) / 2 * CH, v.z]; };
  function rod(a, b, r, m) {
    const A = new THREE.Vector3(...a), Bv = new THREE.Vector3(...b), len = A.distanceTo(Bv);
    const o = new THREE.Mesh(new THREE.CylinderGeometry(r, r, len, 10), m);
    o.position.copy(A).add(Bv).multiplyScalar(0.5);
    o.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), Bv.clone().sub(A).normalize());
    o.castShadow = true; rig.add(o);
  }
  // Kamera so weit zurück bzw. hoch, dass die Bahn ins Bild passt (Lage aus dem Kern, damit Tests dieselbe nutzen)
  let truePose = null;
  function placeCam(key) {
    const q = K.placeCamera(tr, key, CW, CH);
    truePose = q;
    camCam.fov = q.fov * 180 / Math.PI; camCam.aspect = CW / CH; camCam.updateProjectionMatrix();
    camCam.position.set(...q.pos); camCam.up.set(...q.u);
    const look = q.pos.map((v, i) => v + q.f[i]);
    camCam.lookAt(...look);
    return { look };
  }
  function setCam(key) {
    const { look } = placeCam(key);
    camCam.updateMatrixWorld();
    rig.clear();
    const metal = mat(0x2a2d33, { metalness: 0.5, roughness: 0.5 });
    const { x, y, z } = camCam.position, [TW, TD] = tr.table;
    if (Math.abs(x) > TW / 2 + 0.08 || Math.abs(z) > TD / 2 + 0.08) {
      // Stativ neben dem Tisch
      for (let i = 0; i < 3; i++) { const a = i * 2.094 + 0.5; rod([x, y - 0.1, z], [x + Math.cos(a) * 0.45, -0.75, z + Math.sin(a) * 0.45], 0.012, metal); }
      rod([x, y - 0.1, z], [x, y - 0.02, z], 0.014, metal);
    } else {
      // Galgen: Stange neben dem Tisch, Arm bis über die Bahn
      let dx = x, dz = z; const l = Math.hypot(dx, dz); if (l < 0.05) { dx = 0; dz = -1; } else { dx /= l; dz /= l; }
      const t = Math.min(Math.abs(dx) > 1e-6 ? TW / 2 / Math.abs(dx) : 1e9, Math.abs(dz) > 1e-6 ? TD / 2 / Math.abs(dz) : 1e9) + 0.35, fx = dx * t, fz = dz * t;
      rod([fx, -0.75, fz], [fx, y + 0.12, fz], 0.02, metal);
      rod([fx, y + 0.12, fz], [x, y + 0.12, z], 0.015, metal);
      rod([x, y + 0.12, z], [x, y + 0.03, z], 0.012, metal);
      for (const s of [-0.35, 0.35]) rod([fx + dz * s, -0.75, fz - dx * s], [fx, -0.75, fz], 0.02, metal);
    }
    const phone = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.078, 0.009), mat(0x1d1f23, { roughness: 0.3 }));
    phone.position.copy(camCam.position); phone.up.copy(camCam.up); phone.lookAt(...look); rig.add(phone);
    const cs = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([u, v]) => new THREE.Vector3(u, v, 0.5).unproject(camCam).sub(camCam.position).normalize().multiplyScalar(0.6).add(camCam.position));
    const lp = [];
    for (let i = 0; i < 4; i++) lp.push(camCam.position, cs[i], cs[i], cs[(i + 1) % 4]);
    rig.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(lp), new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.55 })));
    calibrateCam(key);
  }

  // Kalibrierung ohne Marken: ein Bild aufnehmen und die Kameralage an der Strecke ausrichten
  function grab(target) {
    renderer.setRenderTarget(rt); renderer.render(scene, camCam); renderer.setRenderTarget(null);
    renderer.readRenderTargetPixels(rt, 0, 0, CW, CH, buf);
    for (let y = 0; y < CH; y++) target.set(buf.subarray((CH - 1 - y) * CW * 4, (CH - y) * CW * 4), y * CW * 4);
  }
  function calibrateCam(key) {
    // leere Bahn aufnehmen: dient zur Kalibrierung und als Hintergrundbild (in echt: Median über einige Sekunden Fahrt)
    const rv = rig.visible, hv = helpers.visible, mv = meshes.map(m => m.visible);
    rig.visible = false; helpers.visible = false; meshes.forEach(m => { m.visible = false; });
    grab(bg);
    rig.visible = rv; helpers.visible = hv; meshes.forEach((m, i) => { m.visible = mv[i]; });
    // Das Telefon kennt seine Neigung (Lagesensor) und seinen Bildwinkel (Kameradaten), beide mit kleinen Fehlern
    const r = K.calibrateFromTrack(tr, bg, CW, CH, key === 'oben' ? 'oben' : 'stativ', null, K.sensorHint(truePose));
    camK = r.cam;
    roi = K.buildRoi(tr, camK, CW, CH);
    // Wo sieht die Kamera die Autos nicht? (Tunnel, Etagen übereinander) Die KI fährt dort nach Modell weiter.
    visMap = K.buildVis(tr, camK, CW, CH);
    if (B) B.vis = visMap;
    // wahre Sichtbarkeit (nur für den Streckenposten, der sieht auf dem Bildschirm, wo die Kamera hinsieht)
    visTrue = K.buildVis(tr, K.camFromPose(truePose, CW, CH), CW, CH);
    if (W) W.visT = visTrue;
    { let n = 0, m = 0; for (const l of [0, 1]) for (let k = 0; k < visMap.n; k++) { m++; if (visMap.v[l][k] < 0.5) n++; } visShare = n / m; }
    // Prüfung gegen die wahre Kamera der Simulation (die KI kennt sie nicht)
    let e = 0, m = 0, n = 0;
    for (let i = 0; i < tr.N; i += 7) for (const o of [-0.06, 0, 0.06]) {
      const [X, Y, Z] = K.lanePt(tr, i, o, P.CAR_H), a = projPx(X, Y, Z), b = K.project(camK, X, Y, Z);
      const d = Math.hypot(a[0] - b[0], a[1] - b[1]); e += d; m = Math.max(m, d); n++;
    }
    calInfo = { rms: r.rms, ms: r.ms, mean: e / n, max: m, fov: r.pose.fov * 180 / Math.PI, used: r.used };
    // Überlagerung zeigt, was die KI aus der Kalibrierung über die Strecke glaubt
    laneImg = [P.HALF, P.LANE, -P.LANE, -P.HALF].map(o => { const q = []; for (let i = 0; i <= tr.N; i += 6) { const j = i % tr.N; q.push(K.project(camK, ...K.lanePt(tr, j, o, 0.003))); } return q; });
    const ci = document.getElementById('calInfo');
    if (ci) ci.textContent = `${K.CAMS[key].name}: ohne Marken an der Strecke kalibriert in ${fmt(r.ms / 1000, 1)} s (Neigung und Bildwinkel vom Telefon als Startwert), Restfehler ${fmt(r.rms, 1)} px, gegen die wahre Kamera im Mittel ${fmt(calInfo.mean, 1)} px (max ${fmt(m, 1)} px). ` +
      `Von hier aus unsichtbar: ${fmt(visShare * 100, 0)} % der Spurlänge.`;
    enroll();
  }

  // Anlernen: jedes Auto einmal an jedem Streckenabschnitt in beiden Spuren (hier alle zehn gleichzeitig, weit auseinander).
  // In echt: jedes Auto fährt vor dem Rennen eine Runde allein.
  // Testbetrieb: fester Startwert für Rauschen und Gegner, feste Rechenzeit → Läufe sind wiederholbar
  const TEST = { on: false, seed: 7, q: 7, proc: 0.015 };
  const noiseOff = () => TEST.on ? ((TEST.q = (TEST.q * 1103515245 + 12345) & 0x7fffffff) % NOISE.length) : (Math.random() * NOISE.length) | 0;
  const addNoise = d => { if (!S.noise) return; const off = noiseOff(), M = NOISE.length - 1;
    for (let i = 0, p = 0, n = CW * CH; i < n; i++, p += 4) { const e = NOISE[(off + i) & M]; d[p] += e; d[p + 1] += e * 0.9; d[p + 2] += e * 1.1; } };
  // Wahrheit für die Statistik: welches Auto liegt mit seiner Mitte in diesem Fleck? (die KI kennt das nicht)
  function truthOf(det, cars) {
    let best = null, bd = Infinity;
    for (const c of cars) {
      const p = K.pose(tr, c), [u, v] = projPx(p.x, p.y + P.CAR_H, p.z), [x0, y0, x1, y1] = det.box;
      if (u < x0 - 4 || u > x1 + 4 || v < y0 - 4 || v > y1 + 4) continue;
      const d = (u - det.cx) ** 2 + (v - det.cy) ** 2; if (d < bd) { bd = d; best = c; }
    }
    return best;
  }
  function enroll() {
    const key = [tr.key, S.cam, CW].join('|');
    if (tmplCache[key]) { ({ tmpl, appStats } = tmplCache[key]); if (B) B.tmpl = tmpl; return; }
    const t0 = performance.now(), T = LIV.map(() => Array.from({ length: K.N_SEC }, () => [null, null]));
    const rv = rig.visible, hv = helpers.visible, mv = meshes.map(m => m.visible);
    rig.visible = false; helpers.visible = false;
    const im = new Uint8ClampedArray(CW * CH * 4);
    const shot = cars => {
      meshes.forEach(m => { m.visible = false; });
      for (const c of cars) { const m = meshes[c.cls], p = K.pose(tr, c); m.visible = true; m.position.set(p.x, p.y || 0, p.z); m.rotation.order = 'YZX'; m.rotation.set(p.roll || 0, -p.yaw, p.pitch || 0); }
      grab(im); addNoise(im);
      return K.detectCars(im, bg, roi, camK, tr, { fg, lab });
    };
    const mk = (cls, s, lane) => ({ cls, s, lane, o: K.laneOff(lane), lc: null, off: null });
    for (let shift = 0; shift < K.N_SEC; shift++) for (const lane of [0, 1]) {
      const cars = LIV.map((_, j) => { const sec = (shift + j) % K.N_SEC; return Object.assign(mk(j, (sec + 0.5) / K.N_SEC * tr.L, lane), { sec }); });
      for (const d of shot(cars)) { const c = truthOf(d, cars); if (c && !d.split) T[c.cls][c.sec][lane] = d.desc; }
    }
    // Probe an anderen Stellen: Wie gut erkennt das Aussehen allein, welches Auto es ist?
    let n = 0, right = 0, area = 0; const conf = {};
    const br = { tr, tmpl: T };
    for (let rep = 0; rep < 8; rep++) {
      const cars = LIV.map((_, j) => mk(j, ((j + 0.37 * rep + 0.31) / LIV.length % 1) * tr.L, (j + rep) % 2));
      for (const d of shot(cars)) {
        const c = truthOf(d, cars); if (!c || d.split || d.cands.length !== 1) continue;
        const cost = LIV.map((_, j) => K.appCost(br, j, d)), best = cost.indexOf(Math.min(...cost));
        n++; area += d.area;
        if (best === c.cls) right++; else { const k = `${LIV[c.cls].short} → ${LIV[best].short}`; conf[k] = (conf[k] || 0) + 1; }
      }
    }
    meshes.forEach((m, i) => { m.visible = mv[i]; }); rig.visible = rv; helpers.visible = hv;
    const a = K.at(tr, tr.L * 0.3), numPx = Math.abs(projPx(a.x + 0.012, 0.02, a.z)[0] - projPx(a.x, 0.02, a.z)[0]);
    appStats = { n, right, area: Math.round(area / Math.max(1, n)), numPx, conf: Object.entries(conf).sort((x, y) => y[1] - x[1]), ms: Math.round(performance.now() - t0) };
    tmpl = T; tmplCache[key] = { tmpl, appStats };
    if (B) B.tmpl = tmpl;
  }

  // ---------- Fahrzeuge (editierbar, gelten sofort) ----------
  const vehStore = {}; // je Lackierung, bleibt beim Neustart erhalten
  const vehOf = cls => vehStore[cls] || (vehStore[cls] = K.defaultVeh(cls));
  const touch = v => { v.ver = (v.ver || 0) + 1; };
  // Feld, Name, Einheit, min, max, Schritt, Faktor SI → Anzeige
  const VF = [
    ['m', 'Masse ohne Blei', 'g', 60, 140, 1, 1000], ['h', 'Schwerpunkthöhe', 'mm', 8, 35, 0.5, 1000],
    ['track', 'Spurweite', 'mm', 50, 70, 1, 1000], ['d', 'Leitkiel bis Hinterachse', 'mm', 70, 120, 1, 1000],
    ['xcg', 'Gewicht auf der Hinterachse', '%', 40, 75, 1, 100], ['mu', 'Reifenhaftung μ', '', 0.3, 1.1, 0.01, 1],
    ['mag', 'Magnet (Anpresskraft)', 'g', 0, 120, 5, 1000], ['lead', 'Blei (liegt tief)', 'g', 0, 40, 1, 1000],
    ['bMax', 'Kiel-Anschlag: größter Heckwinkel', '°', 15, 60, 1, 1], ['keel', 'Kielhalt: Seitenkraft je Achslast', '', 1, 4, 0.1, 1],
    ['vTop', 'Höchsttempo bei Gas 15', 'm/s', 2, 5, 0.1, 1]];
  const VPRE = {
    blei: () => ({ mag: 0, lead: 0.02 }),
    silikon: () => ({ tire: 'silikon', mu: K.TIRES.silikon.mu }),
    alt: () => ({ tire: 'alt', mu: K.TIRES.alt.mu }),
    // gemischtes Feld: jedes Auto anders
    mix: cls => [{}, {}, { mag: 0.08 }, { tire: 'silikon', mu: K.TIRES.silikon.mu }, { mag: 0, lead: 0.02 },
      { tire: 'silikon', mu: K.TIRES.silikon.mu, mag: 0.03 }, { mag: 0, lead: 0.02 }, { mag: 0.02, tire: 'alt', mu: K.TIRES.alt.mu }, { tire: 'alt', mu: K.TIRES.alt.mu }, { xcg: 0.65 }][cls],
  };
  function applyPreset(k) {
    for (let cls = 0; cls < 10; cls++) { const v = vehOf(cls), ver = v.ver;
      for (const key of Object.keys(v)) if (key !== '_d') delete v[key];
      Object.assign(v, k === 'serie' ? K.serieVeh(cls) : K.defaultVeh(cls), VPRE[k] ? VPRE[k](cls) : {}, { ver: ver + 1 }); }
    buildVehEditor(true);
  }
  let vSel = null;
  const vfmt = (v, f) => { const x = v[f[0]] * f[6]; return fmt(x, f[5] < 1 ? (f[5] < 0.1 ? 2 : 1) : 0); };
  function buildVehEditor(force) {
    const cars = W.cars, tabs = $('vtabs');
    if (!cars.length) { tabs.innerHTML = ''; $('vform').innerHTML = '<p>Keine Autos auf der Bahn.</p>'; $('vlim').innerHTML = ''; $('vtab').innerHTML = ''; return; }
    if (!cars.some(c => c.cls === vSel)) vSel = cars[0].cls;
    const tabKey = cars.map(c => c.cls).join() + '|' + vSel;
    if (force || tabs.dataset.k !== tabKey) {
      tabs.dataset.k = tabKey;
      tabs.innerHTML = cars.map(c => `<button data-cls="${c.cls}" aria-pressed="${c.cls === vSel}"><span class="chip" style="background:${chipBg(c.cls)}"></span>${c.name} · ${LIV[c.cls].short}</button>`).join('');
      const v = vehOf(vSel);
      const bodies = Object.entries(K.BODIES), tires = Object.entries(K.TIRES);
      // Auswahl zeigt Bauart und Reifensorte; Masse, Haftung usw. darunter können davon abweichen (Streuung)
      const bodyNow = bodies.find(([k]) => k === v.body), tireNow = tires.find(([k]) => k === v.tire);
      $('vform').innerHTML =
        `<label class="ctl">Karosserie<select id="vBody">${bodies.map(([k, b]) => `<option value="${k}"${bodyNow && bodyNow[0] === k ? ' selected' : ''}>${b.name}</option>`).join('')}${bodyNow ? '' : '<option selected value="">eigene Werte</option>'}</select></label>` +
        `<label class="ctl">Reifen<select id="vTire">${tires.map(([k, t]) => `<option value="${k}"${tireNow && tireNow[0] === k ? ' selected' : ''}>${t.name} (neu μ ${fmt(t.mu, 2)})</option>`).join('')}${tireNow ? '' : '<option selected value="">eigener Wert</option>'}</select></label>` +
        VF.map(f => `<label class="ctl">${f[1]} <b id="vv_${f[0]}">${vfmt(v, f)} ${f[2]}</b><input type="range" data-f="${f[0]}" min="${f[3]}" max="${f[4]}" step="${f[5]}" value="${v[f[0]] * f[6]}"></label>`).join('');
    }
    updateVehLimits();
  }
  function updateVehLimits() {
    if (vSel == null) return;
    const v = vehOf(vSel), D = K.vehDyn(v), r = 0.3, vk = a => fmt(Math.sqrt(a * r), 1);
    const lim = [['aSlide', 'Heck bricht aus ab', D.aSlide], ['aTip', 'kippt ab', D.aTip], ['aKeel', 'Kiel hebelt heraus ab', D.aKeel]];
    const mn = Math.min(...lim.map(l => l[2]));
    const fc = W.cars.find(c => c.cls === vSel);
    $('vlim').innerHTML = lim.map(([k, n, a]) => `<div class="${a === mn ? 'min' : ''}">${n}<b>${fmt(a, 1)} m/s²</b>in der 30-cm-Kurve ab ${vk(a)} m/s</div>`).join('') +
      `<div>Am Anschlag fliegt es ab, wenn das Heck schneller dreht als<b>${fmt(D.wCrit * 57.3, 0)} °/s</b>sonst prallt es zurück</div>` +
      (fc && fc.kind === 'ki' ? `<div>Die KI fährt (Risiko ${Math.round(S.risk * 100)} %) bis<b>${fmt(D.aLim * S.risk, 1)} m/s²</b>Querbeschleunigung</div>` : `<div>Gegner fahren mit festem Gas<b>Gas ${S.oppGas}</b>Tempo ${fmt(S.oppGas / 15 * D.vTop, 1)} m/s auf der Geraden</div>`);
  }
  function updateVehTable() {
    const t = $('vtab'); if (!W.cars.length) return;
    t.innerHTML = '<tr><th>Auto</th><th>Karosserie</th><th class="r">Masse</th><th class="r">Magnet</th><th class="r">Blei</th><th class="r">μ</th><th class="r">Heck bricht aus ab</th><th class="r">kippt ab</th><th class="r">Heck ausgebrochen</th><th class="r">größter Winkel</th><th class="r">zurückgeprallt</th><th class="r">abgeflogen</th></tr>' +
      W.cars.map(c => { const v = c.veh, D = K.vehDyn(v);
        return `<tr><td><span class="chip" style="background:${chipBg(c.cls)}"></span> ${c.name}</td><td>${(K.BODIES[v.body] || {}).name || v.body}</td><td class="r">${fmt(v.m * 1000, 0)} g</td><td class="r">${fmt(v.mag * 1000, 0)} g</td><td class="r">${fmt(v.lead * 1000, 0)} g</td><td class="r">${fmt(v.mu, 2)}</td>` +
          `<td class="r">${fmt(D.aSlide, 1)} m/s²</td><td class="r">${fmt(D.aTip, 1)} m/s²</td><td class="r">${c.slides}</td><td class="r">${fmt(c.betaMax * 57.3, 0)}°</td><td class="r">${c.knocks}</td><td class="r">${c.slips}${c.offWhy ? ' (zuletzt ' + ({ Anschlag: 'Anschlag', Kiel: 'Kiel', gekippt: 'gekippt' }[c.offWhy] || c.offWhy) + ')' : ''}</td></tr>`; }).join('');
  }
  $('vtabs').addEventListener('click', e => { const b = e.target.closest('button[data-cls]'); if (!b) return; vSel = +b.dataset.cls; buildVehEditor(true); });
  $('vform').addEventListener('input', e => {
    const v = vehOf(vSel), el = e.target;
    if (el.id === 'vBody') { const b = K.BODIES[el.value]; if (!b) return; Object.assign(v, { body: el.value, m: b.m, h: b.h, track: b.track, d: b.d }); touch(v); buildVehEditor(true); return; }
    if (el.id === 'vTire') { const t = K.TIRES[el.value]; if (!t) return; Object.assign(v, { tire: el.value, mu: t.mu }); touch(v); buildVehEditor(true); return; }
    const f = VF.find(x => x[0] === el.dataset.f); if (!f) return;
    v[f[0]] = +el.value / f[6]; touch(v);
    $('vv_' + f[0]).textContent = `${vfmt(v, f)} ${f[2]}`;
    updateVehLimits();
  });
  $('vform').addEventListener('change', e => { if (e.target.dataset.f) buildVehEditor(true); }); // Auswahl Karosserie/Reifen nachziehen
  document.querySelectorAll('[data-vpreset]').forEach(b => b.addEventListener('click', () => applyPreset(b.dataset.vpreset)));

  // ---------- Welt ----------
  let W, B, nextCap, nextCtl, dropUntil, lastF, lastC, telem, vis, prevS, slipsSeen, snaps, seenT, running = true;
  const BINS = 300;
  const newLap = () => ({ vRef: new Float32Array(BINS).fill(NaN), vEst: new Float32Array(BINS).fill(NaN),
    vTrue: new Float32Array(BINS).fill(NaN), gas: new Float32Array(BINS).fill(NaN) });
  const kiCars = () => W.cars.filter(c => c.kind === 'ki');
  const focusCar = () => W.cars.find(c => c.id === S.focus) || kiCars()[0] || null;
  function updateFocusList() {
    const sel = $('focus'), want = Array.from({ length: S.nKI }, (_, i) => 'K' + (i + 1));
    if ([...sel.options].map(o => o.value).join() !== want.join()) {
      const cur = sel.value;
      sel.innerHTML = want.map((id, i) => `<option value="${id}">KI ${i + 1} (${LIV[K.KI_CLS[i]].short})</option>`).join('') || '<option value="">keins</option>';
      if (want.includes(cur)) sel.value = cur;
      S.focus = sel.value;
    }
  }
  function resetWorld() {
    const newTrack = !tr || tr.key !== S.track;
    K.seed(TEST.on ? TEST.seed : 7); TEST.q = TEST.seed * 7919 + 1;
    W = K.makeWorld(S.track, S.nKI, Math.max(S.nOpp, S.player ? 1 : 0), vehOf, { player: S.player }); B = K.makeBrain(W.tr, S.risk, W.cars);
    if (newTrack) { tr = W.tr; buildTrack(); setCam(S.cam); }
    B.vis = visMap; W.visT = visTrue;
    buildVehEditor();
    B.tmpl = tmpl;
    tr = W.tr;
    nextCap = 0; nextCtl = 0; dropUntil = -1; lastF = null; lastC = null; prevS = null; slipsSeen = 0; snaps = []; seenT = {};
    telem = { cur: newLap(), prev: null, slipMarks: [] };
    vis = { n: 0, mS: 0, mO: 0, sS: 0, sO: 0, maxS: 0, maxO: 0, laneMiss: 0, miss: 0, frames: 0, proc: 0, procEff: 0, two: 0, pN: 0, pE2: 0, pMax: 0, idN: 0, idSwap: 0, idSeen: null, split: 0, blobs: 0 };
    updateFocusList();
    meshes.forEach(m => { m.visible = false; }); estRing.forEach(m => { m.visible = false; });
  }
  resetWorld();

  // ---------- Simulation ----------
  function placeCars() {
    for (const c of W.cars) {
      const m = meshes[c.cls], p = K.pose(tr, c);
      m.visible = true;
      m.position.set(p.x, p.y || 0, p.z);
      // gekippt: über die Außenkante auf die Seite; herausgeflogen: kurzes Taumeln
      const roll = c.off ? (c.off.roll ? c.off.roll * Math.min(1, c.off.t / 0.25) * 1.45 : 0.25 * Math.sin(c.off.t * 9)) : 0;
      m.rotation.order = 'YZX'; // erst Querneigung (Steilkurve) um die Längsachse, dann Steigung, dann Richtung
      m.rotation.set(roll + (p.roll || 0), -p.yaw, p.pitch || 0);
    }
  }
  let rngS = 99;
  const rnd = () => { rngS ^= rngS << 13; rngS ^= rngS >>> 17; rngS ^= rngS << 5; return (rngS >>> 0) / 4294967296; };
  let freshFrame = false;

  function capture() {
    placeCars();
    rig.visible = false; helpers.visible = false;
    renderer.setRenderTarget(rt); renderer.render(scene, camCam); renderer.setRenderTarget(null);
    rig.visible = true; helpers.visible = true;
    const t0 = performance.now();
    renderer.readRenderTargetPixels(rt, 0, 0, CW, CH, buf);
    const d = img.data, row = CW * 4;
    for (let y = 0; y < CH; y++) d.set(buf.subarray((CH - 1 - y) * row, (CH - y) * row), y * row); // WebGL liefert die unterste Zeile zuerst
    addNoise(d);
    // Vorhersage ins Bild: trennt Flecken, in denen zwei Autos zusammenhängen
    const preds = [];
    for (const c of W.cars) { const p = K.predictCar(B, c.id, W.t); if (!p) continue;
      const [u, v] = K.project(camK, ...K.laneAt(K.at(tr, p.s), p.o, P.CAR_H)); preds.push({ id: c.id, u, v, s: p.s, lane: p.lane, o: p.o }); }
    const dets = K.detectCars(d, bg, roi, camK, tr, { fg, lab, preds });
    const disp = K.assign(B, dets, W.t); // Anzeige; die KI ordnet beim Einrechnen noch einmal mit dem dann aktuellen Stand zu
    const tProc = (performance.now() - t0) / 1000;
    for (const det of dets) { const c = truthOf(det, W.cars.filter(c => !c.off)); det.truth = c ? c.id : null; }
    // Langsame Hardware: Die Auswertung belegt die ganze Bildperiode
    const tProcEff = Math.max(TEST.on ? TEST.proc : Math.min(tProc, 0.04), 1 / S.fps - P.READOUT);
    K.frame(W, { dets }, W.t, tProcEff);
    lastF = { dets, disp, tProc, tProcEff, t: W.t };
    freshFrame = true;
    vis.frames++; vis.proc = vis.proc ? vis.proc * 0.95 + tProc * 0.05 : tProc; vis.procEff = tProcEff;
    vis.blobs = dets.length; vis.split = dets.filter(x => x.split).length;
    snaps.push({ t: W.t, cars: Object.fromEntries(W.cars.map(c => [c.id, { s: c.s, o: c.o, lane: c.lane, lc: !!c.lc, off: !!c.off }])) });
    if (snaps.length > 200) snaps.shift();
    for (const c of kiCars()) if (!c.off && !disp.meas[c.id]) vis.miss++;
    vis.partial = (vis.partial || 0); vis.partialFlat = (vis.partialFlat || 0);
  }

  // Bildfehler der Verfolgung gegen die Wahrheit zum Aufnahmezeitpunkt (nur Anzeige und Tests)
  function visionStats() {
    for (const c of kiCars()) {
      const f = B.f[c.id]; if (!f || seenT[c.id] === f.t) continue;
      seenT[c.id] = f.t;
      const sn = snaps.find(x => x.t === f.t), tc = sn && sn.cars[c.id];
      if (!tc || tc.off) continue;
      const es = K.wrapSigned(f.cand.s - tc.s, tr.L), eo = f.cand.o - tc.o;
      vis.n++; vis.mS += es; vis.mO += eo; vis.sS += es * es; vis.sO += eo * eo;
      vis.maxS = Math.max(vis.maxS, Math.abs(es)); vis.maxO = Math.max(vis.maxO, Math.abs(eo));
      if (!tc.lc && f.laneMeas !== tc.lane) vis.laneMiss++;
      if (f.nc > 1) vis.two++;
    }
  }

  function controlTick() {
    const nF = W.frames.filter(f => f.tAvail <= W.t).length;
    lastC = K.control(W, B, W.t, { ...S, drop: W.t < dropUntil });
    if (nF) for (const c of W.cars) if (B.partial[c.id]) { vis.partial = (vis.partial || 0) + 1; const p = K.pose(tr, c); let near = false;
      for (let i = 0; i < tr.N; i += 3) if (tr.h[i] > 0.02 && p.y < 0.01 && Math.hypot(tr.x[i] - p.x, tr.z[i] - p.z) < 0.3) { near = true; break; }
      if (!near) vis.partialFlat = (vis.partialFlat || 0) + 1; }
    visionStats();
    if (B.lastAssign && B.lastAssign !== vis.idSeen) {
      vis.idSeen = B.lastAssign;
      for (const pr of B.lastAssign.pairs) { const d = B.lastAssign.dets[pr.det]; if (!d.truth) continue; vis.idN++; if (d.truth !== pr.id) vis.idSwap++; }
    }
    for (const c of W.cars) { const p = K.predictCar(B, c.id, W.t); if (!p || !p.hidden || c.off) continue;
      const e = K.wrapSigned(p.s - c.s, tr.L); vis.pN++; vis.pE2 += e * e; vis.pMax = Math.max(vis.pMax, Math.abs(e)); }
    const fc = focusCar();
    if (fc && fc.kind === 'ki' && !fc.off) {
      const I = lastC.res[fc.id].info;
      if (prevS !== null && fc.s < prevS - tr.L / 2) { telem.prev = telem.cur; telem.cur = newLap(); telem.slipMarks = telem.slipMarks.filter(m => m.lap === fc.lap); }
      prevS = fc.s;
      const bi = Math.min(BINS - 1, Math.floor(fc.s / tr.L * BINS));
      telem.cur.vTrue[bi] = fc.v; telem.cur.gas[bi] = lastC.res[fc.id].gas;
      telem.cur.vEst[bi] = I.v ?? NaN; telem.cur.vRef[bi] = I.vRef ?? NaN;
    }
  }

  // Spieler: Gas halten (Tastatur oder Knopf), Weichentaste
  const keys = new Set();
  const plUpdate = () => { S.plGas = keys.has('gas') ? S.plMax : 0; S.plBtn = keys.has('btn'); $('plHold').classList.toggle('on', keys.has('gas')); };
  const KEYMAP = { ArrowUp: 'gas', KeyW: 'gas', Space: 'gas', ArrowDown: 'btn', KeyS: 'btn' };
  const typing = e => /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) && e.target.type !== 'checkbox' && e.target.type !== 'range';
  window.addEventListener('keydown', e => { const k = KEYMAP[e.code]; if (!k || !S.player || typing(e)) return; e.preventDefault(); keys.add(k); plUpdate(); });
  window.addEventListener('keyup', e => { const k = KEYMAP[e.code]; if (!k) return; keys.delete(k); plUpdate(); });
  window.addEventListener('blur', () => { keys.clear(); plUpdate(); });
  $('plHold').addEventListener('pointerdown', e => { $('plHold').setPointerCapture(e.pointerId); keys.add('gas'); plUpdate(); });
  for (const ev of ['pointerup', 'pointercancel']) $('plHold').addEventListener(ev, () => { keys.delete('gas'); plUpdate(); });
  $('rlGo').addEventListener('click', () => { B.rl.release = true; });
  function advance(dt) {
    const tEnd = W.t + dt;
    while (W.t < tEnd - 1e-9) {
      if (W.t >= nextCap) { capture(); nextCap += 1 / S.fps; }
      if (W.t >= nextCtl) { controlTick(); nextCtl += P.CTRL_DT; }
      K.stepWorld(W, 0.001, S);
      const sl = kiCars().reduce((a, c) => a + c.slips, 0);
      if (sl > slipsSeen) { slipsSeen = sl; const fc = focusCar(); if (fc && fc.off && fc.off.t < 0.002) telem.slipMarks.push({ s: fc.s, lap: fc.lap }); toast(); }
    }
  }
  let toastT;
  function toast() { const t = $('toast'); t.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('on'), 1200); }

  // ---------- Ansicht ----------
  {
    const cv = $('gl'); let drag = null;
    cv.addEventListener('pointerdown', e => { drag = [e.clientX, e.clientY]; cv.setPointerCapture(e.pointerId); cv.style.cursor = 'grabbing'; });
    cv.addEventListener('pointermove', e => {
      if (!drag) return;
      orbit.az -= (e.clientX - drag[0]) * 0.006; orbit.el = Math.min(1.5, Math.max(0.08, orbit.el + (e.clientY - drag[1]) * 0.005));
      drag = [e.clientX, e.clientY];
      if (S.view !== 'total') { $('view').value = 'total'; readUI(); }
    });
    cv.addEventListener('pointerup', () => { drag = null; cv.style.cursor = ''; });
    cv.addEventListener('wheel', e => { e.preventDefault(); orbit.r = Math.min(9, Math.max(1.2, orbit.r * (1 + Math.sign(e.deltaY) * 0.08))); }, { passive: false });
  }
  const chase = { p: new THREE.Vector3(0, 1, 3), l: new THREE.Vector3() };
  function updateView() {
    if (S.view === 'cam') {
      view.position.copy(camCam.position); view.quaternion.copy(camCam.quaternion);
      view.fov = camCam.fov; view.updateProjectionMatrix(); return;
    }
    view.fov = 42; view.updateProjectionMatrix(); view.up.set(0, 1, 0);
    const fc = focusCar() || W.cars[0];
    if (S.view === 'chase' && fc) {
      const p = K.pose(tr, fc), dx = Math.cos(p.yaw), dz = Math.sin(p.yaw);
      chase.p.lerp(new THREE.Vector3(p.x - dx * 0.5, (p.y || 0) + 0.2, p.z - dz * 0.5), 0.12);
      chase.l.lerp(new THREE.Vector3(p.x + dx * 0.35, (p.y || 0) + 0.02, p.z + dz * 0.35), 0.2);
      view.position.copy(chase.p); view.lookAt(chase.l); return;
    }
    const ce = Math.cos(orbit.el);
    view.position.set(orbit.tx + orbit.r * ce * Math.sin(orbit.az), orbit.r * Math.sin(orbit.el), orbit.tz + orbit.r * ce * Math.cos(orbit.az));
    view.lookAt(orbit.tx, 0, orbit.tz);
  }
  // geschätzte Lage; o: Querlage aus der Vorhersage (Boxenspur), sonst die Spurmitte
  const estPos = (s, lane, o) => K.laneAt(K.at(tr, s), o ?? K.laneOff(lane));
  function placeHelpers() {
    estRing.forEach(m => { m.visible = false; }); ghosts.forEach(m => { m.visible = false; });
    for (const c of W.cars) {
      const p = K.predictCar(B, c.id, W.t); if (!p) continue;
      const [x, y, z] = estPos(p.s, p.lane, p.o);
      const r = estRing[c.cls]; r.visible = true; r.position.set(x, y + 0.006, z);
      r.material.opacity = p.hidden ? 0.45 : 0.9;
      if (p.hidden) { const g = ghosts[c.cls], a = K.at(tr, p.s); g.visible = true; g.position.set(x, y, z); g.rotation.order = 'YZX'; g.rotation.set(a.bk || 0, -Math.atan2(a.tz, a.tx), Math.atan(a.slope)); }
    }
    const fc = focusCar(), I = fc && lastC && lastC.res[fc.id] && lastC.res[fc.id].info;
    lookM.visible = !!(I && I.s1 != null);
    if (lookM.visible) { const [x, y, z] = estPos(I.s1, I.lane); lookM.position.set(x, y + 0.09, z); }
  }

  // ---------- 2D-Anzeigen ----------
  const camCtx = $('camImg').getContext('2d'), maskCtx = $('maskC').getContext('2d');
  const rgbOf = css => { const c = new THREE.Color(css); return [c.r * 255, c.g * 255, c.b * 255]; };
  const fitCanvas = cv => { const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const w = Math.max(1, Math.round(r.width * dpr)), h = Math.max(1, Math.round(r.height * dpr));
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } return [w, h, dpr]; };

  function drawCam() {
    if (!lastF) return;
    camCtx.putImageData(img, 0, 0);
    // Vordergrund: Pixel, die sich vom leeren Bahnbild unterscheiden; eingefärbt je zugeordnetem Auto
    const md = maskImg.data, d = img.data, n = CW * CH;
    for (let i = 0, p = 0; i < n; i++, p += 4) { const g = (d[p] + d[p + 1] + d[p + 2]) * 0.05; md[p] = md[p + 1] = md[p + 2] = g; md[p + 3] = 255; }
    for (const i of roi.idx) if (fg[i] === 2) { const p = i * 4; md[p] = 30; md[p + 1] = 60; md[p + 2] = 150; }
    const owner = {}; for (const pr of lastF.disp.pairs) owner[pr.det] = W.cars.find(c => c.id === pr.id);
    lastF.dets.forEach((det, k) => { const c = owner[k], q = c ? rgbOf(cssCol(c.cls)) : [255, 255, 255];
      for (const i of det.pix) { const p = i * 4; md[p] = q[0]; md[p + 1] = q[1]; md[p + 2] = q[2]; } });
    maskCtx.putImageData(maskImg, 0, 0);
    const ov = $('camOv'), [w, h, dpr] = fitCanvas(ov), c = ov.getContext('2d'), sx = w / CW, sy = h / CH;
    c.clearRect(0, 0, w, h);
    c.lineWidth = 1 * dpr; c.strokeStyle = 'rgba(255,255,255,.28)';
    laneImg.forEach((ln, k) => { c.strokeStyle = k === 0 || k === 3 ? 'rgba(120,220,255,.45)' : 'rgba(255,255,255,.25)'; c.beginPath();
      ln.forEach(([x, y], i) => { i ? c.lineTo(x * sx, y * sy) : c.moveTo(x * sx, y * sy); }); c.stroke(); });
    const fc = focusCar();
    lastF.dets.forEach((b, k) => {
      const car = owner[k], [x0, y0, x1, y1] = b.box, foc = car && fc && car.id === fc.id, col = car ? cssCol(car.cls) : '#ffffff';
      c.strokeStyle = col; c.lineWidth = (foc ? 2.5 : 1.5) * dpr; c.setLineDash(b.split ? [5 * dpr, 2 * dpr] : []);
      c.strokeRect((x0 - 2) * sx, (y0 - 2) * sy, (x1 - x0 + 4) * sx, (y1 - y0 + 4) * sy); c.setLineDash([]);
      const txt = car ? car.name : '?';
      c.font = `${foc ? 600 : 400} ${(foc ? 13 : 11) * dpr}px Titillium Web, sans-serif`;
      const tw = c.measureText(txt).width, tx = Math.min(w - tw - 6 * dpr, Math.max(4 * dpr, b.cx * sx - tw / 2)), ty = Math.max(14 * dpr, (y0 - 3) * sy - 5 * dpr);
      c.fillStyle = 'rgba(0,0,0,.72)'; c.fillRect(tx - 3 * dpr, ty - (foc ? 13 : 11) * dpr, tw + 6 * dpr, (foc ? 17 : 14) * dpr);
      c.fillStyle = col; c.fillText(txt, tx, ty);
    });
    // Verdeckte Autos: gestrichelt dort, wo die KI sie vermutet
    c.setLineDash([4 * dpr, 3 * dpr]);
    for (const car of W.cars) {
      const p = K.predictCar(B, car.id, W.t); if (!p || !p.hidden) continue;
      const a = K.at(tr, p.s), q = K.laneAt(a, p.o, P.CAR_H), pt = d => K.project(camK, q[0] + a.tx * d, q[1], q[2] + a.tz * d);
      const [u0, v0] = pt(-0.07), [u1, v1] = pt(0.07), cx = (u0 + u1) / 2, cy = (v0 + v1) / 2, hw = Math.max(6, Math.abs(u1 - u0) / 2 + 3), hh = Math.max(5, Math.abs(v1 - v0) / 2 + 3);
      c.strokeStyle = cssCol(car.cls); c.lineWidth = 1.5 * dpr; c.strokeRect((cx - hw) * sx, (cy - hh) * sy, 2 * hw * sx, 2 * hh * sy);
      const txt = `${car.name} verdeckt${p.laneUnknown ? ', Spur unklar' : ''}`; c.font = `${11 * dpr}px Titillium Web, sans-serif`;
      const tw = c.measureText(txt).width, tx = Math.min(w - tw - 6 * dpr, Math.max(4 * dpr, cx * sx - tw / 2)), ty = Math.min(h - 22 * dpr, (cy + hh) * sy + 13 * dpr);
      c.fillStyle = 'rgba(0,0,0,.72)'; c.fillRect(tx - 3 * dpr, ty - 11 * dpr, tw + 6 * dpr, 14 * dpr); c.fillStyle = cssCol(car.cls); c.fillText(txt, tx, ty);
    }
    c.setLineDash([]);
    const I = fc && lastC && lastC.res[fc.id] && lastC.res[fc.id].info;
    if (I && I.s1 != null) {
      const [x, y, z] = estPos(I.s1, I.lane), [u, v] = K.project(camK, x, y + P.CAR_H, z);
      c.strokeStyle = '#fff'; c.lineWidth = 1.5 * dpr; c.beginPath(); c.arc(u * sx, v * sy, 7 * dpr, 0, 7); c.stroke();
    }
    c.font = `${12 * dpr}px Titillium Web, sans-serif`; c.fillStyle = 'rgba(255,255,255,.85)';
    const ff = fc && B.f[fc.id];
    c.fillText(`Bild ${vis.frames} · ${CW} × ${CH} · ${S.fps} Bilder/s · Auswertung ${fmt(lastF.tProcEff * 1000, 0)} ms` +
      (ff ? ` · ${fc.name}: s ${fmt(ff.cand.s)} m, Spur ${ff.lane + 1}${ff.nc > 1 ? ', 2 Kandidaten' : ''}` : ''), 8 * dpr, h - 8 * dpr);
  }

  function drawMap() {
    const cv = $('mapC'), [w, h, dpr] = fitCanvas(cv), c = cv.getContext('2d');
    const sc = Math.min(w / (mapBox.x1 - mapBox.x0), h / (mapBox.z1 - mapBox.z0)), ox = (w - sc * (mapBox.x1 - mapBox.x0)) / 2, oz = (h - sc * (mapBox.z1 - mapBox.z0)) / 2;
    const X = x => ox + (x - mapBox.x0) * sc, Z = z => oz + (z - mapBox.z0) * sc;
    c.fillStyle = '#000'; c.fillRect(0, 0, w, h);
    c.lineCap = 'butt';
    // erst die flachen Teile, dann die Brücke mit Rand darüber
    // Etagen von unten nach oben, höhere heller und mit dunklem Rand
    const lvl = hh => Math.round(hh / P.BRIDGE_H);
    const band = (L, col, wid) => { c.strokeStyle = col; c.lineWidth = wid; c.beginPath(); let on = false;
      for (let i = 0; i <= tr.N; i += 4) { const j = i % tr.N; if (lvl(tr.h[j]) !== L) { on = false; continue; }
        on ? c.lineTo(X(tr.x[j]), Z(tr.z[j])) : c.moveTo(X(tr.x[j]), Z(tr.z[j])); on = true; } c.stroke(); };
    const maxL = lvl(Math.max(...tr.h));
    for (let L = 0; L <= maxL; L++) { if (L) band(L, '#0a0b0d', (P.HALF * 2 + 0.05) * sc); band(L, ['#2f3339', '#454a52', '#5b616b'][Math.min(2, L)], P.HALF * 2 * sc); }
    // Boxengasse: Fahrbahn neben ihrer Spur und der Schlitz, die Tankstelle gelb
    if (tr.pit) { const q = tr.pit, at2 = (s, o) => { const a = K.at(tr, s); return [X(a.x - a.tz * o), Z(a.z + a.tx * o)]; };
      c.strokeStyle = '#2f3339'; c.lineWidth = 2 * P.LANE * sc; c.beginPath();
      for (let d = 0; d <= q.d - q.a + 1e-9; d += 0.02) { const w = K.pitShape(tr, q.a + d), [x, z] = at2(q.a + d, q.side * (P.HALF + P.LANE * w - P.LANE * (1 - w))); d ? c.lineTo(x, z) : c.moveTo(x, z); }
      c.stroke();
      c.strokeStyle = 'rgba(255,255,255,.45)'; c.lineWidth = 1 * dpr; c.beginPath();
      for (let d = 0; d <= q.d - q.a + 1e-9; d += 0.02) { const [x, z] = at2(q.a + d, K.pitO(tr, q.a + d)); d ? c.lineTo(x, z) : c.moveTo(x, z); }
      c.stroke();
      const [bx, bz] = at2(q.box, q.o); c.fillStyle = '#f2c200'; c.fillRect(bx - 2.5 * dpr, bz - 2.5 * dpr, 5 * dpr, 5 * dpr); }
    const fc = focusCar();
    // Bereiche, die die Kamera nicht sieht (Tunnel, verdeckte Etagen): weiß gestrichelt
    if (visMap) { const vb = { vis: visMap, tr }; c.strokeStyle = 'rgba(255,255,255,.6)'; c.lineWidth = 1 * dpr; c.setLineDash([3 * dpr, 3 * dpr]);
      for (const l of [0, 1]) { const o = K.laneOff(l) * 1.9; c.beginPath(); let on = false;
        for (let i = 0; i <= tr.N; i += 3) { const j = i % tr.N; if (K.visAt(vb, j * tr.ds, l) >= 0.5) { on = false; continue; }
          const x = X(tr.x[j] - tr.tz[j] * o), z = Z(tr.z[j] + tr.tx[j] * o); on ? c.lineTo(x, z) : c.moveTo(x, z); on = true; } c.stroke(); }
      c.setLineDash([]); }
    // Sollgeschwindigkeit des Autos im Blick (hängt von seinem Fahrzeug ab)
    const fcP = fc && fc.kind === 'ki' && B.ctl[fc.id] ? K.profFor(B, fc.id, S.risk) : null, vT = fc ? fc.veh.vTop : P.V_TOP;
    if (fcP) [0, 1].forEach(l => { const o = K.laneOff(l), pr = fcP[l];
      for (let i = 0; i < tr.N; i += 6) { const j = (i + 6) % tr.N, f = Math.min(1, pr[i] / vT);
        c.strokeStyle = `hsl(355 ${80 - 70 * f}% ${30 + 55 * f}%)`; c.lineWidth = 1.6 * dpr; c.beginPath();
        c.moveTo(X(tr.x[i] - tr.tz[i] * o), Z(tr.z[i] + tr.tx[i] * o)); c.lineTo(X(tr.x[j] - tr.tz[j] * o), Z(tr.z[j] + tr.tx[j] * o)); c.stroke(); } });
    c.strokeStyle = '#f2c200'; c.lineWidth = 2 * dpr;
    for (const sw of tr.sw) { const a = K.at(tr, sw.s + P.SWL / 2); c.beginPath(); c.moveTo(X(a.x + a.tz * 0.11), Z(a.z - a.tx * 0.11)); c.lineTo(X(a.x - a.tz * 0.11), Z(a.z + a.tx * 0.11)); c.stroke(); }
    { const a = K.at(tr, 0); c.strokeStyle = '#fff'; c.beginPath(); c.moveTo(X(a.x + a.tz * 0.12), Z(a.z - a.tx * 0.12)); c.lineTo(X(a.x - a.tz * 0.12), Z(a.z + a.tx * 0.12)); c.stroke(); }
    for (const car of W.cars) {
      const col = cssCol(car.cls), p = K.pose(tr, car), foc = fc && car.id === fc.id;
      c.strokeStyle = col; c.lineWidth = (foc ? 2.2 : 1.3) * dpr; c.beginPath(); c.arc(X(p.x), Z(p.z), (foc ? 7 : 5) * dpr, 0, 7); c.stroke();
      const q = K.predictCar(B, car.id, W.t);
      if (q) {
        const [x, , z] = estPos(q.s, q.lane, q.o);
        if (q.hidden) { // Unsicherheit als Strich entlang der Spur
          c.strokeStyle = col; c.globalAlpha = 0.55; c.lineWidth = 5 * dpr; c.lineCap = 'round'; c.beginPath();
          for (let d = -q.sigma; d <= q.sigma + 1e-9; d += Math.max(0.01, q.sigma / 8)) { const [xx, , zz] = estPos(q.s + d, q.lane, q.pit ? K.pitO(tr, q.s + d) : null); d === -q.sigma ? c.moveTo(X(xx), Z(zz)) : c.lineTo(X(xx), Z(zz)); }
          c.stroke(); c.globalAlpha = 1; c.lineCap = 'butt';
        }
        c.fillStyle = col; c.beginPath(); c.arc(X(x), Z(z), 2.8 * dpr, 0, 7); c.fill();
      }
    }
  }

  function drawTel() {
    const cv = $('telC'), [w, h, dpr] = fitCanvas(cv), c = cv.getContext('2d');
    const padL = 38 * dpr, padB = 22 * dpr, pw = w - padL - 8 * dpr, ph = h - padB - 8 * dpr, vMax = 3.5;
    const X = i => padL + (i + 0.5) / BINS * pw, Y = v => 8 * dpr + ph * (1 - v / vMax);
    c.clearRect(0, 0, w, h);
    c.font = `${12 * dpr}px Titillium Web, sans-serif`; c.fillStyle = '#a1a9b3'; c.strokeStyle = '#2b2f35'; c.lineWidth = 1;
    for (let v = 0; v <= 3; v++) { c.beginPath(); c.moveTo(padL, Y(v)); c.lineTo(w, Y(v)); c.stroke(); c.fillText(v + ' m/s', 2, Y(v) + 4 * dpr); }
    for (let m = 0; m <= tr.L; m += 1) c.fillText(m + ' m', padL + m / tr.L * pw - 6 * dpr, h - 5 * dpr);
    c.fillStyle = 'rgba(242,194,0,.25)';
    for (const sw of tr.sw) c.fillRect(padL + sw.s / tr.L * pw, 8 * dpr, P.SWL / tr.L * pw, ph);
    c.fillStyle = 'rgba(160,170,185,.12)';
    for (let i = 0; i < BINS; i++) if (K.at(tr, (i + 0.5) / BINS * tr.L).h > 0.03) c.fillRect(X(i) - pw / BINS / 2, 8 * dpr, pw / BINS + 0.5, ph);
    if (visMap) { c.fillStyle = 'rgba(90,140,255,.18)'; // für die Kamera unsichtbar (Spur des Autos im Blick)
      const fl = (focusCar() || { lane: 0 }).lane, vb = { vis: visMap, tr };
      for (let i = 0; i < BINS; i++) if (K.visAt(vb, (i + 0.5) / BINS * tr.L, fl) < 0.5) c.fillRect(X(i) - pw / BINS / 2, 8 * dpr + ph * 0.85, pw / BINS + 0.5, ph * 0.15); }
    const fc = focusCar();
    if (!fc) { c.fillStyle = '#a1a9b3'; c.fillText('Kein KI-Auto auf der Bahn', padL + 10 * dpr, 30 * dpr); return; }
    const lap = telem.cur, bw = pw / BINS;
    c.fillStyle = 'rgba(227,6,27,.33)';
    for (let i = 0; i < BINS; i++) { const g = lap.gas[i]; if (!isNaN(g)) { const hh = g / 15 * ph * 0.35; c.fillRect(X(i) - bw / 2, 8 * dpr + ph - hh, bw, hh); } }
    const line = (arr, col, lw, dash) => { c.strokeStyle = col; c.lineWidth = lw * dpr; c.setLineDash(dash ? dash.map(x => x * dpr) : []); c.beginPath(); let on = false;
      for (let i = 0; i < BINS; i++) { const v = arr[i]; if (isNaN(v)) { on = false; continue; } on ? c.lineTo(X(i), Y(v)) : c.moveTo(X(i), Y(v)); on = true; } c.stroke(); c.setLineDash([]); };
    if (telem.prev) line(telem.prev.vEst, 'rgba(227,6,27,.25)', 1.5);
    const pr = B.ctl[fc.id] ? K.profFor(B, fc.id, S.risk) : null, ref = new Float32Array(BINS).fill(NaN);
    if (pr) for (let i = 0; i < BINS; i++) ref[i] = K.sample(tr, pr[fc.lane], (i + 0.5) / BINS * tr.L);
    line(ref, 'rgba(255,255,255,.85)', 1.5, [5, 4]);
    line(lap.vTrue, '#8a929c', 1.5);
    line(lap.vEst, '#ff2a3a', 2.2);
    c.fillStyle = '#fff'; c.font = `700 ${15 * dpr}px Titillium Web, sans-serif`;
    for (const m of telem.slipMarks) c.fillText('✕', padL + m.s / tr.L * pw - 5 * dpr, Y(3.2));
    if (!fc.off) { c.fillStyle = '#fff'; c.fillRect(padL + fc.s / tr.L * pw - 1 * dpr, 8 * dpr, 2 * dpr, ph); }
  }

  // Schritt-Karten und Signalanzeige
  $('gauge').innerHTML = Array.from({ length: 15 }, (_, i) => `<i style="height:${30 + i * 4.6}%"></i>`).join('');
  const segs = [...$('gauge').children];
  const set = (id, t) => { const e = $(id); if (e.textContent !== t) e.textContent = t; };
  function updateUI() {
    const WHY = { Anschlag: 'am Anschlag ausgehebelt', Kiel: 'Kiel herausgehebelt', gekippt: 'gekippt', Unfall: 'Unfall' };
    $('board').innerHTML = W.cars.map(c => `<div><span class="chip" style="background:${chipBg(c.cls)}"></span><b>${c.kind === 'ki' && S.mode === 'konst' ? c.name + ' (konstant)' : c.name}</b><span class="liv">${LIV[c.cls].short}</span>` +
      `<span>Runde ${c.lap}</span><span>beste ${c.best ? fmt(c.best) + ' s' : '–'}</span>` +
      (W.tank ? `<span title="Tank laut Control Unit (0 bis 15) · Boxenstopps">${c.pit ? '<b style="color:var(--yel)">Box</b> ' : ''}Tank ${Math.floor(c.fuel + 1e-9)}/15${c.pits ? ` · ${c.pits}× Box` : ''}${c.fuel <= 0 ? ' <b style="color:var(--yel)">leer</b>' : ''}</span>` : '') +
      `<span title="Heck ausgebrochen · am Kiel-Anschlag zurückgeprallt · abgeflogen">${c.off ? (WHY[c.offWhy] || 'raus') : Math.abs(c.beta) > 0.05 ? `Heck ${fmt(Math.abs(c.beta) * 57.3, 0)}°` : ''}` +
      `${c.slides || c.knocks || c.slips ? ` ${c.slides}↝ ${c.knocks}⟲ ${c.slips}✕` : ''}${B.rl.pen[c.id] ? ` <b style="color:var(--yel)">${B.rl.pen[c.id]}⚑</b>` : ''}</span></div>`).join('');
    updateRL();
    const fc = focusCar(), ad = W.ad, drop = W.t < dropUntil;
    const r = fc && lastC && lastC.res[fc.id], I = r ? r.info : {};
    set('v1', `${S.fps} Bilder/s`); set('u1', `${CW} × ${CH} Pixel (${RES[S.res][2]}) · Bild ${vis.frames}`);
    const pairs = lastF ? lastF.disp.pairs : [], found = pairs.length, pF = fc && pairs.find(p => p.id === fc.id), dF = pF && lastF.dets[pF.det];
    set('v2', fc ? (dF ? `${LIV[fc.cls].short}: ${dF.area} px` : `${LIV[fc.cls].short}: nicht gefunden`) : `${found} Autos`);
    set('u2', `${vis.blobs} Flecken${vis.split ? ', ' + vis.split + ' davon geteilt' : ''} · ${found} von ${W.cars.length} Autos zugeordnet` +
      (pF ? ` · Aussehen ${fmt(pF.app, 3)}` : '') + ` · ${fmt(vis.proc * 1000, 1)} ms im Browser`);
    const f = fc && B.f[fc.id];
    set('v3', f ? `s ${fmt(f.cand.s)} m · Spur ${f.lane + 1}` : '–');
    set('u3', (fc && B.partial[fc.id] ? 'Fleck zu klein (teilweise verdeckt): verworfen · ' : f && f.nc > 1 ? 'zwei Kandidaten (Brücke), Vorhersage wählt · ' : '') +
      (vis.n ? `Fehler ${fmt(Math.sqrt(vis.sS / vis.n) * 100, 1)} cm längs, ${fmt(Math.sqrt(vis.sO / vis.n) * 100, 1)} cm quer` : '') +
      (vis.idN ? ` · Verwechslungen ${vis.idSwap} von ${vis.idN} Zuordnungen` : ''));
    if (appStats) set('appInfo', `Angelernt: 10 Lackierungen × ${K.N_SEC} Abschnitte × 2 Spuren (${fmt(appStats.ms / 1000, 1)} s). Nur am Aussehen erkannt: ${appStats.right} von ${appStats.n} richtig` +
      (appStats.conf.length ? ` (verwechselt: ${appStats.conf.slice(0, 2).map(([k, v]) => k + (v > 1 ? ' ' + v + '×' : '')).join(', ')})` : '') +
      `. Ein Auto bedeckt im Mittel ${appStats.area} Pixel, eine Startnummer ist ${fmt(appStats.numPx, 1)} Pixel breit, also nicht lesbar. Mit Vorhersage: ${vis.idSwap} Verwechslungen in ${vis.idN} Zuordnungen.`);
    const pf = fc && K.predictCar(B, fc.id, W.t);
    set('v4', I.v != null ? `${fmt(I.v)} m/s` : '–');
    set('u4', !fc ? '' : fc.off ? 'Auto liegt neben der Bahn' : pf && pf.hidden ? `${I.tunnel ? 'im Tunnel, ' : ''}nicht zu sehen seit ${fmt(pf.age * 1000, 0)} ms: Vorhersage ± ${fmt(pf.sigma * 100, 0)} cm` :
      `tatsächlich ${fmt(fc.v)} m/s · Bildalter ${fmt((I.age || 0) * 1000, 0)} ms`);
    set('v5', I.vRef != null ? `Soll ${fmt(I.vRef)} m/s` : !fc ? '–' : S.mode === 'ki' ? (I.blind ? 'blind' : 'Gas 0') : 'aus');
    set('u5', I.note || '');
    set('v6', r ? `Gas ${r.gas}${r.btn ? ' + Taste' : ''}` : '–'); set('u6', I.look != null ? `wirkt erst ${fmt(I.look * 100, 0)} cm weiter` : '');
    set('v7', ad.lat ? `${fmt(ad.lat * 1000, 0)} ms` : '–');
    set('u7', drop ? 'BLE unterbrochen' : ad.failsafe ? 'Failsafe: Gas 0' : `Bild → Gas am Auto · Regeltakt 60 Hz`);
    const out = fc && ad.out[fc.id];
    set('gasBig', String(r ? r.gas : 0));
    segs.forEach((s, i) => s.classList.toggle('on', !!out && i < out.gas));
    $('lamp').classList.toggle('on', !!(out && out.btn));
    $('bytes').innerHTML = ((lastC && lastC.payload) || []).map(b => `<span>${b.toString(16).padStart(2, '0').toUpperCase()}</span>`).join('') +
      `<span style="background:none;color:var(--mut)">${drop ? 'wird nicht zugestellt' : ''}</span>`;
    const nK = kiCars().length;
    set('adState', !nK ? 'kein KI-Auto, sendet nichts' : ad.failsafe ? `Failsafe aktiv: seit ${fmt((W.t - ad.lastRx) * 1000, 0)} ms kein Befehl, sendet Gas 0` :
      `${drop ? 'keine neuen Befehle, hält die letzten noch bis 100 ms' : 'synchron'} · sendet für ${nK} KI-Auto${nK > 1 ? 's' : ''} in ${nK > 1 ? 'deren' : 'seinem'} Reglerslot · ${ad.rx} Pakete empfangen`);
    const parts = [['Belichten, Auslesen', P.READOUT], ['Auswertung', vis.procEff], ['Bild bis Entscheidung (Ø)', ad.wImg || 0], ['Warten auf BLE', ad.wBle || 0], ['Warten auf Funkrahmen', ad.wRadio || 0]];
    const tot = parts.reduce((a, p) => a + p[1], 0), full = Math.max(0.1, tot * 1.05);
    $('bars').innerHTML = parts.map(([n, v]) => `<div><span>${n}</span><span><span class="b" style="width:${Math.min(100, v / full * 100)}%"></span></span><em>${fmt(v * 1000, 0)} ms</em></div>`).join('') +
      `<div class="sum"><span><b>Summe</b></span><span><span class="b" style="width:${Math.min(100, tot / full * 100)}%"></span></span><em><b>${fmt(tot * 1000, 0)} ms</b></em></div>`;
  }

  // Rennleitung: Ampel und Meldung im Bild, Tabelle mit Strafpunkten, Verlauf
  let rlLogN = -1;
  function updateRL() {
    const rl = B.rl, cu = W.cu, lamps = $('ampel').children, go = rl.goT != null && W.t - rl.goT < 1.2 && cu.power;
    for (let i = 0; i < 5; i++) lamps[i].classList.toggle('on', i < cu.lights);
    $('ampel').classList.toggle('go', go);
    const msg = $('rlMsg'); msg.textContent = rl.msg || (S.rl ? 'Rennen läuft' : 'Rennleitung aus');
    msg.classList.toggle('stop', rl.phase === 'stop');
    $('rlGo').hidden = !(rl.phase === 'stop' && rl.gone.size && W.t - rl.tStop > 4);
    const name = id => (W.cars.find(c => c.id === id) || {}).name || id;
    $('rlTab').innerHTML = '<tr><th>Auto</th><th>Abflüge</th><th>Unfälle</th><th>Strafpunkte</th></tr>' + W.cars.map(c => {
      const inc = rl.incidents.filter(x => x.ids.includes(c.id) && x.kind !== 'Abflug').length;
      return `<tr><td><span class="chip" style="display:inline-block;width:11px;height:11px;border-radius:3px;background:${chipBg(c.cls)}"></span> ${c.name}</td><td>${rl.alarms.filter(a => a.id === c.id).length}</td><td>${inc}</td><td>${rl.pen[c.id] || 0}</td></tr>`; }).join('');
    if (rl.incidents.length !== rlLogN) {
      rlLogN = rl.incidents.length;
      $('rlLog').innerHTML = rl.incidents.slice(-12).reverse().map(x => `<li><b>${fmt(x.t, 1)} s</b> ${x.text || x.kind}</li>`).join('') || '<li>noch nichts passiert</li>';
    }
    const q = K.rlScore(W, B), st = rl.stops.filter(x => x.tGo != null);
    $('rlStats').textContent = `Gegen die Wahrheit der Simulation (die Rennleitung kennt sie nicht): ${q.crashes} Abflüge, davon ${q.detected} erkannt` +
      (q.latMean != null ? ` nach im Mittel ${fmt(q.latMean * 1000, 0)} ms` : '') + (q.covered ? `, ${q.covered} im ohnehin stehenden Rennen` : '') + (q.missed ? `, ${q.missed} nicht bemerkt (verdeckt)` : '') +
      `; Fehlalarme ${q.falseAlarms}; Unfälle ${q.accidents}, Schuld richtig ${q.blameOk}${q.blameBad ? ', falsch ' + q.blameBad : ''}${q.blameUnclear ? ', unklar ' + q.blameUnclear : ''}` +
      `; ${rl.stops.length} Stopps${st.length ? `, Stillstand im Mittel ${fmt(st.reduce((a, x) => a + x.tGo - x.t, 0) / st.length, 1)} s` : ''}.`;
  }

  // ---------- Schleife ----------
  const sceneBox = $('sceneBox');
  function resize() { const r = sceneBox.getBoundingClientRect(); renderer.setSize(r.width, r.height, false); view.aspect = r.width / Math.max(1, r.height); view.updateProjectionMatrix(); }
  const ro = new ResizeObserver(resize); ro.observe(sceneBox); resize();
  let lastNow = performance.now(), lastUI = 0, vehTick = 0;
  function draw() {
    placeCars(); placeHelpers(); updateView();
    rig.visible = S.view !== 'cam'; helpers.visible = S.view !== 'cam';
    renderer.render(scene, view);
    rig.visible = true; helpers.visible = true;
    if (freshFrame) { drawCam(); freshFrame = false; }
    drawMap();
  }
  function frame(now) {
    const dt = Math.min(0.05, (now - lastNow) / 1000); lastNow = now;
    if (running) advance(dt * (S.slow ? 0.25 : 1));
    draw();
    if (now - lastUI > 120) { updateUI(); drawTel(); lastUI = now; if (++vehTick % 4 === 0) { updateVehTable(); updateVehLimits(); } }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  // ---------- Bedienung ----------
  const RESET_ON = new Set(['track', 'nKI', 'nOpp', 'player']);
  for (const id of ['track', 'nKI', 'nOpp', 'oppGas', 'oppSw', 'fps', 'res', 'mode', 'konst', 'risk', 'ble', 'noise', 'slow', 'view', 'camPos', 'focus', 'rl', 'unfall', 'marshal', 'player', 'plGas', 'tank'])
    for (const ev of ['input', 'change']) $(id).addEventListener(ev, () => {
      const old = { ...S }; readUI(); plUpdate();
      if (RESET_ON.has(id) && S[id] !== old[id]) { resetWorld(); return; }
      if (S.res !== old.res) { [CW, CH] = RES[S.res]; allocBuffers(); setCam(S.cam); lastF = null; return; }
      if (S.cam !== old.cam) setCam(S.cam);
      if (S.focus !== old.focus) { telem = { cur: newLap(), prev: null, slipMarks: [] }; prevS = null; }
    });
  $('run').addEventListener('click', () => { running = !running; $('run').textContent = running ? 'Pause' : 'Weiter'; });
  $('reset').addEventListener('click', () => { resetWorld(); updateUI(); });
  $('drop').addEventListener('click', () => { dropUntil = W.t + 1; });

  // Testschnittstelle: window.sim.advance(sekunden) läuft auch ohne sichtbaren Tab
  window.sim = {
    advance(sec) { advance(sec); draw(); updateUI(); drawTel(); updateVehTable(); updateVehLimits(); return this.stats(); },
    veh: (cls, patch) => { const v = vehOf(cls); if (patch) { Object.assign(v, patch); v.ver++; buildVehEditor(true); } return v; },
    stats() {
      const c = x => ({ id: x.id, lap: x.lap, best: x.best && +x.best.toFixed(2), slips: x.slips, slides: x.slides, knocks: x.knocks, betaMax: +(x.betaMax * 57.3).toFixed(0), why: x.offWhy, changes: x.changes,
        pits: x.pits, fuel: +x.fuel.toFixed(2), fuelMin: +x.fuelMin.toFixed(2), empty: +x.empty.toFixed(2) });
      const n = vis.n || 1;
      return { t: +W.t.toFixed(2), track: tr.key, fps: S.fps, cars: W.cars.map(c), bumps: W.bumps,
        vision: { n: vis.n, meanS_cm: +(vis.mS / n * 100).toFixed(2), meanO_cm: +(vis.mO / n * 100).toFixed(2), rmsS_cm: +(Math.sqrt(vis.sS / n) * 100).toFixed(2), rmsO_cm: +(Math.sqrt(vis.sO / n) * 100).toFixed(2),
          maxS_cm: +(vis.maxS * 100).toFixed(1), maxO_cm: +(vis.maxO * 100).toFixed(1), laneMiss: vis.laneMiss, notSeen: vis.miss, twoCands: vis.two, partial: vis.partial || 0, partialAway: vis.partialFlat || 0, frames: vis.frames, proc_ms: +(vis.proc * 1000).toFixed(2) },
        id: { n: vis.idN, swaps: vis.idSwap, reinit: B.reinits || 0 }, app: appStats && { n: appStats.n, right: appStats.right, area: appStats.area, numPx: +appStats.numPx.toFixed(1), conf: appStats.conf, ms: appStats.ms }, res: [CW, CH],
        pred: { n: vis.pN, rms_cm: +(Math.sqrt(vis.pE2 / Math.max(1, vis.pN)) * 100).toFixed(1), max_cm: +(vis.pMax * 100).toFixed(1) },
        cal: calInfo && { rms_px: +calInfo.rms.toFixed(2), mean_px: +calInfo.mean.toFixed(2), max_px: +calInfo.max.toFixed(2), ms: calInfo.ms, fov: +calInfo.fov.toFixed(1) },
        lat_ms: +(W.ad.lat * 1000).toFixed(1), cam: camCam.position.toArray().map(v => +v.toFixed(2)),
        rl: (({ falseList, ...q }) => ({ ...q, phase: B.rl.phase, msg: B.rl.msg, pen: B.rl.pen, lights: W.cu.lights, power: W.cu.power }))(K.rlScore(W, B)) };
    },
    set(id, v) { const e = $(id); if (e.type === 'checkbox') e.checked = v; else e.value = v; e.dispatchEvent(new Event('change')); },
    reset(seed) { if (seed != null) { TEST.on = true; TEST.seed = seed; } else TEST.on = false; resetWorld(); },
    debug: () => ({ W, B, S, lastC, lastF, K, bg, CW, CH, truePose, calInfo }), // nur für Tests: interner Zustand
    pause(p) { running = !p; $('run').textContent = running ? 'Pause' : 'Weiter'; },
  };
}
