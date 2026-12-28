import sys,os; sys.path.insert(0,sys.argv[1]); import cv2,numpy as np,aufnahme,plan,schiene; cv2.setNumThreads(1); L=__import__('os').path.abspath(__file__ + '/../..') + '/'
for n in sys.argv[2:]:
    a=aufnahme.Aufnahme(n); l=plan.Lage(plan.lade(L+'strecke.json'),a.daten['kamera']['p']); P=schiene.Leute(); r=[]; an=None
    for t,b in a.bilder():
        b=b if b.shape[1]==480 else cv2.resize(b,(480,360),interpolation=cv2.INTER_AREA); m=P.nimm(b,l); h=m is not None and bool(((m>0)&P.bahn).any())
        if h and an is None: an=t
        if not h and an is not None: r.append((round(an,1),round(t-an,1))); an=None
    if an is not None: r.append((round(an,1),'Ende'))
    print(sys.argv[1][:12],os.path.basename(n)[:42],len(r),r[:16])
