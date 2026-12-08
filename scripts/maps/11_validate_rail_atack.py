"""Score map-extracted steam-rail edges against Atack's railroad GIS (segments with InOpBy <= year).
Stations = GNIS points of the extracted place names. Ground-truth adjacency: two stations are adjacent if
the Atack network connects them without passing within snap distance of another station in the set.
Only stations inside the crop footprint are scored. Electric edges are reported but not scored (Atack
has no interurbans).
Usage: python scripts/maps/11_validate_rail_atack.py <edges.json> <atack_region.gpkg> <gazetteer.csv> <year> <lonmin,latmin,lonmax,latmax> <out_prefix>"""
import sys, json, numpy as np, pandas as pd, geopandas as gpd, networkx as nx
from shapely.geometry import Point, box
sys.path.insert(0, "scripts/maps"); from geo import Gazetteer
J = json.load(open(sys.argv[1])); A = gpd.read_file(sys.argv[2]); Gz = Gazetteer(sys.argv[3]); year = int(sys.argv[4])
bb = [float(v) for v in sys.argv[5].split(",")]; out = sys.argv[6]; import os; SNAP = float(os.environ.get("SNAP_M", 1200))  # metres
A = A[A.InOpBy <= year].to_crs(5070); fp = gpd.GeoSeries([box(*bb)], crs=4326).to_crs(5070).iloc[0]
A = A[A.intersects(fp.buffer(20000))]
steam = [e for e in J["edges"] if e["mode"] == "steam"]
names = sorted({e[k] for e in J["edges"] for k in ("a", "b")})
st = {}
for n in names:
    r = Gz.resolve(n, near=((bb[1] + bb[3]) / 2, (bb[0] + bb[2]) / 2), max_mi=40)
    if r: st[n] = gpd.GeoSeries([Point(r["lon"], r["lat"])], crs=4326).to_crs(5070).iloc[0]
# network graph from segment endpoints (rounded to 30 m)
G = nx.Graph(); key = lambda c: (round(c[0] / 30), round(c[1] / 30))
for geom in A.geometry:
    for part in getattr(geom, "geoms", [geom]):
        cs = list(part.coords)
        for u, v in zip(cs, cs[1:]): G.add_edge(key(u), key(v), w=float(np.hypot(u[0] - v[0], u[1] - v[1])))
nodes = np.array(list(G.nodes)) * 30.0; nl = list(G.nodes)
att = {}
for n, p in st.items():
    d = np.hypot(nodes[:, 0] - p.x, nodes[:, 1] - p.y); close = np.where(d < SNAP)[0]
    if len(close): att[n] = {nl[i] for i in close}
inside = {n for n, p in st.items() if fp.contains(p)}
owner = {}
for n, ns in att.items():
    for x in ns: owner.setdefault(x, set()).add(n)
truth = {}
for s in att:
    dist = {x: 0.0 for x in att[s]}; pq = [(0.0, x) for x in att[s]]
    import heapq; heapq.heapify(pq); seen = set()
    while pq:
        d, x = heapq.heappop(pq)
        if x in seen: continue
        seen.add(x)
        others = owner.get(x, set()) - {s}
        if others:
            for o in others: truth[frozenset((s, o))] = min(truth.get(frozenset((s, o)), 1e18), d)
            continue
        for y in G[x]:
            nd = d + G[x][y]["w"]
            if nd < dist.get(y, 1e18): dist[y] = nd; heapq.heappush(pq, (nd, y))
T_all = {k: v for k, v in truth.items() if k <= inside}
def crow(k):
    a, b = sorted(k); return st[a].distance(st[b])
T = {k: v for k, v in T_all.items() if v <= 1.3 * crow(k) + 1609.34}  # direct-ish links only
P_all = {frozenset((e["a"], e["b"])) for e in steam if e["a"] in inside and e["b"] in inside}
P = {k for k in P_all if k <= set(att)}  # both stations snap to the Atack network
tp = P & set(T); prec = len(tp) / len(P) if P else None; rec = len(tp) / len(T) if T else None
rows = [dict(a=sorted(k)[0], b=sorted(k)[1], extracted=k in P, atack_adjacent=k in T,
             atack_net_mi=round(T[k] / 1609.34, 1) if k in T else None) for k in sorted(P | set(T), key=lambda k: sorted(k))]
R = pd.DataFrame(rows); R.to_csv(out + "_pairs.csv", index=False)
summ = dict(year=year, stations_resolved=len(st), stations_inside=len(inside), stations_on_network=len(att),
            unresolved=[n for n in names if n not in st], off_network=sorted(set(st) - set(att)),
            extracted_in_crop=len(P_all), extracted_scored=len(P), atack_pairs_any_path=len(T_all), atack_pairs=len(T), true_pos=len(tp), precision=prec, recall=rec)
json.dump(summ, open(out + "_summary.json", "w"), indent=1); print(json.dumps(summ, indent=1)); print(R.to_string())
