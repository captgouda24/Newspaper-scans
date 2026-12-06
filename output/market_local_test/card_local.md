# Local market prices: find and transcribe (test card)

Goal: the prices **paid or charged in this paper's own town or nearby towns** for farm produce, live stock, and similar goods: "Local Markets", "Home Markets", "Oskaloosa Markets", "Corrected weekly by J. Smith, grocer", "Prices paid for produce", "What the farmer gets", a dealer's buying list set as a table, a local stock-sale report, a short prose item like "Butter sold Saturday at 20 cents, eggs 12".

**Out of scope, record header only:** markets of distant cities (Chicago, Kansas City, Omaha, St. Louis, New York, Philadelphia, Toledo, Liverpool...) and stock, bond, money and gold reports. For each, record only heading, place, and box (`"distant": true`, no rows). Retail ads by stores are not market reports (skip them entirely), unless a dealer's ad is set as a list of buying prices for produce (then it is a local report; note "ad").

If unsure whether a market is local, record it as local and say why in `note`.

## Rules
- Transcribe exactly what is printed; never infer. Unclear characters: `?` in `price_text`. A wrong number is worse than a missing one. Fractions are small: zoom until clear.
- One row per printed price. "Wheat ... 60@65" is one row with a range. Buying and selling columns: two rows.
- Repeat the commodity on every grade line ("Hogs — heavy", "Hogs — light").

## Output (one JSON file per issue)
```
{"issue": "<lccn>_<date>", "pages_checked": [1,2,...],
 "reports": [
  {"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "OSKALOOSA MARKETS." , "market_place": "Oskaloosa" or null,
   "date_text": "Corrected Wednesday" or null, "source_text": "Corrected by ..." or null, "note": null,
   "rows": [{"section": null, "commodity_text": "Wheat", "grade_text": "No. 2", "price_text": "60@65", "per_text": "per bu" or null,
             "side": "buying|selling|unspecified", "legible": true}]},
  {"page_seq": 6, "bbox": [...], "distant": true, "heading": "CHICAGO GRAIN", "market_place": "Chicago", "rows": []}
 ],
 "notes": "anything odd"}
```
`bbox` is in page fractions (0–1, origin top left), read from the grid or tick marks to about ±0.01, and encloses the heading and every line.
