import json,collections,random
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
Y=collections.defaultdict(list)
for r in rows: Y[(r['lccn'],r['year'])].append(r)
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
openE={k for k,v in E.items() if any(r['local'] for r in v)}
ys=[(k,v) for k,v in Y.items() if len(v)>=6 and (k[0],k[1]//10*10) in openE]
c=collections.Counter()
for k,v in ys:
    h=sum(r['local'] for r in v); c['0' if h==0 else 'all' if h==len(v) else 'mixed']+=1
print('open paper-years n>=6:',len(ys),c)
# permutation null: shuffle hits within era, recount
sim=collections.Counter()
random.seed(1)
for it in range(20):
    for e,v in E.items():
        if e not in openE: continue
        hs=[r['local'] for r in v]; random.shuffle(hs)
        byy=collections.defaultdict(list)
        for r,h in zip(v,hs): byy[r['year']].append(h)
        for y,l in byy.items():
            if len(l)>=6: sim['0' if sum(l)==0 else 'all' if sum(l)==len(l) else 'mixed']+=1
print('null (shuffled within era)/20:',{k:v/20 for k,v in sim.items()})
# mixed years: misses with regions vs without
m=[r for k,v in ys for r in v if not r['local'] and 0<sum(x['local'] for x in v)<len(v)]
print('misses in mixed years',len(m),'regions0',sum(r['n_regions']==0 for r in m))
# consecutive-issue switching: in 1870s dense papers, P(hit | prev hit) vs P(hit|prev miss)
tr=collections.Counter()
for l in {r['lccn'] for r in rows}:
    v=sorted([r for r in rows if r['lccn']==l],key=lambda r:r['date'])
    for a,b in zip(v,v[1:]):
        if (b['year']*12+b['month'])-(a['year']*12+a['month'])<=2 and (l,a['year']//10*10) in openE:
            tr[(a['local'],b['local'])]+=1
print('transitions (<=2 months apart)',tr, 'P(hit|hit)=%.2f P(hit|miss)=%.2f'%(tr[(True,True)]/(tr[(True,True)]+tr[(True,False)]),tr[(False,True)]/(tr[(False,True)]+tr[(False,False)])))
