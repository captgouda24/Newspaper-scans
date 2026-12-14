"""Tests of the account-limit guard of the Haiku page screen (2026-12-12). When the claude account hit its usage limit
("You've hit your 5-hour limit", "session limit", "weekly limit") or lost its login ("Failed to authenticate: OAuth
session expired"), every screen call failed and the feeder went on, closing issues the OCR alone found empty as EMPTY:
499 issues between 2026-12-09 and 12-12 (queue-state done/ notes "OCR ONLY ... Haiku screen failed (claude error
(success): You've hit your ...)"). Now:
1. haiku_screen.account_failure tells these reasons from passing or per-page failures (timeouts, a missing page
   image, a content refusal);
2. an issue whose screen failed for such a reason is released (never closed as empty, never handed to a reader half
   screened), and the feeder claims nothing until the reset time the message names, else for SCREEN_LIMIT_PAUSE
   doubled after each stop (15, 30, 60 min, at most 2 h);
2b. after that wait it claims nothing until one screen test call (haiku_screen.self_test) passes, and then first only
   SCREEN_PROBE_CHUNK issues: before, it claimed 48 the moment 15 min were up, all failed again, and one machine
   released 138 issues in an hour (claim/release loop);
3. an issue whose screen failed for another reason is still closed on the OCR alone, as before (failed_screen
   requeue lists pick those up).
No network, no model calls, a second.

  python3 scripts/tests/test_screen_account_limit.py      # or: python3 -m pytest scripts/tests/test_screen_account_limit.py
"""
import contextlib, datetime as dt, json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="acctlimit-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
os.environ["MARKET_FEED_DIR"] = os.path.join(_TMP, "feed")
os.environ["MARKET_AUTO_CALIBRATE"] = "0"     # never a real calibration run (it would push to the queue)
os.environ.setdefault("LOC_RATE_FILE", os.path.join(_TMP, "loc-rate.json"))
import feeder  # noqa: E402
import haiku_screen  # noqa: E402

LIMIT = "claude error (success): You've hit your 5-hour limit · resets 5am (UTC)"
REAL = [LIMIT, "claude error (success): You've hit your session limit · resets 3pm (America/Chicago)",
        "claude error (success): You've hit your weekly limit · resets Dec 14, 2pm (UTC)",
        "claude error (success): Failed to authenticate: OAuth session expired and could not be refreshed"]
OTHER = ["timeout: no answer from `claude --model haiku` in 180 s", "page image not fetched (Hugging Face and loc.gov)",
         "claude error (success): API Error: Haiku 4.5 can't help with this. Start a new session to continue.",
         "ModuleNotFoundError: No module named 'PIL'", "no reason recorded", ""]


def test_account_failure_classes():
    for r in REAL:
        assert haiku_screen.account_failure(r), r
    for r in OTHER:
        assert not haiku_screen.account_failure(r), r
    assert feeder.account_screen_failure(None) is None
    assert feeder.account_screen_failure({"screened": [1], "failed": []}) is None
    assert feeder.account_screen_failure({"screened": [1], "failed": [2], "fail_reason": LIMIT}) == LIMIT
    assert feeder.account_screen_failure({"screened": [], "failed": [1], "fail_reason": OTHER[0]}) is None


@contextlib.contextmanager
def patched(mod, **kw):
    old = {k: getattr(mod, k) for k in kw}
    for k, v in kw.items():
        setattr(mod, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(mod, k, v)


def _feed_dir():
    d = Path(tempfile.mkdtemp(dir=_TMP))
    feeder.save(d, {"ready": [], "handed": {}, "finished": [], "empty_done": 0, "width": 4})
    return d


def _fill(reason, screened):
    """One fill round of two issues (one the OCR finds empty, one with an OCR region) whose screen failed with
    `reason` on page 2 (and page 1 too unless `screened`). Returns (released, submitted, state, claim calls)."""
    d = _feed_dir()
    tasks = []
    for i in range(2):
        W = tempfile.mkdtemp(dir=_TMP)
        P = os.path.join(W, "params.json")
        json.dump({"pages": [{"page_seq": 1, "page_id": "p1", "batch": "b"}, {"page_seq": 2, "page_id": "p2",
                                                                              "batch": "b"}]}, open(P, "w"))
        tasks.append({"claimed": f"ML_sn0000000{i}_19000101e1", "params": {"params_file": P, "workdir": W}})
    rec = lambda tid, batch: {"pages": [{"page_seq": 1}, {"page_seq": 2}], "pages_without_ocr": [],
                              "regions": [] if tid.endswith("0_19000101e1") else
                              [{"page_seq": 1, "page_id": "p1", "box": [0, 0, 1, 1]}]}

    def screen(tid, reg, P, W):
        return {**reg, "haiku_screen": {"screened": [1] if screened else [], "failed": [2] if screened else [1, 2],
                                        "fail_reason": reason, "cost_usd": 0}}
    released, submitted, calls = [], [], []
    claim_out = subprocess.CompletedProcess([], 0, json.dumps({"tasks": tasks}), "")
    ident = lambda tid, reg, *a: reg
    with patched(feeder, q=lambda *a, **k: calls.append(a) or claim_out, prefer_file=lambda d: None, bulk_record=rec,
                 page_filter=lambda tid, reg: reg, spot_filter=ident, distant_filter=ident, screen_filter=screen,
                 release_many=lambda who, items, why, **k: released.append((why, [i["task_id"] for i in items])) or [],
                 submit_empties=lambda who, d, new=(), **k: submitted.extend(new)), \
            patched(feeder.prefetch_zooms, prefetch=lambda P, W: []), \
            patched(haiku_screen, broken_here=lambda: None):
        feeder._SCREEN_RUN.update(fails=0, said=0.0)
        feeder.screen_pause_clear()
        assert feeder.fill("Tester", "", d, []) == 2
        again = feeder.fill("Tester", "", d, [])         # right after: claims nothing while the pause lasts
    return released, submitted, feeder.load(d), calls, again, d


def limit_soon():
    """LIMIT with a reset hour 1-2 hours from now (UTC): a fixed "resets 5am" is no reset time at all from 05:00 to
    09:00 UTC (limit_reset_at: an hour that has just passed), so the test failed at those times of day"""
    h = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)).hour
    return LIMIT.replace("resets 5am", f"resets {h % 12 or 12}{'am' if h < 12 else 'pm'}")


def test_usage_limit_releases_and_pauses():
    lim = limit_soon()
    assert feeder.limit_reset_at(lim) is not None, lim
    for screened in (False, True):
        released, submitted, s, calls, again, d = _fill(lim, screened)
        assert not submitted, submitted                          # nothing closed as EMPTY on the OCR alone
        assert s["ready"] == [], s["ready"]                      # nothing handed to a reader half screened
        assert len(released) == 1 and released[0][0] == feeder.ACCOUNT_RELEASE and len(released[0][1]) == 2, released
        assert not s.get("screen_broken") and not (d / "STOP").exists()      # not a broken machine: it lifts
        assert again == -1 and len(calls) == 1, (again, calls)  # the second round claimed nothing
        # the message names its reset time ("resets 7am (UTC)"): no claims until a minute after it
        assert abs(feeder._SCREEN_PAUSE["until"] - (feeder.limit_reset_at(lim) + 60)) < 5, feeder._SCREEN_PAUSE
        assert "STOPPED BY THE ACCOUNT" in (d / "log.txt").read_text()
    feeder.screen_pause_clear()


def test_other_failures_unchanged():
    """a per-page failure (a page image loc.gov did not serve) goes on as before: the issue with an OCR region is made
    ready for a reader, the OCR-empty one goes on to be closed (here its toy params fail validate_local, so it is
    released for that, not for the account), and the feeder keeps claiming"""
    released, submitted, s, calls, again, d = _fill(OTHER[1], True)
    assert {x["task_id"] for x in s["ready"]} == {"ML_sn00000001_19000101e1"}, s["ready"]   # (claimed twice: the mock)
    assert all(w != feeder.ACCOUNT_RELEASE for w, _ in released), released
    assert again == 2 and len(calls) == 2, (again, calls)
    assert "STOPPED BY THE ACCOUNT" not in (d / "log.txt").read_text()


# ---------------------------------------------------------------- after the pause: probe, backoff, a small claim
NOW = dt.datetime(2026, 12, 12, 4, 0, tzinfo=dt.timezone.utc).timestamp()
NO_RESET = "claude error (success): Claude AI usage limit reached, please try again later"


def utc(*a):
    return dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp()


def test_reset_time_parsed():
    assert feeder.limit_reset_at(REAL[0], NOW) == utc(2026, 12, 12, 5, 0)                # resets 5am (UTC)
    assert feeder.limit_reset_at(REAL[0], utc(2026, 12, 12, 1, 0)) == utc(2026, 12, 12, 5, 0)
    assert feeder.limit_reset_at(REAL[0], utc(2026, 12, 11, 23, 0)) == utc(2026, 12, 12, 5, 0)  # past midnight
    assert feeder.limit_reset_at(REAL[0], utc(2026, 12, 12, 5, 2)) is None      # just passed: backoff, not 24 h
    assert feeder.screen_pause_seconds(REAL[0], 0, utc(2026, 12, 12, 5, 2))[0] == 900
    assert feeder.screen_pause_seconds(REAL[2], 0, utc(2026, 12, 14, 14, 5))[0] == 900    # a dated reset just past
    assert feeder.limit_reset_at(REAL[1], NOW) == utc(2026, 12, 12, 21, 0)               # 3pm America/Chicago (CST)
    assert feeder.limit_reset_at(REAL[2], NOW) == utc(2026, 12, 14, 14, 0)               # Dec 14, 2pm (UTC)
    assert feeder.limit_reset_at("Claude AI usage limit reached|1765555200", NOW) == 1765555200
    assert feeder.limit_reset_at("You've hit your limit · resets 11:30pm (UTC)", NOW) == utc(2026, 12, 12, 23, 30)
    assert feeder.limit_reset_at("You've hit your limit · resets Jan 2, 9am (UTC)", utc(2026, 12, 30)) == \
        utc(2027, 1, 2, 9, 0)
    for r in (REAL[3], NO_RESET, "resets 5 (UTC)", "You've hit your limit · resets 3pm (Mars/Olympus)", "", None):
        assert feeder.limit_reset_at(r, NOW) is None, r
    secs, how = feeder.screen_pause_seconds(REAL[0], 3, NOW)
    assert secs == 3600 + 60 and how == "until the limit resets"      # a named reset beats the backoff
    assert [feeder.screen_pause_seconds(NO_RESET, k, NOW)[0] for k in range(6)] == [900, 1800, 3600, 7200, 7200, 7200]


def _claim_harness(probe):
    """claim_tasks with the queue mocked (each claim returns as many toy tasks as asked) and the screen test call
    answering from `probe` (a list of (ok, detail), one per call). Returns (d, claims: chunk per claim, probes)."""
    d = _feed_dir()
    claims, probes = [], []

    def qq(*a, **k):
        n = int(a[a.index("--batch") + 1])
        claims.append(n)
        return subprocess.CompletedProcess([], 0, json.dumps({"tasks": [{"claimed": f"ML_x{len(claims)}_{i}"}
                                                                         for i in range(n)]}), "")
    return d, claims, probes, dict(q=qq, prefer_file=lambda d: None, note_claimed=lambda d, t: None,
                                   portal_ok=lambda d: True), \
        dict(broken_here=lambda: None, available=lambda: True,
             self_test=lambda timeout=None, exe=None: probes.append(timeout) or probe.pop(0))


def test_probe_backoff_and_small_first_claim():
    d, claims, probes, fp, hp = _claim_harness([(False, NO_RESET),
                                                (False, NO_RESET),
                                                (True, "local (high), $0.002")])
    with patched(feeder, **fp), patched(haiku_screen, **hp):
        feeder.screen_pause_clear()
        assert feeder.claim_tasks("Tester", d, 48) and claims == [48]           # no stop: a full batch, no probe
        t0 = time.time()
        feeder.screen_pause(d, NO_RESET)
        feeder.screen_pause(d, NO_RESET)        # other issues in flight hit it too: the same wait, no escalation
        assert t0 + 890 < feeder._SCREEN_PAUSE["until"] < time.time() + 910 and feeder._SCREEN_PAUSE["level"] == 1
        assert feeder.claim_tasks("Tester", d, 48) == -1 and claims == [48] and not probes   # waiting: no probe
        feeder._SCREEN_PAUSE["until"] = time.time() - 1                    # 15 min later: probe, still stopped
        assert feeder.claim_tasks("Tester", d, 48) == -1 and claims == [48] and len(probes) == 1
        assert time.time() + 1790 < feeder._SCREEN_PAUSE["until"] < time.time() + 1810      # then 30 min
        feeder._SCREEN_PAUSE["until"] = time.time() - 1
        assert feeder.claim_tasks("Tester", d, 48) == -1 and claims == [48] and len(probes) == 2
        assert time.time() + 3590 < feeder._SCREEN_PAUSE["until"] < time.time() + 3610      # then 60 min
        feeder._SCREEN_PAUSE["until"] = time.time() - 1
        got = feeder.claim_tasks("Tester", d, 48)              # the probe passes: a small claim first
        assert len(got) == feeder.SCREEN_PROBE_CHUNK == 2 and claims == [48, 2] and len(probes) == 3
        assert feeder.claim_tasks("Tester", d, 48) and claims == [48, 2, 48] and len(probes) == 3   # then as usual
        assert feeder._SCREEN_PAUSE["level"] == 3                # no issue screened yet: the next stop waits 2 h
        feeder.screen_pause(d, NO_RESET)
        assert time.time() + 7190 < feeder._SCREEN_PAUSE["until"] < time.time() + 7210
        feeder.screen_pause_clear()
        feeder.screen_pause(d, NO_RESET)
        feeder.screen_health(d, {"screened": [1], "failed": []})     # a screened issue: the backoff starts over
        assert feeder._SCREEN_PAUSE["level"] == 0
    log = (d / "log.txt").read_text()
    assert log.count("STOPPED BY THE ACCOUNT") == 3 and log.count("still stopped by the account") == 2, log
    assert "claiming again, 2 issues first" in log
    feeder.screen_pause_clear()


def test_no_claims_while_limit_holds():
    """The usage limit holds for 3 h (no reset time in the message): the old rule claimed 48 every 15 min (4 x 48 =
    192 issues released an hour); now no issue is claimed while it holds, only probes, 15 + 30 + 60 + 120 min apart."""
    d, claims, probes, fp, hp = _claim_harness([(False, NO_RESET)] * 10)
    clock = [time.time()]
    with patched(feeder, **fp), patched(haiku_screen, **hp), patched(feeder.time, time=lambda: clock[0]):
        feeder.screen_pause_clear()
        feeder.screen_pause(d, NO_RESET)
        start = clock[0]
        while clock[0] < start + 3 * 3600:
            feeder.claim_tasks("Tester", d, 48)
            clock[0] += 60                       # the feeder asks again every minute
    assert claims == [] and len(probes) == 3, (claims, probes)     # at 15, 45, 105 min (next: 225 min)
    feeder.screen_pause_clear()


def test_probe_other_failure_small_claim():
    """a probe that fails for another reason (a timeout, no claude CLI) does not hold claims: a small claim goes ahead"""
    for hp_extra, probe in (({}, [(False, "timeout: no answer from `claude --model haiku` in 180 s")]),
                            ({"available": lambda: False}, [])):
        d, claims, probes, fp, hp = _claim_harness(probe)
        with patched(feeder, **fp), patched(haiku_screen, **{**hp, **hp_extra}):
            feeder.screen_pause_clear()
            feeder.screen_pause(d, NO_RESET)
            feeder._SCREEN_PAUSE["until"] = time.time() - 1
            assert len(feeder.claim_tasks("Tester", d, 48)) == 2 and claims == [2]
            assert feeder.claim_tasks("Tester", d, 48) and claims == [2, 48]
            assert len(probes) == (0 if hp_extra else 1)
    feeder.screen_pause_clear()


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:
                fails += 1
                import traceback
                traceback.print_exc()
                print("FAIL", name, type(e).__name__, e)
    sys.exit(1 if fails else 0)
