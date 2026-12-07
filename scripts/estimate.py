"""Real cost and time to finish local market prices (market_local), from what has been measured.

  python3 scripts/estimate.py [--lanes-dir work/lanes] [--meter-start work/lanes-meter-start.json]

Measured inputs:
  * lane logs (scripts/lanes.py, Claude): API-equivalent dollars, tokens and minutes per issue read by a model;
  * the queue (done/ on queue-state): issues finished per hour by everyone, and the share of issues that need a
    model at all (the feeder finishes issues with no flagged region without one);
  * the usage meter now against --meter-start: weekly-meter points per issue read (this account's plan);
  * the paper screen: issues still expected to be read (queue.py local_market_progress, expected_left).
"""
import argparse, collections, datetime as dt, glob, importlib.util, json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def qmod():
    s = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def lane_stats(d):
    runs = []
    for f in sorted(glob.glob(os.path.join(d, "claude-*.log"))):
        cost = dur = None
        tok = collections.Counter()
        done = set()
        for line in open(f, errors="replace"):
            for m in re.finditer(r"DONE (ML_[A-Za-z0-9_]+):", line):
                done.add(m.group(1))
            if '"type":"result"' not in line.replace(" ", ""):
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            cost, dur = e.get("total_cost_usd"), (e.get("duration_ms") or 0) / 60000
            for k, v in (e.get("usage") or {}).items():
                if isinstance(v, (int, float)):
                    tok[k] += v
        if cost is not None:
            runs.append({"file": os.path.basename(f), "cost": cost, "min": dur, "issues": len(done),
                         "tokens": sum(tok[k] for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                       "cache_creation_input_tokens"))})
    return runs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lanes-dir", default=str(ROOT / "work" / "lanes"))
    ap.add_argument("--meter-start", default=str(ROOT / "work" / "lanes-meter-start.json"))
    ap.add_argument("--hours", type=float, default=2.0, help="window for queue-wide rates")
    a = ap.parse_args()
    q = qmod()
    now = dt.datetime.now(dt.timezone.utc)

    # 1. lanes: cost and time per model-read issue
    runs = lane_stats(a.lanes_dir)
    n_iss = sum(r["issues"] for r in runs)
    cost = sum(r["cost"] for r in runs)
    mins = sum(r["min"] for r in runs)
    print(f"LANES (Claude, headless): {len(runs)} finished lane runs, {n_iss} issues read by a model")
    if n_iss:
        print(f"  API-equivalent cost ${cost / n_iss:.3f} per read issue; {sum(r['tokens'] for r in runs) / n_iss:,.0f} tokens "
              f"per read issue (mostly cached); {mins / n_iss:.1f} lane-minutes per read issue")

    # 2. queue-wide: throughput and the share of issues that need a model
    done = [json.load(open(p)) for p in (q.WT / "done").glob("ML_*.json")]
    recent = [r for r in done if (now - dt.datetime.fromisoformat(r["done_at"])).total_seconds() < a.hours * 3600]
    empty = lambda r: "nothing to read" in (r.get("notes") or "") or r.get("notes", "").startswith("0 regions")
    n_read = sum(1 for r in done if not empty(r) and not r["task_id"].endswith("_R"))
    n_all = sum(1 for r in done if not r["task_id"].endswith("_R"))
    share = n_read / max(n_all, 1)
    by = collections.Counter(r["who"] for r in recent)
    print(f"\nQUEUE: {n_all} market_local issues finished in all, {n_read} of them read by a model "
          f"({100 * share:.0f}%; the rest had no flagged region and cost no model usage)")
    print(f"  last {a.hours:g} h: {len(recent)} issues finished ({len(recent) / a.hours:.0f} an hour) by " +
          ", ".join(f"{w} {n}" for w, n in by.most_common()))

    # 3. usage meter
    try:
        m0 = json.load(open(a.meter_start))
    except Exception:
        m0 = None
    m1 = q.limits_probe()
    mine = [r for r in done if r["who"] == "Claude (owner session)" and m0
            and r["done_at"] >= m0["at"] and not empty(r)]
    if m0 and m1 and m0.get("seven_day") and m1.get("seven_day"):
        rise = m1["seven_day"]["used_pct"] - m0["seven_day"]["used_pct"]
        print(f"\nMETER (this account): weekly {m0['seven_day']['used_pct']}% -> {m1['seven_day']['used_pct']}% "
              f"(+{rise:.1f}) over {len(mine)} read issues since {m0['at'][11:16]} UTC"
              + (f": {rise / len(mine):.3f} weekly points per read issue" if mine else ""))
        ppi = rise / len(mine) if mine and rise > 0 else None
    else:
        ppi = None

    # 4. what is left
    lm = q.local_market_progress(done)
    left = lm.get("expected_left") or 0
    reads_left = left * share
    print(f"\nLEFT (paper screen applied): about {left:,.0f} issues, of which about {reads_left:,.0f} need a model "
          f"({lm.get('expected_note')})")
    if n_iss:
        per = cost / n_iss
        print(f"  API-equivalent cost of the rest: ${reads_left * per:,.0f}")
        lane_hours = reads_left * (mins / n_iss) / 60
        print(f"  reader time: {lane_hours:,.0f} lane-hours; one machine (about 15 issues a minute from the Library of "
              f"Congress, i.e. about {15 * share:.0f} model reads a minute at most) needs at least "
              f"{left / 15 / 60 / 24:,.1f} days running nonstop")
    if ppi:
        print(f"  usage: {reads_left * ppi / 100:,.0f} weeks of this account's plan "
              f"(at {ppi:.3f} weekly points per read issue)")


if __name__ == "__main__":
    main()
