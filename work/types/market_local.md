# Task type `market_local`: market prices in one issue (top priority)

Version: v2 (2026-12-09: every market report, not only local ones; notes/all_markets.md). Output schema `market_local/v2` (v1 readings: only local reports have rows). Don't edit this file in a collaborator session: everyone's output must be comparable.

## Why this matters
The project wants the prices farmers actually got or paid **in their own town**: wheat, corn, oats, hogs, butter, eggs and the rest, as printed in the local paper ("Local Markets", "Corrected weekly by J. Smith, grocer"). Comparing towns on the same date measures trade costs. A paper also prints the markets of other towns and regional cities (St. Joseph in a White Cloud, Kan. paper, Toledo in a Perrysburg paper, Wichita in a Dodge City paper): those are wanted too, as that place's prices (owner's decision, 2026-12-09). Only the **wire reports of the big exchanges** (Chicago, New York, Liverpool...) are skipped: the same figures are printed in thousands of papers, and national series for them already exist. Each report keeps its market place; a later step resolves it (place, miles from the paper, tier home / nearby / regional / terminal: `scripts/markets/market_place_lookup.py`), and the panel keys price series on the place, not the paper.

## What a task is
One issue of one paper. The scope is **one issue per paper per month** (the monthly sample, below) of every paper in Chronicling America up to 1922, except papers in the big market cities: about 288,000 of 2.05 million issues, 2,872 papers, for 1870–1922 (the bound until 2026-12-13); the issues before 1870 (back to the 1730s; `scripts/markets/years.py`) add about 62,000 more. The years around each town's railroad arrival come first (rail window, `notes/rail_window.md`), then the papers of Kansas, Nebraska, Iowa, Ohio and Michigan, then all other states. Many issues have no local market report at all; such an issue is finished in a minute, at almost no cost, and whole paper-decades without one are read last (below).

## Papers left out
Papers published in the big market cities (Chicago, New York, St. Louis, Kansas City, Omaha, Minneapolis and about 40 more, listed in `data/market_cities.csv`) are not in the queue: their market reports are the city's own exchange or stockyard prices, which published series already cover. That removes 301 papers and 307,590 issues. Wire reports of the big exchanges printed in any other paper are still noted (heading, place, box) but not transcribed.

## Which issues are read (the paper screen)
A paper either prints a local market report regularly or not at all, and that can change over the years. So each paper's run is cut into decades, and a **sample** of each paper-decade is read first: every season, several years and, for a paper printed on several weekdays, different weekdays (4 issues for a weekly, up to 7 for a daily; 24,216 of 2.05 million issues in all, 2,246 of them in the five states). The queue then offers the rest of a decade only once a sample issue has a local market report. When the whole sample (and one or two extra runs in other seasons) has none, the rest is not skipped but read last, after all other open work (`scripts/queue.py`: `screen_state` "later", `LATER_PRIORITY`); one in 50 of those issues keeps its normal place, to measure what the screen misses.

**Monthly sample (since 2026-12-07).** Within an open decade only one issue per paper per month is read: the month's screen sample issue if it has one, else the first issue dated on or after the 15th (else the month's last issue before the 15th). If that issue is read and has no local market report, the next candidate of the month is offered, up to 2 more. Every other issue is never read. We study prices across towns and months, not weeks, and assume which issue is read is unrelated to price. `scripts/markets/month_sample.py` marks the issues (`month_rank` in the queue's index). This is automatic: just claim (or run the feeder).

**Weekly in the five focus states (since 2026-12-09).** In Kansas, Nebraska, Iowa, Ohio and Michigan, once the monthly issues are read, one issue per paper per week is read in every paper-decade already shown to print a local market: first a second issue each month, then the other weeks (`scripts/markets/scope_order.py --weekly`, `notes/weekly_thickening.md`). Other states follow afterwards. Nothing changes for you: read the issue you are given as usual.

## Steps (the coordinating session never opens images)
Use the **feeder**, which keeps the right number of readers running at once: as many as the person's usage budget and the clock allow, no more and no fewer.
1. **Start the feeder in the background** (Bash `run_in_background`), with the budget the human chose:
   `python3 scripts/markets/feeder.py run --who "<name>" --budget <points of the 5-hour usage meter, or window> [--week-budget <points of the weekly meter>]`
   - `--budget 10` = spend about 10 points of the 5-hour meter (from now to its reset). `--budget window` = use this 5-hour window (it stops at 95%). If the human gave a weekly share instead, add `--week-budget`.
   - The feeder claims issues 10 at a time (one commit), pre-locates them from LoC's OCR (no images, no model cost, about 10 s an issue), **finishes the issues with nothing to read itself**, and queues the flagged ones. Every 4 minutes it reads the usage meter and sets WIDTH, the number of readers that should run. It doubles WIDTH when usage is behind the budget's pace and halves it when ahead. It never goes above what the feed can keep busy or what a session runs at once (24 tested). It stops at the budget.
2. **Ask for readers:** `python3 scripts/markets/feeder.py next --who "<name>"`. It prints one `START <task_id>` block per reader to start now, each with the exact worker prompt: a compact prompt with the worker rules inline and the list of zoom images the feeder has already fetched for that issue (no model cost), so the reader opens them all in one turn, writes `issue.json` with one Write and is done (about 3 turns instead of about 16). **Start them all in one turn** (parallel Agent calls, `subagent_type: "scan-worker"`, in the background), passing the PROMPT text unchanged. `WAIT 60` means nothing is ready yet: run `next` again in a minute (Monitor with an until-loop, no bare sleep).
3. **Each time a reader finishes:** `python3 scripts/markets/feeder.py finish <task_id> --who "<name>" --tokens <the reader's token count>`. This validates its file and submits the task; if it says FIX NEEDED, send the reader back with the message and run `finish` again. Then run `next` and start whatever it prints. This keeps WIDTH readers running at all times. (A reader that works issues itself, one after another, as `scripts/lanes.py` lanes do, uses `finish <task_id> --who "<name>" --next`: it submits and prints the next issue in one command.)
4. **The end:** `next` prints `FINISHED` once the budget is spent and every reader is done. To stop early: `feeder.py stop --who "<name>"` (unread issues are released; running readers finish). `feeder.py status --who "<name>"` shows the pacing.
- Without the feeder (by hand): `queue.py claim --type market_local --batch 20 > /tmp/claim.json`, then `prelocate_batch.py /tmp/claim.json --who "<name>"`, one reader per `READ` line, then for each: `cp $W/regions.json $W/out/`, `validate_local.py $P $W/out`, `queue.py done ...`.

## Worker prompt
The feeder writes it (`scripts/markets/prefetch_zooms.py`, `reader_prompt`): the essentials of the worker rules and the output shape below, inline, then the issue's pre-fetched images (path, page_seq, page box), its `screen`, and the steps: open all images in one turn; fetch one more zoom only if a report is cut off at an edge (the exact command is given); write `$W/out/issue.json` with one Write; reply with one line: market reports, price rows, wire reports noted. Pass it to the reader unchanged.

If a zoom could not be pre-fetched, `next` says "no images pre-fetched" and prints the older prompt:
> Transcribe the local market prices in one newspaper issue. Read <your checkout>/work/types/market_local.md, section "Worker rules", and follow it exactly. Params: `$P`. Regions: `$W/regions.json`. Work dir: `$W`. Write `$W/out/issue.json` (it already exists: replace `reports`, `pages_checked` and `notes`, keep `schema`, `issue` and `screen`). Reply with one line: market reports, price rows, wire reports noted.

(Use the real paths, and the repository path of your own checkout.)

## Worker rules
1. **Look only at the flagged regions.** Do not fetch page overviews or tiles, except for a page listed in `pages_without_ocr` (see 4). For each region fetch a zoom (the feeder normally fetches these, and the overviews of rule 4, before the reader starts, with the box padded by 0.01 across and 0.10 up and down, small gaps between zooms of a page bridged; a region is widened to at least 0.17 of the page, and a continuation zoom covers what lies below it down to 0.40 under its top):
   `python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> $P $W/pages`
   If a report runs past the region's edge (cut off at top or bottom, or continued in the next column), fetch one more zoom to cover the rest. Zoom further on any unclear figure.
2. Most regions are not market reports: retail ads, articles, crop statistics. Skip those (mention them in `notes` only if they look close).
3. `distant_hint: true` means the OCR saw a big-city name. Check it yourself (rule 5).
4. For a page in `pages_without_ocr`, fetch its overview (`--overview-only --only <page_id>`); if it shows a market heading or a block of short lines ending in figures, zoom on it.
5. **Transcribe every market report, from whatever town:** prices for farm produce, live stock, grain, hay, wood, hides, wool, poultry, dairy: "Local Markets", "Home Markets", "<Town> Markets", "Corrected weekly by...", "Prices paid for produce", a dealer's buying list set as a table, a stock-yard report, another town's or a regional city's market (St. Joseph, Wichita, Peoria, Indianapolis...), a short item like "Butter sold Saturday at 20 cents". Don't judge whether a market is local. `market_place` = the town as printed for that report, with any printed state ("Toledo, Iowa"); null if none is named. A table with one price column per town is one report per column (same box), each with its own `market_place`; transcribe every column.
   **Only exception, wire reports of the big exchanges:** Chicago, New York, Boston, Philadelphia, Baltimore, Buffalo, Cleveland, Toledo (Ohio), Detroit, Cincinnati, St. Louis, Milwaukee, Minneapolis, Duluth, Kansas City, Omaha, New Orleans, Liverpool, London or any other foreign market (their stock yards too) get `"distant": true`, heading, place and box, and **no rows**. Transcribe them in full when the report is a column of a table that also has a column for a town not on this list (White Cloud | St. Joseph | St. Louis: all three), or when the paper is printed within about 50 miles of that city (the compact prompt's ISSUE block lists such cities; e.g. Toledo for Perrysburg, Cleveland for Painesville).
   Not market reports: store retail ads (skip), tax valuation lists, prize lists, crop yields, feed-value tables.
6. **Transcribe exactly what is printed; never invent rows or prices.** Write your best reading of every digit. A faint, smudged or broken digit goes in square brackets with your reading: `4[0]`, `1.[0]0`, `12[½]`. Use `?` only for a digit you cannot read at all (no reasonable reading). A bracketed guess keeps the price and flags the doubt; a `?` loses the price.
6a. **Older issues** (the study has no lower year bound since 2026-12-13; before about 1860 most of the newly added issues): a "Prices Current" or "Price Current" list is a market report like any other. Prices in shillings and pence ("4s 6d", "3/9", "York shillings"), in fractions ("37½") or marked "in gold", "currency" or "specie" (1862–1878) go in `price_text` and `per_text` exactly as printed, with their marks; never convert them to dollars (`commodities.parse_price` flags shillings and pence `shillings` and leaves them unconverted).
7. One row per printed price, prices in running text included (a paragraph of flour brands with their prices). "Wheat ... 60@65" is one row with a range; buying and selling columns are two rows. Repeat the commodity on every grade line ("Hogs — heavy", "Hogs — light").
8. If a report, part or column is labelled as buying or selling prices ("Prices paid", "We pay", "Buying", "Selling", "Retail", "Wholesale"), keep that label in the `section` of each of its rows, as printed ("Retail prices", "Buying prices for country produce"), with any other section words. If a note under the heading says what the columns mean, give each column its own row with side buying/selling, and put the note's words for that row's column in `section` ('Country produce: merchants paying', 'Wholesale', 'Retail'). Two figures joined by @ or / that the note calls two columns are two rows, not a range (notes/crop_headnote_fix.md). (The panel uses it to separate prices paid to farmers from store prices: `scripts/markets/price_side.py`, notes/price_side.md.)

## Output (`out/issue.json`)
```
{"schema": "market_local/v2", "issue": "<task_id>", "pages_checked": [3, 5],
 "reports": [
  {"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "OSKALOOSA MARKETS.", "market_place": "Oskaloosa" or null,
   "date_text": "Corrected Wednesday" or null, "source_text": "Corrected by ..." or null, "note": null,
   "rows": [{"section": null, "commodity_text": "Wheat", "grade_text": "No. 2", "price_text": "60@65", "per_text": "per bu" or null,
             "side": "buying|selling|unspecified", "legible": true}]},
  {"page_seq": 3, "bbox": [...], "distant": false, "heading": "MARKETS.", "market_place": "St. Joseph", "rows": [...]},
  {"page_seq": 6, "bbox": [...], "distant": true, "heading": "CHICAGO GRAIN", "market_place": "Chicago", "rows": []}
 ],
 "screen": {...}, "notes": "anything odd"}
```
`bbox` is in page fractions (0–1, origin top left), read from the zoom's tick marks to about ±0.01; it encloses the heading and every line. `"distant": true` marks only a wire report of the exceptions in rule 5. `feeder.py finish` repairs obvious bbox slips (four fields, swapped corners, percentages) before validating, and adds each report's resolved `place` (place, state, lat, lon, miles from the paper, tier).

**Compact form (Claude lanes).** Claude readers started by `scripts/lanes.py` write the same content as tab-separated
lines to `<work dir>/issue.tsv` instead (`P` pages line, one `R` line per report, a TAB-led line per price row, an
optional `N` notes line; the exact format is in `scripts/markets/compact_tsv.py`, `SPEC`, and in their prompt).
`feeder.py finish` converts it to `out/issue.json` (keeping `schema`, `issue` and `screen`) and validates that, so the
results are always market_local/v2 JSON. It saves about a third of the output tokens. Every other reader (solo mode,
Codex lanes, other models) writes `out/issue.json` as above; `finish` uses issue.json whenever there is no newer
issue.tsv.

## Test behind this design
`output/market_local_test/` covers 29 random issues. Reading every page (overview plus zooms) cost $0.267 per issue. This method cost $0.101 per issue and got the same local market rows: 166 of 167, with no conflicting readings. It misses passing price mentions inside local-news prose, as reading every page mostly did too.
