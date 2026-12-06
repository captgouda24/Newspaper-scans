# Text-only price extraction from OCR (test card)

You get the OCR text of one newspaper page: one printed line per row, `line number<TAB>text`, in reading order
(column by column). The OCR has errors. You do not see the image.

Task: find every **paid advertisement except classifieds** (display ads, business cards, paid reading notices, legal
notices, bank statements) and record **every price** in it. Skip news, editorials, fiction, and classified/want ads
(the short small-type ads under headings like WANTED, FOR RENT, FOR SALE, LOST).

Write one JSON line per ad to the output file (JSONL), with exactly these keys:
{"first_line": n, "last_line": n, "advertiser": "name or null", "format": "display|card|reading_notice|legal",
 "items": [ {"text": "the item as printed, short", "price_text": "verbatim", "price_cents": number|null,
             "price_high_cents": number|null, "is_range": false, "qty_for_price": 1, "unit": "each|pair|yard|lb|...|other",
             "regular_price_cents": number|null, "kind": "item|rate"} ]}
Only priced items go in `items`; an ad with no price gets no line. Transport fares and freight rates go in `items` with
`kind: "rate"`.

Price rules (same as the project's ads_page rules):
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

OCR rules:
- Copy prices exactly as the OCR gives them. Letter-o-for-zero has already been fixed in the text.
- **Never repair a garbled figure** ("1Zc", "$2.7S", "1?c"): put it in `price_text` as given and set `price_cents: null`.
- **Shared prices: one item per listed product, always.** When one price covers a list ("29c" over a list of kettles,
  "10c each" or "10c a copy" over song titles, "Tickets $5.00" for a ball), write every listed product or title as its own
  item with that price. Never one item for the group. A list of 20 song titles at 10c is 20 items.
- **One item per price.** "Porch Rockers $1.00, $1.50 and $2.25" is three items (one per price, with the size or grade in
  `text` if printed). Only a range ("$10 to $25") stays one item with `is_range: true`.
- **Every figure counts.** Before writing, go through each ad's lines once more and check that every price in it
  ($, c, cts, cents, ¢, "free") is in an item: sale prices, "regular"/"value" prices (in regular_price_cents of the same
  item), per-package prices in grocery lists, admission prices, fares.
- Don't invent items or prices that are not in the text.

**Completeness check (required).** After writing the file, run
`python3 /tmp/claude-0/s/359286754046/scratchpad/textpass/check.py <page file> <your output file>`.
It lists lines whose price figures are not yet in any item. For each one that belongs to a paid non-classified ad, add
the missing items (rewrite the file once, with all additions). Prices in regular/worth phrases go in regular_price_cents.
Run the check once more and stop; don't chase lines that are news, classifieds, or already-correct shared prices.
Copy fractions as printed in the text ("121/2C", "37/2c"); never change the figures.
