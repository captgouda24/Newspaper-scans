import json,os,collections,math
S=json.load(open('sample.json')); pop=json.load(open('strata_pop.json'))
R=os.path.expanduser('~/.newspaper-queue/results/market_local')
out=[]
for s in S:
    f=f"full/{s['id']}.json"
    if not os.path.exists(f): continue
    j=json.load(open(f))
    pg=j['pages']
    loc=[k for k,v in pg.items() if v.get('local_report')]
    rg=json.load(open(f"{R}/{s['id']}/regions.json")) if os.path.exists(f"{R}/{s['id']}/regions.json") else {}
    regp=sorted({r['page_seq'] for r in rg.get('regions') or []})
    hs=rg.get('haiku_screen') or {}
    out.append(dict(id=s['id'],stratum=s['stratum'],n_pages=j['n_pages'],errors=[k for k,v in pg.items() if v.get('error')],
      local_pages=loc, local=[{x:pg[k].get(x) for x in ('local_heading','local_quote','local_quarter','local_confidence')}|{'page':k} for k in loc],
      distant=any(v.get('distant_report') for v in pg.values()),
      distant_places=sorted({p for v in pg.values() for p in (v.get('distant_places') or [])}),
      ads=any(v.get('ad_prices') for v in pg.values()), ad_quotes=[v.get('ad_quote') for v in pg.values() if v.get('ad_prices')],
      kinds=[v.get('page_kind') for v in pg.values()], legib=[v.get('legibility') for v in pg.values()],
      region_pages=regp, haiku_screened=hs.get('screened'), haiku_local=hs.get('local_pages'), page_filter=rg.get('page_filter'),
      pipeline_pages_checked=s['pages_checked'], notes=s['notes'][:200], cost=j['cost_usd']))
json.dump(out,open('p2.json','w'),indent=1)
c=collections.defaultdict(lambda:[0,0])
for o in out: c[o['stratum']][0]+=1; c[o['stratum']][1]+=bool(o['local_pages'])
print(dict(c), 'cost',round(sum(o['cost'] for o in out),2))
for o in out:
    if o['local_pages']: print(o['id'],o['stratum'],o['local'],'regions on',o['region_pages'],'haiku',o['haiku_screened'],o['haiku_local'],o['page_filter'])
