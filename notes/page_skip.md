# Page skip: when the first flagged page has a local report, can the reader skip the others? (2026-12-09)

**Owner's question.** Say an issue has market regions on two or more pages, and the first page we read clearly holds a
LOCAL market report. Could we skip reading the other flagged pages? How much would that save, and what would we lose?

**Short answer.** It saves very little now, and the setting is built but left **OFF**.

- The Haiku page screen (on since 2026-12-08) already drops pages it calls none or distant. Only **13.5%** of flagged
  issues still send images from more than one page, and the pages after the first hold only **11-13% of image tokens**.
  That is the ceiling for any skip rule.
- The single-shot reader sends every image in ONE call, so it cannot "stop after page 1". A skip needs either a
  pre-read signal (decide before reading) or a second call (read page 1 alone, then the rest if needed). The second
  call costs a fixed ~4.8k tokens each time.
- The best safe rule saves **about 1.4% of reading tokens** and speeds up **5.5% of issues**. It loses **0.39% of
  local price rows** and **0.15% of local issue x commodity cells**. The rule: two-stage read only when Haiku called a
  page local; read that page first; skip the rest if its reading has a home/nearby report with at least 8 products.
- Most of what it loses is a **second local report**: a nearby town's market that the paper prints on another page
  (Hillsboro, Ohio prints Greenfield, Leesburg, Lynchburg and New Lexington markets), or a wholesale/store-goods
  report next to the produce report (Butte).

Recommendation: **leave it off**. The saving is about the size of the noise in the token meter. The loss falls on
exactly what the panel wants: extra local places and store-goods series. If cost ever matters more than those cells,
switch it on with `MARKET_PAGE_SKIP=1` (threshold `MARKET_PAGE_SKIP_MIN_PRODUCTS`, default 8). Do not use a
pre-read-only rule ("drop the other pages when Haiku calls a page local"). It saves 6.4%, but it loses all local
prices in 39 Haiku-era issues, because Haiku's local page sometimes holds no local prices.

## 1. The flow (what decides which pages a reader sees, and what an image costs)

- **Flagging.** `scripts/markets/loc_prep.py` / `bulk_prelocate.py` run `prelocate.page_regions` (prelocate.py:56)
  on each page's ALTO OCR. `locate.candidates` (locate.py) finds runs of lines with commodity words and prices, plus
  market headings. Those become padded regions with `page_seq`, `box`, `ocr_hint` and `distant_hint`, stored in
  `data/markets/bulk_regions/<batch>.jsonl.gz`. The regions carry no score; the page summary carries `candidates`
  (the number of OCR candidates).
- **Filters in the feeder** (`scripts/markets/feeder.py` `fill` → `pre`, lines 937-981): `page_filter` (off),
  `spot_filter` (off), `distant_filter` (on; drops big-city headings, with a local override), then `screen_filter`
  (feeder.py:860). The last one is the Haiku page screen: `haiku_screen.merge` (haiku_screen.py:213) drops OCR regions
  on pages Haiku calls none/distant, unless there is a strong local cue, and adds quarter regions plus an overview on
  local pages the OCR missed. The result is `regions.json`.
- **Images.** `prefetch_zooms.prefetch` (feeder.py:978 → prefetch_zooms.py:177) turns regions into zooms with
  `plan` (prefetch_zooms.py:116). Plan merges boxes on a page and cuts zooms longer than `TILE_MAX` 0.5 of the page
  into overlapping tiles. Each zoom is the page box at native size, capped at `MAX_PX` 2000 px
  (scripts/ads/fetch_page_tiles.py:25), then saved at `SCALE` 0.75, so at most 1500 px. Pages without OCR, or found
  only by Haiku, also get a 1600 px overview, also scaled by 0.75. On average a flagged page gets 1.36 images (3.0 in
  Haiku-era issues, because of Haiku's quarter regions and overview) and an issue gets 2.3.
- **Reading.** `scripts/lanes.py` runs `single_reader.py lane`. `content` (single_reader.py:76 on main) puts every
  image in one user message, and `read_single` (:339) makes ONE call, plus a re-read if a zoom is cut off and one retry
  on a bad format. There is no page-by-page reading.
- **Cost.** Claude bills an image at about w×h/750 tokens after fitting it in about 1.15 MP. So cost grows with zoom
  area up to about 1,500 tokens per image. I fitted the Sonnet single-shot readings that report tokens (1,444 done
  records of `lanes.py claude`, 2026-12-09) and got **tokens ≈ 4,800 + 1.75 × (estimated image tokens)**. That is
  about 2,600 tokens per image plus about 4,100 per call. Median tokens by pages flagged: 6.3k (1 page), 9.4k (2),
  14.8k (3), 25k (4+). The intercept is what a second call costs.

## 2. Data and method

- **Data.** Every first reading (not `_R` check re-reads) in `queue-state:results/market_local` (commit 50c398ce,
  2026-12-08 23:55), with its `regions.json`. That is 27,786 issues with images, 25,439 in schema v1 and 2,347 in v2,
  and 379,989 price rows.
- **Extraction.** `scripts/markets/page_skip.py extract` writes one line per (issue, flagged page) to
  `output/page_skip/pages.csv.gz`. Each line has the page's images and estimated image tokens, its pre-read signals
  (OCR candidates, region area, Haiku local verdict, strong local cue from `distant_filter.STRONG_CUE`), and what the
  reading found there: local rows, products, places and groups, non-local rows and wire reports.
- **Definitions.** "Local" means the report's place resolves to tier **home or nearby**
  (`market_place_lookup.resolve`). A **cell** is issue × product (`commodities.classify_name`). Products are grouped
  as follows:

  | Group | Includes |
  |---|---|
  | grain | grain, mill products, feed, seeds |
  | livestock | livestock, meat, hides and wool |
  | produce | produce, dairy, poultry |
  | store goods | groceries, fuel and building, other |

- **Simulation.** `page_skip.py simulate` tries every pair of ordering × rule, for all issues and for the **Haiku-era**
  subset (issues that went through the Haiku screen, which is the current pipeline). The tables are
  `output/page_skip/{all,haiku,no_haiku}/rules.csv` and `later_pages.csv`, plus `output/page_skip/summary.csv`.
- **Assumption.** A page read alone yields the same rows it yielded inside the whole-issue reading.

## 3. How much is there to save

| | all issues | Haiku-era (current pipeline) |
|---|---|---|
| issues with images | 27,786 | 3,021 |
| issues with images on ≥2 pages | 8,175 (29.4%) | 408 (13.5%) |
| share of image tokens in those issues | 50.9% | 21.7% |
| image tokens on pages after the first (page order) | 35.0% | 13.0% |
| … if the Haiku-local page is read first | 32.9% | 11.4% |
| multi-page issues with any local report | 49.6% | 70.3% |
| … whose first page (page order) is local | 21.7% | 34.3% |
| … whose first page is local, Haiku-local page first | 28.4% | 60.5% |

Before the Haiku screen, multi-page issues were mostly pages with wire tables or nothing. Those had to be read anyway
to learn that, so no "first page is local" rule could skip them. The screen has since removed most of them.

**What later pages hold, when the first page has a local report** (Haiku-era, Haiku-local page first, 247 issues;
`haiku/later_pages.csv`):

| What the later pages hold | Issues | Share |
|---|---|---|
| nothing | 124 | 50% |
| only wire reports of the big exchanges | 66 | 27% |
| only non-local (regional/terminal) reports | 4 | 2% |
| more local rows | 53 | 21% |

The 53 issues with more local rows break down as follows (one issue can fall in more than one line):

| Detail of the 53 issues | Issues |
|---|---|
| new products not on page 1 | 39 |
| a different local place (another town's market) | 25 |
| a second local report of the same place (e.g. livestock or grain on another page) | 28 |
| only duplicates of page 1's products | 13 |
| a commodity group page 1 lacks | 19 |

Across all issues and in page order (1,778 issues), the picture is similar: 47% nothing, 38% wire, 13% more local rows.

## 4. Rules: savings against losses

The rules below are for Haiku-era issues, with the Haiku-local page read first
(`output/page_skip/haiku/rules.csv`, order `haiku_local_then_candidates`).

Rule types:
- **pre:** decided before reading, from the screen signals. One call, as now.
- **two-stage:** read the first page alone; read the rest only if the rule fails.
- **gate:** two-stage only when Haiku called the first page local; other issues get one call.

In the table, "net tokens" is image tokens saved minus the cost of second calls. "Sped" is the share of issues sped up.

| rule | sped | image tok saved | net tokens | 2nd calls | rows lost | cells lost | grain | livestock | produce | store goods | issues losing all local |
|---|---|---|---|---|---|---|---|---|---|---|---|
| pre: Haiku-local page only | 10.4% | 9.8% | 6.4% | 0 | 2.64% | 1.54% | 1.40 | 1.40 | 1.80 | 1.38 | **39** |
| pre: strong local cue | 0.6% | 0.6% | 0.4% | 0 | 0.28% | 0.24% | 0.23 | 0.24 | 0.31 | 0.03 | 3 |
| two-stage, ≥1 local row (ungated) | 8.2% | 7.2% | 2.9% | 5.3% | 0.90% | 0.59% | 0.51 | 0.60 | 0.75 | 0.26 | 1 |
| gate, ≥1 local row | 8.2% | 7.2% | **4.0%** | 2.2% | 0.90% | 0.59% | 0.51 | 0.60 | 0.75 | 0.26 | 1 |
| gate, ≥5 local products | 6.5% | 5.6% | 2.3% | 3.9% | 0.61% | 0.34% | 0.22 | 0.38 | 0.44 | 0.26 | 0 |
| gate, ≥10 local rows | 5.4% | 4.5% | 1.3% | 5.0% | 0.50% | 0.26% | 0.30 | 0.26 | 0.27 | 0.16 | 0 |
| **gate, ≥8 local products** (built) | 5.5% | 4.7% | **1.4%** | 4.9% | **0.39%** | **0.15%** | 0.15 | 0.20 | 0.11 | 0.16 | 0 |
| gate, home report & ≥8 products | 5.3% | 4.4% | 1.2% | 5.1% | 0.25% | 0.11% | 0.12 | 0.12 | 0.08 | 0.13 | 0 |
| gate, home report & ≥10 rows | 5.2% | 4.1% | 0.9% | 5.2% | 0.28% | 0.13% | 0.18 | 0.12 | 0.09 | 0.13 | 0 |

(The grain, livestock, produce and store-goods columns are % of that group's local cells lost.)

**In counts**, for the built rule: 49 of 33,066 Haiku-era local cells are lost. By group that is grain 16,
livestock 15, produce 13 and store goods 5. These cells sit in 19 issues, and 13 of those issues lose a local place.

**Ordering.** Which page is read first matters more than the threshold. These figures are for the built rule
(gate, ≥8 products) in Haiku-era issues:

| order | issues sped | net tokens | cells lost |
|---|---|---|---|
| Haiku-local page, then strong cue, then OCR candidates (built) | 5.5% | 1.4% | 0.15% |
| most OCR candidates | 3.3% | 1.0% | 0.15% |
| page order | 2.9% | 0.3% | 0.20% |
| largest region / most images | 4.1% / 3.7% | −0.0% / −0.1% | 0.30% / 0.27% |
| last page first | 3.1% | 0.4% | 0.37% |
| oracle (page with most local rows) | 6.3% | 2.2% | 0.17% |

**Ungated two-stage rules lose money** over all issues (−7% to −10% net in page order). Most multi-page issues fail
the rule and pay for a second call. With the Haiku gate they make up only 0.4-0.5% of issues.

"Definitely local" was tried several ways: ≥1, 5, 10, 20 or 30 local rows; ≥3, 5, 8, 12 or 16 products; a home-tier
report with ≥1, 5, 10 or 20 rows; a home report with ≥5, 8 or 12 products; ≥2, 3 or 4 commodity groups. Stricter
tests lose fewer cells but skip less, and the second calls then cost more than the skip saves. Every rule × order
row is in the CSVs.

## 5. Live check on page images (22 issues)

I took 22 Haiku-era issues with exactly two flagged pages where the built rule fires, from the 112 such issues: 8 with
local rows on the skipped page, 6 with wire only, 8 with nothing. For each, I fetched the skipped page's zooms with the
repo's rate-limited fetcher (`fetch_page_tiles.py --zoom`, honest User-Agent, `loc_rate`). I looked at 14 of them; see
`output/page_skip/live_check.csv`.

- **Nothing (8 of 8 looked at):** news, ads, a crop report without prices, front pages (Haiku overviews). One state
  news column quoted "Prices of Things in Elk County", another county's prices. There were no local markets.
- **Wire (2 looked at):** Cincinnati / New York / Chicago tables only, as read.
- **Local (3 looked at):** these confirm the losses are real local data:
  - the Greenfield Market (a nearby town) on page 5 of the Hillsboro paper;
  - a separate BUTTE WHOLESALE QUOTATIONS report of store goods (sugar, coffee, soap, tobacco, flour) on page 8 of the
    Butte paper, which page 5's produce report lacks;
  - a 1-row correspondent item ("potatoes 80c") in Alma.

  Six of the eight "local" sample issues come from one paper (sn85038158, Hillsboro), which prints its neighbours'
  markets on another page.

## 6. Implementation (on branch claude/page-skip, OFF by default; not merged)

- `scripts/markets/page_skip.py` holds the rule:
  - `first_page(zooms, regions)` returns the page to read alone, or None. It needs images on ≥2 pages and a
    Haiku-local page; pages are ordered Haiku-local, then strong local cue, then OCR candidates.
  - `local_products(reading, lccn)` returns the products in home/nearby reports.
  - `definitely_local(...)` applies the product threshold.
  - `merge_readings(a, b)` combines the two partial readings.
- `MARKET_PAGE_SKIP=1` turns it on, and `MARKET_PAGE_SKIP_MIN_PRODUCTS` (default 8) sets the threshold.
- `scripts/markets/single_reader.py`: `read_issue` wraps `read_single`, and `one_issue` calls it.
  - With the setting on and a gate page, the reader reads that page's zooms alone.
  - If the rule holds, it writes `issue.tsv` with a note ("page skip: page 5 read first; pages 1 not read …") and
    rewrites `zooms.json` to the images actually shown. `feeder.py finish` repairs page numbers against that file, and
    `pages_checked` names only the pages read.
  - Otherwise it reads the other pages in a second call, merges the two readings and lists both pages' images.
  - If the first call fails, it reads the whole issue as before.
  - The lane log shows `page-skip(first N, skipped [...])`.
- Why the reader and not the feeder? The feeder only has pre-read signals. The pre-read rule is the one that loses
  whole local reports.
- One gap: the second stage still uses images pre-fetched for every page. So the feeder's loc.gov fetches are not
  reduced, only the model's tokens and time.
- Tests: `scripts/tests/test_page_skip.py` (8 tests). They cover: off by default; the first-page choice; skip when
  definitely local; a second call and merge when not; the threshold setting; no Haiku-local page means one call; a
  Chicago report does not count as local; the merge. `scripts/tests/test_codex_single.py` still passes.

## 7. Caveats

- The token model is a linear fit on 1,444 Sonnet single-shot issues, and the image-token estimate assumes 5,600 × 7,600
  px pages. The ratios between rules are sturdier than the levels.
- Reading a page alone may not give the same rows as reading it with the other pages. A model may also read page 1
  better or worse without the context of the other pages. This was not tested with live model calls.
- The Haiku-era subset is small: 408 multi-page issues, mostly KS, NE, IA, OH and MI. The losses are concentrated in a
  few papers that print several local markets on different pages.

Reproduce:

```
python3 -I scripts/markets/page_skip.py extract --results QUEUE/results/market_local --done QUEUE/done --out output/page_skip/pages.csv.gz
python3 -I scripts/markets/page_skip.py simulate --pages output/page_skip/pages.csv.gz --outdir output/page_skip/haiku --subset haiku
```

The `simulate` step also takes `--subset all` and `--subset no_haiku`.
