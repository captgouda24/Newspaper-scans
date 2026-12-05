"""Assemble the pilot tables for one town (two editions) from CV footprints + label readings.
Inputs : output/sanborn/<town>/footprints_<ed>.json, output/sanborn/<town>/readings_raw.csv
Outputs: output/sanborn/<town>/buildings.csv, links.csv, town_edition_summary.csv
Usage  : python3 scripts/sanborn/20_build_tables.py avoca 1909 1920 --shift 48 70 --ppf 5.82"""
import json, re, argparse, csv
import pandas as pd, numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union
ap = argparse.ArgumentParser(); ap.add_argument("town"); ap.add_argument("ed1"); ap.add_argument("ed2")
ap.add_argument("--shift", nargs=2, type=float, default=[0, 0]); ap.add_argument("--ppf", type=float, default=5.82)
a = ap.parse_args(); D = f"output/sanborn/{a.town}"

USE = [  # (regex on a use label, class, short code). First match wins. Keep in sync with work/types/sanborn_sheets.md
    (r"garage|auto ho|auto b\b|auto|battery|filling|gas(oline)? sta|oil sta", "auto"),
    (r"hotel", "hotel"),
    (r"w\.? ?ho|ware ?ho|ice ho|storage|shed|stable|sm\.? ?ho|smo|incline|coal", "storage_outbuilding"),
    (r"gro|meat|d\.? ?g\b|dry g|drug|hardw|jewel|cloth|clo\b|b\.? ?& ?s|mill|furn(iture|\.)?$|furniture|gen'?l s|conf|variety|produce|bakery|books|stat'?y|cigar|music|notions|5 ?& ?10", "retail"),
    (r"barber|rest|bank|office|off\b|off\.|p\.? ?o\b|post office|printing|tele|dr'?s|photo|tailor|cobbler|harness|laundry|undertak", "services"),
    (r"pool|billiard|bowling|moving|motion|picture|opera|hall|saloon|sal\b|sal\.|club", "amusement"),
    (r"shop|repair|clean|repository|mill\b|elev", "crafts_industry"),
    (r"vac", "vacant"),
]
def classify(u):
    u = u.lower().strip()
    if not u: return ""
    for rx, c in USE:
        if re.search(rx, u): return c
    return "other"
def ground_uses(use_raw):
    """Split a building's label into ground-floor businesses (drops '... 2nd', 'basement'-only parts)."""
    parts = [p.strip() for p in re.split(r"[;|]", use_raw) if p.strip()]
    g = [p for p in parts if not re.search(r"\b2(nd|d)\b|2nd$|\bB\.$|\bBst", p) and p.lower() != "(no label)"]
    return g, parts

R = pd.read_csv(f"{D}/readings_raw.csv", dtype=str).fillna("")
rows = []
for ed in (a.ed1, a.ed2):
    F = {f["fid"]: f for f in json.load(open(f"{D}/footprints_{ed}.json"))["footprints"]}
    r = R[R.edition == ed].copy()
    sh = (a.shift if ed == a.ed2 else [0, 0])
    for _, x in r[r.merge_into == ""].iterrows():
        fid = int(x.fid)
        if x.units == "0": continue
        members = [fid] + [int(m) for m in r[r.merge_into == x.fid].fid]
        polys = [Polygon(F[m]["polygon"]).buffer(0) for m in members if m in F]
        geom = unary_union(polys)
        cv_area = sum(F[m]["area_sqft"] for m in members if m in F)
        g, parts = ground_uses(x.use_raw)
        cls = classify(g[0]) if g else ("outbuilding_unlabeled" if cv_area < 400 else "unlabeled")
        stories = float(x.stories) if x.stories else np.nan
        rows.append(dict(edition=ed, sheet=3, block=x.block, building_id=f"{a.town}-{ed}-s3-{fid}",
            fid=fid, members="|".join(map(str, members)), cv_material=F[fid]["material"], material=x.material_read,
            stories=stories, use_raw=x.use_raw, use_class=cls, n_units=int(x.units or 1),
            ground_uses="; ".join(g), address=x.address, footprint_sqft=round(cv_area, 1),
            floor_area_sqft=round(cv_area * (stories if stories == stories else 1), 1),
            cx=round(geom.centroid.x - sh[0], 1), cy=round(geom.centroid.y - sh[1], 1),
            polygon_wkt=geom.simplify(1.5).wkt, notes=x.notes))
B = pd.DataFrame(rows); B.to_csv(f"{D}/buildings.csv", index=False)

# ---- link across editions: same block + overlapping footprint after shift; address used to break ties
def shifted(wkt, dx, dy):
    from shapely import wkt as W, affinity
    return affinity.translate(W.loads(wkt), -dx, -dy)
b1 = B[B.edition == a.ed1].reset_index(drop=True); b2 = B[B.edition == a.ed2].reset_index(drop=True)
g1 = [shifted(w, 0, 0) for w in b1.polygon_wkt]; g2 = [shifted(w, *a.shift) for w in b2.polygon_wkt]
links, used2 = [], set()
for i, p in enumerate(g1):
    best, bj = 0, None
    for j, q in enumerate(g2):
        if b1.block[i] != b2.block[j]: continue
        inter = p.intersection(q).area
        if inter == 0: continue
        iou = inter / p.union(q).area
        if iou > best: best, bj = iou, j
    if bj is not None and best >= 0.3:
        used2.add(bj); x, y = b1.iloc[i], b2.iloc[bj]
        same_mat = x.material.split(" ")[0] == y.material.split(" ")[0]
        size_ratio = y.footprint_sqft / x.footprint_sqft
        status = "same" if (same_mat and 0.8 <= size_ratio <= 1.25 and x.stories == y.stories) else \
                 ("rebuilt_or_altered" if not same_mat or x.stories != y.stories else "extended_or_resegmented")
        use_change = x.ground_uses != y.ground_uses
        links.append(dict(id_1=x.building_id, id_2=y.building_id, iou=round(best, 2), status=status,
            use_1=x.ground_uses, use_2=y.ground_uses, use_changed=use_change, address_1=x.address, address_2=y.address,
            material_1=x.material, material_2=y.material, stories_1=x.stories, stories_2=y.stories))
    else:
        links.append(dict(id_1=b1.building_id[i], id_2="", iou=round(best, 2), status="gone_or_unmatched",
            use_1=b1.ground_uses[i], address_1=b1.address[i], material_1=b1.material[i], stories_1=b1.stories[i]))
# address fallback: unmatched pairs on the same block with the same printed street number
for k, l in enumerate(links):
    if l["status"] != "gone_or_unmatched" or not l.get("address_1"): continue
    i = int(np.where(b1.building_id == l["id_1"])[0][0])
    cand = [j for j in range(len(b2)) if j not in used2 and b2.block[j] == b1.block[i] and b2.address[j] == b1.address[i]]
    if len(cand) == 1:
        j = cand[0]; used2.add(j); x, y = b1.iloc[i], b2.iloc[j]
        links[k] = dict(id_1=x.building_id, id_2=y.building_id, iou=l["iou"], status="address_match",
            use_1=x.ground_uses, use_2=y.ground_uses, use_changed=x.ground_uses != y.ground_uses, address_1=x.address,
            address_2=y.address, material_1=x.material, material_2=y.material, stories_1=x.stories, stories_2=y.stories)
for j in range(len(b2)):
    if j not in used2:
        links.append(dict(id_1="", id_2=b2.building_id[j], status="new_or_unmatched", use_2=b2.ground_uses[j],
                          address_2=b2.address[j], material_2=b2.material[j], stories_2=b2.stories[j]))
L = pd.DataFrame(links); L.to_csv(f"{D}/links.csv", index=False)
print(L.status.value_counts())

# ---- town-edition summary (business-district crop only)
out = []
COMM = {"retail", "services", "amusement", "auto", "hotel", "vacant"}
for ed, b in B.groupby("edition"):
    biz = []
    for _, x in b.iterrows():
        for u in [s for s in x.ground_uses.split("; ") if s]:
            if classify(u) in COMM: biz.append((u, classify(u)))
    c = pd.Series([k for _, k in biz]).value_counts()
    def cnt(rx): return sum(bool(re.search(rx, u.lower())) for u, _ in biz)
    comm = b[b.use_class.isin(COMM)]
    out.append(dict(town=a.town, edition=ed, buildings=len(b), commercial_buildings=len(comm),
        ground_floor_businesses=sum(k in COMM - {"vacant"} for _, k in biz),
        retail=int(c.get("retail", 0)), services=int(c.get("services", 0)), amusement=int(c.get("amusement", 0)),
        auto=int(c.get("auto", 0)), vacant=int(c.get("vacant", 0)),
        grocery=cnt(r"\bgro"), meat=cnt(r"meat"), dry_goods=cnt(r"d\.? ?g\b|dry g"), drugs=cnt(r"drug"),
        hardware=cnt(r"hardw"), clothing_shoes=cnt(r"clo|b\.? ?& ?s"), general_store=cnt(r"gen'?l"),
        garages_public=cnt(r"^garage"), auto_other=cnt(r"auto|battery"), filling_stations=cnt(r"filling|gas sta|oil sta"),
        commercial_footprint_sqft=round(comm.footprint_sqft.sum()), commercial_floor_area_sqft=round(comm.floor_area_sqft.sum()),
        brick_share_commercial_footprint=round(comm[comm.material.str.startswith("brick")].footprint_sqft.sum() / max(comm.footprint_sqft.sum(), 1), 2)))
S = pd.DataFrame(out); S.to_csv(f"{D}/town_edition_summary.csv", index=False); print(S.T)
