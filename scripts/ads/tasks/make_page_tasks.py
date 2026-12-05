"""Make ads_page tasks (two pages of one issue each) from the Newspaper Navigator issue index.
python3 scripts/ads/tasks/make_page_tasks.py REGION_TITLES.csv ISSUE_INDEX.csv [...] --worktree ~/.newspaper-queue [--per-year 4] [--replicate 0.05]

Sampling (first wave): for every title in the region list and every year in the index, the first issue on or after
1 January, 1 April, 1 July and 1 October (--per-year 4), so each paper gives a quarterly series. Every page of each
chosen issue is covered. Page count is estimated from the first to the last page with a detected ad, rounded up to
an even number; the fetcher looks up the true count on loc.gov and reports pages that don't exist.
A fraction of tasks (--replicate) is duplicated so two people do the same pages, for accuracy checks.
"""
import argparse, csv, json, random, math
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("region"); ap.add_argument("index", nargs="+")
ap.add_argument("--worktree", required=True); ap.add_argument("--per-year", type=int, default=4)
ap.add_argument("--replicate", type=float, default=0.05); ap.add_argument("--seed", type=int, default=20261205)
ap.add_argument("--pages-per-task", type=int, default=2)
a = ap.parse_args()
random.seed(a.seed)
titles = {r["lccn"]: r for r in csv.DictReader(open(a.region))}
rows = [r for f in a.index for r in csv.DictReader(open(f)) if r["lccn"] in titles]
by = {}
for r in rows:
    by.setdefault((r["lccn"], r["pub_date"][:4]), []).append(r)
starts = ["01-01", "04-01", "07-01", "10-01"][: a.per_year] if a.per_year <= 4 else [f"{m:02d}-01" for m in range(1, 13)]
chosen = []
for (l, y), rs in sorted(by.items()):
    rs.sort(key=lambda r: (r["pub_date"], int(r["edition"])))
    picked = set()
    for st in starts:
        for r in rs:
            if r["pub_date"] >= f"{y}-{st}" and r["pub_date"] not in picked:
                picked.add(r["pub_date"]); chosen.append(r); break
WT = Path(a.worktree).expanduser()
(WT / "tasks" / "params").mkdir(parents=True, exist_ok=True)
new = []
for r in chosen:
    t = titles[r["lccn"]]
    n = int(r["max_file"]) - int(r["min_file"]) + 1
    n = max(4, n + (n % 2))
    state = r["batch"].split("_")[0]
    dist = float(t.get("dist_mi") or 999)
    prio = 2 if dist <= 60 else (4 if t["state"] == "New York" else 3)
    pages_all = []
    for k in range(1, n + 1):
        f = int(r["min_file"]) + k - 1
        pid = f"{r['lccn']}_{r['pub_date'].replace('-', '')}_e{r['edition']}_s{k:02d}"
        pages_all.append({"page_id": pid, "lccn": r["lccn"], "paper": t["title"], "place": t.get("city"), "state": t["state"],
                          "pub_date": r["pub_date"], "edition": int(r["edition"]), "page_seq": k, "issue_n_pages": n,
                          "resolve": True,
                          "iiif_base": f"https://tile.loc.gov/image-services/iiif/service:ndnp:{state}:batch_{r['batch']}:data:"
                                       f"{r['lccn']}:{r['reel']}:{r['dateed']}:{f:04d}"})
    for i in range(0, n, a.pages_per_task):
        chunk = pages_all[i:i + a.pages_per_task]
        tid = f"AP_{r['lccn']}_{r['pub_date'].replace('-', '')}e{r['edition']}_p{chunk[0]['page_seq']:02d}"
        new.append((tid, prio, chunk, None))
reps = [x for x in new if random.random() < a.replicate]
new += [(tid + "_R", prio, chunk, tid) for tid, prio, chunk, _ in reps]
tasks_csv = WT / "tasks" / "tasks.csv"
old = list(csv.DictReader(open(tasks_csv)))
have = {t["task_id"] for t in old}
added = 0
with open(tasks_csv, "a", newline="") as fh:
    w = csv.writer(fh)
    for tid, prio, chunk, rep in new:
        if tid in have:
            continue
        P = {"task_id": tid, "type": "ads_page", "instructions_version": "v2", "replicate_of": rep, "pages": chunk}
        (WT / "tasks" / "params" / f"{tid}.json").write_text(json.dumps(P, indent=1))
        w.writerow([tid, "ads_page", "ready", prio, 45 * len(chunk), json.dumps({"file": f"tasks/params/{tid}.json"})])
        added += 1
print(f"{len(chosen)} issues, {sum(len(c) for _, _, c, r in new if not r)} pages, {added} tasks added ({len(reps)} replicates)")
