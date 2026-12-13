import csv,os,sys,time,urllib.request
UA="newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
out=sys.argv[1]; os.makedirs(out,exist_ok=True)
def get(u):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=180).read()
        except urllib.error.HTTPError as e:
            if e.code==404: return None
            time.sleep(5*(i+1))
        except Exception: time.sleep(5*(i+1))
    return None
log=open(os.path.join(out,"_log.tsv"),"a")
for f in sys.argv[2:]:
    for r in csv.DictReader(open(f)):
        if r["date"][:4]>"1922": continue
        iid=r["identifier"]
        for suf in ("_hocr_searchtext.txt.gz","_hocr_pageindex.json.gz"):
            p=os.path.join(out,iid+suf)
            if os.path.exists(p): continue
            b=get(f"https://archive.org/download/{iid}/{iid}{suf}")
            if b is None:
                log.write(f"{iid}\t{suf}\tMISSING\n"); log.flush()
                if suf.startswith("_hocr_search"):
                    b=get(f"https://archive.org/download/{iid}/{iid}_djvu.txt")
                    if b: open(os.path.join(out,iid+"_djvu.txt"),"wb").write(b)
                break
            open(p,"wb").write(b)
        time.sleep(0.5)
print("done")
