"""Score map-read steam-rail edges on every tile of a rail map against Atack (InOpBy <= year), using
scripts/maps/11_validate_rail_atack.py per tile (tile lon/lat bounds from the tiles CSV), then pool.
Extracted edges not in Atack are either post-<year> additions or reading errors; they are listed for review.
Usage: python scripts/maps/17_validate_rail_tiles.py <tiles.csv> <map_id> <year> <out_prefix>"""
import sys, glob, json, subprocess, pandas as pd
T = pd.read_csv(sys.argv[1]).set_index("tile_id"); mid, year, out = sys.argv[2], sys.argv[3], sys.argv[4]
pairs, summ = [], []
for f in sorted(glob.glob(f"work/maps/rail/{mid}_r*c*.json")):
    tid = json.load(open(f))["tile_id"]; t = T.loc[tid]
    bb = f"{t.lon_min},{t.lat_min},{t.lon_max},{t.lat_max}"; o = f"/tmp/_val_{tid}"
    subprocess.run([sys.executable, "scripts/maps/11_validate_rail_atack.py", f, "data/maps/atack_rr_harrisburg.gpkg",
                    "data/maps/gazetteer_gnis_harrisburg.csv", year, bb, o], check=True, capture_output=True)
    s = json.load(open(o + "_summary.json")); s["tile"] = tid; summ.append(s)
    try: p = pd.read_csv(o + "_pairs.csv")
    except pd.errors.EmptyDataError: continue   # tile with no scorable pairs (sheet margin)
    p["tile"] = tid; pairs.append(p)
P = pd.concat(pairs).drop_duplicates(["a", "b"]); S = pd.DataFrame(summ)
tp = int((P.extracted & P.atack_adjacent).sum()); ex = int(P.extracted.sum()); tr = int(P.atack_adjacent.sum())
res = dict(map=mid, atack_year=int(year), tiles=len(S), extracted_scored=ex, atack_pairs=tr, true_pos=tp,
           precision=round(tp / ex, 3) if ex else None, recall=round(tp / tr, 3) if tr else None)
P.to_csv(out + "_pairs.csv", index=False); S.to_csv(out + "_tiles.csv", index=False)
json.dump(res, open(out + "_summary.json", "w"), indent=1); print(json.dumps(res))
print("extracted, not in Atack (post-1911 lines or errors):"); print(P[P.extracted & ~P.atack_adjacent][["tile", "a", "b"]].to_string(index=False))
