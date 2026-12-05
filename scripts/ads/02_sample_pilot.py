"""Draw the 500-ad pilot sample from filtered Newspaper Navigator ads and write queue task parameter files.

Design (plus up to N-480 ads oversampled for transport rates, flagged transport_oversample): 6 years (1900, 1905, 1910, 1915, 1920, 1922) x 5 candidate regions (150-mile rings).
80% from ads with price_score >= 2 (likely priced), 20% from the rest (to measure what the price filter misses).
At most 2 ads per page and 12 per paper in the whole sample. Tasks = 25 ads, grouped by paper and date (the bulk
unit will be paper-month). Seeded, so the draw is reproducible.
python3 -I scripts/ads/02_sample_pilot.py FILTERED_DIR OUT_DIR
"""
import gzip, json, os, random, sys
import pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import haversine_mi, load_titles

fdir, out = sys.argv[1], sys.argv[2]
YEARS = [1900, 1905, 1910, 1915, 1920, 1922]
N, SHARE_PRICED, PER_TASK = 500, 0.8, 25
rng = random.Random(20261205)

cities = pd.read_csv("data/ref/cities_1910.csv")
cities["center"] = cities.city + ", " + cities.state
centers = [l.strip() for l in open("data/raw/candidate_centers.txt") if l.strip()]
C = cities[cities.center.isin(centers)].drop_duplicates("center").set_index("center")
T = load_titles().set_index("lccn")

def region(lccn):
    if lccn not in T.index: return None
    r = T.loc[lccn]
    d = {c: haversine_mi(r.lat, r.lon, C.loc[c].lat, C.loc[c].lon) for c in C.index}
    c = min(d, key=d.get)
    return c if d[c] <= 150 else None

rows = []
for y in YEARS:
    for line in gzip.open(os.path.join(fdir, f"{y}_candidates.jsonl.gz"), "rt"):
        d = json.loads(line)
        rows.append({k: d[k] for k in ("filepath", "pub_date", "page_seq_num", "edition_seq_num", "lccn", "box", "score",
                                        "place_of_publication", "name", "page_url", "price_score", "n_tokens", "iiif_region_url")}
                    | {"year": y, "ocr_hint": " ".join(d.get("ocr") or [])[:700]})
A = pd.DataFrame(rows)
reg = {l: region(l) for l in A.lccn.unique()}
A["region"] = A.lccn.map(reg)
A = A[A.region.notna() & (A.n_tokens >= 5)]
A["priced"] = A.price_score >= 2
A["page"] = A.lccn + "|" + A.pub_date + "|" + A.edition_seq_num.astype(str) + "|" + A.page_seq_num.astype(str)
A["ad_id"] = A.lccn + "_" + A.pub_date.str.replace("-", "") + "_e" + A.edition_seq_num.astype(str) + "_p" + A.page_seq_num.astype(str) + "_" + A.filepath.str.split("/").str[-1].str.split("_").str[0]
print("eligible ads by year x region:\n", A.groupby(["year", "region"]).size().unstack(fill_value=0))

cells = [(y, r) for y in YEARS for r in sorted(A.region.unique())]
per_cell = N / len(cells)
picked, per_page, per_paper = [], {}, {}
for y, r in cells:
    for priced, share in ((True, SHARE_PRICED), (False, 1 - SHARE_PRICED)):
        pool = A[(A.year == y) & (A.region == r) & (A.priced == priced)].sample(frac=1, random_state=rng.randint(0, 10**9))
        need = round(per_cell * share)
        for _, a in pool.iterrows():
            if need == 0: break
            if per_page.get(a.page, 0) >= 2 or per_paper.get(a.lccn, 0) >= 12: continue
            picked.append(a); need -= 1
            per_page[a.page] = per_page.get(a.page, 0) + 1
            per_paper[a.lccn] = per_paper.get(a.lccn, 0) + 1
# top up to N with transport-rate ads (OCR mentions freight, rates, fares or round trips), spread over years
chosen = {a.ad_id for a in picked}
T_ = A[A.ocr_hint.str.contains(r"\b(?:freight|rates?|fares?|round trip|excursion)\b", case=False, regex=True) & ~A.ad_id.isin(chosen)]
T_ = T_.sample(frac=1, random_state=rng.randint(0, 10**9))
extra = []
for y in YEARS:
    for _, a in T_[T_.year == y].iterrows():
        if len([x for x in extra if x.year == y]) >= -(-(N - len(picked)) // len(YEARS)): break
        if per_page.get(a.page, 0) >= 2: continue
        extra.append(a); per_page[a.page] = per_page.get(a.page, 0) + 1
for a in extra[:N - len(picked)]:
    a = a.copy(); a["transport_oversample"] = True; picked.append(a)
S = pd.DataFrame(picked)
S["transport_oversample"] = S.get("transport_oversample", False).fillna(False)
S = S.sort_values(["region", "lccn", "pub_date", "page_seq_num"]).reset_index(drop=True)
os.makedirs(os.path.join(out, "params"), exist_ok=True)
S.drop(columns=["box"]).to_csv(os.path.join(out, "pilot_sample.csv"), index=False)
tasks = []
for k in range(0, len(S), PER_TASK):
    tid = f"ADP{k // PER_TASK + 1:03d}"
    chunk = S.iloc[k:k + PER_TASK]
    ads = [{"ad_id": a.ad_id, "lccn": a.lccn, "paper": a["name"], "place": a.place_of_publication, "pub_date": a.pub_date,
            "page_seq": int(a.page_seq_num), "edition": int(a.edition_seq_num), "page_url": a.page_url,
            "iiif_region_url": a.iiif_region_url, "ocr_hint": a.ocr_hint, "region": a.region,
            "price_stratum": "transport_oversample" if a.transport_oversample else ("likely_priced" if a.priced else "other")} for _, a in chunk.iterrows()]
    json.dump({"task_id": tid, "type": "ads_transcribe", "instructions_version": "v1", "ads": ads},
              open(os.path.join(out, "params", f"{tid}.json"), "w"), indent=1)
    tasks.append((tid, len(ads)))
print(f"sampled {len(S)} ads ({S.priced.sum()} likely priced) from {S.lccn.nunique()} papers into {len(tasks)} tasks")
print(S.groupby(["year", "region"]).size().unstack(fill_value=0))
