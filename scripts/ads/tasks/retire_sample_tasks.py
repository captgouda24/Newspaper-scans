"""Remove the unclaimed quarterly-sample ads_page tasks: the all-issues source makes the same task ids, in priority order."""
import csv, os, sys
wt = sys.argv[1]
claimed = {f[:-5] for d in ("claims", "done") for f in os.listdir(f"{wt}/{d}")}
rows = list(csv.DictReader(open(f"{wt}/tasks/tasks.csv", newline="")))
keep, gone = [], 0
for r in rows:
    if r["type"] == "ads_page" and r["task_id"] not in claimed:
        p = f"{wt}/tasks/params/{r['task_id']}.json"
        if os.path.exists(p): os.remove(p)
        gone += 1
    else:
        keep.append(r)
with open(f"{wt}/tasks/tasks.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(keep)
print("removed", gone, "kept", len(keep))
