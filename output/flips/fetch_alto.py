import json, re, os, sys
sys.path.insert(0,'/tmp/claude-0/s/436876487249/scratchpad/flips')
from fetch import fetch
D='/tmp/claude-0/s/436876487249/scratchpad/flips/'
S=json.load(open(D+'sample_pages.json'))
for s in S:
    m=re.match(r"ML_(\w+?)_(\d{4})(\d{2})(\d{2})e(\d+)",s['issue'])
    if any(not p['iiif'] for p in s['pages']):
        key=f"{m.group(1)}/{m.group(2)}-{m.group(3)}-{m.group(4)}/ed-{m.group(5)}"
        jf=D+f"alto/{s['issue']}_item.json"
        c=fetch(f"https://www.loc.gov/item/{key}/?fo=json", jf)
        print(s['issue'],'item',c,flush=True)
        if c==200:
            d=json.load(open(jf)); svcs=[]
            for res in d.get('resources') or []:
                for pg in res.get('files') or []:
                    sv=None
                    for f in pg:
                        mm=re.match(r"(https://tile\.loc\.gov/image-services/iiif/[^/]+)/info\.json$", f.get('info') or '')
                        if mm: sv=mm.group(1); break
                    svcs.append(sv)
            s['loc_n_pages']=len(svcs)
            for p in s['pages']:
                if not p['iiif'] and p['seq']<=len(svcs): p['iiif']=svcs[p['seq']-1]
    for p in s['pages']:
        if not p['iiif']: continue
        url="https://tile.loc.gov/storage-services/service/"+p['iiif'].split("service:")[1].replace(":","/")+".xml"
        c=fetch(url, D+f"alto/{s['issue']}_s{p['seq']:02d}.xml")
        if c!=200: print(s['issue'],p['seq'],c,flush=True)
    json.dump(S,open(D+'sample_pages.json','w'),indent=0)
    print('done',s['issue'],flush=True)
