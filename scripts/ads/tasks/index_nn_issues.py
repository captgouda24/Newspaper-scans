"""Index Newspaper Navigator candidate files by issue, for a set of titles.
python3 -I scripts/ads/tasks/index_nn_issues.py LCCNS.txt OUT.csv NN_FILE.jsonl.gz [...]

Writes one row per issue: lccn, pub_date, edition, batch, reel, dateed, min_file, max_file, n_files_with_ads, n_ads.
min_file/max_file are the reel image numbers of the first and last page with a detected ad; pages of an issue are
consecutive image files, so they bound the issue's pages.
"""
import csv, gzip, json, sys

lccns = {l.strip() for l in open(sys.argv[1]) if l.strip()}
out = sys.argv[2]
iss = {}
for fn in sys.argv[3:]:
    with gzip.open(fn, "rt") as fh:
        for line in fh:
            if '"lccn": "' not in line:
                continue
            i = line.index('"lccn": "') + 9
            if line[i:line.index('"', i)] not in lccns:
                continue
            d = json.loads(line)
            parts = d["filepath"].split("/")          # batch/data/lccn/reel/dateed/file/box.jpg
            batch, reel, dateed, f = parts[0], parts[3], parts[4], int(parts[5])
            k = (d["lccn"], d["pub_date"], d.get("edition_seq_num") or 1)
            r = iss.setdefault(k, {"batch": batch, "reel": reel, "dateed": dateed, "min": f, "max": f, "files": set(), "ads": 0})
            r["min"], r["max"] = min(r["min"], f), max(r["max"], f)
            r["files"].add(f); r["ads"] += 1
with open(out, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["lccn", "pub_date", "edition", "batch", "reel", "dateed", "min_file", "max_file", "n_files_with_ads", "n_ads"])
    for (l, dte, ed), r in sorted(iss.items()):
        w.writerow([l, dte, ed, r["batch"], r["reel"], r["dateed"], r["min"], r["max"], len(r["files"]), r["ads"]])
print(f"{len(iss)} issues -> {out}")
