#!/usr/bin/env python3
"""Requeue the single-shot readings made with the old, too-small crops (notes/crop_headnote_fix.md; owner 2026-12-09)
as RESCUE re-reads (<id>_R, params "reread": "rescue"): read like a first reading, by the single-shot reader on the
current code (the minimum crops and continuation zooms, the second MORE round, reader rule 8), and in the panel the
re-read replaces the first reading (commodities.superseding_rereads). They are not accuracy checks.

  python3 -I scripts/markets/crop_requeue.py lists --cut CUT.txt [--edge EDGE.txt] [--ref origin/queue-state]
      CUT.txt / EDGE.txt: scripts/experiments/crop_requeue_list.py output ("task id<TAB>reason" lines; without and
      with --edge). Writes data/markets/rescreen/requeue_crop.txt (reasons cut and headnote) and
      requeue_crop_edge.txt (edge: only ids not in the first list): one base task id per line, deduplicated.
      Readings that cannot be requeued are kept as "# skip" comment lines, with the reason:
        third    the reading is itself a re-read (<id>_R): a third reading has no task id;
        second   the issue already has a finished second reading (an Opus lean check, which fetches its own zooms);
        newcode  the reading was made on code that has the crop fix already.
  python3 -I scripts/markets/crop_requeue.py queue [--dry-run]
      Under the queue lock, on the latest queue-state: makes <id>_R a ready task (tasks/params and tasks/virtual, as
      queue.py trial_check does, with "reread": "rescue" and the first reading's priority) for every listed id, and
      pushes with queue.push_change (contention retries). Skips an id whose <id>_R is already a task, claimed or done
      (so re-running it adds nothing), an id in checks/ (its re-read would be a check), and an id not finished.

scripts/queue.py (reopened_hits, reread_kind, screen_split) and single_reader.py (rescue_ids) read both lists too.
"""
import argparse, importlib.util, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESCREEN = ROOT / "data" / "markets" / "rescreen"
OUT_CUT, OUT_EDGE = RESCREEN / "requeue_crop.txt", RESCREEN / "requeue_crop_edge.txt"
FIX_COMMIT = "d4600c6996"       # the crop/headnote fix (merged to main in 8ea2bfd43f)


def _queue():
    spec = importlib.util.spec_from_file_location("queue_crop", ROOT / "scripts" / "queue.py")
    Q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(Q)
    return Q


def read_list(path):
    """[(task id, reason)] of a crop_requeue_list.py output, in order, comments skipped."""
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            f = line.split()
            out.append((f[0], f[1] if len(f) > 1 else ""))
    return out


def _git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True)


def _ls(ref, d):
    return {x[:-5] for x in _git("ls-tree", "--name-only", f"{ref}:{d}").stdout.split() if x.endswith(".json")}


def _done_commits(ref, tids):
    """{task id: main_commit of its done record}"""
    paths = [f"{ref}:done/{t}.json" for t in tids]
    data = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"], input="\n".join(paths) + "\n",
                          capture_output=True, text=True).stdout
    out, dec, rest = {}, json.JSONDecoder(), data      # each object: a header line, then the JSON (raw_decode)
    for t in tids:
        hdr, _, rest = rest.partition("\n")
        if hdr.endswith("missing"):
            continue
        obj, k = dec.raw_decode(rest)
        rest = rest[k:].lstrip("\n")
        out[t] = obj.get("main_commit") or ""
    return out


def classify(items, done_r, has_fix):
    """items: [(task id, reason)]. Returns ([(base id, reason)] to requeue, [(task id, reason, skip)]), deduplicated
    (first reason wins). done_r: task ids of finished second readings; has_fix(task id): read on the fixed code."""
    keep, skip, seen = [], [], set()
    for tid, why in items:
        if tid in seen:
            continue
        seen.add(tid)
        if tid.endswith("_R"):
            skip.append((tid, why, "third"))
        elif tid + "_R" in done_r:
            skip.append((tid, why, "second"))
        elif has_fix(tid):
            skip.append((tid, why, "newcode"))
        else:
            keep.append((tid, why))
    return keep, skip


def write_list(path, head, keep, skip):
    with open(path, "w", encoding="utf-8") as f:
        f.write(head)
        for t, w in keep:
            f.write(f"{t}\t{w}\n")
        for t, w, s in skip:
            f.write(f"# skip {t}\t{w}\t{s}\n")


def cmd_lists(a):
    cut = read_list(a.cut)
    cut_ids = {t for t, _ in cut}
    edge = [(t, w) for t, w in (read_list(a.edge) if a.edge else []) if t not in cut_ids]
    done = _ls(a.ref, "done")
    done_r = {t for t in done if t.endswith("_R")}
    commits = _done_commits(a.ref, sorted({t for t, _ in cut + edge}))
    cache = {}

    def has_fix(t):
        c = commits.get(t)
        if not c:
            return False
        if c not in cache:
            cache[c] = _git("merge-base", "--is-ancestor", FIX_COMMIT, c).returncode == 0
        return cache[c]

    k1, s1 = classify(cut, done_r, has_fix)
    k2, s2 = classify(edge, done_r, has_fix)
    common = ("# Single-shot readings made with the old, too-small crops (notes/crop_headnote_fix.md), requeued as rescue\n"
              "# re-reads (<id>_R, read by the single-shot reader on the current code; the re-read replaces the first\n"
              "# reading in the panel: commodities.superseding_rereads). Read by scripts/queue.py (reopened_hits) and\n"
              "# single_reader.py (rescue_ids); made by scripts/markets/crop_requeue.py lists from\n"
              f"# scripts/experiments/crop_requeue_list.py output ({a.ref}); queued by crop_requeue.py queue.\n"
              "# Columns: base task id, reason. '# skip' lines are not requeued: third = the reading is itself a re-read\n"
              "# (no id for a third reading); second = the issue has a finished second reading (an Opus lean check);\n"
              "# newcode = read on code that has the fix.\n")
    write_list(OUT_CUT, common + "# This list: reason cut (a report < 90% inside the old zooms) or headnote (headnote-column issues).\n",
               k1, s1)
    write_list(OUT_EDGE, common + "# This list: reason edge (a report at an old zoom's edge the new zoom passes), not in requeue_crop.txt.\n",
               k2, s2)
    for name, k, s in (("cut+headnote", k1, s1), ("edge", k2, s2)):
        sk = {}
        for _, _, why in s:
            sk[why] = sk.get(why, 0) + 1
        print(f"{name}: {len(k)} to requeue; skipped {sk}")
    print(f"wrote {OUT_CUT.relative_to(ROOT)} and {OUT_EDGE.relative_to(ROOT)}")


def plan(Q, ids):
    """[(base id, base task row)] to make <id>_R for, and {reason: [ids]} skipped, against the queue worktree Q.WT."""
    tasks = {t["task_id"]: t for t in Q.load_tasks()}
    claims, done = (({p.stem for p in (Q.WT / d).glob("*.json")}) for d in ("claims", "done"))
    checks = Q.WT / "checks"
    todo, skipped = [], {}
    for b in ids:
        r = b + "_R"
        why = ("done" if r in done else "claimed" if r in claims else "pending" if r in tasks
               else "check" if (checks / b).exists() else "not_done" if b not in done
               else "no_params" if not json.loads((tasks.get(b) or {}).get("params") or "{}").get("file") else None)
        if why:
            skipped.setdefault(why, []).append(b)
        else:
            todo.append((b, tasks[b]))
    return todo, skipped


def make_rescue(Q, b, t0):
    """Write <b>_R's params and virtual row (a ready rescue re-read); returns the paths written."""
    r = b + "_R"
    P = json.loads((Q.WT / json.loads(t0["params"])["file"]).read_text())
    P.update({"task_id": r, "replicate_of": b, "reread": "rescue"})
    (Q.WT / "tasks" / "params").mkdir(parents=True, exist_ok=True)
    (Q.WT / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
    (Q.WT / "tasks" / "params" / f"{r}.json").write_text(json.dumps(P, indent=1))
    row = {k: v for k, v in t0.items() if k != "skip_screen"}
    row.update({"task_id": r, "status": "ready", "params": json.dumps({"file": f"tasks/params/{r}.json"})})
    (Q.WT / "tasks" / "virtual" / f"{r}.json").write_text(json.dumps(row, indent=1))
    return [f"tasks/params/{r}.json", f"tasks/virtual/{r}.json"]


def cmd_queue(a):
    Q = _queue()
    lock = Q.take_lock()  # noqa: F841 (held while the file stays open)
    Q.HAVE_LOCK[0] = lock is not None
    Q.ensure_worktree()
    Q.sync()
    ids = list(dict.fromkeys(t for f in (OUT_CUT, OUT_EDGE) for t, _ in read_list(f)))
    todo, skipped = plan(Q, ids)
    print(f"listed {len(ids)}; to queue {len(todo)}; skipped " + json.dumps({k: len(v) for k, v in skipped.items()}))
    for k, v in skipped.items():
        print(f"  {k}: {' '.join(v[:12])}{' ...' if len(v) > 12 else ''}")
    if a.dry_run or not todo:
        return
    paths = []
    for b, t0 in todo:
        paths += make_rescue(Q, b, t0)
    msg = (f"queue: {len(todo)} rescue re-reads (<id>_R) of single-shot readings made with the old crops "
           f"(data/markets/rescreen/requeue_crop*.txt; notes/crop_headnote_fix.md)\n\n"
           "Claude-Session: https://claude.ai/code/session_014M8YDhc7RDrcxZBpqb34wr\n"
           "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
    if not Q.push_change(paths, msg):
        Q.sync()
        sys.exit(f"push failed ({Q.LAST_PUSH_KIND or 'conflict or lost races'}); nothing queued. Re-run: it is idempotent.")
    print(f"queued {len(todo)} rescue re-reads; pushed to {Q.BRANCH}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("lists")
    s.add_argument("--cut", required=True)
    s.add_argument("--edge")
    s.add_argument("--ref", default="origin/queue-state")
    s = sub.add_parser("queue")
    s.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    {"lists": cmd_lists, "queue": cmd_queue}[a.cmd](a)


if __name__ == "__main__":
    main()
