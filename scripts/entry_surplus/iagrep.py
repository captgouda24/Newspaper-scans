"""usage: iagrep.py OUTDIR id1 id2 ... -- regex1 regex2
Downloads hocr_searchtext + pageindex (cached), prints per item: title/date/volume and leaf hits per regex."""
import sys,os,json,gzip,re,urllib.request,time
UA="newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
def get(u):
    for i in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=120).read()
        except Exception as e: err=e; time.sleep(3)
    raise err
out=sys.argv[1]; a=sys.argv[2:]; k=a.index("--"); ids=a[:k]; pats=[re.compile(p,re.I) for p in a[k+1:]]
os.makedirs(out,exist_ok=True)
for iid in ids:
    md=None
    try:
        md=json.loads(get(f"https://archive.org/metadata/{iid}/metadata"))["result"]
        st=os.path.join(out,iid+"_hocr_searchtext.txt.gz"); pi=os.path.join(out,iid+"_hocr_pageindex.json.gz")
        for f,p in ((iid+"_hocr_searchtext.txt.gz",st),(iid+"_hocr_pageindex.json.gz",pi)):
            if not os.path.exists(p): b=get(f"https://archive.org/download/{iid}/{f}"); open(p,"wb").write(b)
        txt=gzip.open(st,"rt",errors="replace").read(); idx=json.load(gzip.open(pi,"rt"))
    except Exception as e:
        try:
            dx=os.path.join(out,iid+"_djvu.xml")
            if not os.path.exists(dx): b=get(f"https://archive.org/download/{iid}/{iid}_djvu.xml"); open(dx,"wb").write(b)
            raw=open(dx,encoding="utf-8",errors="replace").read()
            pages=raw.split("<OBJECT")[1:]
            parts=[];idx=[];pos=0
            for pg in pages:
                t=" ".join(re.findall(r"<WORD[^>]*>([^<]*)</WORD>",pg))+"\n"
                parts.append(t); idx.append((pos,pos+len(t))); pos+=len(t)
            txt="".join(parts)
            if md is None: raise
        except Exception as e2:
            print(iid,"ERR",e,e2); continue
    print(f"== {iid} | {md.get('title')} | {md.get('date')} | vol={md.get('volume')} | {str(md.get('description',''))[:150]} | leaves={len(idx)}")
    for p in pats:
        leaves=[]
        for li,(s,e,*_) in enumerate(idx):
            if p.search(txt[s:e]): leaves.append(li)
        if leaves: print("   ",p.pattern,"->",leaves[:60], "(n=%d)"%len(leaves))
    time.sleep(1)
