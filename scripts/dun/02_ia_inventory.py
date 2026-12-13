#!/usr/bin/env python3
"""Inventory Internet Archive scans of the Mercantile Agency / Dun Reference Book.
Writes data/dun/ia_refbook_items.csv."""
import csv, json, urllib.request, urllib.parse
from pathlib import Path
OUT = Path(__file__).resolve().parents[2] / "data/dun/ia_refbook_items.csv"
q = '(title:("mercantile agency reference book") OR title:("reference book" AND dun)) AND mediatype:texts'
fields = ["identifier", "title", "date", "year", "volume", "imagecount", "contributor", "collection", "sponsor", "description", "subject", "rights", "licenseurl", "possible-copyright-status"]
rows, page = [], 1
while True:
    url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
        [("q", q)] + [("fl[]", f) for f in fields] + [("rows", 500), ("page", page), ("output", "json")])
    d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-dun-survey/0.1"}), timeout=120))
    docs = d["response"]["docs"]
    for x in docs:
        rows.append({f: ("|".join(map(str, x[f])) if isinstance(x.get(f), list) else x.get(f, "")) for f in fields})
    if len(rows) >= d["response"]["numFound"] or not docs: break
    page += 1
for r in rows: r["description"] = str(r["description"])[:300].replace("\n", " ")
OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(sorted(rows, key=lambda r: str(r["date"])))
print(len(rows), "->", OUT)
