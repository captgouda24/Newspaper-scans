# Screening test: can a cheap pass find the market-report pages? (2026-12-08)

The gold standard is a full-resolution read of every tile (`out/issue.json`). There are 50 issues and 334 pages, with
26 pages carrying a local report and 53 carrying any market report. The issues are 15 Wichita 1887 issues plus 35
spread across the five states and 1870–1921. The scorer is `scripts/markets/screen_test/score.py`, and the per-page
table is `data/markets/screen_test_scores.csv`.

## Results (positive = page has a LOCAL report)

| method | pages | recall | false alarms |
|---|---|---|---|
| LoC OCR regions (queue's prelocate), any region | 334 | 21/26 (81%) | 33 |
| … OCR band good | 291 | 19/22 (86%) | 28 |
| … OCR band fair | 36 | 2/4 (50%) | 4 |
| tesseract price-block screen (Wichita only so far) | 128 | 2/3 | 10 |
| low-res Haiku, "local" verdict | 223 | 15/16 | **0** |
| low-res Sonnet, "local" verdict | 224 | 15/16 | **0** |
| low-res Opus, "local" verdict | 224 | 15/16 | **0** |
| LoC OCR on the same 224 pages | 224 | 15/16 | 28 |

For any market report, local or distant, recall was 36/37 for Haiku, 35/37 for Sonnet and 35/37 for Opus, with 1 to 4
false alarms each. LoC OCR found 40/53, with 14 false alarms.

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

## Follow-up: the 4 pages the OCR missed (2026-12-08)

The OCR screen missed four local reports on four pages: Sioux County Journal 1889-08-29 p1, Nebraska Advertiser
1873-07-17 p3, Ottumwa Courier 1872-05-23 p3 and Der Westbote 1872-05-16 p3. One Haiku run per page, with the same
prompt and views, found all four (local or both, high confidence).

## Implemented (2026-12-08): `scripts/markets/haiku_screen.py`, on in `feeder.py`

The production version is not the agent run tested above, which used about 130–180k tokens an issue. Each page
gets one headless call (`claude -p --model haiku`, five images in the message, no tools, one turn, prompt caching
off): about 16k input tokens and $0.0018 a page.

- On the Ottumwa issue, a fresh end-to-end run took 9 s and cost $0.0071 for 4 pages. All 4 verdicts matched the gold.
- The quarter Haiku names is only a hint: on a report near the page's middle, it named a neighbouring quarter in
  one of two runs. A quarter zoom is also too coarse to read prices from.
- So a page that only Haiku flags gets the quarter as a LOCATOR image plus the page overview. The reader fetches a
  zoom of the report (one extra turn). This happens only on pages the OCR missed.

### Expected usage per 1,000 issues (API-equivalent dollars, so roughly the plan meter)

| | now (OCR screen) | with Haiku screen |
|---|---|---|
| screen | $0 | $12 (all pages, 6.7 a page) → about $3 once papers' usual pages are known |
| readers | about 700 issues × $0.08 = $56 | about 520 × $0.08 = $42, plus about $3 for audit issues and locator zooms |
| total | about $56 | about $57 at first, falling to about $48 |
| local reports found | about 81% of pages | about 94–100% |

The reader saving may be smaller than shown. Issues the OCR flags wrongly probably cost less than an average read
(fewer regions, nothing to transcribe): at $0.05 each, the total is about $62 at first and about $53 later. So
usage per issue stays about the same, between +10% and −15%. The gain is in coverage: about 15–20% more local
reports for the same spend, so the cost per report found falls by roughly that much.

Throughput: each screened page adds one request to the Library of Congress image service (120 a minute,
shared with zooms). With every page screened, that limits the feed to about 12 issues a minute on one machine,
against about 15 now. Once usual pages are known, the difference is small.
