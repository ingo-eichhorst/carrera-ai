// Schreibt strecke.json für die Kamera (plan.py) aus dem Streckenplan der Simulation.
//   node strecke_export.js [Name]      Name wie in sim/kern.js, ohne: aktuell
'use strict';
const fs = require('fs'), path = require('path'), K = require(path.join(__dirname, '..', 'sim', 'kern.js'));
const name = process.argv[2] || 'aktuell', t = K.makeTrack(name), rund = p => p.map(v => +v.toFixed(4));
const aus = { name, L: t.L, zaehler: t.segs[0].len / 2, weichen: t.sw.map(w => w.s), box: t.pit ? [t.pit.a, t.pit.b, t.pit.c, t.pit.d] : null, spur: K.P.LANE, s: [], k: [], mitte: [], quer: [], boxspur: [] };
for (let i = 0; i < t.N; i += 2) {
  const s = i * t.ds, m = K.lanePt(t, i, 0), a = K.lanePt(t, i, 1);
  aus.s.push(+s.toFixed(4)); aus.k.push(+t.k[i].toFixed(4)); aus.mitte.push(rund(m)); aus.quer.push(rund(a.map((v, j) => v - m[j])));
  aus.boxspur.push(K.inPitZone(t, s) ? +K.pitO(t, s).toFixed(4) : null);
}
fs.writeFileSync(path.join(__dirname, 'strecke.json'), JSON.stringify(aus));
console.log(name, t.L.toFixed(2) + ' m', aus.s.length + ' Punkte');
