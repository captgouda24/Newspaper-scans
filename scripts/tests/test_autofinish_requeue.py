"""Tests of the auto-finish requeue (scripts/markets/autofinish_requeue.py; output/cost_tests/ocr_screen_v2.md Part 2):
the population is the base market_local issues whose regions.json has no region and no page without OCR at the
snapshot (as ocr_lib.issues), and only those still finished with no second reading done, claimed or queued and not in
checks/ are listed; the list feeds crop_requeue.plan / make_rescue (rescue re-reads, tested in test_crop_requeue.py).
No network; a throwaway git repo; a few seconds.

  python3 scripts/tests/test_autofinish_requeue.py      # or: python3 -m pytest scripts/tests/test_autofinish_requeue.py
"""
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
_TMP = tempfile.mkdtemp(prefix="afreq-")
os.environ["QUEUE_WORKTREE"] = os.path.join(_TMP, "queue")     # never the real queue
import autofinish_requeue as AR  # noqa: E402
import crop_requeue as CR  # noqa: E402


def _wj(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d))


def test_auto_finished_population():
    regs = {"ML_a_1e1": {"regions": [], "pages_without_ocr": []},
            "ML_b_1e1": {"regions": [{"page_seq": 1}], "pages_without_ocr": []},
            "ML_c_1e1": {"regions": [], "pages_without_ocr": [2]},
            "ML_d_1e1": None}                                   # no regions.json: empty, as ocr_lib.issues
    dirs = ["ML_a_1e1", "ML_a_1e1_R", "ML_b_1e1", "ML_c_1e1", "ML_d_1e1"]
    assert AR.auto_finished(dirs, regs) == ["ML_a_1e1", "ML_d_1e1"]


def test_classify_against_live_queue():
    ids = ["A", "B", "C", "D", "E", "F"]
    keep, skip = AR.classify(ids, done={"A", "B", "C", "D", "E", "B_R"}, claims={"C_R"}, tasks={"D_R"}, checks={"E"})
    assert keep == ["A"]
    assert skip == [("B", "second_done"), ("C", "second_claimed"), ("D", "second_queued"), ("E", "check"),
                    ("F", "not_done")]


def _git(repo, *a):
    subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True,
                   env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                            GIT_COMMITTER_EMAIL="t@t"))


def test_list_end_to_end_and_reads_back():
    repo = Path(tempfile.mkdtemp(dir=_TMP))
    _git(repo, "init", "-q", "-b", "snap")
    res = repo / "results" / "market_local"
    _wj(res / "ML_a_1e1" / "regions.json", {"regions": [], "pages_without_ocr": []})
    _wj(res / "ML_b_1e1" / "regions.json", {"regions": [{"page_seq": 1}], "pages_without_ocr": []})
    _wj(res / "ML_c_1e1" / "issue.json", {})                    # no regions.json
    _wj(res / "ML_e_1e1" / "regions.json", {"regions": [], "pages_without_ocr": []})
    for t in ("ML_a_1e1", "ML_b_1e1", "ML_c_1e1", "ML_e_1e1"):
        _wj(repo / "done" / f"{t}.json", {"task_id": t})
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "snap")
    _wj(repo / "done" / "ML_e_1e1_R.json", {"task_id": "ML_e_1e1_R"})      # re-read since the snapshot
    _git(repo, "checkout", "-qb", "live")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "live")
    old = (CR.ROOT, AR.ROOT)
    CR.ROOT = AR.ROOT = repo
    out = repo / "list.txt"
    try:
        AR.cmd_list(argparse.Namespace(snapshot="snap", ref="live", out=str(out)))
    finally:
        CR.ROOT, AR.ROOT = old
    assert [t for t, _ in CR.read_list(out)] == ["ML_a_1e1", "ML_c_1e1"]
    assert "# skip ML_e_1e1\tsecond_done" in out.read_text()


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL", name, repr(e))
    sys.exit(1 if fails else 0)
