import sys, csv, gzip, os
sys.path.insert(0,'/tmp/claude-0/s/359286754046/scratchpad/bin')
import krex
rows=list(csv.DictReader(open('/tmp/claude-0/s/359286754046/scratchpad/ksd/data/price_sources/krex_kansas_farmer_issues.csv')))
yrs=set(range(1887,1897))|set(range(1903,1912))
sel=[r for r in rows if r['date_published'][:4].isdigit() and int(r['date_published'][:4]) in yrs and r['date_published'][5:7] in ('12','01')]
print(len(sel),flush=True)
for r in sorted(sel,key=lambda r:r['date_published']):
    fn=f"kf/{r['date_published']}_{r['uuid'][:8]}.txt.gz"
    if os.path.exists(fn): continue
    try:
        t=krex.text(r['uuid'])
        if t: gzip.open(fn,'wt').write(t); print(fn,len(t),flush=True)
    except Exception as e: print('ERR',fn,e,flush=True)
