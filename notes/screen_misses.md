# What the Haiku screen misses in Nebraska (2026-12-14)

The question: of the 21,926 Nebraska issues read with no local price report, most were never read in full. The
Haiku page screen (`scripts/markets/haiku_screen.py`) found no candidate region, and the feeder closed them
("0 regions after the Haiku screen ... nothing to read (feeder)"). A first look at the 6,260 Nebraska issues with
both such a reading and another reading suggested that 13.7% of them have a local report. How many screen-empty
issues really print local prices, and why are they missed?

## Short answer

- **The 13.7% was not a screen miss rate.** The 6,260 issues are mostly issues where the first screen *never ran*.
  Only 6 of them had a first reading screened on every page, and none of those 6 had a local report (next section).
- **Measured on a random sample of 150 screen-empty issues** (never re-read, stratified by decade and source):
  - **5 print a local price list (3.3%, 95% CI 1.4–7.6%; stratified estimate 3.3%, SE 1.5%).**
  - 3 more print a single local buying price ("We pay 35c cash for eggs"). Counting them gives **5.3% (2.7–10.2%)**.
  - Only **2 of the 150 (1.3%, CI 0.4–4.7%)** are headed market columns. Both are portal issues, both on pages the
    screen never saw.
  - 24 (16%) print distant markets only; 118 (79%) print no market at all.
- **Why the screen misses**, by source:
  - **Chronicling America** (the screen saw every page): all 3 misses are **dealer, mill or creamery price ads**
    ("Poultry Wanted ... we will pay", "Mill prices for feed"). The prompt said "Retail store advertisements with
    prices are NOT market reports", but the reader rules (work/types/market_local.md, rule 5) count them.
  - The test gave **no evidence that resolution or small type is the cause**:
    - known local columns were found at the screen's resolution (19 of 20 pages);
    - both missed portal columns were called local 2 of 2 times once Haiku was shown the page.
  - **Portal** (Advantage): the screen saw **1.1 of 6.4 pages** per issue. Staging keeps only pages with an OCR
    candidate region, and Advantage's text layer runs lines across columns, so the keyword finder misses whole
    market columns.
- **Fix made:**
  - The screen prompt now counts dealer, mill and creamery buying lists as local market reports.
  - 7,635 Nebraska CA screen-empty first readings are queued as rescue re-reads, to be screened again with it.
  - The portal page-selection problem needs re-staging and is left as a follow-up.

## 1. The 6,260 "rereads" were mostly issues the screen never saw

The first reading's done notes classify the 6,260 issues (local = any reading of the issue has a local report):

| first reading | issues | with a local report |
|---|---|---|
| OCR only, from before the screen existed ("0 regions"), re-read with the screen | 3,037 | 13 (0.4%) |
| read by a reader (regions found), re-read later | 2,385 | 125 |
| "0 pages screened, $0": the screen did not run | 607 | 528 (87%) |
| screen failed on every page | 158 | 144 (91%) |
| screen ran on some pages only | 66 | 46 |
| **screen ran on every page and found nothing** | **6** | **0** |
| screen partly failed | 1 | 0 |

- 718 of the 856 local issues (84%) come from first readings where the screen did not run or covered only some
  pages. They were re-read through the requeue lists (requeue_failed_screen, requeue_nebraska_unscreened, ...),
  which targeted exactly such issues.
- So the 13.7% measures failed and missing screens, not the screen itself.
- The decade and source gradients in that rate (1880s 28%, portal 25%) come from which issues those lists held.

### Indirect checks of the screen itself

**Reader first, then an every-page screen re-read.**
- 1,097 issues had a first reading in which a reader found a non-distant report, then a rescue re-read whose screen
  covered every page.
- The re-read came back empty in 118 of them (10.8%).
- Most of those 118 "local" reports are distant markets that the v1 reader had not flagged as distant: St. Paul,
  Sioux City, South Omaha, East Liberty, Des Moines, Denver. With a market-place filter, 40 of 996 remain (4.0%).
- By their headings, about 10 of those 40 are local lists, among them:
  - Beatrice Grain Market;
  - Dannebrog Markeds-Tidende (Danish);
  - Humphrey produce prices;
  - O'Neill "Cash for Live Poultry";
  - a Ravenna creamery ad.

**Audit issues.**
- In 1 issue in 10 (USUAL_AUDIT) the OCR regions are read whatever Haiku says.
- 1,757 audit issues had Haiku verdicts on every page and no "local".
- Readers found a place-filtered local report in 41 of them (2.3%). Many of these are one-line items: "Hogs are
  worth $4.00", "Big price for furs", "Attention cream sellers".
- Haiku's page recall on audit issues where the reader found a local report: 1,230 of 1,271 (96.8%).

## 2. The random sample (150 never re-read screen-empty issues)

**Population.**
- 10,871 Nebraska issues whose only reading is an every-page screen with no region: 8,108 CA and 2,763 portal.
- 18,005 of the 21,926 read-without-local issues have such a screen-empty latest reading.

**Sample.**
- 150 issues drawn by proportional allocation to decade × source strata (largest remainder, minimum 1; the 15
  issues from the 1860s are folded into the 1870s), seed 20261214.
- Stratum sizes are in `data/markets/rescreen/screen_miss_sample.csv`.

**Text sources.**
- CA: LoC ALTO for every page (tile.loc.gov storage-services, paced by scripts/loc_rate.py), 1,258 pages.
- Advantage portal: the page PDFs' text layer (pdftotext -bbox-layout).
- UNL portal: tesseract on the IIIF image.

**Detectors.** Three were applied to the text:
1. A column detector: at least 3 short lines in one column, each with a commodity word and a figure, naming at
   least 3 commodities.
2. A looser version of (1): at least 2 lines and 2 commodities.
3. A heading detector: "markets", "prices paid", "we pay", "quotations", "corrected", ... followed by figures.

The text of foreign-language papers (German, Danish, Czech) was also searched for "Markt", "Marked" and "Preise".

**Detector recall**, measured on 34 Nebraska issues that have a local report in the dataset:
- all papers: 26 of 34 (76%);
- English papers: 26 of 29 (90%);
- the other misses are German and Danish market columns, whose keywords are not English.

**Checking by eye.** Every hit that could be local was cropped from the page image at native resolution and
checked: 18 crops. Classes:
- **(a) local price list missed: 5**
  - New Era, Sargent 1902-07-05 p8: **"SARGENT MARKETS"**, a headed column (hogs, wheat, shelled and ear
    corn, oats, rye, butter, eggs, potatoes). Portal issue (adv38697); the task held only p7. The screen saw 1 of
    8 pages.
  - Tilden Citizen, Tilden 1922-10-06 p1: **"TILDEN MARKETS"**, a headed column (hogs, cream, butter, eggs, wheat,
    corn, oats). Portal issue; the task held only p9. The screen saw 1 of 10 pages.
  - Valentine Democrat 1904-08-04 p5: "MILL PRICES FOR FEED" (bran, shorts, screenings, chop feed, corn, oats, per
    cwt and per ton). Every page was screened.
  - Falls City Tribune 1907-08-23 p4: Hermes Bros "Poultry Wanted ... we will pay the following prices in cash"
    (hens, springs, roosters, ducks, turkeys, geese, eggs). Every page was screened.
  - Falls City Tribune 1909-10-08 p8: a grocer's "I will also pay the following prices in cash for Poultry, Butter
    and Eggs". Every page was screened.
- **Single local buying price: 3, plus 1 issue counted under (b).** Each prints one local price; the reader rules
  count it as a short item:
  - O'Neill Frontier 1920-08-26 p4 and 1920-04-29 p6: "We pay 35c / 36c cash for eggs" heading a grocery ad;
  - Falls City Tribune 1909-07-23 p7: "The Candy Kitchen will pay 80c a gallon for 18 test cream";
  - Alliance Herald 1909-09-09 p8, counted under (b): "The Alliance Creamery is paying 24 cents for cream".
- **(b) distant markets only: 24.** Chicago and South Omaha wire tables, "Live Stock and Produce Markets: Quotations
  from New York, Chicago, St. Louis, Omaha" (McCook Tribune 1896-08-07 p2, ready print), the Nye Schneider Fowler
  "Live Stock Market" letter from South Omaha (O'Neill Frontier 1911-05-18 p4), Kansas City/Chicago grain wires in
  the Beatrice daily.
- **(c) no market: 118.**

### Rates

| | issues | (a) local list | (a) + single price |
|---|---|---|---|
| all | 150 | 5 (3.3%, CI 1.4–7.6) | 8 (5.3%, CI 2.7–10.2) |
| CA (screen saw every page) | 112 | 3 (2.7%, CI 0.9–7.6), all dealer, mill or creamery ads | 6 |
| portal (screen saw 22% of pages) | 38 | 2 (5.3%, CI 1.5–17.3), both headed columns on pages never screened | 2 |

- By decade, the (a) issues are 4 in the 1900s and 1 in the 1920s.
- There was none in the 1870s–1890s strata (32 issues). The older, small-type papers the earlier reread rates
  pointed at did not show misses here.
- Allowing for about 90% detector recall, the true rate is perhaps 3.5–4%.
- Scaled to the 10,871 issues: about 360 issues with a local price list (CI ~150–830), or about 580 counting
  single prices.

## 3. What the no-market papers print instead

The 118 (c) issues are concentrated in a few kinds of paper:

- **Lincoln's political, reform and society weeklies.** 29 of the 118 (c) issues.
  - Papers: The Commoner (Bryan's national weekly), The Courier and Capital City Courier (society and club
    weeklies), The Wageworker, The Independent, The Conservative, Wealth Makers, The Daily Nebraskan.
  - The dataset marks most of them political/reform/labour or society; their papers have 0–6% local rates.
  - Example: The Commoner 1910-03-18, 16 pages: p1 "Constructive Legislation", "Income Tax Rejected in Virginia",
    "Mr. Bryan's Work in South America"; p3 "The End of Rooseveltism", "Plutocracy Doomed"; pp11–14 mail-order ads
    for incubators, cream separators and Texas land.
  - Example: The Courier 1899-11-25, 12 pages: club calendar of the Nebraska Federation of Women's Clubs, a Willa
    Cather column (p2), art history, theatre (p10), dry-goods ads, a legal notice of sale (p9).
- **County-seat weeklies with ready-print ("patent") insides.**
  - Typical pattern: two to four pages of syndicated serial fiction ("CHAPTER X ... (TO BE CONTINUED)"), a national
    news digest, patent-medicine ads and farm features; local pages of town news, county board proceedings, legal
    notices and store ads.
  - Red Cloud Chief 1917-12-06: p6 serial chapters X–XI; p7 "News Review of the Past Week" by Edward W. Pickard
    (syndicated); p3 "News from State Capital"; p8 Webster County Red Cross chapter.
  - North Platte Semi-Weekly Tribune 1912-11-05: p1 "Town and County News"; p3 "Sheep Raising and Wheat Growing",
    "Fowls in Fall", "Silo Reduces Cost" (syndicated farm page); p5 "Events in Society", Keith Theatre; p6
    serial; p7 "Got Rich in Three Years: experiences of a British immigrant in Canada" (a Canadian land promotion).
    The paper's local rate is 9% (13 of the 118 (c) issues).
  - Gordon Journal 1914-10-29: p2 serial chapters XXI–XXII; p8 war news; p9 housekeeping and Sunday-school lesson;
    pp1, 5–7, 10 local store, bank and livestock-sale ads.
  - O'Neill Frontier 1905-10-05: p1 "Local Matters"; p4 Republican state and county tickets; p6–7 syndicated news
    ("New Religious Sect is Founded", "Warns of Railroad War on Rate Law"); pp2–3, 8 patent-medicine ads.
  - Headlight (Stromsburg) 1886-06-24, pages 1 and 3 only (the portal scrape listed only two): a Fourth of July
    program and farm-machinery ads.
- **Dailies with wire markets only.** Beatrice Daily Express (76% local rate overall): its screen-empty issues
  print city news, a piano contest and Chicago, Kansas City and St. Joseph wire markets, and that day no "Beatrice
  Grain Market" box (e.g. 1909-09-01, 4 pages).
- **German papers.** Grand Island Anzeiger und Herold, Cedar County Wächter, Lincoln Staats-Anzeiger:
  - no "Markt-Bericht" that week;
  - store ads saying "we pay the highest market price for eggs" with no figure (Grand Island 1911-07-07 p2).

Patent-insides markers ("Western Newspaper Union", serial chapters, copyright lines) appear on some page of 45 of the
118. The distant-only group (24) is mostly the same ready-print market column ("Live Stock and Produce Markets",
"South Omaha Live Stock") or wire reports in dailies.

## 4. Why the screen misses

1. **Prompt definition (CA, the main cause).**
   - The screen prompt ended "Retail store advertisements with prices are NOT market reports."
   - Haiku applied that to buying-price ads:
     - Falls City 1907 and 1909: none in 2 of 2 runs each;
     - Ravenna "The Home Market" creamery (butterfat 27c): none in 2 of 2;
     - O'Neill "Cash for Live Poultry": distant in 2 of 2.
   - The reader rules count such ads as local reports ("a dealer's buying list set as a table", short items).
2. **Pages never screened (portal).**
   - `scripts/portal/reading_stage.py` stages only pages with an OCR candidate region; the issue's other pages
     have no image for the feeder.
   - "all pages" in the done note means all pages *of the task*: 1.1 of 6.4 pages on average in the sample.
   - Advantage's PDF text layer joins lines across columns, so `locate.candidates` sees no column. For example,
     Sargent p8: `SARGENT MARKETS. exists. Nobody cornea here with any pletely.` / `Hogs S5@7.00 idea of remaining,
     and, of course, no`.
   - Haiku itself would have caught both missed portal columns: local in 2 of 2 runs each.
3. **Local block next to big-city tables.**
   - Beatrice 1902-10-08 p1 and 1906-07-26 p4 were called "distant" in every run, with both prompts.
   - The feeder's merge keeps an OCR region with a strong local cue on a "distant" page, so these are partly
     covered when the OCR finds the block.
4. **Run-to-run variation.**
   - Valentine 1904-08-04 p5 (mill prices) was "none" in production but local in 2 of 2 re-runs.
   - Haiku at temperature 1 flips some borderline pages.
5. **Resolution, small type, column position: no evidence.**
   - The screen's views are the page at 2,300 px wide plus four overlapping quarters (each about 1,290 × 1,730 px,
     downscaled by the API to a 1,568 px long side), about 100–110 dpi on a 20-inch page.
   - Of 20 pages with a known local report (mostly small-type columns, 1870–1922, CA and portal), Haiku called 19
     local or both in one run with each prompt. The miss was Beatrice 1902, a local block among Chicago tables.
   - No missed (a) issue was a small-type column that Haiku saw and passed over.

## 5. What changed

### `scripts/markets/haiku_screen.py`: the prompt

The old line:

> Retail store advertisements with prices are NOT market reports.

The new lines:

> Retail store advertisements selling groceries or goods are NOT market reports, BUT a dealer's, mill's,
> creamery's, elevator's or store's list of the prices it PAYS farmers (or charges) for farm produce -- poultry,
> eggs, butter, cream, grain, hogs, hides, feed -- ("Poultry Wanted ... we will pay", "We pay ... for eggs", "Mill
> prices for feed", "Cash for produce") IS a LOCAL market report, even when it is set as an advertisement.

Validation (`data/markets/rescreen/screen_prompt_test.csv`, 216 calls, $0.31):

| pages | old prompt: local or both | new prompt |
|---|---|---|
| 6 dealer / mill / creamery list pages (sample misses and known misses), 2 runs each | 5 of 12 | **12 of 12** |
| 2 missed portal market columns, 2 runs each | 4 of 4 | 4 of 4 |
| 20 pages with a known local report, 1 run | 19 | 19 (same verdicts) |
| Beatrice "Beatrice Grain Market" under Chicago tables | distant ×2 | distant ×2 |
| 4 retail-only grocery or store ads | 0 of 8 | **0 of 8** |
| 2 grocery ads headed "We pay 35c/36c cash for eggs" | 0 of 4 | 4 of 4 (a real local buying price) |
| 74 random pages of screen-empty CA issues | 0 | 3: a creamery "paying 24 cents for cream" (real), a German creamery ad, a dealer ad "highest market prices paid" with no figure |

**Cost.**
- The new prompt is the same size, so screen cost is unchanged.
- More pages go to a reader: about 4% of pages in screen-empty issues, mostly real one-line buying prices. On an
  8-page issue that is about 1 in 4 such issues getting a short read, about +$0.01 per screen-empty issue at
  reader prices.
- The prompt applies to every state.

### Rescue queue: `scripts/markets/screen0_requeue.py`

- List: `data/markets/rescreen/requeue_nebraska_screen0.txt`.
- **What was queued: 7,635 Nebraska CA first readings** that the screen closed empty on every page and that have no
  local report:
  - tier 1: 6,362 in paper-decades where the paper is known to print a local report;
  - tier 2: 1,273 others before 1910.
- They are queued as rescue re-reads `<id>_R`, using the crop_requeue.plan / make_rescue machinery as the earlier
  Nebraska, limit and crop lists did. The feeder screens them again with the new prompt and reads what it flags.
- Portal issues are left out: a re-screen sees the same staged pages.
- **Cost:**
  - screen: 66,123 pages × about $0.0018 ≈ $120;
  - reads: about 25–30% of issues × about $0.05 ≈ $100;
  - total about **$220** API-equivalent (Claude plan usage), spread over volunteers' feeders.
- **Expected gain:**
  - about 4% of issues (3.3% lists + single prices in CA) ≈ **300 issues with a local price (range 115–690)**;
  - **about 29 more L4 county-years (range 15–42)**, against 1,006 L4 county-years now. Of the 66 county-years
    that are L3-but-not-L4 and contain listed issues, the expected number that turns L4 is 29 at a 4% hit rate.
  - Method: each listed issue is mapped to its paper's modern county (papers.parquet) and year, and
    1 − Π(1 − p) is summed over county-years that are in output/coverage/nebraska_county_year.csv's denominator
    and not yet L4.

## 6. Not done: the portal pages (follow-up)

- The 2,763 never re-read portal screen-empty issues (plus about 1,000 re-read ones) can only be fixed by staging
  their other pages:
  - re-fetch the Advantage PDFs;
  - split pdftotext lines at wide gaps (columns) in `adv_scrape.bbox_to_alto`, or screen every page with Haiku;
  - stage the images on Hugging Face.
- Expected: about 5% (CI 1.5–17%) ≈ **145 issues, about 22 county-years**.
- Download: about 15,000 PDFs of about 8 MB (about 120 GB of transfer, about 6 hours at the scrape's pace).
- This is work for the scrape branch (claude/nebraska-sources), not the feeder.

## 7. Other states

The screen-empty share of read issues with no local report is similar elsewhere:

| | screen-empty, no local | of read without local | share |
|---|---|---|---|
| **national** | **74,417** | 125,043 | 60% |
| Nebraska | 18,011 | 21,926 | 82% |
| Kansas | 14,873 | 21,595 | 69% |
| Iowa | 6,582 | 15,898 | 41% |
| Ohio | 5,315 | 12,510 | 42% |
| Michigan | 5,645 | 11,974 | 47% |

- The prompt change applies everywhere from now on.
- At the CA rate (2.7% lists, about 5% with single prices), the existing screen-empty issues hold about
  2,000–3,700 local price reports nationally.
- A larger lever in the other focus states is the empties that were **never screened at all**, with latest reading
  OCR-only or "0 pages screened":
  - Iowa 4,817 + 189;
  - Ohio 3,415 + 168;
  - Kansas 2,611 + 206 (partly on the Kansas list already);
  - Michigan 2,416 + 80;
  - Missouri 489 + 2,347.
- Such empties held a local report in about 21% of rescues (failed_screen_requeue.py) and 87–91% in the Nebraska
  rereads above. They should be requeued with `unscreened_requeue.py --state <State>`, as Kansas and Nebraska
  were.
- Done for Iowa, Ohio, Kansas, Michigan and Missouri on 2026-12-14: section 8.

## 8. Never-screened empties requeued in five states (2026-12-14)

**What was queued: 23,689 rescue re-reads (`<id>_R`)** of market_local first readings with no local report whose
Haiku page screen never ran or failed on every page. They are screened again with the current prompt (330d5ecfda7).

| state | tier 1 | tier 2 | queued | pages | screen $ | expected issues with a local price |
|---|---|---|---|---|---|---|
| Iowa | 7,066 | 476 | 7,542 | 56,733 | 102 | ~630 |
| Ohio | 5,463 | 156 | 5,619 | 31,608 | 57 | ~720 |
| Kansas | 3,345 | 278 | 3,623 | 22,553 | 41 | ~450 |
| Michigan | 4,852 | 368 | 5,220 | 37,562 | 68 | ~610 |
| Missouri | 1,507 | 178 | 1,685 | 9,021 | 16 | ~290 |
| **total** | **22,233** | **1,456** | **23,689** | **157,477** | **283** | **~2,700 (11%)** |

**Which issues.**
- Candidates come from `scripts/markets/unscreened_requeue.plan`, unchanged: first readings with no local report,
  not Haiku-screened on every page, not on a requeue list read by queue.py, not in checks/, and with no `_R` done or
  claimed.
- Kept only these done-note classes:
  - OCR-only feeder closes with no screen in the note ("N regions: nothing to read (feeder)"), mostly codex lanes;
  - reader paths marked "no screen";
  - "0 pages screened";
  - screen failed ("OCR ONLY", "screen FAILED").
- Left out: 1,247 partial screens (Iowa 437, Ohio 290, Michigan 357, Missouri 163) and 78 unclassified notes.
  The partial screens could be a later list.
- Also dropped: ids on any `data/markets/rescreen/requeue_*.txt` list, and ids whose `<id>_R` was already a task.
  crop_requeue.plan re-checked these at push time and skipped none.
- Tier 1: the paper-decade has a read issue with a local report (coverage.parquet of 2026-12-13). Tier 2: all
  others, any year.
- Tier 1 was pushed for all five states before tier 2. Rows keep the first reading's priority (-1), so the feeder
  orders them by task id within that priority, not by tier.
- List: `data/markets/rescreen/requeue_unscreened_5states.txt` (id, tier, state, class). queue.py does not read
  it; the tasks are explicit rows in tasks/virtual and tasks/params.

**Why Kansas still had 3,623.** The Kansas list of 2026-12-11 (`requeue_kansas_unscreened.txt`, 8,080 ids) is
almost all re-read: 7,975 `_R` done. The 3,623 are first readings finished after that list was made, mostly by codex
lanes in the 1890s and 1900s: 1,591 OCR-only closes and 1,233 "no screen" reader paths. Codex lanes keep closing
issues without a screen, so this pool refills.

**Expected yield.** Each issue gets the measured rescue rate of its state and class. The rate is the share of earlier
`_R` re-reads, from first readings with "0 regions", that have a local report:

| first-reading class | Iowa | Ohio | Kansas | Michigan | Missouri |
|---|---|---|---|---|---|
| OCR-only, codex lane | 12/608 (2%) | 21/368 (6%) | 359/2,484 (14%) | 10/238 (4%) | 0/38 (used 3.4%, pooled without Kansas) |
| OCR-only, claude lane | 8/23 | 10/44 | 34/171 (20%) | 2/15 | (pooled 54/253, 21%) |
| OCR-only, no lane tag | 12/118 (10%) | 19/98 (19%) | 26/306 (8%) | 2/87 | (pooled 59/615, 10%) |
| screen failed | 157/758 (21%) | 226/798 (28%) | 242/1,208 (20%) | 153/745 (21%) | 5/20 (used pooled 22%) |
| "0 pages screened" | 797/1,972 (40%) | 527/1,414 (37%) | 408/2,552 (16%) | 361/1,323 (27%) | 68/266 (26%) |
| "no screen" reader path | pooled 4/35 (11%) | | | | |

Small cells use the pooled rate. The queued mix is about 85% OCR-only closes, which hold fewer local reports than
the 21% headline (failed screens). That gives about 11% overall, roughly 2,700 issues; a plausible range is
1,800–3,500.

**Cost.**
- Screen: 157,477 pages × $0.0018 ≈ **$283**.
- Reads: about 30% of issues × $0.05 ≈ **$355**.
- Total about **$640** API-equivalent, about $0.24 per expected new local issue.

**Commits.** queue-state: ten pushes, one per tier and state, 32a7b3d8e50 (tier 1 Iowa) through 148d6f93ae5 (tier 2
Missouri).

### Addendum: partial screens queued too (2026-12-14)

The 1,247 partial-screen issues left out above are now queued the same way, with the same exclusions; the push-time
check skipped none. A partial screen means the Haiku screen covered only some of the issue's pages. The 78 notes
that could not be classified are still not queued.

| state | tier 1 | tier 2 | queued |
|---|---|---|---|
| Iowa | 437 | 0 | 437 |
| Ohio | 290 | 0 | 290 |
| Michigan | 357 | 0 | 357 |
| Missouri | 162 | 1 | 163 |
| **total** | **1,246** | **1** | **1,247** |

- **Pages and cost:** 8,732 pages. Screen about $16, reads about $19, so about **$35**.
- **Expected yield: uncertain.**
  - Earlier partial-screen rescues in these four states found 0 local reports in 29 (Iowa 0/11, Ohio 0/5,
    Michigan 0/8, Missouri 0/5).
  - In Kansas they found 62 in 663 (9%).
  - In the Nebraska audit (section 1) they found 46 in 66, but that set was selected by re-read lists.
  - At about 10%, the gain is about **125 issues** with a local price; the plausible range is about 30–400.
- **Rows:** appended to `data/markets/rescreen/requeue_unscreened_5states.txt` with class `partial_screen`.
- **queue-state commits:** e6bcb39e784 (Iowa), 20af226e21a (Ohio), 1eee9fe575a (Michigan), 71419a00ae8 (Missouri
  tier 1), 0f1bc4af611 (Missouri tier 2).
  - The last four commit subjects print a literal "(tier {tier}: ...)" because of a formatting slip; the tier is
    given by the "known to print" / "other paper-decades" wording after it.

## Files

- `data/markets/rescreen/screen_miss_sample.csv`: the 150 sampled issues, with class, note, pages screened and
  stratum sizes.
- `data/markets/rescreen/screen_prompt_test.csv`: every Haiku call of the prompt test (page, kind, prompt, verdict,
  confidence, cost).
- `data/markets/rescreen/requeue_nebraska_screen0.txt`: the rescue list.
- `data/markets/rescreen/requeue_unscreened_5states.txt`: the five-state never-screened rescue list (section 8).
- `scripts/markets/screen0_requeue.py`; `scripts/tests/test_screen0_requeue.py`.
- The OCR and page images used are not kept: they are re-fetchable from LoC and Advantage.
