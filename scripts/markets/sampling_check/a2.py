import json,collections,math
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
openE={k for k,v in E.items() if any(r['local'] for r in v)}
def rate(v): return f"{sum(r['local'] for r in v)}/{len(v)}={sum(r['local'] for r in v)/max(1,len(v)):.2f}"
op=[r for r in rows if (r['lccn'],r['year']//10*10) in openE]
print('open-era issues',rate(op))
for name,f in [('haiku screened',lambda r:r['haiku']),('not haiku',lambda r:not r['haiku']),
   ('page_filter',lambda r:r['page_filter']),('no page_filter',lambda r:not r['page_filter']),
   ('bulk OCR',lambda r:r['bulk']),('n_regions==0',lambda r:r['n_regions']==0),('n_regions>0',lambda r:r['n_regions']>0),
   ('distant present',lambda r:r['distant']),('screen sample',lambda r:r['screen_sample']),('month_rank0',lambda r:r['month_rank']=='0'),
   ('month_rank1/2',lambda r:r['month_rank'] in('1','2'))]:
    print(f"{name:18s}",rate([r for r in op if f(r)]))
# misses in open eras: why
m=[r for r in op if not r['local']]
print('open-era misses',len(m))
print(' regions0',sum(r['n_regions']==0 for r in m),' pages_checked0',sum(r['pages_checked']==0 for r in m),' haiku',sum(r['haiku'] for r in m),' haiku said local',sum(r['haiku_local']>0 for r in m))
# by decade
for d in range(1870,1930,10):
    v=[r for r in op if r['year']//10*10==d]; print(d,rate(v), 'haiku share',round(sum(r['haiku'] for r in v)/max(1,len(v)),2))
# seasonality
for mth in range(1,13):
    v=[r for r in op if r['month']==mth]; print('month',mth,rate(v))
