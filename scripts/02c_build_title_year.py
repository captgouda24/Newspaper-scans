"""Aggregate the batch manifests (scripts/02b_fetch_batch_manifests.py) into title-year counts.

Outputs
  data/raw/ca_title_year_issues_1850_1922.csv  lccn, year, n_issues, n_pages  (1850-1922 only)
  output/coverage/national_year_state_1850_1922.csv  state, year, n_titles, n_titles_ge26, n_issues, n_pages
  docs/issue_target.json   core (1870-1922) and extended (1850-1922) totals for the dashboard
An issue is (lccn, date, edition); duplicates across batches are counted once (max pages).
"""
import glob, gzip, os, json, sys, datetime
import pandas as pd

CK = "data/raw/_ckpt/batch_manifests"
batches = [x.strip() for x in open("data/raw/ca_batches.txt") if x.strip()]
files = [f"{CK}/{b}.tsv.gz" for b in batches if os.path.exists(f"{CK}/{b}.tsv.gz")]
print(f"{len(files)} of {len(batches)} batch manifests present", file=sys.stderr)
parts = []
for f in files:
    d = pd.read_csv(f, sep="\t", header=None, names=["lccn", "reel", "issue", "n_pages"], dtype=str)
    if len(d): d["batch"] = os.path.basename(f)[:-7]; parts.append(d)
d = pd.concat(parts, ignore_index=True)
d["n_pages"] = d.n_pages.astype(int)
d = d.groupby(["lccn", "issue"], as_index=False).agg(n_pages=("n_pages", "max"))
d["year"] = d.issue.str[:4].astype(int)
print(f"{len(d)} unique issues, {d.n_pages.sum()} pages, all years", file=sys.stderr)
w = d[(d.year >= 1850) & (d.year <= 1922)]
ty = w.groupby(["lccn", "year"], as_index=False).agg(n_issues=("issue", "size"), n_pages=("n_pages", "sum"))
ty.to_csv("data/raw/ca_title_year_issues_1850_1922.csv", index=False)

t = pd.read_csv("data/raw/ca_titles.csv", dtype={"lccn": str}).drop_duplicates("lccn")[["lccn", "state"]]
ty = ty.merge(t, on="lccn", how="left"); ty["state"] = ty.state.fillna("(unknown)")
ns = ty.groupby(["state", "year"]).agg(n_titles=("lccn", "size"), n_titles_ge26=("n_issues", lambda s: int((s >= 26).sum())),
                                       n_issues=("n_issues", "sum"), n_pages=("n_pages", "sum")).reset_index()
os.makedirs("output/coverage", exist_ok=True)
ns.to_csv("output/coverage/national_year_state_1850_1922.csv", index=False)

def tot(a, b):
    x = ty[(ty.year >= a) & (ty.year <= b)]
    return int(x.n_issues.sum()), int(x.n_pages.sum())
ci, cp = tot(1870, 1922); ei, ep = tot(1850, 1922)
complete = len(files) == len(batches)
n_empty = len(files) - len(parts)
out = {"generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "core": {"from": 1870, "to": 1922, "issues": ci, "pages": cp},
           "extended": {"from": 1850, "to": 1922, "issues": ei, "pages": ep},
           "source": f"Chronicling America NDNP batch manifests (manifest-md5/sha1/sha256.txt) of all {len(files)} batches ({n_empty} with non-standard layout and no dated issues skipped, ~0.2% of pages), chroniclingamerica.loc.gov/data/batches/, retrieved {datetime.date.today()}",
           "method": "Count unique (lccn, date, edition) issues and their .jp2 pages per year; scripts/02b_fetch_batch_manifests.py + 02c_build_title_year.py"}
# docs/issue_target.json feeds the live dashboard: write it only when every batch is counted.
if complete:
    json.dump(out, open("docs/issue_target.json", "w"), indent=1)
else:
    out.update(batches_done=len(files), batches_total=len(batches))
    json.dump(out, open("docs/issue_target_partial.json", "w"), indent=1)
print(json.dumps({"core": [ci, cp], "extended": [ei, ep]}), file=sys.stderr)
