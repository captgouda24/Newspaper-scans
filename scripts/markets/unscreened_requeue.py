#!/usr/bin/env python3
"""List the market_local first readings of one state that found NO local market report while the Haiku page screen
did not cover every page (no Pillow, failed pages, usage limit, an OCR-only pre-locator, a partial screen), and write
the requeue list scripts/queue.py offers for a second reading (<id>_R, a "rescue": the feeder screens every page
again, on a machine where the screen works; reopened_hits).

Owner, 2026-12-11 (Kansas, read every paper): "I simply can't believe that they would appear then disappear".

  python3 scripts/markets/unscreened_requeue.py --state Kansas [--write]     (QUEUE_WORKTREE: the queue folder)

Skipped: issues with any local report (rows or not), issues screened on every page (regions.json haiku_screen, or
the closed-decade all-page re-screen), issues already on another requeue list or in checks/, and issues with a second
reading done or claimed. --write writes data/markets/rescreen/requeue_<state>_unscreened.txt.
"""
import argparse, collections, importlib.util, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_queue():
    spec = importlib.util.spec_from_file_location("ns_queue_unscr", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    return q


def plan(q, state):
    src = next(s for _, s in q.load_sources() if s.get("type") == "market_local")
    titles = json.loads((q.WT / src["titles"]).read_text())
    lccns = {k for k, v in titles.items() if (v or {}).get("state") == state}
    pfx = src.get("id_prefix", "ML") + "_"
    names = [p.stem for p in (q.WT / "done").glob(pfx + "*.json")]
    have_r = {n[:-2] for n in names if n.endswith("_R")} | \
        {p.stem[:-2] for p in (q.WT / "claims").glob(pfx + "*_R.json")}
    stems = [n for n in names if not n.endswith("_R") and n.split("_")[1] in lccns]
    facts = q.issue_facts(src["type"], stems)
    covered = q.reopened_hits() | q.check_ids()
    cand = [t for t in stems if not facts[t][2] and t not in covered and t not in have_r]
    hk = q.haiku_many(src["type"], cand)
    out = sorted(t for t in cand if not hk[t])
    stats = {"state": state, "first_readings": len(stems), "no_local_report": sum(not facts[t][2] for t in stems),
             "already_covered_or_reread": sum(not facts[t][2] and (t in covered or t in have_r) for t in stems),
             "screened_every_page": sum(bool(hk[t]) for t in cand), "requeue": len(out),
             "by_decade": dict(sorted(collections.Counter(t.split("_")[2][:3] + "0s" for t in out).items()))}
    return out, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    q = load_queue()
    ids, stats = plan(q, a.state)
    print(json.dumps(stats))
    if a.write:
        f = ROOT / "data" / "markets" / "rescreen" / f"requeue_{a.state.lower().replace(' ', '_')}_unscreened.txt"
        head = (f"# market_local first readings in {a.state} with no local market report whose Haiku page screen did "
                "not cover every page (no Pillow, failed pages, usage limit, OCR-only pre-locator); offered for a "
                "second reading (<id>_R, rescue: every page screened again) by scripts/queue.py reopened_hits.\n"
                f"# scripts/markets/unscreened_requeue.py --state {a.state} --write; {json.dumps(stats)}\n")
        f.write_text(head + "".join(t + "\n" for t in ids), encoding="utf-8")
        print(f"wrote {f} ({len(ids)} issues)")


if __name__ == "__main__":
    main()
