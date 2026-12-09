"""Tests of scripts/queue.py push_change and sync on a busy queue branch, against a local bare repository: no network,
no real queue. Under 30 seconds.

  python3 scripts/tests/test_queue_push.py

1. Someone else pushed first and both commits rewrote STATUS.md, status.json and progress.json: the push goes
   through on the first retry, with upstream's summary files and both sides' own files, without write_status().
2. A change of only the summary files that loses the race leaves nothing to push and counts as done.
3. A real conflict (the same task file changed on both sides) returns False and leaves the worktree clean.
4. A worktree left in the middle of a rebase (a queue command killed mid-push) is recovered by sync().
5. Race: 4 processes each push 6 changes as fast as they can; every change lands.
6. GIT_EDITOR=false in the environment (some agent harnesses set it) does not break the summary-conflict retry.
7. A stale .git/index.lock (a command killed mid-git) is removed by sync() while the queue lock is held.
8. write_status() skips the full rebuild while status.json is fresh, rebuilds when it is old or forced.
9. A claim past its time limit stops pushing at once and leaves the worktree clean.
10. claim --prefer (batches already pre-located from bulk OCR): claim_many takes some of their issues (at most
    QUEUE_CLAIM_PREFER_SHARE of the picks), the rest in the usual order; without --prefer the order is unchanged.
11. Batch picks (_claim_picks): re-reads first; preferred issues drawn at random, at most the preferred share of the
    picks and about QUEUE_CLAIM_PREFER_TAKE of those in view (not the same few for every claimer); the others from
    the first QUEUE_CLAIM_WINDOW candidates, weighted toward the front.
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


def test_git_editor_false(tmp, bare):
    wt = clone(bare, tmp / "wt6")
    Q = load_queue(wt)
    other_pushes(bare, tmp, "a", {"done_c.json": "c\n", **{f: "upstream6\n" for f in SUMMARY}})
    (wt / "done_d.json").write_text("d\n")
    write_summaries(wt, "ours6\n")
    old = os.environ.get("GIT_EDITOR")
    os.environ["GIT_EDITOR"] = "false"
    try:
        assert Q.push_change(["done_d.json", *SUMMARY], "finish d") is True
    finally:
        os.environ.pop("GIT_EDITOR") if old is None else os.environ.update(GIT_EDITOR=old)
    print("ok   GIT_EDITOR=false in the environment: summary conflict still settled")


def test_stale_index_lock(tmp, bare):
    wt = clone(bare, tmp / "wt7")
    Q = load_queue(wt)
    (wt / ".git" / "index.lock").write_text("")
    Q.HAVE_LOCK[0] = True
    Q.sync()
    assert not (wt / ".git" / "index.lock").exists()
    (wt / ".git" / "index.lock").write_text("")
    Q.HAVE_LOCK[0] = False                       # no queue lock and a fresh index.lock: maybe in use, leave it
    Q._clear_interrupted_git()
    assert (wt / ".git" / "index.lock").exists()
    (wt / ".git" / "index.lock").unlink()
    print("ok   stale index.lock removed under the queue lock, a fresh one left alone without it")


def test_empty_index(tmp, bare):
    wt = clone(bare, tmp / "wt_ix")
    Q = load_queue(wt)
    (wt / ".git" / "index").write_bytes(b"")     # what a killed write or a full disk left behind on 2026-12-08
    Q.sync()
    r = subprocess.run(["git", "status", "--porcelain"], cwd=wt, capture_output=True, text=True)
    assert r.returncode == 0 and (wt / ".git" / "index").stat().st_size > 32, r.stderr
    print("ok   empty .git/index dropped and rebuilt by sync")


def test_status_debounce(tmp, bare):
    import datetime as dt, json, time
    wt = clone(bare, tmp / "wt8")
    Q = load_queue(wt)
    calls = []
    Q.load_tasks = lambda: (calls.append(1), [])[1]      # the expensive part of a rebuild
    (wt / "STATUS.md").write_text("# fresh\n")
    (wt / "status.json").write_text(json.dumps({"generated": Q.now().isoformat()}))
    t0 = time.time()
    assert Q.write_status() == "# fresh" and not calls and time.time() - t0 < 1
    (wt / "status.json").write_text(json.dumps({"generated": (Q.now() - dt.timedelta(minutes=10)).isoformat()}))
    try:
        Q.write_status()
    except Exception:
        pass        # the rest of a rebuild needs a real queue; reaching load_tasks() is what is tested
    assert calls, "an old status.json was not rebuilt"
    calls.clear()
    (wt / "status.json").write_text(json.dumps({"generated": Q.now().isoformat()}))
    try:
        Q.write_status(force=True)
    except Exception:
        pass
    assert calls, "force did not rebuild"
    print("ok   status rebuild skipped while fresh, done when old or forced")


def test_claim_deadline(tmp, bare):
    import time
    wt = clone(bare, tmp / "wt9")
    Q = load_queue(wt)
    other_pushes(bare, tmp, "a", {"tasks.txt": "t9 other\n"})
    (wt / "claim_x.json").write_text("x\n")
    Q.CLAIM_DEADLINE[0] = time.time() - 1
    t0 = time.time()
    assert Q.push_change(["claim_x.json"], "claim x") is False
    assert time.time() - t0 < 15 and git("status", "--porcelain", cwd=wt).strip() == ""
    Q.CLAIM_DEADLINE[0] = float("inf")
    print("ok   claim past its time limit: gave up at once, worktree clean")


def test_claim_prefer(tmp):
    import gzip, json, types
    wt = tmp / "wt10"
    (wt / "tasks" / "sources").mkdir(parents=True)
    Q = load_queue(wt)
    rows = [("sn1", f"1880010{d}01", "early_ver01") for d in range(1, 8)] + [("sn2", "1880020101", "bulk_ver01"),
                                                                            ("sn2", "1880020201", "bulk_ver01")]
    with gzip.open(wt / "tasks" / "sources" / "idx.tsv.gz", "wt") as f:
        f.write("date\tlccn\tedition\tn_pages\tbatch\treel\tdateed\n")
        for lccn, de, b in rows:
            f.write(f"{de[:4]}-{de[4:6]}-{de[6:8]}\t{lccn}\t1\t4\t{b}\tr1\t{de}\n")
    (wt / "tasks" / "sources" / "ml.json").write_text(json.dumps(
        {"type": "market_local", "index": "tasks/sources/idx.tsv.gz", "id_prefix": "ML", "pages_per_task": 0,
         "priority": -1, "status": "ready"}))
    Q.calibrated = lambda who, tp: True
    Q.write_status = lambda *a, **k: None
    Q.main_commit = lambda: "x"
    Q.push_change = lambda paths, msg, retries=12: True
    pf = tmp / "prefer.txt"
    pf.write_text("bulk_ver01\nother_ver02\n")
    assert Q.prefer_batches(types.SimpleNamespace(prefer=str(pf))) == {"bulk_ver01", "other_ver02"}
    assert Q.prefer_batches(types.SimpleNamespace(prefer="a, b")) == {"a", "b"}
    assert Q.prefer_batches(types.SimpleNamespace()) == frozenset()
    a = types.SimpleNamespace(who="Claude test", type="market_local", prefer=str(pf))
    Q.CLAIM_PREFER_TAKE = 1.0      # 2 preferred issues in view: may take both (test 11 covers the default)
    got = [t["claimed"] for t in Q.claim_many(a, 4)]     # half the picks preferred, the rest in the usual order
    assert sorted(g for g in got if g.startswith("ML_sn2_")) == ["ML_sn2_18800201e1", "ML_sn2_18800202e1"], got
    assert len(got) == 4 and sum(g.startswith("ML_sn1_") for g in got) == 2, got
    got = [t["claimed"] for t in Q.claim_many(a, 3)]     # preferred batch used up: the usual order
    assert len(got) == 3 and all(t.startswith("ML_sn1_") for t in got), got
    plain = [t["claimed"] for t in Q.claim_many(types.SimpleNamespace(who="Claude test", type="market_local"), 2)]
    assert len(plain) == 2 and all(t.startswith("ML_sn1_") for t in plain), plain
    print("ok   claim --prefer: half the picks from pre-located batches, the rest in the usual order")


def test_claim_picks():
    import collections, random
    Q = load_queue(Path(tempfile.gettempdir()))
    def pool(n_first, n_pref, n_rest, prio=5):
        out = [((-2, 0, f"F{i}", 0), {"task_id": f"F{i}"}, None) for i in range(n_first)]
        out += [((prio, 1, "", i - n_pref), None, ("s", {}, (f"P{i}",))) for i in range(n_pref)]
        out += [((prio, 1, "", i), None, ("s", {}, (f"R{i}",))) for i in range(n_rest)]
        return sorted(out, key=lambda x: x[0])
    tid = lambda x: x[1]["task_id"] if x[1] else x[2][2][0]
    random.seed(1)
    # re-reads first; preferred at most half; the rest only from the first W, front-weighted
    p = pool(3, 400, 5000)
    ranks, counts = [], collections.Counter()
    for _ in range(300):
        got = [tid(x) for x in Q._claim_picks(p, 48, window=2000, share=0.5, take=0.25)]
        assert len(got) == 48 == len(set(got)), got
        assert got[:3] == ["F0", "F1", "F2"], got[:3]
        pr = [g for g in got if g[0] == "P"]
        assert len(pr) == round(45 * 0.5) == 22, len(pr)
        rr = [int(g[1:]) for g in got if g[0] == "R"]
        assert max(rr) < 2000, max(rr)
        ranks += rr
        counts.update(pr)
    ranks.sort()
    med = ranks[len(ranks) // 2]
    assert 450 < med < 700, med                       # linear decay: median about 0.29 W
    assert sum(r < 500 for r in ranks) > 3 * sum(r >= 1500 for r in ranks)
    assert len(counts) > 300 and max(counts.values()) < 60, (len(counts), max(counts.values()))   # spread, not a fixed set
    # few preferred in view: about a quarter of them, at random, so claimers don't all take the same few
    p = pool(0, 5, 3000)
    seen, sizes = collections.Counter(), []
    for _ in range(2000):
        got = [tid(x) for x in Q._claim_picks(p, 24, window=2000, share=0.5, take=0.25)]
        pr = [g for g in got if g[0] == "P"]
        assert len(got) == 24 and len(pr) in (1, 2), pr
        sizes.append(len(pr))
        seen.update(pr)
    assert 1.15 < sum(sizes) / len(sizes) < 1.35, sum(sizes) / len(sizes)    # 5 * 0.25 = 1.25 a claim
    assert len(seen) == 5 and min(seen.values()) > 80, seen
    # too few others: the picks fill up with preferred ones; nothing preferred: all from the window
    got = [tid(x) for x in Q._claim_picks(pool(0, 30, 4), 12, window=2000, share=0.5, take=0.25)]
    assert len(got) == 12 and sum(g[0] == "R" for g in got) == 4, got
    got = [tid(x) for x in Q._claim_picks(pool(0, 0, 50), 12, window=20, share=0.5, take=0.25)]
    assert len(got) == 12 and max(int(g[1:]) for g in got) < 20, got
    # preferred issues at a later priority than the front are not preferred
    p = sorted(pool(0, 0, 100, prio=1) + [((5, 1, "", -1), None, ("s", {}, ("P0",)))], key=lambda x: x[0])
    for _ in range(50):
        assert "P0" not in [tid(x) for x in Q._claim_picks(p, 10, window=2000, share=0.5, take=1.0)]
    print("ok   batch picks: re-reads first, preferred at random (at most half), the rest front-weighted from a wide window")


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
        test_git_editor_false(tmp, bare)
        test_stale_index_lock(tmp, bare)
        test_status_debounce(tmp, bare)
        test_empty_index(tmp, bare)
        test_claim_deadline(tmp, bare)
        test_claim_prefer(tmp)
        test_claim_picks()
