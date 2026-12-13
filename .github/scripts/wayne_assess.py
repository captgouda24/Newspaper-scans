"""Summarise data/sources/wayne_files.csv: issues per title-year and likely local market columns.

likely market = a market heading (e.g. "WAYNE MARKETS") in the text layer, or >= 3 short lines naming a commodity
(wheat, corn, oats, hogs, cattle, butter, eggs, ...) with a price. Writes output/wayne_collect/summary_by_title_year.csv.
"""
import collections, csv, os
rows = list(csv.DictReader(open("data/sources/wayne_files.csv")))
inv = list(csv.DictReader(open("data/sources/wayne_inventory.tsv"), delimiter="\t"))
listed = collections.Counter((r["title"], r["year"]) for r in inv)
agg = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
for r in rows:
    k = (r["title"], (r["date"] or r["hf_path"].split("/")[2])[:4])
    a = agg[k]
    a[0] += 1; a[1] += int(r["size"]); a[2] += int(r["text_chars"] or 0) > 500
    head, lines = int(r["market_heading"] or 0), int(r["commodity_price_lines"] or 0)
    a[3] += head > 0; a[4] += lines >= 3; a[5] += head > 0 or lines >= 3
os.makedirs("output/wayne_collect", exist_ok=True)
with open("output/wayne_collect/summary_by_title_year.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["title", "year", "listed", "collected", "bytes", "with_text", "market_heading", "price_lines_ge3", "likely_market"])
    for k in sorted(set(listed) | set(agg)):
        a = agg.get(k, [0] * 6)
        w.writerow([k[0], k[1], listed.get(k, 0)] + a)
tot = [sum(a[i] for a in agg.values()) for i in range(6)]
print("listed", sum(listed.values()), "collected", tot[0], "GB %.2f" % (tot[1] / 1e9), "with text", tot[2],
      "heading", tot[3], "price>=3", tot[4], "likely market", tot[5])
by_title = collections.defaultdict(lambda: [0, 0, 0])
for (t, y), a in agg.items():
    b = by_title[t]; b[0] += a[0]; b[1] += a[5]; b[2] += a[1]
for t, b in sorted(by_title.items()):
    print("%-35s issues %5d likely-market %5d  %.2f GB" % (t, b[0], b[1], b[2] / 1e9))
