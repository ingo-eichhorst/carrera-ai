"""Bahn und Einmessen stehen in ../rundenzaehler/netzauge.py, damit Cockpit und Prüfungen dasselbe benutzen. Verfolger: die erste, einfache Verfolgung."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'rundenzaehler'))
from netzauge import Bahn, Einmessen

class Auto:
    def __init__(s): s.ort = None
class Verfolger:
    SPITZE = 2.6                                                        # m/s
    def __init__(s, bahn, nrn=(1, 2, 5, 6)): s.b, s.a, s.t = bahn, {n: Auto() for n in nrn}, None
    def weg(s, von, bis): return ((bis - von + .5) % 1 - .5) * s.b.L
    def nimm(s, t, funde):
        """funde: {Nr: (x, y, Sicherheit)}. Liefert {Nr: (Ort, Spur, Tempo m/s, Alter der letzten Sicht)}"""
        for n, a in s.a.items():
            x, y, p = funde.get(n, (0, 0, 0)); dt = 0 if a.ort is None else t - a.t; k = s.b.orte(x, y) if p > .3 else []
            if a.ort is None:
                if k and p > .5: a.kette = [(g, o, d) for g, o, d in k]; g, o, d = min(k, key=lambda q: q[2]); a.ort, a.spur, a.v, a.t, a.gesehen, a.fremd = o, g, 0., t, t, None
                continue
            vor = (a.ort + a.v * dt / s.b.L) % 1; alt = t - a.gesehen; best = None
            for g, o, d in k:
                w = s.weg(vor, o); grenze = .10 + s.SPITZE * .55 * min(alt, 3.) ; 
                if not -.12 - .3 * min(alt, 1.) < w < grenze: continue
                an_weiche = any(-.15 < s.weg(q, o) < .75 for q in s.b.weichen); kosten = d / 6 + abs(w) / (.10 + .6 * alt) + (0 if g == a.spur else (.35 if an_weiche or 2 in (g, a.spur) else 1.6)); best = min(best or (9e9,), (kosten, g, o, w))
            if best and best[0] < 5:
                _, g, o, w = best; f = min(1., .55 + alt); v = np.clip(a.v + (w / max(dt, .02)) * min(.45, .12 + .5 * alt), -.3, s.SPITZE); a.ort, a.v, a.t, a.gesehen, a.fremd = (vor + f * w / s.b.L) % 1, v, t, t, None
                a.wechsel = getattr(a, 'wechsel', 0) + (1 if g != a.spur else -1); a.wechsel = max(0, a.wechsel)
                if a.wechsel >= 3: a.spur, a.wechsel = g, 0
            else:
                a.ort, a.v, a.t = vor, a.v * np.exp(-dt / 1.2), t
                if k and p > .6:                                        # steht deutlich woanders, mehrere Bilder lang: Jemand hat es umgesetzt, oder das Gedächtnis irrte
                    g, o, d = min(k, key=lambda q: q[2]); a.fremd = (a.fremd[0] if a.fremd and abs(s.weg(a.fremd[1], o)) < .30 else t, o)
                    if t - a.fremd[0] > .25: a.ort, a.spur, a.v, a.gesehen, a.fremd = o, g, 0., t, None
        return {n: (a.ort, a.spur, a.v, t - a.gesehen) for n, a in s.a.items() if a.ort is not None}
