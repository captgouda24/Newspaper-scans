#!/usr/bin/env python3
"""Rebuild a Dun task's rows from its stored trace, with the merge rules and row checks as they are in this checkout.
Usage: rebuild_task.py <trace.json.gz> <out dir> [--city-headings city_headings.json] [--running-heads heads.json]
                       [--carry-town NAME] [--carry-city NAME] [--keep-merge]
--running-heads: the heads of the pages (dun_heads.py; a trace made since 2026-12-11 holds its own under running_heads).
--carry-town / --carry-city: in place of what the trace says was carried in (to replay several tasks in a row).
No GPU and no scans are needed: the trace holds what both readers wrote and where every strip was cut. The two readings
are merged again (unless --keep-merge), towns are set from the strip positions, the stretch's city headings and the town
carried in, and scripts/dun/build_rows.py writes rows.csv, check_report.txt and review.csv into <out dir>/<task>.
Run it after changing dun_merge.py, dun_towns.py or build_rows.py to see what the change does to stored results."""
import subprocess, sys
from pathlib import Path

R = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(R / "scripts/smallmodel"))
import dun_trace  # noqa: E402


def rebuild(trace, out, city=None, keep_merge=False, heads=None, carry=None):
    t = dun_trace.load(trace); d = Path(out) / t["task"]; d.mkdir(parents=True, exist_ok=True)
    dun_trace.unpack(trace, d)
    for f in d.glob("*_c?_s?.txt"): f.unlink()                       # the final pipe files are made again
    p = t.get("pipeline", {}); two = (d / "raw_b").is_dir()
    cmd = [sys.executable, str(R / "scripts/smallmodel/dun_pipeline.py"), "--crops", str(d / "crops"), "--out", str(d),
           "--model", p.get("reader_a") or "dun", "--edition", t["edition"], "--loc-id", t["loc_id"], "--skip-ocr",
           "--review-below", str(p.get("review_below", 0.5))]
    if two and not keep_merge: cmd += ["--remerge"]
    if two: cmd += ["--second-model", p.get("reader_b") or "dunb"]
    if t.get("state"): cmd += ["--state", t["state"]]
    if city: cmd += ["--city-headings", str(city)]
    if heads: cmd += ["--running-heads", str(heads)]
    c = carry if carry is not None else (t.get("carry_in") or {})
    if c.get("town"): cmd += ["--carry-town", c["town"]]
    if c.get("city"): cmd += ["--carry-city", c["city"]]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: sys.exit(f"dun_pipeline.py failed: {r.stderr[-600:]}")
    return d, r.stdout


if __name__ == "__main__":
    A = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(A) < 2: sys.exit(__doc__)
    val = lambda n: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else None
    city, heads, ct, cc = val("--city-headings"), val("--running-heads"), val("--carry-town"), val("--carry-city")
    for v in (city, heads, ct, cc):
        if v: A.remove(v)
    d, log = rebuild(A[0], A[1], city, "--keep-merge" in sys.argv, heads, dict(town=ct, city=cc) if (ct or cc) else None)
    print(log.strip().splitlines()[-1] if log.strip() else "", "\n->", d)
