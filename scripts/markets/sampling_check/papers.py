import json,csv,collections,math
rows=[r for r in json.load(open('issues.json')) if not r['R'] and not r['notread']]
T={r['lccn']:r for r in csv.DictReader(open('/home/user/ns-main/data/raw/ca_titles.csv'))}
yi=collections.defaultdict(dict)
for r in csv.DictReader(open('/home/user/ns-main/data/raw/ca_title_year_issues_1850_1922.csv')):
    yi[r['lccn']][int(r['year'])]=int(r['n_issues'])
big={(r['city'].lower(),r['state']):int(r['pop1910_k']) for r in csv.DictReader(open('/home/user/ns-main/data/ref/cities_1910.csv'))}
def freq(l):
    v=sorted(yi.get(l,{}).values())
    if not v: return 'unknown'
    m=v[len(v)*3//4]  # upper quartile of issues/yr (partial years low)
    return 'daily' if m>=200 else 'semi/tri-weekly' if m>=80 else 'weekly' if m>=35 else 'less/partial'
P=collections.defaultdict(list)
for r in rows: P[r['lccn']].append(r)
out=[]
for l,v in P.items():
    t=T.get(l,{})
    out.append(dict(lccn=l,title=t.get('title',''),state=t.get('state',''),city=t.get('city',''),lang=t.get('language',''),
      freq=freq(l),pop25k=big.get((t.get('city','').lower(),t.get('state',''))),
      n=len(v),hits=sum(r['local'] for r in v),dist=sum(r['distant'] for r in v),
      dist_only=sum(r['distant'] and not r['local'] for r in v),
      decades=sorted({r['year']//10*10 for r in v}),dist_mi=v[0]['dist_mi']))
json.dump(out,open('papers.json','w'))
print(len(out), collections.Counter(p['state'] for p in out).most_common(), collections.Counter(p['freq'] for p in out), collections.Counter(p['lang'] for p in out))
print(sum(1 for p in out if not p['title']),'no title')
