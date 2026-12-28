"""Simuliertes Rennen: drei gemalte Autos (1 Mensch, 2 und 5 KI) auf dem echten Bild der leeren Bahn, durch Auge, Plätze und KI.
Zeigt je Auto, wie oft die Kamera richtig lag, die Rundenzeiten und jedes Stehenbleiben der KI.

  .venv/bin/python testdaten/rennsim.py SEKUNDEN SAAT [-v] [-b]     # -o: ohne festgelegte Teilnehmer, -v: jeder Fehler einzeln, -b: alle 5 s ein Bild sim_*.jpg
-f: mit falsch gemerkten Farben
-4: vier KI-Autos (1, 2, 3, 5), deren Farben die Kamera noch nicht kennt; sie stellen sich erst selbst auf
"""
import sys, os, pickle, random, threading, collections, types, time
H=os.path.dirname(os.path.abspath(__file__))+'/'; B=os.path.dirname(H.rstrip('/')); sys.path.insert(0,B)
import auge, ki, plan, plaetze, cv2, numpy as np
vier='-4' in sys.argv; dauer,saat=float(sys.argv[1]),int(sys.argv[2]); R=random.Random(saat); N=np.random.default_rng(saat)
grund=cv2.imread(H+'grund480.png'); D=plan.lade(B+'/strecke.json'); l=plan.Lage(D,plan.lade_kamera(H+'kamera.json')[0]); L,n=l.laenge,len(l.s)
farben={1:((75,42,32),(60,60,60)),2:((48,42,178),(40,40,70)),5:((205,208,214),(45,45,45)),3:((205,165,95),(50,48,45))}       # Lack, Fenster (BGR)
def male(autos):
    b=grund.astype(np.float32).copy(); hoch=lambda x: l.mitte[int(x['s']*n)%n,1]
    for x in sorted(autos,key=hoch):
        i=int(x['s']*n)%n
        spur=2 if x.get('box') else 0 if x['spur']>0 else 1
        if l.unten[spur,i]: continue
        m=l.schlitze[spur,i]; a,q=l.px_laengs[i],l.px_quer[i]; dreh=x.get('schief',0); a,q=a*np.cos(dreh)+q*np.sin(dreh),q*np.cos(dreh)-a*np.sin(dreh)
        licht=np.zeros((360,480),np.float32)
        for d in np.linspace(.09,.34,6):
            p=m+a*d; r=max(2,np.hypot(*q)*.035); cv2.circle(licht,(int(p[0]*16),int(p[1]*16)),int(r*16),float(.55*(1-d/.42)),-1,cv2.LINE_AA,4)
        b+=cv2.GaussianBlur(licht,(0,0),2)[:,:,None]*np.float32([120,62,40])
        def teil(la,lb,w,f):
            e=np.array([m+a*u+q*v for u,v in ((la,-w),(la,w),(lb,w),(lb,-w))]); cv2.fillConvexPoly(b,(e*16).round().astype(np.int32),f,cv2.LINE_AA,4)
        lack,fenster=farben[x['nr']]; teil(-.066,.066,.028,lack); teil(-.02,.02,.019,fenster)
        for v in (-.02,.02): p=m+a*.062+q*v; cv2.circle(b,(int(p[0]*16),int(p[1]*16)),int(1.3*16),(255,190,150),-1,cv2.LINE_AA,4)
    b=cv2.GaussianBlur(b,(0,0),.6)+N.normal(0,2.2,b.shape); return np.clip(b,0,255).astype(np.uint8)
T=[0.0]; meld=[]
p=plaetze.Plaetze(threading.Condition(),lambda:None,lambda *x:meld.append((round(T[0],1),x[1])),lambda *x:None,types.SimpleNamespace(anstoss=threading.Event()),lambda:T[0])
a=auge.Auge(lambda:None,strecke=B+'/strecke.json'); a.aussehen=plan.Aussehen(H+'bahn-aussehen.npz'); a.aussehen.datei=None; a.an=True; a.zustand='sieht'; a.v.strecke=l; p.auge,p.funk=a,'aus'

if '-f' in sys.argv: a.farbe(1,[27,11,0]); a.farbe(2,[14,4,2]); a.farbe(5,[17,37,20]); a.farbe(3,[17,37,20])         # lauter falsche Farben
if not vier: a.farbe(2,[17.4,36.9,19.9]); a.farbe(5,[28.5,9.1,6.7])
W={2:dict(kv=.46,anspruch=6.5),5:dict(kv=.28,anspruch=8.0),1:None,3:None}
autos=[dict(nr=1,s=.955,spur=-1,v=0,kv=.5),dict(nr=2,s=.984,spur=-1,v=0,kv=.46),dict(nr=5,s=.984,spur=1,v=0,kv=.28)]
if vier: autos=[dict(nr=1,s=.971,spur=1,v=0,kv=.36),dict(nr=2,s=.0646,spur=-1,v=0,kv=.4),dict(nr=5,s=.046,spur=-1,v=0,kv=.28),dict(nr=3,s=.90,spur=R.choice((1,-1)),v=0,kv=.33)]
je={x['nr']:x for x in autos}
for x in autos: x.update(stufe=0,leitung=collections.deque(),taste=False,runden=0,zeiten=[],letzte=None)
for nr,z in ((1,7500),(2,7500),(3,7500),(5,7500)) if vier else ((2,6500),(5,8000)): p.p[nr].art='ki'; p.p[nr].ki=ki.Ki(z,random.Random(saat+nr),W[nr]); p.p[nr].ki.tank=None
def bild(t):
    a.nimm(t,cv2.resize(male(autos),(960,720),interpolation=cv2.INTER_NEAREST))
    if a.rechner: a.rechner.join()
p.wissen['bahn']=None if '-o' in sys.argv else sorted(je); p.bahn(True)
start=1e9 if vier else 8.0; p.aufstellen('ampel'); p.bahn(False,strom=True); linien=[]; fehler=collections.Counter(); proben=0; stoss=0; steht=[]; protokoll=[]; nb=nk=0.0; bilder=collections.deque(); mensch=dict(ziel=1.2,bis=0); vorher={}
while T[0]<dauer:
    t=T[0]
    if vier and not vorher.get('ok') and any('Erkannt' in m[1] for m in meld):
        vorher['ok']=1; print('Namen beim Erkennen, cm daneben:',{nr:round(float(((x.s-je[nr]['s']+.5)%1-.5)*L*100)) for nr,x in sorted(a.v.spuren.items())},'nach %.1f s'%t)
    if start>1e8 and p.aufstellung and p.aufstellung['fertig']: start=t+3; print('aufgestellt nach %.1f s'%t,{nr:(x['spur'],round(-x['s']%1*L,2)) for nr,x in je.items()})
    p.funk='bereit' if t>3 else 'aus'; los=t>start; p.bahn(los,strom=True if t<start-2 or los else False)
    # Mensch: wechselndes Tempo, bremst mal spät, wechselt manchmal die Spur
    if t>mensch['bis']: mensch=dict(ziel=R.uniform(.8,1.75),bis=t+R.uniform(.5,2.2),taste=R.random()<.35)
    if not vier: h=je[1]; soll=mensch['ziel'] if los and t>start+.3 else 0; h['v']+=.02/.25*(soll-h['v']); h['taste']=mensch.get('taste',False)
    for nr,(gas,taste) in p.befehle(t).items(): je[nr]['leitung'].append((t+.12,gas//8,taste))
    for x in autos:
        if vier or x['nr']!=1:
            while x['leitung'] and x['leitung'][0][0]<=t: _,x['stufe'],x['taste']=x['leitung'].popleft()
            last=l.last[int(x['s']*n)%n]; w=max(0,x['kv']*x['stufe']-.05-last) if x['stufe'] else 0; x['v']+=.02/(.22 if x['stufe'] else .2)*(w-x['v']); x['v']*=x['v']>.012
    for x in autos:                                   # auffahren: nicht durcheinander hindurch
        for y in autos:
            d=(y['s']-x['s'])%1*L
            if y is not x and y['spur']==x['spur'] and d<.14 and x['v']>y['v']: stoss+=x['v']-y['v']>.25; y['v']=min(x['v'],y['v']+.3*(x['v']-y['v'])); x['v']=y['v']*.95
        neu=(x['s']+x['v']*.02/L)%1
        if x['taste'] and any((w-x['s'])%1<(neu-x['s'])%1 for w in l.weichen): x['spur']=-x['spur']
        if neu<x['s']-.5:
            linien.append((t+.05,x['nr'],t))
        x['s']=neu
    for wann,nr,echt in [q for q in linien if q[0]<=t]:
        linien.remove((wann,nr,echt)); p.linie(nr,round(echt*1000)); x=je[nr]
        if x['letzte'] and echt-x['letzte']>3: x['zeiten'].append(round(echt-x['letzte'],1))
        x['letzte']=echt
    if t>=nb: nb+=1/30; bilder.append((t+.07,t,cv2.resize(male(autos),(960,720),interpolation=cv2.INTER_NEAREST)))
    while bilder and bilder[0][0]<=t:
        _,wann,b=bilder.popleft(); a.nimm(wann,b)
        if a.rechner: a.rechner.join()
    if t>start+1 and t>=nk:
        nk=t+.1; k={x['nr']:x for x in a.karte(t)['autos']}
        for nr,x in je.items():
            e=k.get(nr); proben+=1; d=None if not e or e['art']=='daneben' else abs((e['s']-x['s']+.5)%1-.5)*L; art='fehlt' if d is None else 'falsch' if d>.35 else 'gut'; fehler[nr,art]+=1
            if art!=vorher.get(nr): vorher[nr]=art; protokoll.append((round(t,1),nr,art,round(x['s'],3),e and e['s'],e and e['art']))
        for nr in je if vier else (2,5):
            z=p.p[nr].ki.zustand
            if z!=vorher.get(('z',nr)): vorher['z',nr]=z; steht.append((round(t,1),nr,z,round(je[nr]['s'],3)))
    if '-b' in sys.argv and int(t*50)%250==0: cv2.imwrite(H+'sim_%02d.jpg'%int(t),np.frombuffer(a.jpeg(),np.uint8) if False else cv2.imdecode(np.frombuffer(a.jpeg() or b'',np.uint8),1) if a.letztes else male(autos))
    T[0]=round(t+.02,4)
g=lambda nr,art: fehler[nr,art]/max(1,sum(fehler[nr,q] for q in ('gut','falsch','fehlt')))
if vier: print('Erkannt',[m for m in meld if 'Erkannt' in m[1]])
print('Saat',saat,'| erkannt',{nr:'%.0f%% gut %.0f%% falsch %.0f%% fehlt'%(100*g(nr,'gut'),100*g(nr,'falsch'),100*g(nr,'fehlt')) for nr in je},'| Runden',{nr:x['zeiten'] for nr,x in je.items()},'| Stöße',stoss,'| KI',steht)
if '-v' in sys.argv: print(protokoll); print(meld); print({k:v.round().tolist() for k,v in a.v.farben.items()})
