import sys, importlib.util, requests, json
spec=importlib.util.spec_from_file_location('loc_rate','/home/user/Newspaper-scans/scripts/loc_rate.py'); loc_rate=importlib.util.module_from_spec(spec); spec.loader.exec_module(loc_rate)
u=sys.argv[1]; loc_rate.wait(u)
r=requests.get(u,timeout=120,headers={'User-Agent':'newspaper-scans-research'}); print(r.status_code, r.headers.get('content-type'),file=sys.stderr)
open(sys.argv[2],'w').write(r.text)
