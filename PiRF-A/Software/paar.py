#!/usr/bin/env python3
"""Run the link test from macOS over established SSH key access. No remote files."""
import argparse
from pathlib import Path
import re
import selectors
import subprocess as sp
import sys
import time

def host(name):
    if not re.fullmatch(r'(?:[a-zA-Z0-9_][a-zA-Z0-9_.-]*@)?[a-zA-Z0-9_][a-zA-Z0-9_.-]*', name):
        raise argparse.ArgumentTypeError('Bitte SSH-Alias oder Benutzer@Host angeben')
    return name

def run(target, mode, rate, source):
    cmd = ['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=6',target,
           'python3','-u','-',mode,'--rate',str(rate)]
    proc = sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE)
    try:
        proc.stdin.write(source)
        proc.stdin.close()
        return proc
    except BaseException:
        stop(proc)
        raise

def stop(proc):
    if proc.poll() is None:
        proc.kill()
    proc.wait()
    proc.stdout.close()

def line(proc, limit):
    with selectors.DefaultSelector() as sel:
        sel.register(proc.stdout,selectors.EVENT_READ)
        if not sel.select(limit):
            raise TimeoutError('Zeitüberschreitung beim Start der Gegenstelle')
        return proc.stdout.readline().decode().strip()

def pair(tx, rx, rate, source):
    print(f"{tx} → {rx} • {rate} kbit/s • 2440 MHz • 200 Pakete",flush=True)
    receiver = run(rx, 'rx', rate, source)
    try:
        if line(receiver, 13) != "RX BEREIT":
            raise RuntimeError("RX ist nicht bereit. SSH-Schlüssel, SPI und Python-Pakete prüfen.")
        sender = run(tx, 'tx', rate, source)
        try:
            sender.wait(timeout=15)
            print(sender.stdout.read().decode().strip(),flush=True)
            if sender.returncode:
                raise RuntimeError("TX abgebrochen")
        finally:
            stop(sender)
        receiver.wait(timeout=23)
        print(receiver.stdout.read().decode().strip(),flush=True)
        if receiver.returncode not in (0,3):
            raise RuntimeError("RX fehlgeschlagen")
        return receiver.returncode
    finally:
        stop(receiver)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sender',type=host)
    p.add_argument('empfaenger',type=host)
    p.add_argument('--alle',action='store_true',help='drei Datenraten in beiden Richtungen')
    a=p.parse_args()
    if a.sender.split('@')[-1] == a.empfaenger.split('@')[-1]:
        p.error("Zwei verschiedene Pis angeben")
    source=Path(__file__).with_name('pirf.py').read_bytes()
    status=0
    directions=[(a.sender,a.empfaenger)]
    if a.alle:
        directions.append((a.empfaenger,a.sender))
    for tx,rx in directions:
        for rate in ([1000,250,2000] if a.alle else [1000]):
            status=max(status,pair(tx,rx,rate,source))
            time.sleep(.2)
    return status

if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,sp.SubprocessError,RuntimeError) as exc:
        print(f"PiRF • {exc}",file=sys.stderr)
        sys.exit(2)
