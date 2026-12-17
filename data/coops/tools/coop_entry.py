"""Co-op entry/exit table: one row per farmers' co-operative, with town, county, state, name, year organized, year out
of business, the sources that give them and a confidence level; towns geocoded to GNIS places and flagged when the
project has a newspaper (and local price readings) there. Re-run as more coop_cards tasks are read.

  python3 -I data/coops/tools/coop_entry.py [--results DIR ...] [--out data/coops/coop_entry.csv]

Sources, in order of trust:
  read   coop_cards readings of the NARA T947 card images (queue-state results/coop_cards/<task>/cards.json, or any
         DIR holding */cards.json; a task read twice (<id>_R) keeps the first reading, and the second is only used
         to flag disagreement)
  parse  the regex parse of NARA's OCR of the same cards (data/coops/t947_cards.csv.gz), for cards not read yet
  gdj    Grain Dealers' Journal dateline items that say a co-op was organized at the town
         (data/coops/gdj_coop_items_focus.csv.gz, kw_organized = 1; 1903-1922, 8 focus states)
Columns:
  town, county, state, coop_name, business, year_organized, year_ceased, ceased_between, cause
  source_flags   read / parse / gdj (+ gdj_agree when GDJ's first "organized" item for the town is within one year
                 of the card's organized year, gdj_disagree otherwise)
  confidence     high: read, legible, with an organized year, and GDJ agrees or has no item for the town;
                 medium: read otherwise, or parse whose year GDJ confirms (within a year);
                 low: parse alone, or GDJ alone (a town with an "organized" item and no card)
  gnis_id, lat, lon, county_gnis, place_match (unique / county / ambiguous / none), census_place (incorporated
  place in city_directory_inventory/interim/census_places.csv), paper_town (data/dun_near/paper_towns.csv
  town_key), n_local (local market reports read for that town's papers)
  frame, reel (the card's NARA frame), gdj_first_organized (year), n_gdj_items
"""
import argparse, collections, csv, glob, gzip, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
D = ROOT / "data" / "coops"
FOCUS = {"IA", "KS", "NE", "OH", "MI", "MN", "ND", "SD", "WI", "IL", "IN", "MO"}
ST = {"Iowa": "IA", "Kansas": "KS", "Nebraska": "NE", "Ohio": "OH", "Michigan": "MI", "Minnesota": "MN",
      "North Dakota": "ND", "South Dakota": "SD", "Wisconsin": "WI", "Illinois": "IL", "Indiana": "IN",
      "Missouri": "MO"}
GRAIN_RX = re.compile(r"elev|eltr|grain|equity|exchange|wheat|corn|oats", re.I)


def tnorm(s):
    s = (s or "").lower().strip()
    s = re.sub(r"^(r\.? ?f\.? ?d\.?|rt\.?|route|box)\s*#?\s*\d*,?\s*", "", s)
    s = re.sub(r"\bsaint\b", "st", s)
    s = re.sub(r"\bfort\b", "ft", s)
    s = re.sub(r"\bmount\b", "mt", s)
    s = re.sub(r"\(.*?\)", "", s)
    s = re.sub(r",.*$", "", s)
    return re.sub(r"[^a-z]", "", s)


def cnorm(s):
    return re.sub(r"[^a-z]", "", re.sub(r"\bcounty\b|\bco\.?$", "", (s or "").lower()))


def gazetteer():
    G = collections.defaultdict(list)
    for r in csv.DictReader(gzip.open(ROOT / "data/national/gazetteer_gnis_us.csv.gz", "rt", encoding="utf-8")):
        if r["state"] in FOCUS:
            G[(r["state"], tnorm(r["name"]))].append(r)
    byid = {x["gnis_id"]: x for v in G.values() for x in v}
    for r in csv.DictReader(gzip.open(ROOT / "data/national/gazetteer_gnis_variants.csv.gz", "rt", encoding="utf-8")):
        x = byid.get(r["gnis_id"])
        if x is not None:
            k = (x["state"], tnorm(r["variant"]))
            if x not in G[k]:
                G[k].append(x)
    cen = set()
    for r in csv.DictReader(open(ROOT / "city_directory_inventory/interim/census_places.csv", encoding="utf-8")):
        cen.add((r["state"], tnorm(r["place"])))
        for v in (r.get("variants") or "").split(";"):
            if v.strip():
                cen.add((r["state"], tnorm(v)))
    papers = {}
    for r in csv.DictReader(open(ROOT / "data/dun_near/paper_towns.csv", encoding="utf-8")):
        k = (r["state"], tnorm(r["name"]))
        if k not in papers or int(r["n_local"] or 0) > int(papers[k]["n_local"] or 0):
            papers[k] = r
    return G, cen, papers


def place(G, state, town, county):
    c = G.get((state, tnorm(town))) or []
    if not c:
        return None, "none"
    if len(c) == 1:
        return c[0], "unique"
    cc = [x for x in c if county and cnorm(x["county"]) == cnorm(county)]
    if len(cc) >= 1:
        return cc[0], "county"
    return c[0], "ambiguous"


def readings(dirs):
    """{front frame: card} from cards.json files (first reading of a task wins; _R readings flag disagreements)"""
    first, second = {}, {}
    files = []
    for d in dirs:
        files += glob.glob(os.path.join(d, "**", "cards.json"), recursive=True)
    for f in sorted(files):
        try:
            j = json.load(open(f, encoding="utf-8"))
        except ValueError:
            continue
        rep = str(j.get("task_id", "")).endswith("_R") or "_R/" in f.replace(os.sep, "/")
        for c in j.get("cards") or []:
            fr = (c.get("frames") or [None])[0]
            if not fr or c.get("front") is False:
                continue
            (second if rep else first).setdefault(fr, c)
    for fr, c in second.items():
        if fr not in first:
            first[fr] = c
        else:
            a = first[fr]
            a["_replicate_agrees"] = (a.get("organized_year") == c.get("organized_year")
                                      and a.get("ceased_year") == c.get("ceased_year"))
    return first


def parse_rows():
    """the regex parse (t947_cards.csv.gz), keyed by front frame through the frame index"""
    fr = {}
    p = D / "t947_frames.csv.gz"
    if p.exists():
        for r in csv.DictReader(gzip.open(p, "rt", encoding="utf-8")):
            fr[r["object_id"]] = f"T947-{int(r['reel']):04d}-{int(r['frame']):05d}"
    out = {}
    for r in csv.DictReader(gzip.open(D / "t947_cards.csv.gz", "rt", encoding="utf-8")):
        st = ST.get(r["state"])
        k = fr.get(r["object_id"]) or f"obj{r['object_id']}"
        out[k] = {"name": r["name"], "town": r["town"], "county": r["county"], "state": st or r["state"],
                  "organized_year": int(r["organized_year"]) if r["organized_year"] else None,
                  "ceased_year": int(r["out_year"]) if r["out_year"] else None, "cause": r["out_cause"],
                  "business": ["grain"] if r["grain_flag"] == "1" else [], "enterprise": r["enterprise"]}
    return out


def gdj():
    first, n = {}, collections.Counter()
    for r in csv.DictReader(gzip.open(D / "gdj_coop_items_focus.csv.gz", "rt", encoding="utf-8")):
        k = (r["state"], tnorm(r["town"]))
        n[k] += 1
        if r["kw_organized"] == "1":
            y = int(r["year"])
            first[k] = min(first.get(k, 9999), y)
    return first, n


def _nname(s):
    s = re.sub(r"\b(the|co|company|assn|association|inc|incorporated|ltd)\b\.?", " ", (s or "").lower().replace("&", " and "))
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(coop|co-op|cooperative|co-operative)\b", "cooperative", s))


def merge_continuations(rows):
    """a co-op's second card ("Card 2", more years of sales) is its own front: fold it into the card filmed just
    before it (same state, town and name, within 6 frames of the same reel), keeping the first card's years and taking
    a ceased year only the second has"""
    out = []
    for r in rows:
        p = out[-1] if out else None
        if (p is not None and r["frame"] and p["frame"] and r["reel"] == p["reel"] and r["state"] == p["state"]
                and tnorm(r["town"]) == tnorm(p["town"]) and _nname(r["coop_name"]) == _nname(p["coop_name"])
                and 0 < int(r["frame"][-5:]) - int(p["frame"][-5:]) <= 6):
            for k in ("year_organized", "year_ceased", "ceased_between", "cause", "business"):
                if not p[k] and r[k]:
                    p[k] = r[k]
            if "continuation" not in p["source_flags"]:
                p["source_flags"] += ";continuation"
            continue
        out.append(r)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", nargs="*", default=[])
    ap.add_argument("--out", default=str(D / "coop_entry.csv"))
    ap.add_argument("--all-states", action="store_true", help="keep cards outside the 12 states")
    a = ap.parse_args(argv)
    G, cen, papers = gazetteer()
    R = readings(a.results)
    P = parse_rows()
    gfirst, gn = gdj()
    rows, seen_towns = [], set()
    for fr in sorted(set(R) | set(P)):
        c, src = (R[fr], "read") if fr in R else (P[fr], "parse")
        st = (c.get("state") or "").strip()
        if st not in FOCUS and not a.all_states:
            continue
        town = (c.get("town") or "").strip().rstrip(",")
        oy, cy = c.get("organized_year"), c.get("ceased_year")
        cb = c.get("ceased_between")
        k = (st, tnorm(town))
        pl, how = place(G, st, town, c.get("county"))
        if pl is None and src == "parse" and (c.get("county") or "").strip():
            # NARA's OCR often puts a street address on the town line and the town on the county line
            pl2, how2 = place(G, st, c["county"].strip().rstrip(","), "")
            if pl2 is not None:
                town, pl, how = c["county"].strip().rstrip(","), pl2, "shifted_" + how2
                c = dict(c, county=pl2["county"])
                k = (st, tnorm(town))
        seen_towns.add(k)
        g = gfirst.get(k)
        flags = [src]
        if fr in R and fr in P:
            flags.append("parse")
        if g:
            flags.append("gdj_agree" if oy and abs(g - oy) <= 1 else "gdj_disagree" if oy else "gdj")
        if c.get("_replicate_agrees") is True:
            flags.append("replicate_agrees")
        elif c.get("_replicate_agrees") is False:
            flags.append("replicate_disagrees")
        if src == "read":
            conf = "high" if (oy and c.get("legibility", "good") == "good" and "gdj_disagree" not in flags
                              and "replicate_disagrees" not in flags) else "medium"
        else:
            conf = "medium" if "gdj_agree" in flags else "low"
        bus = c.get("business") or []
        if not bus and GRAIN_RX.search((c.get("name") or "") + " " + (c.get("enterprise") or "")):
            bus = ["grain"]
        pt = papers.get(k)
        rows.append({"town": town, "county": (c.get("county") or "").strip().rstrip(","), "state": st,
                     "coop_name": (c.get("name") or "").strip(), "business": ";".join(bus),
                     "year_organized": oy or "", "year_ceased": cy or "",
                     "ceased_between": "-".join(map(str, cb)) if isinstance(cb, list) else "",
                     "cause": (c.get("cause") or c.get("cause_text") or "").strip()[:120],
                     "source_flags": ";".join(flags), "confidence": conf,
                     "gnis_id": pl["gnis_id"] if pl else "", "lat": pl["lat"] if pl else "",
                     "lon": pl["lon"] if pl else "", "county_gnis": pl["county"] if pl else "", "place_match": how,
                     "census_place": int(k in cen), "paper_town": pt["town_key"] if pt else "",
                     "n_local": pt["n_local"] if pt else "", "frame": fr if fr.startswith("T947") else "",
                     "reel": int(fr[5:9]) if fr.startswith("T947") else "",
                     "gdj_first_organized": g or "", "n_gdj_items": gn.get(k, 0)})
    rows = merge_continuations(rows)
    for k, y in sorted(gfirst.items()):          # GDJ towns with an "organized" item and no card
        if k in seen_towns:
            continue
        st = k[0]
        rows.append({"town": k[1], "county": "", "state": st, "coop_name": "", "business": "grain",
                     "year_organized": y, "year_ceased": "", "ceased_between": "", "cause": "",
                     "source_flags": "gdj", "confidence": "low", "gnis_id": "", "lat": "", "lon": "",
                     "county_gnis": "", "place_match": "", "census_place": int(k in cen),
                     "paper_town": (papers.get(k) or {}).get("town_key", ""), "n_local": (papers.get(k) or {}).get("n_local", ""),
                     "frame": "", "reel": "", "gdj_first_organized": y, "n_gdj_items": gn.get(k, 0)})
    # GDJ-only rows: the town as GDJ spells it, and its GNIS place
    names = {}
    for r in csv.DictReader(gzip.open(D / "gdj_coop_items_focus.csv.gz", "rt", encoding="utf-8")):
        names.setdefault((r["state"], tnorm(r["town"])), r["town"])
    for r in rows:
        if r["source_flags"] == "gdj":
            k = (r["state"], r["town"])
            r["town"] = names.get(k, r["town"])
            pl, how = place(G, r["state"], r["town"], "")
            if pl:
                r.update(gnis_id=pl["gnis_id"], lat=pl["lat"], lon=pl["lon"], county=pl["county"],
                         county_gnis=pl["county"])
            r["place_match"] = how
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    c = collections.Counter((r["source_flags"].split(";")[0], r["confidence"]) for r in rows)
    print(len(rows), "rows;", dict(sorted(c.items())))
    print("place match:", dict(collections.Counter(r["place_match"] for r in rows)))
    return rows


if __name__ == "__main__":
    main()
