# Task type `market_local`: local market prices in one issue (top priority)

Version: v1 (2026-12-06). Output schema `market_local/v1`. Don't edit this file in a collaborator session: everyone's output must be comparable.

## Why this matters
The project wants the prices farmers actually got or paid **in their own town**: wheat, corn, oats, hogs, butter, eggs and the rest, as printed in the local paper ("Local Markets", "Corrected weekly by J. Smith, grocer"). Comparing towns on the same date measures trade costs. Prices at distant big-city markets (Chicago, Kansas City, Omaha, New York...) are not wanted: national series for those already exist.

## What a task is
One issue of one small-town paper (Kansas, Nebraska, Iowa, Ohio, Michigan; 1870–1922), the issue nearest the 15th of a month. Quarterly months come first. Many issues have no local market report at all; such an issue is finished in a minute, at almost no cost.

## Steps (the coordinating session never opens images)
These tasks are cheap: most issues need no images at all, and a flagged issue costs about $0.10 of reading. So work **wide**: 20 issues at a time, every worker at once.
1. **Claim 20 at once**, saving the list: `python3 scripts/queue.py claim --who "<name>" --type market_local --batch 20 > /tmp/claim.json`
2. **Pre-locate the whole batch in one command** (no images, no model cost; about 10 seconds an issue, so 3–4 minutes for 20):
   `python3 -I scripts/markets/prelocate_batch.py /tmp/claim.json --who "<name>" --notes "<budget; usage meter reading>"`
   It reads LoC's OCR for each issue in turn and flags the regions that may hold a market report. Issues with **nothing to read are validated and finished for you** (`DONE` lines). For the rest it prints `READ <task_id> <params_file> <workdir> <n regions>` and writes the list to `/tmp/claim.json.to_read.json`.
3. **Start one scan-worker for every `READ` issue, all in the same turn** (parallel Agent calls, `subagent_type: "scan-worker"`), with the prompt in "Worker prompt" below. Usually 5–10 workers per batch of 20. Don't start them a few at a time.
   - While they run, claim and pre-locate the **next** batch of 20 (steps 1–2), so the next workers are ready when these finish.
4. When a worker returns, check its file with the validator; send it back to fix any problem it reports.
5. Finish each read issue:
   `cp $W/regions.json $W/out/`
   `python3 -I scripts/markets/validate_local.py $P $W/out`
   `python3 scripts/queue.py done --who "<name>" --id <task_id> --results $W/out --items <local price rows> --tokens <worker tokens> --notes "<regions; problems; usage meter reading>"`
   (`$P` is the params file and `$W` the workdir from the `READ` line.)
   - `prelocate.py $P $W` on one issue does step 2 by hand, if ever needed.

## Worker prompt
> Transcribe the local market prices in one newspaper issue. Read /home/user/newspaper-scans/work/types/market_local.md, section "Worker rules", and follow it exactly. Params: `$P`. Regions: `$W/regions.json`. Work dir: `$W`. Write `$W/out/issue.json` (it already exists: replace `reports`, `pages_checked` and `notes`, keep `schema`, `issue` and `screen`). Reply with one line: local reports, local price rows, distant reports.

(Use the real paths, and the repository path of your own checkout.)

## Worker rules
1. **Look only at the flagged regions.** Do not fetch page overviews or tiles, except for a page listed in `pages_without_ocr` (see 4). For each region fetch a zoom:
   `python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> $P $W/pages`
   If a report runs past the region's edge (cut off at top or bottom, or continued in the next column), fetch one more zoom to cover the rest. Zoom further on any unclear figure.
2. Most regions are not market reports: retail ads, articles, crop statistics. Skip those (mention them in `notes` only if they look close).
3. `distant_hint: true` means the OCR saw a big-city name. Check it yourself: a market in a distant city gets `"distant": true`, its heading, place and box, and **no rows**.
4. For a page in `pages_without_ocr`, fetch its overview (`--overview-only --only <page_id>`); if it shows a market heading or a block of short lines ending in figures, zoom on it.
5. **What counts as local:** prices in the paper's own town or nearby towns, for farm produce, live stock, grain, hay, wood, hides, wool, poultry, dairy: "Local Markets", "Home Markets", "<Town> Markets", "Corrected weekly by...", "Prices paid for produce", a dealer's buying list set as a table, a local stock-yard report in a stock-yard town, a short item like "Butter sold Saturday at 20 cents". If unsure whether a market is local, record it as local and say why in `note`.
   Not market reports: store retail ads (skip), tax valuation lists, prize lists, crop yields, feed-value tables.
6. **Transcribe exactly what is printed; never infer.** An unclear character is `?` in `price_text`. A wrong number is worse than a missing one.
7. One row per printed price. "Wheat ... 60@65" is one row with a range; buying and selling columns are two rows. Repeat the commodity on every grade line ("Hogs — heavy", "Hogs — light").

## Output (`out/issue.json`)
```
{"schema": "market_local/v1", "issue": "<task_id>", "pages_checked": [3, 5],
 "reports": [
  {"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "OSKALOOSA MARKETS.", "market_place": "Oskaloosa" or null,
   "date_text": "Corrected Wednesday" or null, "source_text": "Corrected by ..." or null, "note": null,
   "rows": [{"section": null, "commodity_text": "Wheat", "grade_text": "No. 2", "price_text": "60@65", "per_text": "per bu" or null,
             "side": "buying|selling|unspecified", "legible": true}]},
  {"page_seq": 6, "bbox": [...], "distant": true, "heading": "CHICAGO GRAIN", "market_place": "Chicago", "rows": []}
 ],
 "screen": {...}, "notes": "anything odd"}
```
`bbox` is in page fractions (0–1, origin top left), read from the zoom's tick marks to about ±0.01; it encloses the heading and every line.

## Test behind this design
`output/market_local_test/` covers 29 random issues. Reading every page (overview plus zooms) cost $0.267 per issue. This method cost $0.101 per issue and got the same local market rows: 166 of 167, with no conflicting readings. It misses passing price mentions inside local-news prose, as reading every page mostly did too.
