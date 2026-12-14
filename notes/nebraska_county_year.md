# Nebraska coverage by county x year, 1854-1922 (branch `claude/ne-county-year`, 2026-12-13)

Goal: a local price report for every county in every year. This note measures how far we are, on historical county
boundaries.

Files (all in `output/coverage/`):
- `nebraska_county_year.csv`: one row per AHCB county x year alive on 1 June. `in_denominator` marks the rows counted.
- `..._by_decade.csv`: the table below.
- `nebraska_county_5yr.csv`, `..._5yr_by_decade.csv`: 5-year periods.
- `nebraska_county_summary.csv`: years at each level, per county.
- `..._sources.csv`: record-years per source.

Script: `scripts/coverage/ne_county_year.py`. The header of the script lists its inputs.

## Levels (nested: each level includes every higher one)
- **L4**: a local price report found. Sources:
  - `coverage.has_local_report` in HF `market_local/dataset/latest/`, build 2026-12-13 23:17 UTC on queue-state
    69949d84.
  - 30 Nebraska issues done on queue-state after that build (17 with local rows, non-`distant` reports).
  - `data/portal/ord_quiz/quotes.csv` (Ord, Valley).
  - `data/portal/wayne/quotes.csv` (Wayne). Of its 4,540 rows, 568 were dropped as PLACE UNCERTAIN, reprint or OUT OF
    PERIOD.
- **L3**: an issue read. Sources: `coverage.read`, those 30 issues, Wayne crops/quotes and Ord quotes.
- **L2**: digitized and reachable:
  - Chronicling America issues (queue-state `index_all_ca_1850_1922`; `ca_titles` first/last as fallback);
  - every issue in the dataset coverage table (CA and Advantage portal);
  - `data/portal/adv/title_years.tsv.gz`;
  - the UNL inventory;
  - every NebraskAccess entry (`nebraska_digitized_newspapers.csv`, y0..y1);
  - the Ord and Wayne issues.
- **L1**: History Nebraska film:
  - NSHS reel date ranges (`nshs_microfilm_reels.csv.gz`, claude/ne-microfilm);
  - plus directory years of titles that have an NSHS film holding but no reel dates (approximate).
- **L0**: any paper known: the LoC directory universe (`titles_holdings_1854_1922.csv`), plus everything above.

## Geography and denominator
- **Units** are Newberry AHCB county ids, using the version alive on 1 June (`data/weather/county_year.parquet`).
  Non-county areas, the Omaha and Pawnee reserves, McKissick Island and the territory remainder are not units.
- **Towns** are located with:
  - the file's own coordinates (dataset `papers`, CA titles with coordinate fixes, Advantage, NebraskAccess);
  - otherwise GNIS by town and modern county, then by unique town name, then the modern county's centroid.
- Each paper-year goes to the **historical** county containing the point that year (point in polygon, 250 m
  simplified polygons). So this is not modern counties.
  - 1.6% of record-years land in a county different from the file's modern county.
  - Points up to 25 km outside every county alive that year go to the nearest county (9 record-years). Points further
    out, in unorganized land, are dropped (722 record-years). 701 of those are issues of one multi-place paper,
    sn89074935, whose LoC coordinates are in North Dakota.
  - 237 directory/film record-years have no town and are dropped.
- **Settlement rule (approximate)**: a county-year counts from the first year in which census population reaches 200.
  - Population: Haines county population on 1890 boundaries (`data/market_access/county_pop_1890bounds.csv.gz`),
    interpolated linearly from 0 in 1854 through 1870, 1880 and so on.
  - Extinct counties use the 1890 county under their last version.
  - A county-year also counts if a dated paper (film, digitized or read) lies inside it: 3 cases.
  - Result: 4,965 county-years alive, **4,749 counted**. The 216 dropped are paper counties of 1855-1880, such as
    early Buffalo, Polk, Knox, Holt, Dawson, Arthur 1887-96, Chase, Dundy and Keith before 1881.
  - 1854 has no counties: the first counties are alive on 1 June 1855.
- **Directory start dates**: 156 titles have start "1854", a placeholder for an unknown start (7,588 title-years).
  Their start was set to the end year minus the number of film or digitized years. That leaves 1,831 title-years.
  - Without this fix L0 would be badly inflated: Valentine, Alliance and Mullen papers "from 1854".
  - Imputed starts are lower bounds on a run, so L0 may still be slightly low or high in the 1870s-80s.

## (1)-(2) County-years by decade, % at each level

| decade | county-years | L4 | L3 | L2 | L1 | L0 |
|---|---|---|---|---|---|---|
| 1850s (1855-59) | 112 | 0.0 | 0.0 | 14.3 | 24.1 | 27.7 |
| 1860s | 304 | 1.3 | 1.6 | 14.8 | 23.0 | 27.6 |
| 1870s | 564 | 7.6 | 9.2 | 32.6 | 64.4 | 77.0 |
| 1880s | 748 | 15.1 | 18.4 | 50.1 | 88.4 | 93.0 |
| 1890s | 901 | 24.1 | 30.9 | 58.7 | 96.3 | 99.0 |
| 1900s | 911 | 32.3 | 37.8 | 62.7 | 98.8 | 98.8 |
| 1910s | 930 | 28.2 | 35.2 | 59.4 | 99.9 | 99.9 |
| 1920s (1920-22) | 279 | 26.2 | 32.3 | 58.1 | 100.0 | 100.0 |
| **total** | **4,749** | **21.2** (1,006) | **26.0** (1,234) | **51.3** (2,434) | **86.3** (4,097) | **89.4** (4,245) |

## (3) Gaps
- **Counties with zero L4 years: 54 of 98.** 49 of the 93 counties alive in 1922 have none:
  - Adams, Arthur, Banner, Blaine, Boyd, Butler, Chase, Clay, Cuming, Dawes;
  - Dawson, Deuel, Douglas, Dundy, Fillmore, Franklin, Frontier, Garden, Garfield, Gosper;
  - Grant, Hamilton, Harlan, Hayes, Hitchcock, Hooker, Jefferson, Johnson, Kearney, Keith;
  - Keya Paha, Logan, Loup, McPherson, Merrick, Morrill, Nance, Pawnee, Perkins, Phelps;
  - Rock, Sarpy, Scotts Bluff, Seward, Thayer, Thomas, Thurston, Wheeler, York.

  Extinct counties with none: Clay (orig), Forney, Jones, Monroe, Pierce (orig). Douglas has none because Omaha papers
  are excluded as market-city papers.
- **L2 but not L3 (digitized, unread): 1,200 county-years.** By the best source in each:
  - **772** NebraskAccess runs on other platforms (Community History Archive / Advantage sites, local PDFs), not yet
    in our reading index. These are the quickest wins.
  - **262** rest only on NebraskAccess "stray issue" entries, whose y0..y1 span overstates what exists.
  - **111** Chronicling America, 61 of them Douglas (Omaha, excluded).
  - **43** Advantage titles already in the portal index.
  - **12** UNL.
- **L1 but not L2 (on NSHS film, not digitized; needs scanning): 1,663 county-years** in 76 counties. The largest are
  Jefferson 54, Adams 50, Thayer 50, Pawnee 49, Johnson 49 and Sarpy 46.
- **No known paper (L0 = 0): 504 county-years.** 301 are in 1855-69 (the first years of eastern counties: Butler,
  Dixon, Madison, Pawnee, Cedar, Burt, Saline...), 130 in the 1870s, 52 in the 1880s and 21 after 1890. Arthur
  1897-1910 is the largest late block.
- Also: 228 county-years were read with no local price found (L3 but not L4). 148 have a known paper with no film or
  digital copy.

## (4) Every county, every 5-year period
The periods are 1855-59, 1860-64 and so on, with 1920-22 last. A county-period counts if any year in it counts, and
a level is met if any year meets it.

| periods starting in | county-periods | L4 | L3 | L2 | L1 | L0 |
|---|---|---|---|---|---|---|
| 1850s | 29 | 0.0 | 0.0 | 20.7 | 31.0 | 31.0 |
| 1860s | 66 | 1.5 | 1.5 | 21.2 | 31.8 | 34.8 |
| 1870s | 123 | 10.6 | 13.0 | 41.5 | 74.0 | 83.7 |
| 1880s | 160 | 23.1 | 23.8 | 60.0 | 90.6 | 96.2 |
| 1890s | 181 | 32.6 | 38.7 | 68.0 | 98.9 | 99.4 |
| 1900s | 183 | 40.4 | 44.8 | 66.7 | 98.9 | 98.9 |
| 1910s | 186 | 37.6 | 39.2 | 60.2 | 100.0 | 100.0 |
| 1920-22 | 93 | 31.2 | 34.4 | 59.1 | 100.0 | 100.0 |
| **total** | **1,021** | **27.7** (283) | **30.6** | **56.7** | **88.6** | **91.0** |

## What is approximate
- **The denominator** depends on the settlement rule: a 200-person threshold, linear from 0 in 1854, on 1890
  boundaries. Without the rule there are 4,965 county-years rather than 4,749.
- **L0 and L1** depend on directory and reel dates. Directory dates are loose, and 156 placeholder starts were imputed.
  "NSHS holding, no dates" titles (526 titles, 2,309 record-years) are counted as film over their directory years.
- **L2 overstates** where NebraskAccess entries are stray issues (262 county-years rest only on them), and wherever a
  y0..y1 range has gaps.
- **L4 and L3 are exact** for the dataset build plus the 30 later issues. The queue keeps reading, so these numbers
  grow daily.
- **Town placement** uses county centroids for towns not found in GNIS, so a few border papers may sit in the
  neighbouring county.
