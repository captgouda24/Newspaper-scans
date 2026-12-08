#!/usr/bin/env python3
"""Inventory the LoC Dun & Bradstreet Reference Book collection (all items) via the loc.gov JSON API.
Writes data/dun/loc_refbook_items.csv: one row per digitized item (volume/part)."""
import csv, json, time, urllib.request, sys
from pathlib import Path
OUT = Path(__file__).resolve().parents[2] / "data/dun/loc_refbook_items.csv"
BASE = "https://www.loc.gov/collections/dun-and-bradstreet-reference-book/?fo=json&c=100&sp={}"
def get(url):
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-dun-survey/0.1"}), timeout=60) as r: return json.load(r)
        except Exception as e:
            print("retry", url, e, file=sys.stderr); time.sleep(5 * (i + 1))
    raise SystemExit("failed " + url)
rows, sp = [], 1
while True:
    d = get(BASE.format(sp))
    for r in d["results"]:
        if "item" not in r.get("original_format", []) and not r.get("id", "").startswith("http://www.loc.gov/item"):
            pass
        rows.append({"id": r.get("id"), "title": r.get("title"), "date": r.get("date"),
                     "pages": r.get("resources", [{}])[0].get("files") if r.get("resources") else None,
                     "image_url": (r.get("image_url") or [""])[-1], "medium": "|".join(r.get("medium") or []),
                     "description": " ".join(r.get("description") or [])[:300]})
    if not d["pagination"].get("next"): break
    sp += 1; time.sleep(1)
OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(len(rows), "items ->", OUT)
