#!/usr/bin/env python3
"""Requeue the market_local issues the old feeder finished UNREAD on 2026-12-06/07 ("0 regions: nothing to read",
before the Haiku page screen went in on 2026-12-08) as RESCUE re-reads (<id>_R, params "reread": "rescue"), so they go
through the current feeder: the Haiku page screen (foreign-language papers: every page, no keyword screen) and the
distant filter, then the single-shot reader if a page is flagged. In the panel the re-read replaces the first reading
when it finds local rows (commodities.superseding_rereads); the first reading's done record is never touched.

Why (output/cost_tests/ocr_screen_v2.md, Part 2): a 40-issue Opus audit of these auto-finished issues found a local
market report in 15 (37.5%, 23-54%).

  python3 -I scripts/markets/autofinish_requeue.py list [--snapshot 0dc8ca2e] [--ref origin/queue-state]
      The population exactly as Part 2 (scripts/experiments/ocr_screen_missrate.py, ocr_lib.issues): base market_local
      issues at the snapshot commit whose regions.json has no region and no page without OCR. Each is checked against
      the live queue (--ref): only issues still finished, with no second reading done, claimed or queued and not in
      checks/, are listed. An issue whose second reading (<id>_R) is done but was itself closed unread is listed as
      <id>_R (2026-12-12): `queue` makes its third reading <id>_R_R, a rescue re-read like the others (queue.py
      issue_root, commodities.superseding_rereads weigh it against the reading in use). Writes
      data/markets/rescreen/requeue_autofinish.txt (one id per line, "# skip" lines with the reason for the rest).
  python3 -I scripts/markets/autofinish_requeue.py queue [--dry-run]
      Under the queue lock, on the latest queue-state: makes <id>_R a ready rescue task for every listed id (<id>_R_R
      for a listed <id>_R)
      (crop_requeue.plan / make_rescue: the same mechanism as the crop requeue) and pushes. Idempotent.
"""
import argparse, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import crop_requeue as CR  # noqa: E402

OUT = ROOT / "data" / "markets" / "rescreen" / "requeue_autofinish.txt"
SNAPSHOT = "0dc8ca2e5b31d26e22540d08444f30c25bdd801a"     # the Part 1/2 queue-state snapshot
RES = "results/market_local"


def _cat(ref, paths):
    """{path: parsed JSON or None} for paths at ref (one git cat-file --batch)."""
    data = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"], input=("\n".join(f"{ref}:{p}" for p in paths)
                          + "\n").encode(), capture_output=True).stdout
    out, pos = {}, 0
    for p in paths:
        nl = data.index(b"\n", pos)
        hdr = data[pos:nl].decode().split()
        pos = nl + 1
        if hdr[-1] == "missing":
            out[p] = None
            continue
        n = int(hdr[2])
        try:
            out[p] = json.loads(data[pos:pos + n])
        except ValueError:
            out[p] = None
        pos += n + 1
    return out


def auto_finished(issue_dirs, regions):
    """The base issues (not <id>_R) finished with no model read: regions.json has no region and no page without OCR
    (a missing regions.json counts as empty), as ocr_lib.issues()."""
    out = []
    for d in sorted(issue_dirs):
        if d.endswith("_R"):
            continue
        rg = regions.get(d) or {}
        if not (rg.get("regions") or rg.get("pages_without_ocr")):
            out.append(d)
    return out


def unread(notes):
    """True for a done record's notes that say the issue was closed without any model reading it: "nothing to read"
    from the OCR alone (the old feeder's "0 regions", or a Haiku screen that did not give every page a verdict). An
    issue the Haiku screen saw on every page ("N pages screened, all pages") and found empty was read."""
    n = notes or ""
    return "nothing to read" in n and ("OCR ONLY" in n or "pages screened, all pages" not in n)


def classify(ids, done, claims, tasks, checks, unread_r=frozenset()):
    """([ids to requeue], [(id, skip reason)]) against the live queue's file stems. An issue whose second reading
    (<id>_R) is done but was itself never read (unread_r: the second readings' ids whose notes say so, `unread`) is
    requeued as <id>_R: its THIRD reading <id>_R_R (crop_requeue.plan / make_rescue work on any task id), unless that
    is done, claimed or queued already."""
    keep, skip = [], []
    for i in ids:
        r = i + "_R"
        if i in done and r in done and r in unread_r:
            why = ("third_done" if r + "_R" in done else "third_claimed" if r + "_R" in claims
                   else "third_queued" if r + "_R" in tasks else "check" if r in checks else None)
            (skip.append((i, why)) if why else keep.append(r))
            continue
        why = ("not_done" if i not in done else "second_done" if r in done
               else "second_claimed" if r in claims else "second_queued" if r in tasks
               else "check" if i in checks else None)
        (skip.append((i, why)) if why else keep.append(i))
    return keep, skip


def cmd_list(a):
    dirs = CR._git("ls-tree", "--name-only", f"{a.snapshot}:{RES}").stdout.split()
    regs = _cat(a.snapshot, [f"{RES}/{d}/regions.json" for d in dirs if not d.endswith("_R")])
    ids = auto_finished(dirs, {p.split("/")[2]: v for p, v in regs.items()})
    stems = {d: CR._ls(a.ref, d) for d in ("done", "claims", "tasks/virtual")}
    checks = set(CR._git("ls-tree", "--name-only", f"{a.ref}:checks").stdout.split())
    seconds = [i + "_R" for i in ids if i + "_R" in stems["done"]]
    recs = _cat(a.ref, [f"done/{r}.json" for r in seconds])
    unread_r = {r for r in seconds if unread((recs.get(f"done/{r}.json") or {}).get("notes"))}
    keep, skip = classify(ids, stems["done"], stems["claims"], stems["tasks/virtual"], checks, unread_r)
    head = (f"# market_local issues finished UNREAD by the old feeder on 2026-12-06/07 (\"0 regions: nothing to read\",\n"
            f"# before the Haiku page screen): the Part 2 population of output/cost_tests/ocr_screen_v2.md (queue-state\n"
            f"# {a.snapshot[:10]}: {len(ids)} issues), still finished unread at {a.ref} "
            f"{CR._git('rev-parse', '--short', a.ref).stdout.strip()}. A 40-issue Opus audit found a local\n"
            "# report in 15 of 40. Requeued as rescue re-reads (<id>_R) through the current feeder by\n"
            "# scripts/markets/autofinish_requeue.py queue. A line <id>_R: the issue's second reading was itself\n"
            "# closed unread (\"nothing to read\" on the OCR alone): queued as its THIRD reading <id>_R_R, a rescue too.\n"
            "# '# skip' lines are not requeued: second_done = the issue has a second reading that was read;\n"
            "# third_* = the third reading is done, claimed or queued; check = in checks/.\n")
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(head + "".join(f"{i}\n" for i in keep) + "".join(f"# skip {i}\t{w}\n" for i, w in skip))
    sk = {}
    for _, w in skip:
        sk[w] = sk.get(w, 0) + 1
    print(f"{len(ids)} auto-finished at {a.snapshot[:10]}; {len(keep)} to requeue; skipped {sk}; wrote {a.out}")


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
    msg = (f"queue: {len(todo)} rescue re-reads (<id>_R; <id>_R_R for a second reading closed unread) of market_local "
           "issues finished unread by the old feeder on "
           "2026-12-06/07 (data/markets/rescreen/requeue_autofinish.txt; output/cost_tests/ocr_screen_v2.md Part 2)\n\n"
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
    s.add_argument("--snapshot", default=SNAPSHOT)
    s.add_argument("--ref", default="origin/queue-state")
    s.add_argument("--out", default=str(OUT))
    s = sub.add_parser("queue")
    s.add_argument("--out", default=str(OUT))
    s.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    {"list": cmd_list, "queue": cmd_queue}[a.cmd](a)


if __name__ == "__main__":
    main()
