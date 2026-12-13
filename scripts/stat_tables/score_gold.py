#!/usr/bin/env python3
"""Score a stat_table calibration run against the gold pages (work/gold/stat_table/).

  python3 scripts/stat_tables/score_gold.py --gold work/gold/stat_table --results <folder>

<folder> holds one sub-folder per gold task id (page.json + cells.csv), as for a real task. Each page must pass the
validator; then its non-blank values are matched to the gold's as (row label, value) pairs (labels compared in
lower case, letters and digits only; total rows as "total"), so a value read into the wrong row does not count.
Pass: every page valid, and over all pages at least 97% of the gold pairs found (recall) and at least 97% of the
reader's pairs in the gold (precision). Ends with a JSON line {"pass": ..., ...} (queue.py calibrate-score); exit 0
on a pass, 1 otherwise.
"""
import argparse, collections, csv, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import validate as V  # noqa: E402

MIN_RECALL = 0.97
MIN_PRECISION = 0.97


def pairs(folder):
    rows = list(csv.DictReader((Path(folder) / "cells.csv").read_text(encoding="utf-8-sig").splitlines()))
    out = collections.Counter()
    for r in rows:
        if r["value"] == "":
            continue
        lab = "total" if r["is_total"] == "1" else re.sub(r"[^a-z0-9]", "", r["row_label"].lower())
        x = V._num(r["value"])
        out[(lab, str(x) if x is not None else r["value"])] += 1
    return out


def score(gold, results):
    gold, results = Path(gold), Path(results)
    params = json.loads((gold / "params.json").read_text(encoding="utf-8"))
    per, G, R, M, ok = {}, 0, 0, 0, True
    for P in params["tasks"]:
        tid = P["task_id"]
        f = results / tid
        if not f.is_dir():
            per[tid] = {"error": "no results folder"}
            ok = False
            continue
        errs, _, _ = V.validate_stat_table(f, P)
        if errs:
            per[tid] = {"error": "FIX NEEDED: " + "; ".join(errs[:3])}
            ok = False
            continue
        g, r = pairs(gold / "answers" / tid), pairs(f)
        m = sum((g & r).values())
        G, R, M = G + sum(g.values()), R + sum(r.values()), M + m
        per[tid] = {"gold": sum(g.values()), "read": sum(r.values()), "matched": m,
                    "missing_examples": [list(k) for k in list((g - r).keys())[:5]],
                    "extra_examples": [list(k) for k in list((r - g).keys())[:5]]}
    rec, prec = (M / G if G else 0.0), (M / R if R else 0.0)
    return {"pass": bool(ok and rec >= MIN_RECALL and prec >= MIN_PRECISION), "recall": round(rec, 4),
            "precision": round(prec, 4), "pages": per}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--gold", required=True)
    ap.add_argument("--results", required=True)
    a = ap.parse_args(argv)
    res = score(a.gold, a.results)
    for tid, d in res["pages"].items():
        print(tid, json.dumps(d))
    print(json.dumps(res if len(json.dumps(res)) < 4000 else {k: res[k] for k in ("pass", "recall", "precision")}))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
