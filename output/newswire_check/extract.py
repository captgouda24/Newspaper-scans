import json,sys,collections,csv
fn,out=sys.argv[1],sys.argv[2]
d=json.load(open(fn))
c=collections.Counter(); dates=collections.defaultdict(set)
for r in d:
    for m in r.get('newspaper_metadata') or []:
        k=(m.get('lccn'),(m.get('newspaper_title') or '').strip(),(m.get('newspaper_city') or '').strip(),(m.get('newspaper_state') or '').strip())
        c[k]+=1
        for dt in r.get('dates') or []: dates[k].add(dt)
with open(out,'w',newline='') as f:
    w=csv.writer(f); w.writerow(['lccn','title','city','state','n_articles','n_dates'])
    for k,v in c.items(): w.writerow(list(k)+[v,len(dates[k])])
print(fn,len(d),len(c))
