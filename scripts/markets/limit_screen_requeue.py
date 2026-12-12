#!/usr/bin/env python3
"""Requeue the market_local readings closed EMPTY on the OCR alone while the claude account behind the Haiku page screen
was stopped: its usage limit ("You've hit your 5-hour limit", "session limit", "weekly limit") or a dead login
("Failed to authenticate: OAuth session expired"). The feeder did that until 2026-12-12 (it now releases such issues
and pauses: feeder.account_screen_failure); the done notes say "nothing to read (feeder); OCR ONLY on N pages: Haiku
screen failed (claude error (success): You've hit your ...)". Each is requeued as a RESCUE re-read of the next
reading: <id>_R for a first reading, <id>_R_R for a second reading closed that way (crop_requeue.plan / make_rescue,
"reread": "rescue"; queue.py issue_root; commodities.superseding_rereads).

Why: an OCR-only empty verdict held a local report in about 22% of the issues where the screen worked
(failed_screen_requeue.py, "rescue_rate"), and these issues had the screen on every other day.

  python3 -I scripts/markets/limit_screen_requeue.py list [--ref origin/queue-state]
      Reads every done record at the ref (one git cat-file --batch, by blob id) and writes
      data/markets/rescreen/requeue_screen_limit.txt: one task id per line (the reading to re-read), "# skip" lines
      with the reason for the rest (next reading already done, claimed or queued; in checks/).
  python3 -I scripts/markets/limit_screen_requeue.py queue [--dry-run]
      Under the queue lock, on the latest queue-state: makes <id>_R a ready rescue task for every listed id and pushes
      (idempotent; the same mechanism as autofinish_requeue.py and crop_requeue.py).
"""
import argparse, collections, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import crop_requeue as CR  # noqa: E402
import haiku_screen  # noqa: E402

OUT = ROOT / "data" / "markets" / "rescreen" / "requeue_screen_limit.txt"
REASON_RE = re.compile(r"Haiku screen failed \((.*)\)", re.S)


def limit_empty(notes):
    """True for done notes of an issue closed as empty on the OCR alone because the account stopped the screen."""
    n = notes or ""
    m = REASON_RE.search(n)
    return "nothing to read" in n and "OCR ONLY" in n and bool(m) and haiku_screen.account_failure(m.group(1))


def classify(tids, done, claims, tasks, checks):
    """([task ids to re-read], [(task id, skip reason)])"""
    keep, skip = [], []
    for t in sorted(tids):
        r = t + "_R"
        why = ("next_done" if r in done else "next_claimed" if r in claims else "next_queued" if r in tasks
               else "check" if t in checks else None)
        (skip.append((t, why)) if why else keep.append(t))
    return keep, skip


def done_records(ref, prefix="ML_"):
    """{task id: done record} at ref. By blob id (one ls-tree, one cat-file --batch): looking 165,000 files up by
    "<ref>:done/<name>" makes git scan the done/ tree once per file (minutes of CPU)."""
    out = {}
    lines = CR._git("ls-tree", f"{ref}:done").stdout.splitlines()
    ents = [(l.split("\t", 1)[1][:-5], l.split()[2]) for l in lines if "\t" in l and l.split("\t", 1)[1].startswith(prefix)
            and l.endswith(".json")]
    data = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"], input=("\n".join(b for _, b in ents) + "\n")
                          .encode(), capture_output=True).stdout
    pos = 0
    for t, _ in ents:
        nl = data.index(b"\n", pos)
        hdr = data[pos:nl].decode().split()
        pos = nl + 1
        if hdr[-1] == "missing":
            continue
        n = int(hdr[2])
        try:
            out[t] = json.loads(data[pos:pos + n])
        except ValueError:
            out[t] = {}
        pos += n + 1
    return out


def cmd_list(a):
    stems = {d: CR._ls(a.ref, d) for d in ("done", "claims", "tasks/virtual")}
    hits = done_records(a.ref)
    hits = {t: d for t, d in hits.items() if limit_empty(d.get("notes"))}
    checks = set(CR._git("ls-tree", "--name-only", f"{a.ref}:checks").stdout.split())
    keep, skip = classify(hits, stems["done"], stems["claims"], stems["tasks/virtual"], checks)
    days = collections.Counter((hits[t].get("done_at") or "")[:10] for t in hits)
    head = ("# market_local readings closed EMPTY on the OCR alone while the claude account behind the Haiku page screen\n"
            "# was stopped (usage limit or dead login; done notes \"OCR ONLY ... Haiku screen failed (claude error ...\n"
            f"# You've hit your ...)\"), at {a.ref} {CR._git('rev-parse', '--short', a.ref).stdout.strip()}: {len(hits)} "
            f"readings ({json.dumps(dict(sorted(days.items())))}).\n"
            "# Requeued as rescue re-reads of the next reading (<id>_R; <id>_R_R for a listed <id>_R) by\n"
            "# scripts/markets/limit_screen_requeue.py queue. '# skip' lines are not requeued: next_done / next_claimed /\n"
            "# next_queued = the next reading exists already; check = in checks/.\n")
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(head + "".join(f"{t}\n" for t in keep) + "".join(f"# skip {t}\t{w}\n" for t, w in skip))
    sk = collections.Counter(w for _, w in skip)
    print(f"{len(hits)} readings closed empty during an account stop; {len(keep)} to requeue "
          f"({sum(t.endswith('_R') for t in keep)} as third readings); skipped {dict(sk)}; wrote {a.out}")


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
    msg = (f"queue: {len(todo)} rescue re-reads (<id>_R; <id>_R_R for a second reading) of market_local readings closed "
           "empty on the OCR alone while the account's usage limit or login stopped the Haiku screen "
           "(data/markets/rescreen/requeue_screen_limit.txt)\n\n"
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
    s.add_argument("--ref", default="origin/queue-state")
    s.add_argument("--out", default=str(OUT))
    s = sub.add_parser("queue")
    s.add_argument("--out", default=str(OUT))
    s.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    {"list": cmd_list, "queue": cmd_queue}[a.cmd](a)


if __name__ == "__main__":
    main()
