# Task type `ads_transcribe`: transcribe newspaper ads into structured records

Version: v2 (2026-12-05). v2 records every product or service an ad names, priced or not; v1 recorded priced lines only. The version string goes into every output record. Don't edit this file in a collaborator session: everyone's output must be comparable.

## What a task is
A task is a list of about 25 ad regions. Each region was detected on a Chronicling America page by the Library of Congress's Newspaper Navigator. Your session reads each ad image and writes one JSON record per ad, following the schema below. A pilot task takes roughly 30–60 minutes.

## Steps
1. `queue.py claim` copies the task's parameter file to a local folder and prints its path as `params_file`, along with a `workdir`. Below, `/tmp/task` stands for that `workdir`, and `/tmp/task/params.json` for `params_file`.
2. Fetch the crops (rate-limited; at most about 1 request per second to tile.loc.gov):
   `python3 -I scripts/ads/fetch_crops.py /tmp/task/params.json /tmp/task/crops`
   This writes `crops/<ad_id>.jpg` plus `crops/index.json`. If some crops fail after retries, they are listed as `"fetch_failed"`. Record those ads with `legible: "no"` and the note `fetch failed`.
3. Look at each crop image, one at a time, and write its record to `/tmp/task/out/<ad_id>.json`.
   - If the type is too small to read with confidence, fetch a zoomed piece of the ad:
     `python3 -I scripts/ads/fetch_crops.py --zoom <ad_id> <x0> <y0> <x1> <y1> /tmp/task/params.json /tmp/task/crops`
     The coordinates are fractions (0–1) of the crop. Use zooms freely for price columns and small print.
   - The `ocr_hint` field in params is the Library of Congress's existing OCR. It's noisy and has no punctuation. Use it only to find words; never copy a price from it without seeing it in the image.
4. Validate, and fix anything reported:
   `python3 -I scripts/ads/validate.py /tmp/task/params.json /tmp/task/out`
5. Finish:
   `python3 scripts/queue.py done --who "<name>" --id <task_id> --results /tmp/task/out --items <number of ads> --notes "<problems>"`
   Put in the notes anything a reviewer should know: ads cut off by the detector, recurring abbreviations you weren't sure about, ads that span two boxes.

## Transcription rules
- **Transcribe what is printed; never infer.** If a price, name or town is not legible, use `null` and say so in `notes`. A wrong value is worse than a missing one.
- **Never guess a missing digit.** "1?c" is `price_text: "1?c"` with `price_cents: null`.
- **One item per product or service the ad names, priced or not.** "Dry goods, notions, shoes" with no prices gives three items with `priced: false`. A price list gives one item per line. List the products in the order printed. For very long unpriced lists (a whole column of goods), still record every one.
- **Every ad box gets a record,** whatever kind of ad it is. If the box is a column of many small ads, use `ad_kind: classified` and list each small ad as an item whose `text` is the ad's first line, with the advertiser's name in `brand` only if it's a trade name; otherwise in `text`.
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
- **A box holding two or more separate ads** (not a classified column): one record for the box. Set `advertiser` to the first ad's advertiser, give each item an extra field `"advertiser": "name as printed"`, and say in `notes` how many ads the box holds.
- **`ad_kind` (choose one):**
  - `retail_store`: a local store selling goods
  - `mail_order`: catalog or order-by-mail
  - `manufacturer_brand`: national brand advertising with no local seller named
  - `patent_medicine`
  - `services`: professional, repair, undertaker, hotel, restaurant
  - `real_estate`
  - `transport_travel`
  - `bank_finance`
  - `entertainment`
  - `auction_or_public_sale`
  - `legal_notice`
  - `classified`: small want ads
  - `other`
  - `not_an_ad`: the box is news, a table or a picture
- **Transport rates (freight, express, passenger fares):** railroad, steamboat, express and interurban ads often print rates between named places, e.g. "Round trip to Atlanta $3.50" or "Freight rates on cotton to Savannah 45c per 100 lbs". Record each in `rates`, not `items`. Freight and express rates matter most; transcribe every one you see, whatever the `ad_kind`.
  - `mode`: rail, steamboat, express, interurban or other.
  - `kind`: freight, express or passenger.
  - `commodity`: for freight and express; null for passengers.
  - `rate_cents` and `unit`: unit is one of per_100lb, per_ton, per_car, per_bbl, per_bu, per_head, per_trip, other.
  - `round_trip`: true when the fare covers the return journey ("round trip", "returning next day", "good to return until"). `valid_text`: dates or limits.
  - If no mode is printed, use `rail` only when the advertiser's printed name is a railroad or railway; otherwise `other`.
  Set `has_prices` true exactly when at least one item has `priced: true`. Rates don't count. An ad can have rates and no items.
- **Market reports:** a local market-price table (prices paid for wheat, eggs and so on) is not transcribed here; it's a separate task type. Set `contains_market_table: true`. If the box is only the table, `ad_kind` is `not_an_ad`; if it is an ad that includes a table (a warehouse or dealer quoting prices it pays), use the ad's own kind and transcribe the rest of the ad.
- **Conflicting or vague prices:** if the ad prints two different prices for one item (a misprint), put both in `price_text` and leave `price_cents` null. Don't compute prices from phrases like "worth double" or "never sold under 15c"; keep the words in `price_text` with `price_cents` null.
- **Overall flags:** `legible` is "yes", "partly" or "no". `cut_off: true` if the box clearly cuts through the ad.

## Output schema (one JSON object per ad; `validate.py` enforces it)
```json
{
  "schema": "ads_transcribe/v2",
  "ad_id": "string (from params)",
  "lccn": "string", "pub_date": "YYYY-MM-DD", "page_seq": 0,
  "legible": "yes|partly|no", "cut_off": false,
  "ad_kind": "retail_store|...|not_an_ad",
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

## Self-checks before `done`
- Every ad in params has exactly one output file, including illegible ads and ads whose fetch failed.
- `has_prices` is true exactly when some item has `priced: true`. Every product or service the ad names is an item, priced or not.
- Re-read the 3 items with the largest `price_cents` in the task against the image at zoom. Decimal-point errors ($1.25 read as $125, or 12½c read as 125c) are the most damaging mistake.
