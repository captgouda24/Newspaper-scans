import json,collections
from cats import cat
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
P={p['lccn']:p for p in json.load(open('papers.json'))}
nv=[p for p in P.values() if p['hits']==0 and p['n']>=3]
c=collections.defaultdict(list)
for p in nv: c[cat(p['lccn'])].append(p)
for k,v in c.items(): print(k,len(v),'issues',sum(p['n'] for p in v),'with distant',sum(p['dist'] for p in v), 'n>=8:',sum(p['n']>=8 for p in v))
g=c['general town paper']; print('general never papers n dist:',sorted((p['n'],p['dist']) for p in g))
# paired haiku vs not within open eras
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
a=b=na=nb=0
for e,v in E.items():
    if not any(r['local'] for r in v): continue
    h=[r for r in v if r['haiku']]; o=[r for r in v if not r['haiku']]
    if len(h)>=3 and len(o)>=3:
        a+=sum(r['local'] for r in h); na+=len(h); b+=sum(r['local'] for r in o); nb+=len(o)
print('paired eras: haiku %d/%d=%.2f  ocr-only %d/%d=%.2f'%(a,na,a/na,b,nb,b/nb))
# month_rank0 seasonal in open eras
op=[r for e,v in E.items() if any(x['local'] for x in v) for r in v if r['month_rank']=='0']
for q,ms in [('DJF',(12,1,2)),('MAM',(3,4,5)),('JJA',(6,7,8)),('SON',(9,10,11))]:
    v=[r for r in op if r['month']in ms]; print(q,'%d/%d=%.2f'%(sum(r['local'] for r in v),len(v),sum(r['local'] for r in v)/len(v)))
# per-paper seasonality test: papers with >=24 issues in open eras, chi2 by season
import math
sig=0;tot=0
for l in {r['lccn'] for r in rows}:
    v=[r for r in rows if r['lccn']==l and (l,r['year']//10*10) in {e for e in E if any(x['local'] for x in E[e])}]
    if len(v)<24: continue
    h=sum(r['local'] for r in v)
    if h in (0,len(v)): continue
    tot+=1; p=h/len(v); chi=0
    for ms in [(12,1,2),(3,4,5),(6,7,8),(9,10,11)]:
        s=[r for r in v if r['month'] in ms]
        if not s: continue
        ex=p*len(s); o=sum(r['local'] for r in s)
        chi+=(o-ex)**2/ex+((len(s)-o)-(len(s)-ex))**2/(len(s)-ex)
    sig+=chi>7.81
print('papers with seasonal difference at 5%%: %d of %d'%(sig,tot))
