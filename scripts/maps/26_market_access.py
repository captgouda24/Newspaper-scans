"""Market access by year for every newspaper place (Chronicling America titles active 1900-1925).

MA_o,t = sum_{d != own county} P_d,t * c_od,t^(-theta),  for theta in {1, 3.8, 8.22}
  c_od,t = least-cost freight route ($/ton) from newspaper place o to county d's centroid on the year-t network.
  P_d,t  = county population, linearly interpolated between the 1900/1910/1920/1930 censuses
           (NBER cencounts, Forstall 1900-90 file).
Network for year t (multimodal graph, two layers per town: rail and road):
  rail   Atack national node-link edges (benchmark 1898 for t<1903, 1903 for t<1911, 1911 for t<1920; from 1920 Atack 1911
         plus the Donaldson-Hornbeck 1920 additions, data/national/rail_atack_1920_*), unioned with the
         regional panel's steam edges that exist in year t (map-read additions after 1911). Cost 0.63 c/ton-mile.
  road   regional panel road edges that exist in year t (Harrisburg region), cost by surface:
         unimproved/unknown 23.1 c, macadam_gravel or "improved" 15 c, hard_surfaced/concrete 12 c per ton-mile.
         Everywhere a fallback links each town to its 6 nearest towns within 30 miles at crow-fly x 1.25. Its cost is
         the county-expected cost: share_improved x 15 c + (1 - share_improved) x 23.1 c, with share_improved from the
         OPR county tables (data/national/opr_county_{1904,1909}.csv; 1904 value up to 1904, linear to 1909, then held).
         Set OPR=0 for pure dirt (23.1 c).
  water  Donaldson-Hornbeck time-invariant waterway components (0 navigable rivers, 1 canals, 4 sea/lake routes),
         0.49 c/ton-mile; a town within 3 km of a waterway vertex gets a water-layer link. Set WATER=0 to omit.
  transshipment between the rail, road and water layers of a town: 50 c.
  Rail and wagon costs and the transshipment charge are Donaldson & Hornbeck (2016, QJE) baseline values;
  improved-road costs are an assumption (about 35-50% below dirt; see notes/market_access.md).
Origins are snapped to the nearest graph town within 5 km (otherwise added with wagon links).
Destinations: county centroids (2020 Census gazetteer internal points, keyed by FIPS) linked by wagon to the
3 nearest towns. Counties absent from a census year have population 0 in that year.

DH waterways are read from $DH_ALLYEARS (folder holding Component_{0,1,4}_allyears.shp; archive maps/nber/HR2024.rar on HF).
Usage: python scripts/maps/26_market_access.py CA_TITLES.csv OUT.csv [years=1900-1925] [states=all|PA,MD,...]
"""
import sys, numpy as np, pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from pyproj import Transformer

CA, OUT = sys.argv[1], sys.argv[2]
yr = sys.argv[3] if len(sys.argv) > 3 else "1900-1925"; Y0, Y1 = map(int, yr.split("-"))
STATES = None if len(sys.argv) <= 4 or sys.argv[4] == "all" else sys.argv[4].split(",")
RAIL, WAGON, TRANS = 0.0063, 0.231, 0.50
ROADC = {"concrete": 0.12, "hard_surfaced": 0.12, "macadam_gravel": 0.15, "improved": 0.15}
THETAS = [1.0, 3.8, 8.22]
import os
WATERC = 0.0049; WATER = os.environ.get("WATER", "1") == "1"
DHW = os.environ.get("DH_ALLYEARS", "/tmp/claude-0/s/458128740077/scratchpad/dl/nber/hr/NetworkDatabase_HR_2021/All Years")
fwd = Transformer.from_crs(4326, 5070, always_xy=True)
MI = 1609.344

# ---- towns: national gazetteer restricted to rail towns + panel towns (+ origins added below)
gaz = pd.read_csv("data/national/gazetteer_gnis_us.csv.gz", dtype={"county_fips5": str})
rail = {y: pd.read_csv(f"data/national/rail_atack_{y}_edges.csv.gz") for y in (1898, 1903, 1911, 1920)}
panel = pd.read_csv("data/maps/panel_edges.csv.gz")
panel = panel[panel.exists == 1].dropna(subset=["gnis_a", "gnis_b"])
keep = set(pd.concat([rail[1920].gnis_a, rail[1920].gnis_b, panel.gnis_a, panel.gnis_b]).astype(int))
T = gaz[gaz.gnis_id.isin(keep)].drop_duplicates("gnis_id").reset_index(drop=True)

# ---- origins: newspaper places with any issue 1900-1925
ca = pd.read_csv(CA)
ca = ca.dropna(subset=["first_issue", "last_issue"]); ca = ca[(ca.first_issue.str[:4].astype(int) <= 1925) & (ca.last_issue.str[:4].astype(int) >= 1900)].dropna(subset=["lat", "lon"])
O = ca.groupby(["state", "city", "lat", "lon"]).agg(n_titles=("lccn", "size"), lccns=("lccn", lambda s: " ".join(s))).reset_index()
if STATES: O = O[O.state.isin(STATES)]
O["x"], O["y"] = fwd.transform(O.lon.values, O.lat.values)
T["x"], T["y"] = fwd.transform(T.lon.values, T.lat.values)
tree = cKDTree(T[["x", "y"]].values)
d, i = tree.query(O[["x", "y"]].values)
new = O[d > 5000]
if len(new):
    add = pd.DataFrame(dict(gnis_id=-(np.arange(len(new)) + 1), name=new.city.values, state=new.state.values,
                            lat=new.lat.values, lon=new.lon.values, x=new.x.values, y=new.y.values))
    T = pd.concat([T, add], ignore_index=True); tree = cKDTree(T[["x", "y"]].values)
O["node"] = tree.query(O[["x", "y"]].values)[1]
n = len(T); idx = pd.Series(np.arange(n), index=T.gnis_id.values)

# ---- counties
cp = pd.read_csv("data/raw/census/cencounts.csv", dtype={"fips": str})
cp = cp[~cp.fips.str.endswith("000")]
cg = pd.read_csv("data/raw/census/2020_Gaz_counties_national.txt", sep="\t", dtype={"GEOID": str})
cg.columns = [c.strip() for c in cg.columns]
C = cp.merge(cg[["GEOID", "INTPTLAT", "INTPTLONG"]], left_on="fips", right_on="GEOID")
C = C[(C.INTPTLONG > -125) & (C.INTPTLONG < -66) & (C.INTPTLAT > 24) & (C.INTPTLAT < 50)].reset_index(drop=True)
for c in ["pop1900", "pop1910", "pop1920", "pop1930"]: C[c] = pd.to_numeric(C[c], errors="coerce").fillna(0)
C["x"], C["y"] = fwd.transform(C.INTPTLONG.values, C.INTPTLAT.values)
def pop(t):
    a = (t // 10) * 10; b = a + 10; w = (t - a) / 10
    return (1 - w) * C[f"pop{a}"].values + w * C[f"pop{b}"].values
# own county of each origin: nearest county centroid among gazetteer county of the snapped town when known
T["county_fips5"] = T.get("county_fips5")
own = T.county_fips5.reindex(O.node.values).values
cfi = pd.Series(np.arange(len(C)), index=C.fips.values)
O["own_county"] = [f if isinstance(f, str) and f in cfi.index else None for f in own]

# water network (time-invariant): vertices on a 300 m grid
WE = ([], [], []); NW = 0
if WATER:
    import geopandas as gpd, shapely
    wkey = {}
    def wk(x, y):
        kk = (int(round(x / 300)), int(round(y / 300)))
        if kk not in wkey: wkey[kk] = len(wkey)
        return wkey[kk]
    for comp in (0, 1, 4):
        for g in gpd.read_file(f"{DHW}/Component_{comp}_allyears.shp").to_crs(5070).geometry:
            for part in getattr(g, "geoms", [g]):
                cs = shapely.get_coordinates(part)
                for (x1, y1), (x2, y2) in zip(cs[:-1], cs[1:]):
                    u, v = wk(x1, y1), wk(x2, y2)
                    if u != v: WE[0].append(u); WE[1].append(v); WE[2].append(np.hypot(x2 - x1, y2 - y1) / MI * WATERC)
    NW = len(wkey); WXY = np.array(list(wkey.keys()), float) * 300
    print("water vertices", NW, "edges", len(WE[0]), flush=True)
# node layout: [0,n) rail layer, [n,2n) road layer, [2n, 2n+NC) county centroids, [2n+NC, 2n+NC+NW) water
NC = len(C); N = 2 * n + NC + NW; W0 = 2 * n + NC
def base_edges():
    r, c, w = [], [], []
    # transshipment
    r += list(range(n)); c += list(range(n, 2 * n)); w += [TRANS] * n
    # wagon fallback (road layer) is added per year in graph(): its cost depends on county road improvement
    # counties to 3 nearest towns (road layer)
    dc, ic = tree.query(C[["x", "y"]].values, k=3)
    for k in range(3):
        r += list(2 * n + np.arange(NC)); c += list(n + ic[:, k]); w += list(dc[:, k] / MI * 1.25 * WAGON + 1e-6)
    if WATER:
        r += list(W0 + np.array(WE[0])); c += list(W0 + np.array(WE[1])); w += list(WE[2])
        dw, iw = cKDTree(WXY).query(T[["x", "y"]].values, distance_upper_bound=3000)
        m = np.isfinite(dw)
        r += list(n + np.where(m)[0]); c += list(W0 + iw[m]); w += [TRANS] * int(m.sum())
    return r, c, w
B = base_edges()

# fallback road links and their county improved-road shares (OPR 1904/1909 county tables, if present)
dd, ii = tree.query(T[["x", "y"]].values, k=7, distance_upper_bound=30 * MI)
FA, FB, FD = [], [], []
for k in range(1, 7):
    m = np.isfinite(dd[:, k]); FA += list(np.where(m)[0]); FB += list(ii[m, k]); FD += list(dd[m, k] / MI * 1.25)
FA, FB, FD = np.array(FA), np.array(FB), np.array(FD)
OPR = {}
for y in (1904, 1909):
    f = f"data/national/opr_county_{y}.csv"
    if os.path.exists(f) and os.environ.get("OPR", "1") == "1":
        o = pd.read_csv(f, dtype={"fips": str}).dropna(subset=["fips", "share_improved"])
        OPR[y] = o.groupby("fips").share_improved.mean()
tf = T.county_fips5.astype(str).str.zfill(5).values if "county_fips5" in T else np.array([""] * n)
def share(t):
    """County improved-road share in year t: 1904 value up to 1904, linear to 1909, 1909 value after.
    With only one survey available it is used for all years."""
    if not OPR: return np.zeros(n)
    s04 = pd.Series(tf).map(OPR.get(1904, OPR.get(1909))).values.astype(float)
    s09 = pd.Series(tf).map(OPR.get(1909, OPR.get(1904))).values.astype(float)
    s04 = np.where(np.isnan(s04), s09, s04); s09 = np.where(np.isnan(s09), s04, s09)
    a = min(max((t - 1904) / 5, 0), 1); v = (1 - a) * s04 + a * s09
    return np.nan_to_num(v, nan=0.0)
IMPC = 0.15
def graph(t):
    r, c, w = list(B[0]), list(B[1]), list(B[2])
    sh = share(t); se = (sh[FA] + sh[FB]) / 2
    r += list(n + FA); c += list(n + FB); w += list(FD * (WAGON * (1 - se) + IMPC * se))
    by = 1898 if t < 1903 else 1903 if t < 1911 else 1911 if t < 1920 else 1920
    R = rail[by]
    a = idx.reindex(R.gnis_a.values).values; b = idx.reindex(R.gnis_b.values).values; ok = ~(np.isnan(a) | np.isnan(b))
    r += list(a[ok].astype(int)); c += list(b[ok].astype(int)); w += list(np.maximum(R.network_mi.values[ok], 0.1) * RAIL)
    P = panel[panel.year == t]
    for mode, layer in (("steam_railroad", 0), ("road", n)):
        Q = P[P["mode"] == mode]
        a = idx.reindex(Q.gnis_a.values).values; b = idx.reindex(Q.gnis_b.values).values; ok = ~(np.isnan(a) | np.isnan(b))
        Q = Q[ok]; a = a[ok].astype(int); b = b[ok].astype(int)
        crow = np.hypot(T.x.values[a] - T.x.values[b], T.y.values[a] - T.y.values[b]) / MI
        dist = Q.distance_mi.fillna(pd.Series(crow * 1.2, index=Q.index)).values
        cost = RAIL * np.ones(len(Q)) if mode == "steam_railroad" else Q.surface.map(ROADC).fillna(WAGON).values
        r += list(layer + a); c += list(layer + b); w += list(np.maximum(dist, 0.1) * cost)
    E = pd.DataFrame(dict(r=r, c=c, w=w))
    lo = np.minimum(E.r, E.c); hi = np.maximum(E.r, E.c); E = E.assign(r=lo, c=hi)
    E = E[E.r != E.c].groupby(["r", "c"], as_index=False).w.min()   # parallel edges: keep the cheapest
    return coo_matrix((E.w.values, (E.r.values, E.c.values)), shape=(N, N)).tocsr()

rows = []
src = np.unique(n + O.node.values)
for t in range(Y0, Y1 + 1):
    G = graph(t)
    D = dijkstra(G, directed=False, indices=src)[:, 2 * n:2 * n + NC]
    Dm = pd.DataFrame(D, index=src)
    p = pop(t)
    for _, o in O.iterrows():
        cost = Dm.loc[n + o.node].values.copy()
        mask = np.isfinite(cost)
        if isinstance(o.own_county, str): mask[cfi[o.own_county]] = False
        res = dict(year=t, state=o.state, city=o.city, lat=o.lat, lon=o.lon, n_titles=o.n_titles, lccns=o.lccns,
                   own_county=o.own_county, reach_counties=int(mask.sum()))
        for th in THETAS:
            res[f"MA_theta{th}"] = float((p[mask] * np.maximum(cost[mask], 0.05) ** (-th)).sum())
        rows.append(res)
    print(t, "done", flush=True)
out = pd.DataFrame(rows)
for th in THETAS: out[f"lnMA_theta{th}"] = np.log(out[f"MA_theta{th}"])
out.to_csv(OUT, index=False, compression="gzip" if OUT.endswith(".gz") else None)
print(len(O), "places;", len(out), "place-years ->", OUT)
