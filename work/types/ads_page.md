# Task type `ads_page`: find and transcribe every ad on a newspaper page

Version: v2 (2026-12-05). Output schema `ads_page/v2`. v2 records every individual ad, including each classified ad, as its own record, and keeps the full verbatim text of every ad (`full_text`); v1 grouped a classified column into one record and kept only item lines. Don't edit this file in a collaborator session: everyone's output must be comparable.

## Why pages, not detector crops
A recall audit (`output/ads_recall/summary.md`) found that Newspaper Navigator boxes cover only 45% of hand-labelled ads, and NN plus the American Stories layout model 66%. Neither finds classified columns, legal notices or reading notices. So the unit of work here is a whole page: you find every ad yourself, record where it is, and transcribe it with the same record fields and rules as `ads_transcribe` v2.

## What a task is
A task lists one or more Chronicling America pages (`pages` in params: `page_id`, `iiif_base`, `lccn`, `pub_date`, `page_seq`). For each page you write one record per ad plus one page summary. A page takes roughly as long as a 25-ad crop task when it holds 20-40 ads; pages full of classifieds or legal notices take longer.

## Steps
1. `queue.py claim` prints `params_file` and `workdir`. Below, `/tmp/task` stands for the `workdir` and `/tmp/task/params.json` for `params_file`.
2. Fetch the pages (rate-limited, about 1 request per second to tile.loc.gov):
   `python3 -I scripts/ads/fetch_page_tiles.py /tmp/task/params.json /tmp/task/pages`
   For each page this writes `pages/<page_id>/overview.jpg` (the whole page at 1600 px with a page-fraction grid every 0.05, labels every 0.1), the tiles `tile_r<R>c<C>.jpg` (overlapping pieces at or near native resolution; R counts rows from the top, C columns from the left) and `tiles.json` (each tile's page-fraction `box` and `core`). Every tile and zoom has page-fraction ticks on all four edges (every 0.01, labelled every 0.05) and its extent printed in the top-left corner, so you can read coordinates straight off the image.
   The fetcher looks up each issue on loc.gov (one request per issue) to find the right page images. Page counts in params are estimates: if it prints that a page does not exist ("the issue has only N pages"), write only that page's summary with `fetch_failed: true` and `page_notes: "page does not exist; issue has N pages"`. If an issue has **more** pages than the task covers, say so in `--notes` when you finish (e.g. "issue has 10 pages; task covered 7-8").
   If a page fails after retries (`index.json` says `fetch_failed`), write only its page summary with `fetch_failed: true` and say so in the notes. If `tiles.json` has a `note` that the batch was reissued, check that the paper, date and page match params.
3. For each page, do steps A-E below. Write records to `/tmp/task/out/<page_id>/a001.json`, `a002.json`, ... and the summary to `/tmp/task/out/<page_id>/page.json`.
4. Validate and fix anything reported:
   `python3 -I scripts/ads/validate_page.py /tmp/task/params.json /tmp/task/out`
5. Finish:
   `python3 scripts/queue.py done --who "<name>" --id <task_id> --results /tmp/task/out --items <number of ads> --notes "<problems>"`

### A. Inventory from the overview (before reading any tile)
Open `overview.jpg`. Count the page's text columns and number them 1, 2, ... from the left. Then go **column by column, top to bottom**, and list every block that is or may be an ad, with a rough box in page fractions read off the grid. Write the list down (in your notes or a scratch file) as the inventory: `a001 col 1 0.02-0.16 x 0.05-0.30 display "Ayer's"`. Number ads in this reading order: column 1 top to bottom, then column 2, and so on. An ad spanning several columns gets its number when you reach it in its leftmost column.
Things to look for on the overview: ruled boxes, large or display type, cuts and logos, stacked one-inch cards, a column of small paragraphs with bold first words (classifieds, cards), dense small type under "NOTICE", "SHERIFF'S SALE", "Executor's Notice", "Statement of the condition of" (legal), and paragraphs in news columns that end with a store name, a price or "adv." (reading notices; these are often only visible in the tiles, so step C sweeps for them).

### B. Transcribe each inventory entry
Take the entries in order. For each, open the tile that contains it (use the tile `box` values in `tiles.json`, or the printed extent). Refine the bounding box from the tile's edge ticks and transcribe it under the rules below.
- **An ad that spans two or more tiles** is recorded once. Fetch one zoom of its whole box rather than piecing it together from tiles:
  `python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> /tmp/task/params.json /tmp/task/pages`
  (coordinates are fractions of the **page**). A zoom of up to about 2000 native px on its long side comes back at native resolution; a larger one is downscaled, so for a big ad zoom on its price column separately.
- Use zooms freely for small type, price columns and any figure you aren't sure of.

### C. Sweep the tiles for anything the overview missed
Go through **every** tile in order (r1c1, r1c2, ... ), including tiles the overview shows as news or tables: reading notices and one-line wants hide in news columns. In each, read every block of text outside the ads you already recorded and ask whether it is paid: a classified paragraph, a card, a legal notice, or a reading notice in a news column. Add each new ad to the end of the inventory (`a0NN`, numbering continues; order doesn't matter for new finds) and transcribe it.
**Avoiding double counting across tile overlaps.** Neighbouring tiles overlap by about 8%, so an ad near a tile edge appears in two tiles.
- Before adding an ad, compare its box with the boxes already recorded. If it overlaps a recorded box, it is the same ad: don't add it, but correct the recorded box if the tile shows it better.
- When sweeping a tile, add a new ad only if its **centre** lies inside that tile's `core` box (in `tiles.json`). The core boxes split the page without overlap, so each ad has exactly one tile responsible for it.
- An ad that continues from the bottom of one column to the top of the next (common for legal notices and long readers) is **one** ad; give it the box of its larger part and mention the continuation and its box in `notes`.

### D. Self-check: count per column
Go back to the overview. For each column, count the ads whose box starts in that column (top-left corner), and compare with the number of your records whose `columns[0]` is that column. Record both lists in `page.json` (`column_counts_overview`, `column_counts_records`). For any column where they differ, look again at the tiles of that column and fix the records (a missing ad, an ad recorded twice, a classified block split or merged differently). Explain any difference you leave in `page_notes`.

### E. Page summary
Write `page.json` (schema below), with how many tiles and zooms you looked at.

## Mechanics that save usage (v2.1 draft on branch claude/efficiency; output unchanged)
- **Open images in batches.** Open all tiles of one column, or one row, in a single turn with parallel reads, rather than one image per turn. Every turn re-sends the whole conversation.
- **Write records in batches.** Write all records for a page (or for one column of a busy page) with one script call that creates the `aNNN.json` files. Don't make one tool call per ad. The file layout stays the same, so the validator is unchanged.
- **Record cost.** Pass `--tokens <sum of the token counts your subagents reported>` to `queue.py done`.
- **Very large ads.** A single ad taking more than about a quarter of the page, or showing more than about 40 prices, is handled in chunks; see "Very large ads" below.

## Very large ads (draft)
Full-page price lists are where items get dropped: omissions rise with ad length (`notes/efficiency.md`, section 14). For such an ad:
1. In the inventory, mark it `big` with a rough count of its price lines.
2. Split its box into horizontal bands, each up to about 2000 native px tall and holding roughly 20-40 price lines. Use one zoom per band.
3. Transcribe each band as its own unit, using a fresh subagent for each band if the page uses subagents. A price line belongs to the band that contains the centre of that line, which is the same rule as tile cores.
4. Join the bands' text in reading order into the ad's single record (`full_text` and items), and say in `notes` how many bands there were.
5. Check: count the price-like strings in the joined `full_text` and in the image's price columns. Re-read any band where the counts differ.

## What counts as an ad (one record each)
Record every paid notice on the page. Use `format` for the physical form and `ad_kind` for the business.
- `display`: an ad set apart by rules, display type or a cut. Includes full-page ads, railroad timetables and schedules, theatre programmes, and the paper's own ads for job printing or subscriptions.
- `card`: a small professional or business card (a few lines: lawyer, doctor, dentist, insurance, a one-line store notice), when set alone. Lodge and society meeting cards count as cards (`ad_kind: other`).
- `classified`: small want ads, business notices, candidate announcements, lost-and-found, rooms, help wanted and the like. **One record per individual classified ad**, never one per column. Each gets its own box (the lines it occupies), its own advertiser (the name or address printed, often at the end: "Apply to J. Smith, 14 Main st."; null if only a box number), its own items and prices, and `section_heading` (the heading above it, verbatim: "WANTED", "FOR SALE", "Business Locals"; null if none). Choose `ad_kind` from what the ad is (a house for rent is `real_estate`, a cow for sale is `classified`, a dentist's card is `services`). A dense classified page can hold over a hundred records; that is expected.
- `legal`: paid legal notices (sheriff's, trustee's, executor's and administrator's notices, citations, summonses, ordinances, election notices, bank statements of condition, notices to creditors). **One record per notice** (each notice has its own heading or caption). `ad_kind: legal_notice`, except bank statements (`bank_finance`). Items: what the notice offers or concerns (the land, goods or estate for sale; "estate of John Smith"), unpriced unless a price, fee or amount is printed. Long bank statements: record the bank as advertiser and the totals (resources, deposits, capital) as items with `price_text` verbatim, `unit: "other"`.
- `reading_notice`: paid advertising set as news text: patent-medicine testimonials as articles, locals that push a store or product ("Fresh oysters at Brown's", "See our new line of hats"), items marked "adv.", "advertisement" or "(Adv.)". One record per notice; a run of separate paid locals gives one record each. If you're unsure whether a local is paid, record it with `notes: "possible reading notice"`.
- **Not ads:** the masthead and the paper's terms and rate box, news, editorials, serial fiction, poems, church and court calendars, market-price tables (set `contains_market_table` only when an ad contains one; a stand-alone market report is not recorded here), unpaid announcements of events. If you can't decide, record it with `notes` explaining the doubt rather than leaving it out.
- Separately ruled ads stacked under a directory heading ("SUMMER RESORTS", "HOTELS") are separate `display` or `card` records, one per ruled ad; `classified` is for unruled runs of small paragraphs.
- A ruled box holding two or more separate ads gives one record **per ad**, each with its own box. (This differs from `ads_transcribe`, where the detector's box was the unit.)

## Transcription rules (same as `ads_transcribe` v2)
- **Transcribe what is printed; never infer.** If a price, name or town is not legible, use `null` and say so in `notes`. A wrong value is worse than a missing one.
- **Never guess a missing digit.** "1?c" is `price_text: "1?c"` with `price_cents: null`.
- **One item per product or service the ad names, priced or not.** "Dry goods, notions, shoes" with no prices gives three items with `priced: false`. A price list gives one item per line. List the products in the order printed. For very long unpriced lists (a whole column of goods), still record every one.
- **`priced`:** true if a price, or a discount from a price, is printed for that item; otherwise false, with all price fields null.
- **Prices:**
  - `price_text` is verbatim as printed, e.g. "3 for 25c", "$1.19", "10c lb", "two for 5 cents".
  - `price_cents` is the number of cents in that price as a number: "$1.19" → 119; "3 for 25c" → 25; "2 1/2c" → 2.5.
  - `qty_for_price` is how many units that price buys: "3 for 25c" → 3; "10c lb" → 1; "$1.19" → 1.
  - `unit` is the unit the quantity is in, normalized to: lb, oz, doz, each, pair, yd, gal, qt, pt, bu, bbl, sack, can, pkg, box, bar, bottle, loaf, ton, cwt, set, suit, pc, week, month, year, other. Use week, month or year for prices per period (rent, board, subscriptions, wages). If the unit isn't stated, use "pair" for goods sold in pairs (shoes, hose, gloves), "each" for other countable goods, and null otherwise.
  - `size_text` holds pack size or weight if printed separately, e.g. "24-lb sack", "No. 2 can".
  - `regular_price_cents` holds a crossed-out, "regular" or "was" price when printed.
  - For a range ("$10 to $25"), set `price_cents` to the low end, `price_high_cents` to the high end, and `is_range: true`.
  - For a discount rather than a price ("1/4 off", "20% discount"), add the item with `price_cents: null` and `discount_text` set.
  - Several prices on one line (sizes, grades): one item per price, each with its own `text`.
  - "Worth", "value" or "regular" prices go in `regular_price_cents` (low end if a range), never in `price_cents`. If only a "worth" price is printed, `priced` is true, `price_cents` is null and `price_text` is the printed phrase.
  - "FREE": `priced: true`, `price_text: "FREE"`, `price_cents: 0`. A gift that comes with a purchase is an unpriced item, with the condition in `discount_text` ("free with $5 purchase").
  - Interest rates and percentages that are not discounts ("4% on savings"): `priced: true`, `price_text` verbatim, `price_cents: null`, `unit: "other"`.
- **Brands:**
  - `brand` is any brand or trade name attached to the product ("Arbuckle's", "Gold Medal", "Coca-Cola", "Uneeda").
  - `branded: true` if there is a brand; `false` for generic goods ("granulated sugar", "No. 1 potatoes", "men's shoes").
- **Advertiser:** the business placing the ad. `town` and `state` are filled only if printed in the ad; don't infer them from the paper's town. Put street addresses verbatim in `address_text`. Write `town` and `state` exactly as printed ("S. C.", "O."); don't expand abbreviations.
- **`ad_kind` (choose one):** `retail_store` (a local store selling goods), `mail_order` (catalog or order-by-mail), `manufacturer_brand` (national brand advertising with no local seller named), `patent_medicine`, `services` (professional, repair, undertaker, hotel, restaurant), `real_estate`, `transport_travel`, `bank_finance`, `entertainment`, `auction_or_public_sale`, `legal_notice`, `classified` (small want ads), `other`. (`not_an_ad` exists only for a record you made and then judged not to be an ad; prefer deleting it.)
- **Transport rates (freight, express, passenger fares):** railroad, steamboat, express and interurban ads often print rates between named places, e.g. "Round trip to Atlanta $3.50" or "Freight rates on cotton to Savannah 45c per 100 lbs". Record each in `rates`, not `items`. Freight and express rates matter most; transcribe every one you see, whatever the `ad_kind`.
  - `mode`: rail, steamboat, express, interurban or other.
  - `kind`: freight, express or passenger.
  - `commodity`: for freight and express; null for passengers.
  - `rate_cents` and `unit`: unit is one of per_100lb, per_ton, per_car, per_bbl, per_bu, per_head, per_trip, other.
  - `round_trip`: true when the fare covers the return journey ("round trip", "returning next day", "good to return until"). `valid_text`: dates or limits.
  - If no mode is printed, use `rail` only when the advertiser's printed name is a railroad or railway; otherwise `other`.
  Set `has_prices` true exactly when at least one item has `priced: true`. Rates don't count. An ad can have rates and no items.
- **Market reports:** a dealer's or warehouse's ad that quotes prices it pays: use the ad's own kind, set `contains_market_table: true`, and transcribe the rest of the ad.
- **Conflicting or vague prices:** if the ad prints two different prices for one item (a misprint), put both in `price_text` and leave `price_cents` null. Don't compute prices from phrases like "worth double" or "never sold under 15c"; keep the words in `price_text` with `price_cents` null.
- **Overall flags:** `legible` is "yes", "partly" or "no". `cut_off: true` if part of the ad is missing from the scan (trimmed page edge, torn or blacked-out area, lost in the gutter).

## Boxes
- `bbox` is `[x0, y0, x1, y1]` in fractions of the page (0-1, origin top left), read from the tile or zoom edge ticks, to about ±0.005. Read y from the nearest labelled tick on the tile edge, not by eye from the overview: in the pilot, short readers boxed from memory were off by 0.03-0.05. It should enclose the whole ad including its rule or border, and nothing of neighbouring ads.
- `columns` is `[first, last]`: the text columns the ad occupies, numbered from the left as in step A.
- For a classified ad, the box covers that ad's lines only.

## Full text
Every record carries `full_text`: the whole ad transcribed verbatim, every word, figure, name, address, slogan and price, in reading order, with original spelling, abbreviations and punctuation. Don't summarize or skip boilerplate; for a long legal notice transcribe it all. Mark an illegible word `[?]` and an illegible stretch `[illegible: about N words]`. Structured fields (advertiser, items, prices, rates) are extracted from `full_text` and must agree with it. Pictures and logos: describe in brackets, e.g. `[cut: a stove]`.

## Output schema
One file per ad, `out/<page_id>/aNNN.json` (`validate_page.py` enforces it):
```json
{
  "schema": "ads_page/v2",
  "page_id": "string (from params)", "ad_id": "<page_id>_a001",
  "lccn": "string", "pub_date": "YYYY-MM-DD", "page_seq": 0,
  "bbox": [0.0, 0.0, 0.0, 0.0], "columns": [1, 1],
  "format": "display|card|classified|legal|reading_notice",
  "section_heading": "string|null (heading above a classified or directory ad, verbatim)",
  "full_text": "the ad's entire text, verbatim, in reading order; line breaks as \\n; illegible words as [?]",
  "found_in": "overview|sweep",
  "legible": "yes|partly|no", "cut_off": false,
  "ad_kind": "retail_store|...|other",
  "contains_market_table": false,
  "has_prices": true,
  "advertiser": {"name": "string|null", "address_text": "string|null", "town": "string|null", "state": "string|null",
                 "branch_or_chain": false, "phone_text": "string|null"},
  "sale_dates_text": "string|null",
  "items": [
    {"text": "the item's line as printed (short)", "product": "generic product, lower case (e.g. 'sugar, granulated')",
     "brand": "string|null", "branded": false, "priced": true,
     "price_text": "string|null", "price_cents": 0, "price_high_cents": null, "is_range": false,
     "qty_for_price": 1, "unit": "lb", "size_text": "string|null",
     "regular_price_cents": null, "discount_text": null, "legible": "yes|partly"}
  ],
  "rates": [
    {"text": "as printed (short)", "mode": "rail|steamboat|express|interurban|other", "kind": "freight|express|passenger",
     "origin": "string|null", "destination": "string|null", "commodity": "string|null",
     "rate_text": "string", "rate_cents": 0, "unit": "per_100lb|per_ton|per_car|per_bbl|per_bu|per_head|per_trip|other",
     "round_trip": false, "valid_text": "string|null"}
  ],
  "notes": "string",
  "transcriber": {"who": "collaborator name", "model_note": "model shown in your session, if visible", "zoom_used": false}
}
```
One page summary, `out/<page_id>/page.json`:
```json
{
  "schema": "ads_page/v2", "page_id": "string", "lccn": "string", "pub_date": "YYYY-MM-DD", "page_seq": 0,
  "fetch_failed": false,
  "n_columns": 7,
  "n_ads": 0,
  "column_counts_overview": [3, 2, 0, 0, 1, 4, 6],
  "column_counts_records": [3, 2, 0, 0, 1, 4, 6],
  "tiles_viewed": 12, "zooms": 5,
  "page_notes": "string (page condition, differences left in the column check, doubtful reading notices)",
  "transcriber": {"who": "collaborator name", "model_note": "string"}
}
```
`n_ads` is the number of ad files; `column_counts_records[i]` is the number of records with `columns[0] == i+1`. A page with no ads gets `page.json` with `n_ads: 0` and no ad files.

## Self-checks before `done`
- Every page in params has a `page.json`, and its `n_ads` matches the ad files.
- The per-column counts (step D) agree, or `page_notes` explains why not.
- No two records cover the same ad (the validator warns about boxes that overlap heavily).
- `has_prices` is true exactly when some item has `priced: true`. Every product or service the ad names is an item, priced or not.
- Every record has a non-empty `full_text`, and every price in `items` and `rates` appears in it.
- Re-read the 3 items with the largest `price_cents` on the page against the image at zoom. Decimal-point errors ($1.25 read as $125, or 12½c read as 125c) are the most damaging mistake.
