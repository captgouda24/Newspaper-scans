#!/usr/bin/env python3
"""Pre-locate a whole claimed batch of market_local issues, and finish the ones with nothing to read.

Usage (from the repository root):
  python3 scripts/queue.py claim --who "<name>" --type market_local --batch 20 > /tmp/claim.json
  python3 -I scripts/markets/prelocate_batch.py /tmp/claim.json --who "<name>" [--notes "<budget, usage meter>"]

For each task, in order (fetches stay one at a time, about one request a second to the Library of Congress):
  1. runs prelocate.py;
  2. if it found nothing to read: copies regions.json into out/, validates, and runs `queue.py done` with 0 items;
  3. otherwise prints a line READ <task_id> <params_file> <workdir> <n regions>.
At the end it prints a summary and writes <claim file>.to_read.json: the tasks that need one worker each.
Start one scan-worker per task in that list, all at once.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def find(d, k):
    if isinstance(d, dict):
        if k in d:
            return d[k]
        for v in d.values():
            r = find(v, k)
            if r is not None:
                return r
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("claim_json")
    ap.add_argument("--who", required=True)
    ap.add_argument("--notes", default="")
    a = ap.parse_args()
    txt = open(a.claim_json).read()
    data = json.loads(txt[txt.index("{"):])
    tasks = data.get("tasks") or [data]
    to_read, finished, failed = [], [], []
    for t in tasks:
        tid = t.get("claimed") or t.get("task_id") or find(t, "task_id")
        P, W = find(t, "params_file"), find(t, "workdir")
        if not (tid and P and W) or not tid.startswith("ML_"):
            print(f"SKIP {tid}: not a market_local task with params_file/workdir", flush=True)
            continue
        r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/prelocate.py"), P, W],
                           capture_output=True, text=True)
        line = (r.stdout.strip().splitlines() or [""])[-1]
        if r.returncode != 0:
            print(f"FAILED {tid}: prelocate error\n{r.stdout}{r.stderr}", flush=True)
            failed.append(tid)
            continue
        reg = json.load(open(os.path.join(W, "regions.json")))
        if reg["regions"] or reg.get("pages_without_ocr"):
            to_read.append({"task_id": tid, "params_file": P, "workdir": W, "regions": len(reg["regions"]),
                            "pages_without_ocr": reg.get("pages_without_ocr") or []})
            print(f"READ {tid} {P} {W} {len(reg['regions'])} regions", flush=True)
            continue
        out = os.path.join(W, "out")
        shutil.copy(os.path.join(W, "regions.json"), out)
        v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), P, out],
                           capture_output=True, text=True)
        if v.returncode != 0:
            print(f"FAILED {tid}: validate\n{v.stdout}{v.stderr}", flush=True)
            failed.append(tid)
            continue
        notes = "0 regions: nothing to read (prelocate_batch)" + (f"; {a.notes}" if a.notes else "")
        d = subprocess.run([sys.executable, str(ROOT / "scripts/queue.py"), "done", "--who", a.who, "--id", tid,
                            "--results", out, "--items", "0", "--tokens", "0", "--notes", notes],
                           capture_output=True, text=True, cwd=ROOT)
        if d.returncode != 0:
            print(f"FAILED {tid}: done\n{d.stdout[-800:]}{d.stderr[-800:]}", flush=True)
            failed.append(tid)
            continue
        finished.append(tid)
        print(f"DONE {tid}: nothing to read", flush=True)
    dest = a.claim_json + ".to_read.json"
    json.dump(to_read, open(dest, "w"), indent=1)
    print(f"\nSUMMARY: {len(finished)} finished with nothing to read; {len(to_read)} need a worker (list in {dest}); "
          f"{len(failed)} failed{': ' + ' '.join(failed) if failed else ''}")
    if to_read:
        print("Next: start one scan-worker per task in that list, ALL IN ONE TURN (parallel Agent calls).")


if __name__ == "__main__":
    main()
