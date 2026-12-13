#!/usr/bin/env python3
"""Reorder the market_local issue index so each paper's SCREEN sample comes first.

A paper either prints a local market report regularly or not at all, and that can change over the years. So each
paper's run is cut into ERAS (calendar decades: ... 1860-69, 1870-79, ... 1920-22). In each paper-era a sample of issues is
read first: a run of 4 consecutive issues for a weekly, every issue of 8 consecutive days for a daily (pick(),
scripts/markets/screen_runs.py). The queue (scripts/queue.py, source option "screen") then:
  * opens the rest of the era as soon as any read issue has a local market report;
  * once the sample is read without one, reads one more run in another season (two if it printed distant markets),
    and skips the rest of the era only if those are empty too.

Usage: python3 scripts/markets/build_local_index.py IN.tsv.gz OUT.tsv.gz [--titles data/raw/ca_titles.csv --states-first "Kansas,..."]
       python3 scripts/markets/build_local_index.py IN.tsv.gz --add-to ~/.newspaper-queue --titles data/raw/ca_titles.csv
              --exclude-cities data/market_cities.csv     (append papers the exclusion rule no longer drops)
       python3 scripts/markets/build_local_index.py --add-to ~/.newspaper-queue --add-years 1690-1869
              --titles data/raw/ca_titles.csv --exclude-cities data/market_cities.csv
              (append every issue of those years from the CA batch manifests, data/raw/_ckpt/batch_manifests:
               the study's years were 1870-1922 until 2026-12-13, now scripts/markets/years.py; add_years)
Adds columns `era` (<lccn>:<decade>) and `screen` (1 = sample issue). Sample issues come first (early decades first,
papers interleaved), then the other issues in their previous order.
"""
import collections, datetime as dt, gzip, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import screen_runs  # noqa: E402
import years as YRS  # noqa: E402

MANIFESTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "raw", "_ckpt",
                         "batch_manifests")


def pick(rows):
    """Choose the era's sample (owner's decision, 2026-12-08; scripts/markets/screen_runs.py): a weekly (fewer than ~4
    issues a week) reads a run of 4 CONSECUTIVE issues; a daily reads every issue in a window of 8 consecutive
    calendar days. The run nearest the era's middle; one issue per date (lowest edition). An era with an empty sample
    reads a second run in another season (queue.py extension_ids) before it is skipped."""
    first = {}
    for r in sorted(rows, key=lambda r: (r["date"], int(r["edition"]))):
        first.setdefault(r["date"], r)
    days = sorted(screen_runs.as_date(d) for d in first)
    run = screen_runs.next_run(days, [])
    return [first[d.isoformat()] for d in run]


def _title_city(title):
    """The first place in a Chronicling America title's parenthesis, lower case: "The American Citizen (Topeka, Kan.)
    1888-1909" -> "topeka"."""
    m = re.search(r"\(([^()]*)\)", title or "")
    if not m:
        return None
    return m.group(1).replace("[", "").replace("]", "").split(";")[0].split(",")[0].strip().lower() or None


def _saint(c):
    return re.sub(r"^st\.? ", "saint ", c)


def excluded_lccns(titles, ex):
    """The papers published in an excluded market city. titles: rows of data/raw/ca_titles.csv (one row per lccn and
    state; `city` lists every place of the title, the same on each row); ex: {(state, city lower case)} of
    data/market_cities.csv with exclude=1. A place is matched on (state, city), with the paper's own place:
      1. if the title has as many places as states, they pair in order (CA lists both in the same order), and the
         paper's place is the one paired with its queue state (the title's last state row, as titles.json has it);
      2. else the place named first in the title's parenthesis, if it is one of its places, in any of its states;
      3. else (neither) any of its places in any of its states (the rule before 2026-12-11).
    Before 2026-12-11 every place was matched against every state (and the state list never paired with the city),
    which dropped e.g. the Woman's Tribune (Beatrice, Neb.: "portland" with its Oregon row), Auttaja (Ironwood, Mich.:
    "saint louis"), Pokrok (Cedar Rapids, Iowa: "chicago") and two Topeka papers that list Kansas City."""
    by = collections.defaultdict(list)
    for r in titles:
        by[r["lccn"]].append(r)
    out = set()
    for l, rs in by.items():
        states = [r["state"] for r in rs]
        cities = [c.strip() for c in (rs[0].get("city") or "").lower().split(";") if c.strip()]
        if not cities:
            continue
        if len(cities) == len(states):
            hit = (states[-1], cities[-1]) in ex
        else:
            tc = _title_city(rs[0].get("title"))
            if tc and _saint(tc) in {_saint(c) for c in cities}:
                hit = any((s, tc) in ex or (s, _saint(tc)) in ex for s in states)
            else:
                hit = any((s, c) in ex for s in states for c in cities)
        if hit:
            out.add(l)
    return out


def load_exclusions(path):
    import csv
    return {(r["state"], r["city"].strip().lower()) for r in csv.DictReader(open(path, encoding="utf-8"))
            if r.get("exclude") == "1"}


def add_missing(a):
    """--add-to WT: append to the queue's market_local index (and its screen index) every issue of the papers the
    exclusion rule (excluded_lccns) no longer drops and that the index lacks, with era, screen (pick) and era_rest set
    as main() sets them. Rows are appended at the end, so no other issue moves. Then run month_sample.py and
    scope_order.py again (they set month_rank and layer)."""
    import csv, json
    from pathlib import Path
    wt = Path(a.add_to)
    src_f = wt / "tasks/sources/markets_local.json"
    src = json.loads(src_f.read_text())
    idx, sidx = wt / src["index"], wt / src["screen_index"]
    y0, y1 = map(int, a.years.split("-"))
    titles = list(csv.DictReader(open(a.titles, encoding="utf-8")))
    drop = excluded_lccns(titles, load_exclusions(a.exclude_cities)) if a.exclude_cities else set()
    with gzip.open(idx, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        have = {l.split("\t", 5)[hdr.index("lccn")] for l in fh}
    new = collections.defaultdict(list)
    with gzip.open(a.inp, "rt") as fh:
        ih = fh.readline().rstrip("\n").split("\t")
        for l in fh:
            r = dict(zip(ih, l.rstrip("\n").split("\t")))
            if y0 <= int(r["date"][:4]) <= y1 and r["lccn"] not in have and r["lccn"] not in drop:
                new[r["lccn"]].append(r)
    rows = [r for rs in new.values() for r in rs]
    eras = collections.defaultdict(list)
    for r in rows:
        r["era"] = f"{r['lccn']}:{int(r['date'][:4]) // 10 * 10}"
        eras[r["era"]].append(r)
    for rs in eras.values():
        sel = {id(x) for x in pick(rs)}
        for r in rs:
            r["screen"] = "1" if id(r) in sel else "0"
            r["era_rest"] = str(len(rs) - len(sel))
    key = lambda r: (r["screen"] != "1", r["era"].split(":")[1] if r["screen"] == "1" else "", r["date"], r["lccn"],
                     r["edition"])
    rows.sort(key=key)
    if rows:
        for path, keep in ((idx, lambda r: True), (sidx, lambda r: r["screen"] == "1")):
            with gzip.open(path, "rt") as fh:
                ph = fh.readline().rstrip("\n").split("\t")
                body = fh.read()
            tmp = path.with_suffix(".tmp.gz")
            with gzip.open(tmp, "wt") as fh:
                fh.write("\t".join(ph) + "\n" + body)
                for r in rows:
                    if keep(r):
                        fh.write("\t".join(r.get(h, "") for h in ph) + "\n")
            os.replace(tmp, path)
    ex = src.get("excluded") or {}
    ex.update(papers=ex.get("papers", 0) - len(new), issues=ex.get("issues", 0) - len(rows),
              rule="excluded_lccns (scripts/markets/build_local_index.py): (state, city) of the paper's own place")
    src.update(excluded=ex, n_issues=src.get("n_issues", 0) + len(rows),
               n_pages=src.get("n_pages", 0) + sum(int(r["n_pages"]) for r in rows),
               n_papers=src.get("n_papers", 0) + len(new), n_eras=src.get("n_eras", 0) + len(eras),
               n_screen=src.get("n_screen", 0) + sum(r["screen"] == "1" for r in rows))
    src_f.write_text(json.dumps(src, indent=1) + "\n")
    print(json.dumps({"added_papers": sorted(new), "added_issues": len(rows), "added_eras": len(eras),
                      "added_screen": sum(r["screen"] == "1" for r in rows)}))


def manifest_issues(mdir, y0, y1):
    """Every Chronicling America issue dated in [y0, y1] from the NDNP batch manifests (scripts/02b_fetch_batch_manifests.py;
    lines lccn, reel, YYYYMMDDEE, n_pages): {(lccn, dateed): row} in the index's columns, one row per issue (the
    latest batch wins, as scripts/ads/tasks/build_issue_index.py does). Issues with an impossible date are left out."""
    import glob
    iss = {}
    for f in sorted(glob.glob(os.path.join(mdir, "*.tsv.gz"))):
        b = os.path.basename(f)[:-7]
        with gzip.open(f, "rt") as fh:
            for line in fh:
                p = line.rstrip("\n").split("\t")
                if len(p) < 4 or len(p[2]) != 10 or not p[2].isdigit() or not y0 <= int(p[2][:4]) <= y1:
                    continue
                k = (p[0], p[2])
                if k not in iss or b > iss[k][0]:
                    iss[k] = (b, p[1], p[3])
    out = {}
    for (l, de), (b, reel, n) in iss.items():
        try:
            d = dt.date(int(de[:4]), int(de[4:6]), int(de[6:8]))
        except ValueError:
            continue
        out[(l, de)] = {"tier": "", "band": "", "level": "", "date": d.isoformat(), "lccn": l,
                        "edition": str(int(de[8:10])), "n_pages": n, "batch": b, "reel": reel, "dateed": de,
                        "dist_mi": ""}
    return out


def add_years(a):
    """--add-to WT --add-years Y0-Y1: append to the queue's market_local index (and its screen index) every issue dated
    Y0-Y1 in the CA batch manifests that the index lacks, of every paper the market-city exclusion keeps, with era,
    screen (pick) and era_rest set as main() sets them (new paper-decades only: Y0-Y1 must lie outside the years the
    index already holds, e.g. 1690-1869 after the old 1870 bound). Rows are appended at the end: no other issue moves.
    Then run month_sample.py, scope_order.py and rail_window.py again (month_rank, layer, rail; notes/rail_window.md).
    Owner, 2026-12-13: "as far back as we can go. We need a before period." Prints a summary; --dry-run writes nothing."""
    import csv, json
    from pathlib import Path
    wt = Path(a.add_to)
    src_f = wt / "tasks/sources/markets_local.json"
    src = json.loads(src_f.read_text())
    idx, sidx = wt / src["index"], wt / src["screen_index"]
    y0, y1 = map(int, a.add_years.split("-"))
    titles = list(csv.DictReader(open(a.titles, encoding="utf-8"))) if a.titles else []
    drop = excluded_lccns(titles, load_exclusions(a.exclude_cities)) if a.exclude_cities else set()
    with gzip.open(idx, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        L, D = hdr.index("lccn"), hdr.index("dateed")
        have, have_eras = set(), set()
        for l in fh:
            f = l.rstrip("\n").split("\t")
            have.add((f[L], f[D]))
            if y0 <= int(f[D][:4]) <= y1:
                have_eras.add(f"{f[L]}:{int(f[D][:4]) // 10 * 10}")
    allr = manifest_issues(a.manifests, y0, y1)
    rows = [r for k, r in sorted(allr.items()) if k not in have and r["lccn"] not in drop]
    n_drop = sum(1 for k, r in allr.items() if k not in have and r["lccn"] in drop)
    eras = collections.defaultdict(list)
    for r in rows:
        r["era"] = f"{r['lccn']}:{int(r['date'][:4]) // 10 * 10}"
        eras[r["era"]].append(r)
    clash = sorted(set(eras) & have_eras)
    if clash:
        raise SystemExit(f"--add-years {a.add_years}: {len(clash)} paper-decades already in the index (e.g. {clash[0]}): "
                         "choose years outside the index's")
    for rs in eras.values():
        sel = {id(x) for x in pick(rs)}
        for r in rs:
            r["screen"] = "1" if id(r) in sel else "0"
            r["era_rest"] = str(len(rs) - len(sel))
    key = lambda r: (r["screen"] != "1", r["era"].split(":")[1] if r["screen"] == "1" else "", r["date"], r["lccn"],
                     r["edition"])
    rows.sort(key=key)
    summary = {"years": a.add_years, "added_issues": len(rows), "added_papers": len({r["lccn"] for r in rows}),
               "new_papers": len({r["lccn"] for r in rows} - {k[0] for k in have}), "added_eras": len(eras),
               "added_screen": sum(r["screen"] == "1" for r in rows), "left_out_market_city_issues": n_drop,
               "by_decade": dict(sorted(collections.Counter(r["era"].split(":")[1] for r in rows).items()))}
    if getattr(a, "dry_run", False):
        print(json.dumps(summary))
        return summary
    if rows:
        for path, keep in ((idx, lambda r: True), (sidx, lambda r: r["screen"] == "1")):
            with gzip.open(path, "rt") as fh:
                ph = fh.readline().rstrip("\n").split("\t")
                body = fh.read()
            tmp = path.with_suffix(".tmp.gz")
            with gzip.open(tmp, "wt") as fh:
                fh.write("\t".join(ph) + "\n" + body)
                for r in rows:
                    if keep(r):
                        fh.write("\t".join(r.get(h, "") for h in ph) + "\n")
            os.replace(tmp, path)
    src.update(n_issues=src.get("n_issues", 0) + len(rows),
               n_pages=src.get("n_pages", 0) + sum(int(r["n_pages"]) for r in rows),
               n_papers=src.get("n_papers", 0) + summary["new_papers"], n_eras=src.get("n_eras", 0) + len(eras),
               n_screen=src.get("n_screen", 0) + summary["added_screen"],
               years=[min(y0, (src.get("years") or [YRS.OLD_YEAR_MIN])[0]), YRS.MARKET_YEAR_MAX],
               description=src.get("description", "").replace(f"{YRS.OLD_YEAR_MIN}-{YRS.MARKET_YEAR_MAX}",
                                                              f"{y0}-{YRS.MARKET_YEAR_MAX}"))
    src_f.write_text(json.dumps(src, indent=1) + "\n")
    print(json.dumps(summary))
    return summary


def main():
    """IN may be the full Chronicling America index; --states-first "A,B,..." puts those states' papers first
    (their samples, then their other issues), then everything else the same way. Writes OUT (all issues, in claim
    order) and OUT with .screen.tsv.gz (the sample issues only, with era_rest = the era's other issues), which the
    queue reads to decide which decades are open."""
    import argparse, csv, json
    ap = argparse.ArgumentParser()
    ap.add_argument("inp", nargs="?"); ap.add_argument("out", nargs="?")
    ap.add_argument("--add-to", default=None, help="queue worktree: append the papers the exclusion rule no longer "
                    "drops to its index instead of writing OUT (add_missing)")
    ap.add_argument("--years", default=YRS.years_arg(), help="the study's years (scripts/markets/years.py); IN must "
                    "hold them (the queue's all-CA index starts in 1850: use --add-years for earlier ones)")
    ap.add_argument("--add-years", default=None, help="with --add-to: append every issue of these years (Y0-Y1) "
                    "from the CA batch manifests that the index lacks (add_years); IN is not read")
    ap.add_argument("--manifests", default=MANIFESTS)
    ap.add_argument("--titles", default=None, help="ca_titles.csv (lccn,state,...) for --states-first")
    ap.add_argument("--states-first", default="")
    ap.add_argument("--exclude-cities", default=None,
                    help="CSV (state,city,...,exclude): papers published in these cities are left out, because their "
                         "market reports are the city's own market, which published price series already cover")
    ap.add_argument("--dry-run", action="store_true", help="with --add-years: print what would be added, write nothing")
    a = ap.parse_args()
    if a.add_to and a.add_years:
        return add_years(a)
    if a.add_to:
        return add_missing(a)
    y0, y1 = map(int, a.years.split("-"))
    first = {x.strip() for x in a.states_first.split(",") if x.strip()}
    titles = list(csv.DictReader(open(a.titles))) if a.titles else []
    state = {r["lccn"]: r["state"] for r in titles}
    drop = excluded_lccns(titles, load_exclusions(a.exclude_cities)) if a.exclude_cities else set()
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
