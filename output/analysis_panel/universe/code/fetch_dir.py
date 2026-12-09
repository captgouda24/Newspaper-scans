"""Fetch LoC US Newspaper Directory records per state (paced via scripts/loc_rate.py) -> raw/<state>_pNN.json.gz"""
import sys, importlib.util, requests, json, gzip, os, time
spec=importlib.util.spec_from_file_location('loc_rate','/home/user/Newspaper-scans/scripts/loc_rate.py'); loc_rate=importlib.util.module_from_spec(spec); spec.loader.exec_module(loc_rate)
S=requests.Session(); S.headers['User-Agent']='newspaper-scans-research (directory survey)'
for st in sys.argv[1:]:
  for win in ['1600/1879','1880/1899','1900/1922']:
    sp=1
    while True:
        fn=f'raw/{st.replace(" ","_")}_{win[:4]}_p{sp:03d}.json.gz'
        if os.path.exists(fn):
            d=json.load(gzip.open(fn))
        else:
            u=f'https://www.loc.gov/collections/directory-of-us-newspapers-in-american-libraries/?fo=json&c=100&sp={sp}&fa=location_state:{st}&dates={win}&at=results,pagination'
            for k in range(15):
                loc_rate.wait(u)
                try:
                    r=S.get(u,timeout=180)
                    if r.status_code==429 or 'Just a moment' in r.text[:500]:
                        print('429/challenge',st,sp,r.status_code,file=sys.stderr,flush=True); loc_rate.backoff(u); continue
                    r.raise_for_status(); d=r.json(); break
                except Exception as e:
                    print('retry',st,sp,e,file=sys.stderr,flush=True); time.sleep(10+10*k)
            else:
                sys.exit(f'failed {st} {sp}')
            json.dump(d,gzip.open(fn,'wt'))
        print(st,win,sp,d['pagination']['of'] if 'of' in d['pagination'] else '',d['pagination'].get('total'),file=sys.stderr,flush=True)
        if not d['pagination'].get('next'): break
        sp+=1
