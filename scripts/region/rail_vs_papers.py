"""For each small-town paper town (CA titles with >=26 issues in a year, 1870-1922), the year rail first came within
2 miles (Atack 1826-1911 InOpBy) and whether the paper's digitized run covers years before and after."""
import json,csv,gzip,collections,sys,shapefile
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.strtree import STRtree
import os
REPO=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
R=os.environ.get('RAILCHECK_DIR', os.path.join(REPO, 'work', 'railcheck'))   # rail shapefile and GNIS inputs (not committed)
STATES={'Kansas':'KS','Nebraska':'NE','Ohio':'OH','Michigan':'MI','Iowa':'IA'}
BIG={'Kansas':('topeka','kansas city','wichita','leavenworth'),'Nebraska':('omaha','lincoln'),
     'Ohio':('cleveland','cincinnati','columbus','toledo','dayton'),'Michigan':('detroit','grand rapids'),
     'Iowa':('des moines','davenport','dubuque','sioux city','council bluffs')}
tr=Transformer.from_crs('EPSG:4326',open(R+'/shp/RR1826-1911Modified103123.prj').read(),always_xy=True)
gn={}
for r in csv.DictReader(gzip.open(R+'/gnis.csv.gz','rt')):
    if r['state'] in STATES.values(): gn.setdefault((r['state'],r['name'].lower()),(float(r['lat']),float(r['lon'])))
rd=shapefile.Reader(R+'/shp/RR1826-1911Modified103123')
geoms=[];years=[]
for sr in rd.iterShapeRecords():
    rec=sr.record.as_dict()
    if rec['STATENAM'] not in STATES and rec['STATENAM'] not in ('Missouri','Colorado','Indiana','Illinois','Pennsylvania','Wisconsin','Minnesota','South Dakota','Wyoming','Oklahoma','West Virginia','Kentucky'): continue
    if not sr.shape.points: continue
    geoms.append(shape(sr.shape.__geo_interface__)); years.append(rec['InOpBy'])
tree=STRtree(geoms)
t=json.load(open(REPO+'/data/ads/issue_index/ca_titles.json'))
yr=collections.defaultdict(dict)
for r in csv.DictReader(open(REPO+'/data/raw/ca_title_year_issues_1850_1922.csv')):
    if 1850<=int(r['year'])<=1922 and int(r['n_issues'])>=26: yr[r['lccn']][int(r['year'])]=int(r['n_pages'])
towns=collections.defaultdict(lambda:{'years':set(),'pages':0,'titles':set()})
for l,v in t.items():
    if v['state'] not in STATES: continue
    c=v['city'].split(';')[0].strip()
    if c.startswith(BIG[v['state']]) or not yr.get(l): continue
    k=(v['state'],c); towns[k]['years']|=set(yr[l]); towns[k]['pages']+=sum(yr[l].values()); towns[k]['titles'].add(l)
out=[]
for (st,c),d in sorted(towns.items()):
    ll=gn.get((STATES[st],c)) or gn.get((STATES[st],c.replace('saint ','st. ')))
    if not ll: out.append(dict(state=st,town=c,rail=None,note='not geocoded',**{'first':min(d['years']),'last':max(d['years']),'n_years':len(d['years']),'pages':d['pages']})); continue
    x,y=tr.transform(ll[1],ll[0]); p=Point(x,y)
    near=[years[i] for i in tree.query(p.buffer(3219))]  # 2 miles
    near=[yv for i,yv in zip(tree.query(p.buffer(3219)),near) if geoms[i].distance(p)<=3219 and yv]
    rail=min(near) if near else None
    ys=d['years']
    pre=len([y for y in ys if rail and y<rail]) if rail else len(ys)
    post=len([y for y in ys if rail and y>=rail])
    out.append(dict(state=st,town=c,rail=rail,first=min(ys),last=max(ys),n_years=len(ys),pages=d['pages'],
                    pre_years=pre,post_years=post,note=''))
w=csv.DictWriter(open(R+'/paper_towns_rail.csv','w',newline=''),list(out[0].keys())+[k for k in ('pre_years','post_years') if k not in out[0]],extrasaction='ignore')
w.writeheader(); w.writerows(out)
for st in STATES:
    o=[r for r in out if r['state']==st]
    g=[r for r in o if r['note']!='not geocoded']
    both=[r for r in g if r['rail'] and r.get('pre_years',0)>=2 and r.get('post_years',0)>=2]
    norail=[r for r in g if not r['rail']]
    print(f"{st}: {len(o)} paper towns ({len(o)-len(g)} not geocoded); rail by 1911 within 2 mi: {len(g)-len(norail)}; "
          f"never by 1911: {len(norail)}; >=2 paper years both before AND after rail: {len(both)}")
    for r in sorted(both,key=lambda r:r['rail']): print(f"    {r['town']}: rail {r['rail']}, paper {r['first']}-{r['last']} ({r['pre_years']} yrs before, {r['post_years']} after), {r['pages']:,} pages")
