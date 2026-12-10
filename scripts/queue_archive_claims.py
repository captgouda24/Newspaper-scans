#!/usr/bin/env python3
"""Remove claim files of finished tasks from the queue branch (queue-state), to keep the queue folder small.

Every claim leaves claims/<task_id>.json behind after its done/<task_id>.json is written (13,557 claim files next to
13,078 done records on 2026-12-08), and every queue command walks, stats or resets them. A claim whose task is done
is never read again: task_state() looks at done/ first, the claim's who and time are in the done record, `taken`
(claim) is claims/ plus done/, and the dashboard counts only claims of unfinished tasks. Git history keeps them.

  python3 scripts/queue_archive_claims.py                 # dry run: counts only, changes nothing
  python3 scripts/queue_archive_claims.py --apply         # remove them in one commit and push (the owner decides)
  QUEUE_WORKTREE=/path/to/copy python3 scripts/queue_archive_claims.py --apply --no-push   # try it on a copy

--min-age-hours (default 2): keep claims of tasks finished more recently (a reader may still be retrying its done).
Runs under the queue lock, like every queue command. Old clients are unaffected: they treat a done task the same with
or without its claim file.
"""
import argparse, datetime as dt, importlib.util, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def queue_mod():
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def finished_claims(Q, min_age_h):
    """Claim files whose task has a done record at least min_age_h old."""
    out = []
    done = Q.WT / "done"
    for p in (Q.WT / "claims").glob("*.json"):
        d = done / p.name
        if not d.exists():
            continue
        rec = Q.read_json(d) or {}
        try:
            age = (Q.now() - dt.datetime.fromisoformat(rec["done_at"])).total_seconds() / 3600
        except Exception:
            age = 1e9           # an old record without done_at
        if age >= min_age_h:
            out.append(p)
    return sorted(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="remove the files (default: dry run)")
    ap.add_argument("--no-push", action="store_true", help="with --apply: commit locally only (for a copy)")
    ap.add_argument("--min-age-hours", type=float, default=2.0)
    a = ap.parse_args()
    Q = queue_mod()
    lock = Q.take_lock()
    Q.HAVE_LOCK[0] = lock is not None
    if a.no_push:
        Q._clear_interrupted_git()
    else:
        Q.ensure_worktree()
    n_claims = sum(1 for _ in (Q.WT / "claims").glob("*.json"))
    gone = finished_claims(Q, a.min_age_hours)
    print(json.dumps({"claim_files": n_claims, "of_finished_tasks": len(gone), "kept": n_claims - len(gone),
                      "min_age_hours": a.min_age_hours, "apply": a.apply}, indent=1))
    if not a.apply or not gone:
        return
    Q.QV.unlink_many(gone)          # a sparse queue folder: one index update, not one git call per file
    msg = f"queue: archive {len(gone)} claim files of finished tasks (kept in history)"
    if a.no_push:
        if not Q.is_sparse():       # sparse: the deletes are in the index already
            Q.sh("git", "add", "-A", "claims")
        Q.sh("git", "commit", "--quiet", "-m", msg + Q.TRAILER)
        print("committed locally (not pushed)")
    elif Q.push_change(["claims"], msg):
        print(f"removed {len(gone)} claim files and pushed")
    else:
        sys.exit("push failed; nothing changed on the branch. Run again.")


if __name__ == "__main__":
    main()
