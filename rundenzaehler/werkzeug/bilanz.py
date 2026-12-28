import json,sys
for f in sys.argv[1:]:
    E=[json.loads(z) for z in open(f)]
    for name,k in (('alle',E),('saubere Vorlage',[e for e in E if e['saat']%3]),('schmutzige',[e for e in E if not e['saat']%3])):
        if k: n=len(k); print('%-14s %-16s %3d Fälle: erkannt %3.0f %%, am Start %3.0f %%, sauber %3.0f %%, ohne Hilfe %3.0f %% | falsche Namen %.1f s + Rennen %.1f s, Stöße %.1f, Abflüge %.2f, gibt auf %.2f'%(f.split('/')[-1],name,n,*[100*sum(map(g,k))/n for g in (lambda e:bool(e['erkannt']),lambda e:e['aufgestellt'] is not None,lambda e:e['sauber'],lambda e:e['sauber'] and not e['geschoben'])],*[sum(e[q] for e in k)/n for q in('falsch_auf','falsch_rennen','stoss','abflug','irrtum')]))
