#!/usr/bin/env python3
"""Step 2: find each target town (a market_local paper town, or a GNIS place within 30 miles of one) in the town-heading
index of each Dun volume, and say where its listing is: volume, image, page side, column, the image where the listing
ends, and the OCR line count under the heading (about the number of firm lines).

Matching: same state, same name after normalising (St./Saint, Ft./Fort, Mt./Mount, punctuation, spaces); where a
name occurs more than once in a state, the Dun county must agree with the GNIS county; then a close spelling
(difflib >= 0.88) in the same county for OCR slips. Dun towns that match no GNIS place are kept with gnis_id empty.

  python3 scripts/dun_near/map_towns.py --index-dir data/dun_near/book_index --out data/dun_near/town_pages.csv \
      --gnis gazetteer_gnis_us.csv.gz VOL=YEAR [VOL=YEAR ...]
"""
import argparse, collections, csv, difflib, gzip, re
from pathlib import Path

R = Path(__file__).resolve().parents[2]
ST2 = {"ALABAMA": "AL", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA", "COLORADO": "CO", "CONNECTICUT": "CT",
       "DELAWARE": "DE", "FLORIDA": "FL", "GEORGIA": "GA", "IDAHO": "ID", "ILLINOIS": "IL", "INDIANA": "IN",
       "IOWA": "IA", "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
       "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS", "MISSOURI": "MO",
       "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV", "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR",
       "PENNSYLVANIA": "PA", "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA",
       "WASHINGTON": "WA", "WISCONSIN": "WI", "WYOMING": "WY", "NEW YORK": "NY", "NEW JERSEY": "NJ",
       "NEW HAMPSHIRE": "NH", "NEW MEXICO": "NM", "NORTH CAROLINA": "NC", "SOUTH CAROLINA": "SC", "RHODE ISLAND": "RI",
       "WEST VIRGINIA": "WV", "DISTRICT OF COLUMBIA": "DC", "NORTH DAKOTA": "ND", "SOUTH DAKOTA": "SD",
       "INDIAN TERRITORY": "OK", "DAKOTA": "SD"}   # Dakota Territory: matched against both Dakotas below
FOCUS = {"KS", "NE", "IA", "OH", "MI"}


def norm(s):
    s = (s or "").upper().replace("’", "'")
    s = re.sub(r"\bSAINTE?\b\.?", "ST", s); s = re.sub(r"\bSTE\b\.?", "ST", s)
    s = re.sub(r"\bFORT\b", "FT", s); s = re.sub(r"\bMOUNT\b", "MT", s)
    s = re.sub(r"\b(P\.? ?O|STATION|DEPOT|CITY|VILLAGE|CENTRE|CENTER)\b\.?$", lambda m: m.group(0), s)
    return re.sub(r"[^A-Z]", "", s)


def cnorm(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper().replace("SAINT", "ST"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--gnis", required=True); ap.add_argument("vols", nargs="+")
    a = ap.parse_args()
    near = {r["gnis_id"]: r for r in csv.DictReader(gzip.open(R / "data/dun_near/near_towns.csv.gz", "rt"))}
    paper = {r["gnis_id"]: r for r in csv.DictReader(open(R / "data/dun_near/paper_towns.csv")) if r["gnis_id"]}
    g_by = collections.defaultdict(list)
    for r in csv.DictReader(gzip.open(a.gnis, "rt")):
        g_by[(r["state"], norm(r["name"]))].append(r)
    by_state = collections.defaultdict(list)
    for (st, n), rs in g_by.items():
        by_state[st].append(n)
    rows = []
    for spec in a.vols:
        vol, year = spec.split("=")
        f = Path(a.index_dir) / f"{vol}_headings.csv.gz"
        if not f.exists():
            print("missing", f); continue
        for h in csv.DictReader(gzip.open(f, "rt")):
            if h["kind"] not in ("town", "wide") or h["town"] in ("", "?"):
                continue
            sts = ["ND", "SD"] if h["state"] == "DAKOTA" else [ST2.get(h["state"], "")]
            n = norm(h["town"]); cands, how = [], ""
            for st in sts:
                cands += g_by.get((st, n), [])
            if cands:
                same = [c for c in cands if cnorm(c["county"]) == cnorm(h["county"])]
                if same:
                    cands, how = same, "name_county"
                elif len(cands) == 1 and not h["county"]:
                    how = "name_city"
                elif len(cands) == 1:
                    how = "name_only"
                else:
                    how = "name_ambiguous"
            else:
                for st in sts:
                    for m in difflib.get_close_matches(n, by_state[st], n=3, cutoff=0.88):
                        cc = [c for c in g_by[(st, m)] if cnorm(c["county"]) == cnorm(h["county"])]
                        if cc:
                            cands, how = cc, "fuzzy_county"; break
                    if cands:
                        break
            # prefer a target place (paper town, then nearest band)
            cands.sort(key=lambda c: (c["gnis_id"] not in paper, int(near.get(c["gnis_id"], {}).get("band", 99))))
            c = cands[0] if cands else None
            nr = near.get(c["gnis_id"]) if c else None
            rows.append(dict(year=year, vol=vol, state=h["state"], dun_town=h["town"], dun_county=h["county"],
                             kind=h["kind"], image=h["image"], side=h["side"], column=h["column"], y=h["y"],
                             last_image=h["last_image"], n_lines=h["n_lines"], alpha_ok=h["alpha_ok"],
                             gnis_id=c["gnis_id"] if c else "", gnis_name=c["name"] if c else "",
                             gnis_county=c["county"] if c else "", match=how or "none",
                             paper_town=int(bool(c and c["gnis_id"] in paper)),
                             band=nr["band"] if nr else "", miles=nr["miles"] if nr else "",
                             nearest_paper_town=nr["nearest_name"] + ", " + nr["nearest_state"] if nr else "",
                             focus=int(bool(nr and nr["focus"] == "1"))))
    F = list(rows[0])
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, F); w.writeheader(); w.writerows(rows)
    c = collections.Counter((r["year"], r["match"]) for r in rows)
    for y in sorted({r["year"] for r in rows}):
        rs = [r for r in rows if r["year"] == y]
        print(y, len(rs), "headings;", {k[1]: v for k, v in c.items() if k[0] == y},
              "target (<=30mi):", sum(r["band"] != "" for r in rs), "focus target:", sum(r["focus"] == 1 for r in rs))


if __name__ == "__main__":
    main()
