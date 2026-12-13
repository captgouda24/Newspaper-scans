"""Railroad overlay for one state's map: Atack 1826-1911 segments by benchmark year, inferred stops, town arrival.
Inputs in <work>/rr: atack/RR1826-1911Modified103123.shp (claude/maps data/raw/maps/atack/) and tra.csv.gz
(claude/rail-arrival data/national/town_rail_arrival.csv.gz). Run after build.py. Usage: rail.py --state NE"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from states import parse
cfg = parse(__doc__); S = cfg["S"]
import geopandas as gpd, pandas as pd, numpy as np
from shapely.ops import linemerge, unary_union
from shapely.geometry import Point
BENCH = [1826, 1830, 1835, 1840, 1845, 1850, 1852, 1854, 1856, 1858, 1861, 1863, 1868, 1872, 1877, 1881, 1889, 1893, 1898, 1903, 1911]
geo = json.load(open(S + "/data/geo.json"))
def P(lon, lat):
    return (lon - geo["x0"]) * geo["k"], (geo["y1"] - lat) * geo["s"]
g = gpd.read_file(S + "/rr/atack/RR1826-1911Modified103123.shp")
# segments Atack assigns to the state
ks = g[g.STATENAM == cfg["name"]].copy()
print(cfg["name"], "segments", len(ks), "miles", round(ks.Miles.sum()))
def interval(r):
    y = int(r.InOpBy)
    if r.ExactDate and int(r.ExactDate) > 0 and int(r.ExactDate) <= y:
        return int(r.ExactDate) - 1, int(r.ExactDate), "exact"
    if y in BENCH:
        i = BENCH.index(y)
        return (BENCH[i - 1] if i else y - 1), y, "map"
    return y - 1, y, "inopby"
iv = ks.apply(interval, axis=1, result_type="expand"); ks["lo"], ks["hi"], ks["kind"] = iv[0], iv[1], iv[2]
print(ks.groupby(["lo", "hi", "kind"]).Miles.sum().round().to_dict())
lines = []
for (lo, hi), grp in ks.groupby(["lo", "hi"]):
    u = unary_union(list(grp.geometry))
    m = linemerge(u) if u.geom_type == "MultiLineString" else u
    m = m.simplify(300)
    m = gpd.GeoSeries([m], crs=ks.crs).to_crs(4326).iloc[0]
    parts = list(m.geoms) if hasattr(m, "geoms") else [m]
    d = ""
    for ln in parts:
        pts = [P(x, y) for x, y in ln.coords]
        d += "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    lines.append({"lo": int(lo), "hi": int(hi), "mi": round(float(grp.Miles.sum())), "d": d})
# towns: first segment within 2 km (Albers metres)
D = json.load(open(S + "/site/data.json"))
ks_m = ks[["lo", "hi", "geometry"]]
def town_lonlat(t):
    return t["x"] / geo["k"] + geo["x0"], geo["y1"] - t["y"] / geo["s"]
sidx = ks_m.sindex
tp = gpd.GeoSeries([Point(*town_lonlat(t)) for t in D["towns"]], crs=4326).to_crs(ks.crs)
for t, pt in zip(D["towns"], tp):
    near = ks_m.iloc[sidx.query(pt.buffer(2000), predicate="intersects")]
    if len(near):
        f = near.sort_values("hi").iloc[0]
        t["rr"] = [int(f.lo), int(f.hi)]
# stops: GNIS places with a dated Atack line within 2 km by 1911 (claude/rail-arrival table)
a = pd.read_csv(S + "/rr/tra.csv.gz", low_memory=False)
a = a[(a.state == cfg["st"]) & a.earliest_year_upper.notna() & (a.earliest_year_upper <= 1911) & a.source.str.startswith("atack")]
stops, seen, n_dup = [], set(), 0
for r in a.sort_values(["earliest_year_upper", "earliest_year_lower"]).itertuples():
    x, y = P(r.lon, r.lat)
    if 0 <= x <= geo["w"] and 0 <= y <= geo["h"]:
        k = (r.name, round(x), round(y))      # the same place listed twice (one GNIS name at one point): keep the earliest
        if k in seen:
            n_dup += 1
            continue
        seen.add(k)
        stops.append([r.name, round(x, 1), round(y, 1), int(r.earliest_year_lower), int(r.earliest_year_upper)])
print("duplicate stops dropped", n_dup)
D["rail"] = {"lines": lines, "stops": stops}
json.dump(D, open(S + "/site/data.json", "w"), separators=(",", ":"), allow_nan=False)
print("line groups", len(lines), "path chars", sum(len(l["d"]) for l in lines), "stops", len(stops),
      "towns with rail", sum(1 for t in D["towns"] if t.get("rr")), "of", len(D["towns"]))
print([(t["n"], t.get("rr")) for t in D["towns"]])
