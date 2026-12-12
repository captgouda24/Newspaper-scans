#!/usr/bin/env python3
"""Share of the collaborators' priced items whose price numbers and item words appear anywhere in a page's OCR text
(the lenient bag-of-tokens test of scripts/ads/recall/07_portal_ocr_vs_loc.py, same token rules).
Usage: ads_ocr_recall.py <queue-state results/ads_page dir> <glmocr output dir>"""
import collections, glob, json, os, re, sys
Q, G = sys.argv[1], sys.argv[2]
def nums(s):
    out = []
    for m in re.finditer(r"\d+(?:[.,]\d{1,2})?", s):
        x = m.group().replace(",", "."); out.append(re.sub(r"^0+(?=\d)", "", x))
    return out
def words(s): return re.findall(r"[a-z]{3,}", s.lower())
tot = collections.Counter(); n = 0
for d in sorted(glob.glob(G + "/*/")):
    pid = os.path.basename(d.rstrip("/")); jf = f"{d}/{pid}.json"
    if not os.path.exists(jf): continue
    B = json.load(open(jf, encoding="utf-8")); B = B[0] if B and isinstance(B[0], list) else B
    text = " ".join(b.get("content") or "" for b in B); text = re.sub(r"(?<=\d)[oO](?=[\doO.,]|c\b|\b)|(?<=[$.])[oO](?=\d)", "0", text)
    pj = glob.glob(f"{Q}/*/{pid}/page.json")
    if not pj: continue
    pn, pw = [], []
    for a in glob.glob(os.path.dirname(pj[0]) + "/a*.json"):
        ad = json.loads(open(a, "rb").read().decode("utf-8", "replace"))
        for it in ad.get("items") or []:
            if it.get("priced") and it.get("price_text"): pn += nums(it["price_text"]); pw += words(it.get("text") or "")
    on, ow = collections.Counter(nums(text)), collections.Counter(words(text)); n += 1
    a_, b_ = sum((collections.Counter(pn) & on).values()), sum((collections.Counter(pw) & ow).values())
    tot["num"] += len(pn); tot["word"] += len(pw); tot["num_found"] += a_; tot["word_found"] += b_
    print(f"{pid}: price numbers {a_}/{len(pn)}  item words {b_}/{len(pw)}")
print(f"{n} pages; price-number recall {100 * tot['num_found'] / max(1, tot['num']):.1f}% of {tot['num']}; item-word recall {100 * tot['word_found'] / max(1, tot['word']):.1f}% of {tot['word']}")
