# market_local cost ideas #1, #12, #9, #11: data tests (no model usage)

Run 2026-12-07, ~02:20-02:45 UTC, read-only on the queue, logs and indexes. Scripts in `scripts/experiments/`;
CSV outputs next to this file. Nothing here touches loc.gov (the one dense OCR batch was a copy of the bulk tarball
already on disk; region files came from the project's own Hugging Face dataset).

## #1 Sample issues within each paper

**Data problem first.** The finished model readings can't support this test. There are 340 market_local results
across 72 papers, with at most 8 issues per paper (the screen samples about 4 per paper-decade) and at most 8 in any
paper-year. That makes **0 paper-years** with enough data for a weekly series (`sample_issues.py --from-results`
finds none).

**Stand-in used:** a dense series read from OCR with no model. `nbu_finch_ver01` (the bulk OCR batch, copied from
`work/bulk/` before the feeder deleted it) holds every issue of the *Beatrice Daily Express* (Beatrice, Neb.),
1905-1913: 2,192 issues. The paper prints "Beatrice Grain Markets" / "LOCAL GRAIN MARKET" and, from 1909, "Cash
Produce Market Today". `ocr_local_prices.py` finds those headings, rebuilds the table rows from ALTO coordinates (OCR
splits labels and prices into separate columns), and keeps the first grade quoted for each commodity. Units are
normalised to cents/bu, cents/lb, cents/doz and $/cwt. It also drops implausible values and outliers more than 35%
from the neighbouring median. Result: 2,844 issue-commodity prices (wheat, corn, oats 1906-12; butter and eggs
1909-12). Only about 45-80% of issues yield a price, because OCR misses headings.

Simulation (`sample_issues.py`): sampling is on issues as published, averaged over every phase. Errors are measured
against the full series.

| Daily paper (as published) | issues kept | monthly mean err (mean / p90) | months still covered | annual mean err (mean / p90) | within-year SD err | corr. of monthly means (median / p10) |
|---|---:|---:|---:|---:|---:|---:|
| 1 in 2 | 50% | 1.6% / 3.7% | 95% | 1.4% / 2.7% | 6% | 0.99 / 0.93 |
| 1 in 4 | 25% | 2.4% / 5.7% | 83% | 2.2% / 5.5% | 12% | 0.97 / 0.85 |
| 1 per month | 4% | 4.5% / 10.3% | 39% | 6.4% / 15.4% | 28% | 0.91 / 0.47 |

| Same paper thinned to 1 issue/week (pseudo-weekly) | issues kept | monthly err | months covered | annual err | SD err | corr. |
|---|---:|---:|---:|---:|---:|---:|
| 1 in 2 | 50% | 1.9% / 4.6% | 86% | 1.5% / 3.8% | 4% | 0.98 / 0.82 |
| 1 in 4 | 25% | 3.0% / 7.6% | 64% | 4.0% / 9.2% | 15% | 0.97 / 0.72 |
| 1 per month | 23% | 3.1% / 7.6% | 62% | 4.0% / 7.6% | 18% | 0.97 / 0.66 |

Usable data: 7 paper-years (daily: 25 paper-year-commodity series with at least 20 weekly prices) and 5 paper-years
(pseudo-weekly: 10 series). **This is one paper, one town, mostly grains in 1906-12. Treat it as indicative only.**
The "full" series also carries OCR noise, which inflates the measured errors somewhat. On the other hand, the low
month coverage under "1 per month" is partly an artefact of OCR recall: a model reading would find the table in more
issues.

**Verdict:**
- For **dailies, read 1 issue in 4** (or about 1 a week). Monthly and annual means move by about 2% (p90 under 6%),
  correlation is 0.97, and 83% of months are kept. That cuts daily reads by 75%. Dailies are 43% of the index, so this
  is about **-32% of all market_local reads**, with no town lost.
- 1 in 2 is nearly free on accuracy but saves less.
- For **weeklies, 1 in 2 is acceptable**: errors under 2%, 86% of months kept.
- 1 in 4 or monthly costs a third of the months, gives 4% annual error, and inflates within-year SD error to 15-18%.
  That is too much if seasonality or volatility matters.
- **1 per month is not recommended** for either frequency if monthly series are the goal.
- Before relying on this, re-test on 2-3 weekly papers once dense model readings of a full paper-year exist.

## #12 Narrower scope

`scope_options.py` works from the full index (`work/idx_markets_local.tsv.gz`, 2,046,362 issues, 2,872 papers, 1,394
towns by city+state).

- `ca_titles.json` has no frequency field, so frequency is inferred per paper-year from issue counts: 200 or more a
  year is daily, 80-199 semiweekly, under 80 weekly. Dailies are 884,571 issues (43%) in 2,885 paper-years.
- "Expected" reads apply the paper-decade screen (era_status now: 65 open, 8 closed, 5,647 pending). Pending eras are
  counted at the observed open share (0.89, from only 73 decided eras), and closed eras at 1/50 audit.
- Model reads use 69% of expected reads. The live done records now give 66%; the CSV uses the live value.
- The percentages are robust because the screen barely changes them. The absolute counts depend on how many eras turn
  out open: at a 35% open share, the expected and model-read counts are about 2.5x smaller.

| Option | issues removed | % of issues | model reads removed (69%, 0.89 open) | (at 35% open) | towns lost (of 1,394) | papers lost |
|---|---:|---:|---:|---:|---:|---:|
| Stop at 1900 | 1,178,162 | 57.6% | ~725k | ~290k | 428 | 1,097 |
| Stop at 1915 | 366,141 | 17.9% | ~225k | ~91k | 65 | 242 |
| Drop all dailies | 884,571 | 43.2% | ~544k | ~215k | 9 | 72 |
| Drop dailies only where the town has a weekly that year | 274,392 | 13.4% | ~169k | ~67k | 0 | 12 |
| Stop at 1915 + drop dailies where a same-town weekly exists | 605,097 | 29.6% | ~372k | ~143k | 65 | 257 |

**Verdict:**
- **"Drop dailies where a same-town weekly exists" is free in coverage**: 13% fewer reads, 0 towns lost.
- **Combined with #1's 1-in-4 on the remaining dailies** it beats dropping all dailies: both keep the 9 daily-only
  towns and their weekly-level price signal.
- **Stopping at 1915** costs 65 towns for 18%: worthwhile only if 1916-22 is not needed for the research question.
- **Stopping at 1900** guts coverage (428 towns, mostly the 1900s-1910s papers). Not recommended.

## #9 Idle readers

`lane_idle.py` covers 98 headless lane transcripts: `work/lanes/` plus `work/lanes-archive/{test8-0131,
run24a-014335, run24a-0148}`, of which 39 runs are finished. Each API call is classed by what it did.

| Runs | API calls: poll/wait share | tokens on poll/wait (raw / price-weighted) | poll tokens per issue read | idle lane-hours |
|---|---:|---:|---:|---:|
| run24a-014335 (01:31, after 5e0417eb, before the bulk-OCR/lock fixes) | 33% | 32% / 22% | 213k raw (28k weighted) | 3.7 (24 lane-min/issue) |
| run24a-0148 + work/lanes (01:43 and later, after 6c68489c and 3854e277) | 41% | 39% / 36% | 336-346k raw (~40k weighted) | 28.2 (43 lane-min/issue) |
| All | 39% (460 of 1,167) | 38% / 32% | 319k raw (38k weighted) | 31.7 |

- Each poll re-sends the about 34k-token context as a cache read (the cache survives the 300 s wait: only about 320
  cache-write tokens per poll). So one poll is cheap, but there are about 10 polls per issue read.
- Overall: 840k raw tokens per issue read, of which 38% is polling and 12% overhead (reading rule files, refused
  commands).
- **Idling got worse after the feeder fixes, not better.** The feeder is the bottleneck: the lane log shows "ready 0"
  at almost every 5-minute tick, and the read count rose 22 → 78 in 50 minutes (about 1.1 issues/min).
- **18 reader processes from the 01:43 run are still alive and polling** (started 01:43-01:44, logs in
  `work/lanes-archive/run24a-0148/`). They run alongside the new runs' lanes, so about 48 readers are chasing a
  24-width feed of about 1 issue/min. In that archive, still-open runs spend 49% of calls and 43% of weighted tokens
  on polling. I didn't touch them; whoever owns `lanes.py` should reap orphaned readers on restart.

**Verdict:** worth fixing; it is about a third of reader spend right now.
- Size lanes to the feed rate, not to 24.
- On WAIT, have a reader exit (lanes.py can restart it when `ready > 0`) instead of polling on a 34k context.
- Kill orphaned lanes when lanes.py restarts.
- At about 40k weighted tokens per issue, removing idle polls cuts per-issue cost by about 30-35%.

## #11 Idle windows

`idle_windows.py` uses the meter readings in `~/.newspaper-queue/done/*.json` (recorded since 2026-12-06): 9 accounts
with 2 or more readings.

- One fully used 5-hour window costs about **13 weekly points** (pooled from accounts where both meters rose: 12-15).
  So **about 7.6 saturated 5-hour windows use a whole week**, out of 33.6 in a week.
- Weekly points per model-read issue run 0.08-0.19 for Claude accounts (Ame 0.16, AJAYDAS 0.19, owner 0.08).
- Project work (any task finished) happened in only **1-12 clock hours of the 40-160 hours elapsed** in each
  account's current week.

| Account | weekly used | of week elapsed | pace-projected unused at reset | active h / elapsed h | what nightly 8 h runs add before reset (weekly pts, capped) |
|---|---:|---:|---:|---:|---:|
| AJAYDAS DEVADAS | 24% | 58% | 58 | 1 / 98 | +39 (2 nights) |
| Alexander | 15% | 62% | 76 | 1 / 106 | +42 (2) |
| Ame | 60% | 76% | 21 | 12 / 128 | +20 (1) |
| Claude (owner session) | 88% | 36% | 0 (runs out early) | 6 / 61 | +12 (cap) |
| Lorenzo Ruffino | 85% | 92% | 7 | 3 / 160 | 0 (resets today) |
| Nathan Nguyen | 24% | 58% | 59 | 8 / 105 | +44 (2) |
| Santiago (GPT-6.1) | 6% | 24% | 75 | 3 / 41 | +94 (5) |
| Tyler Brainard | 18% | 33% | 46 | 3 / 59 | +82 (4) |
| davidgringras | 99% | 50% | 0 | 2 / 103 | +1 |

- About **340 weekly points across 9 accounts (about 3.4 accounts' full weeks) would go unused this week** at the
  current pace. At 0.1-0.2 points per read issue, that is roughly 1,700-3,400 model-read issues a week left on the
  table. Caveats: the weekly meter also counts the person's other Claude use, and the projection assumes a linear
  pace.
- `scripts/overnight.py` has never done real work here: its only log is a 00:28 test, 3 runs of 0 minutes.
- An 8-hour night is 1.6 five-hour windows, about 21 weekly points. So 2-5 nights before each account's reset would
  absorb most of the unused allowance (+20 to +94 points each, about 400 points in total before caps). The two
  accounts already at 88-99% (owner, davidgringras) gain nothing.

**Verdict:**
- **The largest lever of the four ideas for throughput.** Most collaborator allowance goes unused because work only
  happens in 1-12 hours a week.
- Overnight runs pay off **only once #9 is fixed and the feed keeps up**. Today one machine's feeder delivers about 1
  issue a minute; 24-48 idle lanes overnight would mostly burn polling tokens.
- Run `overnight.py` with lanes sized to the feeder (`ready > 0`), on accounts below pace.

## Files
- `scripts/experiments/sample_issues.py`, `ocr_local_prices.py` (#1); `scope_options.py` (#12); `lane_idle.py` (#9);
  `idle_windows.py` (#11)
- `output/cost_tests/beatrice_ocr_prices.csv` (the OCR price series), `sample_issues_{daily,pseudoweekly}_{summary,cells}.csv`,
  `scope_options.csv`, `lane_idle.csv`, `idle_windows.csv`
- Not committed or pushed (as instructed). The OCR copy (8 GB) lives only in the session scratchpad.
