import sys,json,urllib.request,urllib.parse,csv
UA="newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
q=sys.argv[1]; out=sys.argv[2]
rows=[];cursor=None
while True:
    p={"q":q,"fields":"identifier,title,date,volume,issue,imagecount,item_size","count":1000}
    if cursor: p["cursor"]=cursor
    d=json.load(urllib.request.urlopen(urllib.request.Request("https://archive.org/services/search/v1/scrape?"+urllib.parse.urlencode(p),headers={"User-Agent":UA}),timeout=120))
    rows+=d["items"]; cursor=d.get("cursor")
    if not cursor: break
rows.sort(key=lambda r:(str(r.get("date")),r["identifier"]))
w=csv.writer(open(out,"w",newline=""));w.writerow(["identifier","title","date","volume","issue","imagecount","item_size"])
for r in rows: w.writerow([r.get(k,"") for k in ["identifier","title","date","volume","issue","imagecount","item_size"]])
print(len(rows))
