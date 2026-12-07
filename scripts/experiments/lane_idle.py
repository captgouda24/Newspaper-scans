"""Cost ideas #9 (idle readers): turns and tokens lane readers spend polling/waiting for work vs reading.

  python3 -I scripts/experiments/lane_idle.py [--out output/cost_tests/lane_idle.csv]

Read-only. Parses every headless reader transcript (stream-json) under work/lanes/ and work/lanes-archive/**
(one file per lane run; deduplicated by session_id). Each API call (assistant message id) is classed by what it did:
  poll_wait  a `feeder.py next` / `finish --next` whose result had no START block (WAIT / FULL / nothing ready)
  handoff    a `feeder.py next` / `finish` whose result handed over an issue (START) or finished one
  read       Read calls on images / Write of issue.json / fetch of a zoom
  overhead   anything else (reading rule files, refused commands, final summary text, ...)
Tokens per call = input + cache_creation + cache_read + output (as in scripts/estimate.py); "weighted" tokens count
cache reads at 0.1, cache writes at 1.25 and output at 5 (relative API price), so idle calls (almost all cache reads)
are not overstated. Wall time idle = sum of duration of poll_wait tool calls (feeder waits up to 300 s).
"""
import argparse, collections, csv, glob, json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXES = [  # (UTC time of commit, label) for scripts/lanes.py + scripts/markets/feeder.py on 2026-12-07
    ("01:15:39", "82284ebe lanes.py first version"),
    ("01:30:39", "5e0417eb next --one never FULL, requeue dead readers"),
    ("01:38:23", "6c68489c feeder uses bulk OCR regions (no loc.gov lookups)"),
    ("01:43:14", "3854e277 bulk batches under lock, retry missing batches"),
]


def period(t):
    lab = "before 82284ebe"
    for ts, l in FIXES:
        if t >= ts:
            lab = "after " + l
    return lab


def text_of(c):
    cc = c.get("content")
    if isinstance(cc, str):
        return cc
    return " ".join(x.get("text", "") for x in cc or [] if isinstance(x, dict))


def parse(f):
    calls = collections.OrderedDict()   # msg id -> dict
    tool2msg, results, durs = {}, {}, {}
    sid, t0, cost, issues = None, None, None, set()
    for line in open(f, errors="replace"):
        if not line.startswith("{"):
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue
        sid = sid or e.get("session_id")
        t = e.get("type")
        if t == "assistant":
            m = e["message"]
            mid = m.get("id")
            c = calls.setdefault(mid, {"tools": [], "text": "", "usage": {}, "ts": e.get("timestamp")})
            c["usage"] = m.get("usage") or c["usage"]
            t0 = t0 or e.get("timestamp")
            for b in m.get("content", []):
                if b.get("type") == "tool_use":
                    c["tools"].append((b["id"], b["name"], b.get("input", {})))
                    tool2msg[b["id"]] = mid
                elif b.get("type") == "text":
                    c["text"] += b["text"]
        elif t == "user":
            cont = e["message"].get("content")
            for b in cont if isinstance(cont, list) else []:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    results[b["tool_use_id"]] = text_of(b)
                    for m_ in re.finditer(r"START (ML_[A-Za-z0-9_]+)", results[b["tool_use_id"]]):
                        pass
        elif t == "system" and e.get("subtype") == "task_notification":
            durs[e.get("tool_use_id")] = (e.get("duration_ms") or 0) / 1000
        elif t == "result":
            cost = e.get("total_cost_usd")
        for m_ in re.finditer(r"DONE (ML_[A-Za-z0-9_]+):", line):
            issues.add(m_.group(1))
    out = []
    for mid, c in calls.items():
        cls, wait_s = "overhead", 0.0
        for tid, name, inp in c["tools"]:
            cmd = inp.get("command", "") if name == "Bash" else ""
            res = results.get(tid, "")
            if "feeder.py" in cmd and (" next" in cmd or " finish" in cmd):
                if "START " in res or ("finish" in cmd and "--next" not in cmd and "DONE" in res):
                    cls = "handoff"
                elif re.search(r"\bDONE ML_", res) and "--next" in cmd and "START " not in res:
                    # finished one, but nothing handed over: the wait is idle
                    cls = "poll_wait"; wait_s += durs.get(tid, 0)
                else:
                    cls = "poll_wait"; wait_s += durs.get(tid, 0)
            elif name in ("Read", "Write") or "fetch_page_tiles" in cmd:
                cls = "read" if cls == "overhead" else cls
        u = c["usage"]
        raw = sum(u.get(k, 0) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
        w = (u.get("input_tokens", 0) or 0) + 1.25 * (u.get("cache_creation_input_tokens", 0) or 0) + \
            0.1 * (u.get("cache_read_input_tokens", 0) or 0) + 5 * (u.get("output_tokens", 0) or 0)
        out.append({"cls": cls, "tok": raw, "wtok": w, "wait_s": wait_s})
    return sid, t0, cost, issues, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "output" / "cost_tests" / "lane_idle.csv"))
    a = ap.parse_args()
    files = sorted(glob.glob(str(ROOT / "work/lanes/claude-*.log")) + glob.glob(str(ROOT / "work/lanes-archive/**/claude-*.log"), recursive=True))
    seen, runs = set(), []
    for f in files:
        sid, t0, cost, issues, calls = parse(f)
        if not calls or sid in seen:
            continue
        seen.add(sid)
        runs.append({"file": os.path.relpath(f, ROOT), "start": (t0 or "")[11:19], "period": period((t0 or "")[11:19]),
                     "cost": cost, "issues": len(issues), "calls": calls, "finished": cost is not None})
    rows = []
    agg = collections.defaultdict(lambda: collections.Counter())
    for r in runs:
        c = collections.Counter()
        for k in r["calls"]:
            c[k["cls"] + "_n"] += 1; c[k["cls"] + "_tok"] += k["tok"]; c[k["cls"] + "_wtok"] += k["wtok"]
            c["wait_s"] += k["wait_s"]; c["all_n"] += 1; c["all_tok"] += k["tok"]; c["all_wtok"] += k["wtok"]
        c["issues"] = r["issues"]; c["runs"] = 1; c["cost"] = r["cost"] or 0
        r["file"] = r["file"]
        rows.append({"file": r["file"], "start": r["start"], "period": r["period"], "finished": r["finished"], **c})
        agg[r["period"]].update(c); agg["ALL"].update(c); agg["dir " + os.path.dirname(r["file"])].update(c)
        agg["dir+state " + os.path.dirname(r["file"]) + (" finished" if r["finished"] else " still-open")].update(c)
    keys = ["runs", "issues", "all_n", "poll_wait_n", "handoff_n", "read_n", "overhead_n", "all_tok", "poll_wait_tok",
            "poll_wait_wtok", "all_wtok", "wait_s", "cost"]
    print(f"{len(runs)} lane runs ({sum(r['finished'] for r in runs)} finished)")
    for p, c in sorted(agg.items()):
        n = max(c["issues"], 1)
        print(f"\n== {p}\n  runs {c['runs']}, issues read {c['issues']}, API calls {c['all_n']}: poll/wait {c['poll_wait_n']} "
              f"({100 * c['poll_wait_n'] / max(c['all_n'], 1):.0f}%), handoff {c['handoff_n']}, read {c['read_n']}, overhead {c['overhead_n']}")
        print(f"  tokens: all {c['all_tok']:,} ; poll/wait {c['poll_wait_tok']:,} ({100 * c['poll_wait_tok'] / max(c['all_tok'], 1):.0f}% raw, "
              f"{100 * c['poll_wait_wtok'] / max(c['all_wtok'], 1):.0f}% price-weighted); overhead {c['overhead_tok']:,}")
        print(f"  per issue read: poll/wait tokens {c['poll_wait_tok'] / n:,.0f} raw ({c['poll_wait_wtok'] / n:,.0f} weighted), "
              f"overhead {c['overhead_tok'] / n:,.0f}, all {c['all_tok'] / n:,.0f}; idle wall time {c['wait_s'] / 3600:.1f} lane-hours "
              f"({c['wait_s'] / 60 / n:.1f} lane-min per issue); finished-run cost ${c['cost']:.2f}")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    allk = sorted({k for r in rows for k in r})
    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "start", "period", "finished"] + [k for k in allk if k not in ("file", "start", "period", "finished")])
        w.writeheader(); w.writerows(rows)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
