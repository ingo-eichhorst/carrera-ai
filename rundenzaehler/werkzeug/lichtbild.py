"""lichtbild.py ZIEL.npz FLICKEN.npz ORDNER von-bis [von-bis …]: leere Bahn aus frischen Bildern lernen; die Bereiche (Autos) kommen aus FLICKEN, in Helligkeit angeglichen"""
import sys, os, glob, json, numpy as np
sys.path.insert(0,__import__('os').path.abspath(__file__ + '/../..')); import cv2, plan
L=__import__('os').path.abspath(__file__ + '/../..') + '/'; Z,F,O=sys.argv[1:4]; os.path.exists(Z) and os.remove(Z)
B=[cv2.resize(cv2.imread(q),(480,360),interpolation=cv2.INTER_AREA) for q in sorted(glob.glob(O+'/*.png'))]
d=plan.lade(L+'strecke.json'); p=np.array(json.load(open(L+'kamera.json'))['p']); lage=plan.Lage(d,p); a=plan.Aussehen(Z); X=[a.streifen(lage,b) for b in B]; N=X[0].shape[1]; s=np.arange(N)/N; f=np.ones((3,N),bool); T=np.median(np.stack(X),0); erg=T.copy(); alt=np.load(F)['leer'].astype(np.float32)
for r in sys.argv[4:]:
    sp,r=(r.split(':')+[None])[:2] if ':' in r else ('012',r); von,bis=(float(x) for x in r.split('-')); m=(s>=von)&(s<=bis) if von<bis else (s>=von)|(s<=bis)
    for g in (int(x) for x in sp): f[g,m]=False
    k=np.flatnonzero(m); rand=np.array([*range(k[0]-14,k[0]),*range(k[-1]+1,k[-1]+15)])%N if von<bis else np.array([*range(int(von*N)-14,int(von*N)),*range(int(bis*N)+1,int(bis*N)+15)])%N
    for g in (int(x) for x in sp): v=np.nanmedian(T[g,rand]-alt[g,rand],(0,1)); erg[g,k]=alt[g,k]+np.nan_to_num(v)
a.leer=erg.astype(np.float32); a.ruhe=np.zeros((2,3,N),np.float32); R=np.random.default_rng(5); M=[]
for i in range(60):
    l=plan.Lage(d,p+R.normal(0,1,7)*(2.0,.0012,.0012,.0012,.0016,.0016,.003)); _,_,m=a.merkmale(a.streifen(l,B[i%len(B)])); M.append(np.where(f&~a.unten,m,np.nan))
M=np.array(M); M=np.nanmax(np.stack([np.roll(M,j,3) for j in (-1,0,1)]),0); M=np.nan_to_num(np.nanpercentile(M,80,0))
a.ruhe=(.75*np.stack([np.clip(M[0]-4,0,12),np.clip(M[1]-.1,0,.6)])).astype(np.float32); a.sichere(); print('gelernt aus',len(B),'Bildern')
