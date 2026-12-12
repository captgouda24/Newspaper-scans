"""Tests: machines that cannot read portal page images from Hugging Face never claim portal issues, and portal
batches are listed by their full name. No network, a few seconds.

  python3 scripts/tests/test_portal_capability.py      # or: python3 -m pytest scripts/tests/test_portal_capability.py

1. queue.py `claim --no-portal`: no candidate of a source marked "portal" and no open task made from one (a released
   portal issue), in the batch pool (_claim_pool) and in single claims (claim_one); without the flag, and for CA
   issues, nothing changes.
2. feeder.py: the portal probe (portal_probe) reads a real staged page the way a preparation does and fails without
   huggingface_hub or when Hugging Face does not answer; portal_ok never waits, answers False until a probe has
   worked, retries a failed probe after PORTAL_PROBE_EVERY, and stops portal claims again after an issue with nothing
   readable (portal_failed); MARKET_PORTAL=0/1 override it; claim_tasks passes --no-portal exactly when portal_ok is
   False; portal_check blames the machine only when nothing of the issue is readable.
2b. (2026-12-12 evening) a portal issue that fails to prepare (any page, or its zooms) stops portal claims for
   PORTAL_PROBE_EVERY, then until a probe reads a page again; the probe picks batches at random with their manifests
   fetched afresh; the verdict is kept in the machine's state file, which new feeder processes and queue.py claims
   without --no-portal follow. queue.py: a portal issue released 3 times for a failed preparation goes last, and
   whoever released it so in the last day does not get it again. feeder.read_ahead keeps the pre-locate pool full
   whatever the lane count.
3. feeder.py hf_batch_names: portal batches keep their "portal/" folder (the name their tasks' pages carry), so they
   are preferred and marked staged; CA names are unchanged; prefer_file lists the repo's portal copies, and queue.py
   then prefers the portal issues.
"""
import argparse, gzip, json, os, subprocess, sys, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_portal_reading as TP     # noqa: E402  fake queue worktree, fake staged shard (sets sys.path, env)

PORTAL = ["ML_adv1_18701001e1", "ML_adv1_18711002e1"]


def claim_args(**k):
    a = dict(type="market_local", who="tester", prefer=None, no_rereads=True, no_portal=False, pilot=False,
             batch=None, no_status=True)
    a.update(k)
    return argparse.Namespace(**a)


def released_portal_task(q, tid="ML_adv1_18721003e1"):
    """An open task made from the portal source (as after a release): tasks/virtual/<id>.json, status ready."""
    (q.WT / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
    row = {"task_id": tid, "type": "market_local", "status": "ready", "priority": "-1", "est_minutes": "1",
           "params": json.dumps({"file": f"tasks/params/{tid}.json"}), "source": "markets_portal"}
    (q.WT / "tasks" / "virtual" / f"{tid}.json").write_text(json.dumps(row))
    return tid


def ids(pool):
    return [x[1]["task_id"] if x[1] else x[2][2][0] for x in pool]


def test_claim_pool_no_portal():
    with tempfile.TemporaryDirectory() as t:
        q = TP.load_queue(TP.make_wt(Path(t)))
        rel = released_portal_task(q)
        base = ids(q._claim_pool(claim_args(), 1, 100))
        assert rel in base and all(p in base for p in PORTAL), base          # default: portal issues offered
        got = ids(q._claim_pool(claim_args(no_portal=True), 1, 100))
        assert not any(i.startswith("ML_adv") for i in got), got
        assert got == [i for i in base if not i.startswith("ML_adv")]        # CA candidates and order unchanged
        assert got == [f"ML_snne_18{80 + k}1001e1" for k in range(3)] + [f"ML_snks_18{80 + k}1001e1" for k in range(3)]
        # an argparse namespace without the attribute (older callers): no filter
        a = claim_args(); del a.no_portal
        assert ids(q._claim_pool(a, 1, 100)) == base


def test_claim_one_no_portal():
    with tempfile.TemporaryDirectory() as t:
        q = TP.load_queue(TP.make_wt(Path(t)))
        released_portal_task(q)
        q.push_change = lambda *a, **k: True
        q.write_status = lambda *a, **k: None
        q._task_params_out = lambda t, tid: {}
        got = [q.claim_one(claim_args(no_portal=True), quiet_empty=True) for _ in range(8)]
        claimed = [g["claimed"] for g in got if g]
        assert len(claimed) == 6 and not any(c.startswith("ML_adv") for c in claimed), claimed   # the 6 CA issues
        assert got[6] is None                                       # then nothing: portal ones are not offered
        got = q.claim_one(claim_args(), quiet_empty=True)            # without the flag the portal issues are there
        assert got and got["claimed"].startswith("ML_adv"), got


def test_queue_cli_flag():
    r = subprocess.run([sys.executable, str(TP.ROOT / "scripts" / "queue.py"), "claim", "--help"],
                       capture_output=True, text=True)
    assert "--no-portal" in r.stdout, r.stdout[-500:]


# ---------------------------------------------------------------- feeder
_STATE_DIR = tempfile.mkdtemp(prefix="portal_state_")


def fresh_portal(F, mode="auto", every=3600.0, keep_file=False):
    """A new feeder process's portal state; the machine's verdict file in a temporary folder (emptied unless
    keep_file)."""
    F.PORTAL_MODE, F.PORTAL_PROBE_EVERY = mode, every
    F.PORTAL_STATE = Path(_STATE_DIR) / "_portal.json"
    if not keep_file:
        F.PORTAL_STATE.unlink(missing_ok=True)
    F._PORTAL.update(ok=None, at=0.0, why="not probed yet", running=False, said=None, loaded=False)


def wait_probe(F, s=10):
    t0 = time.time()
    while (F._PORTAL["running"] or F._PORTAL["at"] == 0.0) and time.time() - t0 < s:
        time.sleep(0.02)


def test_probe_reads_a_staged_page():
    import feeder as F
    rec = {"issue": f"ML_{TP.LCCN}_18771003e1", "pages": [{"page_seq": 4}], "regions": [], "pages_without_ocr": [],
           "portal": {"site": "adv", "pages": [4]}}
    with tempfile.TemporaryDirectory() as td:
        d = Path(td); TP.fake_shard(d)
        old = F._bulk_download
        F._bulk_download = lambda b: {rec["issue"]: rec} if b == TP.BATCH else None
        try:
            with TP.staged(d) as (SI, calls):
                ok, why = F.portal_probe([TP.BATCH])
                assert ok and "page 4" in why, why
                ok, why = F.portal_probe(["portal/adv-missing"])              # regions not readable
                assert not ok and "regions" in why, why
                SI._BATCH.clear(); SI._MEM.clear()
                SI._dl = lambda name: (_ for _ in ()).throw(OSError("blocked host"))   # Hugging Face unreachable
                ok, why = F.portal_probe([TP.BATCH])
                assert not ok and "huggingface.co and us.aws.cdn.hf.co" in why, why
                assert calls == []                                            # never loc.gov
            saved = sys.modules.get("huggingface_hub")
            sys.modules["huggingface_hub"] = None                             # the package missing
            try:
                ok, why = F.portal_probe([TP.BATCH])
            finally:
                if saved is None:
                    sys.modules.pop("huggingface_hub", None)
                else:
                    sys.modules["huggingface_hub"] = saved
            assert not ok and "pip install huggingface_hub" in why, why
        finally:
            F._bulk_download = old
    # the repo's copy of every portal shard's regions is found (data/markets/bulk_regions/portal/)
    rb = F.repo_portal_batches()
    assert rb and all(b.startswith("portal/") for b in rb), rb[:3]


def test_portal_ok_cache_and_retry():
    import feeder as F
    res, n = [False, "blocked"], [0]
    old = F.portal_probe

    def probe(batches=None):
        n[0] += 1
        return tuple(res)
    F.portal_probe = probe
    try:
        fresh_portal(F)
        assert F.portal_ok() is False          # never waits: unknown counts as no
        wait_probe(F)
        assert n[0] == 1 and F.portal_ok() is False and n[0] == 1     # failed: not probed again within the hour
        res[0] = True
        F._PORTAL["at"] -= 3601                # an hour later: probed again, and now it works
        F.portal_ok(); wait_probe(F)
        assert n[0] == 2 and F.portal_ok() is True
        for _ in range(5):
            F.portal_ok()
        assert n[0] == 2                       # working: no more probes
        F.portal_failed("nothing readable")    # an issue that failed to prepare: portal claims stop at once ...
        assert F.portal_ok() is False
        time.sleep(0.1)
        assert n[0] == 2 and F.portal_ok() is False     # ... and no probe passes them again within the hour
        F._PORTAL["at"] -= 3601                # an hour later: probed again (afresh), and it works
        F.portal_ok(); wait_probe(F)
        assert n[0] == 3 and F.portal_ok() is True
        fresh_portal(F, mode="0")
        assert F.portal_ok() is False and n[0] == 3
        fresh_portal(F, mode="1")
        assert F.portal_ok() is True and n[0] == 3
        # a probe that never answers: counted as failed after PORTAL_PROBE_TIMEOUT
        fresh_portal(F)
        F.portal_probe = lambda batches=None: time.sleep(5) or (True, "late")
        t0, F.PORTAL_PROBE_TIMEOUT = F.PORTAL_PROBE_TIMEOUT, 0.2
        try:
            F.portal_ok(); wait_probe(F)
            assert F.portal_ok() is False and "no answer" in F._PORTAL["why"], F._PORTAL
        finally:
            F.PORTAL_PROBE_TIMEOUT = t0
    finally:
        F.portal_probe = old
        fresh_portal(F)


def test_claim_passes_no_portal():
    import feeder as F
    seen = []

    def fake_q(*args, timeout=600):
        seen.append(args)
        return subprocess.CompletedProcess(args, 3, "NO WORK OPEN\n", "")
    saved = (F.q, F.prefer_file, F.lanes_width, F.haiku_screen.broken_here, F.portal_ok)
    F.q, F.prefer_file, F.lanes_width = fake_q, (lambda d: None), (lambda d: None)
    F.haiku_screen.broken_here = lambda: None
    try:
        with tempfile.TemporaryDirectory() as td:
            for ok in (False, True):
                F.portal_ok = lambda d=None, ok=ok: ok
                assert F.claim_tasks("tester", Path(td), 4) == 0
                assert ("--no-portal" in seen[-1]) is (not ok), seen[-1]
                assert seen[-1][:2] == ("claim", "--who")
    finally:
        F.q, F.prefer_file, F.lanes_width, F.haiku_screen.broken_here, F.portal_ok = saved


def test_portal_check_blames_machine_only_when_nothing_readable():
    import feeder as F
    rec = {"issue": f"ML_{TP.LCCN}_18771003e1", "pages": [], "regions": [], "pages_without_ocr": []}
    with tempfile.TemporaryDirectory() as td:
        d = Path(td); TP.fake_shard(d)
        with TP.staged(d) as (SI, calls):
            assert TP.wait_image(SI, TP.ppage(4)) is not None
            assert F.portal_check({"pages": [TP.ppage(4)]}, rec) == (None, False)
            why, here = F.portal_check({"pages": [TP.ppage(2), TP.ppage(4)]}, rec)    # one page not staged
            assert "[2]" in why and here is False
            why, here = F.portal_check({"pages": [TP.ppage(2)]}, rec)                 # nothing readable
            assert "[2]" in why and here is True
            why, here = F.portal_check({"pages": [TP.ppage(4)]}, None)                # no regions
            assert "regions" in why and here is True
            ca = dict(TP.ppage(4)); ca.pop("portal")
            assert F.portal_check({"pages": [ca]}, None) == (None, False)            # CA: unchanged
            assert F.portal_unready({"pages": [TP.ppage(2)]}, rec) == F.portal_check({"pages": [TP.ppage(2)]}, rec)[0]


def test_portal_verdict_kept_for_the_machine():
    """A portal failure is written to the machine's state file: a new feeder process (a `solo` call, a restarted run)
    claims no portal issue and starts no probe until it runs out, and queue.py claims made on the machine without
    --no-portal (an agent's own workflow) drop portal issues too; a working probe lets a new process claim them at once."""
    import feeder as F
    n = [0]
    old = F.portal_probe
    F.portal_probe = lambda batches=None: (n.__setitem__(0, n[0] + 1), (True, "read"))[1]
    try:
        fresh_portal(F)
        F.portal_failed("page image(s) [3] not readable")
        st = json.loads(F.PORTAL_STATE.read_text())
        assert st["ok"] is False and st["until"] > time.time() + 3500 and "[3]" in st["why"], st
        fresh_portal(F, keep_file=True)            # a new process on the same machine
        assert F.portal_ok() is False
        time.sleep(0.1)
        assert n[0] == 0 and "[3]" in F._PORTAL["why"]
        with tempfile.TemporaryDirectory() as t:
            q = TP.load_queue(TP.make_wt(Path(t)))
            rel = released_portal_task(q)
            q.PORTAL_STATE = F.PORTAL_STATE
            assert q.portal_blocked_here() and q.no_portal(claim_args())
            got = ids(q._claim_pool(claim_args(), 1, 100))
            assert got and not any(i.startswith("ML_adv") for i in got), got
            assert q.portal_blocked_here(time.time() + 3700) is None       # an hour later: no longer blocked
            q.PORTAL_STATE = Path(t) / "none.json"
            assert rel in ids(q._claim_pool(claim_args(), 1, 100))
            assert not q.no_portal(claim_args(type="dun"))
        # a probe that read a page: written, and a new process takes it up without probing again
        fresh_portal(F)
        F.portal_ok(); wait_probe(F)
        assert n[0] == 1 and F.portal_ok() is True
        fresh_portal(F, keep_file=True)
        assert F.portal_ok() is True and n[0] == 1
        # an old verdict (over PORTAL_PROBE_EVERY) is not taken up: probed again
        st = json.loads(F.PORTAL_STATE.read_text()); st["at"] -= 7200
        F.PORTAL_STATE.write_text(json.dumps(st))
        fresh_portal(F, keep_file=True)
        assert F.portal_ok() is False
        wait_probe(F)
        assert n[0] == 2 and F.portal_ok() is True
    finally:
        F.portal_probe = old
        fresh_portal(F)


def test_probe_reads_afresh():
    """portal_probe() with no batches given: two batches picked at random, their cached manifests dropped first (a page
    read earlier, now in memory, proved nothing: the probe passed while every preparation failed)."""
    import feeder as F
    SI = F.prefetch_zooms.staged_images
    seen = []
    saved = (F.repo_portal_batches, F._bulk_download)
    F.repo_portal_batches = lambda: [f"portal/adv-b{k}" for k in range(20)]
    F._bulk_download = lambda b: seen.append((b, b in SI._BATCH)) or None
    try:
        for k in range(20):
            SI._BATCH[f"portal/adv-b{k}"] = (time.time(), {})
        picks = set()
        for _ in range(5):
            seen.clear()
            ok, why = F.portal_probe()
            assert not ok and len(seen) == 2 and not any(cached for _, cached in seen), seen
            picks |= {b for b, _ in seen}
        assert len(picks) > 2, picks                       # not always the same two
    finally:
        F.repo_portal_batches, F._bulk_download = saved
        for k in range(20):
            SI._BATCH.pop(f"portal/adv-b{k}", None)


def test_bounced_portal_issues_go_last():
    """queue.py: a portal issue released PORTAL_BOUNCE_MAX times for a failed preparation goes behind all other open
    work; whoever released it so in the last day does not get it again (pool and single claims)."""
    import datetime as dt
    with tempfile.TemporaryDirectory() as t:
        q = TP.load_queue(TP.make_wt(Path(t)))
        a_, b_ = released_portal_task(q, "ML_adv1_18721003e1"), released_portal_task(q, "ML_adv1_18731003e1")
        (q.WT / "released").mkdir(exist_ok=True)
        now = dt.datetime.now(dt.timezone.utc)
        rows = [((now - dt.timedelta(hours=30)).isoformat(), a_, "X", "prelocate failed"),
                ((now - dt.timedelta(hours=2)).isoformat(), a_, "Y", "prelocate failed"),
                ((now - dt.timedelta(hours=1)).isoformat(), a_, "Z", "Nebraska portal issue: page images could not "
                                                                     "be fetched on this cloud machine"),
                ((now - dt.timedelta(hours=1)).isoformat(), b_, "tester", "prelocate failed"),
                ((now - dt.timedelta(hours=1)).isoformat(), "ML_snne_18801001e1", "tester", "feeder stopped before reading")]
        (q.WT / "released" / "log.csv").write_text("".join(",".join(f'"{x}"' for x in r) + "\n" for r in rows))
        b = q.portal_bounces()
        assert b[a_][0] == 3 and b[b_] == (1, {"tester"}) and "ML_snne_18801001e1" not in b, b
        pool = q._claim_pool(claim_args(), 100, 100)     # n 100: deprioritised tasks stay in the pool
        got = ids(pool)
        assert b_ not in got, got                          # tester released it for a failed preparation today
        key = next(x[0] for x in pool if x[1] and x[1]["task_id"] == a_)
        assert key[0] >= q.LATER_PRIORITY - 100 and got[-1] == a_, (key, got)      # three times: last
        q._BOUNCES.clear()
        got = ids(q._claim_pool(claim_args(who="someone else"), 100, 100))
        assert b_ in got and got[-1] == a_, got
        q.push_change = lambda *a, **k: True
        q.write_status = lambda *a, **k: None
        q._task_params_out = lambda t, tid: {}
        q._BOUNCES.clear()
        claimed = [g["claimed"] for g in (q.claim_one(claim_args(), quiet_empty=True) for _ in range(12)) if g]
        assert b_ not in claimed and claimed[-1] == a_, claimed
        assert q.portal_fail_release("portal zooms failed") and not q.portal_fail_release("rebalancing")


def test_read_ahead_keeps_the_pool_full():
    """feeder.read_ahead: the pre-locate pool plus one issue a lane, at least 2 x lanes (sprint unchanged at 2 x 24 or
    more); claims ask the queue's open-claim cap for room for it."""
    import feeder as F
    saved = (F.PRE_POOL, F.LOOKAHEAD)
    try:
        F.PRE_POOL, F.LOOKAHEAD = 32, 0
        assert F.read_ahead(6) == 38 and F.read_ahead(10) == 42 and F.read_ahead(24) == 56 and F.read_ahead(40) == 80
        F.LOOKAHEAD = 100
        assert F.read_ahead(6) == 100
        F.LOOKAHEAD = 0
        seen = []

        def fake_q(*args, timeout=600):
            seen.append(args)
            return subprocess.CompletedProcess(args, 3, "NO WORK OPEN\n", "")
        s2 = (F.q, F.prefer_file, F.lanes_width, F.haiku_screen.broken_here, F.portal_ok)
        F.q, F.prefer_file, F.lanes_width = fake_q, (lambda d: None), (lambda d: 6)
        F.haiku_screen.broken_here, F.portal_ok = (lambda: None), (lambda d=None: True)
        try:
            with tempfile.TemporaryDirectory() as td:
                assert F.claim_tasks("tester", Path(td), 4) == 0
            a = seen[-1]
            assert a[a.index("--lanes") + 1] == "19", a        # cap max(50, 4 x 19) = 76 for 38 ahead + 6 lanes
        finally:
            F.q, F.prefer_file, F.lanes_width, F.haiku_screen.broken_here, F.portal_ok = s2
    finally:
        F.PRE_POOL, F.LOOKAHEAD = saved


# ---------------------------------------------------------------- batch names
def test_hf_batch_names_keep_portal_folder():
    import feeder as F
    fs = ["market_local/bulk_regions/ak_albatross_ver01.jsonl.gz",
          "market_local/bulk_regions/portal/adv-20261209-071715_00000.jsonl.gz",
          "market_local/bulk_regions/portal/unl-s20261212-081410_00010.jsonl.gz",
          "market_local/page_images/ak_albatross_ver01.manifest.jsonl",
          "market_local/page_images/ak_albatross_ver01.tar",
          "market_local/page_images/kn_x_ver02.fallback.manifest.jsonl",
          "market_local/page_images/kn_y_ver01.fill4.manifest.jsonl",
          "market_local/page_images/_partial/kn_z_ver01.manifest.jsonl",
          "market_local/page_images/portal/adv-20261209-071715_00000.manifest.jsonl",
          "market_local/page_images/portal/adv-20261209-071715_00000.tar",
          "market_local/dataset/latest/prices.csv.gz"]
    b, s = F.hf_batch_names(fs)
    assert b == {"ak_albatross_ver01", "portal/adv-20261209-071715_00000", "portal/unl-s20261212-081410_00010"}, b
    assert s == {"ak_albatross_ver01", "kn_x_ver02", "kn_y_ver01", "portal/adv-20261209-071715_00000"}, s
    # every portal batch name in the repo copy is a name the portal tasks' pages carry
    idx = {p.name.removesuffix(".jsonl.gz") for p in (TP.ROOT / "data/markets/bulk_regions/portal").glob("*.jsonl.gz")}
    assert {"portal/" + n for n in idx} == set(F.repo_portal_batches())


def test_portal_batches_preferred():
    import feeder as F
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        saved = (F.hf_bulk_batches, dict(F._HF_LIST), F.repo_portal_batches)
        F.hf_bulk_batches = lambda: frozenset({TP.BATCH})
        F._HF_LIST["staged"] = frozenset({TP.BATCH})
        F.repo_portal_batches = lambda: [TP.BATCH]
        try:
            pf = F.prefer_file(d)
        finally:
            F.hf_bulk_batches, F.repo_portal_batches = saved[0], saved[2]
            F._HF_LIST.clear(); F._HF_LIST.update(saved[1])
        lines = pf.read_text().split()
        assert lines[0] == "!" + TP.BATCH, lines[:3]        # staged: marked first
        q = TP.load_queue(TP.make_wt(d / "q"))
        pool = q._claim_pool(claim_args(prefer=str(pf)), 1, 100)
        pref = [x[2][2][0] for x in pool if x[2] and x[0][3] < 0]
        assert set(PORTAL) <= set(pref), pref                # the portal issues are preferred candidates


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
