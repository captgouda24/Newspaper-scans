import csv,collections,re
ca_ty=set(); ca_l=set()
for r in csv.DictReader(open('/home/user/ns-main/data/raw/ca_title_year_issues_1850_1922.csv')):
    if int(r['n_issues'] or 0)>0: ca_ty.add((r['lccn'],int(r['year'])))
    ca_l.add(r['lccn'])
titles={r['lccn']:r for r in csv.DictReader(open('/home/user/ns-main/data/raw/ca_titles.csv'))}
print('ca_titles',len(titles),'ca_ty lccns',len(ca_l))
ST=['kansas','nebraska','iowa','ohio','michigan']
for y in [1885,1895,1905,1915,1965,1975]:
    rows=list(csv.DictReader(open(f'papers_{y}.csv')))
    lccns=collections.Counter(r['lccn'] for r in rows)
    fmt=collections.Counter(re.sub(r'\d','9',r['lccn']) for r in rows)
    intitles=sum(r['lccn'] in titles for r in rows)
    print(f'\n== {y}: {len(rows)} paper keys, {len(lccns)} distinct lccn, in ca_titles {intitles}, formats {fmt.most_common(5)}')
    dup=[l for l,n in lccns.items() if n>1]
    if dup: print(' lccns w/ multiple title/city variants:',len(dup))
    if y<=1922:
        notin=[r for r in rows if (r['lccn'],y) not in ca_ty]
        print(f' not in CA for year: {len(notin)}/{len(rows)}; of those in ca_titles at all: {sum(r["lccn"] in titles for r in notin)}')
        for r in notin[:8]: print('   ',r, titles.get(r['lccn'],{}).get('first_issue'), titles.get(r['lccn'],{}).get('last_issue'))
        for s in ST:
            sr=[r for r in rows if r['state'].lower()==s]
            n=[r for r in sr if (r['lccn'],y) not in ca_ty]
            print(f'  {s}: {len(sr)} papers, {len(n)} not in CA-year', [ (r['lccn'],r['title'],r['city']) for r in n][:6])
    else:
        st=collections.Counter(r['state'].lower() for r in rows)
        print(' states:',st.most_common(12))
        for s in ST: print('  ',s,[(r['lccn'],r['title'],r['city'],r['n_dates']) for r in rows if r['state'].lower()==s])
        print('  sample:',[(r['lccn'],r['title'],r['city'],r['state']) for r in rows[:15]])
        print('  in ca_titles:',[(r['lccn'],r['title'],titles[r['lccn']]['last_issue']) for r in rows if r['lccn'] in titles][:10])
