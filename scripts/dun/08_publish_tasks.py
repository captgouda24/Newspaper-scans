#!/usr/bin/env python3
"""Append dun_refbook_pages tasks to queue-state:tasks/tasks.csv (owner action). Never rewrites or removes existing rows;
task_ids already present are skipped, so it is safe to rerun. Uses queue.py's own worktree and push logic.
Usage: python3 scripts/dun/08_publish_tasks.py [--dry-run]"""
import csv, importlib.util, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("nsqueue", R / "scripts/queue.py"); Q = importlib.util.module_from_spec(spec); spec.loader.exec_module(Q)
new = list(csv.DictReader(open(R / "data/dun/tasks_dun_refbook_pages.csv")))
Q.ensure_worktree()
f = Q.WT / "tasks" / "tasks.csv"; f.parent.mkdir(exist_ok=True)
old = Q.load_tasks(); have = {t["task_id"] for t in old}
add = [t for t in new if t["task_id"] not in have]
print(f"existing tasks {len(old)}; new dun tasks {len(add)} (skipping {len(new) - len(add)} already present)")
if "--dry-run" in sys.argv or not add: sys.exit(0)
fields = ["task_id", "type", "status", "priority", "est_minutes", "params"]
with open(f, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fields); w.writeheader(); w.writerows(old + add)
Q.write_status()
ok = Q.push_change(["tasks", "STATUS.md"], f"queue: add {len(add)} dun_refbook_pages tasks")
print("pushed" if ok else "PUSH FAILED (rerun)")
