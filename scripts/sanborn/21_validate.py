"""Self-checks for one sanborn_sheets result (one sheet). Exit code 1 if any hard check fails.
Usage: python3 scripts/sanborn/21_validate.py footprints.json readings.csv [frontage_addresses.txt]
Hard: every footprint >= 150 sqft has exactly one row; merge_into targets exist and are not merged themselves;
      stories in {1,1.5,2,2.5,3,...,8} or blank only for units=0; material starts with a known word; units integer >= 0.
Soft (warnings): rows whose material disagrees with the CV colour class (allowed for iron clad / specials / mixed);
      printed frontage addresses not found in any row; share of unlabeled buildings among footprints >= 500 sqft."""
import sys, json, re, pandas as pd
F = {f["fid"]: f for f in json.load(open(sys.argv[1]))["footprints"]}
R = pd.read_csv(sys.argv[2], dtype=str).fillna("")
hard, soft = [], []
ids = R.fid.astype(int); dup = ids[ids.duplicated()]
if len(dup): hard.append(f"duplicate fids: {sorted(set(dup))}")
miss = [k for k, f in F.items() if f["area_sqft"] >= 150 and k not in set(ids)]
if miss: hard.append(f"footprints >=150 sqft without a row: {miss}")
extra = sorted(set(ids) - set(F)); extra and hard.append(f"rows for unknown fids: {extra}")
for _, x in R[R.merge_into != ""].iterrows():
    t = R[R.fid == x.merge_into]
    if t.empty: hard.append(f"fid {x.fid}: merge_into {x.merge_into} has no row")
    elif t.merge_into.iloc[0] != "": hard.append(f"fid {x.fid}: merge chain via {x.merge_into}")
OK_ST = {"1", "1.5", "2", "2.5", "3", "3.5", "4", "5", "6", "7", "8"}
for _, x in R.iterrows():
    if x.units not in ("0",) and x.merge_into == "" and x.stories not in OK_ST: hard.append(f"fid {x.fid}: stories '{x.stories}'")
    if x.units != "0" and not re.match(r"^(brick|frame|stone|iron|adobe|fireproof|concrete|green|brown|tile|mixed)", x.material_read): hard.append(f"fid {x.fid}: material '{x.material_read}'")
    if not re.fullmatch(r"\d+", x.units or "1"): hard.append(f"fid {x.fid}: units '{x.units}'")
    cv = F.get(int(x.fid), {}).get("material", "")
    m = x.material_read.split(" ")[0]
    if x.units != "0" and cv and m and not cv.startswith(m[:4]) and not re.search(r"clad|special|green|mixed|1st", x.material_read):
        soft.append(f"fid {x.fid}: read '{x.material_read}' vs CV '{cv}'")
if len(sys.argv) > 3:
    printed = [l.strip() for l in open(sys.argv[3]) if l.strip()]
    have = " ".join(R.address)
    lost = [p for p in printed if not re.search(rf"(^|[ ,-]){re.escape(p)}($|[ ,-])", have)]
    lost and soft.append(f"frontage addresses not in any row: {lost}")
big = [k for k, f in F.items() if f["area_sqft"] >= 500]
unl = R[R.fid.astype(int).isin(big) & (R.use_raw == "") & (R.merge_into == "")]
if len(big) and len(unl) / len(big) > 0.3: soft.append(f"{len(unl)}/{len(big)} footprints >=500 sqft have no use label")
for h in hard: print("FAIL", h)
for s in soft: print("WARN", s)
print("OK" if not hard else "FAILED", f"({len(R)} rows, {len(F)} footprints)")
sys.exit(1 if hard else 0)
