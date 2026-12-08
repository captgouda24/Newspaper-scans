import json,collections,random
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
P={p['lccn']:p for p in json.load(open('papers.json'))}
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
openE={k for k,v in E.items() if any(x['local'] for x in v)}
never={l for l,p in P.items() if p['hits']==0 and p['n']>=3}
some={l for l,p in P.items() if p['hits']>0}
def stratum(r):
    if r['local']: return None
    e=(r['lccn'],r['year']//10*10)
    if r['lccn'] in never: return 'A_never'
    if r['lccn'] in some and e in openE: return 'B_open_noregions' if r['n_regions']==0 else 'C_open_read'
    if r['lccn'] in some: return 'D_closed_era'
pop=collections.defaultdict(list)
for r in rows:
    s=stratum(r)
    if s: pop[s].append(r)
print({k:len(v) for k,v in pop.items()})
want={'A_never':40,'B_open_noregions':30,'C_open_read':20,'D_closed_era':10}
random.seed(20261208)
sel=[]
for s,k in want.items():
    v=pop[s][:]; random.shuffle(v); used=set()
    for r in v:
        if r['lccn'] in used or r['n_pages']>12: continue
        used.add(r['lccn']); sel.append(dict(stratum=s,**r))
        if len([x for x in sel if x['stratum']==s])==k: break
json.dump(sel,open('sample.json','w'),indent=0)
json.dump({k:len(v) for k,v in pop.items()},open('strata_pop.json','w'))
print(len(sel),sum(r['n_pages'] for r in sel),'pages', collections.Counter(r['stratum'] for r in sel))
