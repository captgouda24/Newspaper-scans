import sys,json,urllib.request,urllib.parse,time
UA="newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
def search(q,rows=500,fields="identifier,title,date,year,volume,contributor,imagecount"):
    p={"q":q,"fl[]":fields.split(","),"rows":rows,"output":"json","sort[]":"date asc"}
    u="https://archive.org/advancedsearch.php?"+urllib.parse.urlencode(p,doseq=True)
    r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=60)
    return json.load(r)["response"]["docs"]
if __name__=="__main__":
    for d in search(sys.argv[1], int(sys.argv[2]) if len(sys.argv)>2 else 200):
        print(d.get("identifier"),"|",str(d.get("date",""))[:10],"|",d.get("volume",""),"|",str(d.get("title"))[:110],"|",d.get("imagecount",""))
