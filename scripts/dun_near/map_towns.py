#!/usr/bin/env python3
"""Step 2: find each target town (a market_local paper town, or a GNIS place within 30 miles of one) in the town-heading
index of each Dun volume, and say where its listing is: volume, image, page side, column, the image where the listing
ends, and the OCR line count under the heading (about the number of firm lines).

Matching: same state, same name after normalising (St./Saint, Ft./Fort, Mt./Mount, punctuation, spaces); where a
name occurs more than once in a state, the Dun county must agree with the GNIS county; then a close spelling
(difflib >= 0.85) in the same county for OCR slips, or the same name with a county read badly (difflib >= 0.7), or
the name without a suffix Dun adds or drops (STATION, DEPOT, P. O., CITY, MILLS ...). OCR repairs: Q not before U is G
(QRANGER = GRANGER), and the reading before town_index's alphabetical repair is tried too. Dun towns that match no
GNIS place are kept with gnis_id empty. Headings of a state's list of banks (section=banks in the index) are skipped:
the firm listing of a town is in the town list.

Interpolated rows (match=interpolated, written to a separate file, --interp-out, default <out>_interpolated.csv, so
that town_pages.csv stays one row per heading read): every target GNIS place (paper town or within 30 miles) of a state that no
heading of that year matched is placed alphabetically (Dun's order: Mc first in M, St. as Saint) between the nearest
trusted headings (alpha_ok=1) of that state's town list: image/side/column are those of the heading before it,
last_image that of the heading after it, so its listing, if Dun has one, is in that image range. dun_town is empty;
prev_heading and next_heading name the neighbours. Many GNIS places (modern places, neighbourhoods) are not in Dun at
all, so these rows are a search range, not a finding. Rows with `edge` set fall before the first or after the last
heading indexed for the state (the volume is only partly indexed, or the state's first/last page was missed).

  python3 scripts/dun_near/map_towns.py --index-dir data/dun_near/book_index --out data/dun_near/town_pages.csv \
      --gnis gazetteer_gnis_us.csv.gz VOL=YEAR [VOL=YEAR ...]
"""
import argparse, bisect, collections, csv, difflib, gzip, re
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
    s = re.sub(r"CENTRE\b", "CENTER", s)
    return re.sub(r"[^A-Z]", "", s)


SUFFIX = re.compile(r"\s+(P\.?\s?O\.?|STATION|STA\.?|DEPOT|CITY|VILLAGE|MILLS?|JUNCTION|JUNC\.?|SPRINGS?|"
                    r"CROSS ROADS|CROSSROADS|LANDING|CORNERS?|CENTRE|CENTER|HEIGHTS|VILLE)\W*$")


def stem(s):
    """Name without a trailing word Dun or GNIS may add or drop ("GILBERT STATION" ~ "Gilbert")."""
    s = (s or "").upper().replace("’", "'")
    s2 = SUFFIX.sub("", s)
    return norm(s2) if s2 != s and len(norm(s2)) >= 3 else ""


def ocr_fix(t):
    return re.sub(r"Q(?!U)", "G", (t or "").upper())


def okey(t):
    """Dun's filing order (as town_index.okey)."""
    t = re.sub(r"^\W*(ST|STE)\b\.?", "SAINT", (t or "").upper())
    t = re.sub(r"^\W*MT\b\.?", "MOUNT", t); t = re.sub(r"^\W*FT\b\.?", "FORT", t)
    n = re.sub(r"[^A-Z]", "", t)
    return "M@" + n[2:] if n.startswith("MC") else n


def cnorm(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper().replace("SAINT", "ST"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--gnis", required=True); ap.add_argument("vols", nargs="+")
    ap.add_argument("--interp-out", help="interpolated rows (default: <out>_interpolated.csv next to --out)")
    a = ap.parse_args()
    near = {r["gnis_id"]: r for r in csv.DictReader(gzip.open(R / "data/dun_near/near_towns.csv.gz", "rt"))}
    paper = {r["gnis_id"]: r for r in csv.DictReader(open(R / "data/dun_near/paper_towns.csv")) if r["gnis_id"]}
    g_by = collections.defaultdict(list); g_stem = collections.defaultdict(list)
    for r in csv.DictReader(gzip.open(a.gnis, "rt")):
        g_by[(r["state"], norm(r["name"]))].append(r)
        if stem(r["name"]):
            g_stem[(r["state"], stem(r["name"]))].append(r)
    by_county = collections.defaultdict(set)   # (state, county) -> normalised names, for the fuzzy pass
    for (st, n), rs in g_by.items():
        for r in rs:
            by_county[(st, cnorm(r["county"]))].add(n)
    counties = collections.defaultdict(list)
    for st, cn in by_county:
        counties[st].append(cn)
    near_by_state = collections.defaultdict(list)
    for r in near.values():
        near_by_state[r["state"]].append(r)

    def same_county(c, county):
        a_, b_ = cnorm(c["county"]), cnorm(county)
        return a_ == b_ or (len(b_) >= 3 and difflib.SequenceMatcher(None, a_, b_).ratio() >= 0.7)

    def match(h, sts):
        readings = [h["town"]] + ([h["repaired"]] if h.get("repaired") else [])
        readings += [ocr_fix(t) for t in readings if ocr_fix(t) != t.upper()]
        for t in readings:
            n = norm(t); cands = []
            for st in sts:
                cands += g_by.get((st, n), [])
            if cands:
                same = [c for c in cands if cnorm(c["county"]) == cnorm(h["county"])]
                fz = [c for c in cands if same_county(c, h["county"])]
                if same:
                    return same, "name_county"
                if fz:
                    return fz, "name_county"
                if len(cands) == 1:
                    return cands, ("name_city" if not h["county"] else "name_only")
                return cands, "name_ambiguous"
        for t in readings:
            n, sn = norm(t), stem(t)
            for st in sts:
                cc = [c for c in g_by.get((st, sn), []) + g_stem.get((st, n), []) + g_stem.get((st, sn), [])
                      if same_county(c, h["county"])] if (sn or n) else []
                if cc:
                    return cc, "stem_county"
        hc = cnorm(h["county"])
        for st in sts:
            near_c = [cn for cn in counties[st] if cn == hc or (len(hc) >= 3 and
                                                                 difflib.SequenceMatcher(None, cn, hc).ratio() >= 0.7)]
            pool = sorted(set().union(*(by_county[(st, cn)] for cn in near_c))) if near_c else []
            for t in readings:
                for m in difflib.get_close_matches(norm(t), pool, n=3, cutoff=0.85):
                    cc = [c for c in g_by[(st, m)] if same_county(c, h["county"])]
                    if cc:
                        return cc, "fuzzy_county"
        return [], "none"

    rows = []
    anchors = collections.defaultdict(list)   # (year, state) -> trusted town-list headings in book order
    matched = collections.defaultdict(set)    # (year, state) -> gnis ids found
    for spec in a.vols:
        vol, year = spec.split("=")
        f = Path(a.index_dir) / f"{vol}_headings.csv.gz"
        if not f.exists():
            print("missing", f); continue
        for h in csv.DictReader(gzip.open(f, "rt")):
            if h["kind"] not in ("town", "wide") or h["town"] in ("", "?") or h.get("section", "towns") == "banks":
                continue
            sts = ["ND", "SD"] if h["state"] == "DAKOTA" else [ST2.get(h["state"], "")]
            if h["alpha_ok"] == "1":
                anchors[(year, h["state"])].append(dict(h, vol=vol))
            cands, how = match(h, sts)
            # prefer a target place (paper town, then nearest band)
            cands.sort(key=lambda c: (c["gnis_id"] not in paper, int(near.get(c["gnis_id"], {}).get("band", 99))))
            c = cands[0] if cands else None
            if c:
                matched[(year, h["state"])].add(c["gnis_id"])
            nr = near.get(c["gnis_id"]) if c else None
            rows.append(dict(year=year, vol=vol, state=h["state"], dun_town=h["town"], dun_county=h["county"],
                             kind=h["kind"], image=h["image"], side=h["side"], column=h["column"], y=h["y"],
                             last_image=h["last_image"], n_lines=h["n_lines"], alpha_ok=h["alpha_ok"],
                             gnis_id=c["gnis_id"] if c else "", gnis_name=c["name"] if c else "",
                             gnis_county=c["county"] if c else "", match=how,
                             paper_town=int(bool(c and c["gnis_id"] in paper)),
                             band=nr["band"] if nr else "", miles=nr["miles"] if nr else "",
                             nearest_paper_town=nr["nearest_name"] + ", " + nr["nearest_state"] if nr else "",
                             focus=int(bool(nr and nr["focus"] == "1")), prev_heading="", next_heading="", edge=""))
    # interpolated places: target GNIS towns of each indexed state with no heading found
    n_interp = collections.Counter()
    for (year, state), anc in anchors.items():
        if len(anc) < 5:
            continue
        keys = [okey(h["town"]) for h in anc]
        sts = ["ND", "SD"] if state == "DAKOTA" else [ST2.get(state, "")]
        for st in sts:
            for g in near_by_state.get(st, []):
                if g["gnis_id"] in matched[(year, state)]:
                    continue
                k = okey(g["name"])
                i = bisect.bisect_right(keys, k)
                pv, nx = (anc[i - 1] if i else None), (anc[i] if i < len(anc) else None)
                base = pv or nx
                rows.append(dict(year=year, vol=base["vol"], state=state, dun_town="", dun_county="", kind="",
                                 image=base["image"], side=base["side"], column=base["column"],
                                 y=base["y"] if pv else 0, last_image=(nx or pv)["image"] if nx else pv["last_image"],
                                 n_lines="", alpha_ok="", gnis_id=g["gnis_id"], gnis_name=g["name"],
                                 gnis_county=g["county"], match="interpolated",
                                 paper_town=int(g["gnis_id"] in paper), band=g["band"], miles=g["miles"],
                                 nearest_paper_town=g["nearest_name"] + ", " + g["nearest_state"],
                                 focus=int(g["focus"] == "1"), prev_heading=pv["town"] if pv else "",
                                 next_heading=nx["town"] if nx else "",
                                 edge="before_first" if not pv else "after_last" if not nx else ""))
                n_interp[year] += 1
    F = list(rows[0])
    interp = a.interp_out or str(Path(a.out).with_name(Path(a.out).stem + "_interpolated.csv"))
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, F); w.writeheader(); w.writerows(r for r in rows if r["match"] != "interpolated")
    with open(interp, "w", newline="") as fh:
        w = csv.DictWriter(fh, F); w.writeheader(); w.writerows(r for r in rows if r["match"] == "interpolated")
    c = collections.Counter((r["year"], r["match"]) for r in rows)
    for y in sorted({r["year"] for r in rows}):
        rs = [r for r in rows if r["year"] == y]
        hd = [r for r in rs if r["match"] != "interpolated"]
        print(y, len(hd), "headings;", {k[1]: v for k, v in c.items() if k[0] == y and k[1] != "interpolated"},
              "matched", f"{sum(r['gnis_id'] != '' for r in hd) / max(len(hd), 1):.1%};",
              "target (<=30mi) headings:", sum(r["band"] != "" for r in hd), "focus:", sum(r["focus"] == 1 for r in hd),
              "| interpolated targets:", n_interp[y], "focus:", sum(r["focus"] == 1 for r in rs if r["match"] == "interpolated"))


if __name__ == "__main__":
    main()
