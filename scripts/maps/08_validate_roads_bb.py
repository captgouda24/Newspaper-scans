"""Cross-check map road edges against Blue Book route edges on the towns both sources name.
For each Blue Book route, keep the places that also appear (same GNIS id) in the map edge list and lie
inside the tiles read; consecutive such places define a 'reference pair' with Blue Book miles.
Recall: map graph connects the pair (a) directly or (b) by a path whose printed miles are within 20% of BB.
Mileage agreement on direct edges; surface cross-tab (map class vs Blue Book class on the same span).
Usage: python scripts/maps/08_validate_roads_bb.py <map_edges.csv> <bb_edges.csv> <bb_places.csv> <out_prefix>"""
import sys, json, numpy as np, pandas as pd, networkx as nx
sys.path.insert(0, "scripts/maps"); from geo import RANK, harmonize
ME = pd.read_csv(sys.argv[1]); BE = pd.read_csv(sys.argv[2]); BP = pd.read_csv(sys.argv[3]); out = sys.argv[4]
ME = ME.dropna(subset=["gnis_a", "gnis_b"]); ME["surface"] = ME.surface.map(harmonize); ME[["gnis_a", "gnis_b"]] = ME[["gnis_a", "gnis_b"]].astype(int)
Gm = nx.Graph()
for _, e in ME.iterrows():
    w = e.road_mi if pd.notna(e.road_mi) else e.crow_mi * 1.15
    if Gm.has_edge(e.gnis_a, e.gnis_b) and Gm[e.gnis_a][e.gnis_b]["w"] <= w: continue
    Gm.add_edge(e.gnis_a, e.gnis_b, w=w, surface=e.surface, printed=pd.notna(e.road_mi))
mapnodes = set(Gm.nodes)
rows = []
for r, g in BP.dropna(subset=["gnis_id"]).groupby("route", sort=False):
    g = g[g.gnis_id.astype(int).isin(mapnodes)]
    for (_, a), (_, b) in zip(g.iterrows(), g.iloc[1:].iterrows()):
        if b.via_other_route: continue
        A, B = int(a.gnis_id), int(b.gnis_id); bbmi = round(b.cum_mi - a.cum_mi, 1)
        seg = BE[(BE.source_ref.str.startswith(f"Route {r},"))]
        span = seg[(seg.town_a.isin(g.name)) | True]
        # BB surface on the span: road-mile weighted class from bb edges between cum_mi a..b
        bbe = BE[BE.source_ref.str.startswith(f"Route {r},")].copy()
        cum = BP[BP.route == r].drop_duplicates("name").set_index("name").cum_mi
        bbe["c0"] = bbe.town_a.map(cum); bbe["c1"] = bbe.town_b.map(cum)
        sp = bbe[(bbe.c0 >= a.cum_mi - 1e-6) & (bbe.c1 <= b.cum_mi + 1e-6)]
        ss = sp.dropna(subset=["surface"]).groupby("surface").road_mi.sum(); bbsurf = ss.idxmax() if len(ss) else None
        direct = Gm.has_edge(A, B)
        try:
            path = nx.shortest_path(Gm, A, B, weight="w"); plen = nx.path_weight(Gm, path, "w")
        except nx.NetworkXNoPath:
            path, plen = None, None
        msurf = None
        if path:
            ws = {}
            for u, v in zip(path, path[1:]): ws[Gm[u][v]["surface"]] = ws.get(Gm[u][v]["surface"], 0) + Gm[u][v]["w"]
            msurf = max(ws, key=ws.get)
        rows.append(dict(route=r, a=a["name"], b=b["name"], bb_mi=bbmi, map_direct=direct,
            map_direct_mi=Gm[A][B]["w"] if direct else None, map_direct_printed=Gm[A][B]["printed"] if direct else None,
            map_path_mi=None if plen is None else round(plen, 1), map_path_hops=None if path is None else len(path) - 1,
            connected_within_20pct=bool(plen is not None and abs(plen - bbmi) <= 0.2 * bbmi + 0.5),
            bb_surface_1920=bbsurf, map_surface_1926=msurf))
R = pd.DataFrame(rows).drop_duplicates(["a", "b"]); R.to_csv(out + "_pairs.csv", index=False)
d = R[R.map_direct & R.map_direct_printed.fillna(False).astype(bool)]
summ = dict(reference_pairs=len(R), recall_direct=round(R.map_direct.mean(), 3),
            recall_connected_within_20pct=round(R.connected_within_20pct.mean(), 3),
            direct_with_printed_miles=len(d),
            mileage_abs_err_median=round(float((d.map_direct_mi - d.bb_mi).abs().median()), 2) if len(d) else None,
            mileage_within_1mi_or_15pct=round(float(((d.map_direct_mi - d.bb_mi).abs() <= np.maximum(1, .15 * d.bb_mi)).mean()), 3) if len(d) else None)
s = R.dropna(subset=["bb_surface_1920", "map_surface_1926"])
s = s[s.map_surface_1926 != "unclear"]
summ["surface_pairs"] = len(s)
summ["map_rank_ge_bb"] = round(float((s.map_surface_1926.map(RANK) >= s.bb_surface_1920.map(RANK)).mean()), 3) if len(s) else None
imp = lambda v: v in ("concrete", "hard_surfaced", "macadam_gravel", "improved")
sb = s[s.bb_surface_1920 != "under_construction"]
summ["improved_binary_agreement"] = round(float((sb.bb_surface_1920.map(imp) == sb.map_surface_1926.map(imp)).mean()), 3) if len(sb) else None
summ["surface_crosstab"] = pd.crosstab(s.bb_surface_1920, s.map_surface_1926).to_dict()
json.dump(summ, open(out + "_summary.json", "w"), indent=1); print(json.dumps(summ, indent=1)); print(R.to_string())
