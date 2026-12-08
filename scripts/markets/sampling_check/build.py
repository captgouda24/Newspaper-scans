import json,os,gzip,csv,collections
Q=os.path.expanduser('~/.newspaper-queue')
R=Q+'/results/market_local'
# index
idx={}
with gzip.open(Q+'/tasks/sources/index_markets_local.tsv.gz','rt') as f:
    for r in csv.DictReader(f,delimiter='\t'):
        idx[f"ML_{r['lccn']}_{r['date'].replace('-','')}e{r['edition']}"]=r
print('index',len(idx))
rows=[]
for d in sorted(os.listdir(R)):
    f=os.path.join(R,d,'issue.json')
    if not os.path.exists(f): continue
    try: j=json.load(open(f))
    except Exception: continue
    p=d.split('_'); lccn=p[1]; date=p[2].split('e')[0]; R_=len(p)==4
    base='_'.join(p[:3])
    reps=j.get('reports') or []
    loc=[r for r in reps if not r.get('distant')]
    dist=[r for r in reps if r.get('distant')]
    rg={}
    try: rg=json.load(open(os.path.join(R,d,'regions.json')))
    except Exception: pass
    hs=rg.get('haiku_screen') or {}
    ix=idx.get(base,{})
    notes=j.get('notes') or ''
    rows.append(dict(id=d,base=base,R=R_,lccn=lccn,date=date,year=int(date[:4]),month=int(date[4:6]),
        local=len(loc)>0, local_rows=sum(len(r.get('rows') or []) for r in loc),
        distant=len(dist)>0, n_regions=len(rg.get('regions') or []),
        pages_checked=len(j.get('pages_checked') or []), n_pages=int(ix.get('n_pages') or 0),
        haiku=bool(hs), haiku_local=len(hs.get('local_pages') or []), haiku_failed=len(hs.get('failed') or []),
        haiku_audit=hs.get('audit'), page_filter=bool(rg.get('page_filter')), distant_filter=bool(rg.get('distant_filter')),
        bulk=(j.get('screen') or {}).get('source')=='bulk OCR',
        notread=notes.startswith(('NOT READ','UNREAD')), notes=notes,
        screen_sample=ix.get('screen')=='1', layer=ix.get('layer'), month_rank=ix.get('month_rank'), dist_mi=ix.get('dist_mi'),
        page_seqs_local=sorted({r['page_seq'] for r in loc})))
json.dump(rows,open('issues.json','w'))
print(len(rows), sum(not r['n_pages'] for r in rows),'without index')
