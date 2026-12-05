# ads_transcribe pilot: flat files and hand-check page

Everything here is produced by `scripts/ads/review/build_review.py` from the finished pilot tasks on the
`queue-state` branch (`results/ads_transcribe/ADPnnn/*.json`; a task counts once `done/ADPnnn.json` exists) and
the pilot params on `main` (`data/ads/pilot/params/ADPnnn.json`). Re-run it whenever a task lands:

```bash
python3 scripts/ads/review/build_review.py          # fetches origin/queue-state, rebuilds everything
python3 scripts/ads/review/build_review.py --no-fetch
```

It only reads `queue-state`. The page template is `scripts/ads/review/review_template.html`.

## Files

| File | One row per | Notes |
|---|---|---|
| `pilot_items.csv` | item (product or service) | task, ad_id, paper, date, ad_kind, advertiser, item_no, text, product, brand, priced, price_text, price_cents, qty_for_price, unit, regular_price_cents, discount_text, then price_high_cents, is_range, size_text, branded, item_advertiser (multi-ad boxes), item_legible. Booleans are 1/0, missing values blank. |
| `pilot_ads.csv` | ad | Ad-level fields, advertiser address/town/state, counts of items, priced items and rates, `fetch_failed`, transcriber, notes, IIIF region URL. |
| `pilot_rates.csv` | transport rate | mode, kind, origin, destination, commodity, rate_text, rate_cents, unit, round_trip, valid_text. |
| `summary.md` | | Counts of ads, items, priced shares, rates, by ad_kind, by year, by task, and validator error and warning counts. |
| `validator_warnings.txt` | warning | Output of `scripts/ads/validate.py` per task (mostly prices above $1,000 and price_cents not obviously derived from price_text). |
| `review_sample.csv` / `.json` | sampled ad | The 100 ads to hand-check, in review order, with stratum, cell size N, cell sample n, weight = N/n, and image URLs. |
| `iiif_info_cache.json` | page | Cached IIIF `info.json` sizes, so re-runs don't re-query tile.loc.gov. |
| `review.html` | | The hand-check page (below). |

## Sample design

- **Seed** 20261207, **100 ads**.
- **Frame:** all finished pilot ads except those whose image could not be fetched (no image to check against).
- **Certainty stratum:** every ad with transport rates (10 ads), weight 1.
- **Other ads:** priced ads (`has_prices`) are stratified by year x kind group (retail; services; bank_finance;
  patent medicine + manufacturer brand + mail order; everything else). Unpriced ads are stratified by year only.
  Priced cells are sampled at twice the rate of unpriced cells, every cell gets at least one ad, and the
  rest is allocated by largest remainder. Ads are drawn by simple random sampling within each cell, so each
  ad's inclusion probability is n/N of its cell. Weights sum to the frame size; use them to estimate
  population accuracy rates (unweighted rates over-represent priced ads and rate ads).
- **Stability:** the sample is redrawn only when the set of finished tasks changes (or with `--resample`).
  The current sample (id `52eb07db36`) was drawn from all 20 pilot tasks, so it is now fixed. Answers are
  saved in the browser under the sample id; if the sample were ever redrawn, old answers would not carry over.
- **Current draw:** 10 rate ads, 78 priced and 12 unpriced ads from the cells above; 1,010 items (743 priced)
  and 35 rates to check. Weights sum to 498 (500 pilot ads less 2 whose crop could not be fetched).

## Using the review page

Open `output/ads_pilot/review.html` in a browser (double-click the file; it needs an internet connection).
Images load straight from tile.loc.gov: the ad crop at its native resolution, or at 2000 px on the long side
for larger crops. The server is never asked to enlarge an image. Some crops take a few seconds to load.

- **Left:** the ad image. Click it, or press `z`, to switch between fit-to-width and native size (for
  crops over 2000 px this loads the full-resolution crop). The bar above the image links to the crop in a new
  tab and to the page JP2.
- **Right:** the transcribed record, with OK / Wrong buttons for each field. Click one; click it again to
  clear it.
  - Ad level: advertiser correct, ad_kind correct, **items missed** (products or prices in the image that
    have no item; enter 0 if none), rates missed, and a comment box.
  - Each item: **product** (product and brand), **price** (price_text, cents, regular price and discount all
    match the image; for an item shown as "(no price)", OK means the image really prints no price for it),
    **qty/unit**.
  - Each transport rate: one OK / Wrong for the whole rate.
- An ad counts as **finished** when every field is marked and items missed is filled in. Progress is shown in
  the header, and the drop-down marks ads `[x]` finished, `[~]` in progress, `[ ]` not started.
- **Keys:** `→` or `j` next, `←` or `k` previous, `n` next unfinished ad, `a` marks every unmarked field
  of this ad OK (and sets items missed to 0 if blank), so a typical workflow is: mark the errors with Wrong,
  then press `a`. `+` / `-` change items missed, `z` zooms.
- **Saving:** answers save automatically in the browser's localStorage (same browser, same file path). Use
  **Export CSV** regularly to keep a copy, and **Import CSV** to restore answers from an export (for
  example in another browser).

### Exported CSV

Long format, one row per field: `sample_id, review_no, ad_id, task, stratum, weight, level (ad|item|rate),
item_no, field, value, transcribed`. `field` is `status`, `advertiser`, `ad_kind`, `items_missed`,
`rates_missed`, `comment` at ad level, `product`, `price`, `qty` for items, and `rate` for rates. `value` is `ok`,
`wrong` or blank (not checked); for items_missed and rates_missed it's a number. `transcribed` repeats the value
being checked. Field accuracy is then, for example, the weighted share of `ok` among non-blank `price`
rows of priced items (rows whose `transcribed` is not "(no price)").

## Standardized units (`pilot_items_std.csv`)
`scripts/ads/normalize_units.py` converts printed quantities after transcription (transcribers record what is printed). Rules: `data/ref/units.csv` (half cord -> 0.5 cord, peck -> 0.25 bu, "24-lb sack" -> 24 lb, "293 Acres" -> 293 acres, mixed fractions such as "28 1/2") and `data/ref/bushel_weights.csv` (USDA Agricultural Handbook 697 standard weights; state legal weights could differ). Adds `std_unit`, `std_qty`, `cents_per_std_unit`, and `cents_per_lb` for bushel prices of known crops. In the pilot, 2,650 of 3,438 priced items (77%) convert; the rest are mostly unit-less goods where the unit isn't printed. Free item text is only read for units that follow "per", "a" or "by the", so "Cord Tires" is not a cord.
