# Distant-market region filter: replay test

Code: `scripts/markets/distant_filter.py` (filter), `scripts/experiments/distant_filter_replay.py` (replay), `scripts/tests/test_distant_filter.py` (tests).
Results: `output/cost_tests/distant_filter.json`. Feeder hook in `scripts/markets/feeder.py` (`distant_filter()`), **off** unless `MARKET_DISTANT_FILTER=1`.
This is an offline replay on finished reads: no model calls and no production change.

## Idea
- Some pre-located OCR regions name a big distant market (Chicago, New York, St. Louis, Kansas City, Omaha, Milwaukee, Toledo,
  Cincinnati, Buffalo, Minneapolis, Detroit, Liverpool), often with OCR-garbled spellings.
- If such a region has no local cue, drop it before the reader sees it. The reader would only note it as distant with `"rows": []`.
- A city's market is never dropped for a paper in or next to that city, e.g. Toledo for Perrysburg, Ohio.
  - This uses the place and state in `tasks/params/<id>.json` and the `NEAR` table in the code.
  - A paper whose town has the city's name (Toledo, Iowa) is also covered.

## Data
- Snapshot: `queue-state` at `853268e0` (2026-12-07), from a detached worktree. The live queue was not touched.
- Reads replayed: every `results/market_local/<id>` with regions, base and `_R`.
  - 586 reads, 1,028 regions.
  - 440 local reports with rows, 12,964 local rows.
- Region labels come from matching the reader's reports by page and box overlap (+0.01):
  - local: 377 regions;
  - distant only: 300 regions;
  - nothing: 351 regions.
- 147 reads found only distant reports.
- When a local report is lost:
  - a dropped region overlapped it, and no kept region's zoom covers it (zoom = box padded as `prefetch_zooms.py` does); or
  - the read was left with nothing to read.
- Full region text: rebuilt from the ALTO cache `work/cost_tests/ocr_ideas/alto/`, using the market-like blocks inside the box,
  exactly as `prelocate.page_regions` builds them.
  - 1,018 of the 1,028 regions had cached ALTO.
  - The other 10 fall back to the hint. A few missing pages were fetched through `fetch_ocr.py`, which uses `loc_rate.py`.
- `hint` rows use only the 160-character `ocr_hint` stored in regions.json. That hint is all that bulk-OCR issues carry in production.
- Cost model:
  - A read left with nothing to read saves 33,061 tokens and $0.080. That is the COMBINED reader, 1 issue a call, from `reader_variants.md`.
  - Each zoom dropped from an issue that is still read saves about 1,276 image tokens: the mean 75% zoom in `work/cost_tests/combo`.
    In dollars that is about $0.011: one cache write plus about 3.8 cache-read turns.
  - All 586 reads at this rate cost about $46.9 and 19.4M tokens.

## Variants
| knob | values |
|---|---|
| text | `hint` = the 160-character ocr_hint; `full` = the region's whole ALTO blocks |
| blocks | `joined` = decide on the whole region; `all` = drop only if every block is distant on its own |
| scope | `any` = city anywhere; `head` = city in the first 3 lines of a block, or in a short heading-like line |
| cue | 1: a local cue keeps the region. Cues: the paper's town, "local", "home", "our market", "corrected", "paid for", "this place", "here", or a home-city name |
| named | 1: a "<Place> MARKET(S)" heading naming a place that is not a big city also counts as a local cue ("WIcniTA MARKETS.") |
| fuzzy | 1: OCR-garbled city and town names count (edit distance 1, or 2 for 8+ letters) |
| cities | `core` = the owner's 12; `extended` = also Duluth, Philadelphia, Baltimore, Boston, Elgin, Peoria, St. Joseph, Denver, Cleveland, Indianapolis, Louisville, London, Pittsburg, St. Paul, New Orleans, San Francisco |

- Every variant ignores a city named inside a price row ("New York, per lb" is a cheese grade).

### Main rows (full table in the appendix)
| variant | dropped | distant caught | nothing dropped | local regions dropped | local reports lost | local rows lost | reads left empty (distant-only / all) | tokens saved | $ saved |
|---|---|---|---|---|---|---|---|---|---|
| city anywhere, exact, no cue (hint) | 71 | 59/300 | 6 | 6 | 5/440 (98.86% kept) | 100 | 18/147 / 20 | 0.73M | $2.16 |
| + local cue (hint) | 69 | 59/300 | 5 | 5 | 4/440 (99.09% kept) | 87 | 18/147 / 20 | 0.72M | $2.14 |
| heading only + cue (hint) | 62 | 54/300 | 4 | 4 | 3/440 (99.32% kept) | 80 | 17/147 / 19 | 0.68M | $2.00 |
| **heading + cue + named + fuzzy, core (hint): bulk-OCR fallback** | 62 | 55/300 | 4 | 3 | 1/440 (99.77% kept) | 36 | 17/147 / 18 | 0.65M | $1.93 |
| same, extended cities (hint) | 72 | 61/300 | 4 | 7 | 4/440 (99.09% kept) | 109 | 17/147 / 19 | 0.70M | $2.11 |
| city anywhere, exact, no cue (full) | 177 | 125/300 | 12 | 40 | 37/440 (91.59% kept) | 1014 | 46/147 / 69 | 2.41M | $6.65 |
| anywhere + cue + named + fuzzy (full) | 122 | 109/300 | 7 | 6 | 5/440 (98.86% kept) | 121 | 36/147 / 41 | 1.46M | $4.15 |
| heading only, fuzzy, no cue (full) | 154 | 117/300 | 6 | 31 | 27/440 (93.86% kept) | 773 | 44/147 / 59 | 2.07M | $5.74 |
| heading + cue + fuzzy (full) | 125 | 115/300 | 5 | 5 | 3/440 (99.32% kept) | 88 | 43/147 / 45 | 1.59M | $4.47 |
| heading + cue + named, exact (full) | 95 | 87/300 | 5 | 3 | 2/440 (99.55% kept) | 44 | 29/147 / 32 | 1.14M | $3.25 |
| **heading + cue + named + fuzzy, core (full): RECOMMENDED** | 106 | 99/300 | 5 | 2 | 0/440 (100.00% kept) | 0 | 32/147 / 34 | 1.21M | $3.51 |
| same, extended cities (full) | 114 | 105/300 | 5 | 4 | 3/440 (99.32% kept) | 70 | 33/147 / 37 | 1.32M | $3.81 |
| same, every block must be distant (full) | 52 | 46/300 | 4 | 2 | 0/440 (100.00% kept) | 0 | 17/147 / 18 | 0.64M | $1.82 |

- A plain "city anywhere" rule catches more distant regions, but it loses local reports: 5 with the hint, 37 with full text.
  - Many local columns print a "Chicago wheat" line, or sit in the same OCR block as a telegraph column.
- Restricting the city to the heading, and letting a local cue keep the region, removes almost all of those losses.
- Fuzzy matching adds catches and also *protects*. The paper's own town is matched fuzzily ("While Cloud" = White Cloud).
- The named-heading cue is what makes full text safe. Two cases depend on it:
  - "WQODSFtKLB PRODUCE MARKET" above "Cincinnati Market.";
  - "WIcniTA MARKETS." above "Kansas City Live Stock.".
- Extended cities add a few catches (6 regions) and cost 3 local reports, all in Ohio papers:
  - Ashland, 1871-12-27: a Pittsburgh column next to ASHLAND PRICE CURRENT;
  - McConnelsville, 1870-08-26: a Baltimore Live Stock column next to the M'CONNELSVILLE MARKET;
  - St. Clairsville, 1872-05-21.
- `blocks=all` is safe but catches half as much: continuation blocks without a heading keep the region.

## Recommended variant
**scope=head, cue=1, named=1, fuzzy=1, cities=core, full text from ALTO when the work dir has it (prelocate.py path), else the ocr_hint (bulk-OCR path).**
This is `distant_filter.DEFAULT` with `apply()`.

| text available | regions dropped | distant regions caught | local reports kept | reads with nothing to read | tokens saved | $ saved per 586 reads | share of reader $ / tokens |
|---|---|---|---|---|---|---|---|
| full ALTO (prelocate path) | 106 of 1,028 | 99 of 300 (33%) | **440/440 (100%)** | 34 (32 distant-only, 2 nothing) | 1.21M | $3.51 | ~7.5% / 6.2% |
| hint only (bulk-OCR path) | 62 | 55 of 300 (18%) | 439/440 (99.77%) | 18 (17 distant-only, 1 nothing) | 0.65M | $1.93 | ~4.1% / 3.4% |

- Per 1,000 reads, the savings are about $6.0 with full text, or $3.3 with hint only.
- Issues finished with no regions are not affected: they cost nothing now.
- The hint-only path meets the 99.5% bar. It loses one report, Findlay (below).
- The feeder could also give bulk-OCR issues full text, if the bulk records kept longer hints. That is a change to
  `bulk_prelocate.py`, not made here.

### Every wrongly dropped local region (recommended variant)
"Local" here means the region's box overlaps a local report.

| # | paper | date | page | heading(s) of the overlapped reports | ocr_hint | report lost? |
|---|---|---|---|---|---|---|
| 1 | Knoxville Journal (Knoxville, Iowa) | 1874-12-31 | 8 | "Knoxville Market." (41 rows, local); "Markets." (distant) | `Markets. / CHICAGO, DOC. 14.` | no: another kept region covers Knoxville Market |
| 2 | The Daily Eagle (Wichita, Kan.) | 1884-06-01 | 1 | "WICHITA MARKETS." (45 rows) | `MARKETS BY TELEGRAPH. / New York Money Market. / ...` | no: the region (a telegraph column) overlaps the top of the Wichita report; another kept region covers it |
| 3 | *hint-only path only*: The Findlay Jeffersonian (Findlay, Ohio) | 1872-11-29 | 3 | "FINDLAY MARKETS." (36 rows, local); "Live Stock Markets. BUFFALO, November 26." (distant) | `Live Stock Markets. / Live Stock Markets. BUFFALO, November 26. / Bees Cattle The receipts...` | **yes on the hint path** (36 rows) |

- Case 3 is the only possible loss.
  - FINDLAY MARKETS was never a region of its own: the OCR missed it.
  - The reader saw it only because the Buffalo region's zoom is padded 0.06 upward.
  - With full ALTO text, the region's whole OCR has a local cue, so it is kept.
- No text rule can see a local report that sits only in another region's padding. Expect a rare loss of this kind.

The regions dropped from "nothing" reads are 5 in the recommended variant: "New York" in an article, a "Chicago, Ill." commission-merchant ad,
New York live stock exports, New York gold quotations, and a Chicago/Omaha pork column the reader did not record. All are harmless.

## Why this differs from the ML screen (ocr_screen_v2.md: ~13% of distant-only issues at safe cuts)
- **The ML screen decides per issue.** To skip a read it must be confident that *no* region of the issue holds a local
  report.
  - A distant-only issue has the same commodity words, prices and layout as a local one, so the probability stays
    high and the safe cuts catch only 13%.
  - Any mixed issue (local plus distant columns) can never be skipped.
- **The region rule decides per region.** It removes only the block whose heading names a big city.
  - The local block next to it stays, so the rule does not have to judge the whole issue, and it saves zooms in mixed
    issues too.
  - A distant-only issue becomes "nothing to read" only when *every* one of its regions is city-headed: 32 of 147 here
    (22%), with no local report lost.
- **The rule is the reader's own definition.** The reader prompt calls a big-city market distant; the filter applies
  that test to the OCR heading. The ML score only correlates with it. A city heading with no local cue is close to a
  deterministic label, while "this issue has no local report" is not.
- The two can be combined. The ML screen's "all regions name a city with no local cue" feature was its second most
  important feature. Taking those regions out first leaves it the harder cases.

## Caveats
- **In-sample tuning.** Three protections were added after the first run showed losses, so the 0/440 is partly in-sample:
  - the fuzzy own-town cue (White Cloud);
  - the named-heading cue (Woodsfield, Wichita);
  - the price-row rule (Emporia "New York, per lb").
  - The home-city exception (Perrysburg/Toledo) was in the owner's spec.
  - The first run of the same scope (head, cue, fuzzy, core) lost 3 of 440 with the hint (99.3%) and 7 with full text.
  - On new papers expect roughly 0-2 losses per 440.
- The feeder hook leaves 1 issue in 10 whole (`USUAL_AUDIT`, the same hash as the other filters). Comparing those issues'
  reads with what the filter would have dropped measures the real loss rate once it is switched on.
- The `NEAR` table is hand-made. Only Perrysburg (Toledo) occurs in this sample. Add suburbs before onboarding papers from
  big-city areas.
- Savings use the COMBINED reader's cost. With the older $0.146/issue reader they would be about 1.8x larger.

## Appendix: every variant
| text | blocks | scope | cue | named | fuzzy | cities | dropped | distant caught | nothing dropped | local regions dropped | local reports lost | rows lost | reads left empty (distant-only) | tokens saved | $ saved |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hint | joined | any | 0 | 0 | 0 | core | 71 | 59/300 | 6 | 6 | 5/440 | 100/12964 | 20 (18/147) | 0.73M | 2.16 |
| hint | joined | any | 0 | 0 | 0 | extended | 86 | 67/300 | 9 | 10 | 8/440 | 173/12964 | 23 (19/147) | 0.84M | 2.53 |
| hint | joined | any | 0 | 0 | 1 | core | 80 | 67/300 | 6 | 7 | 7/440 | 163/12964 | 23 (21/147) | 0.83M | 2.47 |
| hint | joined | any | 0 | 0 | 1 | extended | 98 | 77/300 | 9 | 12 | 12/440 | 274/12964 | 27 (22/147) | 0.98M | 2.94 |
| hint | joined | any | 1 | 0 | 0 | core | 69 | 59/300 | 5 | 5 | 4/440 | 87/12964 | 20 (18/147) | 0.72M | 2.14 |
| hint | joined | any | 1 | 0 | 0 | extended | 82 | 66/300 | 7 | 9 | 7/440 | 160/12964 | 22 (18/147) | 0.80M | 2.42 |
| hint | joined | any | 1 | 0 | 1 | core | 77 | 67/300 | 5 | 5 | 4/440 | 106/12964 | 22 (21/147) | 0.80M | 2.36 |
| hint | joined | any | 1 | 0 | 1 | extended | 92 | 76/300 | 7 | 9 | 7/440 | 179/12964 | 24 (21/147) | 0.88M | 2.67 |
| hint | joined | any | 1 | 1 | 0 | core | 63 | 53/300 | 5 | 5 | 4/440 | 87/12964 | 17 (15/147) | 0.62M | 1.86 |
| hint | joined | any | 1 | 1 | 0 | extended | 75 | 59/300 | 7 | 9 | 7/440 | 160/12964 | 19 (15/147) | 0.70M | 2.13 |
| hint | joined | any | 1 | 1 | 1 | core | 71 | 61/300 | 5 | 5 | 4/440 | 106/12964 | 19 (18/147) | 0.69M | 2.09 |
| hint | joined | any | 1 | 1 | 1 | extended | 83 | 67/300 | 7 | 9 | 7/440 | 179/12964 | 21 (18/147) | 0.77M | 2.36 |
| hint | joined | head | 0 | 0 | 0 | core | 63 | 54/300 | 5 | 4 | 3/440 | 80/12964 | 19 (17/147) | 0.68M | 2.01 |
| hint | joined | head | 0 | 0 | 0 | extended | 75 | 62/300 | 5 | 8 | 6/440 | 153/12964 | 21 (18/147) | 0.76M | 2.28 |
| hint | joined | head | 0 | 0 | 1 | core | 70 | 61/300 | 5 | 4 | 3/440 | 80/12964 | 22 (20/147) | 0.79M | 2.30 |
| hint | joined | head | 0 | 0 | 1 | extended | 85 | 71/300 | 5 | 9 | 8/440 | 191/12964 | 25 (21/147) | 0.90M | 2.67 |
| hint | joined | head | 1 | 0 | 0 | core | 62 | 54/300 | 4 | 4 | 3/440 | 80/12964 | 19 (17/147) | 0.68M | 2.00 |
| hint | joined | head | 1 | 0 | 0 | extended | 73 | 61/300 | 4 | 8 | 6/440 | 153/12964 | 20 (17/147) | 0.73M | 2.19 |
| hint | joined | head | 1 | 0 | 1 | core | 68 | 61/300 | 4 | 3 | 1/440 | 36/12964 | 21 (20/147) | 0.75M | 2.21 |
| hint | joined | head | 1 | 0 | 1 | extended | 81 | 70/300 | 4 | 7 | 4/440 | 109/12964 | 22 (20/147) | 0.80M | 2.42 |
| hint | joined | head | 1 | 1 | 0 | core | 56 | 48/300 | 4 | 4 | 3/440 | 80/12964 | 16 (14/147) | 0.58M | 1.73 |
| hint | joined | head | 1 | 1 | 0 | extended | 66 | 54/300 | 4 | 8 | 6/440 | 153/12964 | 17 (14/147) | 0.62M | 1.91 |
| hint | joined | head | 1 | 1 | 1 | core | 62 | 55/300 | 4 | 3 | 1/440 | 36/12964 | 18 (17/147) | 0.65M | 1.93 |
| hint | joined | head | 1 | 1 | 1 | extended | 72 | 61/300 | 4 | 7 | 4/440 | 109/12964 | 19 (17/147) | 0.70M | 2.11 |
| full | joined | any | 0 | 0 | 0 | core | 177 | 125/300 | 12 | 40 | 37/440 | 1014/12964 | 69 (46/147) | 2.41M | 6.65 |
| full | joined | any | 0 | 0 | 0 | extended | 207 | 135/300 | 19 | 53 | 50/440 | 1349/12964 | 81 (50/147) | 2.83M | 7.81 |
| full | joined | any | 0 | 0 | 1 | core | 195 | 135/300 | 14 | 46 | 43/440 | 1272/12964 | 72 (49/147) | 2.53M | 7.06 |
| full | joined | any | 0 | 0 | 1 | extended | 232 | 147/300 | 23 | 62 | 60/440 | 1716/12964 | 87 (53/147) | 3.05M | 8.50 |
| full | joined | any | 1 | 0 | 0 | core | 140 | 122/300 | 8 | 10 | 9/440 | 197/12964 | 52 (45/147) | 1.83M | 5.10 |
| full | joined | any | 1 | 0 | 0 | extended | 156 | 128/300 | 10 | 18 | 17/440 | 463/12964 | 58 (46/147) | 2.04M | 5.69 |
| full | joined | any | 1 | 0 | 1 | core | 153 | 132/300 | 10 | 11 | 10/440 | 282/12964 | 53 (48/147) | 1.87M | 5.31 |
| full | joined | any | 1 | 0 | 1 | extended | 174 | 140/300 | 14 | 20 | 19/440 | 578/12964 | 60 (49/147) | 2.12M | 6.03 |
| full | joined | any | 1 | 1 | 0 | core | 112 | 99/300 | 7 | 6 | 5/440 | 102/12964 | 39 (33/147) | 1.38M | 3.90 |
| full | joined | any | 1 | 1 | 0 | extended | 122 | 104/300 | 9 | 9 | 10/440 | 231/12964 | 43 (34/147) | 1.52M | 4.29 |
| full | joined | any | 1 | 1 | 1 | core | 122 | 109/300 | 7 | 6 | 5/440 | 121/12964 | 41 (36/147) | 1.46M | 4.15 |
| full | joined | any | 1 | 1 | 1 | extended | 135 | 114/300 | 11 | 10 | 11/440 | 280/12964 | 46 (37/147) | 1.63M | 4.64 |
| full | joined | head | 0 | 0 | 0 | core | 138 | 103/300 | 6 | 29 | 26/440 | 732/12964 | 54 (39/147) | 1.89M | 5.21 |
| full | joined | head | 0 | 0 | 0 | extended | 156 | 111/300 | 7 | 38 | 34/440 | 981/12964 | 61 (41/147) | 2.13M | 5.90 |
| full | joined | head | 0 | 0 | 1 | core | 154 | 117/300 | 6 | 31 | 27/440 | 773/12964 | 59 (44/147) | 2.07M | 5.74 |
| full | joined | head | 0 | 0 | 1 | extended | 177 | 127/300 | 7 | 43 | 39/440 | 1171/12964 | 68 (46/147) | 2.38M | 6.61 |
| full | joined | head | 1 | 0 | 0 | core | 112 | 101/300 | 5 | 6 | 5/440 | 136/12964 | 42 (38/147) | 1.48M | 4.12 |
| full | joined | head | 1 | 0 | 0 | extended | 126 | 108/300 | 5 | 13 | 11/440 | 343/12964 | 47 (39/147) | 1.65M | 4.62 |
| full | joined | head | 1 | 0 | 1 | core | 125 | 115/300 | 5 | 5 | 3/440 | 88/12964 | 45 (43/147) | 1.59M | 4.47 |
| full | joined | head | 1 | 0 | 1 | extended | 142 | 124/300 | 5 | 13 | 10/440 | 365/12964 | 50 (44/147) | 1.77M | 5.00 |
| full | joined | head | 1 | 1 | 0 | core | 95 | 87/300 | 5 | 3 | 2/440 | 44/12964 | 32 (29/147) | 1.14M | 3.25 |
| full | joined | head | 1 | 1 | 0 | extended | 103 | 93/300 | 5 | 5 | 5/440 | 114/12964 | 35 (30/147) | 1.24M | 3.55 |
| full | joined | head | 1 | 1 | 1 | core | 106 | 99/300 | 5 | 2 | 0/440 | 0/12964 | 34 (32/147) | 1.21M | 3.51 |
| full | joined | head | 1 | 1 | 1 | extended | 114 | 105/300 | 5 | 4 | 3/440 | 70/12964 | 37 (33/147) | 1.32M | 3.81 |
| full | all | any | 0 | 0 | 0 | core | 75 | 55/300 | 9 | 11 | 10/440 | 150/12964 | 28 (19/147) | 0.98M | 2.74 |
| full | all | any | 0 | 0 | 0 | extended | 98 | 65/300 | 15 | 18 | 14/440 | 275/12964 | 34 (21/147) | 1.20M | 3.41 |
| full | all | any | 0 | 0 | 1 | core | 85 | 62/300 | 11 | 12 | 12/440 | 213/12964 | 31 (22/147) | 1.09M | 3.06 |
| full | all | any | 0 | 0 | 1 | extended | 115 | 76/300 | 19 | 20 | 18/440 | 376/12964 | 41 (26/147) | 1.45M | 4.08 |
| full | all | any | 1 | 0 | 0 | core | 68 | 55/300 | 6 | 7 | 6/440 | 109/12964 | 23 (19/147) | 0.82M | 2.32 |
| full | all | any | 1 | 0 | 0 | extended | 83 | 63/300 | 8 | 12 | 10/440 | 234/12964 | 26 (20/147) | 0.93M | 2.69 |
| full | all | any | 1 | 0 | 1 | core | 77 | 62/300 | 8 | 7 | 6/440 | 128/12964 | 25 (22/147) | 0.89M | 2.56 |
| full | all | any | 1 | 0 | 1 | extended | 96 | 72/300 | 12 | 12 | 10/440 | 253/12964 | 29 (23/147) | 1.04M | 3.05 |
| full | all | any | 1 | 1 | 0 | core | 58 | 47/300 | 6 | 5 | 4/440 | 70/12964 | 20 (16/147) | 0.71M | 2.00 |
| full | all | any | 1 | 1 | 0 | extended | 69 | 54/300 | 8 | 7 | 7/440 | 162/12964 | 23 (17/147) | 0.82M | 2.33 |
| full | all | any | 1 | 1 | 1 | core | 64 | 53/300 | 6 | 5 | 4/440 | 89/12964 | 22 (19/147) | 0.78M | 2.21 |
| full | all | any | 1 | 1 | 1 | extended | 77 | 60/300 | 10 | 7 | 7/440 | 181/12964 | 26 (20/147) | 0.92M | 2.63 |
| full | all | head | 0 | 0 | 0 | core | 56 | 45/300 | 5 | 6 | 5/440 | 98/12964 | 20 (16/147) | 0.71M | 2.00 |
| full | all | head | 0 | 0 | 0 | extended | 67 | 52/300 | 5 | 10 | 7/440 | 164/12964 | 22 (17/147) | 0.78M | 2.26 |
| full | all | head | 0 | 0 | 1 | core | 62 | 51/300 | 5 | 6 | 5/440 | 98/12964 | 23 (19/147) | 0.81M | 2.28 |
| full | all | head | 0 | 0 | 1 | extended | 76 | 60/300 | 5 | 11 | 9/440 | 202/12964 | 26 (20/147) | 0.92M | 2.64 |
| full | all | head | 1 | 0 | 0 | core | 53 | 45/300 | 4 | 4 | 3/440 | 80/12964 | 18 (16/147) | 0.64M | 1.83 |
| full | all | head | 1 | 0 | 0 | extended | 63 | 51/300 | 4 | 8 | 5/440 | 146/12964 | 19 (16/147) | 0.68M | 2.01 |
| full | all | head | 1 | 0 | 1 | core | 58 | 51/300 | 4 | 3 | 1/440 | 36/12964 | 20 (19/147) | 0.71M | 2.02 |
| full | all | head | 1 | 0 | 1 | extended | 70 | 59/300 | 4 | 7 | 3/440 | 102/12964 | 21 (19/147) | 0.76M | 2.23 |
| full | all | head | 1 | 1 | 0 | core | 47 | 40/300 | 4 | 3 | 2/440 | 44/12964 | 16 (14/147) | 0.57M | 1.63 |
| full | all | head | 1 | 1 | 0 | extended | 53 | 45/300 | 4 | 4 | 3/440 | 77/12964 | 17 (14/147) | 0.61M | 1.76 |
| full | all | head | 1 | 1 | 1 | core | 52 | 46/300 | 4 | 2 | 0/440 | 0/12964 | 18 (17/147) | 0.64M | 1.82 |
| full | all | head | 1 | 1 | 1 | extended | 58 | 51/300 | 4 | 3 | 1/440 | 33/12964 | 19 (17/147) | 0.68M | 1.96 |
