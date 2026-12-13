"""Plan, stage and score 25 held-out queue issues without making queue claims."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import re
import subprocess
import sys
from types import SimpleNamespace

import openai_readers as bench

ROOT = bench.nc.ROOT
KIT = ROOT / "work/model_tests/market_local/openai_validation"
PLAN = bench.OUT.with_name("openai_validation_cohort.json")
OUT = bench.OUT.with_name("openai_validation_results.json")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def read(rev, path):
    return json.loads(git("show", f"{rev}:{path}"))


def issue(rev, tid):
    return read(rev, f"results/market_local/{tid}/issue.json")


def rows(report, bucket="local"):
    return [dict(key=bench.nc.norm(w["commodity_text"]) + "|" + bench.nc.norm(w.get("grade_text")),
                 val=bench.nc.norm(w["price_text"]), raw=w["price_text"], bucket=bucket)
            for w in report.get("rows", [])]


def local_rows(doc):
    return [row for r in doc["reports"] if not r.get("distant") for row in rows(r)]


def plan():
    rev = git("rev-parse", "origin/queue-state").strip()
    paths = git("ls-tree", "-r", "--name-only", rev, "results/market_local", "tasks/params").splitlines()
    names = set(paths)
    bins = defaultdict(list)
    candidates = sorted({p.split("/")[-2][:-2] for p in paths if p.endswith("_R/issue.json")})
    random.Random(20261208).shuffle(candidates)
    titles = set()
    for tid in candidates:
        m = re.fullmatch(r"ML_([^_]+)_(18[89]|19[01])\d{5}e\d+", tid)
        if not m or m.group(1) in titles or f"tasks/params/{tid}.json" not in names:
            continue
        if f"results/market_local/{tid}/issue.json" not in names:
            continue
        a, b = (local_rows(issue(rev, key)) for key in (tid, tid + "_R"))
        n = max(len(a), len(b))
        if not n:
            continue
        matches = bench.align(a, b)["matched"]
        if matches / n < .95:
            continue
        bucket = (m.group(2), "small" if n <= 15 else "large")
        if len(bins[bucket]) < 5:
            bins[bucket].append(dict(id=tid, agreement=matches / n, stored_rows=n, stratum=bucket))
            titles.add(m.group(1))
    chosen = []
    while len(chosen) < 25 and any(bins.values()):
        for k in sorted(bins):
            if bins[k] and len(chosen) < 25:
                chosen.append(bins[k].pop(0))
    if len(chosen) < 25:
        raise SystemExit(f"Only {len(chosen)} eligible held-out issues across the date/size strata")
    KIT.mkdir(parents=True, exist_ok=True)
    bench.dump(PLAN, dict(revision=rev, issues=chosen))
    print("Selected", len(chosen), "blinded, paired issues from", rev, flush=True)


def prepare(cohort):
    from prefetch_zooms import prefetch
    failures = []
    for item in cohort["issues"]:
        tid = item["id"]
        d = KIT / tid
        if (d / "zooms.json").exists():
            continue
        (d / "out").mkdir(parents=True, exist_ok=True)
        p = d / "params.json"
        bench.dump(p, read(cohort["revision"], f"tasks/params/{tid}.json"))
        try:
            if not (d / "regions.json").exists():
                subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/prelocate.py"), str(p), str(d)],
                               check=True)
            if prefetch(str(p), str(d)) is None:
                raise RuntimeError("a zoom could not be fetched")
            print("Staged", tid, flush=True)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
            failures.append(tid)
            print(f"Could not stage {tid}: {e}", flush=True)
    if failures:
        raise SystemExit("Retry preparation for: " + ", ".join(failures))


def compare(doc, reply):
    refs = [dict(i=i, page=r["page_seq"], bbox=r["bbox"], place=bench.nc.place(r.get("market_place")),
                 kind="distant" if r.get("distant") else "local")
            for i, r in enumerate(doc["reports"])]
    got, mapped = [], set()
    for report in reply:
        for w in report["rows"]:
            found = bench.nc.map_report(report, refs, w.get("section"))
            kind = "local" if found and found["kind"] == "local" else "nonlocal"
            if kind == "local":
                mapped.add(found["i"])
            got.extend(rows({"rows": [w]}, kind))
    s = bench.align(local_rows(doc), got)
    s["local_reports_without_rows"] = sum(r["kind"] == "local" and r["i"] not in mapped for r in refs)
    return s


def score(cohort, arm):
    per = {}
    for sample in cohort["issues"]:
        tid = sample["id"]
        p = arm / tid / "result.json"
        if not p.exists():
            continue
        r = json.loads(p.read_text())
        if not r["done"]:
            continue
        reply = [] if r["invalid"] else bench.nc.reports_of(r["text"], tid)
        per[tid] = dict(invalid=r["invalid"],
                        by_reading=[compare(issue(cohort["revision"], key), reply) for key in (tid, tid + "_R")])
    keys = ("target", "matched", "differ", "missed", "extra", "nonlocal_rows", "local_reports_without_rows")
    totals = [{k: sum(v["by_reading"][i][k] for v in per.values()) for k in keys} for i in (0, 1)]
    bench.dump(OUT, dict(arm=arm.name, cohort=cohort, completed=len(per),
                         invalid=sum(r["invalid"] for r in per.values()), totals_by_reading=totals, per_issue=per))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("plan")
    sub.add_parser("prepare")
    for action in ("run", "score"):
        arm = sub.add_parser(action)
        arm.add_argument("model")
        arm.add_argument("effort")
        arm.add_argument("structure", choices=["single", "lean"])
        arm.add_argument("--budget", type=float, default=15)
    a = p.parse_args()
    if a.action == "plan":
        plan()
        return
    cohort = json.loads(PLAN.read_text())
    if a.action == "prepare":
        prepare(cohort)
        return
    bench.nc.KIT = KIT
    arm = bench.RUNS / f"validation_{a.model}_{a.effort}_{a.structure}_r1"
    if a.action == "run":
        if not 0 < a.budget <= 15:
            p.error("--budget must be in (0,15]")
        try:
            bench.run(SimpleNamespace(**vars(a), screen=False, only=[r["id"] for r in cohort["issues"]],
                                      rep=1, prefix="validation_", batch_read=True))
        finally:
            score(cohort, arm)
    else:
        score(cohort, arm)


if __name__ == "__main__":
    main()
