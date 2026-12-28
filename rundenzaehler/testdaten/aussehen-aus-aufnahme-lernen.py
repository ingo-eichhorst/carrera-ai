"""Leere Bahn aus einer Aufnahme neu lernen, hier die vom 26.12.2026 mittags. Name der Aufnahme, Zeiten und Orte der stehenden Autos unten anpassen.
Schreibt tag3-aussehen.npz in den aktuellen Ordner; bei ausgeschaltetem Cockpit als bahn-aussehen.npz einsetzen."""
import sys, cv2, numpy as np, os
sys.path.insert(0,__import__('os').path.abspath(__file__ + '/../..')); import plan, aufnahme
L=__import__('os').path.abspath(__file__ + '/../..') + '/'; daten=plan.lade(L+'strecke.json'); a0=aufnahme.Aufnahme(L+'aufnahmen/2026-12-26-122149-von-hand')
p=np.array(a0.daten['kamera']['p']); lage=plan.Lage(daten,p); ev=[(e[0],{x[0]:x[1] for x in e[2]}) for e in a0.daten['ereignisse'] if e[1]=='autos']
Z='tag3-aussehen.npz'; os.path.exists(Z) and os.remove(Z); a=plan.Aussehen(Z); S=[]; letzt=-9
for t,b in a0.bilder():
    if not (t<9 or 21.5<t<26 or t>32) or t-letzt<(.15 if 21<t<27 else 1.2): continue
    letzt=t; o=[.885,.9825] if t<9 else [.8985,.9825]
    if 21<t<27:
        d=min(ev,key=lambda e:abs(e[0]-t))[1]
        if 2 not in d: continue
        o=[.8985,d[2]]
    x=a.streifen(lage,b); N=x.shape[1]; f=np.ones((3,N),bool)
    for s in o: f[:,(int(s*N)+np.arange(-9,13))%N]=False
    S.append((t,b,x,f,o))
Y=np.stack([np.where(f[:,:,None,None],x,np.nan) for _,_,x,f,_ in S]); T=np.nanmedian(Y,0); offen=np.isnan(T[0,:,0,0]); print('Bilder',len(S),'offen',np.where(offen)[0]/N)
nacht=np.load(L+'bahn-aussehen-nacht.npz')['leer'].astype(np.float32); k=np.where(offen)[0]; a.leer=T.astype(np.float32)
if len(k):
    dv,dh=(np.nanmedian(T[:,r]-nacht[:,r],(1,2)) for r in (k[0]-np.arange(1,8),k[-1]+np.arange(1,8))); w=np.linspace(0,1,len(k))[None,:,None]; a.leer[:,k]=nacht[:,k]+((1-w)*dv[:,None]+w*dh[:,None])[:,:,None]
a.ruhe=np.zeros((2,3,N),np.float32); R=np.random.default_rng(5); M=[]
for i in range(110):
    _,b,_,f,_=S[i%len(S)]; l=plan.Lage(daten,p+R.normal(0,1,7)*(2.0,.0012,.0012,.0012,.0016,.0016,.003)); _,_,m=a.merkmale(a.streifen(l,b)); M.append(np.where(f&~a.unten,m,np.nan))
M=np.array(M); M=np.nanmax(np.stack([np.roll(M,j,3) for j in (-1,0,1)]),0); M=np.nanpercentile(M,80,0)
a.ruhe=np.nan_to_num(.75*np.stack([np.clip(M[0]-4,0,12),np.clip(M[1]-.1,0,.6)])).astype(np.float32); a.sichere()
A=plan.Aussehen(Z); alt=plan.Aussehen(L+'bahn-aussehen.npz')
for t,b,_,_,o in S[::6]: print(round(t,1),'soll',[round(s,3) for s in o],'neu',[(round(float(s),3),q) for s,q,_ in A.autos(lage,b)],'jetzige Fassung',[(round(float(s),3),q) for s,q,_ in alt.autos(lage,b)])
