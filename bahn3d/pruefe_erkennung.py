"""Alte Erkennung aus rundenzaehler/ auf echtem und gerechnetem Bild: Findet sie Bahn (Kameralage) und die vier Autos gleich gut?"""
import sys, os, json, time, numpy as np, cv2; R='../rundenzaehler/'; sys.path.insert(0,R); H='./'; import plan, schiene, auge; cv2.setNumThreads(2)
n,datei=sys.argv[1],sys.argv[2]; b=cv2.resize(cv2.imread(H+datei),(960,720)); d=plan.lade(R+'strecke.json'); t=time.time(); r=plan.suche(d,b,frist=25.); p=r[0] if isinstance(r,tuple) else r
if p is None: print(n,'Bahn NICHT gefunden',r); sys.exit()
p=np.asarray(getattr(p,'p',p),float).ravel()[:7]; Ro=cv2.Rodrigues(p[1:4])[0]; print('%-10s Bahn gefunden in %.1f s, Kamera bei %s, Brennweite %.0f'%(n,time.time()-t,np.round(-Ro.T@p[4:7],3),p[0]),end=' | ')
l=plan.Lage(d,p); a=plan.Aussehen(R+'bahn-aussehen-licht.npz'); s=schiene.Schienen(); k=cv2.resize(b,(480,360),interpolation=cv2.INTER_AREA); s.sieh(l,a,k,None)
for nr,g,o in ((1,0,.063),(2,1,.755),(5,1,.496),(6,0,.769),('leer .30',0,.30),('leer .60',1,.60),('leer .90',1,.90)): i=(int(o*s.N)+np.arange(-9,10))%s.N; print(nr,'%.2f'%float(s.e[g,i].max()),end='  ')
print()
