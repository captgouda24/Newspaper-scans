"""Assemble all shard outputs into the edge list and town gazetteer.
- map tiles: every work/maps/tiles/<map>_r*c*.json -> scripts/maps/07_tile_edges.py (per map id)
- Blue Book: every work/maps/bluebook/bb<YEAR>v*_*.json grouped by edition -> 10_bluebook_edges.py
- rail/electric map crops: work/maps/rail/*.json
- Atack benchmark-year rail edges on the assembled town set: 14_atack_edges.py
Writes data/maps/edges_observed.csv (one row per source observation) and data/maps/towns.csv."""
import sys, glob, json, re, subprocess, numpy as np, pandas as pd
sys.path.insert(0, "scripts/maps"); sys.path.insert(0, "scripts")
from geo import Gazetteer
from common import haversine_mi
GZ = "data/maps/gazetteer_gnis_midatlantic.csv.gz"; gz = pd.read_csv(GZ).set_index("gnis_id"); py = sys.executable
MAPS = {"clason1926": dict(year=1926, tiles="work/maps/georef/clason1926_tiles.csv", tf="work/maps/georef/clason1926_pa_transform.json",
        label="Clason Touring Atlas 1926, Mileage map of the best roads of Pennsylvania (Rumsey 13359.019)", surface_map=None),
        "aaa1924": dict(year=1924, tiles="work/maps/georef/aaa1924_tiles.csv", tf="work/maps/georef/aaa_pa_sheet4_transform.json",
        label="AAA / Official road map of Pennsylvania, c.1924 (LoC 73693017, sheet cs000004r)",
        surface_map={"improved_primary": "improved", "improved_secondary": "improved", "authorized_unimproved": "other",
                     "minor_fair_weather": "other", "mixed": "unclear", "unclear": "unclear"}),
        "aaa1916": dict(year=1916, tiles="work/maps/georef/aaa1916_tiles.csv", tf="work/maps/georef/aaa_pa_sheet1_transform.json",
        label="AAA, Main traveled routes through Pennsylvania, 1916 (LoC 73693017, sheet cs000001r)",
        surface_map={"main_artery": None, "other_road": None}),
        "aaa1917": dict(year=1917, tiles="work/maps/georef/aaa1917_tiles.csv", tf="work/maps/georef/aaa_pa_sheet2_transform.json",
        label="AAA, Main traveled routes through Pennsylvania, 1917 (LoC 73693017, sheet cs000002r)", surface_map={"main_artery": None, "other_road": None}),
        "aaa1919": dict(year=1919, tiles="work/maps/georef/aaa1919_tiles.csv", tf="work/maps/georef/aaa_pa_sheet3_transform.json",
        label="AAA, Main traveled routes through Pennsylvania, 1919 (LoC 73693017, sheet cs000003r)", surface_map={"main_artery": None, "other_road": None})}  # legend: heavy = main artery, not surface
cols = ["year", "town_a", "town_b", "gnis_a", "gnis_b", "mode", "surface", "surface_raw", "distance_mi", "distance_kind", "crow_mi",
        "source", "source_ref", "confidence", "check_flag"]
parts = []
for mid, m in MAPS.items():
    fs = sorted(glob.glob(f"work/maps/tiles/{mid}_r*c*.json"))
    if not fs: continue
    out = f"work/maps/tiles/{mid}_all_edges.csv"
    subprocess.run([py, "scripts/maps/07_tile_edges.py", m["tiles"], m["tf"], GZ, str(m["year"]), m["label"], out] + fs, check=True)
    e = pd.read_csv(out)
    e["surface_raw"] = e.surface
    if m["surface_map"]: e["surface"] = e.surface.map(lambda v: m["surface_map"].get(v, None if None in m["surface_map"].values() else "unclear"))
    e = e.assign(distance_mi=e.road_mi, distance_kind="printed road miles (map)",
                 check_flag=np.where(e.detour.notna() & ((e.detour < .8) | (e.detour > 1.6)), "detour_out_of_range", ""))
    parts.append(e[cols])
eds = {}
for f in sorted(glob.glob("work/maps/bluebook/bb*v*_*.json")):
    eds.setdefault(re.match(r".*/(bb\d{4}v\d+)_", f).group(1), []).append(f)
for ed, fs in eds.items():
    out = f"work/maps/bluebook/{ed}_edges.csv"
    subprocess.run([py, "scripts/maps/10_bluebook_edges.py", GZ, out] + fs, check=True)
    b = pd.read_csv(out)
    b = b.assign(surface_raw=b.surface_detail, distance_mi=b.road_mi, distance_kind="printed road miles (Blue Book cumulative difference)", confidence="high",
                 check_flag=np.where(b.detour.notna() & ((b.detour < .8) | (b.detour > 1.6)) & (b.road_mi > 3), "detour_out_of_range", ""))
    b.loc[~b.adjacent, "check_flag"] = "not_adjacent_via_other_route"
    parts.append(b[cols])
RAIL_MAPS = {"rm1924e": dict(year=1924, tiles="work/maps/georef/rm1924e_tiles.csv", tf="work/maps/georef/rm1924_pa_east_transform.json",
             label="Rand McNally Commercial Atlas 1924, Pennsylvania Eastern Section (Rumsey 5028.036)"),
             "rm1924w": dict(year=1924, tiles="work/maps/georef/rm1924w_tiles.csv", tf="work/maps/georef/rm1924_pa_west_transform.json",
             label="Rand McNally Commercial Atlas 1924, Pennsylvania Western Section (Rumsey 5028.038)"),
             "rm1912e": dict(year=1912, tiles="work/maps/georef/rm1912e_tiles.csv", tf="work/maps/georef/rm1912_pa_east_transform.json",
             label="Rand McNally Library Atlas 1912, Pennsylvania Eastern Section (Rumsey 2790.061)")}
for mid, m in RAIL_MAPS.items():
    fs = sorted(glob.glob(f"work/maps/rail/{mid}_r*c*.json"))
    if not fs: continue
    out = f"work/maps/rail/{mid}_all_edges.csv"
    subprocess.run([py, "scripts/maps/07_tile_edges.py", m["tiles"], m["tf"], GZ, str(m["year"]), m["label"], out] + fs, check=True)
    e = pd.read_csv(out)
    e = e.assign(surface=None, surface_raw=e.rr_number.astype(str).radd("RR key ").where(e.rr_number.notna(), None),
                 distance_mi=e.crow_mi, distance_kind="great-circle miles", check_flag="")
    parts.append(e[cols])
G = Gazetteer(GZ)
for f in glob.glob("work/maps/rail/rm1912_hbg_crop.json"):
    rj = json.load(open(f)); rows = []
    for e in rj["edges"]:
        a = G.resolve(e["a"], near=(40.27, -76.88), max_mi=40); b = G.resolve(e["b"], near=(40.27, -76.88), max_mi=40)
        crow = float(haversine_mi(a["lat"], a["lon"], b["lat"], b["lon"])) if a and b else np.nan
        rows.append(dict(year=1912, town_a=e["a"], town_b=e["b"], gnis_a=a and a["gnis_id"], gnis_b=b and b["gnis_id"],
            mode="steam_railroad" if e["mode"] == "steam" else "electric_interurban", surface=None, surface_raw=None, distance_mi=round(crow, 2),
            distance_kind="great-circle miles", crow_mi=round(crow, 2),
            source="Rand McNally Library Atlas 1912, Pennsylvania (Eastern Section) (Rumsey 2790.061)",
            source_ref=f"{rj['map_id']} crop {rj.get('crop_px')}", confidence=e["confidence"], check_flag=""))
    parts.append(pd.DataFrame(rows)[cols])
E = pd.concat(parts, ignore_index=True)
ids = pd.unique(pd.concat([E.gnis_a, E.gnis_b]).dropna().astype(int))
names = pd.concat([E[["gnis_a", "town_a"]].set_axis(["gnis_id", "printed"], axis=1), E[["gnis_b", "town_b"]].set_axis(["gnis_id", "printed"], axis=1)]).dropna()
names = names.groupby(names.gnis_id.astype(int)).printed.agg(lambda s: "; ".join(sorted(set(s))))
T = gz.loc[ids, ["name", "state", "county", "lat", "lon", "dist_center_mi"]].assign(printed_names=names.reindex(ids).values).reset_index()
T.to_csv("data/maps/towns.csv", index=False)
subprocess.run([py, "scripts/maps/14_atack_edges.py", "data/maps/towns.csv", "data/maps/atack_rr_harrisburg.gpkg", "work/maps/atack_edges.csv"], check=True)
A = pd.read_csv("work/maps/atack_edges.csv"); A = A[A.direct]
A = A.assign(surface=None, surface_raw=None, distance_kind="Atack network miles", source="Atack railroad GIS (InOpBy <= year)",
             source_ref=A.year.map(lambda y: f"InOpBy<={y}"), confidence="high", check_flag="")
E = pd.concat([E, A[cols]], ignore_index=True)
E.to_csv("data/maps/edges_observed.csv", index=False)
print(len(E), "observations;", E.groupby(["mode", "year"]).size().to_dict(), ";", len(T), "towns")
