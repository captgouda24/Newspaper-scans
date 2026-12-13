"""Unit tests of scripts/disk_guard.py: only issues the queue holds results for lose their images/OCR, their own
results stay; old per-lane logs go, the daily log stays. No network, under a second.

  python3 scripts/tests/test_disk_guard.py      # or: python3 -m pytest scripts/tests/test_disk_guard.py
"""
import importlib.util, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("disk_guard", ROOT / "scripts" / "disk_guard.py")
DG = importlib.util.module_from_spec(spec); spec.loader.exec_module(DG)


def test_prune():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        DG.TASKS, DG.LANES = t / "tasks", t / "lanes"
        res = t / "results"
        (res / "market_local" / "ML_a").mkdir(parents=True)
        for tid in ("ML_a", "ML_b"):
            (DG.TASKS / tid / "alto").mkdir(parents=True)
            (DG.TASKS / tid / "p1.jpg").write_bytes(b"x" * 1000)
            (DG.TASKS / tid / "alto" / "s1.xml").write_text("<a/>")
            (DG.TASKS / tid / "issue.tsv").write_text("P\t1\n")
        (DG.TASKS / "ML_a_R").mkdir(parents=True)                # a second reading of ML_a, not submitted yet
        (DG.TASKS / "ML_a_R" / "zoom1.jpg").write_bytes(b"x" * 1000)
        n, freed = DG.prune_task_caches(results=res)
        assert n == 1 and freed > 1000
        assert (DG.TASKS / "ML_a_R" / "zoom1.jpg").exists()        # its first reading's results don't count for it
        assert not (DG.TASKS / "ML_a" / "p1.jpg").exists() and not (DG.TASKS / "ML_a" / "alto" / "s1.xml").exists()
        assert (DG.TASKS / "ML_a" / "issue.tsv").exists()          # its results stay
        assert (DG.TASKS / "ML_b" / "p1.jpg").exists()             # not submitted yet: untouched
        DG.LANES.mkdir()
        old, new, day = DG.LANES / "claude-01-010101.log", DG.LANES / "claude-02-020202.log", DG.LANES / "2026-01-01.log"
        for f in (old, new, day):
            f.write_text("x")
        past = time.time() - 5 * 86400
        os.utime(old, (past, past)); os.utime(day, (past, past))
        assert DG.prune_lane_logs(days=2)[0] == 1
        assert not old.exists() and new.exists() and day.exists()



def test_dry_run_wording():
    """--dry-run deletes nothing, so the summary says "would free", not "freed" """
    old = (DG.keep_cache, DG.prune_task_caches, DG.prune_lane_logs)
    try:
        DG.keep_cache = lambda: False
        DG.prune_task_caches = lambda dry=False: (2, 3e9)
        DG.prune_lane_logs = lambda dry=False: (1, 1e9)
        assert DG.housekeeping(dry=True).startswith("disk: would free 4.0 GB"), DG.housekeeping(dry=True)
        assert DG.housekeeping(dry=False).startswith("disk: freed 4.0 GB")
    finally:
        DG.keep_cache, DG.prune_task_caches, DG.prune_lane_logs = old

if __name__ == "__main__":
    test_prune()
    test_dry_run_wording()
    print("ok")
