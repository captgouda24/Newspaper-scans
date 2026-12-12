"""Tests of the account-limit guard of the Haiku page screen (2026-12-12). When the claude account hit its usage limit
("You've hit your 5-hour limit", "session limit", "weekly limit") or lost its login ("Failed to authenticate: OAuth
session expired"), every screen call failed and the feeder went on, closing issues the OCR alone found empty as EMPTY:
499 issues between 2026-12-09 and 12-12 (queue-state done/ notes "OCR ONLY ... Haiku screen failed (claude error
(success): You've hit your ...)"). Now:
1. haiku_screen.account_failure tells these reasons from passing or per-page failures (timeouts, a missing page
   image, a content refusal);
2. an issue whose screen failed for such a reason is released (never closed as empty, never handed to a reader half
   screened), and the feeder claims nothing for SCREEN_LIMIT_PAUSE;
3. an issue whose screen failed for another reason is still closed on the OCR alone, as before (failed_screen
   requeue lists pick those up).
No network, no model calls, a second.

  python3 scripts/tests/test_screen_account_limit.py      # or: python3 -m pytest scripts/tests/test_screen_account_limit.py
"""
import contextlib, json, os, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="acctlimit-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
os.environ["MARKET_FEED_DIR"] = os.path.join(_TMP, "feed")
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
        feeder._SCREEN_PAUSE.update(until=0.0, why="")
        assert feeder.fill("Tester", "", d, []) == 2
        again = feeder.fill("Tester", "", d, [])         # right after: claims nothing while the pause lasts
    return released, submitted, feeder.load(d), calls, again, d


def test_usage_limit_releases_and_pauses():
    for screened in (False, True):
        released, submitted, s, calls, again, d = _fill(LIMIT, screened)
        assert not submitted, submitted                          # nothing closed as EMPTY on the OCR alone
        assert s["ready"] == [], s["ready"]                      # nothing handed to a reader half screened
        assert len(released) == 1 and released[0][0] == feeder.ACCOUNT_RELEASE and len(released[0][1]) == 2, released
        assert not s.get("screen_broken") and not (d / "STOP").exists()      # not a broken machine: it lifts
        assert again == -1 and len(calls) == 1, (again, calls)  # the second round claimed nothing
        assert feeder._SCREEN_PAUSE["until"] > time.time() + feeder.SCREEN_LIMIT_PAUSE - 60
        assert "STOPPED BY THE ACCOUNT" in (d / "log.txt").read_text()
    feeder._SCREEN_PAUSE.update(until=0.0, why="")


def test_other_failures_unchanged():
    """a per-page failure (a page image loc.gov did not serve) goes on as before: the issue with an OCR region is made
    ready for a reader, the OCR-empty one goes on to be closed (here its toy params fail validate_local, so it is
    released for that, not for the account), and the feeder keeps claiming"""
    released, submitted, s, calls, again, d = _fill(OTHER[1], True)
    assert {x["task_id"] for x in s["ready"]} == {"ML_sn00000001_19000101e1"}, s["ready"]   # (claimed twice: the mock)
    assert all(w != feeder.ACCOUNT_RELEASE for w, _ in released), released
    assert again == 2 and len(calls) == 2, (again, calls)
    assert "STOPPED BY THE ACCOUNT" not in (d / "log.txt").read_text()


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
