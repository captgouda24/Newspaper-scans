"""Tests of the queue speed-ups (2026-12-08): fewer full rescans of the queue folder, no dashboard rebuild in finishes,
batched submission of finished readings by the feeder, and capped reader waits. Against a local bare repository and a
throwaway feeder state: no network, no real queue, no model. About a minute.

  python3 scripts/tests/test_queue_speed.py

1. After a successful push, sync() follows the branch without `reset --hard` + `clean` (no full walk of the folder):
   nothing to do when the branch did not move, a fast-forward when it did. Without the mark (a command that wrote
   files and died before pushing), with a stale mark, or after an interrupted git command, sync() resets and cleans.
2. A summary rebuild (write_status) uses up the mark: its files are not on the branch until pushed.
3. done-many: one commit for the batch, exact paths, no summary files; an id already finished by the same person is
   skipped (safe retry); an id that is not this person's claim is reported as NOT_DONE (exit 2) without holding up
   the others; a retry of the same file changes nothing.
4. `status` answers from the queue folder without the queue lock while the summaries are fresh, not when old.
5. feeder `finish` queues the reading (no queue command) while a feeder runs, submits it itself when none runs;
   `finish --next` waits at most MARKET_WAIT_CAP seconds in all.
6. feeder submit_readings: batches by size and age, keeps readings when done-many fails, drops NOT_DONE ones.
7. feeder `run`, stopping: does not report done (nor idle, which lets lanes.py end it) while readings are unsubmitted.
8. `next --wait 300` returns by MARKET_WAIT_CAP (the 5-minute prompt cache of a waiting lane).
9. Bigger pushes (2026-12-09): a running feeder waits for 48 issues or 150 s; empty issues found by a claim round
   wait with the readings and go in the SAME done-many commit (one push); solo / a stopping feeder submit them at
   once; a failed commit keeps both kinds, and both survive in state.json.
10. A timed-out queue command is ended with its child processes (no git left running in the queue folder unlocked).
"""
import argparse, contextlib, datetime as dt, importlib.util, io, json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUMMARY = ("STATUS.md", "status.json", "progress.json")
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ["QUEUE_ALLOW_LOCAL_CHANGES"] = "1"
os.environ["MARKET_BULK_HF"] = "0"           # the feeder lists prepared batches on Hugging Face: no network here


def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, text=True, capture_output=True, check=True).stdout


def setup(tmp):
    bare = tmp / "remote.git"
    git("init", "--quiet", "--bare", str(bare), cwd=tmp)
    seed = tmp / "seed"
    git("clone", "--quiet", str(bare), str(seed), cwd=tmp)
    git("checkout", "--quiet", "-b", "queue-state", cwd=seed)
    for f in SUMMARY:
        (seed / f).write_text("seed\n")
    (seed / "status.json").write_text(json.dumps({"generated": "2000-01-01T00:00:00+00:00"}))
    (seed / "claims").mkdir()
    (seed / "done").mkdir()
    for tid, who in (("T1", "Ann"), ("T2", "Ann"), ("T3", "Bob"), ("T4", "Ann")):
        (seed / "claims" / f"{tid}.json").write_text(json.dumps(
            {"task_id": tid, "type": "market_local", "who": who, "claimed_at": "2026-12-08T00:00:00+00:00"}))
    (seed / "done" / "T4.json").write_text(json.dumps({"task_id": "T4", "who": "Ann"}))
    git("add", "-A", cwd=seed)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "seed", cwd=seed)
    git("push", "--quiet", "origin", "queue-state", cwd=seed)
    return bare


def clone(bare, path):
    git("clone", "--quiet", "--branch", "queue-state", str(bare), str(path), cwd=path.parent)
    git("config", "user.name", "t", cwd=path)
    git("config", "user.email", "t@t", cwd=path)
    return path


def load_queue(wt, bare):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    os.environ["QUEUE_REPO_URL"] = str(bare)
    spec = importlib.util.spec_from_file_location(f"queue_speed_{wt.name}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    m.BRANCH = "queue-state"
    m.REPO_URL = str(bare)
    return m


def other_pushes(bare, tmp, files):
    o = tmp / "other"
    if not o.exists():
        clone(bare, o)
    git("pull", "--quiet", "--rebase", "origin", "queue-state", cwd=o)
    for f, txt in files.items():
        (o / f).parent.mkdir(parents=True, exist_ok=True)
        (o / f).write_text(txt)
    git("add", "-A", cwd=o)
    git("commit", "--quiet", "-m", "other", cwd=o)
    git("push", "--quiet", "origin", "HEAD:queue-state", cwd=o)


def traced(Q):
    calls = []
    sh0 = Q.sh

    def sh(*a, **k):
        calls.append(a[1] if len(a) > 1 else a[0])
        return sh0(*a, **k)
    Q.sh = sh
    return calls


def test_sync_fast_path(tmp, bare):
    wt = clone(bare, tmp / "wt1")
    Q = load_queue(wt, bare)
    (wt / "done" / "X1.json").write_text("{}")
    assert Q.push_change(["done/X1.json"], "x1") is True
    assert Q._clean_mark().exists(), "no clean mark after a successful push"
    calls = traced(Q)
    Q.sync()
    assert "reset" not in calls and "clean" not in calls, calls
    # the branch moved: fast-forward, still no full reset
    other_pushes(bare, tmp, {"done/X2.json": "{}"})
    Q._mark_clean()
    calls.clear()
    Q.sync()
    assert (wt / "done" / "X2.json").exists() and "reset" not in calls and "merge" in calls, calls
    # a command wrote a file and died before pushing: the mark was used up by its sync, so the next sync cleans
    (wt / "claims" / "STRAY.json").write_text("{}")
    calls.clear()
    Q.sync()
    assert not (wt / "claims" / "STRAY.json").exists() and "reset" in calls and "clean" in calls
    # a stale mark is not trusted
    Q._mark_clean()
    os.utime(Q._clean_mark(), (time.time() - 3600, time.time() - 3600))
    (wt / "claims" / "STRAY.json").write_text("{}")
    Q.sync()
    assert not (wt / "claims" / "STRAY.json").exists()
    # an interrupted git command (stale index.lock) forces the full reset even with a mark
    Q._mark_clean()
    (wt / ".git" / "index.lock").write_text("")
    os.utime(wt / ".git" / "index.lock", (time.time() - 600, time.time() - 600))
    calls.clear()
    Q.sync()
    assert "reset" in calls
    print("ok   sync after a push: no reset/clean (none needed, or a fast-forward); full reset when unmarked/stale/interrupted")


def test_write_status_uses_mark(tmp, bare):
    wt = clone(bare, tmp / "wt2")
    Q = load_queue(wt, bare)
    Q._mark_clean()
    Q.load_tasks = lambda: (_ for _ in ()).throw(RuntimeError("stop here"))
    try:
        Q.write_status(force=True)
    except RuntimeError:
        pass
    assert not Q._clean_mark().exists(), "write_status left the clean mark"
    print("ok   a summary rebuild uses up the clean mark")


def run_done_many(Q, entries, tmp, name):
    f = tmp / f"{name}.json"
    f.write_text(json.dumps(entries))
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out):
        try:
            Q.cmd_done_many(argparse.Namespace(who="Ann", file=str(f)))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


def test_done_many(tmp, bare):
    wt = tmp / "wt3"
    Q = load_queue(wt, bare)          # no worktree yet: ensure_worktree clones it
    res = tmp / "res"
    res.mkdir()
    (res / "issue.json").write_text('{"reports": []}')
    head0 = git("rev-parse", "queue-state", cwd=bare).strip()
    ents = [{"id": t, "results": str(res), "items": 1, "tokens": 5, "notes": "n"} for t in ("T1", "T2", "T3", "T4")]
    code, out = run_done_many(Q, ents, tmp, "a")
    assert code == 2 and "NOT_DONE T3: claimed by Bob" in out and "ALREADY 1" in out and "DONE 2 tasks: T1 T2" in out, out
    log = git("log", "--format=%s", f"{head0}..queue-state", cwd=bare).split("\n")
    assert len([x for x in log if x]) == 1, log
    files = set(git("show", "--name-only", "--format=", "queue-state", cwd=bare).split())
    assert files == {"done/T1.json", "done/T2.json", "results/market_local/T1/issue.json",
                     "results/market_local/T2/issue.json"}, files
    rec = json.loads(git("show", "queue-state:done/T1.json", cwd=bare))
    assert rec["who"] == "Ann" and rec["items"] == 1 and rec["tokens"] == 5
    head1 = git("rev-parse", "queue-state", cwd=bare).strip()
    code, out = run_done_many(Q, ents[:2], tmp, "b")
    assert code in (0, None) and "ALREADY 2" in out and git("rev-parse", "queue-state", cwd=bare).strip() == head1, out
    print("ok   done-many: one commit, exact paths, no summaries; ALREADY skipped, NOT_DONE reported (exit 2); retry is a no-op")


def test_status_fast(tmp, bare):
    wt = clone(bare, tmp / "wt4")
    Q = load_queue(wt, bare)
    (wt / "STATUS.md").write_text("# Queue status\nfresh\n")
    (wt / "status.json").write_text(json.dumps({"generated": Q.now().isoformat()}))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert Q.status_fast(argparse.Namespace(refresh=False)) is True
    assert "fresh" in out.getvalue()
    assert Q.status_fast(argparse.Namespace(refresh=True)) is False
    (wt / "status.json").write_text(json.dumps({"generated": (Q.now() - dt.timedelta(minutes=10)).isoformat()}))
    assert Q.status_fast(argparse.Namespace(refresh=False)) is False
    # the real command: no lock taken while fresh (a held lock would make it hang)
    (wt / "status.json").write_text(json.dumps({"generated": Q.now().isoformat()}))
    import fcntl
    with open(str(wt) + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "queue.py"), "status"], capture_output=True,
                           text=True, timeout=30, env=dict(os.environ, QUEUE_WORKTREE=str(wt)))
    assert r.returncode == 0 and "fresh" in r.stdout, r.stdout + r.stderr
    print("ok   status: answered without the queue lock while fresh; rebuilt when old or --refresh")


def load_feeder(feed_dir):
    os.environ["MARKET_FEED_DIR"] = str(feed_dir)
    os.environ["MARKET_AUTO_CALIBRATE"] = "0"     # never a real calibration run (it would push to the queue)
    spec = importlib.util.spec_from_file_location("feeder_under_test", ROOT / "scripts" / "markets" / "feeder.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    real_q, real_fb = m.q, m.claim_fallback
    # no real fallback claims from tests: claim_fallback runs only once a test has replaced the module's q
    m.claim_fallback = lambda *a, **k: [] if m.q is real_q else real_fb(*a, **k)
    return m


class FakeQ:
    def __init__(self):
        self.calls, self.fail, self.refuse = [], False, set()

    def __call__(self, *args, timeout=600):
        self.calls.append(args)
        if args[0] == "done-many":
            ids = [e["id"] for e in json.load(open(args[args.index("--file") + 1]))]
            if self.fail:
                return subprocess.CompletedProcess(args, 1, "", "push failed")
            bad = [i for i in ids if i in self.refuse]
            out = f"DONE {len(ids) - len(bad)} tasks\n" + "".join(f"NOT_DONE {i}: claimed by Bob\n" for i in bad)
            return subprocess.CompletedProcess(args, 2 if bad else 0, out, "")
        if args[0] == "claim":
            return subprocess.CompletedProcess(args, 3, "NO WORK OPEN\n", "")
        return subprocess.CompletedProcess(args, 0, "DONE\n", "")


def feeder_state(F, who, **kw):
    d = F.sdir(who)
    s = {"who": who, "width": 4, "ready": [], "handed": {}, "finished": [], "empty_done": 0, "empties_pending": [],
         "stopping": False, "done": False, "notes": "", "pid": os.getpid(), "submits_pid": os.getpid(), "reader_min": 5.0}
    s.update(kw)
    F.save(d, s)
    return d


def test_feeder_finish(tmp):
    F = load_feeder(tmp / "feed")
    fq = FakeQ()
    F.q = fq
    F.compact_tsv.pending = lambda W: None
    real_run = subprocess.run
    F.subprocess.run = lambda cmd, **k: (subprocess.CompletedProcess(cmd, 0, "valid", "") if "validate_local.py" in
                                          " ".join(map(str, cmd)) else real_run(cmd, **k))
    nexts = []
    F.cmd_next = lambda a: nexts.append(a.wait)

    def handed(tid):
        W = tmp / tid
        (W / "out").mkdir(parents=True)
        (W / "regions.json").write_text("{}")
        (W / "out" / "issue.json").write_text(json.dumps({"reports": [{"rows": [1, 2]}, {"rows": [3], "distant": True}]}))
        return {"task_id": tid, "params_file": str(W / "p.json"), "workdir": str(W), "regions": 3,
                "at": F.now().isoformat()}
    d = feeder_state(F, "Ann", handed={"A1": handed("A1"), "A2": handed("A2")})
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        F.cmd_finish(argparse.Namespace(who="Ann", id="A1", tokens=7, notes="", next=True, brief=True, tsv=True))
    s = F.load(d)
    assert not fq.calls, f"finish ran a queue command while a feeder runs: {fq.calls}"
    assert [e["id"] for e in s["submit_pending"]] == ["A1"] and s["submit_pending"][0]["items"] == 2
    assert "A1" in s["finished"] and "A1" not in s["handed"]
    assert nexts and 0 <= nexts[0] <= F.WAIT_CAP, nexts
    # a feeder started before batched submits (no submits_pid), or none running: finish submits it itself
    s["submits_pid"] = None
    F.save(d, s)
    with contextlib.redirect_stdout(out):
        F.cmd_finish(argparse.Namespace(who="Ann", id="A2", tokens=7, notes="", next=False, brief=False, tsv=False))
    assert fq.calls and fq.calls[-1][0] == "done" and "A2" in F.load(d)["finished"]
    print("ok   feeder finish: queued for the feeder's batch while it runs (no queue command); submitted directly "
          "otherwise; --next waits at most MARKET_WAIT_CAP")


def test_submit_readings(tmp):
    F = load_feeder(tmp / "feed2")
    fq = FakeQ()
    F.q = fq
    t = time.time()
    pend = [{"id": f"R{i}", "results": "/x", "items": 1, "tokens": 0, "notes": "", "at": t} for i in range(3)]
    d = feeder_state(F, "Ann", submit_pending=pend)
    assert F.submit_readings("Ann", d) == 3 and not fq.calls, "submitted a small, young batch"
    fq.fail = True
    assert F.submit_readings("Ann", d, force=True) == 3 and len(F.load(d)["submit_pending"]) == 3
    fq.fail, fq.refuse = False, {"R1"}
    s = F.load(d)
    for e in s["submit_pending"]:
        e["at"] = t - 3600                          # old enough to go without force
    F.save(d, s)
    assert F.submit_readings("Ann", d) == 0
    s = F.load(d)
    assert s["submit_pending"] == [] and s["submitted"] == 2 and s["refused"] == ["R1"], s
    big = [{"id": f"B{i}", "results": "/x", "items": 1, "tokens": 0, "notes": "", "at": time.time()}
           for i in range(F.SUBMIT_BATCH)]
    s["submit_pending"] = big
    F.save(d, s)
    assert F.submit_readings("Ann", d) == 0 and F.load(d)["submitted"] == 2 + F.SUBMIT_BATCH
    print("ok   submit_readings: waits for a batch or its age; keeps readings on failure; drops NOT_DONE")


def test_run_stop_waits_for_submissions(tmp):
    F = load_feeder(tmp / "feed3")
    fq = FakeQ()
    fq.fail = True
    F.q = fq
    who = "Ann"
    d = feeder_state(F, who, submit_pending=[{"id": "S1", "results": "/x", "items": 1, "tokens": 0, "notes": "",
                                              "at": time.time()}])
    seen = []
    sleeps = [0]

    def fake_sleep(x):
        (d / "STOP").write_text("x")             # `run` clears an old STOP when it starts: ask to stop from here
        s = F.load(d)
        seen.append((bool(s.get("submit_pending")), bool(s.get("idle_stop")), bool(s.get("done"))))
        sleeps[0] += 1
        if sleeps[0] >= 2:
            fq.fail = False                      # the queue takes the batch on a later try
        if sleeps[0] > 20:
            raise RuntimeError("feeder did not finish")
    sleep0 = time.sleep
    time.sleep = fake_sleep                      # the feeder's `time` is this same module
    try:
        F.cmd_run(argparse.Namespace(who=who, budget="fixed", week_budget=None, deadline=None, notes="", stop_at=95.0,
                                     week_stop_at=97.0, max_width=4, fixed_width=4))
    finally:
        time.sleep = sleep0
    s = F.load(d)
    assert s["done"] and not s.get("submit_pending") and s.get("submitted") == 1, s
    assert not any(p and (i or dn) for p, i, dn in seen), f"idle/done while readings were unsubmitted: {seen}"
    print("ok   feeder stop: not idle or done until every finished reading is submitted")


def test_next_wait_cap(tmp):
    F = load_feeder(tmp / "feed4")
    F.WAIT_CAP = 1
    feeder_state(F, "Ann")
    t0 = time.time()
    with contextlib.redirect_stdout(io.StringIO()) as out:
        F.cmd_next(argparse.Namespace(who="Ann", wait=300, one=True, brief=True, tsv=True))
    assert time.time() - t0 < 15 and "WAIT" in out.getvalue(), out.getvalue()
    print("ok   next --wait 300 returns by MARKET_WAIT_CAP")


def test_bigger_batches(tmp):
    F = load_feeder(tmp / "feed9")
    assert F.SUBMIT_BATCH == 48 and F.SUBMIT_EVERY == 150 and F.SOLO_CHUNK == 12
    fq = FakeQ()
    F.q = fq
    t = time.time()
    rd = [{"id": f"R{i}", "results": "/x", "items": 1, "tokens": 0, "notes": "", "at": t - 100} for i in range(10)]
    d = feeder_state(F, "Ann", submit_pending=rd)
    em = [{"id": f"E{i}", "results": "/x", "items": 0, "tokens": 0, "notes": "empty"} for i in range(20)]
    # a running feeder (this process): empties wait with the readings (30 < 48, oldest 100 s < 150 s)
    assert F.submit_empties("Ann", d, em) == 30 and not fq.calls
    s = F.load(d)
    assert len(s["empties_pending"]) == 20 and all("at" in e for e in s["empties_pending"]), "not kept in state"
    # a failed commit keeps both kinds
    fq.fail = True
    assert F.submit_readings("Ann", d, force=True) == 30
    s = F.load(d)
    assert len(s["submit_pending"]) == 10 and len(s["empties_pending"]) == 20
    fq.fail = False
    # 18 more readings: 48 waiting -> ONE done-many with readings and empties together
    s["submit_pending"] += [{"id": f"S{i}", "results": "/x", "items": 1, "tokens": 0, "notes": "", "at": time.time()}
                            for i in range(18)]
    F.save(d, s)
    n0 = len(fq.calls)
    assert F.submit_readings("Ann", d) == 0
    dm = [c for c in fq.calls[n0:] if c[0] == "done-many"]
    assert len(dm) == 1, fq.calls[n0:]
    s = F.load(d)
    assert s["empty_done"] == 20 and s.get("submitted", 0) == 28 and not s["empties_pending"], s
    # age: a small batch goes once its oldest waited SUBMIT_EVERY
    s["submit_pending"] = [{"id": "OLD", "results": "/x", "items": 1, "tokens": 0, "notes": "", "at": time.time() - 151}]
    F.save(d, s)
    assert F.submit_readings("Ann", d) == 0
    # solo (and a stopping feeder): empties go at once
    s = F.load(d); s["solo"] = True; F.save(d, s)
    n0 = len(fq.calls)
    assert F.submit_empties("Ann", d, [{"id": "E99", "results": "/x", "items": 0, "tokens": 0, "notes": ""}]) == 0
    assert [c[0] for c in fq.calls[n0:]] == ["done-many"]
    # the feeder is gone (killed, crashed): release-left (lanes.py shutdown) and stop submit what still waits
    d = feeder_state(F, "Bo", pid=2 ** 22 + 12345, submits_pid=2 ** 22 + 12345,
                     submit_pending=[{"id": "W1", "results": "/x", "items": 1, "tokens": 0, "notes": "", "at": time.time()}],
                     empties_pending=[{"id": "W2", "results": "/x", "items": 0, "tokens": 0, "notes": "", "at": time.time()}])
    n0 = len(fq.calls)
    with contextlib.redirect_stdout(io.StringIO()):
        F.cmd_release_left(argparse.Namespace(who="Bo", why=None, tries=1))
    assert [c[0] for c in fq.calls[n0:]] == ["done-many"], fq.calls[n0:]
    s = F.load(d)
    assert not s["submit_pending"] and not s["empties_pending"] and s["empty_done"] == 1
    print("ok   bigger pushes: 48 / 150 s, empties ride with readings in one commit, solo submits at once, state kept; "
          "release-left submits what a gone feeder left waiting")


def test_q_kills_tree(tmp):
    F = load_feeder(tmp / "feed10")
    pidf = tmp / "child.pid"
    code = (f"import subprocess, sys, time; c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
            f"open({str(pidf)!r}, 'w').write(str(c.pid)); time.sleep(60)")
    kw = {"start_new_session": True} if os.name != "nt" else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    p = subprocess.Popen([sys.executable, "-c", code], **kw)
    for _ in range(100):
        if pidf.exists() and pidf.read_text():
            break
        time.sleep(0.1)
    child = int(pidf.read_text())
    F._kill_tree(p)
    p.wait(timeout=10)
    time.sleep(0.5)
    try:
        os.waitpid(child, os.WNOHANG)
    except ChildProcessError:
        pass
    alive = os.path.exists(f"/proc/{child}") and "Z" not in open(f"/proc/{child}/stat").read().split()[2]
    assert not alive, "the child of a timed-out queue command kept running"
    # and q() itself comes back as 124 on a timeout
    F.ROOT = tmp
    (tmp / "scripts").mkdir(exist_ok=True)
    (tmp / "scripts" / "queue.py").write_text("import time; time.sleep(30)")
    t0 = time.time()
    r = F.q("status", timeout=1)
    assert r.returncode == 124 and time.time() - t0 < 10, r
    print("ok   q(): a timed-out queue command is ended with its children (returncode 124)")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bare = setup(tmp)
        test_sync_fast_path(tmp, bare)
        test_write_status_uses_mark(tmp, bare)
        test_done_many(tmp, bare)
        test_status_fast(tmp, bare)
        test_feeder_finish(tmp)
        test_submit_readings(tmp)
        test_run_stop_waits_for_submissions(tmp)
        test_next_wait_cap(tmp)
        test_bigger_batches(tmp)
        if os.name != "nt":
            test_q_kills_tree(tmp)
    print("all ok")
