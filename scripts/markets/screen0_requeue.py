#!/usr/bin/env python3
"""Requeue Nebraska market_local first readings that the Haiku page screen closed EMPTY on every page ("0 regions after
the Haiku screen (N pages screened, all pages ...): nothing to read (feeder)") as RESCUE re-reads (<id>_R, params
"reread": "rescue", crop_requeue.plan / make_rescue), so they are screened again with the reworded screen prompt.

Why (notes/screen_misses.md, 2026-12-14): in a random sample of 150 such Nebraska issues, 5 held a local price list
and 3-4 more a single local buying price. On Chronicling America pages the screen had seen them and passed over
dealer's, mill's and creamery's price lists ("Poultry Wanted ... we will pay", "Mill prices for feed"): the old screen
prompt told Haiku that store advertisements are not market reports, while the reader rules count them. The reworded
prompt (scripts/markets/haiku_screen.py, same commit) finds them. Portal issues are left out: their misses were on
pages that were never staged (scripts/portal/reading_stage.py keeps only pages with an OCR candidate region), which a
re-screen cannot see.

Which: Chronicling America issues only (not portal titles adv*, unl*, tx*, ok*, ga*, ...), first readings (not _R)
with no local report in the dataset's coverage table, and no second reading done, claimed or queued, nor in checks/.
Tier 1: paper-decades where the paper is known to print a local report (coverage.parquet: any read issue of that
lccn and decade with has_local_report); tier 2: the other issues before 1910. Later issues of papers never seen to
print one are not listed. Listed tier 1 first.

  python3 -I scripts/markets/screen0_requeue.py list --coverage COVERAGE.parquet [--state Nebraska] [--ref origin/queue-state]
      writes data/markets/rescreen/requeue_nebraska_screen0.txt ("<task id> <tier>" lines; "# skip" lines with why)
  python3 -I scripts/markets/screen0_requeue.py queue [--dry-run]
      under the queue lock, on the latest queue-state: makes <id>_R a ready rescue task for every listed id; pushes.
"""
import argparse, collections, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import crop_requeue as CR  # noqa: E402
import limit_screen_requeue as LS  # noqa: E402

OUT = ROOT / "data" / "markets" / "rescreen" / "requeue_nebraska_screen0.txt"
SCREEN_ALL_EMPTY = re.compile(r"^0 regions after the Haiku screen \((\d+) pages screened, all pages")
CA_LCCN = re.compile(r"^(sn\d|\d)")       # Chronicling America LCCNs: sn84020107, 2010270500, 46032385; portal ids start
                                            # with letters (adv, unl, tx, ok, ga, ...)


def screen_all_empty(notes):
    """True for done notes of an issue the Haiku screen saw on every page and called empty (not an OCR-only verdict)."""
    n = notes or ""
    return bool(SCREEN_ALL_EMPTY.search(n)) and int(SCREEN_ALL_EMPTY.search(n).group(1)) > 0 and "OCR ONLY" not in n


def tiers(cov, state, max_year=1910):
    """{task id: tier} for the state's CA first readings without a local report: 1 if the paper-decade has a read issue
    with a local report, 2 if before max_year, else absent."""
    c = cov[(cov.state == state) & cov.read]
    known = set(map(tuple, c[c.has_local_report][["lccn", "decade"]].drop_duplicates().values))
    c = c[~c.has_local_report & c.lccn.astype(str).str.match(CA_LCCN)]
    out = {}
    for t, l, dec, y in c[["issue_id", "lccn", "decade", "year"]].itertuples(index=False):
        if (l, dec) in known:
            out[t] = 1
        elif y < max_year:
            out[t] = 2
    return out


def cmd_list(a):
    import pandas as pd
    cov = pd.read_parquet(a.coverage, columns=["issue_id", "lccn", "state", "decade", "year", "read", "has_local_report"])
    tier = tiers(cov, a.state)
    stems = {d: CR._ls(a.ref, d) for d in ("done", "claims", "tasks/virtual")}
    recs = LS.done_records(a.ref)
    hits = {t: tier[t] for t, d in recs.items() if t in tier and screen_all_empty(d.get("notes"))}
    checks = set(CR._git("ls-tree", "--name-only", f"{a.ref}:checks").stdout.split())
    keep, skip = LS.classify(hits, stems["done"], stems["claims"], stems["tasks/virtual"], checks)
    keep.sort(key=lambda t: (hits[t], t))
    by = collections.Counter((hits[t], t.split("_")[2][:3] + "0s") for t in keep)
    head = (f"# {a.state} market_local first readings (Chronicling America) closed EMPTY by the Haiku page screen on every page,\n"
            "# with no local report in the dataset; requeued as rescue re-reads (<id>_R) to be screened again with the reworded\n"
            "# screen prompt (dealer / mill / creamery price ads count): notes/screen_misses.md. Tier 1: the paper-decade has a\n"
            "# local report; tier 2: other issues before 1910.\n"
            f"# scripts/markets/screen0_requeue.py list at {a.ref} {CR._git('rev-parse', '--short', a.ref).stdout.strip()}: "
            f"{len(hits)} readings; {len(keep)} listed {json.dumps({f'{k[0]}:{k[1]}': v for k, v in sorted(by.items())})}\n"
            "# '# skip' lines are not requeued: next_done / next_claimed / next_queued = a second reading exists; check = in checks/.\n")
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(head + "".join(f"{t} {hits[t]}\n" for t in keep) + "".join(f"# skip {t}\t{w}\n" for t, w in skip))
    print(f"{len(hits)} screen-empty readings in tiers 1-2; {len(keep)} to requeue "
          f"(tier 1 {sum(hits[t] == 1 for t in keep)}, tier 2 {sum(hits[t] == 2 for t in keep)}); "
          f"skipped {dict(collections.Counter(w for _, w in skip))}; wrote {a.out}")


def cmd_queue(a):
    Q = CR._queue()
    lock = Q.take_lock()  # noqa: F841 (held while the file stays open)
    Q.HAVE_LOCK[0] = lock is not None
    Q.ensure_worktree()
    Q.sync()
    ids = [t for t, _ in CR.read_list(a.out)]
    todo, skipped = CR.plan(Q, ids)
    print(f"listed {len(ids)}; to queue {len(todo)}; skipped " + json.dumps({k: len(v) for k, v in skipped.items()}))
    if a.dry_run or not todo:
        return
    paths = []
    for b, t0 in todo:
        paths += CR.make_rescue(Q, b, t0)
    msg = (f"queue: {len(todo)} rescue re-reads (<id>_R) of Nebraska market_local readings the Haiku screen closed empty "
           "on every page, to be screened again with the reworded prompt (data/markets/rescreen/"
           "requeue_nebraska_screen0.txt; notes/screen_misses.md)\n\n"
           "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
           "Claude-Session: https://claude.ai/code/session_017NT9s9DDBX6U6Wx5kcG54W")
    if not Q.push_change(paths, msg):
        Q.sync()
        sys.exit(f"push failed ({Q.LAST_PUSH_KIND or 'conflict or lost races'}); nothing queued. Re-run: it is idempotent.")
    print(f"queued {len(todo)} rescue re-reads; pushed to {Q.BRANCH}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("list")
    s.add_argument("--coverage", required=True, help="the dataset's coverage.parquet (HF market_local/dataset/latest/)")
    s.add_argument("--state", default="Nebraska")
    s.add_argument("--ref", default="origin/queue-state")
    s.add_argument("--out", default=str(OUT))
    s = sub.add_parser("queue")
    s.add_argument("--out", default=str(OUT))
    s.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    {"list": cmd_list, "queue": cmd_queue}[a.cmd](a)


if __name__ == "__main__":
    main()
