"""How likely a bulk pre-located issue (data/markets/bulk_regions/<batch>.jsonl.gz, bulk_prelocate.py) prints a LOCAL
market report: a score in 0..1 from the OCR text hints of its market-like regions. Used by scripts/queue.py to let
well-located issues past the paper-decade screen (SKIP_SCREEN_MIN).

  python3 -I scripts/markets/bulk_score.py data/markets/bulk_regions/*.jsonl.gz     # score distribution

The bulk files carry no score of their own (regions: page, box, ocr_hint = first 160 characters of the region's OCR,
distant_hint = a big-market city named). The score is a logistic model fitted 2026-12-08 on the 13,700 pre-located
issues with at least one non-distant region that had been read (queue-state results/market_local): label = the
reading found local price rows. Features: the words in the non-distant regions' hints (local produce words up, wire
market words down), the share of digits, the number of distant regions. 5-fold cross-validated: at score >= 0.55,
21% of issues had no local prices (25% among the 211 paper-decade screen sample issues, which are read whatever their
decade's state, so carry no screen bias); 59% of the issues with local prices score that high.
Issues with no non-distant region score None (nothing found: they stay behind the screen).
"""
import gzip, json, math, re, sys

CONST, NDIST, DIGITS = -1.88, 0.49, 1.11
WORDS = {
    "report": 1.89, "corrected": 1.76, "tallow": 1.22, "futures": -1.18, "patents": -1.16, "paying": 0.92, "local": 0.91,
    "retail": 0.92, "onions": 0.9, "markets": 0.82, "per": 0.81, "hides": 0.79, "butter": 0.78, "springs": 0.77,
    "natives": -0.79, "cabbage": -0.75, "chickens": 0.74, "bran": 0.73, "market": 0.72, "apples": 0.71, "honey": -0.68,
    "paid": -0.65, "choice": -0.64, "hogs": 0.61, "shipping": -0.55, "wheat": 0.56, "hens": 0.52, "poultry": -0.52,
    "home": -0.51, "geese": 0.47, "dull": -0.48, "potatoes": 0.46, "quotations": 0.45, "higher": -0.44, "opened": -0.37,
    "flour": 0.37, "no": -0.37, "beans": 0.38, "corn": 0.37, "wood": -0.33, "cattle": -0.33, "lard": 0.3,
    "produce": -0.29, "receipts": -0.3, "bushel": 0.27, "packing": -0.27, "prices": 0.25, "lower": -0.26, "hay": 0.25,
    "stockers": -0.24, "cash": -0.21, "heifers": -0.2, "eggs": 0.19, "lb": 0.15, "steers": -0.16, "feeders": 0.15}
_W = re.compile(r"[a-z]+")


def score(rec):
    """0..1 for a bulk_regions record with a non-distant region; None if it has none."""
    regs = rec.get("regions") or []
    loc = [g for g in regs if not g.get("distant_hint")]
    if not loc:
        return None
    txt = " ".join(g.get("ocr_hint") or "" for g in loc).lower()
    z = CONST + NDIST * min(len(regs) - len(loc), 4) + DIGITS * sum(c.isdigit() for c in txt) / max(1, len(txt))
    z += sum(WORDS.get(w, 0.0) for w in set(_W.findall(txt)))
    return 1 / (1 + math.exp(-z))


def file_scores(path):
    """{issue id: score} for the issues of one bulk_regions file that have a non-distant region."""
    out = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            s = score(rec)
            if s is not None:
                out[rec["issue"]] = round(s, 4)
    return out


if __name__ == "__main__":
    allv = [v for p in sys.argv[1:] for v in file_scores(p).values()]
    print(f"{len(allv)} issues with a local region")
    for t in (0.3, 0.4, 0.5, 0.55, 0.6, 0.7, 0.8):
        print(f"  score >= {t}: {sum(v >= t for v in allv)}")
