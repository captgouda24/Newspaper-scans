"""Blue Book route JSON (prompts/maps/bluebook_route_v1) -> town-to-town road edges with geocodes and checks.
Usage: python scripts/maps/10_bluebook_edges.py <gazetteer.csv> <out_edges.csv> <routes.json>...
Places whose cumulative mileage breaks monotonicity (book misprints) are dropped and listed in check_note."""
import sys, json
import pandas as pd
sys.path.insert(0, "scripts/maps"); sys.path.insert(0, "scripts")
from geo import Gazetteer, surface_class
from common import haversine_mi
G = Gazetteer(sys.argv[1]); rows = []; places = []; out = sys.argv[2]
todo = []
for f in sys.argv[3:]:
    J = json.load(open(f)); todo += [(J["source"], r) for r in J["routes"]]
# merge page-boundary continuations into the route object with the same number (and variant)
def suffix(r):
    lab = str(r.get("route_label") or "")
    sfx = r.get("route_suffix") or (lab[len(str(r["route"])):] if lab.startswith(str(r["route"])) else "") or r.get("variant") or ""
    return str(sfx).strip()
main = {}
for src, r in todo:
    k = (src.get("ia_id"), r["route"], suffix(r))
    if k in main and (r.get("continuation") or main[k][1].get("continuation")):
        base = main[k][1] if not main[k][1].get("continuation") else r
        other = r if base is main[k][1] else main[k][1]
        merged = dict(base, places=sorted(base["places"] + other["places"], key=lambda p: (p["cum_mi"] is None, p["cum_mi"] or 0)),
                      continuation=False)
        main[k] = (main[k][0], merged)
    elif k not in main: main[k] = (src, r)
todo = list(main.values())
for src, r in todo:
    rid = f"{r['route']}{suffix(r)}"; dropped = []
    keep = []
    for p in r["places"]:
        if p["cum_mi"] is None or (keep and p["cum_mi"] <= keep[-1]["cum_mi"]): dropped.append(p["name"]); continue
        keep.append(p)
    r = dict(r, places=keep)
    prev = None; pts = []
    for p in r["places"]:
        near = (prev["lat"], prev["lon"]) if prev else (40.2737, -76.8844)
        step = (p["cum_mi"] - prev["cum_mi"]) if prev else 0
        g = G.resolve(p["name"], p.get("state"), near=near, max_mi=(max(5, step * 1.1 + 3) if prev else 160))
        q = dict(route=rid, name=p["name"], cum_mi=p["cum_mi"], kind=p["kind"], page=p["page"],
                 via_other_route=p.get("via_other_route", False))
        if g: q.update(gnis_id=g["gnis_id"], gnis_name=g["name"], state=g["state"], lat=g["lat"], lon=g["lon"], match=g["match"])
        else: q.update(gnis_id=None, match="none")
        pts.append(q); places.append(q)
        if g: prev = q
    cum_ok = all(b["cum_mi"] > a["cum_mi"] for a, b in zip(pts, pts[1:]))
    total_ok = r.get("total_mi") is not None and abs(pts[-1]["cum_mi"] - r["total_mi"]) < 0.05
    for a, b in zip(pts, pts[1:]):
        segs = [(max(s0, a["cum_mi"]), min(s1, b["cum_mi"]), t) for s0, s1, t in (r.get("surface_segments") or [])]
        segs = [(x0, x1, t) for x0, x1, t in segs if x1 > x0]
        cls = {}
        for x0, x1, t in segs: cls[surface_class(t)] = cls.get(surface_class(t), 0) + (x1 - x0)
        main = max(cls, key=cls.get) if cls else None
        crow = haversine_mi(a["lat"], a["lon"], b["lat"], b["lon"]) if a.get("gnis_id") and b.get("gnis_id") else None
        road = round(b["cum_mi"] - a["cum_mi"], 1)
        rows.append(dict(year=src["year"], town_a=a["name"], town_b=b["name"], gnis_a=a.get("gnis_id"), gnis_b=b.get("gnis_id"),
            mode="road", surface=main, surface_detail="; ".join(f"{t} ({x1-x0:.1f} mi)" for x0, x1, t in segs),
            surface_route_level=len(r.get("surface_segments") or []) == 1, road_mi=road,
            crow_mi=round(crow, 2) if crow is not None else None, detour=round(road / crow, 2) if crow else None,
            adjacent=not b["via_other_route"], source=f"Automobile Blue Book {src['year']} {src['volume'].split(',')[-1].strip()} (archive.org {src['ia_id']})",
            source_ref=f"Route {rid}, p. {a['page']}" + (f"-{b['page']}" if b['page'] != a['page'] else ""),
            check_cum_increasing=cum_ok, check_total=total_ok, check_note=("dropped non-monotone: " + ", ".join(dropped)) if dropped else ""))
E = pd.DataFrame(rows); E.to_csv(out, index=False)
P = pd.DataFrame(places); P.to_csv(out.replace("edges", "places"), index=False)
print(len(E), "edges;", (P.match == "none").sum(), "unmatched places:", list(P[P.match == "none"].name))

