import json,sys
for f in sys.argv[1:]:
    E=[json.loads(z) for z in open(f)]
    for e in E: print(e['saat'],'hell',e['hell'],'am Start',e['aufgestellt'],'| Rennen: Stöße %d Abflüge %d Unfälle %d gelb %.0f s falsche Namen %.0f s gibt auf %d geschoben %d'%(e['stoss'],e['abflug'],e['unfall'],e.get('gelb',0),e['falsch_rennen'],e['irrtum'],e['geschoben']),'Runden',[len(v) for v in e['runden'].values()],[w for w in e['warum'] if w[0]!='Antippen, cm daneben' and w[2]>(e['aufgestellt'] or 999)][:4])
    n=len(E); print(f.split('/')[-1],n,'Rennen, sauber (kein Abflug, höchstens 3 Stöße):',sum(e['abflug']==0 and e['stoss']<=3 for e in E),'| Stöße %.1f Abflüge %.2f gelb %.1f s Runden je Rennen %.1f'%(sum(e['stoss'] for e in E)/n,sum(e['abflug'] for e in E)/n,sum(e.get('gelb',0) for e in E)/n,sum(len(v) for e in E for v in e['runden'].values())/n))
