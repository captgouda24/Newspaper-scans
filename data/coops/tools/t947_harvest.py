# Harvest NARA T947 extracted OCR text per reel (file unit) into <dir>/<naId>.jsonl.gz.
# Usage: python3 -I t947_harvest.py <dir>  (needs <dir>/fileunits.json: the NARA proxy search
# ?ancestorNaId=688989625&levelOfDescription=fileUnit&limit=100). About 2 s between requests.
import sys
import json,urllib.request,time,os,gzip,subprocess
D=sys.argv[1]
UA="newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
fu=json.load(open(D+"/fileunits.json"))["body"]["hits"]["hits"]
PRI=[21,22,23,28,8,9,10,11,25,26,30,31,32,37,38,13,14,20,27]
def reel(x):
    for p_ in x["_source"]["record"].get("physicalOccurrences",[]):
        for m in p_.get("mediaOccurrences",[]): return int(m.get("containerId","Reel 99").split()[-1])
    return 99
fu.sort(key=lambda x: PRI.index(reel(x)) if reel(x) in PRI else 100+reel(x))
for x in fu:
    r=x["_source"]["record"]; na=r["naId"]; n=len(r.get("digitalObjects",[]))
    out=f"{D}/{na}.jsonl.gz"
    if os.path.exists(out): continue
    objs=[]; p=1
    while True:
        u=f"https://catalog.archives.gov/proxy/extractedText/{na}?page={p}&limit=100"
        for tr in range(4):
            try:
                txt=subprocess.run(["curl","-sS","-A",UA,"-H","Accept: application/json",u],capture_output=True,text=True,timeout=120).stdout
                d=json.loads(txt); break
            except Exception as e:
                time.sleep(20)
        else:
            print("FAIL",na,p,flush=True); break
        objs+=d["digitalObjects"]
        if len(d["digitalObjects"])<100 or len(objs)>=d["total"]: break
        p+=1; time.sleep(2)
    with gzip.open(out+".tmp","wt") as f:
        for o in objs: f.write(json.dumps(o)+"\n")
    os.rename(out+".tmp",out)
    print(na, r["title"], len(objs), "/", n, flush=True); time.sleep(2)
print("DONE")
