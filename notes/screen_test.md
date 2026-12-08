# Screening test: can a cheap pass find the market-report pages? (2026-12-08)

The gold standard is a full-resolution read of every tile (`out/issue.json`). There are 50 issues and 330 pages, with
25 pages carrying a local report and 52 carrying any market report. The issues are 15 Wichita 1887 issues plus 35
spread across the five states and 1870–1921. The scorer is `scripts/markets/screen_test/score.py`, and the per-page
table is `data/markets/screen_test_scores.csv`.

## Results (positive = page has a LOCAL report)

| method | pages | recall | false alarms |
|---|---|---|---|
| LoC OCR regions (queue's prelocate), any region | 330 | 20/25 (80%) | 33 |
| … OCR band good | 287 | 18/21 (86%) | 28 |
| … OCR band fair | 36 | 2/4 (50%) | 4 |
| tesseract price-block screen (Wichita only so far) | 128 | 2/3 | 10 |
| low-res Haiku, "local" verdict | 223 | 15/16 | **0** |
| low-res Sonnet, "local" verdict | 224 | 15/16 | **0** |
| low-res Opus, "local" verdict | 224 | 15/16 | **0** |
| LoC OCR on the same 224 pages | 224 | 15/16 | 28 |

For any market report, local or distant, recall was 36/37 for Haiku, 35/37 for Sonnet and 35/37 for Opus, with 1 to 4
false alarms each. LoC OCR found 39/52, with 14 false alarms.

- All three models missed the same page, Wichita 1887-03-23 p8. It is a one-sentence news item quoting mill wheat
  and corn prices, not a price list, so it is arguably not a market report at all.
- Haiku is as good as Opus at detecting a market report and telling local from distant. It is weak only at
  transcribing.
- LoC OCR loses most of its recall on fair or poor scans, and it raises far more false alarms.

## Caveats

- Low-res verdicts exist for only about 30 of the 50 issues. Runs on 7 issues were stopped to save usage.
- Agents lose images after about 20–25 have been opened ("media removed: request limit"). Some readers recorded pages
  1–3 without having seen them; they said so in their notes. The scores are good despite this, but per-page
  calls in a production design must be short and independent, so this cannot happen.
- Tesseract covers only the Wichita pages. It is slow on CPU, and the run on the other issues has not finished.

## Cost

- As run, each low-res subagent used about 130–180k tokens per 8–10 page issue (about 17k tokens a page). A gold
  full read used about 190–270k tokens. Most of the low-res cost is context building up over the session, not the
  images, which are about 8k tokens a page.
- A stateless call per page (5 images plus a short prompt, no agent loop) should be about 9k tokens. That is
  roughly 2–3× cheaper than these runs, and on Haiku far cheaper again per token.

## Recommendation

Screen every page with a single stateless low-res Haiku call. Read at full resolution only the pages Haiku marks
local or both. In this test that would have read 15 of 224 pages (7%) without missing a real price list.
