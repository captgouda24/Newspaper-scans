"""Test 1: how often do newspaper ads rerun from week to week? (embeddings on Newspaper Navigator OCR)

python3 -I scripts/embeddings/rerun_ads.py SUBSET.jsonl OUTDIR
SUBSET.jsonl: NN candidate rows (filepath, pub_date, page_seq_num, lccn, box, ocr, iiif_region_url) for the papers below.

For each paper, take one issue per week for WEEKS consecutive weeks (dailies: the issue nearest each Wednesday).
Embed each ad's OCR text (sentence-transformers all-MiniLM-L6-v2, CPU) and, for each ad, find its best match among
the same paper's ads in the previous 1, 4 and 8 weeks. A match is a candidate rerun when cosine >= COS.
Each candidate is then classified by its numbers: 'same_numbers' if the multiset of numeric tokens (price-like) is the
same, else 'numbers_differ' (a changed price, or OCR noise; checked by hand). Box size similarity is reported too.
Outputs: ads.csv (one row per ad with its best previous match), pairs_sample.csv (pairs for hand checking), summary.txt.
"""
import collections, csv, datetime as dt, json, os, random, re, sys

PAPERS = {"sn85042354": "Evening Journal (Wilmington, Del.), daily",
          "sn83016348": "Cecil Whig (Elkton, Md.), weekly",
          "sn85038292": "Democratic Advocate (Westminster, Md.), weekly"}
START, WEEKS, COS = dt.date(1910, 3, 2), 12, 0.90
NUM = re.compile(r"\d+(?:[.,]\d+)*")


def text(r):
    return " ".join(r["ocr"])


def nums(t):
    return collections.Counter(n.replace(",", "") for n in NUM.findall(t))


def main():
    src, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    rows = [json.loads(l) for l in open(src)]
    by_issue = collections.defaultdict(list)
    for r in rows:
        if r["lccn"] in PAPERS:
            by_issue[(r["lccn"], r["pub_date"])].append(r)
    # choose one issue per week per paper
    chosen = []
    for lccn in PAPERS:
        dates = sorted({d for (l, d) in by_issue if l == lccn})
        for w in range(WEEKS):
            target = START + dt.timedelta(weeks=w)
            near = [d for d in dates if abs((dt.date.fromisoformat(d) - target).days) <= 3]
            if near:
                d = min(near, key=lambda d: abs((dt.date.fromisoformat(d) - target).days))
                for r in by_issue[(lccn, d)]:
                    r["week"] = w
                    chosen.append(r)
    from sentence_transformers import SentenceTransformer
    import numpy as np
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    texts = [text(r)[:2000] for r in chosen]
    E = model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    for i, r in enumerate(chosen):
        r["i"] = i
        x0, y0, x1, y1 = r["box"]
        r["area"] = (x1 - x0) * (y1 - y0)
    res = []
    for r in chosen:
        best = {}
        for k in (1, 4, 8):
            prev = [q for q in chosen if q["lccn"] == r["lccn"] and r["week"] - k <= q["week"] < r["week"]]
            if not prev or r["week"] < k:
                best[k] = None
                continue
            sims = E[[q["i"] for q in prev]] @ E[r["i"]]
            j = int(np.argmax(sims))
            best[k] = (float(sims[j]), prev[j])
        row = {"lccn": r["lccn"], "pub_date": r["pub_date"], "week": r["week"], "page": r["page_seq_num"],
               "area": round(r["area"], 5), "n_tokens": len(r["ocr"]), "url": r["iiif_region_url"]}
        for k in (1, 4, 8):
            if best[k] is None:
                row[f"cos{k}"] = ""; row[f"cls{k}"] = "no_history"; continue
            s, q = best[k]
            row[f"cos{k}"] = round(s, 4)
            wa = (r["box"][2] - r["box"][0]) / max(1e-6, q["box"][2] - q["box"][0])
            ha = (r["box"][3] - r["box"][1]) / max(1e-6, q["box"][3] - q["box"][1])
            size = max(wa, 1 / wa, ha, 1 / ha)
            # rerun rule calibrated on a 32-pair hand check: cos >= 0.9, or cos >= 0.7 with the same box size (5%)
            row[f"rerun{k}"] = int(s >= COS or (s >= 0.7 and size <= 1.05))
            if s < COS:
                row[f"cls{k}"] = "new"
            else:
                row[f"cls{k}"] = "same_numbers" if nums(text(r)) == nums(text(q)) else "numbers_differ"
            if k == 8:
                wa = (r["box"][2] - r["box"][0]) / max(1e-6, q["box"][2] - q["box"][0])
                ha = (r["box"][3] - r["box"][1]) / max(1e-6, q["box"][3] - q["box"][1])
                row["size_ratio8"] = round(max(wa, 1 / wa, ha, 1 / ha), 3)
                row["match8_date"], row["match8_url"] = q["pub_date"], q["iiif_region_url"]
                row["text"], row["match8_text"] = text(r)[:400], text(q)[:400]
        res.append(row)
    keys = sorted({k for r in res for k in r}, key=lambda k: list(res[-1]).index(k) if k in res[-1] else 99)
    with open(os.path.join(out, "ads.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(res)
    L = []
    for lccn, name in list(PAPERS.items()) + [("ALL", "all three papers")]:
        sub = [r for r in res if lccn == "ALL" or r["lccn"] == lccn]
        L.append(f"{name}: {len({(r['lccn'], r['pub_date']) for r in sub})} issues, {len(sub)} ads")
        for k in (1, 4, 8):
            ev = [r for r in sub if r[f"cls{k}"] != "no_history"]
            if not ev:
                continue
            A = sum(r["area"] for r in ev)
            n = sum(r[f"rerun{k}"] for r in ev); a = sum(r["area"] for r in ev if r[f"rerun{k}"])
            L.append(f"  window {k} wk (ads in weeks {k}+ : {len(ev)}): RERUN (calibrated rule): {n/len(ev):.1%} of ads, {a/A:.1%} of ad area")
            for c in ("same_numbers", "numbers_differ"):
                n = sum(1 for r in ev if r[f"cls{k}"] == c)
                a = sum(r["area"] for r in ev if r[f"cls{k}"] == c)
                L.append(f"  window {k} wk (ads in weeks {k}+ : {len(ev)}): {c}: {n/len(ev):.1%} of ads, {a/A:.1%} of ad area")
    open(os.path.join(out, "summary.txt"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))
    # hand-check sample: 15 same_numbers + 15 numbers_differ (8-week window), plus 10 near-threshold 'new'
    random.seed(20261206)
    smp = []
    for c, n in (("same_numbers", 15), ("numbers_differ", 15)):
        pool = [r for r in res if r["cls8"] == c]
        smp += random.sample(pool, min(n, len(pool)))
    pool = [r for r in res if r["cls8"] == "new" and r["cos8"] != "" and float(r["cos8"]) >= 0.8]
    smp += random.sample(pool, min(10, len(pool)))
    with open(os.path.join(out, "pairs_sample.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(smp)


if __name__ == "__main__":
    main()
