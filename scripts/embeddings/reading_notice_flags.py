"""Test 3: can LoC OCR flag reading notices (paid ads set as news text) so workers need not read every news column?

python3 -I scripts/embeddings/reading_notice_flags.py PAGES.csv OUTDIR
PAGES.csv from fetch_alto.py (pages mode, the 60 audit pages). Hand labels: output/ads_recall/hand_boxes.csv.
A block is flagged by a keyword rule (ad words, prices, patent-medicine words) or by embedding similarity to
reading-notice prototypes. A hand ad counts as flagged if a flagged block covers >= 30% of its box, or its centre.
Reports recall by ad type and the share of the page's text area that is flagged (the area a worker would read).
"""
import csv, os, re, sys, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alto_blocks import blocks  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KW = re.compile(r"\badv\b|\(adv|advt|advertisement|\bfor sale\b|\bwanted\b|\bfor rent\b|\$\s?\d|\b\d+\s?(c|cts|cents)\b|"
                r"\bprices?\b|\bstore\b|\bsale\b|bargains?|\bcures?\b|remedy|pills|tonic|catarrh|kidney|rheumatism|"
                r"sarsaparilla|liver|stomach|druggists?|sold by|call (at|on)|\bgo to\b|\bsee (our|the)\b|\bbros\b|& co\b|"
                r"notice|sheriff|executor|administrat|estate of|in the matter of|public sale|trustee", re.I)
PROTOS = ["Women who suffer should try Lydia E. Pinkham's Vegetable Compound. Mrs. Smith writes: I was cured. Sold by all druggists.",
          "Fresh oysters every day at Brown's restaurant. Call and see our new line of spring hats at the Bee Hive store. --adv.",
          "Doan's Kidney Pills cured my backache. Price 50 cents at all dealers. Foster-Milburn Co., Buffalo, N.Y.",
          "Notice is hereby given that the subscriber has obtained letters of administration on the estate of John Smith, deceased."]


def cover(b, a):
    ix = max(0, min(b["x1"], a[2]) - max(b["x0"], a[0])) * max(0, min(b["y1"], a[3]) - max(b["y0"], a[1]))
    return ix / max(1e-9, (a[2] - a[0]) * (a[3] - a[1]))


def main():
    src, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    hand = collections.defaultdict(list)
    for r in csv.DictReader(open(os.path.join(ROOT, "output/ads_recall/hand_boxes.csv"))):
        hand[r["page_id"]].append((r["type"], [float(r[k]) for k in ("x0", "y0", "x1", "y1")], r["label"]))
    pages = list(csv.DictReader(open(src)))
    allb = []
    for p in pages:
        for b in blocks(p["path"]):
            b["page_id"] = p["page_id"]
            allb.append(b)
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    P = m.encode(PROTOS, normalize_embeddings=True)
    E = m.encode([b["text"][:1500] for b in allb], batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    sims = (E @ P.T).max(axis=1)
    results = {}
    for th in (0.30, 0.40, 0.50):
        for b, s in zip(allb, sims):
            b["kw"] = bool(KW.search(b["text"]))
            b["emb"] = float(s)
            b["flag"] = b["kw"] or s >= th
        found, tot = collections.Counter(), collections.Counter()
        missed = []
        area_flag = area_text = area_flag_nonad = area_text_nonad = 0.0
        for p in pages:
            pid = p["page_id"]
            bl = [b for b in allb if b["page_id"] == pid]
            for b in bl:
                a = (b["x1"] - b["x0"]) * (b["y1"] - b["y0"])
                inad = any(cover(b, h[1]) > 0 and
                           (b["x0"] + b["x1"]) / 2 >= h[1][0] and (b["x0"] + b["x1"]) / 2 <= h[1][2] and
                           (b["y0"] + b["y1"]) / 2 >= h[1][1] and (b["y0"] + b["y1"]) / 2 <= h[1][3] for h in hand[pid])
                area_text += a; area_flag += a * b["flag"]
                if not inad:
                    area_text_nonad += a; area_flag_nonad += a * b["flag"]
            for t, box, label in hand[pid]:
                tot[t] += 1
                cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                hit = any(b["flag"] and (cover(b, box) >= 0.3 or (b["x0"] <= cx <= b["x1"] and b["y0"] <= cy <= b["y1"])) for b in bl)
                found[t] += hit
                if not hit and t == "reading_notice":
                    missed.append((pid, label))
        results[th] = (found, tot, area_flag / area_text, area_flag_nonad / max(1e-9, area_text_nonad), missed)
    L = [f"pages {len(pages)}, text blocks {len(allb)}"]
    for th, (found, tot, af, afn, missed) in results.items():
        L.append(f"rule: keyword OR embedding sim >= {th}: flags {af:.0%} of all text area, {afn:.0%} of text outside hand-labelled ads")
        for t in sorted(tot):
            L.append(f"   {t}: {found[t]}/{tot[t]} flagged ({found[t]/tot[t]:.0%})")
        L.append("   reading notices missed: " + "; ".join(f"{p} {l}" for p, l in missed))
    kwonly = sum(b["kw"] for b in allb) / len(allb)
    L.append(f"(keyword rule alone flags {kwonly:.0%} of blocks)")
    open(os.path.join(out, "summary.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
