import json,os,re,subprocess,time
SCRATCH=os.environ.get('SCRATCH_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'work', 'scratch'))  # inputs of this one-off test (not committed)
S=os.path.join(SCRATCH, 'mtloc'); OUT=S+'/alto_rural'; os.makedirs(OUT,exist_ok=True)
last=[0]
def curl(url):
    dt=time.time()-last[0]
    if dt<1.1: time.sleep(1.1-dt)
    last[0]=time.time()
    for k in range(4):
        r=subprocess.run(['curl','-sfL','--max-time','120',url],capture_output=True)
        if r.returncode==0: return r.stdout
        time.sleep(5*2**k)
idx={}; ip=OUT+'/_issues.json'
if os.path.exists(ip): idx=json.load(open(ip))
for r in json.load(open(S+'/rural_sample.json')):
    key=f"{r['lccn']}/{r['date']}/ed-{r['edition'] or 1}"
    if not idx.get(key):
        b=curl(f'https://www.loc.gov/item/{key}/?fo=json'); pages=[]
        for res in (json.loads(b) if b else {}).get('resources') or []:
            for pg in res.get('files') or []:
                svc=None
                for f in pg:
                    m=re.match(r"https://tile\.loc\.gov/image-services/iiif/([^/]+)/info\.json$",f.get('info') or '')
                    if m: svc=m.group(1);break
                pages.append(svc)
        idx[key]=pages; json.dump(idx,open(ip,'w'))
    for s,svc in enumerate(idx[key],1):
        pid=f"{r['lccn']}_{r['date'].replace('-','')}_e{r['edition'] or 1}_s{s:02d}"
        fp=f"{OUT}/{pid}.xml"
        if os.path.exists(fp) or not svc: continue
        x=curl('https://tile.loc.gov/storage-services/service/'+svc.split('service:')[1].replace(':','/')+'.xml')
        if x: open(fp,'wb').write(x)
        else: print('fail',pid)
print('done')
