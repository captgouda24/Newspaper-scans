import json,re,sys
sys.path.insert(0,'/tmp/claude-0/s/436876487249/scratchpad/flips')
from fetch import fetch
D='/tmp/claude-0/s/436876487249/scratchpad/flips/'
iss=sys.argv[1]
S=json.load(open(D+'sample_pages.json')); s=[x for x in S if x['issue']==iss][0]
m=re.match(r"ML_(\w+?)_(\d{4})(\d{2})(\d{2})e(\d+)",iss)
key=f"{m.group(1)}/{m.group(2)}-{m.group(3)}-{m.group(4)}/ed-{m.group(5)}"
jf=D+f"alto/{iss}_item.json"
c=fetch(f"https://www.loc.gov/item/{key}/?fo=json", jf); print('item',c)
d=json.load(open(jf)); svcs=[]
for res in d.get('resources') or []:
    for pg in res.get('files') or []:
        sv=None
        for f in pg:
            mm=re.match(r"(https://tile\.loc\.gov/image-services/iiif/[^/]+)/info\.json$", f.get('info') or '')
            if mm: sv=mm.group(1); break
        svcs.append(sv)
print(len(svcs))
for p in s['pages']:
    if p['seq']<=len(svcs): p['iiif']=svcs[p['seq']-1]
s['loc_n_pages']=len(svcs)
import os
RF=D+'resolved.json'; RS=json.load(open(RF)) if os.path.exists(RF) else {}
RS[iss]={p['seq']:p['iiif'] for p in s['pages']}; json.dump(RS,open(RF,'w'))
if len(sys.argv)>2:
    for p in s['pages']:
        url="https://tile.loc.gov/storage-services/service/"+p['iiif'].split("service:")[1].replace(":","/")+".xml"
        print(p['seq'],fetch(url, D+f"alto/{iss}_s{p['seq']:02d}.xml"))
