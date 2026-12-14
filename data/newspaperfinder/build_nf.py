#!/usr/bin/env python3
"""raw/<state>.jsonl (from crawl_nf.py) -> nf_catalog_us.csv.gz, one row per catalog record.

Columns: query_state, title, town, st, data_provider, subscription (free/paid, from getDataProviders),
start_year, end_year, link, fetched (UTC date of the page). Only states crawled to the last page are written. Exact duplicate rows (same state/title/town/
provider/years/link) are dropped; pages overlap only if the site's sort order shifted during the crawl.
"""
import csv, glob, gzip, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else HERE
sub = {p["data_provider"]: p["subscription_type"] for p in json.load(open(os.path.join(HERE, "providers.json")))["results"]}
st = json.load(open(os.path.join(OUT, "crawl_state.json")))
rows, seen = [], set()
raw_states = {os.path.basename(f)[:-6].replace("_", " ") for f in glob.glob(os.path.join(OUT, "raw", "*.jsonl"))}
old = os.path.join(OUT, "nf_catalog_us.csv.gz")
if os.path.exists(old):  # keep earlier runs' rows for states whose raw pages are not on this machine
    with gzip.open(old, "rt", newline="") as f:
        rd = csv.reader(f); next(rd)
        for row in rd:
            if row[0] not in raw_states:
                seen.add(tuple(row[:9])); rows.append(row)
for fn in sorted(glob.glob(os.path.join(OUT, "raw", "*.jsonl"))):
    for line in open(fn):
        pg = json.loads(line)
        for r in pg["results"]:
            tn = r.get("modified_town_name") or ""
            town, _, ab = tn.rpartition(", ")
            if not _: town, ab = tn, ""
            row = [pg["state"], r.get("title"), town, ab, r.get("data_provider"), sub.get(r.get("data_provider"), ""),
                   r.get("start_year"), r.get("end_year"), r.get("link"), pg["fetched"][:10]]
            k = tuple(map(str, row[:9]))
            if k in seen: continue
            seen.add(k); rows.append(row)
done_states = {s for s, e in st.items() if e.get("done")}
rows = [r for r in rows if r[0] in done_states]  # only states crawled to the last page
rows.sort(key=lambda r: (r[0], str(r[1]).lower(), r[2], r[4], str(r[6])))
with gzip.open(os.path.join(OUT, "nf_catalog_us.csv.gz"), "wt", newline="") as f:
    w = csv.writer(f)
    w.writerow(["query_state", "title", "town", "st", "data_provider", "subscription", "start_year", "end_year", "link", "fetched"])
    w.writerows(rows)
done = {s: e for s, e in st.items() if e.get("done")}
print(f"{len(rows)} rows; states done {len(done)}: " + ", ".join(f"{s} {sum(1 for r in rows if r[0]==s)}/{e['total_results']}" for s, e in done.items()))
