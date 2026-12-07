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
**Skipped.**
- The weekly plan meter (`scripts/queue.py` `limits_probe()`, 2026-12-07 09:28 UTC) read `seven_day` 96% used,
  resetting 2026-12-11 14:00 UTC.
- The rule set for this test was to skip Part 2 at 95% or more, so no model reads were made.
- To run it later: draw a random 40 of the 318 auto-finished issues, stratified by decade and paper, and read every
  page in full (`scripts/models/market_local_test.py`, or `claude -p` with the `prefetch_zooms.py` RULES on Opus).
  The budget is about $8.
