import json,collections,math
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
P={p['lccn']:p for p in json.load(open('papers.json'))}
ps=[p for p in P.values() if p['n']>=3]
print('papers n>=3:',len(ps),' issues',sum(p['n'] for p in ps))
bins=collections.Counter()
for p in ps:
    s=p['hits']/p['n']
    b='0' if s==0 else '1' if s==1 else f"{min(int(s*10),9)/10:.1f}-"
    bins[b]+=1
for b in sorted(bins): print(b,bins[b])
print('n quantiles never:',sorted(p['n'] for p in ps if p['hits']==0)[::10])
print('n quantiles some:',sorted(p['n'] for p in ps if p['hits']>0)[::10])
# paper-decade
E=collections.defaultdict(list)
for r in rows: E[(r['lccn'],r['year']//10*10)].append(r)
es=[(k,v) for k,v in E.items() if len(v)>=3]
b2=collections.Counter()
for k,v in es:
    s=sum(r['local'] for r in v)/len(v)
    b2['0' if s==0 else '1' if s==1 else f"{min(int(s*10),9)/10:.1f}-"]+=1
print('paper-decades n>=3',len(es)); [print(' ',b,b2[b]) for b in sorted(b2)]
# among sometimes eras with n>=10
mid=[(k,v) for k,v in es if len(v)>=10 and 0<sum(r['local'] for r in v)<len(v)]
print('mixed eras n>=10:',len(mid),'of',sum(len(v)>=10 for k,v in es))
