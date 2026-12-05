"""Fetch all Chronicling America title records (loc.gov titles API) -> data/raw/ca_titles.csv"""
import requests, time, csv, sys
rows=[]
for sp in range(1,60):
    u=f"https://www.loc.gov/collections/chronicling-america/titles/?fo=json&c=150&sp={sp}"
    for k in range(5):
        try: d=requests.get(u,timeout=180).json(); break
        except Exception as e: print('retry',sp,e,file=sys.stderr); time.sleep(5)
    res=d["content"].get("results",[])
    if not res: break
    for r in res:
        g=lambda k: r.get(k) if not isinstance(r.get(k),dict) else r[k].get('label')
        lat,lon=(r.get('latlong') or [None,None])[:2]
        rows.append(dict(lccn=(r.get('number_lccn') or [''])[0], title=r.get('title'),
            state=g('location_state'), city=';'.join(r.get('location_city') or []), county=';'.join(r.get('location_county') or []),
            lat=lat, lon=lon, language=g('language'), first_issue=g('number_first_issue'), last_issue=g('number_last_issue'),
            issue_count=g('number_issue_count')))
    print(sp,len(rows),file=sys.stderr)
    if not d["content"]["pagination"].get("next"): break
w=csv.DictWriter(open('data/raw/ca_titles.csv','w',newline=''),fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
