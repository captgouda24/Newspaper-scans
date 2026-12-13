#!/usr/bin/env python3
"""Which market_local issues found a LOCAL market report? Reads every results/market_local/*/issue.json on the
queue-state branch (git cat-file, no network) and writes one row per issue:
task_id, lccn, date, local (1 if a non-distant report with price rows), distant_only, n_rows.

  python3 scripts/dun_near/market_found.py OUT.csv [--ref origin/queue-state]
"""
import argparse, csv, json, re, subprocess

ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("--ref", default="origin/queue-state")
a = ap.parse_args()
ls = subprocess.run(["git", "ls-tree", "-r", "--name-only", a.ref, "results/market_local/"],
                    capture_output=True, text=True, check=True).stdout.split()
paths = [p for p in ls if p.endswith("/issue.json")]
p = subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
w = csv.writer(open(a.out, "w", newline="")); w.writerow(["task_id", "lccn", "date", "local", "distant_only", "n_rows"])
for path in paths:
    p.stdin.write(f"{a.ref}:{path}\n".encode()); p.stdin.flush()
    hdr = p.stdout.readline().split()
    if len(hdr) < 3 or hdr[1] != b"blob":
        continue
    body = p.stdout.read(int(hdr[2])); p.stdout.read(1)
    tid = path.split("/")[2]
    m = re.match(r"ML_(\w+?)_(\d{8})", tid)
    try:
        d = json.loads(body)
    except ValueError:
        continue
    reps = d.get("reports") or []
    loc = [r for r in reps if not r.get("distant") and r.get("rows")]
    w.writerow([tid, m.group(1) if m else "", f"{m.group(2)[:4]}-{m.group(2)[4:6]}-{m.group(2)[6:]}" if m else "",
                int(bool(loc)), int(bool(reps) and not loc), sum(len(r.get("rows") or []) for r in loc)])
p.stdin.close()
print(len(paths), "issues")
