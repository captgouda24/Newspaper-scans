"""Compare non-Claude readings of market_local issues with Claude's re-reads of the same issues (<id>_R).

  python3 scripts/models/compare_checks.py [--detail]

Issues read by a non-Claude model are marked in checks/ on the queue-state branch (all of a model's first 40, then
1 in 4); Claude sessions are offered <id>_R for each and read it blind. This prints, per model: issues compared, local
price rows in Claude's reading, rows matched exactly, same commodity with a different price, rows missed, extra rows,
and disagreements on whether an issue has a local report. The owner clears a model (models_tested.md) from this.
"""
import argparse, collections, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from market_local_test import rows_of  # noqa: E402

WT = Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--detail", action="store_true", help="one line per issue")
    a = ap.parse_args()
    cd = WT / "checks"
    marks = {p.name: p.read_text().strip() for p in cd.iterdir()} if cd.exists() else {}
    tot = collections.defaultdict(collections.Counter)
    for tid, mod in sorted(marks.items()):
        tot[mod]["marked"] += 1
        f1 = WT / "results" / "market_local" / tid / "issue.json"
        f2 = WT / "results" / "market_local" / (tid + "_R") / "issue.json"
        if not (f1.exists() and f2.exists()):
            continue
        got, ref = json.load(open(f1)), json.load(open(f2))
        R, G = collections.Counter(rows_of(ref)), collections.Counter(rows_of(got))
        m = sum((R & G).values())
        rc = collections.Counter(k for k, _ in (R - G).elements())
        gc = collections.Counter(k for k, _ in (G - R).elements())
        dif = sum((rc & gc).values())
        t = tot[mod]
        t["issues"] += 1; t["ref_rows"] += sum(R.values()); t["matched"] += m; t["differs"] += dif
        t["missed"] += sum(R.values()) - m - dif; t["extra"] += sum(G.values()) - m - dif
        t["local_disagree"] += (sum(R.values()) > 0) != (sum(G.values()) > 0)
        if a.detail:
            print(f"{mod:30} {tid:30} claude rows {sum(R.values()):3}  matched {m:3}  differs {dif:2}  "
                  f"missed {sum(R.values()) - m - dif:3}  extra {sum(G.values()) - m - dif:3}")
    if not tot:
        print("no non-Claude readings marked for checking yet")
    for mod, t in tot.items():
        n = max(t["ref_rows"], 1)
        print(f"{mod}: {t['issues']} of {t['marked']} marked issues re-read by Claude so far; {t['ref_rows']} local price "
              f"rows in Claude's readings: matched {t['matched']} ({100 * t['matched'] / n:.0f}%), different price "
              f"{t['differs']} ({100 * t['differs'] / n:.0f}%), missed {t['missed']} ({100 * t['missed'] / n:.0f}%), "
              f"extra {t['extra']}; issues where only one found a local report: {t['local_disagree']}.")
    print("Benchmark: two Claude readings agreed on 166 of 167 rows (work/types/market_local.md).")


if __name__ == "__main__":
    main()
