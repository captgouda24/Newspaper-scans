# Do Newspaper Navigator ad boxes capture the prices? (2026-12-06)

The earlier audit (`output/ads_recall/summary.md`, 60 pages) counted **ads**: NN boxes find 45%. This test counts
**prices**, on the pages collaborators have finished: 185 pages from 5 Wilmington-area papers, 7,649 ads,
6,170 prices (priced items plus rates). Three issues read from the wrong image before the fetcher fix were left out.
NN boxes: the public score >= 0.9 release (`davanstrien/newspaper_navigator`, `{year}_ads.jsonl.gz`). Pages are matched
to NN by reel image number from the LoC item records. An ad counts as covered if its centre lies in an NN box that
covers at least half of it (the audit's rule). Script: `scripts/ads/recall/06_price_coverage.py`.

## Result: NN boxes hold 19% of the prices

| | prices | in NN boxes |
|---|---|---|
| 1870-72 (111 pages) | 4,686 | **4%** |
| 1900-1915 (68 pages) | 1,484 | **65%** (1910: 83%) |
| all | 6,170 | **19%** |

- **Big ads are covered, and they carry the prices NN finds.** Ads of 8% of the page or more: 88% of their prices are
  in NN boxes, but they hold only 11% of all prices. Ads under 2% of the page hold 67% of the prices, and NN covers 2-7%.
- **Whole formats are absent:** classifieds 0% (257 prices), legal notices 0% (85; this is where bank statements
  are), reading notices 0% (273), cards 5%.
- **The 1870s are nearly invisible to NN:** one sampled 1872 page with about 60 ads has no NN box; its issue has
  boxes on 2 of 4 pages. 58 of the 185 pages have no NN box at all.

## What it means
- Cutting ads out with NN boxes instead of reading whole pages would lose about 80% of the prices on our pages
  (95% before 1880). It cannot replace the page sweep. At most it could speed up the big display ads of 1900-1922,
  which the page sweep finds easily anyway, so it would save little.
- For a pipeline built on NN (such as the "Global Price Initiative" draft): it would see about a fifth of the prices on
  these pages, almost none before 1880, and none of the classifieds (wages, rents) or legal notices (bank statements)
  it is meant to measure.

## Limits
5 papers, all in or near Wilmington; 1870-72 dominates the page count. NN's release keeps only boxes scoring >= 0.9;
lower-scoring boxes exist in NN's full output but were not tested here.

## Files
`ad_coverage.csv` (one row per ad: page, year, format, size, number of prices, covered), `tables.md`.
