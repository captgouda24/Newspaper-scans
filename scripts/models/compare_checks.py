"""Compare non-Claude readings of market_local issues with Claude's re-reads of the same issues (<id>_R).

  python3 scripts/models/compare_checks.py [--detail]

Issues read by a non-Claude model are marked in checks/ on the queue-state branch (all of a model's first 40, then
1 in 8); Claude sessions are offered <id>_R for each and read it blind. This prints, per model: issues compared, local
price rows in Claude's reading, rows matched exactly, same commodity with a different price, rows missed, extra rows,
and disagreements on whether an issue has a local report. The owner clears a model (models_tested.md) from this.
"""
import argparse, collections, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from market_local_test import rows_of  # noqa: E402

WT = Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))


def queue_view_path(p):
    """A folder inside a queue folder, readable also when that folder is a sparse checkout (scripts/queue_view.py:
    results that are not checked out are read from git); any other folder unchanged."""
    import importlib.util
    name = "newspaper_queue_view"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, Path(__file__).resolve().parents[2] / "scripts" / "queue_view.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name].view_path(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--detail", action="store_true", help="one line per issue")
    a = ap.parse_args()
    WT = queue_view_path(globals()["WT"])
    cd = WT / "checks"
    marks = {p.name: p.read_text().strip() for p in cd.iterdir()} if cd.exists() else {}
    tot = collections.defaultdict(collections.Counter)
    items = sorted(marks.items())
    # both readings of every marked issue in one batch (archived tasks: one archive file at a time)
    fs = [WT / "results" / "market_local" / t / "issue.json" for tid, _ in items for t in (tid, tid + "_R")]
    texts = sys.modules["newspaper_queue_view"].read_texts(fs) if hasattr(WT, "rel") else [
        f.read_text() if f.exists() else None for f in fs]
    for k, (tid, mod) in enumerate(items):
        tot[mod]["marked"] += 1
        t1, t2 = texts[2 * k], texts[2 * k + 1]
        if t1 is None or t2 is None:
            continue
        got, ref = json.loads(t1), json.loads(t2)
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
