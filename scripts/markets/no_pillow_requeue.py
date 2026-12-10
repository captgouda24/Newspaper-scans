#!/usr/bin/env python3
"""Requeue the market_local issues closed EMPTY on the OCR alone while the reader's Haiku page screen failed because
Pillow was missing ("No module named 'PIL'", 2026-12-09/10; data/markets/rescreen/requeue_no_pillow.txt, made with
the Pillow guard 5540c7dab8; owner approved the requeue 2026-12-10) as RESCUE re-reads (<id>_R, params "reread":
"rescue"), exactly as scripts/markets/crop_requeue.py queue does for the crop list: the re-read is screened again by
Haiku on a machine where the screen works (the feeder releases an <id>_R whose screen failed on every page, and a
machine without Pillow claims nothing), read by the single-shot reader if the screen finds a market page, and in the
panel it replaces the first reading (commodities.superseding_rereads, from the params' "reread").

  python3 -I scripts/markets/no_pillow_requeue.py [--list FILE] [--dry-run]

Under the queue lock, on the latest queue-state. Skips (crop_requeue.plan): done / claimed / pending (<id>_R already
finished, claimed or a task), check (in checks/: its re-read would be a check), not_done, no_params; and here also
  redone   the issue's done record is no longer the listed no-Pillow empty (another reader or time, or not empty).
Idempotent: a re-run queues nothing it queued before.
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crop_requeue as CR  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / "data" / "markets" / "rescreen" / "requeue_no_pillow.txt"


def read_list(path):
    """[(task id, who, done_at)] of requeue_no_pillow.txt (tab-separated; # comments skipped)."""
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            f = line.split("\t")
            out.append((f[0].strip(), f[1].strip() if len(f) > 1 else "", f[2].strip() if len(f) > 2 else ""))
    return out


def redone(rec, who, done_at):
    """True if the done record is no longer the listed empty: another reader, another minute, or not empty."""
    if not rec:
        return False        # not_done is reported by plan()
    if who and rec.get("who") != who:
        return True
    if done_at and not (rec.get("done_at") or "").startswith(done_at):
        return True
    return "nothing to read" not in (rec.get("notes") or "")


def plan(Q, items):
    """([(base id, task row)] to queue, {reason: [ids]} skipped)."""
    seen, ids, meta = set(), [], {}
    for t, w, at in items:
        if t not in seen and not t.endswith("_R"):
            seen.add(t); ids.append(t); meta[t] = (w, at)
    todo, skipped = CR.plan(Q, ids)
    keep = []
    for b, t0 in todo:
        if redone(Q.read_json(Q.WT / "done" / f"{b}.json"), *meta[b]):
            skipped.setdefault("redone", []).append(b)
        else:
            keep.append((b, t0))
    third = [t for t, _, _ in items if t.endswith("_R")]
    if third:
        skipped["third"] = third
    return keep, skipped


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", default=str(LIST))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    Q = CR._queue()
    lock = Q.take_lock()  # noqa: F841 (held while the file stays open)
    Q.HAVE_LOCK[0] = lock is not None
    Q.ensure_worktree()
    Q.sync()
    items = read_list(a.list)
    todo, skipped = plan(Q, items)
    print(f"listed {len(items)}; to queue {len(todo)}; skipped " + json.dumps({k: len(v) for k, v in skipped.items()}))
    for k, v in skipped.items():
        print(f"  {k}: {' '.join(v[:20])}{' ...' if len(v) > 20 else ''}")
    blocked, later = Q.screen_split([b + "_R" for b, _ in todo])
    print(f"of those, the paper-decade screen would hold back {len(blocked)} and deprioritise {len(later)} now")
    if a.dry_run or not todo:
        return
    paths = []
    for b, t0 in todo:
        paths += CR.make_rescue(Q, b, t0)
    msg = (f"queue: {len(todo)} rescue re-reads (<id>_R) of issues closed empty on the OCR alone while the Haiku screen "
           f"failed for lack of Pillow (data/markets/rescreen/requeue_no_pillow.txt; owner approved 2026-12-10)\n\n"
           "Claude-Session: https://claude.ai/code/session_014M8YDhc7RDrcxZBpqb34wr\n"
           "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
    if not Q.push_change(paths, msg):
        Q.sync()
        sys.exit(f"push failed ({Q.LAST_PUSH_KIND or 'conflict or lost races'}); nothing queued. Re-run: it is idempotent.")
    print(f"queued {len(todo)} rescue re-reads; pushed to {Q.BRANCH}")


if __name__ == "__main__":
    main()
