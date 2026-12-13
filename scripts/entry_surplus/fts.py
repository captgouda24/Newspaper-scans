import sys,json,urllib.request,urllib.parse
UA="newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
q=sys.argv[1]; n=int(sys.argv[2]) if len(sys.argv)>2 else 50
u="https://archive.org/services/search/beta/page_production/?"+urllib.parse.urlencode({"user_query":q,"hits_per_page":n,"page":1,"service_backend":"fts"})
d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=90))
r=d['response']['body']['hits'];print("total",r['total'])
for h in r['hits']:
  f=h['fields'];hl=h.get('highlight',{}) or {}
  print(f.get('identifier'),'|',f.get('year'),'|',str(f.get('title'))[:90],'|',str(hl.get('text',''))[:200].replace('\n',' '))
