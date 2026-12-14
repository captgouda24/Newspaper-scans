"""Tests of the feeder's streaming preparation (feeder.Feed, 2026-12-10) and the preparation fixes around it:

  - issues reach `ready` one by one as each is prepared, and the next claim starts while earlier issues are still
    being prepared (no batch-synchronous rounds); the first claim is small (FIRST_CHUNK);
  - stopping releases the claimed issues not started yet at once;
  - claims and releases of a running feeder skip the status rebuild (--no-status);
  - claim --prefer: batches marked "!" (staged on Hugging Face) are claimed first;
  - the profile summary (prep_profile.py) reads the events loc_rate.stat writes.
No network, no queue: claim_tasks / pre_one / after_one are stubbed. A few seconds.

  python3 scripts/tests/test_prep_stream.py      # or: python3 -m pytest scripts/tests/test_prep_stream.py
"""
import argparse, importlib.util, json, os, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load_feeder(feed_dir):
    os.environ["MARKET_FEED_DIR"] = str(feed_dir)
    os.environ["MARKET_AUTO_CALIBRATE"] = "0"     # never a real calibration run (it would push to the queue)
    m = load("feeder_stream_test", ROOT / "scripts" / "markets" / "feeder.py")
    real_q, real_fb = m.q, m.claim_fallback
    # no real fallback claims from tests: claim_fallback runs only once a test has replaced the module's q
    m.claim_fallback = lambda *a, **k: [] if m.q is real_q else real_fb(*a, **k)
    return m


def state(F, who, **kw):
    d = F.sdir(who)
    s = {"who": who, "width": 4, "ready": [], "handed": {}, "finished": [], "empty_done": 0, "empties_pending": [],
         "stopping": False, "done": False, "notes": "", "pid": os.getpid(), "submits_pid": os.getpid(),
         "reader_min": 5.0}
    s.update(kw)
    F.save(d, s)
    return d


def task(i):
    return {"claimed": f"ML_t{i:03d}", "params": {"params_file": f"/nonexistent/{i}.json", "workdir": f"/nonexistent/{i}"}}


def stub_prep(F, d, delay):
    """pre_one sleeps delay(tid); after_one puts every issue in `ready` (as the real one does) except every 3rd,
    which is empty."""
    F.pre_one = lambda t: (time.sleep(delay(t["claimed"])), (t, subprocess.CompletedProcess([], 0, "", ""), 1.0, []))[1]

    def after(d_, notes, t, pr, zooms):
        if int(t["claimed"][-3:]) % 3 == 0:
            return "empty", {"id": t["claimed"], "results": "/x", "items": 0, "tokens": 0, "notes": "empty"}, 0.001
        with F.locked(d_):
            s = F.load(d_)
            s["ready"].append({"task_id": t["claimed"], "params_file": "", "workdir": "", "regions": 1,
                               "ready_at": time.time(), "pages_without_ocr": [], "zooms": None})
            F.save(d_, s)
        return "ready", None, 0.001
    F.after_one = after


def test_stream_ready_one_by_one():
    with tempfile.TemporaryDirectory() as td:
        F = load_feeder(Path(td) / "feed")
        d = state(F, "Ann")
        stub_prep(F, d, lambda tid: 0.05 if tid != "ML_t101" else 1.5)    # one slow issue
        claims = []

        def claim(who, d_, n):
            claims.append((time.time(), n))
            return [task(len(claims) * 100 + i) for i in range(n)]
        F.claim_tasks = claim
        feed = F.Feed("Ann", "", d, workers=4)
        assert F.claim_into(feed, 3) == 3
        t0 = time.time()
        while not (F.load(d)["ready"] and F.load(d)["empties_pending"]) and time.time() - t0 < 5:
            time.sleep(0.02)
        # the fast issue is ready (and the empty one queued for done-many) while the slow one, claimed in the same
        # claim, is still being prepared
        s = F.load(d)
        assert [x["task_id"] for x in s["ready"]] == ["ML_t100"] and feed.inflight() == 1, (s, feed.inflight())
        assert [e["id"] for e in s["empties_pending"]] == ["ML_t102"]
        while feed.inflight() and time.time() - t0 < 5:
            time.sleep(0.02)
        assert [x["task_id"] for x in F.load(d)["ready"]] == ["ML_t100", "ML_t101"]
        feed.book()
        assert F.load(d)["screen_cost_usd"] > 0 and F.load(d)["flag_rate"] > 0


def test_stop_releases_pending():
    with tempfile.TemporaryDirectory() as td:
        F = load_feeder(Path(td) / "feed")
        d = state(F, "Ann")
        stub_prep(F, d, lambda tid: 0.3)
        F.claim_tasks = lambda who, d_, n: [task(i) for i in range(1, n + 1)]
        feed = F.Feed("Ann", "", d, workers=2)
        F.claim_into(feed, 10)
        time.sleep(0.1)
        gone = feed.cancel_pending()
        assert len(gone) == 8, gone                 # 2 being prepared, 8 not started: those go back at once
        t0 = time.time()
        while feed.inflight() and time.time() - t0 < 5:
            time.sleep(0.02)
        assert feed.inflight() == 0


def test_run_claims_overlap_preparation():
    """cmd_run: the first claim asks for FIRST_CHUNK; a second claim starts while the first claim's issues are still
    being prepared; the first issue is ready within a second (stubs); then a stop ends the run cleanly."""
    with tempfile.TemporaryDirectory() as td:
        F = load_feeder(Path(td) / "feed")
        d = state(F, "Ann")
        F.FIRST_CHUNK, F.CLAIM_CHUNK, F.FILLERS, F.LOOKAHEAD = 2, 6, 1, 12
        stub_prep(F, d, lambda tid: 0.4)
        claims, released = [], []
        prep_running_at_claim = []

        def claim(who, d_, n):
            claims.append(n)
            prep_running_at_claim.append(feed_box[0].inflight() if feed_box else 0)
            if len(claims) > 3:
                return 0
            return [task(len(claims) * 100 + i) for i in range(n)]
        feed_box = []
        real_feed = F.Feed

        def mk(*a, **k):
            f = real_feed(*a, **k)
            feed_box.append(f)
            return f
        F.Feed = mk
        F.claim_tasks = claim
        F.q = lambda *a, **k: subprocess.CompletedProcess(a, 0, "DONE\n", "")
        def submit(who, d_, force=False):        # the done-many commit, accepted
            with F.locked(d_):
                s = F.load(d_); s["submit_pending"], s["empties_pending"] = [], []; F.save(d_, s)
            return 0
        F.submit_readings = submit
        F.release_many = lambda who, items, notes, tries=6: (released.extend(items), [])[1]
        F.disk_guard.housekeeping = lambda: ""
        F.disk_guard.free_gb = lambda: 100.0
        F.self_update.pending = lambda upd: None
        t_start = time.time()
        first_ready = []
        real_sleep = time.sleep

        def sleep(x):
            s = F.load(d)
            if s["ready"] and not first_ready:
                first_ready.append(time.time() - t_start)
            if len(claims) >= 3 and not (d / "STOP").exists():
                (d / "STOP").write_text("x")
            if time.time() - t_start > 30:
                raise RuntimeError("run did not stop")
            real_sleep(min(x, 0.05))
        F.time.sleep = sleep
        try:
            F.cmd_run(argparse.Namespace(who="Ann", budget="fixed", week_budget=None, deadline=None, notes="",
                                         stop_at=95.0, week_stop_at=97.0, max_width=4, fixed_width=4))
        finally:
            F.time.sleep = real_sleep
        assert claims[0] == 2, claims                          # small first claim
        assert any(n > 0 for n in prep_running_at_claim[1:]), prep_running_at_claim   # claims overlap preparation
        assert first_ready and first_ready[0] < 3, first_ready
        s = F.load(d)
        assert s["done"] and not s["ready"], s                 # stopped: unread issues released
        assert released, "unread issues were released"


def test_no_status_flags():
    with tempfile.TemporaryDirectory() as td:
        F = load_feeder(Path(td) / "feed")
        d = state(F, "Ann")
        seen = []
        F.q = lambda *a, **k: (seen.append(a), subprocess.CompletedProcess(a, 3, "NO WORK OPEN\n", ""))[1]
        F.prefer_file = lambda d_: None
        F.claim_tasks("Ann", d, 4)
        assert "--no-status" not in seen[-1]          # solo / tests: as before
        F._STATUS_LOOP.append(True)
        try:
            F.claim_tasks("Ann", d, 4)
            assert "--no-status" in seen[-1]
            F.q = lambda *a, **k: (seen.append(a), subprocess.CompletedProcess(a, 0, "RELEASED x\n", ""))[1]
            F.release_many("Ann", [{"task_id": "x"}], "why")
            assert seen[-1][0] == "release" and "--no-status" in seen[-1]
        finally:
            F._STATUS_LOOP.clear()


def test_prefer_staged_first():
    Q = load("queue_prefer_test", ROOT / "scripts" / "queue.py")
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "p.txt"
        f.write_text("!b_staged\nb_bulk\n")
        a = argparse.Namespace(prefer=str(f))
        assert Q.prefer_batches(a) == {"b_staged", "b_bulk"} and Q.prefer_first(a) == {"b_staged"}
        rows = [{"batch": "b_bulk", "i": 0}, {"batch": "x", "i": 1}, {"batch": "b_staged", "i": 2},
                {"batch": "b_bulk", "i": 3}]
        Q._source_rows = lambda src: rows
        got = Q._prefer_rows({"index": "t"}, Q.prefer_batches(a), Q.prefer_first(a))
        assert [r["i"] for r in got] == [2, 0, 3], got


def test_profile_summary():
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "stats.jsonl"
        os.environ["LOC_RATE_STATS"] = str(f)
        try:
            LR = load("loc_rate_test", ROOT / "scripts" / "loc_rate.py")
            LR.STATE = Path(td) / "rate.json"
            threading.current_thread().prep_tag = "ML_a"
            LR.wait("https://tile.loc.gov/image-services/iiif/x/full/2300,/0/default.jpg")
            LR.stat("issue", issue="ML_a", total=10.0, stages={"screen": 8.0, "zooms": 2.0}, flagged=True, pages=4,
                    source="bulk")
            LR.stat("haiku", queued=0.5, call=9.0, page=1)
        finally:
            os.environ.pop("LOC_RATE_STATS", None)
            threading.current_thread().prep_tag = None
        ev = [json.loads(x) for x in f.read_text().splitlines()]
        assert ev[0]["k"] == "loc" and ev[0]["svc"] == "image" and ev[0]["tag"] == "ML_a", ev[0]
        PP = load("prep_profile_test", ROOT / "scripts" / "markets" / "prep_profile.py")
        sm = PP.summary(ev)
        assert sm["issues_prepared"] == 1 and sm["loc_requests"]["image"]["per_issue"] == 1.0
        assert sm["stages"]["screen"]["share_of_issue_time"] == 0.8 and sm["haiku"]["calls"] == 1


def test_broken_screen_releases_and_stops():
    """Pillow guard through the streaming feed: an issue whose screen failed for a local reason (no Pillow) is
    released, not closed as empty nor made ready, and the feeder is told to stop (STOP marker, screen_broken)."""
    with tempfile.TemporaryDirectory() as td:
        F = load_feeder(Path(td) / "feed")
        d = state(F, "Ann")
        F.pre_one = lambda t: (t, subprocess.CompletedProcess([], 0, "", ""), 1.0, [])
        F.after_one = lambda d_, notes, t, pr, zooms: ("broken", "No module named 'PIL'", 0.0)
        F.claim_tasks = lambda who, d_, n: [task(i) for i in range(1, n + 1)]
        feed = F.Feed("Ann", "", d, workers=2)
        F.claim_into(feed, 2)
        t0 = time.time()
        while feed.inflight() and time.time() - t0 < 5:
            time.sleep(0.02)
        s = F.load(d)
        assert not s["ready"] and not s["empties_pending"], s
        assert s.get("screen_broken") and (d / "STOP").exists()
        assert sorted(x[0]["task_id"] for x in feed.to_release) == ["ML_t001", "ML_t002"]
        assert {x[1] for x in feed.to_release} == {F.BROKEN_RELEASE}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
