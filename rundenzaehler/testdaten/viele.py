"""Viele simulierte Starts und Rennen (bahnsim.py) nebeneinander: verschiedene Startorte, Helligkeiten, Kontakte, Leute im Bild.

  .venv/bin/python testdaten/viele.py VON BIS [--code ORDNER] [--rennen 25 | --runden 40] [--aus datei.jsonl] [--kerne 4] [-v]
"""
import sys, os, json, time, subprocess, concurrent.futures as cf, collections
H = os.path.dirname(os.path.abspath(__file__)); o = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
HELL = (1.0, 1.0, .55, 1.0, 2.5, 1.0, .55, 1.0)                       # 1: Abend des 26.12.2026; .55 noch dunkler, 2.5 mit Zimmerlicht


def fall(s):
    a = ['nice', '-n', '12', sys.executable, os.path.join(H, 'bahnsim.py'), str(s), '--hell', str(HELL[s % 8]), '--rennen', str(o('--rennen', 25.0))] + (['--runden', str(o('--runden', 0))] if '--runden' in sys.argv else [])
    if '--code' in sys.argv: a += ['--code', o('--code', '')]
    r = subprocess.run(a, capture_output=True, text=True, timeout=3600)
    try: return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: return dict(saat=s, fehler=r.stderr[-700:])


if __name__ == '__main__':
    von, bis = int(sys.argv[1]), int(sys.argv[2]); t0 = time.time(); alle = []
    with cf.ThreadPoolExecutor(o('--kerne', 4)) as pool:
        for e in pool.map(fall, range(von, bis)):
            alle.append(e)
            if o('--aus', ''): open(o('--aus', ''), 'a').write(json.dumps(e, ensure_ascii=False) + '\n')
            if '-v' in sys.argv or 'fehler' in e:
                print(e['saat'], e.get('fehler') or 'hell %.2f erkannt %s aufgestellt %s sauber %s Stöße %d Unfälle %d Abflüge %d geschoben %d falsche Namen %.0f/%.0f s Irrtümer %d Runden %s' % (e['hell'], e['erkannt'], e['aufgestellt'], e['sauber'], e['stoss'], e['unfall'], e['abflug'], e['geschoben'], e['falsch_auf'], e['falsch_rennen'], e['irrtum'], [len(r) for r in e['runden'].values()]), str(e.get('warum', ''))[:300], flush=True)
    g = [e for e in alle if 'fehler' not in e]; n = len(g); p = lambda f: '%d von %d' % (sum(map(bool, map(f, g))), n); m = lambda k, q=None: sum(e[k] for e in (q or g)) / max(1, len(q or g)); auf = [e for e in g if e['aufgestellt']]
    print('FÄLLE %d, %.0f s' % (n, time.time() - t0)); print('  beim Antippen alle richtig erkannt   ', p(lambda e: e['erkannt'])); print('  alle vier am Start                   ', p(lambda e: e['aufgestellt']), 'im Mittel nach %.0f s' % (sum(e['aufgestellt'] for e in auf) / max(1, len(auf))))
    print('  davon sauber in zwei Reihen          ', p(lambda e: e['sauber'])); print('  ohne Hilfe von Hand                  ', p(lambda e: e['aufgestellt'] and not e['geschoben'])); print('  je Fall: falsche Namen %.1f s beim Aufstellen, %.1f s im Rennen; KI gibt zu Unrecht auf %.1f; angeschoben %.1f; harte Stöße %.1f; Unfälle beim Wechseln %.2f; Abflüge %.2f' % (m('falsch_auf'), m('falsch_rennen'), m('irrtum'), m('geschoben'), m('stoss'), m('unfall'), m('abflug')))
