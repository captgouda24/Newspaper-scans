"""Tests of the crop requeue (scripts/markets/crop_requeue.py, notes/crop_headnote_fix.md): readings made with the old
crops go out as RESCUE re-reads (<id>_R, "reread": "rescue": the single-shot reader, not an accuracy check), the
requeue is idempotent and skips issues whose <id>_R is already a task, claimed or done; and in the panel a rescue
re-read replaces its issue's first reading (commodities.superseding_rereads), while a check reading never does and an
empty re-read never erases rows. No network, under a few seconds.

  python3 scripts/tests/test_crop_requeue.py      # or: python3 -m pytest scripts/tests/test_crop_requeue.py
"""
import importlib.util, json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="cropreq-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
import commodities as C  # noqa: E402
import crop_requeue as CR  # noqa: E402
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


def test_lists_feed_queue_and_reader():
    """requeue_crop.txt / requeue_crop_edge.txt (id, reason, '# skip' comments) make <id>_R a rescue re-read in
    queue.py and single_reader.py; skipped ids do not"""
    Q = _load("queue_crop_t", "scripts/queue.py")
    d = Path(tempfile.mkdtemp(dir=_TMP))
    wt = Path(tempfile.mkdtemp(dir=_TMP))
    Q.WT, Q.RESCREEN, Q.REQUEUE_FAILED_SCREEN = wt, d, d / "requeue_failed_screen.txt"
    Q._RS.clear()
    (d / "requeue_crop.txt").write_text("# head\nML_a_19000101e1\tcut\nML_h_19000101e1\theadnote\n"
                                        "# skip ML_s_19000101e1_R\tcut\tthird\n")
    (d / "requeue_crop_edge.txt").write_text("# head\nML_e_19000101e1\tedge\n")
    assert Q.reopened_hits() == {"ML_a_19000101e1", "ML_h_19000101e1", "ML_e_19000101e1"}
    assert [Q.reread_kind(t) for t in ("ML_a_19000101e1_R", "ML_e_19000101e1_R", "ML_s_19000101e1_R",
                                       "ML_a_19000101e1")] == ["rescue", "rescue", "check", None]
    old = (sr.RESCREEN, dict(sr._RESCUE))
    sr.RESCREEN = d
    sr._RESCUE.clear()
    try:
        assert {"ML_a_19000101e1", "ML_e_19000101e1"} <= sr.rescue_ids()
        assert sr.reread_kind("ML_e_19000101e1_R", str(d / "missing.json")) == "rescue"
    finally:
        sr.RESCREEN = old[0]
        sr._RESCUE.clear(); sr._RESCUE.update(old[1])


def test_classify_dedup_and_skips():
    items = [("ML_a_1e1", "cut"), ("ML_a_1e1", "edge"), ("ML_b_1e1_R", "cut"), ("ML_c_1e1", "cut"),
             ("ML_d_1e1", "headnote")]
    keep, skip = CR.classify(items, {"ML_c_1e1_R"}, lambda t: t == "ML_d_1e1")
    assert keep == [("ML_a_1e1", "cut")]
    assert skip == [("ML_b_1e1_R", "cut", "third"), ("ML_c_1e1", "cut", "second"), ("ML_d_1e1", "headnote", "newcode")]


def test_queue_makes_rescue_rereads_idempotent():
    Q = _load("queue_crop_q", "scripts/queue.py")
    wt = Path(tempfile.mkdtemp(dir=_TMP))
    Q.WT = wt
    for b in ("ML_a_19000101e1", "ML_b_19000101e1", "ML_c_19000101e1", "ML_d_19000101e1", "ML_e_19000101e1",
              "ML_f_19000101e1"):
        _wj(wt / "tasks" / "params" / f"{b}.json", {"task_id": b, "type": "market_local", "pages": [{"page_seq": 1}],
                                                    "replicate_of": None})
        _wj(wt / "tasks" / "virtual" / f"{b}.json", {"task_id": b, "type": "market_local", "status": "ready",
                                                     "priority": "5", "skip_screen": 0.9, "source": "s",
                                                     "params": json.dumps({"file": f"tasks/params/{b}.json"})})
        if b != "ML_f_19000101e1":
            _wj(wt / "done" / f"{b}.json", {"task_id": b})
    _wj(wt / "claims" / "ML_b_19000101e1_R.json", {"who": "X"})     # a second reading being read now
    _wj(wt / "done" / "ML_c_19000101e1_R.json", {"task_id": "ML_c_19000101e1_R"})
    (wt / "checks").mkdir()
    (wt / "checks" / "ML_d_19000101e1").write_text("GPT\n")          # its re-read would be a check
    ids = ["ML_a_19000101e1", "ML_b_19000101e1", "ML_c_19000101e1", "ML_d_19000101e1", "ML_e_19000101e1",
           "ML_f_19000101e1"]
    todo, skipped = CR.plan(Q, ids)
    assert [b for b, _ in todo] == ["ML_a_19000101e1", "ML_e_19000101e1"], todo
    assert skipped == {"claimed": ["ML_b_19000101e1"], "done": ["ML_c_19000101e1"], "check": ["ML_d_19000101e1"],
                       "not_done": ["ML_f_19000101e1"]}, skipped
    for b, t0 in todo:
        assert CR.make_rescue(Q, b, t0) == [f"tasks/params/{b}_R.json", f"tasks/virtual/{b}_R.json"]
    P = json.loads((wt / "tasks" / "params" / "ML_a_19000101e1_R.json").read_text())
    assert P["reread"] == "rescue" and P["task_id"] == "ML_a_19000101e1_R" and P["replicate_of"] == "ML_a_19000101e1"
    row = json.loads((wt / "tasks" / "virtual" / "ML_a_19000101e1_R.json").read_text())
    assert row["status"] == "ready" and row["priority"] == "5" and "skip_screen" not in row
    assert json.loads(row["params"]) == {"file": "tasks/params/ML_a_19000101e1_R.json"}
    # the queue stamps nothing over it (reread is already set), and a second run queues nothing
    os.environ["QUEUE_TASKS_DIR"] = str(wt / "qt")
    try:
        out = Q._task_params_out(row, "ML_a_19000101e1_R")
    finally:
        os.environ.pop("QUEUE_TASKS_DIR")
    assert json.load(open(out["params_file"]))["reread"] == "rescue"
    assert sr.reread_kind("ML_a_19000101e1_R", out["params_file"]) == "rescue"
    todo2, skipped2 = CR.plan(Q, ids)
    assert todo2 == [] and sorted(skipped2["pending"]) == ["ML_a_19000101e1", "ML_e_19000101e1"]


def test_rescue_reread_replaces_first_reading_in_panel():
    wt = Path(tempfile.mkdtemp(dir=_TMP))
    rd = wt / "results" / "market_local"
    rs = Path(tempfile.mkdtemp(dir=_TMP))
    (rs / "requeue_failed_screen.txt").write_text("# c\nML_sn1_19000108e1\n")
    W, O = ("Wheat", "75"), ("Oats", "30")
    # a: crop rescue (params stamp) with more rows -> replaces; b: check reading -> first stands;
    # c: rescue that came back empty -> does not erase the first reading's rows;
    # d: rescue of an empty first reading, made before the "reread" field (list fallback) -> replaces
    _wj(rd / "ML_sn1_19000101e1" / "issue.json", _issue([W]))
    _wj(rd / "ML_sn1_19000101e1_R" / "issue.json", _issue([W, O]))
    _wj(wt / "tasks" / "params" / "ML_sn1_19000101e1_R.json", {"reread": "rescue"})
    _wj(rd / "ML_sn1_19000102e1" / "issue.json", _issue([W]))
    _wj(rd / "ML_sn1_19000102e1_R" / "issue.json", _issue([W, O]))
    _wj(wt / "tasks" / "params" / "ML_sn1_19000102e1_R.json", {"reread": "check"})
    _wj(rd / "ML_sn1_19000103e1" / "issue.json", _issue([W]))
    _wj(rd / "ML_sn1_19000103e1_R" / "issue.json", _issue([]))
    _wj(wt / "tasks" / "params" / "ML_sn1_19000103e1_R.json", {"reread": "rescue"})
    _wj(rd / "ML_sn1_19000108e1" / "issue.json", _issue([]))
    _wj(rd / "ML_sn1_19000108e1_R" / "issue.json", _issue([O]))
    _wj(wt / "tasks" / "params" / "ML_sn1_19000108e1_R.json", {"task_id": "ML_sn1_19000108e1_R"})
    sup = C.superseding_rereads(rd, rescreen=rs)
    assert sup == {"ML_sn1_19000101e1_R": "ML_sn1_19000101e1", "ML_sn1_19000108e1_R": "ML_sn1_19000108e1"}, sup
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
    # exactly one reading per issue is "first": no issue counted twice
    assert first == {"ML_sn1_19000101e1": {"ML_sn1_19000101e1_R"}, "ML_sn1_19000102e1": {"ML_sn1_19000102e1"},
                     "ML_sn1_19000103e1": {"ML_sn1_19000103e1"}, "ML_sn1_19000108e1": {"ML_sn1_19000108e1_R"}}, first
    kinds = {(r["task_id"], r["reading"]) for r in rows}
    assert ("ML_sn1_19000101e1", "superseded") in kinds and ("ML_sn1_19000102e1_R", "check") in kinds
    n_first = sum(r["reading"] == "first" for r in rows)
    assert n_first == 2 + 1 + 1 + 1, n_first       # a_R: 2 rows, b: 1, c: 1, d_R: 1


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
