#!/usr/bin/env python3
"""Step 1 of the Dun-near-papers workstream: the towns of the market_local papers and every GNIS populated place
within 15 and 30 miles of them. No network.

Inputs
  --index    queue-state:tasks/sources/index_markets_local.tsv.gz (the market_local paper-decade index; lccn, date)
  --found    market_found.csv from scripts/dun_near/market_found.py (which read issues had a local report)
  --gnis     claude/maps:data/national/gazetteer_gnis_us.csv.gz (USGS GNIS populated places)
  data/raw/ca_titles.csv (LoC place of publication: city, county, lat, lon), data/ref/ca_title_coord_fixes.csv
Outputs (in --out)
  paper_towns.csv      one row per paper town (a GNIS place, or the LoC point when no GNIS match)
  paper_titles.csv     one row per paper (lccn) with its town, decades and market_local status
  near_towns.csv.gz    every GNIS populated place within 30 miles of a paper town: nearest paper town, miles, band
                       (0 = the paper town itself, 15 = within 15 miles, 30 = 15-30 miles), and how many paper towns
                       are within 30 miles
"""
import argparse, collections, csv, gzip, math, re
from pathlib import Path
import numpy as np

R = Path(__file__).resolve().parents[2]
FOCUS = {"Kansas", "Nebraska", "Iowa", "Ohio", "Michigan"}
AB = dict(Alabama="AL", Arizona="AZ", Arkansas="AR", California="CA", Colorado="CO", Connecticut="CT", Delaware="DE",
          Florida="FL", Georgia="GA", Idaho="ID", Illinois="IL", Indiana="IN", Iowa="IA", Kansas="KS", Kentucky="KY",
          Louisiana="LA", Maine="ME", Maryland="MD", Massachusetts="MA", Michigan="MI", Minnesota="MN",
          Mississippi="MS", Missouri="MO", Montana="MT", Nebraska="NE", Nevada="NV", Oklahoma="OK", Ohio="OH",
          Oregon="OR", Pennsylvania="PA", Tennessee="TN", Texas="TX", Utah="UT", Vermont="VT", Virginia="VA",
          Washington="WA", Wisconsin="WI", Wyoming="WY", Alaska="AK", Hawaii="HI")
AB.update({"New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
           "North Dakota": "ND", "South Carolina": "SC", "South Dakota": "SD", "Rhode Island": "RI",
           "West Virginia": "WV", "District of Columbia": "DC", "Puerto Rico": "PR", "Virgin Islands": "VI"})
EARTH_MI = 3958.8


def norm(s):
    s = (s or "").lower().replace("saint ", "st ").replace("sainte ", "ste ").replace("fort ", "ft ")
    s = re.sub(r"^mount ", "mt ", s)
    return re.sub(r"[^a-z]", "", s)


def miles(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_MI * np.arcsin(np.sqrt(np.minimum(a, 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True); ap.add_argument("--found", required=True)
    ap.add_argument("--gnis", required=True); ap.add_argument("--out", default=str(R / "data/dun_near"))
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    # papers in the market_local index: issues and decades
    pap = collections.defaultdict(lambda: dict(n=0, dec=collections.Counter(), screen=0))
    with gzip.open(a.index, "rt") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            p = pap[r["lccn"]]; p["n"] += 1; p["dec"][r["date"][:3] + "0"] += 1
            p["screen"] += r.get("screen") == "1"
    found = collections.defaultdict(lambda: collections.Counter())
    for r in csv.DictReader(open(a.found)):
        k = found[r["lccn"]]; k["read"] += 1; k["local"] += int(r["local"]); k["distant"] += int(r["distant_only"])
        if r["local"] == "1":
            k["dec_" + r["date"][:3] + "0"] += 1
    titles = {r["lccn"]: r for r in csv.DictReader(open(R / "data/raw/ca_titles.csv"))}
    for r in csv.DictReader(open(R / "data/ref/ca_title_coord_fixes.csv")):
        if r["lccn"] in titles:
            titles[r["lccn"]].update(lat=r["lat"], lon=r["lon"], city=r["town"].lower(), county=r["county"].lower())

    # GNIS
    g = list(csv.DictReader(gzip.open(a.gnis, "rt")))
    glat = np.array([float(x["lat"]) for x in g]); glon = np.array([float(x["lon"]) for x in g])
    byname = collections.defaultdict(list)
    for i, x in enumerate(g):
        byname[(x["state"], norm(x["name"]))].append(i)

    towns, prow = {}, []
    for lccn, p in pap.items():
        t = titles.get(lccn)
        if not t:
            prow.append(dict(lccn=lccn, match="no_title")); continue
        st = AB.get(t["state"], t["state"])
        cities = [c.strip() for c in re.split(r"[;|]", t["city"]) if c.strip()] or [""]
        city = cities[0]
        lat = float(t["lat"]) if t["lat"] else None; lon = float(t["lon"]) if t["lon"] else None
        cand = byname.get((st, norm(city)), [])
        how = ""
        if cand:
            same_cty = [i for i in cand if norm(g[i]["county"]) == norm(t["county"])]
            pool = same_cty or cand
            if lat is not None:
                d = miles(lat, lon, glat[pool], glon[pool]); j = int(np.argmin(d)); gi = pool[j]
                how = "gnis_name_county" if same_cty else ("gnis_name_near" if d[j] < 40 else "gnis_name_far")
            else:
                gi = pool[0]; how = "gnis_name_county" if same_cty else "gnis_name"
            key = ("g", gi)
            towns.setdefault(key, dict(town_key=f"G{g[gi]['gnis_id']}", name=g[gi]["name"], state=st,
                                       county=g[gi]["county"], lat=glat[gi], lon=glon[gi], gnis_id=g[gi]["gnis_id"],
                                       match=how))
        elif lat is not None:
            how = "loc_point"
            key = ("l", st, norm(city))
            towns.setdefault(key, dict(town_key=f"L{st}_{norm(city)}", name=city.title(), state=st,
                                       county=t["county"].title(), lat=lat, lon=lon, gnis_id="", match=how))
        else:
            prow.append(dict(lccn=lccn, match="no_point")); continue
        T = towns[key]; T.setdefault("lccns", []).append(lccn)
        fd = found.get(lccn, collections.Counter())
        decs = sorted(p["dec"])
        prow.append(dict(lccn=lccn, title=t["title"], state=st, city=city, town_key=T["town_key"], match=how,
                         n_issues=p["n"], decades=" ".join(decs), n_screen=p["screen"], n_read=fd["read"],
                         n_local=fd["local"], n_distant_only=fd["distant"],
                         local_decades=" ".join(sorted(k[4:] for k in fd if k.startswith("dec_"))),
                         focus=int(t["state"] in FOCUS)))
    pt = {r["lccn"]: r for r in prow if "town_key" in r}
    trows = []
    for T in towns.values():
        ps = [pt[l] for l in T["lccns"]]
        decs = sorted({d for p in ps for d in p["decades"].split()})
        ldecs = sorted({d for p in ps for d in p["local_decades"].split()})
        n_read = sum(p["n_read"] for p in ps); n_local = sum(p["n_local"] for p in ps)
        status = "local_found" if n_local else ("read_none_yet" if n_read else "unread")
        trows.append(dict(T, lat=round(float(T["lat"]), 5), lon=round(float(T["lon"]), 5), n_papers=len(ps),
                          lccns=" ".join(T["lccns"]), decades=" ".join(decs), n_issues=sum(p["n_issues"] for p in ps),
                          n_read=n_read, n_local=n_local, local_decades=" ".join(ldecs), market_status=status,
                          focus=int(any(p["focus"] for p in ps))))
    trows.sort(key=lambda r: (r["state"], r["name"]))
    tf = ["town_key", "name", "state", "county", "lat", "lon", "gnis_id", "match", "focus", "n_papers", "lccns",
          "decades", "n_issues", "n_read", "n_local", "local_decades", "market_status"]
    with open(out / "paper_towns.csv", "w", newline="") as f:
        w = csv.DictWriter(f, tf); w.writeheader(); w.writerows(trows)
    pf = ["lccn", "title", "state", "city", "town_key", "match", "focus", "n_issues", "decades", "n_screen", "n_read",
          "n_local", "n_distant_only", "local_decades"]
    with open(out / "paper_titles.csv", "w", newline="") as f:
        w = csv.DictWriter(f, pf, extrasaction="ignore"); w.writeheader(); w.writerows(sorted(prow, key=lambda r: r["lccn"]))

    # neighbours: every GNIS place within 30 miles of a paper town
    plat = np.array([t["lat"] for t in trows]); plon = np.array([t["lon"] for t in trows])
    self_g = {t["gnis_id"] for t in trows if t["gnis_id"]}
    cell = lambda la, lo: (int(math.floor(la / 0.5)), int(math.floor(lo / 0.5)))
    grid = collections.defaultdict(list)
    for j, (la, lo) in enumerate(zip(plat, plon)):
        grid[cell(la, lo)].append(j)
    nrows = []
    for i, x in enumerate(g):
        ci, cj = cell(glat[i], glon[i])
        js = [j for di in (-1, 0, 1) for dj in (-1, 0, 1) for j in grid.get((ci + di, cj + dj), [])]
        if not js:
            continue
        d = miles(glat[i], glon[i], plat[js], plon[js])
        ok = d <= 30
        if not ok.any():
            continue
        k = int(np.argmin(d)); near = trows[js[k]]
        band = 0 if x["gnis_id"] in self_g else (15 if d[k] <= 15 else 30)
        nrows.append(dict(gnis_id=x["gnis_id"], name=x["name"], state=x["state"], county=x["county"],
                          lat=round(glat[i], 5), lon=round(glon[i], 5), band=band, nearest_paper_town=near["town_key"],
                          nearest_name=near["name"], nearest_state=near["state"], miles=round(float(d[k]), 1),
                          n_paper_towns_30mi=int(ok.sum()), n_paper_towns_15mi=int((d <= 15).sum()),
                          focus=int(near["focus"] or any(trows[js[q]]["focus"] for q in np.where(ok)[0]))))
    nf = list(nrows[0])
    with gzip.open(out / "near_towns.csv.gz", "wt", newline="") as f:
        w = csv.DictWriter(f, nf); w.writeheader(); w.writerows(nrows)
    c = collections.Counter((r["band"], r["focus"]) for r in nrows)
    print(f"papers {len(pap)}, paper towns {len(trows)} (focus {sum(t['focus'] for t in trows)}), "
          f"local found {sum(t['market_status'] == 'local_found' for t in trows)}; GNIS places: "
          f"self {c[(0,0)]+c[(0,1)]}, <=15mi {c[(15,0)]+c[(15,1)]}, 15-30mi {c[(30,0)]+c[(30,1)]}; "
          f"focus <=15 {c[(15,1)]}, focus 15-30 {c[(30,1)]}")


if __name__ == "__main__":
    main()
