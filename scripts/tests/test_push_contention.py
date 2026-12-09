"""Tests: a busy queue branch is contention, not a setup problem, and the doctor stops only for real blockers.
Local bare repositories and stand-ins; no network. About half a minute.

  python3 scripts/tests/test_push_contention.py

1. queue.push_error_kind(): non-fast-forward / "fetch first" / "remote contains work" are contention; a permission or
   login refusal is auth; anything else is other.
2. queue.push_change(): keeps fetching, rebasing and retrying past `retries` while within `patience` (jittered
   backoff); stops at once on an auth refusal (LAST_PUSH_KIND "auth"); gives up as "contention" when patience runs out.
3. queue.push_permission(): a race-free dry run to a new branch name: True for a writable remote even while others
   push; False for a remote that isn't there.
4. queue.py check: a push that keeps losing races, with write access fine, prints WARN and SETUP OK (exit 0).
5. doctor.py: the dry-run push check warns on contention and fails only on a permission refusal; the setup check's
   busy-branch WARN is a warning; low disk is a warning; report() prints READY with a WARNINGS list and the rule for
   agents when there are only warnings, and NOT READY (still with the start command) when there is a blocker.
6. Many lanes on one machine: N processes sharing ONE queue clone (each taking the queue lock, as queue.py's __main__
   does) and two other machines push at the same time; each also appends to released/log.csv (union merge). Every
   change lands, every log line survives, and no git lock file is left behind.
7. A stalled network git call no longer holds the machine's queue lock forever: sh(timeout=) returns 124, and
   push_change against a remote whose receive-pack hangs gives up within its patience.
"""
import contextlib, importlib.util, io, os, subprocess, sys, tempfile, threading, time, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ["DOCTOR_FAST"] = "1"
for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "NEWSPAPER_HOST"):
    os.environ.pop(k, None)


def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, text=True, capture_output=True, check=True).stdout


def setup(tmp):
    bare = tmp / "remote.git"
    git("init", "--quiet", "--bare", str(bare), cwd=tmp)
    seed = tmp / "seed"
    git("clone", "--quiet", str(bare), str(seed), cwd=tmp)
    git("checkout", "--quiet", "-b", "queue-state", cwd=seed)
    for f in ("STATUS.md", "status.json", "progress.json", "tasks.txt"):
        (seed / f).write_text("seed\n")
    git("add", "-A", cwd=seed)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "seed", cwd=seed)
    git("push", "--quiet", "origin", "queue-state", cwd=seed)
    return bare


def clone(bare, path):
    git("clone", "--quiet", "--branch", "queue-state", str(bare), str(path), cwd=path.parent)
    git("config", "user.name", "t", cwd=path)
    git("config", "user.email", "t@t", cwd=path)
    return path


def load_queue(wt):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location(f"q_contention_{wt.name}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT, m.BRANCH = wt, "queue-state"
    return m


def load_doctor():
    spec = importlib.util.spec_from_file_location(f"doctor_t{time.time_ns()}", ROOT / "scripts" / "doctor.py")
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    return d


NONFF = ("To github.com:captgouda24/Newspaper-scans.git\n ! [rejected]        HEAD -> queue-state (fetch first)\n"
         "error: failed to push some refs to 'github.com:captgouda24/Newspaper-scans.git'\nhint: Updates were rejected "
         "because the remote contains work that you do not have locally.")
AUTH = ("remote: Permission to captgouda24/Newspaper-scans.git denied to someone.\n"
        "fatal: unable to access 'https://github.com/captgouda24/Newspaper-scans.git/': The requested URL returned error: 403")


def test_classify(tmp):
    Q = load_queue(clone(setup(tmp), tmp / "wt0"))
    assert Q.push_error_kind(NONFF) == "contention"
    assert Q.push_error_kind(" ! [rejected] HEAD -> queue-state (non-fast-forward)") == "contention"
    assert Q.push_error_kind(AUTH) == "auth"
    assert Q.push_error_kind("fatal: could not read Username for 'https://github.com': terminal prompts disabled") == "auth"
    assert Q.push_error_kind("fatal: unable to access: Could not resolve host: github.com") == "other"
    print("1. push_error_kind: ok")


def fake_pushes(Q, outcomes):
    """Make the first len(outcomes) `git push` calls fail with those messages; later ones run for real."""
    real, calls = Q.sh, []

    def sh(*args, **kw):
        if args[:2] == ("git", "push") and "--dry-run" not in args:
            calls.append(1)
            if len(calls) <= len(outcomes):
                return subprocess.CompletedProcess(args, 1, "", outcomes[len(calls) - 1])
        return real(*args, **kw)
    Q.sh = sh
    return calls


def test_push_change(tmp):
    bare = setup(tmp)
    wt = clone(bare, tmp / "wt1")
    Q = load_queue(wt)
    calls = fake_pushes(Q, [NONFF] * 6)
    (wt / "mine.json").write_text("1\n")
    assert Q.push_change(["mine.json"], "mine", retries=2, patience=60) is True, "gave up within its patience"
    assert len(calls) == 7 and Q.LAST_PUSH_KIND == "", (len(calls), Q.LAST_PUSH_KIND)
    assert (clone(bare, tmp / "chk1") / "mine.json").exists()
    # an auth refusal ends it at once
    wt2 = clone(bare, tmp / "wt2")
    Q2 = load_queue(wt2)
    calls = fake_pushes(Q2, [AUTH] * 10)
    (wt2 / "mine2.json").write_text("2\n")
    assert Q2.push_change(["mine2.json"], "mine2", retries=5, patience=60) is False
    assert len(calls) == 1 and Q2.LAST_PUSH_KIND == "auth" and "denied" in Q2.LAST_PUSH_ERROR
    # contention that outlasts retries and patience: False, as contention
    wt3 = clone(bare, tmp / "wt3")
    Q3 = load_queue(wt3)
    calls = fake_pushes(Q3, [NONFF] * 1000)
    (wt3 / "mine3.json").write_text("3\n")
    t0 = time.time()
    assert Q3.push_change(["mine3.json"], "mine3", retries=3, patience=2) is False
    assert Q3.LAST_PUSH_KIND == "contention" and len(calls) >= 3 and time.time() - t0 < 30
    # real races: another clone pushes every 0.1 s while ours goes through
    stop = []

    def pusher():
        o = clone(bare, tmp / "other")
        i = 0
        while not stop:
            i += 1
            (o / f"o{i}.txt").write_text(str(i))
            subprocess.run(["git", "add", "-A"], cwd=o, capture_output=True)
            subprocess.run(["git", "commit", "-qm", f"o{i}"], cwd=o, capture_output=True)
            if subprocess.run(["git", "push", "-q", "origin", "HEAD:queue-state"], cwd=o, capture_output=True).returncode:
                subprocess.run(["git", "pull", "-q", "--rebase", "origin", "queue-state"], cwd=o, capture_output=True)
            time.sleep(0.1)
    th = threading.Thread(target=pusher, daemon=True)
    th.start()
    time.sleep(1)
    wt4 = clone(bare, tmp / "wt4")
    Q4 = load_queue(wt4)
    ok4, perm = [], []
    for k in range(5):
        (wt4 / f"race{k}.json").write_text(str(k))
        ok4.append(Q4.push_change([f"race{k}.json"], f"race {k}", retries=2, patience=30))
        perm.append(Q4.push_permission(wt4))
    stop.append(1)
    th.join(10)
    assert all(ok4), ok4
    assert all(p[0] for p in perm), perm
    print("2. push_change: patient on contention, immediate on auth: ok")
    print("3. push_permission during races: ok")
    git("remote", "set-url", "origin", str(tmp / "nowhere.git"), cwd=wt4)
    good, err = Q4.push_permission(wt4)
    assert not good and Q4.push_error_kind(err) != "auth", err


def test_check_warns(tmp):
    bare = setup(tmp)
    wt = clone(bare, tmp / "wtc")
    (wt / "collaborators").mkdir()
    Q = load_queue(wt)
    os.environ["QUEUE_NO_NET_PROBE"] = "1"
    Q.ensure_worktree = lambda: None
    Q.write_status = lambda *a, **k: ""

    def busy(paths, message, **kw):
        Q.LAST_PUSH_KIND = "contention"
        return False
    Q.push_change = busy
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            Q.cmd_check(types.SimpleNamespace(who="Jane Roe"))
            code = 0
        except SystemExit as e:
            code = e.code
    out = buf.getvalue()
    assert code == 0 and "WARN    the queue branch was busy" in out and "SETUP OK" in out and "FAILED" not in out, out

    def refused(paths, message, **kw):
        Q.LAST_PUSH_KIND, Q.LAST_PUSH_ERROR = "auth", AUTH
        return False
    Q.push_change = refused
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            Q.cmd_check(types.SimpleNamespace(who="Jane Roe"))
            code = 0
        except SystemExit as e:
            code = e.code
    assert code == 1 and "FAILED  could not push" in buf.getvalue(), buf.getvalue()
    print("4. queue.py check: busy branch is WARN + SETUP OK, a refusal is FAILED: ok")


def test_doctor(tmp):
    d = load_doctor()
    a = types.SimpleNamespace(who="Jane Roe", engine=None, no_fix=True, skip_network=True)
    d.run = lambda *args, **kw: (0, "")              # `queue.py sync` succeeds
    fq = types.SimpleNamespace(WT=str(tmp / "qwt"), _writable=lambda p: True,
                               push_permission=lambda wt: (False, NONFF),
                               push_error_kind=load_queue(clone(setup(tmp), tmp / "wtd")).push_error_kind,
                               push_refusal_advice=lambda out, who: "ask the owner to add you as a collaborator")
    with contextlib.redirect_stdout(io.StringIO()):
        assert d.check_queue(fq, a) is True
    assert not d.FAILS and len(d.WARNS) == 1, (d.FAILS, d.WARNS)
    fq.push_permission = lambda wt: (False, AUTH)
    with contextlib.redirect_stdout(io.StringIO()):
        assert d.check_queue(fq, a) is False
    assert len(d.FAILS) == 1 and "cannot push" in d.FAILS[0]
    # the setup check's busy-branch WARN
    d = load_doctor()
    d.run = lambda *args, **kw: (0, "WARN    the queue branch was busy (other people pushing at the same moment)\nSETUP OK")
    with contextlib.redirect_stdout(io.StringIO()):
        assert d.setup_check(types.SimpleNamespace(push_refusal_advice=lambda *x: ""), a) is True
    assert not d.FAILS and d.WARNS and "busy" in d.WARNS[0]
    # low disk: a warning
    d.shutil = types.SimpleNamespace(disk_usage=lambda p: types.SimpleNamespace(free=2e9), which=lambda x: None)
    with contextlib.redirect_stdout(io.StringIO()):
        d.check_disk()
    assert not d.FAILS and any("GB free" in w for w in d.WARNS), d.WARNS
    # report(): warnings only -> READY, with the warnings, the rule for agents and the start command
    q = d.load_queue()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = d.report(q, a, "claude", True)
    out = buf.getvalue()
    assert rc == 0 and out.rstrip().splitlines()[-1] == "READY", out
    assert "WARNINGS (not reasons to stop):" in out
    assert d.AGENT_RULE in out and "start the run unless this prints NOT READY" in out
    assert "lanes.py --who \"Jane Roe\" --engine claude" in out and "Automatic deletion of regenerable caches" in out
    # a blocker -> NOT READY, still with the start command
    d.FAILS.append("x")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = d.report(q, a, "claude", True)
    out = buf.getvalue()
    assert rc == 1 and "NOT READY: 1 blocker" in out and "NEXT: start working" in out and out.rstrip().splitlines()[-1] != "READY"
    print("5. doctor: contention and low disk are warnings, a refusal is a blocker; READY / NOT READY report: ok")


LANE = r"""
import importlib.util, os, sys, time
from pathlib import Path
spec = importlib.util.spec_from_file_location("q_lane", sys.argv[1])
Q = importlib.util.module_from_spec(spec); spec.loader.exec_module(Q)
Q.WT, Q.BRANCH = Path(os.environ["QUEUE_WORKTREE"]), "queue-state"
name, n = sys.argv[2], int(sys.argv[3])
ok = 0
for i in range(n):
    lk = Q.take_lock(); Q.HAVE_LOCK[0] = lk is not None
    try:
        Q.ensure_worktree()
        (Q.WT / "done").mkdir(exist_ok=True)
        (Q.WT / "done" / f"{name}-{i}.json").write_text("x")
        (Q.WT / "released").mkdir(exist_ok=True)
        with open(Q.WT / "released" / "log.csv", "a") as fh:
            fh.write(f"{name},{i}\n")
        ok += Q.push_change([f"done/{name}-{i}.json", "released"], f"queue: {name} finished {i}", patience=120)
    finally:
        if lk: lk.close()
print("OK", ok)
"""


def test_many_lanes(tmp, lanes=6, machines=2, each=4):
    bare = setup(tmp)
    shared = clone(bare, tmp / "shared")
    git("config", "remote.origin.url", str(bare), cwd=shared)
    others = [clone(bare, tmp / f"m{k}") for k in range(machines)]
    lane_py = tmp / "lane.py"
    lane_py.write_text(LANE)
    env = dict(os.environ, QUEUE_REPO_URL=str(bare), GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t")
    t0 = time.time()
    procs = [subprocess.Popen([sys.executable, str(lane_py), str(ROOT / "scripts" / "queue.py"), f"lane{k}", str(each)],
                              env=dict(env, QUEUE_WORKTREE=str(shared)), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True) for k in range(lanes)]
    procs += [subprocess.Popen([sys.executable, str(lane_py), str(ROOT / "scripts" / "queue.py"), f"mach{k}", str(each)],
                               env=dict(env, QUEUE_WORKTREE=str(o)), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True) for k, o in enumerate(others)]
    outs = [p.communicate(timeout=600) for p in procs]
    took = time.time() - t0
    for p, (o, e) in zip(procs, outs):
        assert p.returncode == 0 and o.strip() == f"OK {each}", (p.returncode, o, e[-2000:])
    chk = clone(bare, tmp / "chk-lanes")
    n = lanes + machines
    assert len(list((chk / "done").glob("*.json"))) == n * each
    lines = (chk / "released" / "log.csv").read_text().split()
    assert len(lines) == n * each and len(set(lines)) == n * each, lines
    assert not list((shared / ".git").glob("*.lock")) and not (shared / ".git" / "rebase-merge").exists()
    print(f"6. {lanes} lanes on one clone + {machines} machines, {n * each} pushes: all landed, released/log.csv "
          f"union-merged, no git lock left ({took:.1f} s): ok")


def test_net_timeout(tmp):
    bare = setup(tmp)
    wt = clone(bare, tmp / "wtn")
    Q = load_queue(wt)
    r = Q.sh(sys.executable, "-c", "import time; time.sleep(5)", check=False, timeout=0.5)
    assert r.returncode == 124 and "timed out" in r.stderr, r
    git("config", "remote.origin.receivepack", "sleep 20 && git-receive-pack", cwd=wt)
    Q.GIT_NET_TIMEOUT = 1.0
    (wt / "x.json").write_text("x")
    t0 = time.time()
    with contextlib.redirect_stderr(io.StringIO()):
        ok = Q.push_change(["x.json"], "x", retries=2, patience=3)
    took = time.time() - t0
    assert not ok and Q.LAST_PUSH_KIND == "contention" and took < 15, (ok, Q.LAST_PUSH_KIND, took)
    print(f"7. a hung push gives up after its patience ({took:.1f} s) instead of holding the queue lock: ok")


if __name__ == "__main__":
    for f in (test_classify, test_push_change, test_check_warns, test_doctor, test_many_lanes, test_net_timeout):
        with tempfile.TemporaryDirectory() as t:
            f(Path(t))
    print("all ok")
