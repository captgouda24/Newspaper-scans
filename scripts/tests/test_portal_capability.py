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
def fresh_portal(F, mode="auto", every=3600.0):
    F.PORTAL_MODE, F.PORTAL_PROBE_EVERY = mode, every
    F._PORTAL.update(ok=None, at=0.0, why="not probed yet", running=False, said=None)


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
        F.portal_failed("nothing readable")    # an issue with nothing readable: portal claims stop ...
        assert F.portal_ok() is False          # ... at once, and a new probe starts right away
        wait_probe(F)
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
