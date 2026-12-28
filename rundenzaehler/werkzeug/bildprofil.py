"""bildprofil.py CODEORDNER LEERBILD.npz BILD.png: Was sieht die Verfolgung auf einem Einzelbild (/api/auge.png)? Soll: genau die Autos, je eine Stelle, m ab etwa 8"""
import sys; sys.path.insert(0,sys.argv[1]); import cv2, numpy as np, auge, plan, json, schiene; cv2.setNumThreads(1)
L=__import__('os').path.abspath(__file__ + '/../..') + '/'; b=cv2.resize(cv2.imread(sys.argv[3]),(960,720)); P=json.load(open(L+'kamera.json')); p=P.get('p') or P['kamera']['p']
e=auge.Auge(lambda:None,strecke=L+'strecke.json'); e.aussehen=plan.Aussehen(sys.argv[2]); e.aussehen.datei=None; e.an,e.zustand,e.naechste_suche=True,'sieht',1e9; e.v.strecke=plan.Lage(e.daten,p); e.setze_autos([1,2,5,6],True)
for i in range(60):
    e.nimm(i*.04,b)
    if e.rechner: e.rechner.join()
S=e.schienen; N=S.N; print([('%s%.3f m%.0f'%('iab'[x.gleis],x.ms,x.menge)) for x in e.v.namenlos])
