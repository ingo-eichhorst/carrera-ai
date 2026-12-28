"""messen.py NUMMER BIS_ORT: fährt ein Auto mit langsam steigendem Gas und schreibt Gasstufe und Tempo mit; hält bei BIS_ORT, bei 1,5 m/s oder nach 16 s"""
import http.client,json,sys,time,collections; L=8.8485; nr,bis=int(sys.argv[1]),float(sys.argv[2])
def frage(art,pfad,d=None):
    c=http.client.HTTPConnection('127.0.0.1',8132,timeout=4); c.request(art,pfad,json.dumps(d) if d else None,{'Content-Type':'application/json'} if d else {}); return c.getresponse().read().decode()
k=http.client.HTTPConnection('127.0.0.1',8132,timeout=5); k.request('GET','/karte'); r=k.getresponse()
def karte():
    while True:
        z=r.readline()
        if z.startswith(b'data: '): return json.loads(z[6:])
K='messen-%09d'%(time.time()*10%1e9); frage('POST','/api/befehl',dict(befehl='regler_nimm',nr=nr,kennung=K)); frage('POST','/api/befehl',dict(befehl='regler_hoechst',nr=nr,kennung=K,hoechst='voll')); n=0; frei=None; t0=time.time(); M=collections.defaultdict(list); warum='Zeit'; f=''; los=None
try:
    while time.time()-t0<30:
        d=karte(); t=time.time(); n+=1; a=next((x for x in d['autos'] if x['nr']==nr),None)
        if n%8==1 and f!='bereit': f=json.loads(frage('GET','/api/stand'))['regler']['funk']
        if f!='bereit': stufe=0
        else:
            frei=frei or t; stufe=0 if t-frei<.7 else min(14,3+(t-frei-.7)/1.1)
            if los is None and a and a['v']>.25: los=stufe
            if los is not None: stufe=min(stufe,los+3.5)
            if t-frei>17: break
        if a and a.get('alter',0)<.3:
            M[int(stufe)].append((round(a['s'],3),a['v']))
            if (bis-a['s']+.5)%1-.5<0 and a['s']>.5: warum='am Ziel'; break
            if a['v']>1.5: warum='schnell genug'; break
            if any(0<(x['s']-a['s'])%1*L<.45 and (x['quer']>0)==(a['quer']>0) for x in [*d['autos'],*d['fremd']] if x is not a and x.get('nr')!=nr): warum='etwas im Weg'; break
        frage('POST','/regler-draht',dict(k=K,nr=nr,gas=int(stufe)*8/127+.03 if stufe>=1 else 0,taste=False,n=n))
finally:
    for i in range(6): n+=1; frage('POST','/regler-draht',dict(k=K,nr=nr,gas=0,taste=False,n=n)); time.sleep(.03)
    frage('POST','/api/befehl',dict(befehl='regler_frei',nr=nr))
print('Ende:',warum,'| rollte los ab Stufe',los and round(los,1)); [print('Stufe %2d: Tempo Ende %.2f m/s, Ort %.3f–%.3f'%(g,sorted(v for _,v in M[g][-6:])[len(M[g][-6:])//2],M[g][0][0],M[g][-1][0])) for g in sorted(M)]
