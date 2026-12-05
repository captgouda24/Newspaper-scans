"""Assemble pilot outputs into the project's edge-list and town-gazetteer formats.
Writes data/maps/edges_pilot.csv and data/maps/towns_pilot.csv."""
import sys, json, pandas as pd, numpy as np
sys.path.insert(0, "scripts/maps"); sys.path.insert(0, "scripts")
from geo import Gazetteer
from common import haversine_mi
gz = pd.read_csv("data/maps/gazetteer_gnis_harrisburg.csv").set_index("gnis_id")
cols = ["year", "town_a", "town_b", "gnis_a", "gnis_b", "mode", "surface", "distance_mi", "distance_kind",
        "crow_mi", "source", "source_ref", "confidence", "check_flag"]
bb = pd.read_csv("work/maps/bluebook/bb1920v3_routes481-485_edges.csv")
bb = bb.assign(distance_mi=bb.road_mi, distance_kind="printed road miles (Blue Book cumulative difference)",
               confidence="high", check_flag=np.where(bb.detour.notna() & ((bb.detour < .8) | (bb.detour > 1.6)) & (bb.road_mi > 3), "detour_out_of_range", ""))
bb.loc[~bb.adjacent, "check_flag"] = "not_adjacent_via_other_route"
cl = pd.read_csv("work/maps/tiles/clason1926_r1c1_edges.csv")
cl = cl.assign(distance_mi=cl.road_mi, distance_kind="printed road miles (map)",
               check_flag=np.where(cl.detour.notna() & ((cl.detour < .8) | (cl.detour > 1.6)), "detour_out_of_range", ""))
rj = json.load(open("work/maps/rail/rm1912_hbg_crop.json")); G = Gazetteer("data/maps/gazetteer_gnis_harrisburg.csv")
rp = pd.read_csv("output/maps/val_rm1912_rail_vs_atack1911_pairs.csv")
rows = []
for e in rj["edges"]:
    a = G.resolve(e["a"], near=(40.27, -76.88), max_mi=40); b = G.resolve(e["b"], near=(40.27, -76.88), max_mi=40)
    m = rp[((rp.a == e["a"]) & (rp.b == e["b"])) | ((rp.a == e["b"]) & (rp.b == e["a"]))]
    net = m.atack_net_mi.iloc[0] if len(m) and e["mode"] == "steam" else np.nan
    crow = float(haversine_mi(a["lat"], a["lon"], b["lat"], b["lon"])) if a and b else np.nan
    rows.append(dict(year=1912, town_a=e["a"], town_b=e["b"], gnis_a=a and a["gnis_id"], gnis_b=b and b["gnis_id"],
        mode="steam_railroad" if e["mode"] == "steam" else "electric_interurban", surface=None,
        distance_mi=net if pd.notna(net) else round(crow, 2), distance_kind="Atack network miles" if pd.notna(net) else "great-circle miles",
        crow_mi=round(crow, 2), source="Rand McNally Library Atlas 1912, Pennsylvania (Eastern Section) (Rumsey 2790.061)",
        source_ref="crop px 1800,7900-3200,9000", confidence=e["confidence"],
        check_flag="" if e["mode"] != "steam" else ("atack_confirmed" if len(m) and m.atack_adjacent.iloc[0] else "not_in_atack_or_unscored")))
rl = pd.DataFrame(rows)
E = pd.concat([bb[cols], cl[cols], rl[cols]], ignore_index=True)
E.to_csv("data/maps/edges_pilot.csv", index=False)
ids = pd.unique(pd.concat([E.gnis_a, E.gnis_b]).dropna().astype(int))
names = pd.concat([E[["gnis_a", "town_a"]].set_axis(["gnis_id", "printed"], axis=1), E[["gnis_b", "town_b"]].set_axis(["gnis_id", "printed"], axis=1)]).dropna()
names = names.groupby(names.gnis_id.astype(int)).printed.agg(lambda s: "; ".join(sorted(set(s))))
T = gz.loc[ids, ["name", "state", "county", "lat", "lon", "dist_center_mi"]].assign(printed_names=names.reindex(ids).values)
T.reset_index().to_csv("data/maps/towns_pilot.csv", index=False)
un = sorted(set(E.town_a[E.gnis_a.isna()]) | set(E.town_b[E.gnis_b.isna()]))
print(len(E), "edges;", E.groupby(["mode", "year"]).size().to_dict(), ";", len(T), "towns; unresolved:", un)
