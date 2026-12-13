"""Stale git lock files in the queue folder (2026-12-11). A cloud container replaced while a queue command ran
`git fetch --depth 50 origin queue-state` left .git/shallow.lock behind; every later fetch then failed ("Another git
process seems to be running") and doctor.py reported "could not fetch the queue branch". queue.py's
_clear_interrupted_git() now removes such locks (shallow, index, HEAD, config, packed-refs, refs/**) when this
process holds the queue lock or the lock is older than GIT_LOCK_STALE_SECONDS (4 minutes by default), and leaves a
fresh one alone otherwise. Ported to main 2026-12-13 from branch claude/sleepy-cerf-ey3gjy.

Against a local bare repository (file://), no network, a few seconds:

  python3 scripts/tests/test_queue_git_locks.py

1. A stale .git/shallow.lock (and stale config.lock, HEAD.lock, refs/remotes/origin/queue-state.lock): sync()
   without the queue lock removes them and fetches.
2. A fresh .git/shallow.lock without the queue lock is left alone (the fetch is refused, the lock is still there).
3. `queue.py sync` (the doctor's queue-folder check runs exactly this) with a stale shallow.lock succeeds.
4. doctor.check_queue itself passes with a stale shallow.lock.
"""
import importlib.util, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for k, v in (("QUEUE_NO_LIMITS", "1"), ("QUEUE_ALLOW_LOCAL_CHANGES", "1"), ("QUEUE_NO_NET_PROBE", "1")):
    os.environ[k] = v
for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "NEWSPAPER_HOST", "QUEUE_FULL_CHECKOUT"):
    os.environ.pop(k, None)
OLD = time.time() - 600


def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, text=True, capture_output=True, check=True).stdout


def make_remote(tmp):
    bare = tmp / "remote.git"
    git("init", "--quiet", "--bare", str(bare), cwd=tmp)
    seed = tmp / "seed"
    git("clone", "--quiet", str(bare), str(seed), cwd=tmp)
    git("checkout", "--quiet", "-b", "queue-state", cwd=seed)
    (seed / "README.md").write_text("queue\n")
    (seed / "tasks").mkdir()
    (seed / "tasks" / "tasks.csv").write_text("task_id,type,status,priority,est_minutes,params\n")
    git("add", "-A", cwd=seed)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "seed", cwd=seed)
    git("push", "--quiet", "origin", "queue-state", cwd=seed)
    return bare, seed


def push_more(seed, n):
    (seed / f"f{n}.txt").write_text(f"{n}\n")
    git("add", "-A", cwd=seed)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", f"c{n}", cwd=seed)
    git("push", "--quiet", "origin", "queue-state", cwd=seed)
    return git("rev-parse", "HEAD", cwd=seed).strip()


def load_queue(wt, url):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    os.environ["QUEUE_REPO_URL"] = url
    spec = importlib.util.spec_from_file_location("q_locks", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.BRANCH, m.REPO_URL = "queue-state", url
    m.update_main = lambda: None
    m.owner_notice = lambda: None
    return m


def lock(path, mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("")
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def main():
    fails = []

    def check(cond, msg):
        print(("ok    " if cond else "FAIL  ") + msg)
        if not cond:
            fails.append(msg)

    with tempfile.TemporaryDirectory(prefix="qlocks_") as t:
        tmp = Path(t)
        bare, seed = make_remote(tmp)
        url = "file://" + str(bare)
        wt = tmp / "queue"
        Q = load_queue(wt, url)
        Q.HAVE_LOCK[0] = False
        Q.ensure_worktree()
        g = wt / ".git"

        # 1. stale locks, no queue lock: removed, fetch works
        head = push_more(seed, 1)
        stale = [lock(g / "shallow.lock", OLD), lock(g / "config.lock", OLD), lock(g / "HEAD.lock", OLD),
                 lock(g / "refs" / "remotes" / "origin" / "queue-state.lock", OLD)]
        try:
            Q.ensure_worktree()
            synced = True
        except Exception as e:
            synced, err = False, e
        check(synced, "sync with stale shallow/config/HEAD/ref locks succeeds" + ("" if synced else f": {err}"))
        check(not any(p.exists() for p in stale), "the stale locks are removed")
        check(git("rev-parse", "HEAD", cwd=wt).strip() == head, "the queue folder is at the branch's new head")

        # 2. a fresh shallow.lock without the queue lock: left alone (a live fetch may own it)
        push_more(seed, 2)
        fresh = lock(g / "shallow.lock")
        check(not Q._clear_interrupted_git(), "_clear_interrupted_git reports nothing cleared for a fresh lock")
        check(fresh.exists(), "a fresh shallow.lock (no queue lock) is left alone")
        try:
            Q.sync()
            refused = False
        except RuntimeError:
            refused = True
        check(refused and fresh.exists(), "the fetch is refused while the fresh lock stands, and the lock stays")
        fresh_ix = lock(g / "index.lock")
        Q._clear_interrupted_git()
        check(fresh_ix.exists(), "a fresh index.lock without the queue lock is left alone too")
        fresh.unlink(); fresh_ix.unlink()

        # 3. `queue.py sync`, as the doctor runs it, with a stale shallow.lock
        head = push_more(seed, 3)
        lock(g / "shallow.lock", OLD)
        env = dict(os.environ, QUEUE_WORKTREE=str(wt), QUEUE_REPO_URL=url)
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "queue.py"), "sync"], cwd=ROOT, env=env,
                           text=True, capture_output=True, timeout=300)
        check(r.returncode == 0, "`queue.py sync` with a stale shallow.lock succeeds"
              + ("" if r.returncode == 0 else ": " + (r.stderr or r.stdout).strip()[-400:]))
        check(not (g / "shallow.lock").exists(), "and the lock is gone")
        check(git("rev-parse", "HEAD", cwd=wt).strip() == head, "and the queue folder is at the new head")

        # 4. the doctor's own queue-folder check
        head = push_more(seed, 4)
        lock(g / "shallow.lock", OLD)
        os.environ["_DOCTOR_QWT"] = "1"
        spec = importlib.util.spec_from_file_location("doctor_locks", ROOT / "scripts" / "doctor.py")
        D = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(D)
        Q.WT = Path(wt)
        try:
            okq = D.check_queue(Q, type("A", (), {"who": "test"})())
        except Exception as e:
            okq = False
            print("      doctor.check_queue raised:", repr(e))
        check(okq is not False, "doctor's queue check passes with a stale shallow.lock")
        check(git("rev-parse", "HEAD", cwd=wt).strip() == head, "and the queue folder is at the new head")

    print("\nall passed" if not fails else f"\n{len(fails)} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
