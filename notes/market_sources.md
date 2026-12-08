# Published market reports: sources beyond our own transcriptions (2026-12-08)

This is a list of published annual reports, periodicals and finding aids. They either already cover a city's market
prices or can be used to check our `market_local` extraction. It backs up the tier-A cities in `data/market_cities.csv`:
papers from those cities are left out of the local-markets queue, because their prices are already in series like
these. Status shows what is known, not what has been checked page by page.

## Board of trade and chamber of commerce annual reports

| Source | Years | `market_cities.csv` | Notes |
|---|---|---|---|
| Chicago Board of Trade, *Annual Statement* / *Annual Report of the Trade and Commerce of Chicago* | 1858–1945 | chicago, A | |
| Cincinnati Chamber of Commerce and Merchants' Exchange, *Annual Report* | 1866–1928 | cincinnati, A | Years end August 31 |
| William Smith, *Annual Statement of the Commerce of Cincinnati* | 1860s | cincinnati, A | The earlier Cincinnati series |
| St. Louis Merchants' Exchange, *Annual Statement of the Trade and Commerce of St. Louis* | | saint louis, A | |
| Milwaukee Chamber of Commerce, *Annual Report* / *Annual Statement of the Trade and Commerce of Milwaukee* | | milwaukee, A | |
| *Statement* / *Statistics of the Trade and Commerce of Buffalo* | from the 1860s | buffalo, A | |
| Boston Board of Trade, *Annual Report* | from 1854 | boston, A | |
| Minneapolis Chamber of Commerce, *Annual Report of the Trade and Commerce of Minneapolis* | | minneapolis, A | |
| Cleveland Board of Trade | | cleveland, A | **No digitized reports found yet.** Tier A here rests on other series; check it |
| Canadian boards on Canadiana.ca: Toronto, Montreal, Winnipeg, Ottawa, British Columbia, Toronto Produce and Merchants' Exchange | | not listed (outside US) | |

## Newspaper annual reviews of trade

- Chicago Tribune, *Annual Review of the Trade and Commerce of Chicago* (separate pamphlets).
- Detroit Tribune, *Review of the Commerce of Detroit* (1861). Detroit is tier A.
- Year-end review editions of city dailies, e.g. the Cleveland Leader and Herald, the Cincinnati Gazette and
  Commercial, and the 1873 Atlanta review. Atlanta is tier B in `market_cities.csv`; the 1873 review is one data
  point, not a series.

## Commercial periodicals

- *Hunt's Merchants' Magazine and Commercial Review* (1839–1870, on FRASER). It reprinted many cities' trade
  reviews, so it is a single place to find reports for smaller cities too.
- *Commercial and Financial Chronicle* (from 1865, on FRASER).
- *Cincinnati Price Current* and other price-current papers.

## Newspaper market columns (what our queues read)

- Daily commercial pages in city papers: prices, receipts, shipments, stocks, freight rates, gold premium, telegraphic
  reports from other markets, marine news.
- Small-town weekly market columns: local "dealers pay" prices, often next to city wholesale prices. This is
  `market_local`; the city wholesale quotes printed there can be checked against the series above.
- Retail store ads on the same pages (the ads queue).

## Series already extracted, for checking our extraction

- NBER Macrohistory Database: Chicago receipts and prices, some Cincinnati Price Current series.
- Basel daily price ranges for Chicago wheat, corn and oats futures, from 1877 (on Zenodo).
- Weekly wheat price and freight series from market-integration studies.

Use: when a small-town column prints "Chicago wheat" or "Cincinnati hogs" for a date, compare it with these series.
That measures transcription and price-parsing error (`scripts/markets/commodities.py`) without hand checking.

## Finding aids

- *Annals of Cleveland* newspaper index, which links to Chronicling America.
- HathiTrust, Canadiana.ca, FRASER, Chronicling America, Gale Sabin Americana.

## Still to do

- Find a HathiTrust or other catalogue record (with full-view status and years) for each annual report above, and
  add it to this table.
- Settle Cleveland's tier: keep it at A only if another series covers it.
- Get the NBER and Basel Chicago series and compare them with the Chicago quotes in `market_local` results.
