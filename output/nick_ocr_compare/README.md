# Third-party OCR of our ads queue vs the Library of Congress OCR (2026-12-06)

A volunteer ran RapidOCR (PP-OCRv5) over the 5,598 pages of the `ads_page` queue (queue-state 2f02ece8); 5,385 had a
scan. Outputs are hosted by them at https://transbian.top/nickocr (not copied here). A Qwen2.5-VL-7B pass is
re-reading the 370 weakest pages, and a further VLM pass will "verify" unusual figures and names.

Test: on the 55 collaborator-finished pages with at least 5 priced items, how many of the price numbers and item
words in our transcriptions appear anywhere in each OCR text (bag-of-tokens recall; lenient, since a number can
match by chance elsewhere on the page). Script: `scripts/ads/recall/07_portal_ocr_vs_loc.py`.

| OCR | price numbers found (of 1,907) | item words found (of 7,509) |
|---|---|---|
| their RapidOCR | **88.6%** | **86.7%** |
| LoC OCR (ALTO) | 80.9% | 78.8% |

Their OCR is clearly better than LoC's, but it still misses about 1 price in 9 even on this lenient measure. That's
too many for it to be the record. Its self-reported "97.1% median line confidence" is the engine's own confidence,
not measured accuracy.

## What the "misses" are (`scripts/ads/recall/08_portal_ocr_misses.py`)

Counted per price string (2,116 price numbers; 228 "missed" by the test above):

| category | count | real OCR miss? |
|---|---|---|
| Price printed once and shared by several items (e.g. "29c" over a list of kettles; "10c" for every sheet-music title): our rows repeat it, the page has it once | 156 | no, an artifact of the test |
| Letter o read for zero (`$1o.oo`, `4o yard`, `$3.5o`) | 19 | yes, but a simple rule fixes it |
| Price nowhere on the page, item text readable (`1Zc` for 12c, `$20,613` for `$20,643`, big display prices dropped: `Axminster Rugs` with no `$27.98`) | 37 | yes |
| Whole ad not found (garbled or missed region, mostly classifieds) | 16 | yes |

So the real miss rate is about 72 of 2,116 (3.4%), or about 2.5% after the o-to-0 fix, not the 11% the bag-of-numbers
headline suggested. The test is lenient the other way too: a number found somewhere on the page may not be next to
the right item, and the OCR does not say which price goes with which item.
