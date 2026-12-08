"""Tests of scripts/queue.py push_change and sync on a busy queue branch, against a local bare repository: no network,
no real queue. Under 30 seconds.

  python3 scripts/tests/test_queue_push.py

1. Someone else pushed first and both commits rewrote STATUS.md, status.json and progress.json: the push goes
   through on the first retry, with upstream's summary files and both sides' own files, without write_status().
2. A change of only the summary files that loses the race leaves nothing to push and counts as done.
3. A real conflict (the same task file changed on both sides) returns False and leaves the worktree clean.
4. A worktree left in the middle of a rebase (a queue command killed mid-push) is recovered by sync().
5. Race: 4 processes each push 6 changes as fast as they can; every change lands.
"""
import importlib.util, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUMMARY = ("STATUS.md", "status.json", "progress.json")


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
    (seed / "tasks.txt").write_text("t1 open\n")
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
    spec = importlib.util.spec_from_file_location(f"queue_under_test_{wt.name}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.WT = wt
    m.BRANCH = "queue-state"
    return m


def other_pushes(bare, tmp, name, files):
    o = tmp / f"other-{name}"
    if not o.exists():
        clone(bare, o)
    git("pull", "--quiet", "--rebase", "origin", "queue-state", cwd=o)
    for f, txt in files.items():
        (o / f).write_text(txt)
    git("add", "-A", cwd=o)
    git("commit", "--quiet", "-m", f"other {name}", cwd=o)
    git("push", "--quiet", "origin", "HEAD:queue-state", cwd=o)


def write_summaries(wt, txt):
    for f in SUMMARY:
        (wt / f).write_text(txt)


def test_summary_conflict_takes_upstream(tmp, bare):
    wt = clone(bare, tmp / "wt1")
    Q = load_queue(wt)
    calls = []
    Q.write_status = lambda: calls.append(1)        # must not be called on the retry path
    other_pushes(bare, tmp, "a", {"done_a.json": "a\n", **{f: "upstream\n" for f in SUMMARY}})
    (wt / "done_b.json").write_text("b\n")
    write_summaries(wt, "ours\n")
    assert Q.push_change(["done_b.json", *SUMMARY], "finish b") is True
    assert not calls, "write_status() ran during the retry"
    check = clone(bare, tmp / "check1")
    assert (check / "done_a.json").exists() and (check / "done_b.json").exists()
    assert all((check / f).read_text() == "upstream\n" for f in SUMMARY)
    print("ok   summary-file conflict: upstream copy taken, both changes kept, no rebuild")


def test_summary_only_change(tmp, bare):
    wt = clone(bare, tmp / "wt2")
    Q = load_queue(wt)
    other_pushes(bare, tmp, "a", {f: "upstream2\n" for f in SUMMARY})
    write_summaries(wt, "ours2\n")
    assert Q.push_change(list(SUMMARY), "status refresh") is True
    print("ok   status-only change that lost the race: nothing left to push, counted as done")


def test_real_conflict(tmp, bare):
    wt = clone(bare, tmp / "wt3")
    Q = load_queue(wt)
    other_pushes(bare, tmp, "a", {"tasks.txt": "t1 claimed by a\n"})
    (wt / "tasks.txt").write_text("t1 claimed by b\n")
    assert Q.push_change(["tasks.txt"], "claim t1") is False
    assert not (wt / ".git" / "rebase-merge").exists()
    assert git("status", "--porcelain", cwd=wt).strip() == ""
    assert (wt / "tasks.txt").read_text() == "t1 claimed by a\n"
    print("ok   real conflict: refused, worktree reset to upstream")


def test_sync_recovers_from_interrupted_rebase(tmp, bare):
    wt = clone(bare, tmp / "wt4")
    Q = load_queue(wt)
    other_pushes(bare, tmp, "a", {f: "upstream4\n" for f in SUMMARY})
    write_summaries(wt, "ours4\n")
    git("add", "-A", cwd=wt)
    git("commit", "--quiet", "-m", "x", cwd=wt)
    git("fetch", "--quiet", "origin", cwd=wt)
    r = subprocess.run(["git", "rebase", "origin/queue-state"], cwd=wt, capture_output=True, text=True)
    assert r.returncode != 0 and (wt / ".git" / "rebase-merge").exists()   # stuck as after a kill
    Q.sync()
    assert not (wt / ".git" / "rebase-merge").exists()
    assert git("status", "--porcelain", cwd=wt).strip() == ""
    print("ok   sync() finishes off a worktree left mid-rebase")


RACER = r'''
import importlib.util, os, sys
from pathlib import Path
wt = Path(sys.argv[1]); name = sys.argv[2]; root = Path(sys.argv[3])
os.environ["QUEUE_WORKTREE"] = str(wt)
spec = importlib.util.spec_from_file_location("q", root / "scripts" / "queue.py")
Q = importlib.util.module_from_spec(spec); spec.loader.exec_module(Q)
Q.WT, Q.BRANCH = wt, "queue-state"
fails = 0
for i in range(6):
    Q.sync()
    (wt / f"done_{name}_{i}.json").write_text("x\n")
    for f in ("STATUS.md", "status.json", "progress.json"):
        (wt / f).write_text(f"{name} {i}\n")
    if not Q.push_change([f"done_{name}_{i}.json", "STATUS.md", "status.json", "progress.json"], f"{name} {i}"):
        fails += 1
print(fails)
'''


def test_race(tmp, bare):
    script = tmp / "racer.py"
    script.write_text(RACER)
    procs = []
    for k in range(4):
        wt = clone(bare, tmp / f"race{k}")
        procs.append(subprocess.Popen([sys.executable, str(script), str(wt), f"r{k}", str(ROOT)],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
    fails = [int(p.communicate()[0].strip() or 99) for p in procs]
    check = clone(bare, tmp / "check5")
    landed = sorted(p.name for p in check.glob("done_r*_*.json"))
    assert sum(fails) == 0 and len(landed) == 24, (fails, len(landed))
    print("ok   4 racing processes x 6 changes: all 24 landed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        bare = setup(tmp)
        test_summary_conflict_takes_upstream(tmp, bare)
        test_summary_only_change(tmp, bare)
        test_real_conflict(tmp, bare)
        test_sync_recovers_from_interrupted_rebase(tmp, bare)
        test_race(tmp, bare)
