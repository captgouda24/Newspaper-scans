import json,os
SCRATCH=os.environ.get('SCRATCH_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'work', 'scratch'))  # inputs of this one-off test (not committed)
S=os.path.join(SCRATCH, 'mtloc')
idx=json.load(open(S+'/alto_rural/_issues.json'))
for r in json.load(open(S+'/rural_sample.json')):
    key=f"{r['lccn']}/{r['date']}/ed-{r['edition'] or 1}"
    if key not in idx or not idx[key]: continue
    iid=f"{r['lccn']}_{r['date']}"
    pages=[dict(page_id=f"{r['lccn']}_{r['date'].replace('-','')}_e{r['edition'] or 1}_s{s:02d}",iiif_base='https://tile.loc.gov/image-services/iiif/'+svc,
                lccn=r['lccn'],pub_date=r['date'],page_seq=s,paper=r['paper'],place=r['town'],state=r['state']) for s,svc in enumerate(idx[key],1) if svc]
    json.dump(dict(task_id=iid,pages=pages),open(f'{S}/params/{iid}.json','w'),indent=1)
print(len(os.listdir(S+'/params')))
