# ads_page reader: current procedure vs fully optimized, measured (2026-12-07)

Question: what would reading every ad price on every Chronicling America page 1870-1922 cost with fully optimized
readers, against the current way? Everything below was run, not estimated, except the extrapolation in the last section.

## Set-up
- **Pages (10)**, finished `ads_page` readings from the queue (`~/.newspaper-queue/results/ads_page/`), 5 papers,
  1870-1915, 8-62 ads a page (mean 27.2 ads, 30.7 priced items):
  sn84026822 1870-08-04 s02, sn84026836 1872-03-12 s03, sn84026837 1872-05-01 s02, sn84020594 1872-02-16 s01,
  sn85042354 1900-04-02 s04, 1905-04-01 s08, 1910-07-01 s15 and s16 (both have a Claude replicate, `_R`),
  1910-10-01 s04, 1915-01-01 s08. List: `work/cost_tests/ads/prefetch/ref_tasks.json`.
- **Images** fetched once (`scripts/ads/fetch_page_tiles.py`, through `scripts/loc_rate.py`): overview + 6-12 tiles a
  page; every variant got copies, so readers fetched only the zooms they asked for.
- **Reader**: headless `claude -p`, Opus 5.5, effort medium, `--output-format stream-json`; $ = Claude Code's
  `total_cost_usd` (API list price). Harness: `scripts/experiments/ads_reader_cost.py` (setup / run / stats / score).
  Logs, prompts, outputs: `work/cost_tests/ads/<variant>/`.
- **Scoring** (`ads_reader_cost.py score`, written for this test; `scripts/models/compare_ads_page.py` needs its own
  hand-box set): ads matched one-to-one by box (either centre inside the other box, best IoU first); priced items
  matched by equal `price_cents` plus fuzzy item text; unmatched pairs with the same item text are "differ" or
  "decimal" (x10/x100). The reference is one earlier Claude reading, so agreement, not truth. **Reader-vs-reader
  floor** (original vs `_R` replicate, 2 pages): ads 70/70, prices 89/93 (96%).

## Variants
- **base** = the current worker procedure: prompt as a coordinator writes it (follow `work/types/ads_page.md` steps
  A-E for one page; page already fetched), `--agent scan-worker`, project settings, the worker reads the 20 KB
  instructions, opens images, fetches zooms, writes the JSON records itself and runs the validator. 1-hour cache
  (Claude Code default). One page per call. Not counted: the coordinator session that production also runs.
- **opt** = all eight winners from market_local: tiles pre-fetched; compact rules inline (~2.3k tokens, no file reads);
  overview + all tiles opened in one turn; minimal reader (`--system-prompt` replaced, tools Read, Write, Bash only for
  the zoom fetch, `--setting-sources ""`, strict MCP, no slash commands, cwd outside the repo); tab-separated output
  converted to `ads_page/v2` by script (all 10 pages pass `validate_page.py`); `FORCE_PROMPT_CACHING_5M=1`.
- **opt75** = opt with tiles downscaled to 75%.  **opt2** = opt with 2 pages per call.

| variant | $/page | turns/page | tokens sent/page | cache write/page | output/page | wall s/page | ads matched (of 272) | ads missed / extra | prices matched (of 307) | price missed / extra / differ / decimal |
|---|---|---|---|---|---|---|---|---|---|---|
| base (current) | **2.13** | 16.2 | 1,095,116 | 116,713 | 50,129 | 391 | 262 (96%) | 10 / 6 | 296 (96%) | 11 / 10 / 0 / 0 |
| opt | 0.65 | 4.2 | 201,703 | 66,187 | 14,815 | 129 | 255 (94%) | 17 / 13 | 295 (96%) | 12 / 11 / 0 / 0 |
| **opt75** | **0.55** | 4.0 | 130,192 | 47,842 | 14,614 | 115 | 260 (96%) | 12 / 9 | 290 (94%) | 15 / 13 / 2 / 0 |
| opt2 (2 pages/call) | 0.67 | 2.1 | 172,762 | 65,512 | 15,897 | 124 | 263 (97%) | 9 / 5 | 291 (95%) | 16 / 15 / 0 / 0 |

Notes:
- Base with only `FORCE_PROMPT_CACHING_5M=1` added would cost about $1.78/page (its 117k cache-write tokens at 5-minute
  instead of 1-hour price).
- Base made 15 refused tool calls (cd/heredoc/loops) and one page's writes were refused once (worker `cd`'d out of the
  repo, so the relative Write rule stopped matching); that page was re-run and the re-run is in the table (the failed
  run cost $1.41, `work/cost_tests/ads/base/logs_failed/`).
- Accuracy differences between variants (a few ads or prices on 300) are within one-run noise; most of every variant's
  misses are on one dense 1872 page (sn84026836 s03: 85-86% of prices for all variants). No variant made a decimal error.
- Where the optimized reader's money goes (opt75): output $0.29 (mostly the verbatim `full_text`), cache writes $0.24
  (images), cache reads $0.02. **Batching 2 pages saves nothing**: the per-call prompt is small next to the images and
  output, which are paid per page anyway.
- Cost grows with ads on the page (fit over the 10 pages): base $1.23 + $0.033/ad; opt $0.43 + $0.008/ad;
  opt75 $0.35 + $0.007/ad. At 12.5 ads/page (random 1900-1922 pages, `output/ads_page_test`): base $1.65, opt75 $0.44.
- Prices found: 30.6 priced items per page on this set, the same for all variants (reference 30.7).

## Extrapolation to every page 1870-1922
Pages (`tasks/sources/index_all_ca_1850_1922.tsv.gz`, sum of `n_pages`): **17,147,649** pages in 2,353,952 issues;
5,454,678 in 1870-1899, 11,692,971 in 1900-1922.

Ad density is the main uncertainty. Random 1900-1922 pages hold about 12.5 ad records (8 pilot pages) and queue
pages from 1900-1915 average 14.1; the queue's 1870s pages (dense Delaware 4-page papers) average 57. Central
assumption: 14 ads/page for 1900-1922, 30 for 1870-1899; low = 12.5 everywhere; high = 37.5 everywhere (the queue average).

| reader | $ per page (central) | total, central | low - high |
|---|---|---|---|
| current procedure (base, 1-hour cache, no coordinator) | 1.70 (1900-22) / 2.23 (1870-99) | **$32 M** | $28 M - $42 M |
| current procedure + 5-minute cache only | about 1.4-1.9 | about $27 M | |
| opt | 0.55 / 0.68 | $10.1 M | $9.2 M - $12.7 M |
| **opt75 (fully optimized)** | 0.45 / 0.57 | **$8.4 M** | $7.5 M - $10.7 M |

**Weekly-plan usage.** Two ratios: `scripts/estimate.py` (market_local, owner account) 0.041 weekly points per
$0.32 read = 0.128 points per API dollar; this test moved the owner's weekly meter 91% -> 94% for $41.4 of runs
(0.07 points/$, ±1 point of meter rounding, other use on the account included). So:
- opt75: 0.03-0.07 weekly points a page, i.e. **about 1,400-2,600 pages per account-week**; all 17.1 M pages =
  **6,000-11,000 account-weeks** (one plan at 100% for 115-210 years, or ~110-210 accounts for a year).
- current procedure: 0.15-0.27 points a page, about 370-670 pages per account-week; all pages = 22,000-41,000
  account-weeks (plus the coordinator sessions).
- Whether the plan meter discounts 5-minute cache writes as the API price does is not known; if it does not, opt75's
  meter cost is about 10% higher than its dollar ratio suggests.

**Prices.** About 11-19 priced items per page on 1900-1922 pages (pilot 10.8, queue 19.4) and 30-40 on 1870s pages
(queue 39.8): roughly 0.25-0.45 billion prices in all, i.e. about 2-3 cents per price with opt75.

## Verdict
The fully optimized reader (opt75) costs **$0.55 a page against $2.13** for the current procedure (-74%), uses 4 turns
instead of 16 and 1/8 of the tokens sent, runs 3.4x faster, and matched the reference as well (ads 96% vs 96%, prices
94% vs 96%, within noise and at the reader-vs-reader floor of 96%; no decimal errors). Reading every page 1870-1922
would cost about **$8 M (range $7.5-11 M) optimized versus about $32 M ($28-42 M) the current way**: still about
6,000-11,000 account-weeks of plan usage. Batching pages saves nothing for ads; the remaining cost is half output
(verbatim full text) and half images.

## Files
- `scripts/experiments/ads_reader_cost.py`: harness, compact prompt, TSV -> `ads_page/v2` converter, scorer.
- `work/cost_tests/ads/{base,opt,opt75,opt2}/`: logs (`logs/callNN.jsonl`, prompts), outputs, `summary.json`.
- `work/cost_tests/ads/prefetch/`: the 10 pages' params, reference task list, fetched tiles.
