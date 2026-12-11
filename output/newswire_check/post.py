import csv,ast,collections
titles={r['lccn']:r for r in csv.DictReader(open('/home/user/ns-main/data/raw/ca_titles.csv'))}
ST=['kansas','nebraska','iowa','ohio','michigan']
for y in [1965,1975]:
    rows=list(csv.DictReader(open(f'papers_{y}.csv')))
    print(f'== {y}: {len(rows)} papers')
    anyca=0; c=collections.Counter(); ex=collections.defaultdict(list)
    for r in rows:
        ls=[l for t in ast.literal_eval(r['lccn']) for l in t]
        st=ast.literal_eval(r['state'])[0][0]
        ti=ast.literal_eval(r['title'])
        hit=[l for l in ls if l in titles]
        if hit: anyca+=1
        c[st]+=1; ex[st].append((ti[0],ast.literal_eval(r['city'])[0][0],int(r['n_dates']),'CA-lccn:'+(titles[hit[0]]['first_issue'][:4]+'-'+titles[hit[0]]['last_issue'][:4] if hit else 'none')))
    print(' papers with any lccn in ca_titles:',anyca)
    for s in ST: print(f'  {s} ({c[s]}):',sorted(ex[s]))
