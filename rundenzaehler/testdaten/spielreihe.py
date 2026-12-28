"""Viele Spiele in gemischter Besetzung: spielreihe.py VON BIS DATEI.jsonl [--parallel 4] [--runden 0] [--nur kkkg] [--liste 202,215 statt VON BIS]. Jede Saat würfelt Besetzung, Tank, Leute, Aussetzer und Abflüge."""
import sys, os, json, random, concurrent.futures as cf, subprocess, shutil, tempfile, glob
HIER = os.path.dirname(os.path.abspath(__file__)); BASIS = os.path.dirname(HIER)
BESETZUNG = ['kkkk', 'kkkk', 'kkkr', 'kkr', 'krr', 'kkkh', 'kh', 'kkkg', 'kkg', 'krg', 'khg', 'kkrg', 'kkgr', 'k1 k2 kx', 'k1 k5 k6 kx', 'kx kx kx', 'k1 k2 rx gx', 'k5 k6 hx', 'k2 kx r5 g1', 'k1 k2 k5 g6', 'kr', 'kg', 'krrg', 'k1 k2 k5 k6 gx', 'k1 k2 k5 k6 rx', 'k1 k2 k6 rx gx']
def wuerfle(saat, runden=0, nur=None):
    R = random.Random(saat * 77 + 5); return dict(saat=saat, besetzung=nur or R.choice(BESETZUNG), runden=runden or R.choice((8, 12, 16, 22)), tank=R.random() < .45, leute=R.choice((0, 0, 1, 2)), aussetzer=R.choice((0., 1., 1.)), abfluege=R.choice((0., 1., 1., 2.5)))
def rechne(k):
    a = [sys.executable, '-B', os.path.join(HIER, 'spielsim.py'), str(k['saat']), '--besetzung', k['besetzung'], '--runden', str(k['runden']), '--leute', str(k['leute']), '--aussetzer', str(k['aussetzer']), '--abfluege', str(k['abfluege']), '--json'] + (['--tank'] if k['tank'] else [])
    p = subprocess.run(a, capture_output=True, text=True, env=dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', VECLIB_MAXIMUM_THREADS='1'))
    try: return json.loads(p.stdout)
    except ValueError: return dict(saat=k['saat'], fehler=(p.stderr or p.stdout)[-900:], **{x: y for x, y in k.items() if x != 'saat'})
if __name__ == '__main__':
    o = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
    sys.path.insert(0, HIER); import spielsim
    kopie = tempfile.mkdtemp(prefix='spielreihe-'); os.makedirs(os.path.join(kopie, 'testdaten'))      # alle Spiele mit demselben Stand, auch wenn inzwischen jemand weiterschreibt
    for d in glob.glob(os.path.join(BASIS, '*.py')) + glob.glob(os.path.join(BASIS, '*.json')) + glob.glob(os.path.join(BASIS, '*.onnx')): shutil.copy(d, kopie)
    for d in glob.glob(os.path.join(HIER, '*.py')) + glob.glob(os.path.join(HIER, '*.json')): shutil.copy(d, os.path.join(kopie, 'testdaten'))
    HIER = os.path.join(kopie, 'testdaten'); faelle = [wuerfle(s, o('--runden', 0), o('--nur', '') or None) for s in ([int(x) for x in o('--liste', '').split(',')] if '--liste' in sys.argv else range(int(sys.argv[1]), int(sys.argv[2])))]; gut = []
    with cf.ThreadPoolExecutor(o('--parallel', 4)) as pool, open(sys.argv[3], 'a') as f:
        for z in cf.as_completed([pool.submit(rechne, k) for k in faelle]):
            e = z.result(); f.write(json.dumps(e, ensure_ascii=False) + '\n'); f.flush()
            print('FEHLER %d %s\n%s' % (e['saat'], e['besetzung'], e['fehler']) if 'fehler' in e else spielsim.zeile(e), flush=True); gut.append(e.get('bestanden', False))
    print('GESAMT %d von %d gut' % (sum(gut), len(gut))); shutil.rmtree(kopie)
