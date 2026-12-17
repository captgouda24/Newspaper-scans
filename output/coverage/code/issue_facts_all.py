"""Per-issue facts of every finished market_local issue (first readings and <id>_R re-reads), with main's queue.py.

  QUEUE_WORKTREE=<queue-state worktree, sparse is fine> python3 output/coverage/code/issue_facts_all.py MAIN_CHECKOUT OUT.csv.gz
queue.issue_facts("market_local", tids) gives (has a local report with rows passing the place check, has a distant
report, has any local report, local price rows). One row per task id; base_id strips the _R suffix.
"""
import sys, os, time, gzip, csv
import importlib.util
spec = importlib.util.spec_from_file_location("nsqueue", os.path.join(sys.argv[1], "scripts", "queue.py"))
q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
t0 = time.time()
res = q.WT / "results" / "market_local"
tids = sorted({p.name for p in res.iterdir()})
print(len(tids), "result folders", round(time.time() - t0), "s", flush=True)
done = {p.stem for p in (q.WT / "done").glob("ML_*.json")}
print(len(done), "done markers", round(time.time() - t0), "s", flush=True)
tids = sorted(set(tids) | done)
out = {}
B = 20000
for i in range(0, len(tids), B):
    out.update(q.issue_facts("market_local", tids[i:i + B]))
    print(i + B, round(time.time() - t0), "s", flush=True)
with gzip.open(sys.argv[2], "wt", newline="") as f:
    w = csv.writer(f)
    w.writerow(["task_id", "base_id", "rescue", "done_marker", "has_local_placed", "has_distant", "has_local_any",
                "n_local_rows"])
    for t in tids:
        a = out.get(t) or (False, False, False, 0)
        w.writerow([t, t[:-2] if t.endswith("_R") else t, int(t.endswith("_R")), int(t in done),
                    int(bool(a[0])), int(bool(a[1])), int(bool(a[2])), a[3]])
print("done", round(time.time() - t0), "s")
