#!/usr/bin/env python3
"""Reorder the market_local issue index so each paper's SCREEN sample comes first.

A paper either prints a local market report regularly or not at all, and that can change over the years. So each
paper's run is cut into ERAS (calendar decades: 1870-79, 1880-89, ... 1920-22). In each paper-era a sample of issues is
read first: every season, different years, and, for a paper printed on several weekdays, different weekdays
(4 issues for a weekly, up to 7 for a daily). The queue (scripts/queue.py, source option "screen") then:
  * opens the rest of the era as soon as any sample issue has a local market report;
  * skips the rest of the era for good once every sample issue is read and none has one.

Usage: python3 scripts/markets/build_local_index.py IN.tsv.gz OUT.tsv.gz [--titles data/raw/ca_titles.csv --states-first "Kansas,..."]
Adds columns `era` (<lccn>:<decade>) and `screen` (1 = sample issue). Sample issues come first (early decades first,
papers interleaved), then the other issues in their previous order.
"""
import collections, datetime as dt, gzip, sys


def season(m):
    return {12: 0, 1: 0, 2: 0, 3: 1, 4: 1, 5: 1, 6: 2, 7: 2, 8: 2, 9: 3, 10: 3, 11: 3}[m]


def pick(rows):
    """Choose the era's sample: cover every season, then every weekday the paper uses (up to 7 issues),
    preferring years and months not yet used."""
    days = {dt.date.fromisoformat(r["date"]).weekday() for r in rows}
    k = min(len(rows), max(4, min(7, len(days))))
    chosen, seas, wds, yrs = [], set(), set(), collections.Counter()
    pool = list(rows)
    while len(chosen) < k and pool:
        def score(r):
            d = dt.date.fromisoformat(r["date"])
            return ((season(d.month) not in seas) * 4 + (d.weekday() not in wds) * 2 - yrs[d.year] * 1.5,
                    -abs(d.year - 1870) % 7, r["date"])   # deterministic tie-break
        best = max(pool, key=score)
        d = dt.date.fromisoformat(best["date"])
        chosen.append(best); pool.remove(best)
        seas.add(season(d.month)); wds.add(d.weekday()); yrs[d.year] += 1
    return chosen


def main():
    """IN may be the full Chronicling America index; --states-first "A,B,..." puts those states' papers first
    (their samples, then their other issues), then everything else the same way. Writes OUT (all issues, in claim
    order) and OUT with .screen.tsv.gz (the sample issues only, with era_rest = the era's other issues), which the
    queue reads to decide which decades are open."""
    import argparse, csv, json
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--years", default="1870-1922")
    ap.add_argument("--titles", default=None, help="ca_titles.csv (lccn,state,...) for --states-first")
    ap.add_argument("--states-first", default="")
    ap.add_argument("--exclude-cities", default=None,
                    help="CSV (state,city,...,exclude): papers published in these cities are left out, because their "
                         "market reports are the city's own market, which published price series already cover")
    a = ap.parse_args()
    y0, y1 = map(int, a.years.split("-"))
    first = {x.strip() for x in a.states_first.split(",") if x.strip()}
    titles = list(csv.DictReader(open(a.titles))) if a.titles else []
    state = {r["lccn"]: r["state"] for r in titles}
    drop = set()
    if a.exclude_cities:
        ex = {(r["state"], r["city"].strip().lower()) for r in csv.DictReader(open(a.exclude_cities)) if r.get("exclude") == "1"}
        drop = {r["lccn"] for r in titles if any((r["state"], c.strip()) in ex for c in r["city"].lower().split(";"))}
    with gzip.open(a.inp, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows, dropped = [], collections.Counter()
        for l in fh:
            r = dict(zip(hdr, l.rstrip("\n").split("\t")))
            if y0 <= int(r["date"][:4]) <= y1:
                if r["lccn"] in drop:
                    dropped[r["lccn"]] += 1
                    continue
                rows.append(r)
    hdr = [h for h in hdr if h not in ("era", "screen", "era_rest")]
    eras = collections.defaultdict(list)
    for r in rows:
        r["era"] = f"{r['lccn']}:{int(r['date'][:4]) // 10 * 10}"
        eras[r["era"]].append(r)
    for e, rs in eras.items():
        sel = {id(x) for x in pick(rs)}
        for r in rs:
            r["screen"] = "1" if id(r) in sel else "0"
        n_rest = len(rs) - len(sel)
        for r in rs:
            r["era_rest"] = str(n_rest)
    grp = lambda r: 0 if (not first or state.get(r["lccn"]) in first) else 1
    key_s = lambda r: (grp(r), 0, r["era"].split(":")[1], r["date"], r["lccn"])
    key_r = lambda r: (grp(r), 1, r["date"], r["lccn"], r["edition"])
    order = sorted(rows, key=lambda r: key_s(r) if r["screen"] == "1" else key_r(r))
    cols = hdr + ["era", "screen", "era_rest"]
    with gzip.open(a.out, "wt") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in order:
            fh.write("\t".join(r[h] for h in cols) + "\n")
    sout = a.out.replace(".tsv.gz", ".screen.tsv.gz")
    with gzip.open(sout, "wt") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in order:
            if r["screen"] == "1":
                fh.write("\t".join(r[h] for h in cols) + "\n")
    n_scr = sum(r["screen"] == "1" for r in rows)
    g0 = [r for r in rows if grp(r) == 0]
    summary = {"excluded_papers": len(dropped), "excluded_issues": sum(dropped.values()), "n_tasks": len(rows), "n_issues": len(rows), "n_pages": sum(int(r["n_pages"]) for r in rows),
               "n_papers": len({r["lccn"] for r in rows}), "n_eras": len(eras), "n_screen": n_scr,
               "first_group": {"states": sorted(first), "issues": len(g0), "papers": len({r["lccn"] for r in g0}),
                               "screen": sum(r["screen"] == "1" for r in g0)}}
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
