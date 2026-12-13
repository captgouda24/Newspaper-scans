"""Rail network distance from each paper town to Chicago and to the nearest terminal market, by year 1870-1911.

Network: Atack 1826-1911 railroad GIS (data/raw/maps/atack/RR1826-1911Modified103123.zip), lines with InOpBy <= Y.
Geometry densified to 500 m, vertices snapped to a 50 m grid; dangling line ends joined to the nearest vertex of
another line within 1.5 km (the connector opens when both lines are open). Edge weight = track length (miles).
Town rail distance(Y) = min over open vertices within (wagon + 8 km) of [straight-line access + network miles],
where wagon = straight-line miles to the nearest open vertex. Years after 1911 use the 1911 network.

Usage: python scripts/rail/rail_network_distance.py <atack.zip> <papers.parquet> <lccn list csv or 'all'> <out.csv.gz>
Writes one row per (lccn, year): wagon_mi, rail_mi_<market>, rail_mi_nearest, nearest_market, crow_mi_<market>.
"""
import sys, zipfile, tempfile, numpy as np, pandas as pd, geopandas as gpd, shapely
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

zp, papers_pq, lccn_list, out = sys.argv[1:5]
MI = 1609.344
GRID, DENS, JOIN, EXTRA = 50.0, 500.0, 1500.0, 8000.0
YEARS = list(range(1870, 1912))
# Terminal markets (lat, lon of the city centre / stockyards area)
MARKETS = {"chicago": (41.878, -87.630), "kansas_city": (39.100, -94.580), "omaha": (41.257, -95.935),
           "st_louis": (38.627, -90.199), "minneapolis": (44.978, -93.265), "milwaukee": (43.039, -87.906),
           "toledo": (41.654, -83.536), "detroit": (42.331, -83.046), "cincinnati": (39.103, -84.512),
           "buffalo": (42.886, -78.878), "new_york": (40.713, -74.006)}

tmp = tempfile.mkdtemp(); zipfile.ZipFile(zp).extractall(tmp)
A = gpd.read_file(f"{tmp}/RR1826-1911Modified103123.shp").to_crs(5070)
A = A[A.InOpBy <= 1911].reset_index(drop=True)
A["geometry"] = shapely.segmentize(A.geometry.values, DENS)
print("lines", len(A), "miles", round(A.length.sum() / MI))

key = {}; eu, ev, ew, ey = [], [], [], []
def k(x, y):
    kk = (int(round(x / GRID)), int(round(y / GRID)))
    v = key.get(kk)
    if v is None: v = key[kk] = len(key)
    return v
for geom, yr in zip(A.geometry.values, A.InOpBy.values.astype(int)):
    for part in getattr(geom, "geoms", [geom]):
        cs = np.asarray(part.coords)[:, :2]
        ids = [k(x, y) for x, y in cs]
        for (x1, y1), (x2, y2), u, v in zip(cs[:-1], cs[1:], ids[:-1], ids[1:]):
            if u == v: continue
            eu.append(u); ev.append(v); ew.append(np.hypot(x2 - x1, y2 - y1)); ey.append(yr)
eu, ev, ew, ey = map(np.asarray, (eu, ev, ew, ey))
N = len(key); XY = np.array(list(key.keys()), float) * GRID
vyear = np.full(N, 9999); np.minimum.at(vyear, eu, ey); np.minimum.at(vyear, ev, ey)
deg = np.bincount(np.r_[eu, ev], minlength=N)
print("vertices", N, "edges", len(eu), "dangling", int((deg == 1).sum()))

# join dangling ends to the nearest vertex not on the same local piece
tree = cKDTree(XY)
nbrs = {}
for a, b in zip(eu, ev):
    nbrs.setdefault(a, set()).add(b); nbrs.setdefault(b, set()).add(a)
cu, cv, cw = [], [], []
for u in np.where(deg == 1)[0]:
    near = nbrs.get(u, set()) | {u}
    # exclude the 3 vertices along its own line (the ones within two hops)
    for n in list(near): near |= nbrs.get(n, set())
    dd, ii = tree.query(XY[u], k=12, distance_upper_bound=JOIN)
    for d, v in zip(dd, ii):
        if np.isfinite(d) and v < N and v not in near:
            cu.append(u); cv.append(v); cw.append(max(d, 1.0)); break
cu, cv, cw = map(np.asarray, (cu, cv, cw))
cy = np.maximum(vyear[cu], vyear[cv]) if len(cu) else np.array([], int)
print("connectors", len(cu))
U = np.r_[eu, cu]; V = np.r_[ev, cv]; W = np.r_[ew, cw] / MI; Yr = np.r_[ey, cy]

# towns
pp = pd.read_parquet(papers_pq)
if lccn_list != "all":
    keep = set(pd.read_csv(lccn_list).lccn); pp = pp[pp.lccn.isin(keep)]
pp = pp.dropna(subset=["lat", "lon"])
T = gpd.GeoSeries(gpd.points_from_xy(pp.lon, pp.lat), crs=4326).to_crs(5070)
TXY = np.c_[T.x.values, T.y.values]
Mk = list(MARKETS)
M = gpd.GeoSeries(gpd.points_from_xy([MARKETS[m][1] for m in Mk], [MARKETS[m][0] for m in Mk]), crs=4326).to_crs(5070)
MXY = np.c_[M.x.values, M.y.values]
crow = np.hypot(TXY[:, None, 0] - MXY[None, :, 0], TXY[:, None, 1] - MXY[None, :, 1]) / MI

rows = []
for Y in YEARS:
    em = Yr <= Y
    G = csr_matrix((np.r_[W[em], W[em]], (np.r_[U[em], V[em]], np.r_[V[em], U[em]])), shape=(N, N))
    act = np.where(vyear <= Y)[0]
    at = cKDTree(XY[act])
    # market source vertex: nearest open vertex
    _, mi = at.query(MXY); msrc = act[mi]
    D = dijkstra(G, directed=False, indices=msrc)  # (n_markets, N) miles
    wag, wi = at.query(TXY)
    wag_mi = wag / MI
    best = np.full((len(TXY), len(Mk)), np.inf)
    for t in range(len(TXY)):
        cand = at.query_ball_point(TXY[t], wag[t] + EXTRA)
        cv_ = act[cand]
        acc = np.hypot(XY[cv_, 0] - TXY[t, 0], XY[cv_, 1] - TXY[t, 1]) / MI
        best[t] = (acc[None, :] + D[:, cv_]).min(axis=1)
    near_i = best.argmin(axis=1)
    for t in range(len(TXY)):
        r = {"lccn": pp.lccn.iloc[t], "year": Y, "wagon_mi": wag_mi[t],
             "rail_mi_nearest": best[t, near_i[t]], "nearest_market": Mk[near_i[t]]}
        for j, m in enumerate(Mk):
            r[f"rail_mi_{m}"] = best[t, j]; r[f"crow_mi_{m}"] = crow[t, j]
        rows.append(r)
    print(Y, "open miles", round(W[em & (np.arange(len(W)) < len(ew))].sum()), "towns unreachable from Chicago",
          int(np.isinf(best[:, 0]).sum()), flush=True)
out_df = pd.DataFrame(rows)
out_df.to_csv(out, index=False, float_format="%.2f")
print("wrote", out, len(out_df))
