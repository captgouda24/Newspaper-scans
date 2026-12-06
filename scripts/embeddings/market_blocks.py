"""Test 2: find market-report blocks in LoC ALTO OCR (keywords and zero-shot embeddings; no LLM).

python3 -I scripts/embeddings/market_blocks.py PAGES.csv OUTDIR
PAGES.csv from fetch_alto.py. Writes blocks.csv (every text block with scores) and candidates.csv (blocks to label:
every block passing a loose keyword or embedding screen, plus a random sample of the rest for a miss check).
"""
import csv, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from alto_blocks import blocks  # noqa: E402

COMMOD = r"wheat|corn|oats|rye|barley|hay|straw|butter|eggs|lard|hogs?|cattle|sheep|lambs?|calves|steers|potatoes|flour|bran|middlings|cotton|tobacco|poultry|chickens|fowls?|turkeys|apples|beef|pork|bacon|hams?|shoulders|tallow|hides|wool|beans|onions|cabbage|cheese|milk|sugar|coffee"
MARKET = r"markets?|quotations?|prices?|corrected|futures|closing|close[ds]?|opened|firm|steady|dull|weak|bushel|bu\b|per doz|doz\b|cwt|per lb|lb\b|receipts|shipments|exchange|stocks?|bonds?"
PROTOTYPES = [
    "Local markets. Prices paid to farmers this week: wheat 98, corn 60, oats 45, butter 25, eggs 22, chickens 12, potatoes 50",
    "Baltimore grain market. Wheat, No. 2 red, 1.02; corn, spot, 62 1/2; oats, white, 46; rye, 78; hay, timothy, 18.00",
    "Chicago futures. Wheat, May, open 1.10 high 1.11 low 1.09 close 1.10 3/4; corn, July, 63 1/4; oats",
    "Live stock. Union stock yards. Hogs, receipts 15,000; heavy 9.50 to 9.70; cattle, steers 6.25 to 8.00; sheep 5.50",
    "New York stock exchange closing quotations. Amalgamated Copper 78 1/2, Atchison 112, Union Pacific 185, U.S. Steel 84",
    "Philadelphia produce market. Butter, creamery, extra 32; eggs, fresh, per dozen 24; live poultry, fowls 18; potatoes per bushel",
]


def main():
    src, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    rows = []
    for p in csv.DictReader(open(src)):
        try:
            bl = blocks(p["path"])
        except Exception as e:
            print("parse failed", p["path"], e); continue
        for b in bl:
            t = b["text"]
            b.update(page_id=p["page_id"], lccn=p["lccn"], dateed=p["dateed"], seq=p["seq"],
                     n_commod=len(re.findall(rf"\b({COMMOD})\b", t, re.I)),
                     n_market=len(re.findall(rf"\b({MARKET})", t, re.I)))
            rows.append(b)
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu")
    P = m.encode(PROTOTYPES, normalize_embeddings=True)
    E = m.encode([r["text"][:1500] for r in rows], batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    sims = (E @ P.T).max(axis=1)
    for r, s in zip(rows, sims):
        r["emb_sim"] = round(float(s), 4)
        r["kw_score"] = r["n_commod"] + 0.5 * r["n_market"]
    keys = ["page_id", "lccn", "dateed", "seq", "id", "x0", "y0", "x1", "y1", "lines", "n_words", "digit_share",
            "n_commod", "n_market", "kw_score", "emb_sim", "text"]
    with open(os.path.join(out, "blocks.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    cand = [r for r in rows if r["n_commod"] >= 2 or r["emb_sim"] >= 0.45]
    rest = [r for r in rows if r not in cand and r["n_words"] >= 8]
    random.seed(20261206)
    ctrl = random.sample(rest, min(150, len(rest)))
    for r in cand:
        r["pool"] = "screen"
    for r in ctrl:
        r["pool"] = "random_rest"
    with open(os.path.join(out, "candidates.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["pool"] + keys, extrasaction="ignore"); w.writeheader(); w.writerows(cand + ctrl)
    print(f"pages {len({r['page_id'] for r in rows})}, blocks {len(rows)}, screened candidates {len(cand)}, "
          f"random others {len(ctrl)} of {len(rest)}")


if __name__ == "__main__":
    main()
