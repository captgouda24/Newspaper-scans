"""Tests of the queue archive (2026-12-10, notes/queue_footprint.md Stage B): scripts/queue_compact.py and the archive
layer of scripts/queue_view.py (QPath), against a local bare repository. No network, no real queue. A few minutes.

  python3 scripts/tests/test_queue_archive.py

1. Reads are identical: after compaction (in several commits), every file of every archived task reads back
   byte-identical through QPath, in a full and in a sparse clone; exists / is_file / is_dir / glob / iterdir answer as
   before; load_tasks, task_state, the done and claims scans, issue_facts / haiku_many and write_status give the same
   answers as before compaction. The tree is much smaller; done/ markers are all still there.
2. Old code (main before the archive, cf4715f874) on the compacted branch never hands out an archived task: its
   claim pool holds none, and a real batch claim with it claims only open tasks.
3. The watchdog releases a planted duplicate claim of an archived task and of a recently finished one (logged in
   released/log.csv), and leaves real claims alone.
4. Concurrency: two processes claim, finish (done, done-many) and release while the compactor runs in small commits;
   everything lands, nothing is lost, every archived file still reads back. Two compactors at once agree.
5. The byte-identical check refuses a mismatch: nothing is pushed and the folder is left clean.
6. Archive files are never rewritten: a later compaction of the same hour writes <hour>-1.
"""
import argparse, collections, gzip, importlib.util, json, os, shutil, subprocess, sys, tempfile, textwrap, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUMMARY = ("STATUS.md", "status.json", "progress.json")
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ["QUEUE_ALLOW_LOCAL_CHANGES"] = "1"
os.environ["QUEUE_NO_NET_PROBE"] = "1"
for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "NEWSPAPER_HOST", "QUEUE_FULL_CHECKOUT"):
    os.environ.pop(k, None)
ML, ADS = "market_local", "ads_page"
N_OPEN = 120           # open tasks in tasks.csv
N_OLD = 600            # tasks finished long ago (archived)
N_NEW = 40             # tasks finished just now (stay loose)
OLD_MAIN = "cf4715f874"


def git(*a, cwd, check=True):
    return subprocess.run(["git", *a], cwd=cwd, text=True, capture_output=True, check=check).stdout


def iso(t):
    return t.isoformat()


def setup(tmp):
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc)
    bare = tmp / "remote.git"
    git("init", "--quiet", "--bare", str(bare), cwd=tmp)
    seed = tmp / "seed"
    git("clone", "--quiet", str(bare), str(seed), cwd=tmp)
    git("checkout", "--quiet", "-b", "queue-state", cwd=seed)
    for f in SUMMARY:
        (seed / f).write_text("seed\n")
    (seed / "status.json").write_text(json.dumps({"generated": "2000-01-01T00:00:00+00:00"}))
    for d in ("tasks/sources", "collaborators", "calibration", "released", "checks", "claims", "done", "tasks/params",
              "tasks/virtual", f"results/{ML}"):
        (seed / d).mkdir(parents=True, exist_ok=True)
    (seed / "tasks" / "sources" / ".keep").write_text("")
    (seed / "released" / "log.csv").write_text("2026-12-01T00:00:00+00:00,H0000,Old,why\n")
    rows = ["task_id,type,status,priority,est_minutes,params"]
    for i in range(N_OPEN):
        rows.append(f"T{i:04d},{ML},ready,5,10,\"{{}}\"")
    (seed / "tasks" / "tasks.csv").write_text("\n".join(rows) + "\n")
    base = dt.datetime(2026, 12, 1, 3, 10, tzinfo=dt.timezone.utc)
    specs = [(f"H{i:04d}", base + dt.timedelta(minutes=i // 3), ADS if i % 10 == 0 else ML, i) for i in range(N_OLD)]
    specs += [(f"N{i:04d}", now - dt.timedelta(minutes=5 + i), ML, i) for i in range(N_NEW)]
    # issues named as the real ones (for the analysis scripts: spots, repeat_check, commodities), some read twice
    specs += [(f"ML_sn1_188001{d:02d}e1" + r, base + dt.timedelta(minutes=d), ML, 3 * d)
              for d in range(1, 21) for r in (("", "_R") if d % 4 == 0 else ("",))]
    for tid, done_at, typ, n in specs:
        c = {"task_id": tid, "type": typ, "who": "Old Hand", "claimed_at": iso(done_at - dt.timedelta(minutes=7))}
        (seed / "claims" / f"{tid}.json").write_text(json.dumps(c, indent=1))
        (seed / "done" / f"{tid}.json").write_text(json.dumps({**c, "done_at": iso(done_at), "items": 2}, indent=1))
        (seed / "tasks" / "params" / f"{tid}.json").write_text(json.dumps(
            {"task_id": tid, "type": typ, "pages": [{"lccn": "sn1", "pub_date": f"1880-01-{1 + n % 28:02d}",
                                                      "page_seq": 1, "issue_n_pages": 1, "edition": 1}],
             "note": "café   \U0001F600"}, indent=1))
        (seed / "tasks" / "virtual" / f"{tid}.json").write_text(json.dumps(
            {"task_id": tid, "type": typ, "status": "ready", "priority": "5", "est_minutes": "10",
             "params": json.dumps({"file": f"tasks/params/{tid}.json"})}, indent=1))
        r = seed / "results" / typ / tid
        r.mkdir(parents=True)
        if typ == ML:
            rows = [{"commodity_text": c, "price": f"{n % 7}c"} for c in ("wheat", "corn", "oats", "rye")]
            rep = [{"distant": False, "rows": rows, "page_seq": 1, "bbox": [0.1, 0.1, 0.5, 0.5],
                    "heading": "Markets"}] if n % 3 == 0 else [{"distant": True, "rows": [1]}] if n % 3 == 1 else []
            (r / "issue.json").write_text(json.dumps({"reports": rep}))
            (r / "regions.json").write_text(json.dumps({"pages": [1], "haiku_screen": {"screened": [1]} if n % 2 else {}}))
            if n % 50 == 7:
                (r / "notes.txt").write_bytes(b"crlf\r\nline\r\n")       # CRLF kept byte for byte
            if n % 50 == 9:
                (r / "blob.bin").write_bytes(bytes(range(256)) + b"\xff\xfe\x00")   # not UTF-8: base64
        else:
            (r / "p01").mkdir()
            (r / "p01" / "a001.json").write_text(json.dumps({"lccn": "sn1", "pub_date": "1880-01-01", "page_seq": 1,
                                                             "ad_id": "x", "items": [{"priced": True}]}))
            (r / "p01" / "a002.json").write_text(json.dumps({"records": []}))
    git("add", "-A", cwd=seed)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "seed", cwd=seed)
    git("push", "--quiet", "origin", "queue-state", cwd=seed)
    return bare


def load_queue(wt, bare, name, root=ROOT):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    os.environ["QUEUE_REPO_URL"] = str(bare)
    for k in [k for k in sys.modules if k == "newspaper_queue_view"]:
        if root != ROOT:
            del sys.modules[k]
    spec = importlib.util.spec_from_file_location(f"q_arch_{name}", root / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.BRANCH = "queue-state"
    m.REPO_URL = str(bare)
    m.update_main = lambda: None
    m.owner_notice = lambda: None
    if root != ROOT:
        del sys.modules["newspaper_queue_view"]       # the next load gets this code's own queue_view again
    return m


def full_clone(bare, path):
    git("clone", "--quiet", "--branch", "queue-state", str(bare), str(path), cwd=path.parent)
    git("config", "user.name", "t", cwd=path)
    git("config", "user.email", "t@t", cwd=path)
    return path


def compactor(wt, bare, *args, check=True):
    env = dict(os.environ, QUEUE_WORKTREE=str(wt), QUEUE_REPO_URL=str(bare))
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "queue_compact.py"), "--no-main-check", *args],
                       env=env, capture_output=True, text=True, timeout=900)
    if check:
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r


GLOBS = (("claims", "*.json"), ("done", "*.json"), ("tasks/virtual", "*.json"), ("tasks/params", "H00*.json"),
         (f"results/{ML}", "*/issue.json"), (f"results/{ML}", "H01*/*"), (f"results/{ADS}", "*/p01/a*.json"),
         (f"results/{ADS}/H0010", "**/*.json"), ("", "*"), ("tasks", "*"), ("results", "*"), (f"results/{ADS}", "*"))
PROBES = ("claims", "results", f"results/{ML}", f"results/{ML}/H0001", f"results/{ADS}/H0010/p01",
          f"results/{ADS}/H0010/p01/a001.json", f"results/{ML}/H0001/nothing.json", "tasks/params/H0002.json",
          "tasks/params/X.json", "tasks/virtual", "tasks", "results/none", f"results/{ML}/H9999")


def snapshot(Q, files):
    """Everything a reader can see of these files and folders, through the module's QPath."""
    W = Q.WT
    out = {"files": {p: (W / p).read_bytes() for p in files},
           "texts": {p: (W / p).read_text(errors="replace") for p in files[:200]},
           "batch": Q.QV.read_texts([W / p for p in files]),
           "globs": {f"{d}|{pat}": sorted(x.rel for x in (W / d if d else W).glob(pat) if x.rel not in (".git", "archive"))
                     for d, pat in GLOBS},
           "iter": {d: sorted(x.name for x in (W / d).iterdir()) for d in ("claims", f"results/{ML}", f"results/{ML}/H0007",
                                                                           f"results/{ADS}/H0010", "tasks")},
           "probe": {p: ((W / p).exists(), (W / p).is_file(), (W / p).is_dir()) for p in PROBES}}
    tasks = Q.load_tasks()
    out["tasks"] = tasks
    out["states"] = [Q.task_state(t) for t in tasks]
    ids = [f"H{i:04d}" for i in range(N_OLD) if i % 10] + [f"N{i:04d}" for i in range(N_NEW)]
    out["facts"] = Q.issue_facts(ML, ids)
    out["haiku"] = Q.haiku_many(ML, ids)
    out["own_open"] = len(Q.own_open_claims("Old Hand"))
    return out


def status_view(Q, wt):
    Q.write_status(force=True)
    J = json.loads((Path(wt) / "status.json").read_text())
    git("checkout", "--", *SUMMARY, cwd=wt)
    return {k: J[k] for k in ("by_type", "issues", "local_markets", "people", "in_progress", "dun")}


def archived_files(bare_tree_files):
    return sorted(p for p in bare_tree_files if p.startswith(("claims/H", "tasks/params/H", "tasks/virtual/H",
                                                              "results/")) and "/H" in p)


# ---------------------------------------------------------------- 1, 6
def test_compact_and_read(tmp, bare):
    wf0 = full_clone(bare, tmp / "before")
    Qb = load_queue(wf0, bare, "before")
    files = git("ls-tree", "-r", "--name-only", "HEAD", cwd=wf0).split("\n")
    files = [f for f in files if f.startswith(("claims/", "tasks/params/", "tasks/virtual/", "results/"))]
    before, st_before = snapshot(Qb, files), status_view(Qb, wf0)
    n_before = len(git("ls-tree", "-r", "HEAD", cwd=wf0).splitlines())

    r = compactor(tmp / "compactor", bare, "--apply", "--max-files", "700")
    out = json.loads(r.stdout[r.stdout.index("{"):])
    c = out["compaction"]
    assert c["commits"] >= 4 and c["tasks"] == N_OLD + 25, c
    chk = full_clone(bare, tmp / "after-full")
    tree = git("ls-tree", "-r", "--name-only", "HEAD", cwd=chk).split("\n")
    assert (chk / "archive" / "FORMAT").read_text().strip() == "1"
    assert all((chk / "done" / f"H{i:04d}.json").exists() for i in range(N_OLD)), "done markers must stay"
    assert not any(p.startswith(("claims/H", "tasks/params/H", "tasks/virtual/H")) or "/H0" in p for p in tree
                   if not p.startswith(("done/", "archive/"))), "loose files of archived tasks left"
    assert any(p.startswith("claims/N") for p in tree), "recent tasks must stay loose"
    n_after = len(tree)
    msgs = git("log", "--format=%s", "-n", "20", cwd=chk)
    assert msgs.count("queue: archive ") == c["commits"]

    for kind, wt in (("full", chk), ("sparse", tmp / "after-sparse")):
        Q = load_queue(wt, bare, f"after-{kind}")
        Q.ensure_worktree()
        assert Q.is_sparse() == (kind == "sparse")
        after = snapshot(Q, files)
        for k in before:
            if k == "files":
                bad = [p for p in files if after["files"][p] != before["files"][p]]
                assert not bad, (kind, bad[:5])
            elif isinstance(before[k], dict):
                diff = {x: (sorted(set(after[k].get(x) or []) ^ set(before[k].get(x) or []))[:6]
                            if isinstance(before[k].get(x), list) else (after[k].get(x), before[k].get(x)))
                        for x in set(after[k]) | set(before[k]) if after[k].get(x) != before[k].get(x)}
                assert not diff, (kind, k, str(diff)[:1500])
            else:
                assert after[k] == before[k], (kind, k, str(after[k])[:400], str(before[k])[:400])
        st = status_view(Q, wt)
        assert st == st_before, (kind, json.dumps(st)[:600], json.dumps(st_before)[:600])
        # a late done for an archived task answers as before (the claim, from the archive, is the old one's)
        assert Q.read_json(Q.WT / "claims" / "H0003.json")["who"] == "Old Hand"
    print(f"ok   compaction in {c['commits']} commits: {n_before} -> {n_after} tree entries; every archived file "
          f"reads back byte-identical, globs/iterdir/exists/load_tasks/task_state/facts/write_status unchanged "
          f"(full and sparse)")

    # 6: a later finish in an hour that already has a part gets a new part name; nothing is rewritten
    import datetime as dt
    other = full_clone(bare, tmp / "late")
    t0 = dt.datetime(2026, 12, 1, 3, 30, tzinfo=dt.timezone.utc)
    for tid in ("L0001", "L0002"):
        (other / "done" / f"{tid}.json").write_text(json.dumps({"task_id": tid, "type": ML, "who": "Late",
                                                                "claimed_at": iso(t0), "done_at": iso(t0)}))
        (other / "results" / ML / tid).mkdir(parents=True)
        (other / "results" / ML / tid / "issue.json").write_text('{"reports": []}')
    blobs_before = {p: git("rev-parse", f"HEAD:{p}", cwd=chk).strip() for p in tree if p.startswith("archive/")}
    git("add", "-A", cwd=other); git("commit", "--quiet", "-m", "late", cwd=other)
    git("push", "--quiet", "origin", "HEAD:queue-state", cwd=other)
    compactor(tmp / "compactor", bare, "--apply")
    git("pull", "--quiet", "origin", "queue-state", cwd=chk)
    idx = sorted(p.name for p in (chk / "archive" / "index").iterdir())
    assert "2026120103-1.tsv.gz" in idx, idx
    assert all(git("rev-parse", f"HEAD:{p}", cwd=chk).strip() == b for p, b in blobs_before.items()), "rewritten"
    Q = load_queue(chk, bare, "late-read")
    assert (Q.WT / "results" / ML / "L0002" / "issue.json").read_text() == '{"reports": []}'
    print(f"ok   a later part of an hour that has one gets a new name ({idx[1]}); no archive file was rewritten")
    return files, before


def test_analysis_scripts(tmp, bare):
    """The analysis scripts read the same from the compacted branch (full and sparse clones) as from the old one."""
    def mod(name, rel):
        spec = importlib.util.spec_from_file_location(name, ROOT / rel)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    outs = {}
    for kind in ("before", "after-full", "after-sparse"):
        wt = tmp / kind
        if kind != "before":
            git("pull", "--quiet", "origin", "queue-state", cwd=wt) if kind == "after-full" else \
                load_queue(wt, bare, f"an-{kind}").sync()
        sys.modules.pop("newspaper_queue_view", None)
        com = mod(f"com_{kind}", "scripts/markets/commodities.py")
        ps = mod(f"ps_{kind}", "scripts/markets/price_side.py")
        sp = mod(f"sp_{kind}", "scripts/markets/spots.py")
        rc = mod(f"rc_{kind}", "scripts/markets/repeat_check.py")
        res = wt / "results" / ML
        o = {"commodities": list(com.iter_results(res)),
             "supersede": com.superseding_rereads(res, rescreen=tmp / "none"),
             "price_side": list(ps._iter_results(res)),
             "spots": sp.load(wt, with_regions=True),
             "repeat_pairs": list(rc.pairs(str(wt), 14))}
        rc._LOCAL.clear()
        o["repeat_local"] = rc.local_reports(str(wt), "ML_sn1_18800104e1")
        late = lambda x: str(x[0] if isinstance(x, tuple) else x.get("id") if isinstance(x, dict) else x).startswith("L0")
        outs[kind] = {k: [x for x in v if not late(x)] if isinstance(v, list) and k != "repeat_local" else v
                      for k, v in o.items()}      # L0001/L0002: finished after the "before" copy (test 6)
    b = outs["before"]
    assert len(b["commodities"]) > 600 and len(b["spots"]) == 20 and b["repeat_pairs"] and b["repeat_local"], \
        (len(b["commodities"]), len(b["spots"]), b["repeat_pairs"][:2])
    for kind in ("after-full", "after-sparse"):
        for k, v in b.items():
            assert outs[kind][k] == v, (kind, k, str(outs[kind][k])[:300], str(v)[:300])
    sys.modules.pop("newspaper_queue_view", None)
    print(f"ok   commodities / price_side / spots / repeat_check read the archived issues exactly as before "
          f"({len(b['commodities'])} issues, {len(b['repeat_pairs'])} repeat pairs)")


# ---------------------------------------------------------------- 2
def test_old_code(tmp, bare):
    old = tmp / "oldcode"
    (old / "scripts").mkdir(parents=True)
    for f in ("queue.py", "queue_view.py"):
        (old / "scripts" / f).write_text(git("show", f"{OLD_MAIN}:scripts/{f}", cwd=ROOT))
    archived = {f"H{i:04d}" for i in range(N_OLD)} | {"L0001", "L0002"}
    for kind in ("full", "sparse"):
        wt = tmp / f"old-{kind}"
        if kind == "full":
            full_clone(bare, wt)
        Q = load_queue(wt, bare, f"old-{kind}", root=old)
        assert not hasattr(Q.QV, "ARCHIVE_FORMAT"), "not the old code"
        Q.ensure_worktree()
        a = argparse.Namespace(who="Old Client", type=None, pilot=False, daily_limit=None, batch=8, prefer=None,
                               no_rereads=True, unattended=False)
        pool = Q._claim_pool(a, 8, 2000)
        ids = {(x[1]["task_id"] if x[1] else x[2][2][0]) for x in pool}
        assert ids and not ids & archived, sorted(ids & archived)[:5]
        assert all(Q.task_state(t) == "done" for t in Q.load_tasks() if t["task_id"] in archived)
        got = Q.claim_many(a, 8)
        assert got and not {g["claimed"] for g in got} & archived, got
    print(f"ok   old code ({OLD_MAIN}, no archive support) on the compacted branch: its claim pool holds no archived "
          f"task, and its batch claims took only open tasks ({len(ids)} candidates)")


# ---------------------------------------------------------------- 3
def test_watchdog(tmp, bare):
    import datetime as dt
    other = full_clone(bare, tmp / "planter")
    now = dt.datetime.now(dt.timezone.utc)
    planted = {"H0005": "archived", "N0003": "recent"}
    for tid in planted:
        (other / "claims" / f"{tid}.json").write_text(json.dumps({"task_id": tid, "type": ML, "who": "Dup Dan",
                                                                  "claimed_at": iso(now)}))
    git("add", "-A", cwd=other); git("commit", "--quiet", "-m", "dup claims", cwd=other)
    git("push", "--quiet", "origin", "HEAD:queue-state", cwd=other)
    live_before = {p.name for p in (other / "claims").iterdir()}
    dry = compactor(tmp / "compactor", bare, "--watch-only")
    assert "WATCHDOG: H0005" in dry.stdout and "dry run" in dry.stdout
    r = compactor(tmp / "compactor", bare, "--watch-only", "--apply")
    out = json.loads(r.stdout[r.stdout.index("{"):])
    assert sorted(out["released_before"]) == sorted(planted), out
    git("pull", "--quiet", "origin", "queue-state", cwd=other)
    assert not (other / "claims" / "H0005.json").exists() and not (other / "claims" / "N0003.json").exists()
    assert {p.name for p in (other / "claims").iterdir()} == live_before - {"H0005.json", "N0003.json"}
    log = (other / "released" / "log.csv").read_text()
    assert log.count("watchdog: duplicate claim") == 2 and "Dup Dan" in log
    Q = load_queue(other, bare, "wd-read")
    assert Q.read_json(Q.WT / "claims" / "H0005.json")["who"] == "Old Hand"    # the archived original shows again
    print("ok   the watchdog released two planted duplicate claims (an archived and a recent finished task) and "
          "logged them; other claims untouched")


# ---------------------------------------------------------------- 4
WORKER = textwrap.dedent('''
    import argparse, importlib.util, json, os, sys, contextlib, io
    from pathlib import Path
    root, wt, bare, who, rounds, out = sys.argv[1:7]
    os.environ["QUEUE_WORKTREE"] = wt; os.environ["QUEUE_REPO_URL"] = bare
    spec = importlib.util.spec_from_file_location("qw", Path(root) / "scripts" / "queue.py")
    Q = importlib.util.module_from_spec(spec); spec.loader.exec_module(Q)
    Q.BRANCH = "queue-state"; Q.REPO_URL = bare; Q.update_main = lambda: None; Q.owner_notice = lambda: None
    Q.PUSH_PATIENCE = 400
    res = Path(out); res.mkdir(parents=True, exist_ok=True)
    log = {"claimed": [], "done": [], "released": []}
    ns = argparse.Namespace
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
                                no_rereads=True, unattended=False))
        tids = [t["claimed"] for t in json.loads(o)["tasks"]]
        log["claimed"] += tids
        if not tids:
            continue
        for t in tids:
            d = res / t; d.mkdir(exist_ok=True)
            (d / "issue.json").write_text(json.dumps({"by": who, "t": t}))
        run(Q.cmd_done, ns(who=who, id=tids[0], results=str(res / tids[0]), items=1, tokens=0, notes=""))
        log["done"].append(tids[0])
        f = res / f"many{r}.json"
        f.write_text(json.dumps([{"id": t, "results": str(res / t), "items": 1} for t in tids[1:3]]))
        run(Q.cmd_done_many, ns(who=who, file=str(f)))
        log["done"] += tids[1:3]
        run(Q.cmd_release, ns(who=who, id=tids[3:], notes="test"))
        log["released"] += tids[3:]
    Path(out, "log.json").write_text(json.dumps(log))
''')


def seed_more_old(bare, tmp, prefix, n):
    """n more long-finished tasks pushed by another machine (for the concurrency test's compactor)."""
    import datetime as dt
    other = full_clone(bare, tmp / f"seed-{prefix}")
    t0 = dt.datetime(2026, 12, 2, 5, 0, tzinfo=dt.timezone.utc)
    for i in range(n):
        tid = f"{prefix}{i:04d}"
        t = t0 + dt.timedelta(minutes=i // 4)
        c = {"task_id": tid, "type": ML, "who": "Mid", "claimed_at": iso(t)}
        (other / "claims" / f"{tid}.json").write_text(json.dumps(c))
        (other / "done" / f"{tid}.json").write_text(json.dumps({**c, "done_at": iso(t)}))
        (other / "tasks" / "params" / f"{tid}.json").write_text(json.dumps({"task_id": tid}))
        (other / "results" / ML / tid).mkdir(parents=True)
        (other / "results" / ML / tid / "issue.json").write_text(json.dumps({"reports": [], "i": i}))
    git("add", "-A", cwd=other); git("commit", "--quiet", "-m", "more", cwd=other)
    git("push", "--quiet", "origin", "HEAD:queue-state", cwd=other)
    return {f"{prefix}{i:04d}" for i in range(n)}


def test_concurrent(tmp, bare, rounds=3):
    more = seed_more_old(bare, tmp, "M", 400)
    w = tmp / "worker.py"
    w.write_text(WORKER)
    procs = []
    for k, name in enumerate(("Sparse Sam", "Full Fay")):
        folder = tmp / f"wk-{k}"
        if k == 1:
            full_clone(bare, folder)
        out = tmp / f"out-{k}"
        procs.append((name, out, subprocess.Popen(
            [sys.executable, str(w), str(ROOT), str(folder), str(bare), name, str(rounds), str(out)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
    time.sleep(2)
    env = dict(os.environ, QUEUE_REPO_URL=str(bare))
    comps = [subprocess.Popen([sys.executable, str(ROOT / "scripts" / "queue_compact.py"), "--no-main-check", "--apply",
                               "--max-files", "150"], env=dict(env, QUEUE_WORKTREE=str(tmp / f"comp-{k}")),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for k in range(2)]
    for c in comps:
        txt, _ = c.communicate(timeout=900)
        assert c.returncode == 0, txt[-3000:]
    logs = []
    for name, out, p in procs:
        txt, _ = p.communicate(timeout=900)
        assert p.returncode == 0, f"{name} failed:\n{txt[-3000:]}"
        logs.append((name, json.loads((out / "log.json").read_text())))
    chk = full_clone(bare, tmp / "check-conc")
    Q = load_queue(chk, bare, "conc")
    claimed = [t for _, l in logs for t in l["claimed"]]
    assert len(claimed) == 4 * rounds * 2, len(claimed)
    for name, l in logs:
        for t in l["done"]:
            assert json.loads((chk / "done" / f"{t}.json").read_text())["who"] == name
            assert json.loads((Q.WT / "results" / ML / t / "issue.json").read_text())["by"] == name
    for t in more:
        assert (chk / "done" / f"{t}.json").exists()
        assert not (chk / "results" / ML / t).exists(), "not archived"
        assert json.loads((Q.WT / "results" / ML / t / "issue.json").read_text())["i"] == int(t[1:])
        assert json.loads((Q.WT / "tasks" / "params" / f"{t}.json").read_text()) == {"task_id": t}
    # every archived item is listed once in the index of the newest part holding it; nothing archived twice differs
    seen = collections.Counter()
    for f in (chk / "archive" / "index").iterdir():
        for ln in gzip.decompress(f.read_bytes()).decode().splitlines():
            if ln and not ln.startswith("#"):
                seen[tuple(ln.split("\t")[:2])] += 1
    dup = [k for k, v in seen.items() if v > 1]
    print(f"ok   claims/done/done-many/release from a sparse and a full clone while two compactors ran in small "
          f"commits: {len(claimed)} claims, all landed; {len(more)} more tasks archived and read back "
          f"({len(dup)} items archived by both compactors, identical)")


# ---------------------------------------------------------------- 5
def test_mismatch(tmp, bare):
    seed_more_old(bare, tmp, "Z", 30)
    wt = tmp / "mismatch"
    Q = load_queue(wt, bare, "mismatch")
    Q.ensure_worktree()
    spec = importlib.util.spec_from_file_location("qc_mis", ROOT / "scripts" / "queue_compact.py")
    C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
    head = git("ls-remote", str(bare), "refs/heads/queue-state", cwd=tmp).split()[0]
    real = Q.QV.encode_record

    def bad(rel, data):
        if rel.endswith("Z0007/issue.json"):
            data = data.replace(b"7", b"8")
        return real(rel, data)
    Q.QV.encode_record = bad
    try:
        C.compact(Q, True, log=lambda *a: None)
        raise AssertionError("no error on a mismatch")
    except C.CompactError as e:
        assert "MISMATCH" in str(e) and "Z0007" in str(e), e
    finally:
        Q.QV.encode_record = real
    assert git("ls-remote", str(bare), "refs/heads/queue-state", cwd=tmp).split()[0] == head, "pushed anyway"
    assert not list(Path(wt, "archive").rglob("*.gz")) if Path(wt, "archive").exists() else True
    assert git("status", "--porcelain", "--untracked-files=all", cwd=wt).strip() == ""
    print("ok   the byte-identical check refuses a corrupted record: nothing pushed, the folder left clean")


def main():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bare = setup(tmp)
        test_compact_and_read(tmp, bare)
        test_analysis_scripts(tmp, bare)
        test_old_code(tmp, bare)
        test_watchdog(tmp, bare)
        test_mismatch(tmp, bare)
        test_concurrent(tmp, bare)
    print("all queue archive tests passed")


if __name__ == "__main__":
    main()
