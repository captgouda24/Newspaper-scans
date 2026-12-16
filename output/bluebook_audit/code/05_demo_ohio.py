"""Data for the year-by-year Ohio demo map: Blue Book town-to-town links inside an Ohio box, per edition year.

Usage (repo root): python3 output/bluebook_audit/code/05_demo_ohio.py STATES_TOPOJSON OUT_JSON
STATES_TOPOJSON: us-atlas@3.0.1 states-10m.json (public domain, from the US Census cartographic boundaries).
Edges: consecutive geocoded places of a route (first readings, de-duplicated; 03_geography.py), kept if plausible
(road/straight-line 0.95-3, or under 3 mi apart). An edge is kept for a year if any volume of that year prints it."""
import json, sys, collections
import pandas as pd

TOPO, OUT = sys.argv[1], sys.argv[2]
X0, X1, Y0, Y1 = -85.0, -80.35, 38.3, 42.05
D = "data/maps/bluebook_audit"
e = pd.read_csv(f"{D}/edges.csv.gz")
g = pd.read_csv(f"{D}/places_geocoded.csv.gz", usecols=["gnis_id", "lat", "lon", "clean"]).dropna(subset=["gnis_id"])
g = g.drop_duplicates("gnis_id").set_index("gnis_id")
e = e[((e.ratio.isna() & e.road_mi.isna()) | e.ratio.between(0.95, 3) | (e.crow_mi < 3)) & (e.crow_mi <= 30)]   # >30 mi: a gap over unplaced towns, drawn as a misleading straight line
e = e.join(g[["lat", "lon"]], on="a").join(g[["lat", "lon"]], on="b", rsuffix="_b")
inb = lambda x, y: x.between(X0, X1) & y.between(Y0, Y1)
e = e[inb(e.lon, e.lat) & inb(e.lon_b, e.lat_b)].copy()
e["k"] = [f"{min(a, b)}-{max(a, b)}" for a, b in zip(e.a, e.b)]
R = pd.read_csv(f"{D}/route_surface_class.csv.gz", usecols=["route_uid", "sclass"]).set_index("route_uid").sclass
e["s"] = e.route_uid.map(R).fillna("")


def surf(classes):
    s = "+".join(classes)
    if any(w in s for w in ("concrete", "brick", "asphalt")):
        return "p"     # route text names a paved surface
    if any(w in s for w in ("macadam", "gravel")):
        return "m"     # macadam / stone / gravel
    if "dirt" in s:
        return "d"
    return "u"


years = {}
nodes = set()
for y, q in e.groupby("year"):
    ed = {}
    for k, gq in q.groupby("k"):
        a, b = map(int, k.split("-"))
        ed[k] = [a, b, round(float(gq.road_mi.median()), 1) if gq.road_mi.notna().any() else None, surf(set(gq.s))]
        nodes.update((a, b))
    vols = q.archive_id.value_counts().to_dict()
    years[int(y)] = dict(edges=list(ed.values()), volumes=vols)
N = {int(i): [round(float(g.lon[i]), 4), round(float(g.lat[i]), 4), str(g.clean[i])] for i in nodes}

# state outlines from the topojson (decode delta-encoded arcs, quantized transform)
T = json.load(open(TOPO))
sc, tr = T["transform"]["scale"], T["transform"]["translate"]
arcs = []
for arc in T["arcs"]:
    x = y = 0; pts = []
    for dx, dy in arc:
        x += dx; y += dy
        pts.append((x * sc[0] + tr[0], y * sc[1] + tr[1]))
    arcs.append(pts)


def ring(ix):
    out = []
    for i in ix:
        p = arcs[i] if i >= 0 else arcs[~i][::-1]
        out += p if not out else p[1:]
    return out


shapes = []
for geo in T["objects"]["states"]["geometries"]:
    polys = geo["arcs"] if geo["type"] == "MultiPolygon" else [geo["arcs"]]
    for poly in polys:
        for r in poly:
            pts = ring(r)
            if any(X0 - 1.5 <= px <= X1 + 1.5 and Y0 - 1.5 <= py <= Y1 + 1.5 for px, py in pts):
                shapes.append(dict(n=geo["properties"]["name"], p=[[round(px, 3), round(py, 3)] for px, py in pts]))
json.dump(dict(box=[X0, X1, Y0, Y1], nodes=N, years=years, states=shapes), open(OUT, "w"), separators=(",", ":"))
print({y: len(v["edges"]) for y, v in years.items()}, len(N), "nodes")
