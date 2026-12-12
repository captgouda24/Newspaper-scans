"""Tests of the end of the re-read release loop (2026-12-12). A second reading (<id>_R) whose Haiku page screen failed on
EVERY page is released ("haiku screen failed: re-read released") instead of being finished on the OCR alone. For some
issues the screen fails everywhere, so they were released forever (ML_sn89067274_19041229e1_R: 46 times, 9 people).
Now:
1. feeder.reread_fail_releases counts this task's releases with exactly that note in the queue's released/log.csv,
   (each since REREAD_FAIL_SINCE; older ones, from before the account guard, once per person); an account stop
   (ACCOUNT_RELEASE: the usage-limit / login pause) never counts, nor do other tasks or other notes;
2. below REREAD_FAIL_MAX the re-read is still released;
3. at REREAD_FAIL_MAX it is handed to a reader with every page read whole (pages_without_ocr = all pages,
   regions.json "unscreened_handoff"), not released and not closed as empty;
4. an account stop on such a re-read is still released with ACCOUNT_RELEASE and pauses claims, whatever the count;
5. a first reading whose screen failed everywhere is unchanged (not handed over).
No network, no model calls, a second.

  python3 scripts/tests/test_reread_release_loop.py      # or: python3 -m pytest scripts/tests/test_reread_release_loop.py
"""
import contextlib, csv, io, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="relloop-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
os.environ["MARKET_FEED_DIR"] = os.path.join(_TMP, "feed")
os.environ.setdefault("LOC_RATE_FILE", os.path.join(_TMP, "loc-rate.json"))
import feeder  # noqa: E402
import haiku_screen  # noqa: E402

TID = "ML_sn00000000_19000101e1_R"
LIMIT = "claude error (success): You've hit your 5-hour limit · resets 5am (UTC)"
TIMEOUT = "timeout: no answer from `claude --model haiku` in 180 s"


def _log(rows):
    f = io.StringIO()
    csv.writer(f).writerows(rows)
    return f.getvalue()


def _rel(n, tid=TID, note=None, when="2026-12-12T06:00:00+00:00", who="Someone"):
    return [[when, tid, who, note or feeder.REREAD_FAIL_RELEASE] for _ in range(n)]


def test_count():
    assert feeder.reread_fail_releases(TID, "") == 0
    assert feeder.reread_fail_releases(TID, _log(_rel(2))) == 2
    rows = (_rel(2) + _rel(5, note=feeder.ACCOUNT_RELEASE)                 # the usage-limit pause: never counts
            + _rel(4, when="2026-12-11T15:22:31+00:00")                    # before the account guard: once a person
            + _rel(2, when="2026-12-11T15:22:31+00:00", who='Kass "Evil Hag", B')
            + _rel(3, tid=TID + "_R") + _rel(3, tid=TID[:-2])              # other readings of the issue
            + _rel(2, note="prelocate failed") + _rel(1, note='a "quoted, note"'))
    assert feeder.reread_fail_releases(TID, _log(rows)) == 4
    # the account stop before the guard: one person's many releases count once
    assert feeder.reread_fail_releases(TID, _log(_rel(46, when="2026-12-11T23:41:13+00:00"))) == 1


def test_count_reads_queue_log():
    q = Path(os.environ["QUEUE_WORKTREE"]) / "released"
    q.mkdir(parents=True, exist_ok=True)
    (q / "log.csv").write_text(_log(_rel(3) + _rel(9, note=feeder.ACCOUNT_RELEASE)), encoding="utf-8")
    try:
        assert feeder.reread_fail_releases(TID) == 3
    finally:
        (q / "log.csv").unlink()
    assert feeder.reread_fail_releases(TID) == 0       # no log: nothing counted (released as before)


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


def _after(tid, reason, count):
    """after_one on an issue of three pages the OCR found empty whose screen failed on every page with `reason`,
    with `count` earlier REREAD_FAIL_RELEASE releases. Returns (kind, x, regions.json, state, prefetch calls, d)."""
    d = Path(tempfile.mkdtemp(dir=_TMP))
    feeder.save(d, {"ready": [], "handed": {}, "finished": [], "empty_done": 0, "width": 4})
    W = tempfile.mkdtemp(dir=_TMP)
    os.makedirs(os.path.join(W, "out"))
    P = os.path.join(W, "params.json")
    json.dump({"pages": [{"page_seq": s, "page_id": f"p{s}", "batch": "b"} for s in (1, 2, 3)]}, open(P, "w"))
    json.dump({"issue": tid, "pages": [], "regions": [], "pages_without_ocr": [],
               "haiku_screen": {"screened": [], "failed": [1, 2, 3], "fail_reason": reason, "cost_usd": 0}},
              open(os.path.join(W, "regions.json"), "w"))
    t = {"claimed": tid, "params": {"params_file": P, "workdir": W}}
    calls = []
    zoom = lambda P, W: calls.append(json.load(open(os.path.join(W, "regions.json")))) or [
        {"path": "x.jpg", "page_seq": s, "page_id": f"p{s}", "box": None, "kind": "page"} for s in (1, 2, 3)]
    with patched(feeder, reread_fail_releases=lambda t_: count), \
            patched(feeder.prefetch_zooms, prefetch=zoom), patched(haiku_screen, broken_here=lambda: None):
        feeder._SCREEN_RUN.update(fails=0, said=0.0)
        feeder._SCREEN_PAUSE.update(until=0.0, why="")
        kind, x, _ = feeder.after_one(d, "", t, subprocess.CompletedProcess([], 0, "bulk", ""), None)
    paused = feeder._SCREEN_PAUSE["until"] > 0
    feeder._SCREEN_PAUSE.update(until=0.0, why="")
    return kind, x, json.load(open(os.path.join(W, "regions.json"))), feeder.load(d), calls, paused


def test_released_below_max():
    for n in range(feeder.REREAD_FAIL_MAX):
        kind, x, reg, s, calls, _ = _after(TID, TIMEOUT, n)
        assert (kind, x) == ("release", feeder.REREAD_FAIL_RELEASE), (n, kind, x)
        assert s["ready"] == [] and not calls and "unscreened_handoff" not in reg


def test_handed_over_at_max():
    for n in (feeder.REREAD_FAIL_MAX, 46):
        kind, x, reg, s, calls, paused = _after(TID, TIMEOUT, n)
        assert (kind, x) == ("ready", None), (n, kind, x)
        assert reg["pages_without_ocr"] == [1, 2, 3] and reg["unscreened_handoff"]["releases"] == n, reg
        assert len(calls) == 1 and calls[0]["pages_without_ocr"] == [1, 2, 3]      # overviews of every page
        assert [r["task_id"] for r in s["ready"]] == [TID] and s["ready"][0]["pages_without_ocr"] == [1, 2, 3]
        assert len(s["ready"][0]["zooms"]) == 3 and not paused


def test_account_stop_never_handed_over():
    kind, x, reg, s, calls, paused = _after(TID, LIMIT, 46)
    assert (kind, x) == ("release", feeder.ACCOUNT_RELEASE) and paused and s["ready"] == [] and not calls


def test_first_reading_unchanged():
    """a first reading is not a re-read: never handed over (it goes on to its OCR-only verdict as before; here its
    toy params fail validate_local, so it is released for that)"""
    kind, x, reg, s, calls, _ = _after(TID[:-2], TIMEOUT, 46)
    assert kind != "ready" and x != feeder.REREAD_FAIL_RELEASE and s["ready"] == [] and not calls, (kind, x)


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
