import json,collections,random
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
for e,v in E.items():
    s=[r for r in v if r['screen_sample']]; o=[r for r in v if not r['screen_sample']]
    if s and not any(r['local'] for r in s) and o:
        print(e,'samples',len(s),'others',len(o),'hits',sum(r['local'] for r in o), 'first hit',min([r['date'] for r in o if r['local']] or ['-']),'sample dates',[r['date'] for r in s])
op=[v for e,v in E.items() if any(r['local'] for r in v) and len(v)>=12]
random.seed(0)
def spread(v,k):
    by=collections.defaultdict(list)
    for r in v: by[r['year']].append(r)
    ys=list(by); random.shuffle(ys)
    out=[]
    while len(out)<k:
        for y in ys:
            if len(out)<k and by[y]: out.append(by[y].pop(random.randrange(len(by[y]))))
    return out
for k in [4,6,8,10,12]:
    m=n=0
    for v in op:
        if len({r['year'] for r in v})<3: continue
        for _ in range(200):
            m+= not any(r['local'] for r in spread([*v],k)); n+=1
    print(f'spread k={k}: {m/n:.3f}')
