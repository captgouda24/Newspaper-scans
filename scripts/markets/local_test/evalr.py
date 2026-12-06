import json,glob,os,sys,re
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import locate
S=os.path.dirname(os.path.abspath(__file__))
DIST=re.compile(r"chicago|kansas city|omaha|st\.? louis|new york|toledo|detroit|buffalo|liverpool|minneapolis|duluth|milwaukee|cincinnati|pittsburg|philadelphia|baltimore|boston|elgin|peoria|st\.? joseph|denver|east buffalo|cleveland",re.I)
def cover(a,b):
    ix=max(0,min(a[2],b[2])-max(a[0],b[0])); iy=max(0,min(a[3],b[3])-max(a[1],b[1]))
    ar=(a[2]-a[0])*(a[3]-a[1]); return ix*iy/ar if ar>0 else 0
tot=dict(issues=0,loc_reports=0,loc_rows=0,hit=0,hit_rows=0,flag_issues=0,issues_with_loc=0,issues_with_loc_flagged=0,cands=0,local_cands=0,pages=0,pages_missing=0)
for rf in sorted(glob.glob(S+'/ref/*.json')):
    iid=os.path.basename(rf)[:-5]; R=json.load(open(rf)); P=json.load(open(f'{S}/params/{iid}.json'))
    C={}
    miss=False
    for p in P['pages']:
        x=f"{S}/alto_rural/{p['page_id']}.xml"
        if not os.path.exists(x): miss=True; tot['pages_missing']+=1; continue
        tot['pages']+=1
        cs=locate.candidates(locate.lines(x))
        for c in cs: c['distant']=bool(DIST.search((c['heading'] or '')+' '+c['text'][:200]))
        import screen; cs=[c for c in cs if screen.market_like(c)]
        C[p['page_seq']]=cs
    tot['issues']+=1
    nloc=sum(1 for c in sum(C.values(),[]) if not c['distant']); tot['cands']+=sum(map(len,C.values())); tot['local_cands']+=nloc
    tot['flag_issues']+= nloc>0
    locs=[r for r in R['reports'] if not r.get('distant')]
    tot['issues_with_loc']+= bool(locs); 
    found_any=False
    for r in locs:
        n=len(r.get('rows') or []); tot['loc_reports']+=1; tot['loc_rows']+=n
        h=any(cover(r['bbox'],c['bbox'])>=0.2 or cover(c['bbox'],r['bbox'])>=0.4 for c in C.get(r['page_seq'],[]))
        tot['hit']+=h; tot['hit_rows']+=n*h; found_any|=h
        print(('HIT ' if h else 'MISS'),iid,r['page_seq'],r.get('heading'),n,r['bbox'],'(alto missing)' if miss else '')
    tot['issues_with_loc_flagged']+=found_any
    print('   ',iid,'local cands',nloc,[ (s,c['heading'],[round(v,2) for v in c['bbox']]) for s,cs in C.items() for c in cs if not c['distant']][:6])
print(tot)
