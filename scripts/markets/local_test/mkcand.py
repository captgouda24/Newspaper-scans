import json,glob,os,sys
S=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,S)
import locate,screen
n_iss=0
for pf in sorted(glob.glob(S+'/params/*.json')):
    P=json.load(open(pf)); iid=P['task_id']; regs=[]
    for p in P['pages']:
        x=f"{S}/alto_rural/{p['page_id']}.xml"
        if not os.path.exists(x): continue
        cs=[c for c in locate.candidates(locate.lines(x)) if screen.market_like(c)]
        boxes=[[max(0,c['bbox'][0]-0.01),max(0,c['bbox'][1]-0.04),min(1,c['bbox'][2]+0.01),min(1,c['bbox'][3]+0.04)] for c in cs]
        # merge overlapping boxes
        merged=[]
        for b in sorted(boxes,key=lambda b:(b[0],b[1])):
            for m in merged:
                if b[0]<m[2] and m[0]<b[2] and b[1]<m[3]+0.02 and m[1]<b[3]+0.02:
                    m[:]=[min(m[0],b[0]),min(m[1],b[1]),max(m[2],b[2]),max(m[3],b[3])]; break
            else: merged.append(list(b))
        for b in merged: regs.append(dict(page_id=p['page_id'],page_seq=p['page_seq'],box=[round(v,3) for v in b]))
    json.dump(dict(issue=iid,regions=regs),open(f'{S}/candT/{iid}.json','w'),indent=1)
    n_iss+=bool(regs); print(iid,len(regs))
print('flagged',n_iss)
