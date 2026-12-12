"""Unprepared stubs are never handed to a reader (2026-12-12). `cancel_pending` gives back bare {"task_id"} items
(claimed, never prepared); a restart once put 44 of them in `ready` and every lane died on KeyError: 'regions'.
No network, no real queue.

  python3 scripts/tests/test_feeder_stubs.py
"""
import argparse, contextlib, datetime as dt, io, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_queue_speed import load_feeder, feeder_state, FakeQ   # noqa: E402

GOOD = {"task_id": "ML_a_18900101e1", "params_file": "/p", "workdir": "/w", "regions": 3}


def test_next_skips_stubs(tmp):
    F = load_feeder(tmp / "f1")
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).isoformat()
    d = feeder_state(F, "Ann", ready=[{"task_id": "STUB1"}, dict(GOOD)],
                     handed={"STUB2": {"task_id": "STUB2", "at": old}})
    with contextlib.redirect_stdout(io.StringIO()) as out:
        F.cmd_next(argparse.Namespace(who="Ann", wait=0, one=True, brief=True, tsv=True))
    o = out.getvalue()
    assert "START ML_a_18900101e1" in o and "STUB" not in o, o
    s = F.load(d)
    assert sorted(x["task_id"] for x in s["unreleased"]) == ["STUB1", "STUB2"], s
    assert list(s["handed"]) == ["ML_a_18900101e1"] and s["ready"] == []
    print("ok   next hands out the prepared issue; stubs go to unreleased (also a stale handed stub)")


def test_split():
    F = load_feeder(Path(tempfile.mkdtemp()) / "f2")
    r, s = F.split_readable([GOOD, {"task_id": "x"}, {"task_id": "y", "params_file": "/p"}])
    assert r == [GOOD] and [x["task_id"] for x in s] == ["x", "y"]
    print("ok   split_readable")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        test_split()
        test_next_skips_stubs(Path(td))
    print("all ok")
