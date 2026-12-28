#!/usr/bin/env python3
"""Läuft auf dem Mac: Was macht das Auto, wenn der Sender plötzlich verstummt? SENDET. Auto aufbocken!   python3 ausfalltest.py 5

5 s fahren, 5 s kein Senden, dann Gas 0. Der Mac sagt die Schritte an."""
import argparse
import subprocess
import sys
import threading
import time

ANSAGE = {'STUMM': 'Sender aus', 'GAS 0': 'Gas null'}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('fahrer', type=int, choices=range(1, 7))
    cli.add_argument('--gas', type=int, default=40, choices=range(0, 128), metavar='0-127')
    cli.add_argument('--pi', default='ingo@pirf1.local')
    a = cli.parse_args()
    fern = 'cd pirf && sudo python3 -B regler.py %d --max-gas %d --sekunden 30 --ausfall 5 5' % (a.fahrer, a.gas)
    s = subprocess.Popen(['ssh', '-T', '-o', 'BatchMode=yes', a.pi, fern], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    if s.stdout.readline().strip() != 'BEREIT':
        return s.wait(10) or 1

    def gas_geben():
        try:
            while True:
                s.stdin.write('%d 0\n' % a.gas)
                s.stdin.flush()
                time.sleep(.02)
        except (BrokenPipeError, ValueError):
            pass
    threading.Thread(target=gas_geben, daemon=True).start()
    print(time.strftime('%H:%M:%S'), 'Gas', flush=True)
    subprocess.Popen(['say', 'Gas'])
    for z in s.stdout:
        z = z.strip()
        print(time.strftime('%H:%M:%S'), z, flush=True)
        if z in ANSAGE:
            subprocess.Popen(['say', ANSAGE[z]])
    return s.wait(10)


if __name__ == '__main__':
    sys.exit(main())
