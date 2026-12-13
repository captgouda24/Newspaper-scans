#!/usr/bin/env python3
"""Keep a long market_local run from filling the disk.

A reading run downloads page images and OCR into work/queue-tasks/<task id>/ for every issue it handles; nothing
removed them, so a 32-lane run filled a 30 GB cloud allowance in a few hours and the readers stalled (2026-12-08).
The feeder now calls housekeeping() every few minutes:

- the images and OCR of issues the queue has accepted (results/<type>/<id> exists in the queue clone) are deleted;
  their issue.tsv / out/ / params.json stay, so nothing submitted is lost and the issue can be re-checked;
- reader lane logs older than LANE_LOG_DAYS are deleted (work/lanes/claude-NN-*.log; the daily summary logs stay);
- free_gb() tells the feeder to stop claiming and pre-fetching while the disk is below MIN_FREE_GB.

Only regenerable caches under work/ are ever deleted (page images and OCR re-downloadable from the Library of
Congress, and old per-lane logs); never results, data, the repository's files or anything else of the user's.
Keep them all: --keep-cache on lanes.py / feeder.py / this script, or MARKET_KEEP_CACHE=1 (keep_cache()). Nothing is
then deleted; the disk fills quickly (a 32-lane run filled 30 GB in a few hours), and below MIN_FREE_GB the feeder stops
claiming until space is freed by hand.

Run by hand: python3 scripts/disk_guard.py [--dry-run] [--keep-cache]
"""
import argparse
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = Path(os.environ.get("QUEUE_TASKS_DIR", str(ROOT / "work" / "queue-tasks")))
LANES = ROOT / "work" / "lanes"
MIN_FREE_GB = float(os.environ.get("MARKET_MIN_FREE_GB", "4"))
LANE_LOG_DAYS = float(os.environ.get("MARKET_LANE_LOG_DAYS", "2"))
CACHE_EXT = {".jpg", ".jpeg", ".png", ".jp2", ".xml", ".tif", ".gif", ".webp"}


def keep_cache():
    """True when cache cleanup is turned off (--keep-cache sets MARKET_KEEP_CACHE=1 for the processes it starts)."""
    return (os.environ.get("MARKET_KEEP_CACHE") or "").strip().lower() not in ("", "0", "no", "false")


def keep_cache_warning():
    return (f"--keep-cache: no cached page images, OCR or lane logs will be deleted, so they pile up under "
            f"work/queue-tasks/ (a 32-lane run once filled 30 GB in a few hours); {free_gb():.0f} GB free now. Below {MIN_FREE_GB:g} GB free the feeder stops claiming. To free space later, run "
            f"`python3 scripts/disk_guard.py` (it deletes only the images/OCR of issues already submitted).")


def free_gb(path=ROOT):
    """Free space where `path` lives, in GB. Cloud sessions have a per-session allowance smaller than the volume, so
    this can read near 0 while `df` shows a big disk; statvfs reports what writes will actually get."""
    try:
        return shutil.disk_usage(path).free / 1e9
    except OSError:
        return float("inf")


def queue_results_dir():
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("queue_mod_dg", ROOT / "scripts/queue.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m.WT / "results"        # a QPath: in a sparse queue folder, results are read from git
    except Exception:
        return Path.home() / ".newspaper-queue" / "results"


def _submitted(tid, results):
    # the exact task id: a second reading (<id>_R) has its own work dir and its own results folder, and its first
    # reading is always submitted already, so matching the base id deleted a re-read's zooms while a lane was reading
    # it (2026-12-10: FileNotFoundError on zoom8.jpg in a lane's retry, the lane died and its issue sat handed out)
    for sub in ("market_local", "market_tables"):
        if (results / sub / tid).exists():
            return True
    return False


def prune_task_caches(results=None, dry=False):
    """Delete cached images/OCR of issues the queue already holds results for. Returns (dirs, bytes) freed."""
    if keep_cache():
        return 0, 0
    results = results or queue_results_dir()
    n = freed = 0
    if not TASKS.exists() or not results.exists():
        return 0, 0
    for d in TASKS.iterdir():
        if not d.is_dir() or not _submitted(d.name, results):
            continue
        hit = False
        for f in d.rglob("*"):
            if f.is_file() and f.suffix.lower() in CACHE_EXT:
                try:
                    sz = f.stat().st_size
                    if not dry:
                        f.unlink()
                    freed += sz
                    hit = True
                except OSError:
                    pass
        n += hit
    return n, freed


def prune_lane_logs(days=LANE_LOG_DAYS, dry=False):
    """Delete per-lane reader logs older than `days` (the daily summary YYYY-MM-DD.log and feeder.log stay)."""
    if keep_cache() or not LANES.exists():
        return 0, 0
    cut = time.time() - days * 86400
    n = freed = 0
    for f in LANES.glob("*-[0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9].log"):
        try:
            st = f.stat()
            if st.st_mtime < cut:
                if not dry:
                    f.unlink()
                n += 1
                freed += st.st_size
        except OSError:
            pass
    return n, freed


def housekeeping(dry=False):
    """Prune what is safe to prune. Returns a one-line summary (empty when nothing was freed). With keep_cache()
    nothing is deleted."""
    if keep_cache():
        return ""
    a, fa = prune_task_caches(dry=dry)
    b, fb = prune_lane_logs(dry=dry)
    if not (fa or fb):
        return ""
    return (f"disk: {'would free' if dry else 'freed'} {(fa + fb) / 1e9:.1f} GB ({a} submitted issues' images/OCR, {b} old lane logs); "
            f"{free_gb():.1f} GB free")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep-cache", action="store_true", help="delete nothing (same as MARKET_KEEP_CACHE=1)")
    a = ap.parse_args()
    if a.keep_cache:
        os.environ["MARKET_KEEP_CACHE"] = "1"
    if keep_cache():
        print(f"{free_gb():.1f} GB free; cache cleanup is off (--keep-cache / MARKET_KEEP_CACHE): nothing deleted")
        return
    print(f"{free_gb():.1f} GB free before")
    print(housekeeping(dry=a.dry_run) or "nothing to prune")


if __name__ == "__main__":
    main()
