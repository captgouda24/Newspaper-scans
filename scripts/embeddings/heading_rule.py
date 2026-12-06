"""Market-heading page screen (notes/efficiency.md §18 test 2, §27 T9): a page is flagged if any ALTO block's first 300
characters contain a market heading. Page recall is measured against blocks labelled 'market'.

python3 -I scripts/embeddings/heading_rule.py BLOCKS_DIR LABELS.csv
"""
import csv, os, re, sys

d, lab = sys.argv[1:3]
L = {r["key"]: r["label"] for r in csv.DictReader(open(lab))}
B = list(csv.DictReader(open(os.path.join(d, "blocks.csv"))))
mk = {k.split("|")[0] for k, v in L.items() if v == "market"}
pages = {b["page_id"] for b in B}
H = re.compile(r"THE MARKETS|STOCK MARKETS?|Financial and Commercial|quotations? from|Stock Exchange|LOCAL MARKETS|MARKET REPORT|WHEAT\b.*\bCORN", re.I | re.S)
fl = {b["page_id"] for b in B if H.search(b["text"][:300])}
print(f"heading rule: pages flagged {len(fl)}/{len(pages)} ({len(fl)/max(1,len(pages)):.0%}), page recall {len(fl & mk)}/{len(mk)}; "
      f"missed pages: {sorted(mk - fl)}")
