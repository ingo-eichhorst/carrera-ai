/* QR-Code für die Adresse der Regler-Seite. Immer Version 4 (33 × 33), Fehlerkorrektur L, Maske 0; fasst 78 Byte. */
'use strict';
function qrCode(text) {                                       // Matrix aus true (dunkel) und false; null, wenn der Text zu lang ist
  const N = 33, DATEN = 80, EC = 20, bytes = [...new TextEncoder().encode(text)];
  if (bytes.length > 78) return null;
  let bits = '0100' + bytes.length.toString(2).padStart(8, '0') + bytes.map(b => b.toString(2).padStart(8, '0')).join('') + '0000';
  bits = bits.slice(0, DATEN * 8);
  bits = bits.padEnd(Math.ceil(bits.length / 8) * 8, '0');
  const woerter = bits.match(/.{8}/g).map(b => parseInt(b, 2));
  for (let i = 0; woerter.length < DATEN; i++) woerter.push(i % 2 ? 17 : 236);

  const exp = [], log = [];                                   // Reed-Solomon in GF(256), Polynom 0x11d
  for (let i = 0, x = 1; i < 255; i++) { exp[i] = x; log[x] = i; x = x << 1 ^ (x & 128 ? 285 : 0); }
  const mal = (a, b) => a && b ? exp[(log[a] + log[b]) % 255] : 0;
  let gen = [1];
  for (let i = 0; i < EC; i++) gen = [...gen, 0].map((g, j) => g ^ (j ? mal(gen[j - 1], exp[i]) : 0));
  const rest = [...woerter, ...Array(EC).fill(0)];
  for (let i = 0; i < DATEN; i++) { const f = rest[i]; if (f) gen.forEach((g, j) => { rest[i + j] ^= mal(g, f); }); }
  const strom = [...woerter, ...rest.slice(DATEN)].map(b => b.toString(2).padStart(8, '0')).join('');

  const m = Array.from({ length: N }, () => Array(N).fill(null));
  const setze = (r, c, an) => { if (r >= 0 && c >= 0 && r < N && c < N) m[r][c] = !!an; };
  for (const [r0, c0] of [[3, 3], [3, N - 4], [N - 4, 3]])    // drei Suchmuster mit hellem Rand
    for (let r = -4; r <= 4; r++) for (let c = -4; c <= 4; c++) { const d = Math.max(Math.abs(r), Math.abs(c)); setze(r0 + r, c0 + c, d !== 4 && d !== 2); }
  for (let i = 8; i < N - 8; i++) { setze(6, i, i % 2 === 0); setze(i, 6, i % 2 === 0); }
  for (let r = -2; r <= 2; r++) for (let c = -2; c <= 2; c++) setze(26 + r, 26 + c, Math.max(Math.abs(r), Math.abs(c)) !== 1);
  [...'111011111000100'].forEach((b, i) => {                  // Formatangabe L, Maske 0, an beiden Stellen
    const an = b === '1';
    if (i < 6) setze(8, i, an); else if (i === 6) setze(8, 7, an); else if (i === 7) setze(8, 8, an); else if (i === 8) setze(7, 8, an); else setze(14 - i, 8, an);
    if (i < 7) setze(N - 1 - i, 8, an); else setze(8, N - 15 + i, an);
  });
  setze(N - 8, 8, true);
  let k = 0;
  for (let c = N - 1, hoch = true; c > 0; c -= 2, hoch = !hoch) {
    if (c === 6) c--;
    for (let i = 0; i < N; i++) for (const s of [c, c - 1]) {
      const r = hoch ? N - 1 - i : i;
      if (m[r][s] === null) m[r][s] = (strom[k++] === '1') !== ((r + s) % 2 === 0);
    }
  }
  return m;
}
function qrBild(text) {                                       // fertiges SVG-Element mit Ruhezone
  const m = qrCode(text);
  if (!m) return null;
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'), weg = document.createElementNS(ns, 'path');
  svg.setAttribute('viewBox', '-4 -4 41 41');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'QR-Code: ' + text);
  svg.setAttribute('shape-rendering', 'crispEdges');
  weg.setAttribute('d', m.flatMap((z, r) => z.map((an, c) => an ? `M${c} ${r}h1v1h-1z` : '')).join(''));
  svg.append(weg);
  return svg;
}
if (typeof module !== 'undefined') module.exports = { qrCode };
