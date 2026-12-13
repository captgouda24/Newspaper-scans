import sys,os,gzip,json,re
out,iid=sys.argv[1],sys.argv[2]; leaves=[int(x) for x in sys.argv[3:]]
n=int(os.environ.get("N","1500"))
st=os.path.join(out,iid+"_hocr_searchtext.txt.gz")
if os.path.exists(st):
    txt=gzip.open(st,"rt",errors="replace").read(); idx=json.load(gzip.open(os.path.join(out,iid+"_hocr_pageindex.json.gz"),"rt"))
    pages=[txt[a:b] for a,b,*_ in idx]
else:
    raw=open(os.path.join(out,iid+"_djvu.xml"),encoding="utf-8",errors="replace").read()
    pages=[" ".join(re.findall(r"<WORD[^>]*>([^<]*)</WORD>",p)) for p in raw.split("<OBJECT")[1:]]
for l in leaves: print(f"--- leaf {l}:", re.sub(r"\s+"," ",pages[l])[:n])
