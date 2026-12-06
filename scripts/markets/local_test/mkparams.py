import json,os
S='/tmp/claude-0/s/359286754046/scratchpad/mtloc'
idx=json.load(open(S+'/alto_rural/_issues.json'))
for r in json.load(open(S+'/rural_sample.json')):
    key=f"{r['lccn']}/{r['date']}/ed-{r['edition'] or 1}"
    if key not in idx or not idx[key]: continue
    iid=f"{r['lccn']}_{r['date']}"
    pages=[dict(page_id=f"{r['lccn']}_{r['date'].replace('-','')}_e{r['edition'] or 1}_s{s:02d}",iiif_base='https://tile.loc.gov/image-services/iiif/'+svc,
                lccn=r['lccn'],pub_date=r['date'],page_seq=s,paper=r['paper'],place=r['town'],state=r['state']) for s,svc in enumerate(idx[key],1) if svc]
    json.dump(dict(task_id=iid,pages=pages),open(f'{S}/params/{iid}.json','w'),indent=1)
print(len(os.listdir(S+'/params')))
