# OCR market-report screen, round 2: retrained on every read issue

Script: `scripts/experiments/ocr_screen_v2.py` (snapshot, fetch, run). Results: `output/cost_tests/ocr_screen_v2.json`.
This is an offline test. Production behaviour is unchanged.

## Data
- Snapshot of `queue-state` at `0dc8ca2e` (2026-12-07). 839 base market_local issues were finished.
  - 318 were finished automatically with no read (no candidate region).
  - 521 were read: 278 with a local report, 109 with only distant reports, 134 with nothing.
  - These counts differ a little from the 367/470 quoted in the task. They come from a newer snapshot, and an issue
    counts as read when its regions.json has regions or pages without OCR.
- Label set: 474 read issues from 116 papers, with OCR features taken from the regions the reader got
  (regions.json after the page filter).
  - 280 had a local report (a `_R` re-read that found one also counts). 111 had only distant reports and 83 had
    nothing, so 41% had no local report.
  - Left out: 50 issues read only because pages had no OCR (no text to score), and 2 with missing ALTO.
  - ALTO comes from the earlier cache plus 229 pages fetched through `loc_rate`. The bulk region files do not hold
    the text.
- Tokens: only 185 of the 474 issues recorded reader tokens (median 30k for local issues, 16k for no-local ones).
  Missing values were filled with the median for the same label and region count. The token column is therefore
  approximate.
- The readers were mixed: Claude, GPT and others, as in the queue.

## Features and model
- The 21 features from round 1 (`ocr_classifier.py`), plus 12 new ones aimed at distant-only flags:
  - big-city / telegraph / board-of-trade mentions and their share of lines;
  - local cues: "local", "home market", "corrected by/weekly", "paid for", "prices paid", "our market", ...;
  - mentions of the paper's own town, and of other towns that have papers in the same state;
  - the number of regions with a city name and no local cue, and whether every region is like that;
  - the same measures for the region with the most commodity/price lines, region height, and pages with regions.
- Gradient boosting with the same settings as round 1.
- **Grouped 5-fold CV by paper (lccn)**, 20 repetitions; the table uses the averaged out-of-fold probabilities.

| model | AUC (range over reps) | AUC distant-only vs local |
|---|---|---|
| round-1 features, boosting | 0.916 (0.903-0.920) | 0.880 |
| **round-2 features, boosting** | **0.922 (0.909-0.925)** | 0.889 |
| round-2 features, logistic | 0.907 | 0.892 |

The new features help only a little. "All regions name a city with no local cue" is the second most important
feature, but distant-only flags stay the hard case. At p<0.10 the model catches 13% of distant-only issues and about
60% of issues with nothing.

## Cut table (round-2 boosting, every read issue eligible; 474 reads, 280 local)

| skip if p < | reads skipped | no-local reads caught | local issues lost (range over reps) | local rows lost | tokens saved |
|---|---|---|---|---|---|
| 0.05 | 6% (31) | 16% | **0.0%** (0-1.1%) | 0.0% | 5% |
| 0.10 | 15% (72) | 34% | 1.8% (1.4-2.5%) | 1.4% | 11% |
| 0.15 | 21% (99) | 47% | 2.9% (2.1-3.6%) | 2.9% | 15% |
| 0.20 | 23% (109) | 52% | 2.9% (2.5-4.3%) | 2.9% | 17% |
| 0.25 | 26% (122) | 58% | 3.2% | 3.0% | 18% |
| 0.30 | 28% (131) | 61% | 4.3% | 3.8% | 20% |
| 0.40 | 33% (158) | 68% | 9.3% | 7.5% | 25% |

Grouped CV is stricter than round 1's stratified CV. A paper the model has never seen loses more: the round-1
promise of "about 1% lost at 0.10-0.15" now costs 1.8-2.9%.

## With the owner's safety rules (only some reads may be skipped)

| rule | reads eligible | p<0.05: skipped / local lost / tokens | p<0.10 | p<0.15 |
|---|---|---|---|---|
| none | 474 | 6% / 0 / 5% | 15% / 5 / 11% | 21% / 8 / 15% |
| paper-decade has a local report in another read issue | 330 | 3% / 0 / 3% | 7% / 4 / 5% | 9% / 7 / 7% |
| same, but only reports finished **before** this issue (what production would know) | 226 | 2% / 0 / 2% | 4% / 2 / 4% | 6% / 5 / 5% |
| not a paper-decade screen-sample issue | 53 | 1% / 0 / 1% | 2% / 0 / 1% | 2% / 1 / 2% |

**Sampling interaction.**
- 84% of the read issues (399 of 474) are paper-decade screen-sample issues at month_rank 0. The month sample
  makes every rank-0 issue a sample, and almost all of the no-local reads are among them.
- So "skip only non-sample issues" leaves almost nothing to skip. Of the 53 non-sample reads, 42 had a local report.
- "Skip only in decades already known to carry reports" keeps the decade decision safe, but cuts the saving to
  2-4% of tokens.
- A skip is finished as "no local report", so the month's rank-1 issue then opens, exactly as after a read that
  found nothing. A wrongly skipped rank-0 issue can therefore still give that month's prices, at the cost of one more
  read. For the same reason, skipping a true no-local rank-0 issue saves its own read but not the fall-back read.

## Recommendation
- **If anything, use p < 0.05, only in paper-decades with a local report already on file.** That saves about 2-3%
  of reader tokens, with no local issue lost in this sample.
- A looser cut (0.10-0.15 on every read) would save 11-15% of tokens, but on unseen papers it loses 2-3% of local
  issues. It would also skip screen-sample issues and so risk closing whole paper-decades.
- **Verdict: the screen cannot be made much more selective safely.** At the safe cut the saving is small enough
  that leaving the screen as it is would also be reasonable. The remaining no-local reads are mostly distant-only
  reports (57% of them), which the OCR cannot tell from local ones reliably.

## Part 2: miss rate of the basic screen (auto-finished issues)
Script: `scripts/experiments/ocr_screen_missrate.py` (sample, prep, read, crops, report). Results:
`output/cost_tests/ocr_screen_missrate.json` (every issue, every report Opus found, the check of each by eye, and the
ALTO text at the report). Run 2026-12-11; weekly meter 0% at the start.

**Headline: the basic screen misses a lot. 15 of the 40 auto-finished issues (37.5%, 95% interval 23-54%) have a
local market report.** Every one is a regular headed report ("JACKSON MARKETS", "Ashtabula Market", "Hillsboro
Prices Current", "Marktbericht"), not a passing mention. Scaled up, about 14% of all screened issues (8.6-20%) are local-report issues closed
unread. That is about 28% of the issues that have a local report (19-36%).

### Method
- Population: the 318 auto-finished issues of the Part 1 snapshot (`queue-state` 0dc8ca2e), as Part 1 identified them:
  regions.json has no region and no page without OCR.
  - All 318 were finished on 2026-12-06/07, before the feeder gained the Haiku page screen (2026-12-08, commit
    30fe3d8f). So this measures the basic pipeline of that time: the OCR keyword screen plus the usual-pages filter.
  - These are two groups. For 297 the OCR screen found nothing.
  - For 21 the OCR screen did find regions (issue.json `screen.regions` > 0). The feeder's usual-pages filter then
    dropped them and the issue was finished with "0 regions: nothing to read".
- Sample: 40 issues, stratified by decade (1870s 13, 1880s 18, 1890s 9), one per paper (40 papers, 192 pages).
  Seed 20261211.
- Reading: one headless `claude -p --model opus` (claude-opus-5-5, effort medium) per issue, with the minimal flags of
  `lanes.py` and `FORCE_PROMPT_CACHING_5M=1`.
  - For every page it got a small overview plus a 2x2 grid of overlapping tiles. These came from
    `fetch_page_tiles.py` through the shared LoC limiter.
  - It was allowed up to 3 native-resolution zooms.
  - Rules: `prefetch_zooms.RULES_BASE` (v2: every market report), plus a "home" flag. It recorded page, heading,
    place, bbox, a distant flag and up to 5 rows.
  - Tile size: the first 2 issues used 1700 px tiles (0.39 of native) and the next 21 used 1500 px. Both cost about
    $0.37 an issue, which was too much for 40 within $15, so the last 17 used 1300 px (about 0.30 of native).
    Local reports turned up at the same rate at each size (8 of 21 at 1500 px, 7 of 17 at 1300 px).
- Check: every report Opus called non-distant was cropped at native resolution and checked by eye
  (`<issue>/check.json`, copied into the JSON).
  - Kept: headed reports of the paper's own town or a nearby town (same county), including a "Retail Market" report.
  - Set aside: wire reports Opus had marked non-distant because the city is not on the named list (East Liberty =
    Pittsburgh stock yards, Pittsburgh, Indianapolis, Louisville); store price lists and store notices ("Butter 25
    cents at Bray's"); a Luxembourg village item.
  - Counted separately: prices in local-news prose ("Corn commands 30c per bu. here").
- Cost: **$14.49** at list price for 40 reads ($0.36 an issue, 4.8 pages on average). Image input dominated, about
  47k cache-write tokens for a 4-page issue. That is above the ~$8 estimate and under the $15 stop. No other model
  calls.

### Miss rate

| measure | issues | rate | 95% interval (exact) |
|---|---|---|---|
| **local market report (headed report, own or nearby town)** | **15 / 40** | **37.5%** | **22.7-54.2%** |
| report of the paper's own town | 14 / 40 | 35.0% | 20.6-51.7% |
| local report, or local prices in news prose | 17 / 40 | 42.5% | 27.0-59.1% |
| English-language papers only | 9 / 31 | 29.0% | 14.2-48.0% |
| OCR screen found nothing (297 of the 318) | 11 / 35 | 31.4% | 16.9-49.3% |
| OCR screen found regions, page filter dropped them (21 of the 318) | 4 / 5 | 80% | 28-99% |

24 of the 40 issues had some market report: 15 a local report, 2 only local prices in prose, and 7 only wire reports,
store lists or other non-local items. 16 had none.

### The misses

| issue | paper, date | report (page) | why the screen missed it |
|---|---|---|---|
| ML_sn85025947_18700825e1 | Der Westbote, Columbus O., 1870-08-25 | Columbus Marktbericht, 17 rows (p3) | German: the staple words and heading pattern are English; the centred heading sits apart from its rows in OCR order |
| ML_sn83035216_18711230e1 | Ashtabula Weekly Telegraph, 1871-12-30 | COMMERCIAL. Ashtabula Market, dealers pay (p3) | singular "Market" (the heading-only pattern needs "markets"); commodity words garbled (WliEiT, t'oux) |
| ML_sn84028193_18710826e1 | Painesville Journal, 1871-08-26 | PAINESVILLE MARKET, about 38 rows (p3) | clean OCR, but `locate.lines()` merged each market row with the prose column beside it |
| ML_sn85038180_18791127e1 | Jackson Standard, Jackson C.H. O., 1879-11-27 | JACKSON MARKETS, 34 rows (p3) | clean OCR; the block was found (17 commodity, 15 price lines), but `market_like()` rejected it: heading "J ACKSOIM MARKETS" is not in the allowed form, and sugar + coffee count as 2 retail words |
| ML_sn85026421_18810526e1 | Lake County Star, Chase Mich., 1881-05-26 | Market (corrected weekly), Baldwin, 33 rows (p1) | OCR screen found it; usual-pages filter dropped it |
| ML_sn84020109_18820831e1 | Nebraska Advertiser, Brownville, 1882-08-31 | MARKET REPORTS: South Auburn, grain, stock (p8) | singular headings and garbled OCR ("soi'th Aunrax makkkt", "70gc0") |
| ML_2017270200_18850820e1 | Nebraska Staats-Anzeiger, Lincoln, 1885-08-20 | Lincoln Marktbericht, 27 rows (p4) | German Fraktur, OCR garbled ("MarMbericht", rows unreadable) |
| ML_sn87076872_18851231e1 | Stern des westlichen Ohio, New Bremen, 1885-12-31 | Marktbericht (New Bremen) and Minster Marktbericht (p4) | German ("Marktbericht", German commodity names) |
| ML_sn85038158_18860331e1 | Highland Weekly News, Hillsboro O., 1886-03-31 | Hillsboro Prices Current, about 50 rows (p8) | OCR screen found it; usual-pages filter dropped it |
| ML_sn84028271_18860512e1 | Wellington Enterprise, 1886-05-12 | THE MARKETS, corrected by local dealers, 31 rows (p1) | OCR screen found it; usual-pages filter dropped it |
| ML_sn84028490_18860527e1 | Stark County Democrat, Canton O., 1886-05-27 | CANTON RETAIL MARKET, about 45 rows (p4) | singular "Market" plus grocery words fail `market_like()`; the page's only region was the wire table above, and the page filter dropped that too |
| ML_2019270503_18870831e1 | Stjernen, St. Paul Neb., 1887-08-31 | St. Paul Markedet, 14 rows (p1) | Danish-Norwegian Fraktur, OCR garbled ("St. Paul Marter-eh") |
| ML_2018270203_18920617e1 | Loup City Northwestern, 1892-06-17 | LOUP CITY MARKETS, corrected weekly, 11 rows (p4) | very poor OCR (word confidence 0.54: "LAiVr CITY NiiXCffl.") |
| ML_sn85025948_18921229e1 | Der Westbote, Columbus O., 1892-12-29 | Columbus Marktbericht (flour, groceries, meat, wool, grain), about 150 rows (p3) | German, OCR garbled |
| ML_2019270500_18930414e1 | Grand Island Anzeiger, 1893-04-14 | Markt-Bericht, Grand Island, 17 rows (p4) | German Fraktur ("Markt-Gericht", "Weise-L", "Noggen") |

Also local, but prose only: Barbour County Index (Medicine Lodge, 1885-12-25: corn 30c, oats 27c, a dealer's corn
price). Western Cyclone (Nicodemus, 1886-08-26: "Old corn is selling for 22 cents in Logan"). Hillsboro also had a
Greenfield item ("corn ... thirty cents per bushel").

The causes, grouped:
- **Language** (6 of 15): German or Danish papers (Westbote, Staats-Anzeiger, Stern, Anzeiger, Stjernen). The screen
  has no German or Danish words, and the Fraktur OCR is often garbled as well.
- **The usual-pages filter** (3, plus Canton's page): the OCR did its job and the feeder's page filter of
  2026-12-07 threw the regions away. Of the 21 issues in this group, about 80% may have lost a report. Today the feeder
  drops unusual pages only after the Haiku screen has confirmed a local report on a usual page.
- **Rules too strict on readable OCR** (4): a singular "Market" heading (Ashtabula, South Auburn, Canton); a
  heading not in the expected form, or grocery words in a price list (Jackson); line merging across columns
  (Painesville).
- **OCR beyond repair** (1): Loup City, and Lincoln and Grand Island, which are also German.

### What it implies at scale
- Auto-finished share in the snapshot: 318 of 844 issues (37.7%).
- 37.7% x 37.5% = **about 14% of all screened issues (8.6-20%) are issues with a local report that the queue closed
  unread.**
- Part 1 found local reports in 280 of 474 labelled reads, about 311 of the 526 reads. Against that, about 119 lost
  issues means **about 28% (19-36%) of all issues with a local market report are lost** at the auto-finish step.
- What this means for the panel:
  - The monthly sample opens the month's next issue after a "no local" finish, so some of these months still get
    prices from a later read, at the cost of that extra read.
  - A wrongly auto-finished screen-sample issue can push a whole paper-decade to "later".
  - Papers not in English (9 of the 40 issues: German, Danish, Norwegian) are hit hardest: 6 of their 9 issues had
    a local report the screen missed.

### Would a cheap OCR rule change have caught them? (replay on the ALTO alone, no model cost)
Each rule was run on the 40 issues' ALTO, with `locate.candidates()` as in production and a changed filter.

| rule | of the 15 misses caught | issues flagged (of 40) | of the 25 without a local report, flagged |
|---|---|---|---|
| production code today (prelocate on fresh ALTO) | 3 (the page-filter cases only) | 5 | 1 |
| market word anywhere in a short first line | 4 | 10 | 2 |
| 5+ distinct staples pass despite grocery words | 4 | 6 | 1 |
| German / Danish staples | 3 | 5 | 1 |
| **heading rule**: a short line with Market/Markets/Markt/Marked/Prices Current/Corrected, then 3+ lines ending in a figure and 1+ staple (English or German/Danish) | **8** | 11 | 2 |

- The heading rule catches 5 misses the current code does not: Ashtabula, Jackson, South Auburn, New Bremen/Minster
  and Canton. It also catches the 3 page-filter cases, which the current code already flags.
- On this sample it would send 11 of 40 auto-finished issues to a reader instead of 5. Only 2 of those would have
  no local report.
- It was tuned on these same 40 issues, so it needs checking on other issues before use. It does not touch the
  remaining 7:
  - 5 are German or Danish with garbled OCR, plus Loup City, where the OCR is beyond repair.
  - Painesville needs a fix in `locate.lines()` (rows merged across columns).
- **For papers with poor OCR or in German or Danish, the real fix is not a regex.** Since 2026-12-08 the feeder
  sends every issue through the Haiku page screen (`haiku_screen.py`, about $0.002 a page). Foreign-language papers
  skip the keyword screen and have all their pages screened. That is the right tool for these misses. This test
  does not measure how well it does on them.

### Recommendation
- Do not treat a pre-2026-12-08 "0 regions: nothing to read" finish as "no local market". The basic screen missed a
  local report in about a third of the issues it closed (37.5%, 23-54%).
- **Re-open the issues finished that way (318 in this snapshot, finished 2026-12-06/07) and put them through the
  current feeder.** The Haiku page screen costs about $0.01 for a 4-page issue, so this is about $3 of screening
  for the 318, plus reads for the roughly 120 with a local report.
- Then measure the current pipeline the same way: draw 40 issues that the Haiku screen finished unread and run this
  script on them. This test says nothing about the Haiku screen's own miss rate.
- The heading rule above is a cheap extra for English papers with readable OCR. Test it on a fresh sample first.
- Caveats:
  - Opus read each issue once. Its own misses are not measured, so the true miss rate can only be higher.
  - The interval is wide (n = 40).

### Follow-up: the auto-finished issues requeued (2026-12-11)
- `scripts/markets/autofinish_requeue.py list` rebuilt the 318 from snapshot 0dc8ca2e with the same rule. It then
  checked each one against the live queue (queue-state 6bcece2c92). Results are in
  `data/markets/rescreen/requeue_autofinish.txt`:
  - 288 are still finished unread with no second reading. They are queued as rescue re-reads (`<id>_R`, `"reread":
    "rescue"`, the crop requeue's mechanism) through the current feeder: Haiku page screen, distant filter, then the
    single-shot reader. A re-read with local rows replaces the first reading in the panel. The first reading's done
    record is kept.
  - 30 already have a finished second reading, so they are not requeued (there is no task id for a third reading).
    - 9 of those were read properly.
    - 21 second readings were themselves finished unread on the OCR alone (2026-12-07), or had no screen verdict.
      Two of them are audit misses with a local report: Painesville 1871-08-26 and Loup City 1892-06-17. Reaching
      these would take a new mechanism for a third reading.
- German and Danish papers: the feeder already skips the keyword screen for any paper whose LoC record lists a
  non-English language. Haiku screens every page, and its verdict alone decides.
  - 59 of the 288 are such papers: German 44, Norwegian 10, Danish 5. 5 of the 6 German and Danish misses are among
    them; the sixth, Staats-Anzeiger 1885-08-20, already has a proper second reading (26 items).
  - Check: Haiku was run (`haiku_screen.py --pages`, $0.011) on the report page of each of the 6 German and Danish
    misses (Westbote 1870 and 1892, Staats-Anzeiger, Stern, Stjernen, Grand Island Anzeiger). It called all 6 "both"
    (local and distant) with high confidence. So the screen would not close these issues unread, and they get no
    special path.
  - The check covers only these 6 known-positive pages. How often Haiku misses on foreign-language papers in general
    is still unmeasured.
- The heading rule was not applied.
