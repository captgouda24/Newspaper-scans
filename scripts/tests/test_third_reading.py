"""Tests of THIRD readings (<id>_R_R, 2026-12-12): a rescue re-read of an issue whose second reading (<id>_R) was itself
closed without being read: 21 issues of the auto-finish requeue (data/markets/rescreen/requeue_autofinish.txt, whose
second readings were the old feeder's "0 regions: nothing to read") and the second readings closed empty on the OCR
alone while the account's usage limit stopped the Haiku screen (limit_screen_requeue.py). They had no task id before.
  - autofinish_requeue.classify / limit_screen_requeue.classify list <id>_R for them; crop_requeue.plan / make_rescue
    make <id>_R_R a ready rescue task (params "reread": "rescue"), idempotently;
  - queue.py screen_split judges <id>_R_R by its first reading's id (issue_root), as it does <id>_R;
  - in the panel (commodities.superseding_rereads / iter_rows) the deepest rescue that qualifies replaces the reading
    in use, keyed by the first reading's id, and exactly one reading per issue is "first".
No network; a few seconds.

  python3 scripts/tests/test_third_reading.py      # or: python3 -m pytest scripts/tests/test_third_reading.py
"""
import importlib.util, json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="third-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
import autofinish_requeue as AR  # noqa: E402
import commodities as C  # noqa: E402
import crop_requeue as CR  # noqa: E402
import limit_screen_requeue as LS  # noqa: E402
import single_reader as sr  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _wj(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d))


def _issue(rows):
    return {"schema": "market_local/v2", "pages_checked": [1], "notes": None,
            "reports": [{"page_seq": 1, "heading": "Markets", "market_place": None, "distant": False,
                         "rows": [{"commodity_text": c, "price_text": p} for c, p in rows]}] if rows else []}


LIMIT_NOTE = ("0 regions after the Haiku screen (0 pages screened, $0): nothing to read (feeder); OCR ONLY on 4 pages: "
              "Haiku screen failed (claude error (success): You've hit your 5-hour limit · resets 5am (UTC)); lanes.py")


def test_unread_notes():
    assert AR.unread("0 regions: nothing to read (feeder); lanes.py claude x16")
    assert AR.unread("0 regions: nothing to read (prelocate_batch)")
    assert AR.unread("0 regions after the Haiku screen (0 pages screened, $0): nothing to read (feeder)")
    assert AR.unread(LIMIT_NOTE)
    assert not AR.unread("0 regions after the Haiku screen (4 pages screened, all pages, $0.05): nothing to read (feeder)")
    assert not AR.unread("1 regions; reader 0 min; width 16; feeder")
    assert not AR.unread("0 regions; reader 1 min; width 16; feeder")
    assert not AR.unread(None)
    assert LS.limit_empty(LIMIT_NOTE)
    assert LS.limit_empty(LIMIT_NOTE.replace("You've hit your 5-hour limit · resets 5am (UTC)",
                                             "Failed to authenticate: OAuth session expired and could not be refreshed"))
    assert not LS.limit_empty(LIMIT_NOTE.replace("You've hit your 5-hour limit · resets 5am (UTC)",
                                                 "API Error: Haiku 4.5 can't help with this."))
    assert not LS.limit_empty("0 regions: nothing to read (feeder)")
    assert not LS.limit_empty("3 regions; reader 1 min; screen 4 pages, failed on 1 pages (You've hit your 5-hour limit)")


def test_classify_third_readings():
    ids = ["A", "B", "C", "D", "E", "F"]
    done = {"A", "B", "C", "D", "E", "A_R", "B_R", "C_R", "D_R", "D_R_R"}
    keep, skip = AR.classify(ids, done=done, claims={"C_R_R"}, tasks=set(), checks=set(),
                             unread_r={"A_R", "C_R", "D_R"})
    # A: second reading unread -> its third; B: second reading was read; C: third claimed; D: third done; E: fresh
    assert keep == ["A_R", "E"], keep
    assert skip == [("B", "second_done"), ("C", "third_claimed"), ("D", "third_done"), ("F", "not_done")], skip
    keep, skip = LS.classify({"X", "Y_R", "Z", "W"}, done={"X", "Y_R", "Z", "Z_R", "W"}, claims=set(),
                             tasks={"W_R"}, checks=set())
    assert keep == ["X", "Y_R"] and skip == [("W", "next_queued"), ("Z", "next_done")], (keep, skip)


def test_limit_list_end_to_end():
    """limit_screen_requeue.py list on a throwaway git repo: done records read by blob id, the account-limit empties
    listed (a second reading as <id>_R), the others not, an issue whose next reading exists skipped"""
    import argparse, subprocess
    repo = Path(tempfile.mkdtemp(dir=_TMP))
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    g = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, env=env)
    g("init", "-q", "-b", "live")
    recs = {"ML_a_19000101e1": LIMIT_NOTE, "ML_b_19000101e1": "0 regions: nothing to read (feeder)",
            "ML_c_19000101e1": "x", "ML_c_19000101e1_R": LIMIT_NOTE, "ML_d_19000101e1": LIMIT_NOTE,
            "ML_d_19000101e1_R": "1 regions; reader 0 min"}
    for t, n in recs.items():
        _wj(repo / "done" / f"{t}.json", {"task_id": t, "notes": n, "done_at": "2026-12-11T01:00:00+00:00"})
    _wj(repo / "claims" / "x.json", {}); _wj(repo / "tasks" / "virtual" / "x.json", {}); _wj(repo / "checks" / "x", {})
    g("add", "-A"); g("commit", "-qm", "live")
    old = (CR.ROOT, LS.ROOT)
    CR.ROOT = LS.ROOT = repo
    out = repo / "list.txt"
    try:
        assert set(LS.done_records("live")) == set(recs)
        LS.cmd_list(argparse.Namespace(ref="live", out=str(out)))
    finally:
        CR.ROOT, LS.ROOT = old
    assert [t for t, _ in CR.read_list(out)] == ["ML_a_19000101e1", "ML_c_19000101e1_R"]
    assert "# skip ML_d_19000101e1\tnext_done" in out.read_text()


def test_plan_makes_third_reading_task():
    Q = _load("queue_third_q", "scripts/queue.py")
    wt = Path(tempfile.mkdtemp(dir=_TMP))
    Q.WT = wt
    b, r = "ML_a_19000101e1", "ML_a_19000101e1_R"
    for t in (b, r):
        _wj(wt / "tasks" / "params" / f"{t}.json", {"task_id": t, "type": "market_local", "pages": [{"page_seq": 1}],
                                                    "replicate_of": b if t == r else None})
        _wj(wt / "tasks" / "virtual" / f"{t}.json", {"task_id": t, "type": "market_local", "status": "ready",
                                                     "priority": "5", "source": "s",
                                                     "params": json.dumps({"file": f"tasks/params/{t}.json"})})
        _wj(wt / "done" / f"{t}.json", {"task_id": t})
    todo, skipped = CR.plan(Q, [r])
    assert [x for x, _ in todo] == [r] and not skipped, (todo, skipped)
    assert CR.make_rescue(Q, r, todo[0][1]) == [f"tasks/params/{r}_R.json", f"tasks/virtual/{r}_R.json"]
    P = json.loads((wt / "tasks" / "params" / f"{r}_R.json").read_text())
    assert P["task_id"] == r + "_R" and P["reread"] == "rescue"
    row = json.loads((wt / "tasks" / "virtual" / f"{r}_R.json").read_text())
    assert row["status"] == "ready" and row["task_id"] == r + "_R"
    assert any(t["task_id"] == r + "_R" for t in Q.load_tasks())
    os.environ["QUEUE_TASKS_DIR"] = str(wt / "qt")
    try:
        out = Q._task_params_out(row, r + "_R")
    finally:
        os.environ.pop("QUEUE_TASKS_DIR")
    assert sr.reread_kind(r + "_R", out["params_file"]) == "rescue"     # the single-shot reader, not an Opus check
    assert CR.plan(Q, [r]) == ([], {"pending": [r]})                    # idempotent
    assert Q.issue_root(r + "_R") == b and Q.issue_root(b) == b and C.issue_root(r + "_R") == b


def test_screen_split_judges_third_reading_by_its_first_reading():
    """with the first reading's id in check_ids (always read), <id>_R and <id>_R_R pass; before issue_root, <id>_R_R
    was looked up as "<id>_R", found in no plan, and held back as "outside the monthly sample" forever"""
    Q = _load("queue_third_s", "scripts/queue.py")
    Q.WT = Path(tempfile.mkdtemp(dir=_TMP))
    b = "ML_sn1_19000101e1"
    Q.load_sources = lambda: [("s", {"type": "market_local", "screen": True, "id_prefix": "ML"})]
    Q.era_status = lambda src: {}
    Q._screen_rows = lambda src: []
    Q._month_plan = lambda src: {"tid": {"ML_other_19000101e1": ("x", 0)}, "fill": ()}
    Q.every_issue_states = lambda src: set()
    Q.read_all_states = lambda src: set()
    Q.state_of_lccn = lambda src, l: "Nowhere"
    Q.check_ids = lambda: {b}
    assert Q.screen_split([b + "_R", b + "_R_R"]) == (set(), set())
    Q.check_ids = lambda: set()           # not always-read: both are judged alike (here: outside the plan)
    assert Q.screen_split([b + "_R", b + "_R_R"])[0] == {b + "_R", b + "_R_R"}


def test_panel_third_reading_replaces_reading_in_use():
    wt = Path(tempfile.mkdtemp(dir=_TMP))
    rd = wt / "results" / "market_local"
    rs = Path(tempfile.mkdtemp(dir=_TMP))
    W, O, B = ("Wheat", "75"), ("Oats", "30"), ("Butter", "20")

    def put(tid, rows, kind=None):
        _wj(rd / tid / "issue.json", _issue(rows))
        if kind:
            _wj(wt / "tasks" / "params" / f"{tid}.json", {"reread": kind})
    # a: first empty, second a CHECK closed unread, third a rescue with rows -> the third replaces the first
    put("ML_sn1_19000101e1", []); put("ML_sn1_19000101e1_R", [], "check"); put("ML_sn1_19000101e1_R_R", [W], "rescue")
    # b: first [W], second rescue [W, O] replaces it, third rescue empty -> the second stays in use
    put("ML_sn1_19000102e1", [W]); put("ML_sn1_19000102e1_R", [W, O], "rescue")
    put("ML_sn1_19000102e1_R_R", [], "rescue")
    # c: first [W], second rescue [W, O], third rescue [W, O, B] -> the third; the second is superseded too
    put("ML_sn1_19000103e1", [W]); put("ML_sn1_19000103e1_R", [W, O], "rescue")
    put("ML_sn1_19000103e1_R_R", [W, O, B], "rescue")
    # d: an ordinary second reading (depth 1), as before
    put("ML_sn1_19000104e1", []); put("ML_sn1_19000104e1_R", [O], "rescue")
    sup = C.superseding_rereads(rd, rescreen=rs)
    assert sup == {"ML_sn1_19000101e1_R_R": "ML_sn1_19000101e1", "ML_sn1_19000102e1_R": "ML_sn1_19000102e1",
                   "ML_sn1_19000103e1_R_R": "ML_sn1_19000103e1", "ML_sn1_19000104e1_R": "ML_sn1_19000104e1"}, sup
    old = C.RESCREEN
    C.RESCREEN = rs
    try:
        rows = list(C.iter_rows(rd))
    finally:
        C.RESCREEN = old
    first = {}
    for r in rows:
        if r["reading"] == "first":
            first.setdefault(r["issue"], set()).add(r["task_id"])
    assert first == {"ML_sn1_19000101e1": {"ML_sn1_19000101e1_R_R"}, "ML_sn1_19000102e1": {"ML_sn1_19000102e1_R"},
                     "ML_sn1_19000103e1": {"ML_sn1_19000103e1_R_R"}, "ML_sn1_19000104e1": {"ML_sn1_19000104e1_R"}}, first
    kinds = {(r["task_id"], r["reading"]) for r in rows}
    assert ("ML_sn1_19000103e1_R", "superseded") in kinds and ("ML_sn1_19000103e1", "superseded") in kinds
    assert ("ML_sn1_19000102e1", "superseded") in kinds
    assert sum(r["reading"] == "first" for r in rows) == 1 + 2 + 3 + 1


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
