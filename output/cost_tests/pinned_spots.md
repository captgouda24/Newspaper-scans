# Pinned spots: send only the region where a paper's local report sits (2026-12-07)

Idea 1: once a paper's local market report has been found in the same place in a few issues, later issues send the
reader only the OCR region at that place, not the distant-market regions. Idea 2 (design only): for papers whose
report says "corrected weekly", read every issue, not one a month.

Everything below comes from finished results on the queue-state branch (commit b8f6ed4e: 995 market_local results, 876
distinct issues after dropping re-reads `_R` of issues that have a first read, 283 of them with a local report, 79
papers). No model was called, nothing was fetched from loc.gov. Code: `scripts/markets/spots.py`
(`replay`, `table`); full numbers: `output/cost_tests/pinned_spots_results.json`.

Reproduce: `git worktree add --detach <dir> origin/queue-state`, then
`python3 -I scripts/markets/spots.py replay --queue <dir> --json output/cost_tests/pinned_spots_results.json`.

## Bottom line

- **A local report is NOT usually in the same place.** It is on the same page in 82% of consecutive read issues of
  a paper (same page count), but in the same spot (centres within 0.10 of the page, or IoU >= 0.3) in only 26%
  (34% when both issues are from the same year). The median distance between the two reports' centres on the same
  page is 0.22 of the page: a different column or a different half of it. Reader boxes are not the cause: 351 of 377
  local reports have their centre inside the zoom of an OCR region the reader was given.
- Only a few papers (6 of 63 with two or more reads) keep the report in one spot with no contradicting read.
- **Replay (no leakage): pinning would have touched 9 of 876 issues, dropped 5 zooms (~4.5k image tokens, ~$0.04)
  and lost 1 of 16 local reports (93.8%, target 99.5%).** With 2 agreeing reads: 10 zooms saved, 1 of 32 lost
  (96.9%). With 4: 2 zooms saved, 0 of 8 lost (too few to show 99.5%).
- **Decision: pinning stays OFF** (`MARKET_PIN_SPOTS` unset). The code is in the feeder behind the flag.
- Distant-only issues are not helped at all: in pinned papers they have no region at the local spot, so the safe
  fallback keeps everything (0 regions dropped in every variant).
- Idea 2: 32 of the 79 papers with a local report print "corrected weekly" (or "corrected every <weekday>"); 99 of the
  283 issues with a local report say so. Reading every issue of those papers in the decades where they print a local
  report means **about 10,200 issues more** than the monthly plan (13,700 in LoC against ~3,500 monthly), about
  **$820 at the current reader cost ($0.080/issue)**, ~340M tokens sent, ~30k loc.gov requests (~8.5 h at 1/s).

## Part A: free analysis

### A1. How stable is the position? (consecutive read issues of a paper with a local report, ordered by date)

Two reports "agree" if they are on the same page and their centres are within 0.10 (page fractions) or IoU >= 0.3.
When an issue has several local reports, the closest pair counts.

| pairs | n | same page | same page relative to last | centre within 0.10 | IoU >= 0.3 | agree (either) | median centre distance, same page |
|---|---|---|---|---|---|---|---|
| all | 204 | 79% | 77% | 24% | 20% | 24% | 0.22 |
| same page count | 183 | 82% | 82% | 25% | 20% | 26% | 0.223 |
| same page count, same year | 65 | 80% | 80% | 34% | 29% | 34% | 0.12 |
| different page count | 21 | 57% | 33% | 14% | 14% | 14% | 0.217 |
| era 1870s | 145 | 83% | 83% | 22% | 17% | 23% | 0.262 |
| era 1880s | 53 | 66% | 62% | 24% | 24% | 24% | 0.182 |
| era 1890s | 6 | 100% | 67% | 67% | 50% | 67% | 0.084 |

- Page counts: when the count changes (21 pairs, e.g. 4 vs 8 pages), the page is the same in 57% of pairs but the page
  counted from the last page is the same in only 33%. Position relative to the last page does not hold in this data,
  so the spot table is keyed by page count and an issue with a different count is never pinned.
- Eras: the 1870s (145 pairs) and 1880s (53) look alike (23-24% agree); the 1890s have 6 pairs only.
- Pairs are sampled issues, often months or years apart (the queue reads about one issue a month). Same-year pairs
  agree a bit more (34%), so weekly neighbours may agree more than this; nothing here measures adjacent weeks.

Per paper (papers with 3 or more consecutive pairs; all 63 are in the JSON):

| lccn | paper | pairs | same page | agree | median centre dist. |
|---|---|---|---|---|---|
| sn84027329 | The Weekly Oskaloosa Herald (Oskaloosa, Iowa) | 9 | 78% | 0% | 0.357 |
| sn87076843 | Perrysburg Journal (Perrysburg, Wood Co., O. [Oh | 8 | 88% | 25% | 0.234 |
| sn82016419 | The Emporia News (Emporia, Kan.) | 8 | 25% | 0% | 0.489 |
| sn84028194 | Northern Ohio Journal (Painesville, Ohio) | 7 | 86% | 57% | 0.098 |
| sn85038115 | The Spirit of Democracy (Woodsfield, Ohio) | 7 | 100% | 14% | 0.147 |
| sn85038229 | The Fremont Weekly Journal (Fremont, Sandusky Co | 6 | 100% | 33% | 0.201 |
| sn88078580 | Ashtabula Telegraph (Ashtabula, Ohio) | 6 | 67% | 17% | 0.265 |
| sn84028490 | The Stark County Democrat (Canton, Ohio) | 6 | 83% | 0% | 0.468 |
| sn84028385 | Western Reserve Chronicle (Warren, Ohio) | 5 | 100% | 100% | 0.012 |
| sn85038222 | The Vinton Record (M'arthur, Vinton County, Ohio | 5 | 100% | 100% | 0.025 |
| sn83035595 | Delaware Gazette (Delaware, Ohio) | 5 | 100% | 40% | 0.108 |
| sn84028296 | Democratic Northwest (Napoleon, Ohio) | 5 | 100% | 40% | 0.151 |
| sn84028271 | The Wellington Enterprise (Wellington, Ohio) | 5 | 100% | 20% | 0.262 |
| sn85038121 | Gallipolis Journal (Gallipolis, Ohio) | 5 | 100% | 0% | 0.342 |
| sn87076794 | The Tiffin Tribune (Tiffin, Ohio) | 5 | 100% | 0% | 0.324 |
| sn83045705 | The Daily Eagle (Wichita, Kan.) | 4 | 100% | 50% | 0.207 |
| sn82015486 | White Cloud Kansas Chief (White Cloud, Kan.) | 4 | 75% | 25% | 0.536 |
| sn83035083 | The Democratic Press (Ravenna, O. [Ohio]) | 4 | 100% | 25% | 0.529 |
| sn83035174 | The States and Union (Ashland, Ohio) | 4 | 100% | 25% | 0.212 |
| sn84024207 | The Lancaster Gazette (Lancaster, Ohio) | 4 | 75% | 25% | 0.12 |
| sn85038158 | The Highland Weekly News (Hillsborough [Hillsbor | 4 | 100% | 25% | 0.326 |
| sn95073194 | The Columbus Journal (Columbus, Neb.) | 4 | 100% | 25% | 0.339 |
| sn84027239 | North Iowa Times (McGregor, Iowa) | 4 | 25% | 0% | 0.426 |
| sn84028272 | The Enterprise (Wellington, Ohio) | 4 | 25% | 0% | 0.182 |
| sn85033611 | The Cass County Republican (Dowagiac, Mich.) | 4 | 100% | 0% | 0.344 |
| sn83025167 | The Iowa Plain Dealer (New Oregon, Howard County | 3 | 100% | 100% | 0.03 |
| 2017270209 | The Farmers' Alliance (Lincoln, Nebraska) | 3 | 67% | 67% | 0.021 |
| sn84028821 | Holmes County Republican (Millersburg, Holmes Co | 3 | 100% | 67% | 0.095 |
| 2017270208 | The Alliance (Lincoln, Nebraska) | 3 | 67% | 33% | 0.64 |
| sn85026034 | The Findlay Jeffersonian (Findlay, Hancock Count | 3 | 100% | 33% | 0.617 |
| sn85026309 | Urbana Union (Urbana, Ohio) | 3 | 100% | 0% | 0.583 |
| sn85026421 | The Lake County Star (Chase, Mich.) | 3 | 67% | 0% | 0.555 |
| sn85032573 | The Wichita City Eagle (Wichita, Kan.) | 3 | 67% | 0% | 0.334 |

Only a handful keep one spot (Western Reserve Chronicle, Vinton Record, Iowa Plain Dealer, Farmers' Alliance,
Northern Ohio Journal); most move the report around the page from issue to issue, which fits hand-set "local"
columns that run wherever the week's copy fits.

"Corrected weekly" papers are no more stable: 18% of their pairs agree, against 34% for the other papers.

### A2. Other flagged regions in issues with a local report

- 283 issues with a local report had 574 regions; 149 of them (53%) also had regions without a local report (distant
  markets or nothing): **244 regions, 43% of the regions in those issues.** That is the most pinning could save:
  ~244 zooms, ~220k image tokens (~900 tokens per pre-fetched zoom at 75%: full-size reader zooms measure ~1,600 by
  w x h / 750) or about $1.7-2 at the cache-write price, over 876 issues.
- Distant-only issues: 124 distinct issues (196 regions). Pinning cannot touch them (see above).
- What replay shows pinning would actually save: 5 zooms (k=3) to 10 (k=2), i.e. 2-4% of that upper bound.

### A3. "Corrected weekly" and similar phrases

Searched heading, date_text, source_text and note of local reports and the OCR hints of all regions for "corrected
weekly", "corrected every/each week", "weekly ... corrected", "corrected every <weekday>" (plus a loose OCR pattern
such as "CORRECTED WXKXT.T"). 33 papers match; 32 in a reader's local report (one, Buchanan County Bulletin, only in an
OCR hint of a store advertisement: not counted below). 99 of 283 issues with a local report carry the phrase.

| lccn | paper | issues with the phrase | where | example |
|---|---|---|---|---|
| sn85038115 | The Spirit of Democracy (Woodsfield, Ohio) | 8 | report:weekly 8 | / SATURDAY, April 9, 1870. / CORRECTED WEEKLY / Under general heading  |
| sn84028296 | Democratic Northwest (Napoleon, Ohio) | 6 | report:weekly 14, ocr_hint:ocr_weekly? 1, ocr_hint:weekly 1 | APOLEON, O., Nov. 24, 1886. / Corrected weekly by A. Bradley. / Apples |
| sn83035595 | Delaware Gazette (Delaware, Ohio) | 5 | report:weekly 7, ocr_hint:weekly 1 | Delaware Retail Market. /  / Corrected weekly by DONAVIN & POTWIN Whol |
| sn87076794 | The Tiffin Tribune (Tiffin, Ohio) | 5 | report:weekly 7, ocr_hint:weekly 6 | TIFFIN MARKETS. /  / CORRECTED WEEKLY BY BUSINESS MEN. / Under COMM |
| sn85038121 | Gallipolis Journal (Gallipolis, Ohio) | 5 | report:weekly 5, ocr_hint:weekly 1 | Wholesale Market. /  / Corrected Weekly by HENKING, ALLEMONG & Co / L |
| sn83035174 | The States and Union (Ashland, Ohio) | 5 | report:weekly 5, ocr_hint:weekly 1 | ASHLAND PRICES CURRENT. / CORRECTED WEEKLY / CORRECTED WEEKLY BY STOFE |
| sn85038158 | The Highland Weekly News (Hillsborough [Hills | 5 | report:weekly 5, ocr_hint:weekly 3 | g Wednesday, Nov. 29, 1871. / Corrected Weekly by Scott & Roads, Whole |
| sn84028271 | The Wellington Enterprise (Wellington, Ohio) | 5 | report:weekly 9, ocr_hint:weekly 1 | Wellington Produce Market. / CORRECTED WEEKLY / CORRECTED WEEKLY BY BA |
| sn85033611 | The Cass County Republican (Dowagiac, Mich.) | 5 | report:weekly 5 | esday Morning, June 28, '76 / Corrected weekly by Cooper & Mosher. / C |
| sn85026309 | Urbana Union (Urbana, Ohio) | 4 | report:weekly 4 | A RETAIL MARKETS. / Carefully corrected every week / CAREFULLY CORRECT |
| sn84027329 | The Weekly Oskaloosa Herald (Oskaloosa, Iowa) | 4 | report:weekly 5, ocr_hint:ocr_weekly? 1 | loosa, Iowa, Jan. 13, 1870. / Corrected weekly by Mattison & Bro., Gro |
| sn84028385 | Western Reserve Chronicle (Warren, Ohio) | 4 | report:weekly 4 | he following are CASH prices, corrected weekly by Howe, Savage & Smith |
| sn87076843 | Perrysburg Journal (Perrysburg, Wood Co., O.  | 4 | report:weekly 4, ocr_hint:weekly 4 | RYSBURG, November 23, 1871. / CORRECTED WEEKLY BY GILBERT BEACH AND JA |
| sn84024207 | The Lancaster Gazette (Lancaster, Ohio) | 3 | report:weekly 3, ocr_hint:ocr_weekly? 1, ocr_hint:weekly 1 | Lancaster Retail Market. / Corrected weekly / Corrected weekly by Butl |
| sn85038238 | Wyandot County Republican (Upper Sandusky, Oh | 3 | report:weekly 3, ocr_hint:weekly 2 | Markets. /  / CORRECTED WEEKLY BY PURVIANCE BARTLET / Corn s |
| sn82015854 | Knoxville Journal (Knoxville, Iowa) | 3 | report:weekly 3 | Knoxville Market. /  / CORRECTED WEEKLY BY J. G. BOCKAFELLOW, GROCER. |
| sn85026421 | The Lake County Star (Chase, Mich.) | 3 | report:weekly 3 | win, Mich., Dec. 26, 1878. / (Corrected, weekly.) / Units printed as d |
| sn85038161 | The News-Herald (Hillsboro, Highland Co., Ohi | 3 | report:weekly 3, ocr_hint:weekly 2 | ARKETS. / Tuesday, Dec. 28. / Corrected Weekly by H. Roads & Co., Whol |
| sn85038180 | The Jackson Standard (Jackson C.H., Ohio) | 2 | report:weekly 2, ocr_hint:weekly 1 | OMMERCIAL. JACKSON MARKETS. / Corrected weekly / CORRECTED WEEKLY BY R |
| sn85038088 | The Somerset Press (Somerset, Ohio) | 2 | report:weekly 2 | MARKET REPORT. /  / CORRECTED WEEKLY BY A. R. YOST. / Local: A. R. |
| sn84020109 | Nebraska Advertiser (Brownville, Nemaha Count | 2 | report:weekly 2 | ealer; STREET MARKET—PRODUCE: Corrected weekly by H. C. Lett, dealer i |
| sn85033637 | The Hillsdale Standard (Hillsdale, Mich.) | 2 | report:weekly 2 | MARKETS. / Corrected every Monday ... HILLSDALE, Aug. 22, 18 |
| 2010270502 | Lincoln County Tribune (North Platte, Neb.) | 2 | report:weekly 3, ocr_hint:ocr_weekly? 1 | NORTH PLATTE MARKETS. / Corrected weekly /  / Selling price. |
| sn85026241 | Belmont Chronicle (St. Clairsville, Ohio) | 1 | report:weekly 1 | / WHEELING, April 12, 187? / Corrected every Wednesday morning by a le |
| sn82016419 | The Emporia News (Emporia, Kan.) | 1 | report:weekly 1 | EMPORIA MARKETS. / Corrected weekly. /  / Report also has Emporia |
| sn84027186 | Buchanan County Bulletin (Independence, Iowa) | 1 | ocr_hint:weekly 1 | CORRECTED WEEKLY. Examine these Goods, Compare |
| sn83040340 | The Iola Register (Iola, Allen County, Kansas | 1 | report:weekly 1 | IOLA MARKET REPORTS. / corrected every Friday morning at 11 o'clock /  |
| sn2003060105 | The Owosso Times (Owosso, Mich.) | 1 | report:weekly 1 | OWOSSO CITY MARKET. / CORRECTED WEEKLY /  / |
| sn2006060001 | Weekly Expositor (Brockway Centre, Mich.) | 1 | report:weekly 1, ocr_hint:weekly 1 | KWAY CENTRE MARKET. / Reports corrected every Wednesday / Reports corr |
| sn94056415 | The McCook Tribune (McCook, Neb.) | 1 | report:weekly 1 | McCOOK GRAIN MARKET. / Corrected every Thursday morning. /  / |
| sn96076998 | Crawford Avalanche (Grayling, Mich.) | 1 | report:weekly 1 | Hanson & Co's. Price List / (Corrected Weekly.) / Salling, Hanson & Co |
| 2018270201 | The Sioux County Journal (Harrison, Nebraska) | 1 | report:weekly 1, ocr_hint:weekly 1 | HARRISON MARKET. / Corrected every Thursday. /  / |
| sn96077385 | The Times (Owosso, Mich.) | 1 | report:weekly 1, ocr_hint:weekly 1 | Owosso Markets. / CORRECTED EVERY FRIDAY MORNING. /  / One digit in |

## Part B: pinned spot, validated by replay

### The spot table (`scripts/markets/spots.py`)

- A spot is (paper, page count, page_seq, boxes). It exists only when at least `MIN_AGREE` (3) issues of that paper
  with that page count had a local report, and **every** one of them has a local report that agrees with the first
  (same page; centre within 0.10 or IoU >= 0.3). One contradicting read and that paper/page count is never pinned.
  The boxes are all those issues' local-report boxes on that page; pages where they also printed local reports keep
  all their regions.
- Where it lives: it is **not stored**. The feeder already reads the queue worktree's results to learn a paper's usual
  pages (cached 10 minutes); the spot table is derived the same way (`spots.table(spots.load(queue_dir))`). A stored
  table on main would go stale between commits (and every refresh would be a code commit that the exact-code guard
  makes everyone pull); one on queue-state would need a writer and could disagree with the results it came from.
  `spots.py table` prints the current table; a snapshot is in the results JSON (`spot_table_now`, 6 papers).

### Feeder change (`scripts/markets/feeder.py`, flag OFF)

- `PIN_SPOTS = os.environ.get("MARKET_PIN_SPOTS", "0") == "1"`; `spot_filter()` runs right after the usual-page
  filter in `pre()`.
- With a spot: keep the OCR candidate regions that overlap a spot box (grown by 0.03); if none does, keep ALL regions
  (fallback, marked `"pin": {"fallback": ...}` in regions.json). Pages without OCR are still sent as overviews.
  Different page count: no spot, no pinning. 1 issue in 10 (the existing audit hash) is never pinned.

### Replay (each issue filtered with spots learned only from issues finished before it, by done_at)

"Seen" = the report's box touches a padded zoom of a kept region (or lies on a page sent whole). Of 377 local reports,
368 were seen with all regions; the replay counts only those.

| variant | papers pinned (end) | issues pinned | regions | dropped | fallbacks | local reports kept | rows lost | distant-only issues / dropped |
|---|---|---|---|---|---|---|---|---|
| box, 2 agreeing reads | 10 | 25 | 43 | 10 | 12 | 31/32 (96.9%) | 1 | 3 / 0 |
| **box, 3 agreeing reads (default)** | 6 | 9 | 16 | 5 | 2 | 15/16 (93.8%) | 1 | 0 / 0 |
| box, 4 agreeing reads | 3 | 5 | 8 | 2 | 1 | 8/8 (100%) | 0 | 0 / 0 |
| column (same column, any height), 2 | 15 | 42 | 73 | 14 | 17 | 42/43 (97.7%) | 1 | 7 / 0 |
| column, 3 | 6 | 13 | 22 | 1 | 3 | 20/21 (95.2%) | 1 | 0 / 0 |
| box, 2 or 3, drop only regions whose OCR hint names a distant city | 10 / 6 | 25 / 9 | 43 / 16 | 1 / 1 | 12 / 2 | 32/32, 16/16 | 0 | 3 / 0 |

Tokens saved: ~900 image tokens per dropped zoom (plus a few dozen output tokens for the distant report it no longer
needs to note): 4.5k tokens at the default, 9k at k=2, out of ~220k possible.

The one loss (every variant that drops non-distant regions): ML_sn84028385_18700413e1, Western Reserve Chronicle, a
one-row "ATTENTION FARMERS" dealer notice in another column of the market page, while the main report sat in its
usual spot.

### Decision

**Off.** The target (>= 99.5% of local reports kept) is missed (93.8-96.9%), and even if it were met the saving is
negligible (5-10 zooms in 876 issues) because few papers hold one spot. Leaving it on would also put the 1-in-10
audit's cost on almost nothing.

What would fix it:
1. **Drop only regions that look distant** (OCR hint names a big city), never other local-looking ones: no report lost
   in replay (32/32 at k=2), but that saves 1 zoom; it is safe, not useful.
2. **Same-year learning**: spots from reads within the same year (34% agree vs 26%); needs many more reads per
   paper-year than the monthly sample gives, and is still far from "same spot every week".
3. Re-check once the queue holds ~10x more reads per paper: if adjacent-month reads agree much more than these
   sparse pairs, the rule (k=3, no contradiction) will pin more papers by itself; switch on with `MARKET_PIN_SPOTS=1`
   only after `spots.py replay` shows >= 99.5% on at least ~200 local reports.
For the distant-only problem the page filter already in the feeder (usual pages) and the OCR screen are the right
tools; pinning cannot help there because the safe fallback must keep every region when nothing sits at the spot.

## Idea 2 (design only): the weekly series for "corrected weekly" papers

Design:
- Scope: papers with a "corrected weekly" (or "corrected every <weekday>") local report, in each decade where one was
  read; extend year by year (a paper may drop the report).
- Tasks: one `market_local` task per issue not in the monthly plan, source `markets_weekly`, low priority, opened only
  for paper-decades whose monthly reads found the phrase (same mechanism as the era screen in `scripts/queue.py`).
- Locating: do NOT rely on a pinned box (A1: the report moves within the page). Use the paper's usual pages (feeder
  `page_filter`) plus the OCR candidates; a weekly issue with no candidate on a usual page is finished empty without a
  reader (as now). OCR hints of these reports contain the dealer's name ("Corrected weekly by A. Bradley"), which makes
  a cheap per-paper OCR matcher possible to pick the right region and skip distant ones.
- Reading: the same reader; batching several weeks of one paper in one call is natural here (same layout, same
  dealer) and was -20% in the batching test.
- Cheaper alternative worth testing first: many weekly reports change little week to week
  (`output/cost_tests/repeat_reports.json`); reading every other week, or reading only when the OCR numbers differ
  from the previous week, could halve the cost.

Cost estimate (issues per paper-year from `data/raw/ca_title_year_issues_1850_1922.csv`, monthly plan = up to 12 issues
a year; reader cost from `reader_variants.md`, COMBINED one issue a call: $0.080, 33k tokens sent, 7.9k cache writes):

| lccn | paper | decades with a local report | paper-years in LoC | issues in LoC | monthly plan (<=12/yr) | extra for weekly |
|---|---|---|---|---|---|---|
| sn87076843 | Perrysburg Journal (Perrysburg, Wood Co., O.  | 1870s, 1880s, 1890s | 30 | 1548 | 360 | 1188 |
| sn85038180 | The Jackson Standard (Jackson C.H., Ohio) | 1870s, 1880s | 17 | 860 | 204 | 656 |
| sn85038115 | The Spirit of Democracy (Woodsfield, Ohio) | 1870s, 1880s | 17 | 845 | 204 | 641 |
| sn85038158 | The Highland Weekly News (Hillsborough [Hills | 1870s, 1880s | 17 | 836 | 204 | 632 |
| sn84027329 | The Weekly Oskaloosa Herald (Oskaloosa, Iowa) | 1870s, 1880s | 16 | 799 | 192 | 607 |
| sn85038161 | The News-Herald (Hillsboro, Highland Co., Ohi | 1880s, 1890s | 14 | 710 | 168 | 542 |
| sn96077385 | The Times (Owosso, Mich.) | 1880s, 1890s | 16 | 726 | 188 | 538 |
| sn85026421 | The Lake County Star (Chase, Mich.) | 1870s, 1880s | 15 | 689 | 180 | 509 |
| sn84020109 | Nebraska Advertiser (Brownville, Nemaha Count | 1870s, 1880s | 13 | 659 | 156 | 503 |
| sn84028296 | Democratic Northwest (Napoleon, Ohio) | 1880s, 1890s | 14 | 657 | 158 | 499 |
| sn82016419 | The Emporia News (Emporia, Kan.) | 1870s, 1880s | 12 | 592 | 144 | 448 |
| 2018270201 | The Sioux County Journal (Harrison, Nebraska) | 1880s, 1890s | 12 | 543 | 144 | 399 |
| sn85026241 | Belmont Chronicle (St. Clairsville, Ohio) | 1870s | 10 | 506 | 120 | 386 |
| sn87076794 | The Tiffin Tribune (Tiffin, Ohio) | 1870s | 10 | 480 | 120 | 360 |
| sn96076998 | Crawford Avalanche (Grayling, Mich.) | 1880s | 9 | 459 | 108 | 351 |
| sn2006060001 | Weekly Expositor (Brockway Centre, Mich.) | 1880s | 8 | 398 | 96 | 302 |
| sn84028271 | The Wellington Enterprise (Wellington, Ohio) | 1870s, 1880s | 8 | 348 | 96 | 252 |
| sn85038088 | The Somerset Press (Somerset, Ohio) | 1870s | 7 | 314 | 84 | 230 |
| sn83040340 | The Iola Register (Iola, Allen County, Kansas | 1870s | 5 | 261 | 60 | 201 |
| sn85038121 | Gallipolis Journal (Gallipolis, Ohio) | 1870s, 1880s | 6 | 235 | 66 | 169 |
| sn85033637 | The Hillsdale Standard (Hillsdale, Mich.) | 1870s | 5 | 206 | 60 | 146 |
| sn84028385 | Western Reserve Chronicle (Warren, Ohio) | 1870s | 4 | 184 | 48 | 136 |
| sn85038238 | Wyandot County Republican (Upper Sandusky, Oh | 1870s | 4 | 168 | 48 | 120 |
| sn82015854 | Knoxville Journal (Knoxville, Iowa) | 1870s | 4 | 140 | 43 | 97 |
| sn94056415 | The McCook Tribune (McCook, Neb.) | 1880s | 5 | 156 | 60 | 96 |
| sn85026309 | Urbana Union (Urbana, Ohio) | 1870s | 3 | 105 | 28 | 77 |
| sn83035174 | The States and Union (Ashland, Ohio) | 1870s | 2 | 96 | 24 | 72 |
| sn83035595 | Delaware Gazette (Delaware, Ohio) | 1870s | 2 | 61 | 24 | 37 |
| 2010270502 | Lincoln County Tribune (North Platte, Neb.) | 1880s | 5 | 69 | 40 | 29 |
| sn2003060105 | The Owosso Times (Owosso, Mich.) | 1880s | 2 | 36 | 24 | 12 |
| sn84024207 | The Lancaster Gazette (Lancaster, Ohio) | 1870s | 1 | 18 | 12 | 6 |
| sn85033611 | The Cass County Republican (Dowagiac, Mich.) | 1870s, 1880s | 4 | 5 | 5 | 0 |
| **total** | 32 papers | | 297 | 13709 | 3468 | **10241** |

- **10,241 extra issues** for the 32 papers found so far (x3.95 the monthly plan for them): ~$820 at $0.080/issue, ~340M
  tokens sent (~81M cache writes); ~3 loc.gov requests an issue (OCR or bulk OCR, plus ~2 zooms): ~30k requests,
  ~8.5 hours of the shared 1/s limit (less where bulk OCR exists).
- Per paper: ~320 extra issues, ~$26, on average; Perrysburg Journal alone is 1,188 issues (three decades).
- These 32 papers are those found among 79 papers with a local report read so far (40% of them). If that share holds
  as more papers are read, the weekly series scales in proportion.
