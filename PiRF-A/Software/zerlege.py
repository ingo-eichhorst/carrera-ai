#!/usr/bin/env python3
"""Läuft auf dem Mac: sucht in Mitschnitten von lausch.py echte nRF24-Pakete.   python3 zerlege.py mitschnitt.txt …

Ein Paket gilt als echt, wenn die Prüfsumme stimmt UND derselbe Absender im selben Format mehrmals vorkommt. Eine einzelne passende
Prüfsumme ist oft Zufall, weil je Treffer Hunderte Lagen und Längen probiert werden."""
import argparse
import collections
import sys

CRC = {16: (0x1021, 0xffff), 8: (0x07, 0xff)}      # Polynom, Startwert wie im nRF24
MIN_BYTE, KOPF = 5, 3                               # kürzestes Paket ab Adresse; Bytes, die den Absender kennzeichnen
Paket = collections.namedtuple('Paket', 'zeit kanal art crc laenge daten')


def _tabelle(breite):
    poly, _ = CRC[breite]
    oben, maske, t = 1 << breite - 1, (1 << breite) - 1, []
    for b in range(256):
        c = b << breite - 8
        for _ in range(8):
            c = (c << 1 ^ poly if c & oben else c << 1) & maske
        t.append(c)
    return t


TABELLE = {b: _tabelle(b) for b in CRC}


def crc_bits(wert, bits, breite=16):
    """Prüfsumme über die obersten `bits` Bits von wert (MSB zuerst), auch wenn bits kein Vielfaches von 8 ist."""
    poly, c = CRC[breite]
    for i in range(bits - 1, -1, -1):
        c = (c << 1 ^ (poly if (c >> breite - 1 ^ wert >> i) & 1 else 0)) & (1 << breite) - 1
    return c


def kandidaten(roh, breiten=(16,)):
    """Alle (art, crc-breite, bytes, daten) in einem Treffer, deren Prüfsumme stimmt. art: 'einfach' oder 'enhanced' (9 Bit Steuerfeld)."""
    n0, w0 = len(roh) * 8, int.from_bytes(roh, 'big')
    # Trifft die Suchadresse schon das erste Adressbit mit, fehlt es am Anfang: beide Werte probieren
    lagen = [(w0, n0 + 1), (1 << n0 | w0, n0 + 1)] + [(w0 & (1 << n0 - s) - 1, n0 - s) for s in range(8)]
    for wert, n in lagen:
        for breite in breiten:
            poly, c = CRC[breite]
            t, maske = TABELLE[breite], (1 << breite) - 1
            for k in range(1, (n - breite) // 8 + 1):
                c = (c << 8 & maske) ^ t[c >> breite - 8 ^ wert >> n - 8 * k & 255]
                if k < MIN_BYTE:
                    continue
                if wert >> n - 8 * k - breite & maske == c:
                    yield 'einfach', breite, k, (wert >> n - 8 * k).to_bytes(k, 'big')
                r = n - 8 * k - 1
                if r >= breite:
                    c1 = (c << 1 ^ (poly if (c >> breite - 1 ^ wert >> r) & 1 else 0)) & maske
                    if wert >> r - breite & maske == c1:
                        yield 'enhanced', breite, k, (wert >> r << 7).to_bytes(k + 1, 'big')


def eintoenig(daten):
    """Rauschen aus lauter gleichen oder abwechselnden Bits."""
    return len(set(daten[:-1])) <= 2


def lies(zeilen):
    for z in zeilen:
        t, kanal, _, h = z.split()
        yield float(t), int(kanal), bytes.fromhex(h)


def suche(treffer, breiten=(16,), mindestens=3):
    """Gruppen echter Pakete: {(art, crc, laenge, kopf): [Paket, …]}, häufigste zuerst.

    Endet ein Format ein Bit neben dem anderen, passt die Prüfsumme bei etwa der Hälfte der Pakete auch dort. Das richtige Format
    passt immer. Deshalb erklärt jeweils die größte Gruppe ihre Treffer, und nur der Rest zählt für die anderen. Bei Gleichstand gilt
    das kürzere: Nach dem Sendeende liefert das Modul oft Nullen, und dann passt die Prüfsumme auch ein Bit später."""
    g = collections.defaultdict(dict)
    for i, (zeit, kanal, roh) in enumerate(treffer):
        for art, breite, k, daten in kandidaten(roh, breiten):
            if not eintoenig(daten):
                g[art, breite, k, daten[:KOPF]][i] = Paket(zeit, kanal, art, breite, k, daten)
    ergebnis, erklaert = {}, set()
    while g:
        s = max(g, key=lambda s: (len(g[s].keys() - erklaert), -s[2], s[0] == 'einfach'))
        rest = g[s].keys() - erklaert
        if len(rest) < mindestens:
            break
        ergebnis[s] = [g[s][i] for i in sorted(rest)]
        erklaert |= rest
        del g[s]
    return ergebnis


def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dateien', nargs='+')
    cli.add_argument('--crc8', action='store_true', help='auch 8-Bit-Prüfsummen probieren (mehr Zufallstreffer)')
    cli.add_argument('--mindestens', type=int, default=3)
    a = cli.parse_args(args)
    treffer = []
    for d in a.dateien:
        with open(d) as f:
            treffer += lies(f)
    gruppen = suche(treffer, (16, 8) if a.crc8 else (16,), a.mindestens)
    print('%d Treffer gelesen, %d Absender gefunden' % (len(treffer), len(gruppen)))
    for (art, breite, k, kopf), l in gruppen.items():
        print('\n%s • CRC-%d • %d Byte ab Adresse • Kopf %s • %d Pakete auf %d Kanälen'
              % (art, breite, k, kopf.hex(' '), len(l), len({p.kanal for p in l})))
        for daten, n in collections.Counter(p.daten for p in l).most_common(12):
            print('  %4d×  %s' % (n, daten.hex(' ')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
