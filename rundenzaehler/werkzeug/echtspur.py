"""echtspur.py CODE AUFNAHME BILD.npz START {"nr":[ort,gleis],…} VON BIS JE [NR]: echte Aufnahme nachspielen (Namen ab START fest, mit Gas und Taste), Annahmen von NR zeigen"""
import sys, os, json; C=os.path.abspath(sys.argv[1]); sys.path.insert(0,C); import cv2, numpy as np; cv2.setNumThreads(1); import aufnahme, auge, plan
L=__import__('os').path.abspath(__file__ + '/../..') + '/'; a=aufnahme.Aufnahme(sys.argv[2] if '/' in sys.argv[2] else L+'aufnahmen/'+sys.argv[2]); d=a.daten; START,namen=float(sys.argv[4]),json.loads(sys.argv[5]); VON,BIS,JE=(float(x) for x in sys.argv[6:9]); NR=int(sys.argv[9]) if len(sys.argv)>9 else 0
e=auge.Auge(lambda:None,strecke=L+'strecke.json'); e.aussehen=plan.Aussehen(sys.argv[3]); e.aussehen.datei=None; e.an,e.zustand,e.naechste_suche=True,'sieht',1e9; e.v.strecke=plan.Lage(e.daten,d['kamera']['p']); e.daten=None; e.setze_autos([1,2,5,6],True)
bef=[x for x in d['ereignisse'] if x[1]=='ki']; lin=[x for x in d['ereignisse'] if x[1]=='linie']; z=-9; n='iab'; gas={}
for t,b in a.bilder():
    if t<START-2: 
        while bef and bef[0][0]<=t: bef.pop(0)
        while lin and lin[0][0]<=t: lin.pop(0)
        continue
    if t>BIS: break
    while bef and bef[0][0]<=t:
        tz,_,ki=bef.pop(0)[:3]; gas={int(k):v.get('gas') or 0 for k,v in ki.items()}; tas=[int(k) for k,v in ki.items() if v.get('taste')]; e.gas(tz,gas); e.setze_absicht([],tas,tz)
    while lin and lin[0][0]<=t: x=lin.pop(0); namen or e.linie(x[2],t)
    e.nimm(t,cv2.resize(b,(960,720),interpolation=cv2.INTER_NEAREST))
    if e.rechner: e.rechner.join()
    if namen and t>=START:
        alle,neu=[*e.v.spuren.values(),*e.v.namenlos],{}
        for nr,(o,g) in namen.items():
            x=min((x for x in alle if x.gleis==g),key=lambda x:abs((x.s-o+.5)%1-.5),default=None)
            if x is not None and abs((x.s-o+.5)%1-.5)<.04: x.bewiesen=x.getippt=True; neu[int(nr)]=x
        e.v.spuren,e.v.namenlos,e.v.verloren,namen=neu,[x for x in alle if not any(x is y for y in neu.values())],{},None; print('Namen',{k:round(float(x.s),3) for k,x in neu.items()})
    if t>=VON and t-z>=JE and not namen:
        z=t; f=lambda x:'%s%.3f v%.1f(%.1f)'%(n[x.gleis],x.s,x.vs_gemessen,t-x.gesehen); h=e.v.spuren.get(NR)
        print('%.2f'%t,' '.join('%d:%s'%(k,f(x)) for k,x in sorted(e.v.spuren.items())),'| namenlos',[f(x) for x in e.v.namenlos],'| Gas',gas.get(NR),'T' if NR and NR in tas else '','Annahmen',[('%s%.3f v%.1f P%.1f'%(n[q.gleis],q.s,q.v,q.punkte)) for q in (h.annahmen or [])] if h else None)
