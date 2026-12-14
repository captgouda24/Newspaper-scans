"""Blue Book route JSON (prompts/maps/bluebook_route_v1) -> town-to-town road edges with geocodes and checks.
Usage: python scripts/maps/10_bluebook_edges.py <gazetteer.csv> <out_edges.csv> <routes.json>...
Places whose cumulative mileage breaks monotonicity (book misprints) are dropped and listed in check_note."""
import sys, json
import pandas as pd
sys.path.insert(0, "scripts/maps"); sys.path.insert(0, "scripts")
from geo import Gazetteer, surface_class
from common import haversine_mi
import os
# BB_CENTRE="lat,lon" moves the default search centre off Harrisburg (e.g. "41.59,-93.62" for Des Moines)
CEN = tuple(float(x) for x in os.environ.get("BB_CENTRE", "40.2737,-76.8844").split(","))
G = Gazetteer(sys.argv[1])
if "dist_center_mi" not in G.g.columns: G.g["dist_center_mi"] = haversine_mi(CEN[0], CEN[1], G.g.lat.values, G.g.lon.values)
rows = []; places = []; out = sys.argv[2]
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
        bp = [q for q in base["places"] if q["cum_mi"] is not None]; op = [q for q in other["places"] if q["cum_mi"] is not None]
        if bp and op and op[0]["cum_mi"] < bp[-1]["cum_mi"]:
            # continuation printed after an odometer reset: its figures are on the printed scale of the
            # base route's last reset, so add the base offset (cum_mi - printed_mi) of the base's last place
            off = bp[-1]["cum_mi"] - bp[-1]["printed_mi"] if bp[-1].get("printed_mi") is not None else None
            if off is not None and op[0]["cum_mi"] + off > bp[-1]["cum_mi"]:
                other = dict(other, places=[dict(q, printed_mi=q["cum_mi"], cum_mi=round(q["cum_mi"] + off, 1)) if q["cum_mi"] is not None else q for q in other["places"]])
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
    def run(start):
        prev = start; pts = []
        for i, p in enumerate(r["places"]):
            if i == 0 and start is not None:
                g = start
            else:
                near = (prev["lat"], prev["lon"]) if prev else CEN
                step = (p["cum_mi"] - prev["cum_mi"]) if prev else 0
                g = G.resolve(p["name"], p.get("state"), near=near, max_mi=(max(5, step * 1.1 + 3) if prev else 320), target_mi=(step if prev else None))
            q = dict(route=rid, name=p["name"], cum_mi=p["cum_mi"], kind=p["kind"], page=p["page"],
                     via_other_route=p.get("via_other_route", False))
            if g: q.update(gnis_id=g["gnis_id"], gnis_name=g["name"], state=g["state"], lat=g["lat"], lon=g["lon"], match=g["match"])
            else: q.update(gnis_id=None, match="none")
            pts.append(q)
            if g: prev = q
        return pts
    # multi-start: the first place's same-name candidates (nearest 40 to the region centre) are each tried,
    # and the start that lets the most later places resolve within their printed mileage wins.
    best = run(None); nb = sum(q["gnis_id"] is not None for q in best)
    if r["places"]:
        c, how = G.candidates(r["places"][0]["name"], r["places"][0].get("state"))
        if not c.empty:
            for _, cand in c.sort_values("dist_center_mi").head(40).iterrows():
                st = dict(cand); st["match"] = how; st["cum_mi"] = r["places"][0]["cum_mi"]
                if "gnis_id" not in st: st["gnis_id"] = cand.name
                t = run(st); nt = sum(q["gnis_id"] is not None for q in t)
                if nt > nb: best, nb = t, nt
    # backward pass: an unmatched place is resolved near the next matched place within the printed miles
    for i in range(len(best) - 1, -1, -1):
        if best[i]["gnis_id"] is not None: continue
        nxt = next((q for q in best[i + 1:] if q["gnis_id"] is not None), None)
        if nxt is None: continue
        g = G.resolve(best[i]["name"], None, near=(nxt["lat"], nxt["lon"]), max_mi=max(5, (nxt["cum_mi"] - best[i]["cum_mi"]) * 1.1 + 3), target_mi=nxt["cum_mi"] - best[i]["cum_mi"])
        if g: best[i].update(gnis_id=g["gnis_id"], gnis_name=g["name"], state=g["state"], lat=g["lat"], lon=g["lon"], match=g["match"] + "_backward")
    pts = best; places.extend(pts)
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

