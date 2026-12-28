"""Ablauf eines simulierten Falls: wahre Orte gegen das, was das Auge glaubt"""
import sys; sys.argv=[sys.argv[0]]+sys.argv[1:]; sys.path.insert(0,__import__('os').path.abspath(__file__ + '/../..') + '/testdaten')
import bahnsim as B
q=open(B.__file__).read(); a="        T[0] = round(t + DT, 4)\n"; assert q.count(a)==1
VON,BIS,JE=[float(x) for x in sys.argv[sys.argv.index('--spur')+1].split(',')]
q=q.replace(a,"""        if %r<=t<=%r and int(round(t/DT))%%int(%r/DT)==0:
            g=lambda x:p.p[x['nr']].ki
            print('%%.1f'%%t,' '.join('%%d:%%s%%.3f v%%.1f g%%d%%s %%s %%s |'%%(x['nr'],'iab'[x['spur']],x['s'],x['v'],x['stufe'],'' if x['licht'] else 'x',(lambda b:'—' if b is None else '%%s%%.3f%%s'%%('iab'[b.gleis] if hasattr(b,'gleis') else '?',b.s,'' if t-b.t<.2 else '(%%.1f)'%%(t-b.t)))(a.v.spuren.get(x['nr'])),g(x).lage(t)['tut'][:8]) for x in sorted(autos,key=lambda x:x['nr'])),'namenlos',['%%s%%.3f'%%('iab'[b.gleis],b.s) for b in a.v.namenlos if hasattr(b,'gleis')],'zu',int(a.schienen.zu.sum()) if hasattr(a,'schienen') and a.schienen.bereit else '',(p.probe or {}).get('schritt',''),(p.probe or {}).get('nr',''),'dran',sorted((p.aufstellung or {}).get('dran',[])),'platz',{k:v for k,v in (p.aufstellung or {}).get('platz',{}).items()})
"""%(VON,BIS,JE)+a+"        if t > %r: break\n"%BIS)
b_="hart = x['v'] - y['v'] > .25; e['stoss'] += hart"; assert q.count(b_)==1
q=q.replace(b_,b_+"; hart and print('STOSS %.2f %d(%.2f m/s, Gas %d, %s) auf %d(%.2f) bei %s%.3f gelb %s zu %d los %s'%(t,x['nr'],x['v'],x['stufe'],p.p[x['nr']].ki.lage(t)['tut'],y['nr'],y['v'],'iab'[x['spur']],x['s'],p.gelb is not None,int(a.schienen.zu.sum()),p.los))")
exec(compile(q.replace("os.path.abspath(__file__)",repr(B.__file__)),'bahnsim','exec'))
