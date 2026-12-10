#!/usr/bin/env python3
"""Compact the queue branch (queue-state): move the files of tasks finished more than 6 hours ago into immutable
hourly archive files, and release duplicate claims of finished tasks (the watchdog). notes/queue_footprint.md, Stage B.

Every finished task leaves ~6 files behind (claims/<id>.json, tasks/params/<id>.json, tasks/virtual/<id>.json,
results/<type>/<id>/...): 590,000 entries on 2026-12-10, growing ~250,000 a day, and every clone carries them in git's
index, which git rewrites on every claim and finish. This script packs them, per hour of finishing, into
    archive/<kind>/<YYYYMMDDHH>[-n].jsonl.gz      kind: claims, virtual, params/<type>, results/<type>
    archive/index/<YYYYMMDDHH>[-n].tsv.gz         what each part holds (scripts/queue_view.py reads it)
    archive/FORMAT                                the archive format (queue_view.ARCHIVE_FORMAT)
and removes the loose files in the same commit. done/<id>.json markers stay where they are: code that does not know
the archive still sees every finished task as finished, so it can never hand one out again. scripts/queue_view.py
(QPath) reads archived files through, so claim, done, status and the analysis scripts read the same files as before.

Safety:
  - only tasks with a done record older than --min-age-hours (6) are touched; a claim newer than its task's done
    record (a duplicate claim) is never archived: the watchdog releases it;
  - every archived file is checked byte for byte against git's blob (content and blob id) before the commit that
    removes it, and read back through QPath after the push; any mismatch stops the run and nothing is pushed;
  - an archive file is never rewritten: a later part of the same hour gets a new name (<hour>-1, -2, ...);
  - parts are deterministic, so two copies of this script that race write the same files or lose the push race and
    start over from the new branch (push_change: a conflict is refused, never merged by hand);
  - each commit holds at most --max-files archived files (the first compaction is many commits);
  - it runs only when main already has the archive-aware code (origin/main's scripts/queue_view.py reads this
    ARCHIVE_FORMAT), unless --no-main-check (tests, a copy).
Nothing is lost: git history keeps every loose file; reverting the compaction commits brings them back.

  python3 scripts/queue_compact.py                   # dry run: what would be archived and released
  python3 scripts/queue_compact.py --apply           # watchdog, then compaction, then watchdog again; pushes
  python3 scripts/queue_compact.py --watch-only --apply     # only the duplicate-claim watchdog
Runs hourly as the GitHub Action .github/workflows/queue_compact.yml. Uses the queue folder (QUEUE_WORKTREE, default
~/.newspaper-queue) under the queue lock, like every queue command; a sparse folder works (it is what the Action uses).
"""
import argparse, collections, datetime as dt, gzip, hashlib, importlib.util, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_AGE_HOURS = 6.0
MAX_FILES = 30000           # archived files per commit
WATCH_NOTE = "watchdog: duplicate claim of a finished task"


class CompactError(RuntimeError):
    pass


def queue_mod():
    spec = importlib.util.spec_from_file_location("queue_mod_compact", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def blob_sha(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tree_files(Q):
    """{path: blob id} of every file at HEAD (one git call)."""
    out = {}
    raw = Q.sh("git", "-c", "core.quotepath=off", "ls-tree", "-r", "-z", "HEAD").stdout
    for e in raw.split("\0"):
        if not e:
            continue
        meta, _, path = e.partition("\t")
        m = meta.split()
        if len(m) == 3 and m[1] == "blob":
            out[path] = m[2]
    return out


def parse_ts(s):
    try:
        t = dt.datetime.fromisoformat(s)
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def hour_of(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y%m%d%H") if t else "1970010100"


def read_blobs(Q, shas):
    v = Q.QV.view(Q.WT)
    return dict(zip(shas, v.read_many(list(shas)))) if shas else {}


def done_records(Q, files):
    """{task id: done record} of every live done/<id>.json."""
    ids = [p[5:-5] for p in files if p.startswith("done/") and p.endswith(".json") and p.count("/") == 1]
    recs = Q.read_jsons([Q.WT / "done" / f"{t}.json" for t in ids])
    return {t: r for t, r in zip(ids, recs) if isinstance(r, dict)}


# ---------------------------------------------------------------- the watchdog
def duplicate_claims(Q, files, done):
    """Live claims of finished tasks that were made after the task was finished: [(task id, claim, done record)].
    Finished = a live done record, or anything in the archive (only finished tasks are archived)."""
    arch = Q.QV.view(Q.WT).archive.task_ids()
    ids = [p[7:-5] for p in files if p.startswith("claims/") and p.endswith(".json") and p.count("/") == 1]
    ids = [t for t in ids if t in done or t in arch]
    claims = Q.read_jsons([Q.WT / "claims" / f"{t}.json" for t in ids]) if ids else []
    out = []
    for t, c in zip(ids, claims):
        c = c if isinstance(c, dict) else {}
        d = done.get(t)
        if d is None:
            out.append((t, c, {}))      # finished and archived: no claim of it may be live
            continue
        ca, da = parse_ts(c.get("claimed_at", "")), parse_ts(d.get("done_at", ""))
        if ca and da and ca > da:
            out.append((t, c, d))
    return out


def watchdog(Q, apply, files=None, done=None):
    """Release every duplicate claim of a finished task, with a note in released/log.csv. Returns the task ids."""
    files = tree_files(Q) if files is None else files
    done = done_records(Q, files) if done is None else done
    dups = duplicate_claims(Q, files, done)
    for t, c, d in dups:
        print(f"WATCHDOG: {t} claimed by {c.get('who', '?')} at {c.get('claimed_at', '?')}, but finished by "
              f"{d.get('who', '?')} at {d.get('done_at', '(archived)')}" + ("" if apply else " (dry run)"))
    if not apply or not dups:
        return [t for t, _, _ in dups]
    for t, c, d in dups:
        (Q.WT / "claims" / f"{t}.json").unlink(missing_ok=True)
        if (Q.WT / "wip" / t).exists():
            Q.QV.rmtree(Q.WT / "wip" / t)
        (Q.WT / "released").mkdir(exist_ok=True)
        import csv
        with open(Q.WT / "released" / "log.csv", "a", newline="") as fh:
            csv.writer(fh).writerow([Q.now().isoformat(), t, c.get("who", "?"),
                                     f"{WATCH_NOTE} (finished {d.get('done_at', 'earlier; archived')} by "
                                     f"{d.get('who', '?')}); released by scripts/queue_compact.py"])
    if not Q.push_change(["claims", "wip", "released"],
                         f"queue: watchdog releases {len(dups)} duplicate claim(s) of finished tasks", patience=300):
        raise CompactError(f"watchdog push failed ({Q.LAST_PUSH_KIND}); nothing released. Run again.")
    return [t for t, _, _ in dups]


# ---------------------------------------------------------------- selection
def candidates(Q, files, done, min_age_h, now):
    """{task id: (hour, [(kind, path)])}: the live files of tasks finished at least min_age_h ago."""
    old = {}
    for t, d in done.items():
        ts = parse_ts(d.get("done_at", ""))
        if ts is None or (now - ts).total_seconds() >= min_age_h * 3600:
            old[t] = (hour_of(ts), d.get("type") or "unknown")
    wip = {p.split("/")[1] for p in files if p.startswith("wip/")}
    out = collections.defaultdict(list)
    for p in files:
        if p.startswith("claims/") and p.endswith(".json") and p.count("/") == 1:
            t, kind = p[7:-5], "claims"
        elif p.startswith("tasks/virtual/") and p.endswith(".json") and p.count("/") == 2:
            t, kind = p[14:-5], "virtual"
        elif p.startswith("tasks/params/") and p.endswith(".json") and p.count("/") == 2:
            t = p[13:-5]
            kind = "params/" + old[t][1] if t in old else None
        elif p.startswith("results/") and p.count("/") >= 3:
            _, typ, t, _ = p.split("/", 3)
            kind = "results/" + typ
        else:
            continue
        if t in old and t not in wip and kind:
            out[t].append((kind, p))
    return {t: (old[t][0], sorted(v)) for t, v in out.items()}


def drop_duplicate_claims(Q, cands, done):
    """Keep claims out of the archive when they were made after the task was finished (the watchdog's)."""
    ids = [t for t, (_, items) in cands.items() if any(k == "claims" for k, _ in items)]
    for t, c in zip(ids, Q.read_jsons([Q.WT / "claims" / f"{t}.json" for t in ids])):
        ca, da = parse_ts((c or {}).get("claimed_at", "")), parse_ts(done[t].get("done_at", ""))
        if ca and da and ca > da:
            h, items = cands[t]
            cands[t] = (h, [(k, p) for k, p in items if k != "claims"])
    return {t: v for t, v in cands.items() if v[1]}


def plan_commits(cands, existing, max_files):
    """[[(part, [task ids])]]: commits of at most max_files files, oldest hour first; a part never reuses a name."""
    by_hour = collections.defaultdict(list)
    for t, (h, _) in cands.items():
        by_hour[h].append(t)
    used = set(existing)

    def name(h):
        if h not in used:
            used.add(h)
            return h
        n = 1
        while f"{h}-{n}" in used:
            n += 1
        used.add(f"{h}-{n}")
        return f"{h}-{n}"

    commits, cur, cur_n = [], [], 0
    for h in sorted(by_hour):
        tids = sorted(by_hour[h])
        while tids:
            room = max_files - cur_n
            take, n = [], 0
            for t in tids:
                k = len(cands[t][1])
                if take and n + k > room:
                    break
                take.append(t); n += k
            if n > room and cur:          # does not fit in this commit: close it and start the next
                commits.append(cur); cur, cur_n = [], 0
                continue
            cur.append((name(h), take)); cur_n += n
            tids = tids[len(take):]
            if cur_n >= max_files:
                commits.append(cur); cur, cur_n = [], 0
    if cur:
        commits.append(cur)
    return commits


# ---------------------------------------------------------------- writing and checking
def build_part(Q, part, tids, cands, files, blobs):
    """{relative archive path: bytes} of one part: its data files and its index."""
    QV = Q.QV
    lines = collections.defaultdict(list)
    index = []
    for t in tids:
        res = collections.defaultdict(list)
        for kind, p in cands[t][1]:
            data = blobs[files[p]]
            if data is None:
                raise CompactError(f"blob of {p} ({files[p]}) is missing from the clone")
            lines[kind].append(QV.encode_record(p, data))
            if kind.startswith("results/"):
                n = p[len(kind) + 1 + len(t) + 1:]
                if "|" in n or "\t" in n:
                    raise CompactError(f"file name not archivable: {p!r}")
                res[kind].append(n)
            else:
                index.append(f"{kind}\t{t}\t")
        for kind, ns in res.items():
            index.append(f"{kind}\t{t}\t{'|'.join(sorted(ns))}")
    out = {}
    for kind, ls in lines.items():
        out[f"{QV.ARCHIVE_DIR}/{kind}/{part}.jsonl.gz"] = gzip.compress(b"\n".join(sorted(ls)) + b"\n", 9, mtime=0)
    idx = f"#archive-index {QV.ARCHIVE_FORMAT}\n" + "\n".join(sorted(index)) + "\n"
    out[f"{QV.ARCHIVE_DIR}/index/{part}.tsv.gz"] = gzip.compress(idx.encode("utf-8"), 9, mtime=0)
    return out


def verify_part(Q, written, part, tids, cands, files, blobs):
    """Every file of these tasks decodes from the bytes on disk to exactly git's blob (content and blob id), every
    record is one of them, and the index lists exactly them. Raises CompactError otherwise."""
    QV = Q.QV
    want = {p: kind for t in tids for kind, p in cands[t][1]}
    got = {}
    for rel in written:
        if rel.startswith(f"{QV.ARCHIVE_DIR}/index/"):
            continue
        kind = rel[len(QV.ARCHIVE_DIR) + 1:-len(f"/{part}.jsonl.gz")]
        disk = Path(os.fspath(Q.WT), rel).read_bytes()
        for p, data in QV.decode_part(disk):
            if p in got:
                raise CompactError(f"{p} twice in {rel}")
            if want.get(p) != kind:
                raise CompactError(f"{rel} holds {p}, which it should not")
            if data != blobs[files[p]] or blob_sha(data) != files[p]:
                raise CompactError(f"MISMATCH: {p} in {rel} does not read back byte-identical to blob {files[p]}")
            got[p] = kind
    missing = set(want) - set(got)
    if missing:
        raise CompactError(f"{len(missing)} files missing from part {part}, e.g. {sorted(missing)[:3]}")
    idx = gzip.decompress(Path(os.fspath(Q.WT), f"{QV.ARCHIVE_DIR}/index/{part}.tsv.gz").read_bytes()).decode()
    listed = set()
    for ln in idx.splitlines():
        if not ln or ln.startswith("#"):
            continue
        kind, t, names = ln.split("\t")
        listed.update(QV.item_paths(kind, t, names.split("|") if names else ()))
    if listed != set(want):
        raise CompactError(f"index of part {part} does not list exactly its files")


def remove_originals(Q, paths):
    """Delete the archived loose files: from the folder and (sparse) from git's index."""
    v = Q.QV.view(Q.WT)
    root = os.fspath(Q.WT)
    dirs = set()
    for p in paths:
        try:
            os.unlink(os.path.join(root, p))
        except FileNotFoundError:
            pass
        dirs.add(os.path.dirname(p))
    if v.sparse():
        v.remove([p for p in paths if v.blob_id(p) is not None])
    else:
        for i in range(0, len(paths), 2000):    # full checkout: stage the deletions here (`git add -A` would walk all)
            Q.sh("git", "rm", "--cached", "--quiet", "--ignore-unmatch", "-r", "--", *paths[i:i + 2000])
    for d in sorted(dirs, key=len, reverse=True):
        while d and d not in ("claims", "tasks", "tasks/params", "tasks/virtual", "results") and d.count("/") >= 2:
            try:
                os.rmdir(os.path.join(root, d))
            except OSError:
                break
            d = os.path.dirname(d)


def check_main_has_reader(Q):
    """origin/main's scripts/queue_view.py must read this archive format: compaction starts only once every client
    that pulls main can read the archive."""
    r = subprocess.run(["git", "fetch", "--quiet", "--depth", "1", "origin", "main"], cwd=ROOT, capture_output=True,
                       text=True, timeout=300)
    if r.returncode != 0:
        raise CompactError("could not fetch main to check it reads the archive: " + r.stderr.strip()[-300:])
    src = subprocess.run(["git", "show", "FETCH_HEAD:scripts/queue_view.py"], cwd=ROOT, capture_output=True,
                         text=True).stdout
    import re
    m = re.search(r"^ARCHIVE_FORMAT = (\d+)", src, re.M)
    if not m or int(m.group(1)) < Q.QV.ARCHIVE_FORMAT:
        raise CompactError("main does not read archive format "
                           f"{Q.QV.ARCHIVE_FORMAT} yet: merge the archive-aware code to main first")


def compact(Q, apply, min_age_h=MIN_AGE_HOURS, max_files=MAX_FILES, max_commits=0, now=None, log=print):
    """Archive what is due, one commit per chunk. Returns a summary dict."""
    QV = Q.QV
    v = QV.view(Q.WT)
    summary = {"commits": 0, "tasks": 0, "files": 0, "parts": [], "bytes": 0}
    rounds = 0
    while True:
        fmt = Q.archive_format()
        if fmt > QV.ARCHIVE_FORMAT:
            raise CompactError(f"the branch's archive format {fmt} is newer than this code ({QV.ARCHIVE_FORMAT})")
        now_ = now or Q.now()
        files = tree_files(Q)
        done = done_records(Q, files)
        cands = drop_duplicate_claims(Q, candidates(Q, files, done, min_age_h, now_), done)
        existing = {p[len("archive/index/"):-len(".tsv.gz")] for p in files
                    if p.startswith(f"{QV.ARCHIVE_DIR}/index/") and p.endswith(".tsv.gz")}
        commits = plan_commits(cands, existing, max_files)
        if not commits:
            log(f"nothing to archive ({len(done)} done records; none older than {min_age_h} h with loose files)")
            return summary
        n_files = sum(len(cands[t][1]) for c in commits for _, ts in c for t in ts)
        log(f"{len(cands)} tasks, {n_files} files to archive in {len(commits)} commit(s)"
            + ("" if apply else " (dry run)"))
        if not apply:
            summary.update(tasks=len(cands), files=n_files, planned_commits=len(commits))
            return summary
        chunk = commits[0]
        tids = [t for _, ts in chunk for t in ts]
        paths = [p for t in tids for _, p in cands[t][1]]
        blobs = read_blobs(Q, {files[p] for p in paths})
        written = {}
        try:
            for part, ts in chunk:
                out = build_part(Q, part, ts, cands, files, blobs)
                for rel, data in out.items():
                    f = Path(os.fspath(Q.WT), rel)
                    if f.exists() or rel in files:
                        raise CompactError(f"{rel} exists already: archive files are never rewritten")
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_bytes(data)
                    written[rel] = data
                verify_part(Q, [r for r in out], part, ts, cands, files, blobs)
            if fmt == 0:
                f = Path(os.fspath(Q.WT), QV.ARCHIVE_DIR, "FORMAT")
                f.write_text(f"{QV.ARCHIVE_FORMAT}\n")
                written[f"{QV.ARCHIVE_DIR}/FORMAT"] = b""
        except Exception:
            for rel in written:
                try:
                    os.unlink(os.path.join(os.fspath(Q.WT), rel))
                except OSError:
                    pass
            raise
        remove_originals(Q, paths)
        v.archive.invalidate()
        parts = [p for p, _ in chunk]
        msg = (f"queue: archive {len(tids)} finished tasks ({len(paths)} files) into {len(parts)} hourly part(s) "
               f"{parts[0]}..{parts[-1]} (scripts/queue_compact.py; byte-checked; kept in history)")
        t0 = time.time()
        ok = Q.push_change([QV.ARCHIVE_DIR, "claims", "tasks/params", "tasks/virtual", "results"], msg, patience=300)
        if not ok:
            rounds += 1
            log(f"push failed ({Q.LAST_PUSH_KIND}); the folder was reset to the branch; starting over")
            if Q.LAST_PUSH_KIND == "auth" or rounds >= 5:
                raise CompactError(f"push failed {rounds} time(s) ({Q.LAST_PUSH_KIND}); nothing of this chunk pushed")
            continue
        # read every archived file back through QPath (the reader every client uses), from the pushed commit
        v.archive.invalidate()
        back = QV.read_bytes_many([Q.WT / p for p in paths])
        bad = [p for p, b in zip(paths, back) if b is None or blob_sha(b) != files[p]]
        if bad:
            raise CompactError(f"PUSHED, BUT {len(bad)} archived files do not read back through QPath, e.g. {bad[:3]}. "
                               "Revert the last compaction commit on queue-state (git revert) and report it.")
        summary["commits"] += 1
        summary["tasks"] += len(tids)
        summary["files"] += len(paths)
        summary["parts"] += parts
        summary["bytes"] += sum(len(b) for b in written.values())
        log(f"pushed: {len(tids)} tasks, {len(paths)} files -> {len(parts)} part(s), "
            f"{sum(len(b) for b in written.values()) / 1e6:.1f} MB; push {time.time() - t0:.0f} s; read back OK")
        if max_commits and summary["commits"] >= max_commits:
            return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="change the branch (default: dry run)")
    ap.add_argument("--watch-only", action="store_true", help="only the duplicate-claim watchdog")
    ap.add_argument("--min-age-hours", type=float, default=MIN_AGE_HOURS)
    ap.add_argument("--max-files", type=int, default=MAX_FILES, help="archived files per commit")
    ap.add_argument("--max-commits", type=int, default=0, help="stop after this many commits (0: all that is due)")
    ap.add_argument("--no-main-check", action="store_true", help="skip the check that main reads the archive")
    ap.add_argument("--watch-minutes", type=float, default=0,
                    help="afterwards, run the watchdog every --watch-every minutes for this long (the Action's idle time)")
    ap.add_argument("--watch-every", type=float, default=5)
    ap.add_argument("--json", help="write the summary here")
    a = ap.parse_args()
    if a.min_age_hours < 1:
        sys.exit("--min-age-hours below 1 is refused: a reader may still be retrying its finish")
    Q = queue_mod()
    lock = Q.take_lock()
    Q.HAVE_LOCK[0] = lock is not None
    Q.update_main = lambda: None
    t0 = time.time()
    Q.ensure_worktree()
    out = {"started": Q.now().isoformat(), "apply": a.apply}
    try:
        if a.apply and not a.watch_only and not a.no_main_check:
            check_main_has_reader(Q)
        out["released_before"] = watchdog(Q, a.apply)
        if not a.watch_only:
            out["compaction"] = compact(Q, a.apply, a.min_age_hours, a.max_files, a.max_commits)
            if a.apply:
                Q.sync()
                out["released_after"] = watchdog(Q, a.apply)
        end = t0 + a.watch_minutes * 60
        out["released_watching"] = []
        while time.time() + a.watch_every * 60 < end:
            time.sleep(a.watch_every * 60)
            try:
                Q.sync()
                out["released_watching"] += watchdog(Q, a.apply)
            except RuntimeError as e:          # a network hiccup: try again next round
                print(f"watchdog round failed: {e}", file=sys.stderr)
    except CompactError as e:
        out["error"] = str(e)
        print(f"STOPPED: {e}", file=sys.stderr)
    out["seconds"] = round(time.time() - t0, 1)
    print(json.dumps(out, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1))
    if "error" in out:
        sys.exit(1)


if __name__ == "__main__":
    main()
