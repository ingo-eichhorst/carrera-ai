"""Flugschreiber: hält die letzte Minute der Kamera fest und speichert sie, wenn etwas schiefgeht. Daraus werden Testdaten.

Eine Aufnahme ist ein Ordner mit bilder.bin (JPEG-Bilder 480 × 360 hintereinander) und daten.json (Zeiten, Überfahrten, Kameralage, was
Auge und KI in dem Moment glaubten). Sie zeigt auch den Raum und Menschen darin und bleibt deshalb nur auf diesem Mac.
testaufnahmen.py spielt alle Aufnahmen durch die aktuelle Fassung.
"""
import collections
import json
import os
import re
import threading
import time

import cv2
import numpy as np

DAUER, TAKT = 70.0, 1 / 31                                             # so viele Sekunden im Speicher, höchstens gut 30 Bilder je Sekunde
NACHLAUF, PAUSE = 5.0, 40.0                                             # nach dem Anlass noch weiter aufnehmen; so lange keine zweite von selbst
VOLL = 3 * 10 ** 9                                                      # ab so vielen Bytes im Ordner nur noch auf Knopfdruck


class Flugschreiber:
    def __init__(self, ordner, gespeichert=lambda name, anlass: None):
        self.ordner, self.gespeichert = ordner, gespeichert
        self.bilder, self.ereignisse, self.sperre = collections.deque(), collections.deque(), threading.Lock()
        self.auftrag, self.letzte, self.schreiber, self.kopf = None, float('-inf'), None, {}

    def bild(self, t, bild):
        if self.bilder and t - self.bilder[-1][0] < TAKT * .9:
            return
        jpeg = cv2.imencode('.jpg', bild, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
        with self.sperre:
            self.bilder.append((t, jpeg))
            for d in (self.bilder, self.ereignisse):
                while d and d[0][0] < t - DAUER:
                    d.popleft()
            faellig = self.auftrag and t >= self.auftrag[0]
        if faellig:
            self._schreibe()

    def ereignis(self, t, *was):
        with self.sperre:
            self.ereignisse.append((t, *was))

    def merke(self, t, anlass, hinweis='', von_hand=False):
        """Die letzte Minute und die nächsten Sekunden speichern. False: gerade erst geschehen, oder der Platz ist aufgebraucht."""
        with self.sperre:
            if self.auftrag:                                            # läuft schon: Anlass dazuschreiben
                if anlass not in self.auftrag[1]:
                    self.auftrag[1].append(anlass)
                self.auftrag[2] = self.auftrag[2] or hinweis
                return True
            if not von_hand and (t - self.letzte < PAUSE or self.belegt() > VOLL):
                return False
            self.auftrag, self.letzte = [t + NACHLAUF, [anlass], hinweis], t
            return True

    def belegt(self):
        return sum(os.path.getsize(os.path.join(w, d)) for w, _, dd in os.walk(self.ordner) for d in dd)

    def _schreibe(self):
        with self.sperre:
            (_, anlass, hinweis), self.auftrag = self.auftrag, None
            bilder, ereignisse, kopf = list(self.bilder), list(self.ereignisse), dict(self.kopf)
        self.schreiber = threading.Thread(target=self._sichere, args=(bilder, ereignisse, kopf, anlass, hinweis))
        self.schreiber.start()

    def _sichere(self, bilder, ereignisse, kopf, anlass, hinweis):
        name = time.strftime('%Y-%m-%d-%H%M%S-') + re.sub(r'[^a-z0-9]+', '-', '-'.join(anlass).lower().translate(str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss'})))[:60].strip('-')
        try:
            schreibe(os.path.join(self.ordner, name), bilder, ereignisse, {**kopf, 'anlass': ', '.join(anlass), 'hinweis': hinweis})
            self.gespeichert(name, anlass)
        except OSError as e:
            self.gespeichert(None, [str(e)])


def schreibe(ordner, bilder, ereignisse, kopf):
    """bilder: [(Zeit, JPEG)], ereignisse: [(Zeit, Art, …)]"""
    os.makedirs(ordner, exist_ok=True)
    t0, stelle, liste = bilder[0][0], 0, []
    with open(os.path.join(ordner, 'bilder.bin'), 'wb') as f:
        for t, j in bilder:
            f.write(j)
            liste.append([round(t - t0, 4), stelle, len(j)])
            stelle += len(j)
    daten = {'fassung': 1, 'aufgenommen': time.strftime('%Y-%m-%d %H:%M:%S'), 'groesse': [480, 360], **kopf, 'bilder': liste,
             'ereignisse': [[round(e[0] - t0, 4), *e[1:]] for e in ereignisse if e[0] >= t0]}
    with open(os.path.join(ordner, 'daten.json'), 'w', encoding='utf-8') as f:
        json.dump(daten, f, ensure_ascii=False, default=lambda x: x.item() if isinstance(x, np.generic) else str(x))


class Aufnahme:
    def __init__(self, ordner):
        self.ordner = ordner
        with open(os.path.join(ordner, 'daten.json'), encoding='utf-8') as f:
            self.daten = json.load(f)

    def bilder(self, ab=0, bis=1e9):
        """[(Zeit, Bild)] nacheinander"""
        with open(os.path.join(self.ordner, 'bilder.bin'), 'rb') as f:
            for t, stelle, laenge in self.daten['bilder']:
                if ab <= t <= bis:
                    f.seek(stelle)
                    yield t, cv2.imdecode(np.frombuffer(f.read(laenge), np.uint8), cv2.IMREAD_COLOR)


def alle(*ordner):
    return [Aufnahme(os.path.join(o, n)) for o in ordner if os.path.isdir(o) for n in sorted(os.listdir(o)) if os.path.exists(os.path.join(o, n, 'daten.json'))]
