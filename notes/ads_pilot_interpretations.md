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
