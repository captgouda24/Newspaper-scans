# Task type `market_tables`: transcribe every market report in a newspaper issue

Version: v1 (2026-12-05). Output schema `market_tables/v1`. Don't edit this file in a collaborator session: everyone's output must be comparable.

## Why this matters
Market reports are the project's main source of commodity prices: what corn, wheat, oats, hogs, cattle, cotton, butter, eggs, hay and tobacco brought in a given town in a given week. Comparing the same commodity's price in two towns on the same date measures trade costs; following one town over 1870–1922 gives a local price series. Ads give retail prices for goods; market reports give the farm and wholesale prices. Every quotation counts: transcribe all of them, exactly as printed.

## What a task is
One task is one **issue** of one paper: all its pages (`pages` in params: `page_id`, `iiif_base`, `lccn`, `pub_date`, `page_seq`, plus `issue_n_pages`). You look at a small overview of every page, find every market report, and transcribe each one in full. Many issues have one report on one page; dailies in big cities can have a whole page of markets; some issues have none. A task with no market reports is still a finished task: record that.

## What counts as a market report (record each one)
A block of text or a table that gives **prices at which a commodity traded, or was offered or bid, at a market**. Record all of these:
- **Local markets:** "Local Markets", "Home Markets", "Country Produce", "What the Farmer Gets", "Corrected weekly by J. Smith & Co.", "Prices Paid for Produce", "Retail Prices". Usually a short list: wheat, corn, oats, butter, eggs, chickens, hogs, lard, potatoes, hay.
- **City and wholesale markets:** grain, provisions and produce at Chicago, New York, Baltimore, St. Louis, Kansas City, Cincinnati, Philadelphia, New Orleans, etc. Includes futures tables (Open, High, Low, Close for May, July, September wheat).
- **Live stock:** union stock yards and local stock reports (hogs, cattle, sheep, horses and mules), including receipts and shipments.
- **Cotton:** spot and futures; local cotton markets ("Middling 12 1/2"); cotton seed.
- **Tobacco, naval stores, rice, sugar, coffee, wool, hides, lumber, coal, metals** and any other commodity report.
- **Money, gold and exchange:** the gold premium ("Gold closed at 112 1/2"), exchange rates, money rates. These matter: prices in 1862–1878 were quoted in paper money, and the gold premium converts them.
- **Securities:** stock and bond quotations. Transcribe them like any table. If a single securities table has more than about 150 lines, record its header, box and line count with `deferred: true` and `rows: []`, and transcribe the rest of the issue; a later pass will do deferred tables. Use `deferred` only for securities tables of that size, never for commodity tables.
- **Market reports in prose:** "Wheat was firm at 98 cents; corn sold at 52." Record them as reports; each price is a quotation.
- **Dealers' ads that quote buying prices** ("We pay 30c for eggs") are recorded by the ads task, not here, unless the ad is set as a market table; then record it here too and note "also an ad" in `notes`.
Not market reports: crop condition reports with no prices, retail ads, prices in ordinary news stories (a stolen horse "worth $150"). If unsure, record it with a note.
- **Commentary with no prices** (e.g. "NEW YORK STOCK MARKETS ... Governments unchanged; other bonds dull"): not a report. Mention it in that page's `page_notes`.
- **A news item that prints a list of current prices** for a commodity (e.g. "Spring Coal Prices in Effect": pea $4.50 a ton ...): record it as a report with `report_type: retail_prices`. A single price mentioned in passing in a story is not a report.
- **A table that mixes kinds** (e.g. the gold premium above a list of bonds and local stocks): pick the main kind for `report_type`, and list the others in `also_types` (e.g. `["money_gold_exchange"]`), so a filter by type still finds them.

## Steps
1. `queue.py claim` prints `params_file` and `workdir`. Below, `/tmp/task` stands for the `workdir` and `/tmp/task/params.json` for `params_file`.
2. **Find the reports.** Fetch an overview of every page (one request each, rate-limited):
   `python3 -I scripts/ads/fetch_page_tiles.py --overview-only /tmp/task/params.json /tmp/task/pages`
   Open each `pages/<page_id>/overview.jpg`. Look for column headings such as MARKETS, MARKET REPORT, COMMERCIAL, FINANCIAL, PRODUCE, GRAIN, LIVE STOCK, COTTON, PRICES CURRENT, and for blocks of short lines ending in figures. On small-town weeklies the local market is often a short box on the local-news page (usually page 2, 3 or 5) or near the masthead's editorial column. **Check every page**, including pages of ads. Note each candidate with a rough box in page fractions read off the grid.
   If params give `candidate_pages`, look at those first, but still check every page.
3. **Fetch detail for pages with reports.**
   `python3 -I scripts/ads/fetch_page_tiles.py --only <page_id>[,<page_id>...] /tmp/task/params.json /tmp/task/pages`
   gives that page's tiles at native resolution. For a report that spans tiles, or small type, fetch a zoom of its box (page fractions):
   `python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> /tmp/task/params.json /tmp/task/pages`
   Use zooms freely on price columns. Fractions (1/2, 1/4, 3/8, 5/8) are small and easy to misread; zoom until every one is clear.
   For a single report, a `--zoom` of its box is usually quicker than `--only` (fewer requests): fetch it directly.
   Zooms come back at native resolution at most; in small 19th-century type a fraction can be only a few pixels. If a figure is still unclear, you may enlarge the zoom file locally (e.g. PIL `resize` by 2-3x with LANCZOS) to look again. If it is still not certain, never guess: give `price_text` with `?` for the unclear part and leave the numbers null, or mark the row `legible: partly` and say which digit is in doubt in `note`.
4. **Transcribe** each report into `/tmp/task/out/<page_id>/m001.json`, `m002.json`, ... (one file per report, numbered in reading order: column 1 top to bottom, then column 2), under the rules below. Every page in params gets `/tmp/task/out/<page_id>/page.json`, including pages with no reports.
   **Save progress after each finished page:** `python3 scripts/queue.py checkpoint --who "<name>" --id <task_id> --results /tmp/task/out`. If the session is cut off (for example by the usage limit), the next session resumes from there. If `claim` printed `"resumed"`, the pages already checkpointed are restored in `/tmp/task/out`: check them with the validator and do only the remaining pages.
5. Validate and fix anything reported:
   `python3 -I scripts/markets/validate_markets.py /tmp/task/params.json /tmp/task/out`
6. Finish:
   `python3 scripts/queue.py done --who "<name>" --id <task_id> --results /tmp/task/out --items <number of quotations> --notes "<problems; usage meter reading>"`

## One report = one file
A report is a block under one heading, or one market's paragraph. A "Markets" column with separate paragraphs for Chicago grain, Chicago live stock and New York cotton is **three** reports. A local-market box with sub-headings (Grain, Produce, Meats) is **one** report; keep the sub-heading on each line in `section`.

## Transcription rules
- **Transcribe what is printed; never infer.** A wrong number is worse than a missing one. An illegible price is `price_text` with `?` for the unreadable characters and null numbers.
- **`full_text`:** the whole report verbatim, every line, in reading order, with original spelling, abbreviations, fractions and punctuation. For tables, one printed line per text line, cells separated by ` | `. Leaders (dots between commodity and price) are dropped. Mark an illegible word `[?]` and a stretch `[illegible: about N words]`.
- **One quotation per price.** A line "Wheat, No. 2 red ... 98 @ 99" is one quotation with a range. A futures line "Wheat—May 1.02 1/4 1.03 1.01 7/8 1.02 1/2" is four quotations, one per column (Open, High, Low, Close). A line with buying and selling columns is two quotations.
- **Per quotation:**
  - `commodity_text`: the commodity as printed ("Wheat", "Hogs", "Eggs, fresh", "Shoulders"). Where a table has the commodity as a heading and grades as lines ("WHEAT—No. 2 red", "No. 3 red"), repeat the commodity on every line.
  - `commodity`: a plain lower-case generic name you assign from the printed words ("wheat", "hogs, live", "eggs", "pork, shoulders", "cotton, middling" goes to commodity "cotton" with grade "middling"). Don't guess a commodity from a price.
  - `grade_text`: grade, variety, weight class or quality as printed ("No. 2 red", "heavy", "choice to prime steers", "middling", "creamery"), or null.
  - `column`: the column header the price sits under, verbatim ("Open", "Close", "Buying", "Selling", "Wednesday", "Today", "Last week"), or null for a single-price line.
  - `delivery_text`: for futures, the delivery month as printed ("May", "Sept."); null for spot or cash prices.
  - `price_text`: the price exactly as printed, including fractions and symbols: "98 @ 99", "1.02 1/4", "$6.50 to $7.25", "12 1/2c", "nominal", "no sales".
  - `price_low` and `price_high`: the price as a number **in the units printed**, not converted. "98 @ 99" gives 98 and 99; "1.02 1/4" gives 1.0225 and 1.0225; "12 1/2" gives 12.5. "@" between two figures means a range. If only one price, low = high. If no number is printed ("nominal", "dull"), both null.
  - `money_unit`: what the printed number is in: `cents`, `dollars`, `shillings`, `pence` or `other`. Decide from the printed sign or the column's convention: "98 @ 99" for wheat per bushel is cents; "$6.50" is dollars; "1.02 1/4" in a grain table is dollars. If the report doesn't make it clear, write your best reading in `money_unit` and explain in the quotation's `note`; never convert. Securities, bonds and gold quoted as a figure per 100 of par ("Reading 168 3/4", "Gold 121 1/4"): `money_unit: other`, `per_unit: null`, and `note: "per 100 of par"` (gold: "premium, per 100").
  - Prices printed without a decimal point but with a space before the cents ("$28 50"): record `price_text` exactly as printed and the number as 28.5.
  - `per_text`: the quantity the price is for, as printed ("per bu", "per doz", "per 100 lbs", "per lb", "per ton", "per head", "per bale"), or as stated in the column heading. If no quantity is printed anywhere in the report, null. Don't fill in a customary unit.
  - `per_unit`: normalize `per_text` to one of: bu, lb, cwt (100 lb), ton, doz, bbl, head, bale, gal, sack, box, crate, each, pair, cord, other, or null if `per_text` is null.
  - `side`: `buying` (prices dealers pay: "we pay", "prices paid to farmers", "buying"), `selling` (dealers sell at: "selling", "retail"), `bid`, `asked`, `sales` (actual transactions: "sold at", "sales"), or `unspecified`. Use what the report says; default `unspecified`.
  - `quantity_text`: amounts traded or received on that line, if printed ("receipts 25,000 head", "sales 1,200 bales"), verbatim, else null.
  - `note`: anything odd about this quotation.
- **Report-level fields:**
  - `heading`: the report's heading verbatim, or null.
  - `market_place`: the market the prices are for, as printed ("Chicago", "Baltimore", "Wilmington", "Local", "Home"). If the heading says only "Local Markets", write "Local". Don't put the paper's town unless it is printed.
  - `market_date_text`: the date the prices are for, as printed ("Corrected every Wednesday", "Chicago, June 21", "Yesterday's closing prices"), or null.
  - `source_text`: who supplied or corrected the prices, as printed ("Corrected by Brown & Co., grocers"; "By telegraph"; "Associated Press"), or null.
  - `report_type`: `local_produce`, `city_grain_provisions`, `futures`, `live_stock`, `cotton`, `tobacco`, `money_gold_exchange`, `securities`, `retail_prices`, `prose_report`, or `other`. Pick the closest.
  - `market_tone_text`: words describing the market, verbatim ("Wheat steady; corn firm"), or null.
  - `section` on each quotation: the sub-heading within the report it falls under ("Grain", "Country Produce", "Hogs"), or null.

## Boxes
- `bbox` is `[x0, y0, x1, y1]` in fractions of the page (0–1, origin top left), read from the tile or zoom edge ticks to about ±0.005. It encloses the report's heading and all its lines. A report continued into the next column: give the box of its larger part and the other box in `continued_bbox`.
- `columns` is `[first, last]`: the page's text columns it occupies, numbered from the left.

## Output schema
One file per report, `out/<page_id>/mNNN.json`:
```json
{
  "schema": "market_tables/v1",
  "page_id": "string", "report_id": "<page_id>_m001",
  "lccn": "string", "pub_date": "YYYY-MM-DD", "page_seq": 0,
  "bbox": [0.0, 0.0, 0.0, 0.0], "continued_bbox": null, "columns": [1, 1],
  "heading": "string|null", "report_type": "local_produce|...|other",
  "market_place": "string|null", "market_date_text": "string|null", "source_text": "string|null",
  "market_tone_text": "string|null",
  "legible": "yes|partly|no", "cut_off": false,
  "deferred": false, "n_lines": 0,
  "full_text": "the whole report verbatim; table cells separated by ' | '; lines by \\n",
  "rows": [
    {"line_text": "the printed line (short)", "section": "string|null",
     "commodity_text": "Wheat", "commodity": "wheat", "grade_text": "No. 2 red",
     "column": "string|null", "delivery_text": "string|null",
     "price_text": "98 @ 99", "price_low": 98, "price_high": 99, "money_unit": "cents",
     "per_text": "per bu", "per_unit": "bu", "side": "unspecified",
     "quantity_text": null, "legible": "yes|partly", "note": ""}
  ],
  "notes": "string",
  "transcriber": {"who": "collaborator name", "model_note": "model shown in your session", "zoom_used": true}
}
```
`n_lines` is the number of printed lines in the report (for deferred tables, your count or estimate).

One summary per page, `out/<page_id>/page.json`:
```json
{
  "schema": "market_tables/v1", "page_id": "string", "lccn": "string", "pub_date": "YYYY-MM-DD", "page_seq": 0,
  "fetch_failed": false, "checked_overview": true, "detail_fetched": false,
  "n_reports": 0, "page_notes": "string",
  "transcriber": {"who": "collaborator name", "model_note": "string"}
}
```
Every page in params needs a `page.json`. A page with no reports has `n_reports: 0` and no report files. If a page's overview failed to load, set `fetch_failed: true` and say so.

## Self-checks before `done`
- Every page has a `page.json`; `n_reports` matches its report files.
- Every number in `rows` appears in `full_text`, and every price line in `full_text` has its quotations in `rows`.
- Fractions: re-read every price with a fraction at zoom. "1/4", "1/2" and "3/4" are the commonest misreads, and "7/8" against "5/8".
- Decimal points: compare each commodity's price with the same commodity elsewhere in the issue or with the usual range (wheat roughly 50c–$2.50 a bushel, hogs $3–$20 per 100 lb, eggs 8c–60c a dozen). A price far off is usually a misread; check it at zoom, and if it really is printed that way, keep it and say so in `note`.
- Futures tables: each line has as many quotations as it has price columns.
