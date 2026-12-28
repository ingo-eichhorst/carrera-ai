// Lagesensor der Regler-Seite.   node --test test_regler.js
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const quelltext = fs.readFileSync(path.join(__dirname, 'web', 'regler.js'), 'utf8');
const lageAus = new Function(quelltext.match(/function lageAus[\s\S]*?\n}\n/)[0] + 'return lageAus;')();
const g = 180 / Math.PI;

// Das Handy steht `vor` Grad aufrecht zum Menschen und ist um `seite` Grad zur Seite gekippt; dazu passende Sensorwerte.
function sensorwerte(vor, seite, drehung) {
  const v = vor / g, s = seite / g, w = drehung / g;
  const rechts = Math.sin(s), hoch = Math.cos(s) * Math.sin(v), z = Math.cos(s) * Math.cos(v);
  const x = rechts * Math.cos(w) + hoch * Math.sin(w), y = -rechts * Math.sin(w) + hoch * Math.cos(w);
  const beta = Math.atan2(y, Math.sign(z) * Math.hypot(x, z));                // gamma bleibt laut Norm zwischen -90 und 90
  return { beta: beta * g, gamma: Math.atan2(-x / Math.cos(beta), z / Math.cos(beta)) * g };
}

test('dieselbe Haltung ergibt hochkant und quer dieselbe Lage', () => {
  for (const drehung of [0, 90, 180, -90])
    for (const vor of [5, 30, 60, 85, 110, -20])
      for (const seite of [0, 25, -25]) {
        const l = lageAus(sensorwerte(vor, seite, drehung), drehung);
        assert.ok(Math.abs(l.vor - vor) < .01 && Math.abs(l.seite - seite) < .01, JSON.stringify({ drehung, vor, seite, l }));
      }
});

test('hochkant: beta ist die Neigung nach vorn', () => {
  assert.ok(Math.abs(lageAus({ beta: 45, gamma: 0 }, 0).vor - 45) < 1e-9);
  assert.ok(Math.abs(lageAus({ beta: 0, gamma: 0 }, 0).vor) < 1e-9);
});
