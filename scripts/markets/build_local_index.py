#!/usr/bin/env python3
"""Reorder the market_local issue index so each paper's SCREEN sample comes first.

A paper either prints a local market report regularly or not at all, and that can change over the years. So each
paper's run is cut into ERAS (calendar decades: 1870-79, 1880-89, ... 1920-22). In each paper-era a sample of issues is
read first: every season, different years, and, for a paper printed on several weekdays, different weekdays
(4 issues for a weekly, up to 7 for a daily). The queue (scripts/queue.py, source option "screen") then:
  * opens the rest of the era as soon as any sample issue has a local market report;
  * skips the rest of the era for good once every sample issue is read and none has one.

Usage: python3 scripts/markets/build_local_index.py IN.tsv.gz OUT.tsv.gz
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
    src, dst = sys.argv[1], sys.argv[2]
    with gzip.open(src, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, l.rstrip("\n").split("\t"))) for l in fh]
    hdr = [h for h in hdr if h not in ("era", "screen")]
    eras = collections.defaultdict(list)
    for r in rows:
        r["era"] = f"{r['lccn']}:{int(r['date'][:4]) // 10 * 10}"
        eras[r["era"]].append(r)
    screen_ids = set()
    for e, rs in eras.items():
        for r in pick(rs):
            screen_ids.add(id(r))
    for r in rows:
        r["screen"] = "1" if id(r) in screen_ids else "0"
    scr = sorted((r for r in rows if r["screen"] == "1"), key=lambda r: (r["era"].split(":")[1], r["date"], r["lccn"]))
    rest = [r for r in rows if r["screen"] == "0"]
    with gzip.open(dst, "wt") as fh:
        fh.write("\t".join(hdr + ["era", "screen"]) + "\n")
        for r in scr + rest:
            fh.write("\t".join(r[h] for h in hdr + ["era", "screen"]) + "\n")
    n_pap = len({r["lccn"] for r in rows})
    print(f"{len(rows)} issues, {n_pap} papers, {len(eras)} paper-eras; screen sample {len(scr)} issues "
          f"({100 * len(scr) / len(rows):.1f}%), {len(rest)} gated behind it")


if __name__ == "__main__":
    main()
