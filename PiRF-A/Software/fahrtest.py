#!/usr/bin/env python3
"""Läuft auf dem Mac: erster Fahrversuch über regler.py auf dem Pi. SENDET.   python3 fahrtest.py FAHRER [--gas 40] [--mal 2]

Ablauf: 5 s Gas 0, dann je Durchgang 2 s ansteigen, 1 s halten, 3 s Gas 0. Strg+C beendet, der Pi nimmt dann das Gas weg."""
import argparse
import subprocess
import sys
import time


def verlauf(gas, mal):
    """(Dauer in s, Gas als Funktion des Anteils)"""
    yield 5, lambda x: 0
    for _ in range(mal):
        yield 2, lambda x: round(gas * x)
        yield 1, lambda x: gas
        yield 3, lambda x: 0


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('fahrer', type=int, choices=range(1, 7))
    cli.add_argument('--gas', type=int, default=40, choices=range(0, 128), metavar='0-127')
    cli.add_argument('--mal', type=int, default=2)
    cli.add_argument('--pi', default='ingo@pirf1.local')
    a = cli.parse_args()
    dauer = sum(d for d, _ in verlauf(a.gas, a.mal))
    fern = 'cd pirf && sudo python3 -B regler.py %d --max-gas %d --sekunden %d' % (a.fahrer, a.gas, dauer + 5)
    s = subprocess.Popen(['ssh', '-T', '-o', 'BatchMode=yes', a.pi, fern], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        if s.stdout.readline().strip() != 'BEREIT':
            return s.wait(10) or 1
        for d, f in verlauf(a.gas, a.mal):
            t0, alt = time.monotonic(), None
            while (x := (time.monotonic() - t0) / d) < 1:
                g = f(x)
                if g >> 3 != alt:
                    alt = g >> 3
                    print(time.strftime('%H:%M:%S'), 'Gasstufe', alt, flush=True)
                s.stdin.write('%d 0\n' % g)
                s.stdin.flush()
                time.sleep(.02)
    except (KeyboardInterrupt, BrokenPipeError):
        print('Abgebrochen', file=sys.stderr)
    finally:
        try:
            s.stdin.close()             # Pi: Gas 0, dann Ende
        except BrokenPipeError:
            pass
    print(s.stdout.read().strip())
    return s.wait(10)


if __name__ == '__main__':
    sys.exit(main())
