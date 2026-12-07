import json,csv,gzip,collections,shapefile
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.strtree import STRtree
import os
REPO=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
R=os.environ.get('RAILCHECK_DIR', os.path.join(REPO, 'work', 'railcheck'))   # rail shapefile and GNIS inputs (not committed)
STATES={'Kansas':'KS','Nebraska':'NE','Ohio':'OH','Michigan':'MI','Iowa':'IA'}
B=[1868,1872,1877,1881,1889,1893,1898,1903,1911]
tr=Transformer.from_crs('EPSG:4326',open(R+'/shp/RR1826-1911Modified103123.prj').read(),always_xy=True)
gn={}
for r in csv.DictReader(gzip.open(R+'/gnis.csv.gz','rt')):
    if r['state'] in STATES.values(): gn.setdefault((r['state'],r['name'].lower()),(float(r['lat']),float(r['lon'])))
rd=shapefile.Reader(R+'/shp/RR1826-1911Modified103123'); G=[];Y=[];N=[]
for sr in rd.iterShapeRecords():
    rec=sr.record.as_dict()
    if sr.shape.points and rec['InOpBy']: G.append(shape(sr.shape.__geo_interface__)); Y.append(rec['InOpBy']); N.append((rec['RRname'] or '').strip().lower())
tree=STRtree(G)
t=json.load(open(REPO+'/data/ads/issue_index/ca_titles.json')); yr=collections.defaultdict(set)
for r in csv.DictReader(open(REPO+'/data/raw/ca_title_year_issues_1850_1922.csv')):
    if int(r['n_issues'])>=26 and 1870<=int(r['year'])<=1922: yr[r['lccn']].add(int(r['year']))
tow=collections.defaultdict(set)
for l,v in t.items():
    if v['state'] in STATES: tow[(v['state'],v['city'].split(';')[0].strip())]|=yr.get(l,set())
rows=[]
for (st,c),ys in tow.items():
    ll=gn.get((STATES[st],c))
    if not ys or not ll: continue
    p=Point(*tr.transform(ll[1],ll[0]))
    idx=[i for i in tree.query(p.buffer(24140)) if G[i].distance(p)<=24140]  # 15 miles
    miles=collections.Counter()
    for i in idx: miles[Y[i]]+=G[i].length/1609.34
    near=[i for i in idx if G[i].distance(p)<=3219]
    first={}  # first year each railroad name reaches 2 miles
    for i in near:
        if N[i]: first[N[i]]=min(first.get(N[i],9999),Y[i])
    arr=sorted(first.values())
    second=arr[1] if len(arr)>1 else None
    # benchmark intervals inside the paper's run (paper years on both sides), 1872-1911
    ev=0;big=0
    for a,b in zip(B,B[1:]):
        if any(y<=a for y in ys) and any(y>=b for y in ys):
            add=miles.get(b,0); ev+=1; big+= add>=25
    sec=second is not None and second>min(arr) and any(y<second-4 for y in ys) and any(y>=second for y in ys) and second>=1872
    rows.append((st,c,len(ys),ev,big,sec,second))
for st in STATES:
    r=[x for x in rows if x[0]==st]
    print(f"{st}: {len(r)} paper towns with 1870-1922 runs | town-intervals observed on both sides: {sum(x[3] for x in r)}, "
          f"with 25+ new rail miles within 15 mi: {sum(x[4] for x in r)} (in {sum(1 for x in r if x[4])} towns) | "
          f"second railroad arrives during the run: {sum(1 for x in r if x[5])} towns")
