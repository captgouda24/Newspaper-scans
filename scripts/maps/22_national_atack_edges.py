"""National steam-rail node-link network from Atack's GIS for benchmark years (compute only).
Nodes: GNIS populated places within SNAP m of an Atack line in operation by year Y. Edges: station pairs
connected along the network without passing another station; length = network miles (Atack geometry).
Usage: python scripts/maps/22_national_atack_edges.py <atack zip> <gazetteer.csv.gz> <out_dir> [years=1898,1903,1911]
Writes <out_dir>/rail_atack_<Y> (1920 = Atack 1911 + DH 1920 additions)_edges.csv.gz and rail_<atack|atackdh>_<Y>_nodes.csv.gz"""
import sys, os, zipfile, tempfile, heapq, numpy as np, pandas as pd, geopandas as gpd
from scipy.spatial import cKDTree
zp, gz, out = sys.argv[1:4]; years = [int(y) for y in (sys.argv[4] if len(sys.argv) > 4 else "1898,1903,1911").split(",")]
SNAP = 1200.0; os.makedirs(out, exist_ok=True)
tmp = tempfile.mkdtemp(); zipfile.ZipFile(zp).extractall(tmp)
A0 = gpd.read_file(f"{tmp}/RR1826-1911Modified103123.shp").to_crs(5070)
T = pd.read_csv(gz); P = gpd.GeoSeries(gpd.points_from_xy(T.lon, T.lat), crs=4326).to_crs(5070)
TX, TY = P.x.values, P.y.values
for Y in years:
    if Y == 1920:
        # 1920: Atack lines in operation by 1911 plus the Donaldson-Hornbeck 1920 pieces that lie > 1.5 km from
        # any 1911 line (scripts/maps/23_dh1920_additions.py); their loose ends are joined to the nearest
        # existing vertex within 2 km below.
        NEW = gpd.read_file("data/national/dh1920_new_vs_1911.gpkg").to_crs(5070)
        A = pd.concat([A0[A0.InOpBy <= 1911][["geometry"]], NEW[["geometry"]]], ignore_index=True)
    else:
        A = A0[A0.InOpBy <= Y]
    # vertices -> integer node keys (30 m grid); adjacency lists
    key = {}; adj = []
    def k(c):
        kk = (int(round(c[0] / 30)), int(round(c[1] / 30)))
        if kk not in key: key[kk] = len(key); adj.append([])
        return key[kk]
    for geom in A.geometry:
        for part in getattr(geom, "geoms", [geom]):
            cs = np.asarray(part.coords)
            for (x1, y1), (x2, y2) in zip(cs[:-1], cs[1:]):
                u, v = k((x1, y1)), k((x2, y2))
                if u == v: continue
                w = float(np.hypot(x2 - x1, y2 - y1)); adj[u].append((v, w)); adj[v].append((u, w))
    NX = np.array(list(key.keys()), float) * 30.0; tree = cKDTree(NX)
    if Y == 1920:   # join dangling line ends to the nearest non-adjacent vertex within 2 km
        ends = [u for u in range(len(adj)) if len(adj[u]) == 1]
        for u in ends:
            nb = {v for v, _ in adj[u]} | {u}
            for dd, v in zip(*tree.query(NX[u], k=6, distance_upper_bound=2000)):
                if np.isfinite(dd) and v not in nb and v < len(adj):
                    adj[u].append((v, float(dd))); adj[v].append((u, float(dd))); break
    # attach towns to all graph nodes within SNAP
    near = tree.query_ball_point(np.c_[TX, TY], SNAP)
    owner = {}; town_nodes = {}
    for i, ns in enumerate(near):
        if ns:
            town_nodes[i] = ns
            for n in ns: owner.setdefault(n, []).append(i)
    best = {}
    for s, ns in town_nodes.items():
        dist = {n: 0.0 for n in ns}; pq = [(0.0, n) for n in ns]; heapq.heapify(pq); seen = set()
        while pq:
            d, x = heapq.heappop(pq)
            if x in seen: continue
            seen.add(x); others = [o for o in owner.get(x, ()) if o != s]
            if others:
                for o in others:
                    kk = (min(s, o), max(s, o))
                    if d < best.get(kk, 1e18): best[kk] = d
                continue
            if d > 150000: continue                      # safety cap: 150 km without meeting a station
            for y, w in adj[x]:
                nd = d + w
                if nd < dist.get(y, 1e18): dist[y] = nd; heapq.heappush(pq, (nd, y))
    E = pd.DataFrame([(T.gnis_id.iat[a], T.gnis_id.iat[b], round(d / 1609.34, 2),
                       round(float(np.hypot(TX[a] - TX[b], TY[a] - TY[b])) / 1609.34, 2)) for (a, b), d in best.items()],
                     columns=["gnis_a", "gnis_b", "network_mi", "crow_mi"])
    E["year"] = Y; E.to_csv(f"{out}/rail_atack_{Y}_edges.csv.gz", index=False, compression="gzip")
    N = T.iloc[list(town_nodes)][["gnis_id", "name", "state", "county_fips5", "lat", "lon"]]
    N.to_csv(f"{out}/rail_atack_{Y}_nodes.csv.gz", index=False, compression="gzip")
    print(Y, len(A), "segments;", len(N), "rail towns;", len(E), "edges", flush=True)
