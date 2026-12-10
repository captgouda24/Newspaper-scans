"""Tests of the sparse queue folder (2026-12-10): scripts/queue_view.py (QPath) and queue.py on a sparse checkout of
queue-state, against a local bare repository. No network, no real queue. About a minute.

  python3 scripts/tests/test_queue_sparse.py [--real-clone ~/.newspaper-queue]

1. A new queue folder (ensure_worktree) is sparse: only queue.SPARSE_CONE and the root files are checked out; the
   files checked out stay small (well under 50,000) however many tasks, claims, done records and results the branch
   holds. QUEUE_FULL_CHECKOUT=1 makes a full one.
2. QPath answers exactly as plain files do in a full checkout: exists / is_file / is_dir / read_text / glob (also
   "*/x.json" and "**") / iterdir, for files checked out and not; a write outside the cone is read back at once;
   unlink and rmtree of files that are not checked out remove them from the index.
3. load_tasks, task_state, the done/claims scans and write_status give the same answers on a sparse and a full folder.
4. Concurrency: a sparse clone and a full clone, each in its own processes, claim (batches), finish (done and
   done-many), release and rebuild the status at the same time, against one bare repository, with a third machine
   pushing too. Every change lands; nothing of anyone else's is deleted; the sparse folder ends clean (git status
   empty, nothing written outside the cone left behind) and still small.
5. A rebase under the sparse checkout with a conflict outside the cone (two claims of one task) is refused and the
   folder is reset clean, as in a full one.
6. Migration: an existing full clone made sparse in place (queue.py sparse / make_sparse) keeps working; a clone left
   half-made (no index: git ran out of inodes mid-checkout) is removed and cloned again.
7. Out-of-space errors: git's "No space left on device" is named as inodes or disk from the filesystem's numbers.
With --real-clone: the cone part of the real queue-state tree (from git ls-tree in that clone) is under 50,000 entries.
"""
import argparse, importlib.util, json, os, shutil, subprocess, sys, tempfile, textwrap, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUMMARY = ("STATUS.md", "status.json", "progress.json")
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ["QUEUE_ALLOW_LOCAL_CHANGES"] = "1"
os.environ["QUEUE_NO_NET_PROBE"] = "1"
for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "NEWSPAPER_HOST", "QUEUE_FULL_CHECKOUT"):
    os.environ.pop(k, None)
TYPE = "sparse_test"
N_TASKS = 400          # tasks in tasks.csv
N_HIST = 1500          # finished tasks already on the branch (claims, done, params, results)


def git(*a, cwd, check=True):
    return subprocess.run(["git", *a], cwd=cwd, text=True, capture_output=True, check=check).stdout


def setup(tmp):
    bare = tmp / "remote.git"
    git("init", "--quiet", "--bare", str(bare), cwd=tmp)
    seed = tmp / "seed"
    git("clone", "--quiet", str(bare), str(seed), cwd=tmp)
    git("checkout", "--quiet", "-b", "queue-state", cwd=seed)
    for f in SUMMARY:
        (seed / f).write_text("seed\n")
    (seed / "status.json").write_text(json.dumps({"generated": "2000-01-01T00:00:00+00:00"}))
    (seed / "README.md").write_text("queue\n")
    for d in ("tasks/sources", "collaborators", "calibration", "released", "checks", "claims", "done", "tasks/params",
              "tasks/virtual", f"results/{TYPE}"):
        (seed / d).mkdir(parents=True, exist_ok=True)
    (seed / "tasks" / "sources" / ".keep").write_text("")
    (seed / "collaborators" / "ann.json").write_text(json.dumps({"who": "Ann", "checked_at": "2026-12-01T00:00:00+00:00"}))
    (seed / "released" / "log.csv").write_text("2026-12-01T00:00:00+00:00,H0000,Old,why\n")
    (seed / "checks" / "H0001").write_text("Some Model\n")
    rows = ["task_id,type,status,priority,est_minutes,params"]
    for i in range(N_TASKS):
        rows.append(f"T{i:04d},{TYPE},ready,5,10,\"{{}}\"")
    (seed / "tasks" / "tasks.csv").write_text("\n".join(rows) + "\n")
    for i in range(N_HIST):
        tid = f"H{i:04d}"
        c = {"task_id": tid, "type": TYPE, "who": "Old Hand", "claimed_at": "2026-12-01T00:00:00+00:00"}
        (seed / "claims" / f"{tid}.json").write_text(json.dumps(c))
        (seed / "done" / f"{tid}.json").write_text(json.dumps({**c, "done_at": "2026-12-01T01:00:00+00:00", "items": 2}))
        (seed / "tasks" / "params" / f"{tid}.json").write_text(json.dumps({"task_id": tid}))
        (seed / "tasks" / "virtual" / f"{tid}.json").write_text(json.dumps(
            {"task_id": tid, "type": TYPE, "status": "ready", "priority": "5", "est_minutes": "10",
             "params": json.dumps({"file": f"tasks/params/{tid}.json"})}))
        r = seed / "results" / TYPE / tid / "p01"
        r.mkdir(parents=True)
        (r / "a001.json").write_text(json.dumps({"rows": [i]}))
        (seed / "results" / TYPE / tid / "issue.json").write_text(json.dumps({"reports": []}))
    git("add", "-A", cwd=seed)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "seed", cwd=seed)
    git("push", "--quiet", "origin", "queue-state", cwd=seed)
    return bare


def load_queue(wt, bare, name):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    os.environ["QUEUE_REPO_URL"] = str(bare)
    spec = importlib.util.spec_from_file_location(f"q_sparse_{name}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.BRANCH = "queue-state"
    m.REPO_URL = str(bare)
    m.update_main = lambda: None
    return m


def checked_out(wt):
    """Files + folders in the folder, .git excluded (the inodes a checkout takes)."""
    n = 0
    for dp, dirs, files in os.walk(wt):
        if dp == str(wt):
            dirs[:] = [d for d in dirs if d != ".git"]
        n += len(dirs) + len(files)
    return n


def full_clone(bare, path):
    git("clone", "--quiet", "--branch", "queue-state", str(bare), str(path), cwd=path.parent)
    git("config", "user.name", "t", cwd=path)
    git("config", "user.email", "t@t", cwd=path)
    return path


# ---------------------------------------------------------------- 1, 2, 3
def test_new_folder_is_sparse(tmp, bare):
    wt = tmp / "sp1"
    Q = load_queue(wt, bare, "sp1")
    Q.ensure_worktree()
    assert Q.is_sparse(), "a new queue folder should be sparse"
    n = checked_out(wt)
    total = int(git("ls-tree", "-r", "-t", "--name-only", "HEAD", cwd=wt).count("\n"))
    assert n < 100 and total > 9000, (n, total)
    assert n < 50_000
    assert (wt / "tasks" / "tasks.csv").exists() and (wt / "checks" / "H0001").exists()
    assert not os.path.exists(os.path.join(wt, "done")) and not os.path.exists(os.path.join(wt, "results"))
    os.environ["QUEUE_FULL_CHECKOUT"] = "1"
    try:
        wf = tmp / "full1"
        Qf = load_queue(wf, bare, "full1")
        Qf.ensure_worktree()
        assert not Qf.is_sparse() and checked_out(wf) > 9000
    finally:
        os.environ.pop("QUEUE_FULL_CHECKOUT")
    print(f"ok   new queue folder is sparse: {n} entries checked out of {total} in the tree (full: {checked_out(wf)})")
    return wt, wf


def test_qpath_matches_files(tmp, bare, wt, wf):
    Q = load_queue(wt, bare, "sp1b")
    S, F = Q.WT, Q.QPath(wf)
    paths = ["done/H0003.json", "done/H9999.json", "claims", "done", "results", f"results/{TYPE}",
             f"results/{TYPE}/H0007", f"results/{TYPE}/H0007/p01/a001.json", f"results/{TYPE}/H0007/issue.json",
             "tasks", "tasks/tasks.csv", "tasks/params/H0010.json", "tasks/virtual", "checks/H0001", "STATUS.md",
             "released/log.csv", "nothing", "nothing/at/all.json", "results/none"]
    for p in paths:
        a, b = S / p, F / p
        assert (a.exists(), a.is_file(), a.is_dir()) == (b.exists(), b.is_file(), b.is_dir()), p
        if b.is_file():
            assert a.read_text() == b.read_text() and a.read_bytes() == b.read_bytes(), p
    for d, pat in (("done", "*.json"), ("done", "H00*.json"), (f"results/{TYPE}", "*/issue.json"),
                   (f"results/{TYPE}", "H001*/p01/a*.json"), (f"results/{TYPE}/H0002", "**/*.json"), ("", "*"),
                   ("tasks", "*"), ("tasks", "*/*.json"), ("checks", "*")):
        ga = sorted(x.rel for x in (S / d if d else S).glob(pat))
        gb = sorted(x.rel for x in (F / d if d else F).glob(pat))
        if d == "" and pat == "*":
            gb = [x for x in gb if x != ".git"]
        assert ga == gb, (d, pat, len(ga), len(gb), ga[:5], gb[:5])
    for d in ("done", f"results/{TYPE}/H0004", "tasks", ""):
        ia = sorted(x.name for x in (S / d if d else S).iterdir())
        ib = sorted(x.name for x in (F / d if d else F).iterdir() if x.name != ".git")
        assert ia == ib, d
    # a write outside the cone is read back at once; deletes reach the index
    (S / "claims" / "NEW1.json").write_text('{"a": 1}')
    assert (S / "claims" / "NEW1.json").read_text() == '{"a": 1}' and "NEW1.json" in {p.name for p in (S / "claims").glob("*.json")}
    (S / "claims" / "H0005.json").write_text('{"over": 1}')
    assert json.loads((S / "claims" / "H0005.json").read_text()) == {"over": 1}
    (S / "claims" / "H0006.json").unlink()
    assert not (S / "claims" / "H0006.json").exists()
    assert "claims/H0006.json" not in git("ls-files", "claims/H0006.json", cwd=wt)
    Q.QV.rmtree(S / "results" / TYPE / "H0008")
    assert not (S / "results" / TYPE / "H0008").exists() and not git("ls-files", f"results/{TYPE}/H0008", cwd=wt).strip()
    Q.sync()     # back to the branch: the deletes and writes are gone
    assert (S / "claims" / "H0006.json").exists() and (S / "results" / TYPE / "H0008" / "issue.json").exists()
    assert not (S / "claims" / "NEW1.json").exists() and "over" not in (S / "claims" / "H0005.json").read_text()
    assert git("status", "--porcelain", cwd=wt).strip() == "" and checked_out(wt) < 100
    print("ok   QPath on a sparse folder answers like plain files on a full one (exists/read/glob/iterdir/unlink/rmtree)")


def test_queue_reads_match(tmp, bare, wt, wf):
    Qs = load_queue(wt, bare, "sp1c")
    Qf = load_queue(wf, bare, "full1c")
    Qf.WT = Qf.QPath(wf)
    ts, tf = Qs.load_tasks(), Qf.load_tasks()
    assert len(ts) == len(tf) == N_TASKS + N_HIST and ts == tf
    assert [Qs.task_state(t) for t in ts] == [Qf.task_state(t) for t in tf]
    assert Qs._done_with_prefix("H00") == Qf._done_with_prefix("H00") and len(Qs._done_with_prefix("H00")) == 100
    Qs.write_status(force=True); Qf.write_status(force=True)
    js, jf = (json.loads((w / "status.json").read_text()) for w in (wt, wf))
    assert js["by_type"] == jf["by_type"] and js["by_type"][TYPE]["done"] == N_HIST, js["by_type"]
    for w in (wt, wf):
        git("checkout", "--", *SUMMARY, cwd=w)
    print(f"ok   load_tasks / task_state / done scans / write_status agree on sparse and full ({js['by_type'][TYPE]})")


# ---------------------------------------------------------------- 4 concurrency
WORKER = textwrap.dedent('''
    import argparse, importlib.util, json, os, sys, time, random
    from pathlib import Path
    root, wt, bare, who, rounds, out = sys.argv[1:7]
    os.environ["QUEUE_WORKTREE"] = wt
    os.environ["QUEUE_REPO_URL"] = bare
    spec = importlib.util.spec_from_file_location("qw", Path(root) / "scripts" / "queue.py")
    Q = importlib.util.module_from_spec(spec); spec.loader.exec_module(Q)
    Q.BRANCH = "queue-state"; Q.REPO_URL = bare; Q.update_main = lambda: None; Q.owner_notice = lambda: None
    Q.PUSH_PATIENCE = 300
    res = Path(out); res.mkdir(parents=True, exist_ok=True)
    log = {"claimed": [], "done": [], "released": []}
    def ns(**k):
        return argparse.Namespace(**k)
    import contextlib, io
    def run(fn, a):
        lock = Q.take_lock(); Q.HAVE_LOCK[0] = lock is not None
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                fn(a)
        except SystemExit as e:
            if e.code not in (None, 0):
                raise RuntimeError(f"{fn.__name__} exited {e.code}: {buf.getvalue()[-500:]}")
        finally:
            if lock: lock.close()
        return buf.getvalue()
    for r in range(int(rounds)):
        o = run(Q.cmd_claim, ns(who=who, type=None, pilot=False, daily_limit=None, batch=4, prefer=None,
                                no_rereads=False, unattended=False))
        tids = [t["claimed"] for t in json.loads(o)["tasks"]]
        log["claimed"] += tids
        if not tids:
            continue
        for t in tids:
            d = res / t; d.mkdir(exist_ok=True)
            (d / "issue.json").write_text(json.dumps({"by": who, "t": t}))
            (d / "p01").mkdir(exist_ok=True); (d / "p01" / "a001.json").write_text("{}")
        run(Q.cmd_done, ns(who=who, id=tids[0], results=str(res / tids[0]), items=1, tokens=0, notes=""))
        log["done"].append(tids[0])
        f = res / f"many{r}.json"
        f.write_text(json.dumps([{"id": t, "results": str(res / t), "items": 1} for t in tids[1:3]]))
        run(Q.cmd_done_many, ns(who=who, file=str(f)))
        log["done"] += tids[1:3]
        run(Q.cmd_release, ns(who=who, id=tids[3:], notes="test"))
        log["released"] += tids[3:]
        if r % 2:
            run(Q.cmd_status, ns(refresh=True))
    Path(out, "log.json").write_text(json.dumps(log))
''')


def test_concurrent(tmp, bare, wt, wf, rounds=4):
    w = tmp / "worker.py"
    w.write_text(WORKER)
    procs = []
    for name, folder in (("Sparse Sam", wt), ("Full Fay", wf)):
        for k in range(2):       # two processes per machine share its queue folder (and its queue lock)
            out = tmp / f"out-{name.split()[0]}-{k}"
            procs.append((name, out, subprocess.Popen(
                [sys.executable, str(w), str(ROOT), str(folder), str(bare), name, str(rounds), str(out)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
    other = full_clone(bare, tmp / "other-machine")
    for i in range(6):           # a third machine pushes as well
        git("pull", "--quiet", "--rebase", "origin", "queue-state", cwd=other)
        (other / "collaborators" / f"x{i}.json").write_text(json.dumps({"who": f"x{i}"}))
        git("add", "-A", cwd=other); git("commit", "--quiet", "-m", f"x{i}", cwd=other)
        for _ in range(60):     # it loses races too: pull and push again
            if subprocess.run(["git", "push", "--quiet", "origin", "HEAD:queue-state"], cwd=other,
                              capture_output=True).returncode == 0:
                break
            git("pull", "--quiet", "--rebase", "origin", "queue-state", cwd=other, check=False)
        time.sleep(0.5)
    logs = []
    for name, out, p in procs:
        txt, _ = p.communicate(timeout=900)
        assert p.returncode == 0, f"{name} failed:\n{txt[-3000:]}"
        logs.append((name, json.loads((out / "log.json").read_text())))
    chk = full_clone(bare, tmp / "check")
    claimed = [t for _, l in logs for t in l["claimed"]]
    import collections
    held = collections.Counter(claimed) - collections.Counter(t for _, l in logs for t in l["released"])
    assert all(v == 1 for v in held.values()), "a task was held by two claims at once"   # a released task reopens
    assert len(claimed) == 4 * rounds * len(procs), len(claimed)
    for name, l in logs:
        for t in l["done"]:
            d = json.loads((chk / "done" / f"{t}.json").read_text())
            assert d["who"] == name, (t, d)
            assert json.loads((chk / "results" / TYPE / t / "issue.json").read_text())["by"] == name
            assert (chk / "results" / TYPE / t / "p01" / "a001.json").exists()
            assert (chk / "claims" / f"{t}.json").exists()
        for t in l["released"]:
            if held.get(t):
                continue        # claimed again by someone after the release
            assert not (chk / "claims" / f"{t}.json").exists() and not (chk / "done" / f"{t}.json").exists(), t
    rel = (chk / "released" / "log.csv").read_text()
    assert all(t in rel for _, l in logs for t in l["released"])
    # nothing of anyone else's was deleted: every seeded file is still there
    for i in range(N_HIST):
        tid = f"H{i:04d}"
        for p in (f"claims/{tid}.json", f"done/{tid}.json", f"tasks/params/{tid}.json", f"tasks/virtual/{tid}.json",
                  f"results/{TYPE}/{tid}/p01/a001.json"):
            assert (chk / p).exists(), p
    assert all((chk / "collaborators" / f"x{i}.json").exists() for i in range(6))
    load_queue(wt, bare, "after").sync()
    st = git("status", "--porcelain", "--untracked-files=all", cwd=wt).strip()
    assert st == "", st
    n = checked_out(wt)
    assert n < 100, n
    assert not os.path.exists(os.path.join(wt, "claims")) and not os.path.exists(os.path.join(wt, "results"))
    s_cnt = git("ls-files", "-t", cwd=wt).count("S ")
    assert s_cnt > 9000, s_cnt
    print(f"ok   concurrent claim/done/done-many/release/status from a sparse and a full clone (2 processes each) "
          f"plus a third machine: {len(claimed)} claims, all landed, nothing lost; sparse folder clean, {n} entries")


# ---------------------------------------------------------------- 5 conflict outside the cone
def test_conflict_outside_cone(tmp, bare, wt):
    Q = load_queue(wt, bare, "conf")
    Q.sync()
    other = tmp / "other-machine"
    git("pull", "--quiet", "--rebase", "origin", "queue-state", cwd=other)
    (other / "claims" / "T0399.json").write_text(json.dumps({"who": "Other"}))
    git("add", "-A", cwd=other); git("commit", "--quiet", "-m", "other claims T0399", cwd=other)
    git("push", "--quiet", "origin", "HEAD:queue-state", cwd=other)
    (Q.WT / "claims").mkdir(exist_ok=True)
    (Q.WT / "claims" / "T0399.json").write_text(json.dumps({"who": "Me"}))
    assert Q.push_change(["claims"], "claim T0399") is False and Q.LAST_PUSH_KIND == "conflict"
    assert json.loads((Q.WT / "claims" / "T0399.json").read_text())["who"] == "Other"
    assert git("status", "--porcelain", "--untracked-files=all", cwd=wt).strip() == ""
    assert not (wt / ".git" / "rebase-merge").exists() and checked_out(wt) < 100
    print("ok   a conflict outside the cone (two claims of one task) is refused; the sparse folder resets clean")


# ---------------------------------------------------------------- 6 migration
def test_migration(tmp, bare):
    wt = full_clone(bare, tmp / "old-full")
    Q = load_queue(wt, bare, "mig")
    assert not Q.is_sparse()
    before, after = Q.make_sparse()
    assert Q.is_sparse() and before > 9000 and after < 100, (before, after, git("status", "--porcelain", cwd=wt)[:2000])
    Q.sync()
    (Q.WT / "claims").mkdir(exist_ok=True)
    (Q.WT / "claims" / "T0398.json").write_text(json.dumps({"who": "Mig"}))
    assert Q.push_change(["claims"], "claim T0398")
    assert checked_out(wt) < 100 and git("status", "--porcelain", cwd=wt).strip() == ""
    chk = full_clone(bare, tmp / "check-mig")
    assert json.loads((chk / "claims" / "T0398.json").read_text())["who"] == "Mig"
    # a half-made clone (no index: the first checkout ran out of inodes) is removed and cloned again, sparse
    half = tmp / "half"
    git("clone", "--quiet", "--no-checkout", "--branch", "queue-state", str(bare), str(half), cwd=tmp)
    assert not (half / ".git" / "index").exists()
    Qh = load_queue(half, bare, "half")
    Qh.ensure_worktree()
    assert Qh.is_sparse() and (half / ".git" / "index").exists() and (half / "README.md").exists()
    print(f"ok   migration: a full clone made sparse in place ({before} -> {after} entries) works; a half-made clone "
          "is cloned again, sparse")


# ---------------------------------------------------------------- 7 out of space
def test_space_errors(tmp, bare):
    Q = load_queue(tmp / "sp1", bare, "space")
    err = "error: unable to create file results/x/issue.json: No space left on device\nfatal: cannot checkout"
    Q.free_inodes = lambda p: 12
    assert Q._space_reason(err, tmp) == "inodes"
    msg = Q.space_advice("inodes", tmp / "q")
    assert "OUT OF INODES" in msg and "sparse" in msg and "delete the partial folder" in msg
    Q.free_inodes = lambda p: 400_000
    assert Q._space_reason(err, tmp) == "disk" and "OUT OF DISK SPACE" in Q.space_advice("disk", tmp / "q")
    assert Q._space_reason("fatal: repository not found", tmp) is None
    # a clone that fails for lack of inodes removes its partial folder and raises the plain message
    Q.free_inodes = lambda p: 3
    Q.WT = Q.QPath(tmp / "will-fail")
    real_sh = Q.sh

    def failing(*a, **k):
        if a[:2] == ("git", "clone"):
            Path(a[-1]).mkdir(parents=True, exist_ok=True)
            (Path(a[-1]) / "partial").write_text("x")
            return subprocess.CompletedProcess(a, 128, "", err)
        return real_sh(*a, **k)
    Q.sh = failing
    try:
        Q._clone_queue()
        raise AssertionError("no error")
    except Q.QueueCloneError as e:
        assert "OUT OF INODES" in str(e)
    assert not (tmp / "will-fail").exists()
    print("ok   'No space left on device' is reported as OUT OF INODES or OUT OF DISK SPACE; a failed clone is removed")


def test_real_clone(path):
    spec = importlib.util.spec_from_file_location("q_real", ROOT / "scripts" / "queue.py")
    os.environ["QUEUE_WORKTREE"] = str(path)
    Q = importlib.util.module_from_spec(spec); spec.loader.exec_module(Q)
    rev = "origin/queue-state"
    full = Q.tree_entries(rev, cwd=path)
    cone = Q.tree_entries(rev, cwd=path, cone=Q.SPARSE_CONE)
    assert cone is not None and cone < 50_000, cone
    print(f"ok   real queue-state tree: {full:,} entries in a full checkout, {cone:,} in the sparse cone (< 50,000)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--real-clone", default=None)
    a = ap.parse_args()
    if a.real_clone:
        test_real_clone(Path(a.real_clone).expanduser())
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bare = setup(tmp)
        wt, wf = test_new_folder_is_sparse(tmp, bare)
        test_qpath_matches_files(tmp, bare, wt, wf)
        test_queue_reads_match(tmp, bare, wt, wf)
        test_concurrent(tmp, bare, wt, wf)
        test_conflict_outside_cone(tmp, bare, wt)
        test_migration(tmp, bare)
        test_space_errors(tmp, bare)
    print("all sparse queue tests passed")


if __name__ == "__main__":
    main()
