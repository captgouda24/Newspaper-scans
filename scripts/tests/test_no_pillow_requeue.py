"""Tests of the no-Pillow requeue (scripts/markets/no_pillow_requeue.py): issues closed empty on the OCR alone while
the Haiku screen failed for lack of Pillow go out as RESCUE re-reads (<id>_R, "reread": "rescue"), skipping ids whose
<id>_R is a task, claimed or done, ids in checks/, and issues re-done since the list was made. No network.

  python3 scripts/tests/test_no_pillow_requeue.py      # or: python3 -m pytest scripts/tests/test_no_pillow_requeue.py
"""
import importlib.util, json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="nopillow-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
import no_pillow_requeue as NP  # noqa: E402
import crop_requeue as CR  # noqa: E402
import commodities as C  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _wj(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d))


EMPTY = "0 regions after the Haiku screen: nothing to read (feeder); OCR ONLY on 4 pages: Haiku screen failed (No module named 'PIL')"


def test_read_list():
    f = Path(tempfile.mkdtemp(dir=_TMP)) / "l.txt"
    f.write_text("# head\n# columns\nML_a_19000101e1\tAddison LeClair\t2026-12-09T20:36\tNebraska\n\n")
    assert NP.read_list(f) == [("ML_a_19000101e1", "Addison LeClair", "2026-12-09T20:36")]


def test_plan_skips_and_queues_rescues():
    Q = _load("queue_np_q", "scripts/queue.py")
    wt = Path(tempfile.mkdtemp(dir=_TMP))
    Q.WT = wt
    ids = [f"ML_{c}_19000101e1" for c in "abcdefgh"]
    for b in ids:
        _wj(wt / "tasks" / "params" / f"{b}.json", {"task_id": b, "type": "market_local", "pages": [{"page_seq": 1}],
                                                    "replicate_of": None})
        _wj(wt / "tasks" / "virtual" / f"{b}.json", {"task_id": b, "type": "market_local", "status": "ready",
                                                     "priority": "5", "source": "s",
                                                     "params": json.dumps({"file": f"tasks/params/{b}.json"})})
        if b != "ML_f_19000101e1":
            _wj(wt / "done" / f"{b}.json", {"task_id": b, "who": "Lea", "done_at": "2026-12-09T20:36:11+00:00",
                                            "notes": EMPTY})
    _wj(wt / "claims" / "ML_b_19000101e1_R.json", {"who": "X"})
    _wj(wt / "done" / "ML_c_19000101e1_R.json", {"task_id": "ML_c_19000101e1_R"})
    (wt / "checks").mkdir()
    (wt / "checks" / "ML_d_19000101e1").write_text("GPT\n")
    _wj(wt / "done" / "ML_g_19000101e1.json", {"task_id": "ML_g_19000101e1", "who": "Someone",
                                               "done_at": "2026-12-10T09:00:00+00:00", "notes": "read"})
    _wj(wt / "done" / "ML_h_19000101e1.json", {"task_id": "ML_h_19000101e1", "who": "Lea",
                                               "done_at": "2026-12-09T20:36:11+00:00", "notes": "2 reports"})
    items = [(b, "Lea", "2026-12-09T20:36") for b in ids] + [("ML_a_19000101e1", "Lea", "2026-12-09T20:36"),
                                                           ("ML_x_19000101e1_R", "Lea", "")]
    todo, skipped = NP.plan(Q, items)
    assert [b for b, _ in todo] == ["ML_a_19000101e1", "ML_e_19000101e1"], todo
    assert skipped == {"claimed": ["ML_b_19000101e1"], "done": ["ML_c_19000101e1"], "check": ["ML_d_19000101e1"],
                       "not_done": ["ML_f_19000101e1"], "redone": ["ML_g_19000101e1", "ML_h_19000101e1"],
                       "third": ["ML_x_19000101e1_R"]}, skipped
    for b, t0 in todo:
        CR.make_rescue(Q, b, t0)
    P = json.loads((wt / "tasks" / "params" / "ML_a_19000101e1_R.json").read_text())
    assert P["reread"] == "rescue" and P["replicate_of"] == "ML_a_19000101e1"
    todo2, skipped2 = NP.plan(Q, items)
    assert todo2 == [] and sorted(skipped2["pending"]) == ["ML_a_19000101e1", "ML_e_19000101e1"]
    # in the panel the rescue re-read (params "reread": "rescue", not on any list) replaces the empty first reading
    rd = wt / "results" / "market_local"
    _wj(rd / "ML_a_19000101e1" / "issue.json", {"reports": []})
    _wj(rd / "ML_a_19000101e1_R" / "issue.json", {"reports": [{"distant": False, "rows": [{"commodity_text": "wheat"}]}]})
    assert C.superseding_rereads(rd, rescreen=Path(tempfile.mkdtemp(dir=_TMP))) == {"ML_a_19000101e1_R": "ML_a_19000101e1"}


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
