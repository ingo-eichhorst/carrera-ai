// Tests für web/ton.js: Welches Geräusch gehört zu welchem Wechsel im Rennstand?   node --test test_ton.js
'use strict';
const test = require('node:test'), assert = require('node:assert'), fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const { ereignisse, GERAEUSCHE, RANG, KLANG, tonHat } = vm.runInNewContext(
  fs.readFileSync(path.join(__dirname, 'web', 'ton.js'), 'utf8') + '\n;({ ereignisse, GERAEUSCHE, RANG, KLANG, tonHat })');

const auto = (nr, platz, runden, letzte_ms = null, beste_ms = letzte_ms, mehr = {}) =>
  ({ nr, platz, runden, letzte_ms, beste_ms, fertig: false, tank: null, in_box: false, ...mehr });
const stand = (zeilen = [], mehr = {}) =>
  ({ phase: 'laeuft', ampel: 0, sieger: null, ziel_runden: 10, runde: 1 + Math.max(0, ...zeilen.map(f => f.runden)), zeilen, ...mehr });
const hoert = (alt, neu) => [...ereignisse(alt, neu)].map(e => e.art + (e.nr ? ' ' + e.nr : ''));
const folge = staende => staende.slice(1).map((s, i) => hoert(staende[i], s).join());

test('jedes Ereignis hat genau einen Schalter und einen Klang', () => {
  const bei = GERAEUSCHE.flatMap(g => [...g.bei]);
  assert.deepEqual([...bei].sort(), Object.keys(KLANG).sort());
  assert.deepEqual([...RANG, 'ueberfahrt'].sort(), [...bei].sort());
});
test('Seite gerade geöffnet oder nichts passiert: still', () => {
  const s = stand([auto(1, 1, 3, 5000)]);
  assert.deepEqual(hoert(null, s), []);
  assert.deepEqual(hoert(s, s), []);
});
test('Startampel: Knopf, fünf Lichter, los', () => {
  const s = [0, 1, 2, 3, 4, 5, 6, 7].map(ampel => stand([], { phase: 'ampel', ampel }));
  assert.deepEqual(folge([...s, stand()]), ['licht', 'licht', 'licht', 'licht', 'licht', 'licht', '', 'los']);
  assert.deepEqual(hoert(s[3], stand([], { phase: 'ampel', ampel: 9 })), ['fehlstart']);
});
test('erste Überfahrt, Bestzeit aller, eigene Bestzeit, langsame Runde', () => {
  const b = auto(2, 1, 4, 5000);
  assert.deepEqual(folge([
    stand([b], { phase: 'training' }),
    stand([b, auto(1, 2, 0)], { phase: 'training' }),
    stand([b, auto(1, 2, 1, 6000)], { phase: 'training' }),
    stand([b, auto(1, 2, 2, 5500)], { phase: 'training' }),
    stand([b, auto(1, 2, 3, 5800, 5500)], { phase: 'training' }),
    stand([auto(1, 1, 4, 4900), b], { phase: 'training' }),
  ]), ['ueberfahrt 1', 'ueberfahrt 1', 'ueberfahrt 1,eigene 1', 'ueberfahrt 1', 'ueberfahrt 1,bestzeit 1']);
});
test('erste Runde überhaupt ist noch keine Bestzeit, das Pace-Car nie', () => {
  assert.deepEqual(hoert(stand([auto(1, 1, 0)]), stand([auto(1, 1, 1, 5000)])), ['ueberfahrt 1']);
  assert.deepEqual(hoert(stand([auto(1, 1, 1, 5000), auto(8, null, 1, 7000)]), stand([auto(1, 1, 1, 5000), auto(8, null, 2, 4000)])), ['ueberfahrt 8']);
});
test('Führungswechsel nur im Rennen', () => {
  const a = [auto(1, 1, 3, 5000), auto(2, 2, 3, 5100)], b = [auto(2, 1, 4, 5200, 5100), auto(1, 2, 3, 5000)];
  assert.deepEqual(hoert(stand(a), stand(b)), ['ueberfahrt 2', 'fuehrung 2']);
  assert.deepEqual(hoert(stand(a, { phase: 'training' }), stand(b, { phase: 'training' })), ['ueberfahrt 2']);
});
test('letzte Runde, Sieg, Zieleinlauf, Rennende', () => {
  const z = { fertig: true };
  assert.deepEqual(folge([
    stand([auto(1, 1, 8, 5000), auto(2, 2, 8, 5000)]),
    stand([auto(1, 1, 9, 5000), auto(2, 2, 8, 5000)]),
    stand([auto(1, 1, 9, 5000), auto(2, 2, 9, 5000)]),
    stand([auto(1, 1, 10, 5000, 5000, z), auto(2, 2, 9, 5000)], { sieger: 1, runde: 10 }),
    stand([auto(1, 1, 10, 5000, 5000, z), auto(2, 2, 10, 5000, 5000, z)], { sieger: 1, runde: 10 }),
    stand([auto(1, 1, 10, 5000, 5000, z), auto(2, 2, 10, 5000, 5000, z)], { sieger: 1, runde: 10, phase: 'ziel' }),
  ]), ['ueberfahrt 1,letzte', 'ueberfahrt 2', 'ueberfahrt 1,sieg 1', 'ueberfahrt 2,ziel 2', '']);
});
test('Unterbrechung, Tank, Box, neues Rennen', () => {
  const s = (tank, in_box = false, mehr) => stand([auto(1, 1, 3, 5000, 5000, { tank, in_box })], mehr);
  assert.deepEqual(folge([s(3), s(2), s(1), s(1, true), s(9, true), s(9), s(9, false, { phase: 'pause' }), s(9), stand([], { phase: 'ampel' })]),
    ['tank 1', '', 'box 1', '', '', 'pause', 'weiter', '']);
});
test('Arcade: Karten klingen, geschenkte und gestrichene Runden stören die Zieldurchfahrt nicht', () => {
  const karte = (id, gut) => ({ id, art: gut ? 'bonus' : 'panne', karte: { gut, nr: 1 } });
  const s = (runden, gefahren, meldungen) => stand([auto(1, 1, runden, 5000, 5000, { gefahren })], { modus: 'arcade', runde: 1, meldungen });
  assert.deepEqual(folge([s(4, 4, [karte(1, true)]), s(4, 5, [karte(1, true), karte(2, false)]), s(5, 5, [karte(2, false), karte(3, true)]), s(5, 5, [karte(3, true)])]),
    ['panne 1,ueberfahrt 1', 'bonus 1', '']);
});
test('Qualifying: Horn nach Ablauf, Fanfare für die Pole, kein Führungswechsel und kein Zieleinlauf', () => {
  const m = { modus: 'qualifying', meldungen: [] }, z = { fertig: true };
  assert.deepEqual(folge([
    stand([auto(1, 1, 2, 5000), auto(2, 2, 2, 5100)], m),
    stand([auto(2, 1, 3, 4900), auto(1, 2, 2, 5000)], m),
    stand([auto(2, 1, 3, 4900), auto(1, 2, 2, 5000)], { ...m, meldungen: [{ id: 7, art: 'zeit' }] }),
    stand([auto(2, 1, 3, 4900), auto(1, 2, 3, 5200, 5000, z)], { ...m, meldungen: [{ id: 7, art: 'zeit' }] }),
    stand([auto(2, 1, 4, 5300, 4900, z), auto(1, 2, 3, 5200, 5000, z)], { ...m, sieger: 2, phase: 'ziel' }),
  ]), ['ueberfahrt 2,bestzeit 2', 'zeit', 'ueberfahrt 1', 'ueberfahrt 2,sieg 2']);
});

test('von mehreren Tabs macht immer genau einer Ton, der zuletzt benutzte', () => {
  const hat = zeiten => {
    const tabs = zeiten.map((zeit, i) => ({ id: 'tab' + i, zeit }));
    return tabs.map(t => tonHat(t, new Map(tabs.filter(a => a !== t).map(a => [a.id, a.zeit])))).flatMap((ja, i) => ja ? [i] : []);
  };
  assert.deepEqual(hat([5]), [0]);
  assert.deepEqual(hat([5, 9, 7, 1]), [1]);
  assert.deepEqual(hat([5, 5, 5]), [2]);
});
