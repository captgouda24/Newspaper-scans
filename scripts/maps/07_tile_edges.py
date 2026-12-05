"""Tile JSON (prompts/maps/map_tile_roads_v1) -> geocoded edge list using the map georeference.
Each printed name is resolved to the GNIS populated place whose projected pixel position lies inside the
tile (+margin) and closest to the tile; detour = printed miles / great-circle miles is an automatic check.
Usage: python scripts/maps/07_tile_edges.py <tiles.csv> <transform.json> <gazetteer.csv> <year> <source label> <out.csv> <tile.json>..."""
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, "scripts/maps"); sys.path.insert(0, "scripts")
from geo import Gazetteer
from georef_apply import Georef
from common import haversine_mi
T = pd.read_csv(sys.argv[1]).set_index("tile_id"); g = Georef(sys.argv[2]); G = Gazetteer(sys.argv[3])
year, label, out = int(sys.argv[4]), sys.argv[5], sys.argv[6]; M = 350
rows = []
for f in sys.argv[7:]:
    J = json.load(open(f)); t = T.loc[J["tile_id"]]; cx, cy = (t.x0 + t.x1) / 2, (t.y0 + t.y1) / 2
    cache = {}
    def cands(name):
        if name in cache: return cache[name]
        c, how = G.candidates(name); r = []
        if not c.empty:
            px, py = g.ll2pix(c.lon.values, c.lat.values)
            ok = (px > t.x0 - M) & (px < t.x1 + M) & (py > t.y0 - M) & (py < t.y1 + M)
            for i in np.where(ok)[0]:
                d = dict(c.iloc[i]); d.update(px=float(px[i]), py=float(py[i]), match=how, n_cand=int(ok.sum())); r.append(d)
        cache[name] = r; return r
    # pass 1: for each edge pick the candidate pair that best fits (adjacent places are close; printed miles if any)
    votes = {}
    for e in J["edges"]:
        ca, cb = cands(e["a"]), cands(e["b"]); best = None
        for x in ca:
            for y in cb:
                d = float(haversine_mi(x["lat"], x["lon"], y["lat"], y["lon"]))
                cost = abs(d * 1.1 - e["miles"]) if e.get("miles") else d
                if d == 0: cost = 1e9
                if best is None or cost < best[0]: best = (cost, x, y)
        if best:
            votes.setdefault(e["a"], []).append(best[1]["gnis_id"]); votes.setdefault(e["b"], []).append(best[2]["gnis_id"])
    # pass 2: each name gets its most-voted candidate (consistent across edges)
    pick = {}
    for n, v in votes.items():
        gid = max(set(v), key=v.count); pick[n] = next(x for x in cands(n) if x["gnis_id"] == gid)
    for n in {e[k] for e in J["edges"] for k in ("a", "b")} - set(pick):
        if len(cands(n)) == 1: pick[n] = cands(n)[0]
    for e in J["edges"]:
        a, b = pick.get(e["a"]), pick.get(e["b"])
        crow = haversine_mi(a["lat"], a["lon"], b["lat"], b["lon"]) if a and b else None
        rows.append(dict(year=year, town_a=e["a"], town_b=e["b"], gnis_a=a and a["gnis_id"], gnis_b=b and b["gnis_id"],
            mode={"steam": "steam_railroad", "electric": "electric_interurban"}.get(e.get("mode"), "road"),
            surface=e.get("surface"), road_mi=e.get("miles"), crow_mi=None if crow is None else round(float(crow), 2),
            detour=None if (not crow or e.get("miles") is None) else round(e["miles"] / float(crow), 2), rr_number=e.get("rr_number"),
            confidence=e["confidence"], route_marker=e.get("route_marker"), note=e.get("note"),
            px_a=a and a["px"], py_a=a and a["py"], px_b=b and b["px"], py_b=b and b["py"],
            source=label, source_ref=f"{J['map_id']} tile {J['tile_id']}", model=J.get("model")))
E = pd.DataFrame(rows); E.to_csv(out, index=False)
un = sorted(set(E.town_a[E.gnis_a.isna()]) | set(E.town_b[E.gnis_b.isna()]))
print(len(E), "edges;", len(un), "unresolved names:", un)
d = E.detour.dropna(); print("detour ratio: median %.2f; share outside [0.8,1.6]: %.0f%% (n=%d)" % (d.median(), 100 * ((d < .8) | (d > 1.6)).mean(), len(d)))
