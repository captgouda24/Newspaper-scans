import json,glob,os,sys,collections
SCRATCH=os.environ.get('SCRATCH_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'work', 'scratch'))  # inputs of this one-off test (not committed)
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import locate
Q=os.path.expanduser('~/.newspaper-queue/results/market_tables')
A=os.path.join(SCRATCH, 'mtloc/alto')
DIST={'philadelphia','baltimore','new york','london','havana','norfolk','chicago'}
def is_local(r):
    if r['report_type'] in ('securities','money_gold_exchange'): return False
    mp=(r.get('market_place') or '').strip().lower()
    if mp in DIST: return False
    h=(r.get('heading') or '').lower()
    if any(d in h for d in DIST) and not mp: return False
    ft=(r.get('full_text') or '').lower()[:200]
    if 'gold c' in ft or 'sales of money' in ft or 'sale of money' in ft: return False
    return True
def cover(a,b):
    ix=max(0,min(a[2],b[2])-max(a[0],b[0])); iy=max(0,min(a[3],b[3])-max(a[1],b[1]))
    ar=(a[2]-a[0])*(a[3]-a[1]); return ix*iy/ar if ar>0 else 0
st=collections.Counter(); misses=[]; area=0; npages=0; ncand=0; pages_flag=0
for pd in sorted(glob.glob(Q+'/*/*/')):
    pid=pd.rstrip('/').split('/')[-1]; x=f'{A}/{pid}.xml'
    if not os.path.exists(x): continue
    C=locate.candidates(locate.lines(x)); npages+=1; ncand+=len(C); pages_flag+=bool(C)
    area+=sum((c['bbox'][2]-c['bbox'][0])*(c['bbox'][3]-c['bbox'][1]) for c in C)
    for f in sorted(glob.glob(pd+'m*.json')):
        r=json.load(open(f)); 
        if r.get('deferred'): continue
        loc=is_local(r); nq=len(r.get('rows') or [])
        hit=any(cover(r['bbox'],c['bbox'])>=0.3 or cover(c['bbox'],r['bbox'])>=0.5 for c in C)
        k='local' if loc else 'distant'
        st[k+'_n']+=1; st[k+'_q']+=nq; st[k+'_hit']+=hit; st[k+'_qhit']+=nq*hit
        if loc and not hit: misses.append((pid,r['report_type'],r.get('heading'),nq,r['bbox']))
print(dict(st)); print('pages',npages,'flagged',pages_flag,'cands',ncand,'mean flagged area/page',round(area/max(npages,1),3))
for m in misses: print('MISS',m)
