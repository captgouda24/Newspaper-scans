import json,collections
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
P={p['lccn']:p for p in json.load(open('papers.json'))}
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
def trait(l,k):
    p=P[l]
    if k=='lang': return 'English' if p['lang']=='English' else 'non-English/bilingual'
    if k=='city': return '25k+ city (1910)' if p['pop25k'] else 'small town'
    if k=='dist_mi':
        d=int(p['dist_mi'] or 0); return '<100 mi' if d<100 else '100-300' if d<300 else '300+'
    return p[k]
def tab(k,dec=False):
    g=collections.defaultdict(list)
    for (l,d),v in E.items():
        if len(v)<3: continue
        g[d if dec else trait(l,k)].append(v)
    print(f'--- {k}')
    for t,vs in sorted(g.items(),key=lambda x:str(x[0])):
        op=[v for v in vs if any(r['local'] for r in v)]
        share=[sum(r['local'] for r in v)/len(v) for v in op]
        dist=[sum(r['distant'] for r in v)/len(v) for v in vs if not any(r['local'] for r in v)]
        print(f'{str(t):24s} eras={len(vs):4d} open={len(op)/len(vs):.2f}  mean hit share in open={sum(share)/max(1,len(share)):.2f}  closed eras: issues w/ distant={sum(dist)/max(1,len(dist)):.2f}')
for k in ['state','freq','lang','city','dist_mi']: tab(k)
tab('decade',True)
# distant-only: among closed eras, share of issues with distant report
