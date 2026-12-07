#!/usr/bin/env python3
"""Build a throwaway copy of the queue for testing the desk: no real queue, no loc.gov.

  python3 desk/tests/setup_fixture_queue.py TMPDIR [--source ~/.newspaper-queue] [--ids ID ID ...]

Makes, under TMPDIR:
  queue.git/      a bare clone of the local queue-state checkout (the real remote is never contacted or pushed)
  fixtures/<id>/  regions.json, zooms.json (relative paths) and the pre-fetched zoom images of a few issues already
                  under work/queue-tasks/ (from earlier real runs), used by the desk's fixture mode instead of
                  pre-locating and fetching from loc.gov
  reference/<id>.json  the issue.json an earlier Claude reader wrote for that issue, if the queue has one (for
                  comparing the test agent's reading)
In queue.git the fixture issues are re-opened (their done/claims/results removed) and put at the front of the queue
(priority -9), so the desk's first batch claim gets exactly them. Prints the env vars to point the desk at the copy.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_IDS = ["ML_sn85029677_18851226e1", "ML_sn84022835_18840517e1", "ML_sn82016419_18810527e1",
               "ML_sn85038088_18820622e1", "ML_2010270509_18851231e1", "ML_sn85032575_18850529e1"]


def sh(*a, cwd=None):
    r = subprocess.run(a, cwd=cwd, text=True, capture_output=True)
    if r.returncode:
        sys.exit(f"$ {' '.join(a)}\n{r.stdout}{r.stderr}")
    return r.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tmp")
    ap.add_argument("--source", default=str(Path.home() / ".newspaper-queue"))
    ap.add_argument("--ids", nargs="+", default=DEFAULT_IDS)
    a = ap.parse_args()
    tmp = Path(a.tmp).resolve()
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    bare = tmp / "queue.git"
    # local clone: reads the source checkout only (hard links), never its remote
    sh("git", "clone", "--quiet", "--bare", "--branch", "queue-state", "--single-branch", a.source, str(bare))
    sh("git", "remote", "remove", "origin", cwd=bare)
    wt = tmp / "setup-wt"
    sh("git", "clone", "--quiet", "--branch", "queue-state", f"file://{bare}", str(wt))
    sh("git", "config", "user.name", "desk-test", cwd=wt)
    sh("git", "config", "user.email", "desk-test@example.invalid", cwd=wt)
    fx, ref = tmp / "fixtures", tmp / "reference"
    fx.mkdir(); ref.mkdir()
    used = []
    for tid in a.ids:
        src = ROOT / "work" / "queue-tasks" / tid
        if not ((src / "zooms.json").exists() and (src / "regions.json").exists() and (src / "params.json").exists()):
            print(f"skip {tid}: no pre-fetched fixture under work/queue-tasks", file=sys.stderr)
            continue
        d = fx / tid
        d.mkdir()
        shutil.copy(src / "regions.json", d)
        zs = []
        for z in json.load(open(src / "zooms.json")):
            parts = Path(z["path"]).parts          # zooms.json holds absolute paths of the machine that made it
            rel = Path(*parts[len(parts) - 1 - parts[::-1].index(tid) + 1:])
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src / rel, d / rel)
            zs.append({**z, "path": str(rel)})
        json.dump(zs, open(d / "zooms.json", "w"), indent=1)
        r = wt / "results" / "market_local" / tid / "issue.json"
        if r.exists():
            shutil.copy(r, ref / f"{tid}.json")
        # re-open the issue in the copy, at the front of the queue
        for p in (wt / "done" / f"{tid}.json", wt / "claims" / f"{tid}.json", wt / "checks" / tid):
            if p.exists():
                p.unlink()
        shutil.rmtree(wt / "results" / "market_local" / tid, ignore_errors=True)
        (wt / "tasks" / "params").mkdir(parents=True, exist_ok=True)
        (wt / "tasks" / "virtual").mkdir(parents=True, exist_ok=True)
        shutil.copy(src / "params.json", wt / "tasks" / "params" / f"{tid}.json")
        row = {"task_id": tid, "type": "market_local", "status": "ready", "priority": "-9", "est_minutes": "4",
               "params": json.dumps({"file": f"tasks/params/{tid}.json"}), "source": "markets_local"}
        (wt / "tasks" / "virtual" / f"{tid}.json").write_text(json.dumps(row, indent=1))
        used.append(tid)
    # no owner notice in the copy (it would be printed on every claim)
    (wt / "notice_for_claude.md").unlink(missing_ok=True)
    sh("git", "add", "-A", cwd=wt)
    sh("git", "commit", "--quiet", "-m", f"desk test: re-open {len(used)} fixture issues", cwd=wt)
    sh("git", "push", "--quiet", "origin", "HEAD:queue-state", cwd=wt)
    shutil.rmtree(wt)
    env = {"QUEUE_REPO_URL": f"file://{bare}", "QUEUE_WORKTREE": str(tmp / "worktree"),
           "QUEUE_TASKS_DIR": str(tmp / "queue-tasks"), "MARKET_FEED_DIR": str(tmp / "market-feed"),
           "DESK_DATA": str(tmp / "desk-data"), "DESK_FIXTURES": str(fx)}
    json.dump({"env": env, "fixtures": used}, open(tmp / "env.json", "w"), indent=1)
    for k, v in env.items():
        print(f"export {k}={v}")
    print(f"# fixtures: {' '.join(used)}", file=sys.stderr)


if __name__ == "__main__":
    main()
