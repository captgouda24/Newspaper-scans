import sys,os,time,json,hashlib,urllib.request
UA="newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
out=sys.argv[2]
def get(u):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=600).read()
        except Exception as e: err=e; time.sleep(10*(i+1))
    raise err
for line in open(sys.argv[1]):
    folder,iid=line.split()
    os.makedirs(os.path.join(out,folder),exist_ok=True)
    md=json.loads(get(f"https://archive.org/metadata/{iid}"))
    pdfs=[f["name"] for f in md["files"] if f["name"].endswith(".pdf") and "encrypted" not in f["name"] and "_text" not in f["name"]]
    if not pdfs: print(iid,"NO PDF",flush=True); continue
    p=os.path.join(out,folder,iid+".pdf")
    if not os.path.exists(p):
        b=get(f"https://archive.org/download/{iid}/{pdfs[0]}"); open(p,"wb").write(b)
    b=open(p,"rb").read()
    print(folder,iid,len(b),hashlib.sha256(b).hexdigest(),md["metadata"].get("copyright_statement",""),flush=True)
    time.sleep(2)
