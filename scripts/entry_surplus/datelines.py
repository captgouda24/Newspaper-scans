"""Count 'Town, St.—' dateline news items per issue and state in downloaded journal OCR; flag entry/exit keywords."""
import gzip,glob,os,re,sys,csv,collections,json
d=sys.argv[1]; out=sys.argv[2]
ST={"Ia":"IA","Ia.":"IA","Iowa":"IA","Kan":"KS","Kans":"KS","Neb":"NE","Nebr":"NE","Mo":"MO","Ill":"IL","O":"OH","Ohio":"OH","Mich":"MI","Minn":"MN","N. D":"ND","N.D":"ND","S. D":"SD","S.D":"SD","Ind":"IN","Wis":"WI","Okla":"OK"}
pat=re.compile(r"([A-Z][a-z]+(?: [A-Z][a-z]+){0,2}), (Ia|Iowa|Kans?|Nebr?|Mo|Ill|O|Ohio|Mich|Minn|N\. ?D|S\. ?D|Ind|Wis|Okla)\.?\s?[—–-]{1,2}\s?([^\n]{0,400}?)(?=(?:[A-Z][a-z]+(?: [A-Z][a-z]+){0,2}, [A-Z][a-z.]{1,5}\s?[—–-])|$)")
kw={"build":r"\b(is building|will build|building a|new (eltr|elevator)|erect|being built|completed)", "buy":r"\b(bot|bought|purchased|has sold|sold (his|their|its)|succeeded|taken over)","exit":r"\b(burned|fire|out of the (grain )?business|closed|discontinued|failed|bankrupt)","coop":r"farmers"}
rows=[]
for f in sorted(glob.glob(os.path.join(d,"*_hocr_searchtext.txt.gz"))+glob.glob(os.path.join(d,"*_djvu.txt"))):
    iid=os.path.basename(f).split("_hocr")[0].replace("_djvu.txt","")
    t=(gzip.open(f,"rt",errors="replace") if f.endswith(".gz") else open(f,errors="replace")).read().replace("\n"," ")
    c=collections.Counter(); k=collections.Counter()
    for m in pat.finditer(t):
        s=m.group(2).replace(" ","").replace(".","")
        s={"Ia":"IA","Iowa":"IA","Kan":"KS","Kans":"KS","Neb":"NE","Nebr":"NE","Mo":"MO","Ill":"IL","O":"OH","Ohio":"OH","Mich":"MI","Minn":"MN","ND":"ND","SD":"SD","Ind":"IN","Wis":"WI","Okla":"OK"}.get(s,s)
        c[s]+=1
        for n,p in kw.items():
            if re.search(p,m.group(3),re.I): k[(s,n)]+=1
    pub="GDJ" if iid.startswith("grain-feed") else "AEGT"
    m_=re.search(r"_(\d{4}-\d{2}-\d{2})",iid); date=m_.group(1) if m_ else ""
    for s,n in c.items(): rows.append([pub,iid,date,s,n,k[(s,"build")],k[(s,"buy")],k[(s,"exit")],k[(s,"coop")]])
w=csv.writer(open(out,"w",newline=""));w.writerow(["pub","ia_id","date","state","dateline_items","kw_build","kw_buy_sell","kw_exit","kw_farmers"]);w.writerows(rows)
