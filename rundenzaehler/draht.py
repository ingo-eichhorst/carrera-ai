"""Draht vom Cockpit zu den virtuellen Reglern: per ssh zum Funk-Pi (PiRF-A/Software/funkplaetze.py) oder in der Demo zur erfundenen Bahn.

Beide fragen 50-mal je Sekunde befehle() ab, {Platz 1–6: (gas 0–127, taste)}, und melden über zustand(art, text, echt), wie es dem Funk geht:
  aus     niemand braucht den Funk          sucht   der Pi wird gerade gerufen
  bereit  es kann gefahren werden           stumm   der Pi läuft, hört aber die Bahn nicht
  fehler  der Pi ist nicht erreichbar       echt    Plätze, auf denen ein echter Handregler funkt
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import traceback

TAKT = .02
KEIN_BERICHT = 6.0              # so lange darf der Pi schweigen
START_FRIST = 20.0
PI = 'ingo@pirf1.local'


def kommando(pi):
    return ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', '-o', 'ServerAliveInterval=2', '-o', 'ServerAliveCountMax=3',
            '-o', 'IPQoS=ef', pi, 'cd pirf && exec sudo python3 -B funkplaetze.py']


def vorrang():
    """Dieser Faden geht auf dem Mac vor: Am 26.12.2026 stockten Funk und Kamera zugleich bis 0,5 s, als der Rechner viel zu tun hatte."""
    if sys.platform == 'darwin':
        try:
            ctypes.CDLL(None).pthread_set_qos_class_self_np(0x21, 0)        # QOS_CLASS_USER_INTERACTIVE
        except (OSError, AttributeError):
            pass


class Draht(threading.Thread):
    def __init__(self, befehl):
        super().__init__(daemon=True)
        self.befehl = befehl
        self.schluss, self.anstoss = threading.Event(), threading.Event()
        self.gebraucht = self.befehle = self.zustand = None         # setzt Plaetze
        self.protokoll = lambda bericht: None                       # bekommt jede Zeile vom Pi, setzt Plaetze

    def run(self):
        vorrang()
        while not self.schluss.is_set():
            if not self.gebraucht():
                self.zustand('aus', '', [])
                self.schluss.wait(.2)
                continue
            self.zustand('sucht', '', [])
            fehler = self._fahre()
            if fehler and not self.schluss.is_set():
                self.zustand('fehler', fehler, [])
                self.schluss.wait(4)

    def _lies(self, p):
        for z in p.stdout:
            z = z.strip()
            try:
                d = json.loads(z)
                bahn, echt = d['beacon'], list(d['echt'])
            except (ValueError, KeyError, TypeError):
                self.text = z or self.text      # Fehlermeldung von ssh oder vom Pi
                continue
            self.bericht, self.lief = time.monotonic(), True
            self.protokoll(d)
            self.zustand('bereit' if bahn else 'stumm', '', echt)

    def _fahre(self):
        """Bis niemand mehr fährt (None) oder etwas schiefgeht (Text)."""
        self.text, self.bericht, self.lief = '', time.monotonic(), False
        p = subprocess.Popen(self.befehl, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
        leser = threading.Thread(target=self._lies, args=(p,), daemon=True)
        leser.start()
        fd = p.stdin.fileno()
        os.set_blocking(fd, False)
        panne = None                                            # seit wann die Befehle nicht zu berechnen sind
        try:
            while not self.schluss.is_set() and self.gebraucht():
                self.anstoss.wait(TAKT)         # ein neuer Befehl vom Handy geht sofort raus
                self.anstoss.clear()
                if p.poll() is not None:
                    leser.join(1)
                    return self.text or 'Der Funk-Pi hat aufgelegt'
                if time.monotonic() - self.bericht > (KEIN_BERICHT if self.lief else START_FRIST):
                    return 'Der Funk-Pi antwortet nicht mehr'
                try:
                    werte = self.befehle(time.monotonic())
                    panne = None
                except Exception:                               # ein Rechenfehler darf den Funk nicht für immer stilllegen (28.12.2026, 16:05: alle standen, ohne Meldung). Ohne Befehle nimmt der Pi von selbst das Gas weg
                    if panne is None:
                        traceback.print_exc()
                        panne = time.monotonic()
                    if time.monotonic() - panne > 1:
                        return 'Rechenfehler im Cockpit, die Autos halten'
                    continue
                zeile = ' '.join('%d %d %d' % (nr, gas, taste) for nr, (gas, taste) in sorted(werte.items()))
                try:
                    os.write(fd, zeile.encode() + b'\n')        # kurze Zeilen gehen ganz oder gar nicht in die Leitung
                except BlockingIOError:                         # WLAN hängt: Der Pi nimmt von selbst das Gas weg
                    pass
                except OSError:
                    leser.join(1)
                    return self.text or 'Der Funk-Pi hat aufgelegt'
                time.sleep(.004)
        finally:
            p.stdin.close()                     # daran merkt der Pi das Ende und nimmt das Gas weg
            try:
                p.wait(3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            leser.join(1)
            p.stdout.close()
        return None

    def beende(self):
        self.schluss.set()
        self.anstoss.set()
        if self.is_alive():
            self.join(6)


class DemoDraht(Draht):
    """Fährt die Autos der Demo-Bahn. Deren eigene Autos hängen scheinbar an echten Handreglern."""

    def __init__(self, demo):
        super().__init__(None)
        self.demo, self.fremd = demo, sorted(n for n in demo.autos if n <= 6)

    def _fahre(self):
        while not self.schluss.is_set() and self.gebraucht():
            self.anstoss.wait(TAKT)
            self.anstoss.clear()
            self.demo.hand = {nr: gas for nr, (gas, _) in self.befehle(time.monotonic()).items()}
            self.zustand('bereit', '', self.fremd)
        self.demo.hand = {}
