"""Score arm outputs against the reference: local price rows matched by commodity + price text."""
import json,glob,os,re,sys,collections
S=os.path.dirname(os.path.abspath(__file__)); ARM=sys.argv[1] if len(sys.argv)>1 else 'outT'
def nc(s): return re.sub(r'[^a-z]','',(s or '').lower())[:8]
def npz(s): return re.sub(r'\s+','',(s or '').lower().replace('½','1/2').replace('¼','1/4').replace('¾','3/4')).replace('cents','c').replace('cts','c').rstrip('.,;')
def rows(R):
    out=[]
    for r in R.get('reports',[]):
        if r.get('distant'): continue
        for x in r.get('rows') or []: out.append((''.join(sorted(re.findall(r'[a-z]+',((x.get('commodity_text') or '')+' '+(x.get('grade_text') or '')).lower()))), npz(x.get('price_text'))))
    return out
T=collections.Counter()
for rf in sorted(glob.glob(S+'/ref/*.json')):
    iid=os.path.basename(rf)[:-5]; R=rows(json.load(open(rf)))
    of=f'{S}/{ARM}/{iid}.json'
    if not os.path.exists(of):
        if os.path.exists(f'{S}/candT/{iid}.json') and json.load(open(f'{S}/candT/{iid}.json'))['regions']: continue  # pending
        A=[]; skipped=True
    else: A=rows(json.load(open(of))); skipped=False
    T['issues']+=1; T['ref_rows']+=len(R); T['arm_rows']+=len(A)
    ra=collections.Counter(A); rr=collections.Counter(R)
    exact=sum((ra&rr).values())
    # commodity-only match (price differs)
    ca=collections.Counter(k for k,_ in A); cr=collections.Counter(k for k,_ in R)
    comm=sum((ca&cr).values())
    T['exact']+=exact; T['comm']+=comm
    if len(R) or len(A): print(f"{iid:24s} ref {len(R):3d} arm {len(A):3d} exact {exact:3d} commodity-match {comm:3d}{' (skipped by screen)' if skipped else ''}")
    for k,p in R:
        if (k,p) not in ra and k in ca:
            print('     price differs:',k,'ref',p,'arm',[q for kk,q in A if kk==k][:3])
print(dict(T))
