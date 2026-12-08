"""Steam-railroad town-to-town edges from Atack's GIS for benchmark years, on a given town set.
Two towns are adjacent in year Y if the Atack network (segments with InOpBy <= Y) connects them without
passing within SNAP metres of another town in the set; distance = network miles. Towns farther than SNAP
from any line are 'off rail' in that year.
Usage: python scripts/maps/14_atack_edges.py <towns.csv (gnis_id,name,lat,lon)> <atack_region.gpkg> <out.csv> [years=1898,1903,1911]"""
import sys, heapq, numpy as np, pandas as pd, geopandas as gpd, networkx as nx
from shapely.geometry import Point
T = pd.read_csv(sys.argv[1]); A0 = gpd.read_file(sys.argv[2]).to_crs(5070); out = sys.argv[3]
years = [int(y) for y in (sys.argv[4] if len(sys.argv) > 4 else "1898,1903,1911").split(",")]; SNAP = 1200
P = gpd.GeoSeries(gpd.points_from_xy(T.lon, T.lat), crs=4326).to_crs(5070)
rows = []
for Y in years:
    A = A0[A0.InOpBy <= Y]; G = nx.Graph(); key = lambda c: (round(c[0] / 30), round(c[1] / 30))
    for geom in A.geometry:
        for part in getattr(geom, "geoms", [geom]):
            cs = list(part.coords)
            for u, v in zip(cs, cs[1:]): G.add_edge(key(u), key(v), w=float(np.hypot(u[0] - v[0], u[1] - v[1])))
    nl = list(G.nodes); nodes = np.array(nl) * 30.0
    att = {}
    for i, p in enumerate(P):
        d = np.hypot(nodes[:, 0] - p.x, nodes[:, 1] - p.y); close = np.where(d < SNAP)[0]
        if len(close): att[i] = {nl[j] for j in close}
    owner = {}
    for i, ns in att.items():
        for x in ns: owner.setdefault(x, set()).add(i)
    best = {}
    for s in att:
        dist = {x: 0.0 for x in att[s]}; pq = [(0.0, x) for x in att[s]]; heapq.heapify(pq); seen = set()
        while pq:
            d, x = heapq.heappop(pq)
            if x in seen: continue
            seen.add(x); others = owner.get(x, set()) - {s}
            if others:
                for o in others:
                    k = (min(s, o), max(s, o)); best[k] = min(best.get(k, 1e18), d)
                continue
            for y in G[x]:
                nd = d + G[x][y]["w"]
                if nd < dist.get(y, 1e18): dist[y] = nd; heapq.heappush(pq, (nd, y))
    for (a, b), d in best.items():
        crow = P.iloc[a].distance(P.iloc[b])
        rows.append(dict(year=Y, gnis_a=T.gnis_id[a], gnis_b=T.gnis_id[b], town_a=T.name[a], town_b=T.name[b],
                         mode="steam_railroad", distance_mi=round(d / 1609.34, 2), crow_mi=round(crow / 1609.34, 2),
                         direct=d <= 1.3 * crow + 1609.34))
    print(Y, len(att), "towns on rail;", sum(1 for k in best), "adjacent pairs")
pd.DataFrame(rows).to_csv(out, index=False)
