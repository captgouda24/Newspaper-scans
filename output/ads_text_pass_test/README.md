# Text-only price extraction from third-party OCR (2026-12-06)

Question: can a worker read prices from OCR text instead of viewing page images, with classifieds dropped?
Input: the volunteer's RapidOCR text (https://transbian.top/nickocr, not copied here), letter o read as zero fixed in code.
Worker: scan-worker, Opus, low effort, no images; card `card.md`; output one JSON line per non-classified paid ad.
Reference: collaborators' finished ads_page records (priced items and rates, classifieds excluded), Wilmington
Evening Journal 1900-1915 (the only overlap: their OCR covers DE, DC, MD, NJ, PA, VA queue pages).
Scorer `score.py` (FIX=1: fixed OCR confusions in unparsed price_text). Pages 19100701 s06, s12 and 19100401 s11 were
added in round 2 as held-out pages.

| round | card change | pages | prices in records | recall | precision | cost per page |
|---|---|---|---|---|---|---|
| 1 | first card | 9 | 642 | 76-79% | 83-86% | $0.20 |
| 2 | shared price -> one item per product; "every figure counts" | 12 | 820 | 86.8% | 83.7% | $0.19 |
| 3 | one item per price; completeness check (`check.py`) | 12 | 820 | 89.1% | 82.9% | $0.186 |
| noise floor: two collaborators on the same page | | 1 | 56 | 98% | | |

The current image method costs about $0.8-1.7 per page on these Evening Journal pages ($2 on average across ads pages).
Most workers skipped the completeness check (3 tool calls): it has to be run by the coordinating session.
Remaining misses are mostly worker completeness in very long ads and rule differences; the OCR itself loses ~3% of
prices (big display-type figures). Many "extras" are unpriced items or prices the collaborators didn't record.
