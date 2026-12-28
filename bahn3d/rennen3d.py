"""rennen3d.py LICHT SAAT RUNDEN AUS [--aussetzer 1.0] [--ohne-mensch]: ein ganzes Rennen mit vier KI-Autos, gesehen durch die 3D-Kamera, erkannt vom neuronalen Netz.
Ablage training/fahrt/AUS: wahrheit.jsonl (je Bild: wo die Autos sind, wo das Auge sie sieht, was die KI tut), bild-NNNNN.jpg, ergebnis.json.
Aufruf mit ../rundenzaehler/.venv/bin/python -B"""
import sys, os, json, time; H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H + '/../rundenzaehler', H + '/../rundenzaehler/testdaten']; import cv2, bahnsim
o = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
cv2.setNumThreads(2); licht, saat, runden, aus = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), os.path.join(H, 'training/fahrt', sys.argv[4]); os.makedirs(aus, exist_ok=True); f = open(aus + '/wahrheit.jsonl', 'w'); n = [0]; t0 = time.time()
def mit(t, b, w, a, start):
    k = {x['nr']: (round(x['s'], 4), 0 if .09 > x['quer'] > 0 else 1 if x['quer'] < 0 else 2, x['v'], x['art']) for x in a.karte(t)['autos'] if x['nr']}
    cv2.imwrite('%s/bild-%05d.jpg' % (aus, n[0]), b, [cv2.IMWRITE_JPEG_QUALITY, 80]); f.write(json.dumps(dict(t=round(t, 3), start=start, wahr={x['nr']: (x['s'], x['quer'], x['v'], x['licht']) for x in w}, auge=k, ki={p.nr: p.ki.lage(t)['tut'] for p in bahnsim.P_.p.values() if p.art == 'ki'}, gelb=bool(getattr(bahnsim.P_, 'gelb', None))), default=float) + '\n'); n[0] += 1
    if n[0] % 240 == 0: f.flush(); print('%.0f s gefahren, %d Bilder, %.2f s je Bild' % (t, n[0], (time.time() - t0) / n[0]), flush=True)
e = bahnsim.laufe(saat, dreid=licht, runden=runden, rennen=0, mitschnitt=mit, netz=H + '/../rundenzaehler/netz.onnx', aussetzer=o('--aussetzer', 1.0), mensch='--ohne-mensch' not in sys.argv, reden=True)
json.dump(e, open(aus + '/ergebnis.json', 'w'), ensure_ascii=False, indent=1, default=float); print('FERTIG', json.dumps({k: e.get(k) for k in ('erkannt', 'aufgestellt', 'sauber', 'bestanden', 'im_ziel', 'anstoesse', 'abflug', 'unfall', 'hilfe_rennen', 'haengt', 'rennzeit', 'gezaehlt', 'falsch_rennen', 'gelb')}, ensure_ascii=False, default=float), '%.0f min' % ((time.time() - t0) / 60)); os._exit(0)
