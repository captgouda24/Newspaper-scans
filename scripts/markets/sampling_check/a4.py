import json,collections,random,math
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
# era status from screen samples only
st={}
for e,v in E.items():
    s=[r for r in v if r['screen_sample']]
    st[e]=('open_by_sample' if any(r['local'] for r in s) else 'closed_by_sample' if s else 'nosample')
print(collections.Counter(st.values()))
# eras whose screen sample all missed, yet some other issue hit
c=collections.Counter()
for e,v in E.items():
    s=[r for r in v if r['screen_sample']]; o=[r for r in v if not r['screen_sample']]
    if st[e]=='closed_by_sample':
        c['closed: others read']+=len(o); c['closed: others hit']+=sum(r['local'] for r in o)
        if any(r['local'] for r in o): c['closed eras reopened']+=1
        c['closed eras']+=1; c['closed eras with others read']+= bool(o)
print(c)
# resampling: in open eras with >=12 issues, P(k random issues all miss)
op=[v for e,v in E.items() if any(r['local'] for r in v) and len(v)>=12]
random.seed(0)
for k in [1,2,3,4,5,6,8,10,12]:
    m=0;n=0
    for v in op:
        for _ in range(200):
            m+= not any(r['local'] for r in random.sample(v,k)); n+=1
    print(f'k={k}: P(all miss | open era)={m/n:.3f}')
# same but with issues spread: one per distinct year/season
# per-era hit-share distribution in open eras (n>=12)
sh=sorted(sum(r['local'] for r in v)/len(v) for v in op)
print('open eras n>=12:',len(op),'hit share quartiles',[round(sh[int(q*(len(sh)-1))],2) for q in (0,.1,.25,.5,.75,.9,1)])
