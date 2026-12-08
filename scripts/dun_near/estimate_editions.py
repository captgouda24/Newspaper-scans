#!/usr/bin/env python3
"""Pages and cost of reading the target towns of chosen states in every located edition (editions_ks_ne_ia.csv from
locate_states.py), with the town-strip method plus full pages for the cities.

Per volume: book_index.py on the located image range, map_towns.py (GNIS bands), then per state: page sides of the
state's town list, target towns (<= --band miles), town_crops.py --dry-run (share of the text area in strips; no LoC
request) and city_sides.py (sides read in full). Cost = strip share x sides x USD/side + city sides x USD/side, where
USD/side is $0.55 for 1900-24 spreads and $0.40 for pre-1900 pages (pilot, list prices).

  python3 scripts/dun_near/estimate_editions.py data/dun_near/editions_ks_ne_ia.csv LINES_DIR WORK_DIR \
      --gnis gazetteer_gnis_us.csv.gz --out output/dun_near/edition_costs.csv
"""
import argparse, csv, glob, re, subprocess, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent; R = HERE.parents[1]


def run(args):
    p = subprocess.run([sys.executable] + [str(x) for x in args], capture_output=True, text=True)
    return p.stdout + p.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("editions"); ap.add_argument("lines"); ap.add_argument("work")
    ap.add_argument("--gnis", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--bands", nargs="+", default=["0", "15"])
    a = ap.parse_args()
    W = Path(a.work); W.mkdir(parents=True, exist_ok=True)
    ed = defaultdict(list)
    for r in csv.DictReader(open(a.editions)):
        if r["first"]:
            ed[(r["year"], r["edition"], r["vol"])].append(r)
    pop_idx = sorted(glob.glob(str(R / "data/dun_near/book_index/*_headings.csv.gz")))
    out = []
    done = set()
    if Path(a.out).exists():
        out = list(csv.DictReader(open(a.out))); done = {(o["vol"], o["state"]) for o in out}
    for (yr, edn, vol), rs in sorted(ed.items()):
        if all((vol, r["state"]) in done for r in rs):
            continue
        d = W / vol; d.mkdir(exist_ok=True)
        f0, f1 = min(int(r["first"]) for r in rs), max(int(r["last"]) for r in rs)
        if not (d / f"{vol}_headings.csv.gz").exists():
            run([HERE / "book_index.py", vol, a.lines, d, "--first", f0, "--last", f1])
        if not (d / "town_pages.csv").exists():
            run([HERE / "map_towns.py", "--index-dir", d, "--out", d / "town_pages.csv", "--gnis", a.gnis, f"{vol}={yr}"])
        pages = list(csv.DictReader(open(d / f"{vol}_pages.csv"))) if (d / f"{vol}_pages.csv").exists() else []
        spread = yr >= "1900"
        usd = 0.55 if spread else 0.40
        for r in rs:
            st = r["state"]
            sides = sorted({(int(p["image"]), p["side"]) for p in pages if p["state"] == st})
            if not sides:
                out.append(dict(year=yr, edition=edn, vol=vol, state=st, sides=0, target_towns="", strip_share="",
                                city_sides="", usd_full="", usd_plan="", note="state not found in the index"))
                continue
            imgs = sorted({i for i, _ in sides})
            txt = run([HERE / "town_crops.py", vol, "--images"] + imgs + ["--town-pages", d / "town_pages.csv",
                       "--index", d, "--lines", a.lines, "--out", d / f"dry_{st}" / "crops", "--states", st, "--dry-run",
                       "--bands"] + a.bands)
            m = re.search(r"strip area (\d+)%", txt); share = int(m.group(1)) / 100 if m else None
            m = re.search(r": (\d+) target towns", txt); nt = int(m.group(1)) if m else 0
            cs = d / f"city_sides_{st}.csv"
            run([HERE / "city_sides.py", "--state", st, "--names", d / f"dry_{st}" / "target_names.csv",
                 "--edition", f"{vol}={d / f'{vol}_headings.csv.gz'}", "--pop-index"] + pop_idx + ["--out", cs])
            ncity = len({(c["image"], c["side"]) for c in csv.DictReader(open(cs))}) if cs.exists() else 0
            plan = (share or 0) * (len(sides) - ncity) * usd + ncity * usd
            out.append(dict(year=yr, edition=edn, vol=vol, state=st, sides=len(sides), target_towns=nt,
                            strip_share=share if share is not None else "", city_sides=ncity,
                            usd_full=round(len(sides) * usd, 2), usd_plan=round(plan, 2), note=""))
            print(yr, vol, st, len(sides), "sides,", nt, "targets, strips", share, "city sides", ncity, f"plan ${plan:.2f}", flush=True)
        with open(a.out, "w", newline="") as fh:
            w = csv.DictWriter(fh, list(out[0])); w.writeheader(); w.writerows(out)


if __name__ == "__main__":
    main()
