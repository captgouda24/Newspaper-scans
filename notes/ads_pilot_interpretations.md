# Ads pilot: cases the instructions did not cover, and what workers chose

Collected from pilot worker reports; to be settled into ads_transcribe v3 after the pilot (not mid-pilot, so pilot output stays comparable).

## From workers A and B (settled in v2 on 2026-12-05)
Several prices on one line, worth/value prices, FREE, gifts with purchase, interest rates, per-week/month/year units, boxes with two ads, verbatim state abbreviations, rate mode and round trip, pair units, ads containing market tables, misprinted prices, vague prices ("worth double").

## From worker F (ADP003, ADP013)
- "30c X, 2 for 31c" (one-cent sale): two items, qty 1 and qty 2.
- "For 10c you can buy a, b, c": one priced item per product.
- One price covering many variants (keg list for 15 liquors): price once, variants as unpriced items. OPEN: should each variant carry the shared price?
- "$X and up": price_cents = X, not a range. OPEN: add a flag `and_up`?
- Dealer buying prices in prose; tobacco warehouse sale results: contains_market_table true, not itemized.
- Bank balance sheets: not itemized; interest rate only.
- No ad_kind category: newspaper self-promotion and rate boxes -> other; help wanted -> classified; insurance -> bank_finance. OPEN: add `insurance`, `employment`.
- "One fare plus 25 cents": rate_cents null.
- Free paper with subscription: gift with purchase.
- Jars: unit other. OPEN: add `jar`.
- Blotted digits: "?" with price_cents null (per rules).
- German-language ads: text in German, product in English. OPEN: add a `language` field.

## From worker D (ADP010, ADP017)
- "Worth / values / sold up to $X": regular_price_cents = X (low end of a list). Unclear per-piece vs per-pair: null.
- Cash vs credit prices and installment terms ($1 down, $1 weekly): separate items; weekly payments unit week.
- Free services with a purchase (delivery, set-up, storage): unpriced, condition in discount_text. Unconditional "free of charge": price 0.
- One fare covering several destinations: one rate per destination.
- Products sharing one price: one priced item per named product; a bundle price stays one item. (Differs from worker F, who priced the group once and listed variants unpriced. OPEN: pick one; D's rule is simpler for analysis.)
- "Per yard"/"per pound" implied but not printed: unit null.
- Schools, utilities, hauling: services. Insurance agent: bank_finance.
- Box of several ads of different kinds: first ad's ad_kind.
- Region label: params' `region` is the nearest candidate centre within 150 miles, so Washington, D.C. papers are labelled Harrisburg (about 95 mi, just nearer than Richmond). Not a bug. One title (sn85025007) has place "Alexandria, D.C." in NN but title coordinates near Edgefield, S.C.; check.

## From worker C (ADP009, ADP012)
- Securities and loans (stock, bond yields, loan terms): like interest rates (priced, price_cents null, unit other).
- Former prices that are not one clear regular price ("formerly sold up to $X", "worth up to $1.50", "made to sell at $25 and $32.50"): discount_text, regular_price null. (Conflicts with D, who put "worth up to" in regular_price_cents. OPEN.)
- Half price: regular price only, price_cents null (not computed).
- Upper bound only ("to $84"): priced, price_cents null.
- "At same price" as another item: price_cents null.
- Half-dozen prices: qty 6, unit each. Potatoes per peck/bushel: qty in printed pounds. Meat with no printed unit: null. German "die Elle": other.
- "Several prices, X to Y": one item per listed price plus one range item.
- Free lecture, admission, alterations: price 0. Free gift boxing: gift with purchase.
- Columns of display ads (amusements column, business-card column): multi-ad box with per-item advertiser, not classified.
- Electric railway fare: mode rail. (Instructions have `interurban`; v3 should say electric/street railways are interurban.)
- Advertiser name cut off: null.
- Size note: one full-page furniture ad had 356 items; full-page ads exhaust a worker's context. Bulk tasks should be sized by ad area, not ad count.

## From worker I (ADP005)
- Lot price with a regular price for a different quantity ("3-50c Neckties $1", "10c cans 2 for 15c"): regular_price null; set it only when it covers the same quantity as the sale price. (OPEN: v3 could add regular_qty.)
- Two sizes, two prices, pairing not stated ("quarts and half-gallon 75 and $1 a dozen"): one item per price, each naming both variants.
- Comparison prices the advertiser is not offering (competitor's price, old cotton price): not items.
- "Usually about $1.50": price_cents null.
- Per acre, subscription to a fixed date: unit other. Price repeated on continuation lines: one item.

## From worker J (ADP019)
- Rents with no printed period: unit null. Broken last digits "10.0?": price_cents null.
- Former price missing its decimal point ("$750" for $7.50): regular price null; paired sale and former prices in printed order.
- "Never sold for less than $X", "made to sell for $X", "sold everywhere for $X": regular prices. (Differs from worker B, who left "never sold under 15c" null. OPEN.)
- Street-car fare: passenger, mode interurban.
- "Saving of $25 to $50" with no price: priced, discount_text, price_cents null.
- "Three months for $5.00": qty 3, unit month.
- Free admission for contest winners: unpriced, condition in discount_text.
- Store in two towns: branch_or_chain true, town null, both addresses in address_text.

## From worker G (ADP014, ADP006)
- Prize money (contests): not priced; the event is one unpriced item.
- Units per day, per term, tube: other. (OPEN: add day, term.)
- Discounts with no figure ("sacrifice prices", "at your price"): unpriced, phrase in discount_text.
- "At cost": priced, price_cents null.
- Overlapping ranges: one range item low to high, text verbatim.
- Conditional price ("if you subscribe"): priced, condition in discount_text.
- Price worded as a question: priced.
- Printed headline total that sums listed prices: recorded as its own item too. (OPEN: risks double counting; v3 should flag totals.)
- Old/new prices, "cheap at 39c", "$1 Purses, 50c": old or implied price in regular_price_cents; for multi-unit offers, the single-unit price. (Differs from worker I on different-quantity regular prices. OPEN.)
- Newspaper's own want-ad rates (1c a word): priced, unit other.
- Another paper sold by mail: mail_order; the host paper's own offers: other.

## From worker H (ADP018, ADP016 redo)
- "Cost $X" / "Was $X" on real estate: regular_price_cents; "Cost $X" alone: priced, price_cents null.
- Upper bounds ("less than $13 per ton", "as high as $10"): price_cents null.
- "At cost", "bargain prices", "greatly reduced": unpriced. (Conflicts with worker G, who made "at cost" priced with null cents. OPEN.) "Half of former prices", "20c on the dollar", "25 per cent under": discounts.
- Per day (hotel), per half cord: unit other.
- Free delivery and premiums with purchase: unpriced, condition in discount_text. Coupon prices: price kept, "with coupon" in discount_text.
- Out-of-town paper selling subscriptions by mail: mail_order.
- 5-and-10c store list numbers without "c": read as cents.
- Apparent dropped digit ("5c, 50c, 35c and 25c"): price_cents null.

## From worker E (ADP008, ADP001, ADP020, ADP015)
- Units: day, session, acre, cord, spool, jar -> other with size_text; paper of pins -> pkg; per horsepower per year -> year; want-ad insertions: qty = insertions.
- Comparison prices ("others ask", "marked $40 in ordinary stores", "$X kind"): regular_price_cents, low end. (Differs from worker I, who did not record competitors' prices. OPEN.)
- Group price over several products: one priced combined item plus unpriced items per product. (Third variant; D priced each product. OPEN.)
- Not prices: salaries, prize money, bank capital, loan amounts. Bank condition statements: legal_notice, no items.
- Null price: "at actual cost", war tax, misprinted "$100 per annum".
- Box with several ads: first or main advertiser. No store name printed: slogan as advertiser. (OPEN: should be null.)
- Ink-blob digit "?2c": null. Drawing ticket: FREE. Bottle refunds: notes only.
- Two 404 crops not fixed by the reissued-batch fallback: ADP008 p772_000, ADP020 p403_009. Check how these pages are now addressed.

## From worker K (ADP007)
- Tax notice with a levy table in mills: levies not itemized; one item "collection of taxes". (OPEN: tax rates may be wanted as a separate record type.)
- Sale price "$1 40" with no visible point: price_cents null. (Other workers read "$2 25" as 225 when raised cents are clear. v3: rule on raised/spaced cents.)
- Warehouse "25c per bale per month": unit month, services.
- Model names without a maker (piano models): in brand.
- "Prices on application": unpriced. "Less than seedsmen's prices": priced, null.
- Loan amounts and bank resources: not itemized.

## From worker L (ADP002)
- Headline offer the ad retracts ("A $3 shoe for 80 cents - we cannot sell"): not itemized.
- Price relative to another product ("1c each more than Mason's"): priced, null.
- Quantity limits ("one to each customer"): discount_text.
- Lot price conditional on a purchase: priced, condition in discount_text.
- Real-estate subdivision name: brand.
- Town printed only in body text or an office name: filled in.
- "Worth $1 00" with no visible point: regular price null.
- "At cost"/"below cost": unpriced, discount_text (followed H, not G).


## Settled by the owner (for the next revision)
- 2026-12-05: **One record per ad, not per detector box.** A box holding several ads (e.g. Dinger Bros. + Public Ledger notice + Gerbrich's Grafonola + Traxel's candy, ADP014 sn86069117_19100214_e1_p164_004) must become one record per ad, each with its own advertiser. ads_page v2 already does this; ads_transcribe v3 must too. Pilot records made under v2's per-box rule are graded against the rule the worker had.
- 2026-12-05: **Hierarchical offers.** Every item gets an `offer_type` (goods sale, installment sale, service, rental, loan, deposit/investment, insurance, subscription, employment, admission, real estate sale) and type-specific `terms` (for loans: principal, payment, number and period of payments, interest rate and period, collateral, legal basis). Derived rates (APR, per-month equivalents) computed by scripts, not transcribers. Draft: work/types/offer_terms_v3_draft.md. Pilot loan records (e.g. Mutual Finance, ADP011) are graded against v2.
- 2026-12-05: **Discounts that apply to listed prices.** "We will sell them ten per cent under the price ... 1 pair fine wool blankets $4.50, 1 pair cotton blankets $1.12 1/2" (G. S. Tucker & Co., review sample #11): the regular prices are implied ($5.00 and $1.25) and are wanted. v3: transcribers attach the printed discount to the items it covers (item-level `discount_text` "ten per cent under the price" plus `discount_pct: 10` and `discount_applies: "printed price is after discount"`), and do not compute. A script derives `regular_price_implied_cents = price_cents / (1 - pct/100)`, flagged as derived. The discount statement itself is not a separate product item. Pilot records graded against v2.
