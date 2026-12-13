import sys,re,gzip,json,os
d="../dl/ia/"
def pages(iid):
    st=d+iid+"_hocr_searchtext.txt.gz"
    if os.path.exists(st):
        t=gzip.open(st,"rt").read();idx=json.load(gzip.open(d+iid+"_hocr_pageindex.json.gz","rt"));return [t[a:b] for a,b,*_ in idx]
    raw=open(d+iid+"_djvu.xml",errors="replace").read();return [" ".join(re.findall(r"<WORD[^>]*>([^<]*)</WORD>",p)) for p in raw.split("<OBJECT")[1:]]
iid=sys.argv[1]; pat=re.compile(sys.argv[2],re.I); need=re.compile(sys.argv[3] if len(sys.argv)>3 else ".",re.I)
P=pages(iid); hits=[i for i,p in enumerate(P) if pat.search(p) and need.search(p)]
runs=[];
for h in hits:
    if runs and h-runs[-1][1]<=3: runs[-1][1]=h
    else: runs.append([h,h])
for a,b in runs:
    def pn(i):
        m=re.match(r"\D{0,40}?(\d{1,3})\b",re.sub(r"\s+"," ",P[i])); return m.group(1) if m else "?"
    print(f"{iid}\tleaves {a}-{b}\t(n={b-a+1})\tprinted~{pn(a)}-{pn(b)}\t{re.sub(r'\\s+',' ',P[a])[:90]}")
