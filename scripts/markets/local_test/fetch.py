import json,glob,os,re,subprocess,time,sys
Q=os.path.expanduser('~/.newspaper-queue'); OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'work', 'mtloc', 'alto')
last=[0]
def curl(url,path=None):
    dt=time.time()-last[0]
    if dt<1.1: time.sleep(1.1-dt)
    last[0]=time.time()
    for k in range(4):
        r=subprocess.run(['curl','-sfL','--max-time','120',url],capture_output=True)
        if r.returncode==0: return r.stdout
        time.sleep(5*2**k)
    return None
idx={}
ip=OUT+'/_issues.json'
if os.path.exists(ip): idx=json.load(open(ip))
for t in sorted(glob.glob(Q+'/results/market_tables/MT_*')):
    tid=os.path.basename(t); P=json.load(open(f'{Q}/tasks/params/{tid}.json'))
    p0=P['pages'][0]; key=f"{p0['lccn']}/{p0['pub_date']}/ed-{p0.get('edition') or 1}"
    if key not in idx:
        b=curl(f'https://www.loc.gov/item/{key}/?fo=json')
        pages=[]
        for res in (json.loads(b) if b else {}).get('resources') or []:
            for pg in res.get('files') or []:
                svc=None
                for f in pg:
                    m=re.match(r"https://tile\.loc\.gov/image-services/iiif/([^/]+)/info\.json$",f.get('info') or '')
                    if m: svc=m.group(1);break
                pages.append(svc)
        idx[key]=pages; json.dump(idx,open(ip,'w'))
    for p in P['pages']:
        fp=f"{OUT}/{p['page_id']}.xml"
        if os.path.exists(fp): continue
        s=int(p['page_seq'])
        if s>len(idx[key]) or not idx[key][s-1]: print('nopage',p['page_id']); continue
        b=idx[key][s-1].split('service:')[1].replace(':','/')
        x=curl('https://tile.loc.gov/storage-services/service/'+b+'.xml')
        if x: open(fp,'wb').write(x)
        else: print('fail',p['page_id'])
print('done',len(glob.glob(OUT+'/*.xml')))
