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
