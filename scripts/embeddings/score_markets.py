"""Score market-report screens against labels.

python3 -I scripts/embeddings/score_markets.py BLOCKS_DIR LABELS.csv
BLOCKS_DIR holds blocks.csv and candidates.csv from market_blocks.py; LABELS.csv has key (page_id|block id), label.
Block level: precision/recall of each screen among labelled blocks; the random sample of unscreened blocks estimates
how many market blocks the loose screen misses. Page level: share of pages a worker would open, and share of pages
with a market report that are among them.
"""
import csv, os, sys, collections

d, lab = sys.argv[1:3]
L = {r["key"]: r["label"] for r in csv.DictReader(open(lab))}
cand = list(csv.DictReader(open(os.path.join(d, "candidates.csv"))))
allb = list(csv.DictReader(open(os.path.join(d, "blocks.csv"))))
for c in cand:
    c["label"] = L.get(f"{c['page_id']}|{c['id']}", "")
scr = [c for c in cand if c["pool"] == "screen"]
rnd = [c for c in cand if c["pool"] == "random_rest"]
n_rest = sum(1 for b in allb if not (int(b["n_commod"]) >= 2 or float(b["emb_sim"]) >= 0.45) and int(b["n_words"]) >= 8)
pos_scr = sum(c["label"] == "market" for c in scr)
pos_rnd = sum(c["label"] == "market" for c in rnd)
est_missed = pos_rnd / max(1, len(rnd)) * n_rest
print(f"labels: screened {collections.Counter(c['label'] for c in scr)}, random rest {collections.Counter(c['label'] for c in rnd)}")
print(f"market blocks found by the loose screen: {pos_scr}; estimated in unscreened blocks: {est_missed:.1f} "
      f"(from {pos_rnd}/{len(rnd)} of a random sample of {n_rest})")
rules = {
    "keyword: >=3 commodity words": lambda c: int(c["n_commod"]) >= 3,
    "keyword: >=2 commodity words and digits >= 10%": lambda c: int(c["n_commod"]) >= 2 and float(c["digit_share"]) >= 0.10,
    "embedding sim >= 0.50": lambda c: float(c["emb_sim"]) >= 0.50,
    "embedding sim >= 0.55": lambda c: float(c["emb_sim"]) >= 0.55,
    "kw>=2 & digits>=10% OR emb>=0.55": lambda c: (int(c["n_commod"]) >= 2 and float(c["digit_share"]) >= 0.10) or float(c["emb_sim"]) >= 0.55,
    "loose screen (all candidates)": lambda c: True,
}
pages_all = {b["page_id"] for b in allb}
mkt_pages = {c["page_id"] for c in scr if c["label"] == "market"}
print(f"pages: {len(pages_all)}; pages with a labelled market block: {len(mkt_pages)}")
for name, f in rules.items():
    sel = [c for c in scr if f(c)]
    tp = sum(c["label"] == "market" for c in sel)
    pg = {c["page_id"] for c in sel}
    print(f"{name}: blocks flagged {len(sel)}, precision {tp/max(1,len(sel)):.0%}, recall {tp/max(1,pos_scr):.0%} of screened market blocks | "
          f"pages flagged {len(pg)}/{len(pages_all)} ({len(pg)/len(pages_all):.0%}), page recall {len(mkt_pages & pg)}/{len(mkt_pages)}")
