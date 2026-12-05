# Chronicling America coverage map, 1895–1930: pilot step 1 (region selection)

Produced 2026-12-05. Scripts are in `scripts/` (02–06); data is in `data/raw/`; outputs are in `output/coverage/`.

## Bottom line

**Recommended region: Wilmington, Delaware, with a 150-mile ring covering DE, southeastern PA, MD, DC, NJ and the NYC area. Window: 1900–1922.**
- In every year 1900–1922, 35–51 English-language titles outside Wilmington each have at least 26 digitized issues. The mean over 1900–1925 is 39 per year.
- Wilmington has a digitized city daily in 22 of the 23 years 1900–1922 (the *Evening Journal*; the only gap is 1906). *Every Evening* adds coverage for 1918–22.
- Estimated digitized pages, English titles within 150 mi including the center: about 1.73 M for 1900–1925 and 1.58 M for 1900–1922. About 1.3 M of these come from big-city dailies in Washington, New York, Philadelphia and Baltimore. Excluding them leaves about 0.45 M pages of small-city and town papers.

**Use 1900–1922, not 1900–1925.** Coverage falls off a cliff after 1922 in every region checked. In the Wilmington ring the count drops from 36 titles (1922) to 23 (1923) and 20 (1925). Centers lose their dailies after 1922: Wilmington's last daily year is 1922 and Richmond's is 1922. This matches CA's historical 1922 copyright cutoff for most digitization batches.

## Top 3 regions

| | 1. Wilmington, DE | 2. Richmond, VA | 3. Charlotte, NC |
|---|---|---|---|
| Ring titles with ≥26 issues per year, 1900–1922 (min–max) | 35–51 | 18–34 | 22–34 |
| Mean per year, 1900–1925 | 39.0 | 24.7 | 27.5 |
| Titles continuous in all years 1900–1922 / 1900–1925 | 8 / 5 | 6 / 4 | 10 / 7 |
| Best 15-year window (titles continuous in it) | 17 (1902–16) | 11 (1902–16) | 13 (1908–22) |
| Center daily (≥250 issues/yr), years of 1900–1922 | 22 (*Evening Journal*) | 23 (*Times*/*Dispatch* → *Times Dispatch* → *Times-Dispatch*, plus *Richmond Virginian* 1910–20) | **0: no Charlotte paper is digitized in CA** |
| Estimated pages, English, ≤150 mi, 1900–1925 (1900–1922) | 1.73 M (1.58 M) | 1.02 M (0.90 M) | 0.37 M (0.34 M) |
| …of which DC, NYC, Philadelphia and Baltimore dailies | ~1.3 M | ~0.68 M (mostly DC) | 0 |
| States with dense titles | DE, MD, NJ, PA, DC, NY, VA | VA, MD, DC, NC, DE | SC, NC, VA, GA, TN |

**Harrisburg, PA** (and York and Lancaster) is essentially a variant of region 1. Its ring has 17–54 titles per year and 9 titles continuous over 1900–1922. However, Harrisburg's own daily (the *Telegraph*) is digitized only for 1914–1919, so it fails the center-daily requirement for most of the window.

**Augusta, GA and Columbia, SC** are similar to Charlotte: 16–27 ring titles per year, dominated by South Carolina weeklies, and no digitized center daily. **Huntington, WV** has 9–34 ring titles per year, few continuous titles, no center daily and a collapse after 1922.

### State-line issues
- **Wilmington and Harrisburg:** Pennsylvania is the weak side. The rings contain 21–23 PA titles, but none is continuous 1900–1925, and they average only about 6 dense years each. The *Evening Public Ledger* (Philadelphia) covers only 1914–22. Most of the continuity comes from Maryland, New Jersey and DC weeklies. The Wilmington ring reaches NYC at about 110 mi, so roughly 0.5 M of its pages are New York dailies (*Tribune*, *Sun*, *Evening World*). These are probably not useful for local prices and could be excluded.
- **Richmond:** Virginia's own weekly coverage is thin: 13 VA titles, 2 continuous. The ring depends on Maryland weeklies and DC dailies, roughly 95–150 mi to the north. North Carolina titles are mostly short runs.
- **Charlotte:** about two-thirds of the dense title-years are in South Carolina. Neither of Charlotte's own dailies (the *Observer* or the *News*) is digitized in CA.

### Reuse of other workstreams (does not change the ranking)
- **Pennsylvania:** the maps session's Harrisburg test region sits inside the Wilmington ring (about 95 mi away), and Harrisburg is itself a viable center apart from its daily. The Sanborn PA index therefore covers the PA part of region 1: Harrisburg, York, Lancaster, Reading and Chester County. However, PA is the thinnest state in that ring.
- **Iowa:** none of the Iowa centers is competitive on newspaper coverage. In the provisional screen, Dubuque scores 4 likely-continuous titles within 150 mi, Davenport and Cedar Rapids 3, and Des Moines 1, against 15–16 for the leading Mid-Atlantic centers. An Iowa region would not reuse well here.

## Tables

### Centers with complete per-year data

| center                    |   ring_min_per_year |   ring_mean_per_year |   ring_max_per_year |   ring_continuous_1900_1925 |   ring_continuous_1900_1922 |   best20_n | best20_start   |   best15_n |   own_daily_years_1900_1922 |   own_daily_years |   pages_all_english_in_radius |   pages_all_english_in_radius_1900_1922 | states_dense                                                                     |
|:--------------------------|--------------------:|---------------------:|--------------------:|----------------------------:|----------------------------:|-----------:|:---------------|-----------:|----------------------------:|------------------:|------------------------------:|----------------------------------------:|:---------------------------------------------------------------------------------|
| York, Pennsylvania        |                  18 |                 39.9 |                  55 |                           7 |                           9 |         12 | 1902           |         17 |                           0 |                 0 |                       1228266 |                                 1090076 | Delaware;District of Columbia;Maryland;New Jersey;Pennsylvania;Virginia          |
| Charlotte, North Carolina |                  18 |                 27.5 |                  34 |                           7 |                          10 |         11 | 1903           |         13 |                           0 |                 0 |                        367038 |                                  340622 | Georgia;North Carolina;South Carolina;Tennessee;Virginia                         |
| Harrisburg, Pennsylvania  |                  17 |                 38.7 |                  54 |                           7 |                           9 |         12 | 1902           |         17 |                           6 |                 6 |                       1217621 |                                 1080750 | Delaware;District of Columbia;Maryland;New Jersey;Pennsylvania;Virginia          |
| Lancaster, Pennsylvania   |                  20 |                 42.8 |                  58 |                           6 |                          10 |         13 | 1902           |         19 |                           0 |                 0 |                       1738493 |                                 1591489 | Delaware;District of Columbia;Maryland;New Jersey;New York;Pennsylvania;Virginia |
| Columbia, South Carolina  |                  16 |                 22.1 |                  27 |                           6 |                           8 |          9 | 1903           |         11 |                           0 |                 0 |                        306160 |                                  282011 | Georgia;North Carolina;South Carolina;Virginia                                   |
| Wilmington, Delaware      |                  20 |                 39   |                  51 |                           5 |                           8 |         11 | 1902           |         17 |                          22 |                22 |                       1728537 |                                 1580166 | Delaware;District of Columbia;Maryland;New Jersey;New York;Pennsylvania;Virginia |
| Reading, Pennsylvania     |                  18 |                 39.9 |                  54 |                           5 |                           9 |         12 | 1902           |         18 |                           0 |                 0 |                       1710916 |                                 1565941 | Delaware;District of Columbia;Maryland;New Jersey;New York;Pennsylvania;Virginia |
| Augusta, Georgia          |                  18 |                 22.8 |                  27 |                           5 |                           8 |          9 | 1903           |         11 |                           0 |                 0 |                        277591 |                                  253855 | Georgia;North Carolina;South Carolina;Virginia                                   |
| Richmond, Virginia        |                  12 |                 24.7 |                  34 |                           4 |                           6 |          8 | 1901           |         11 |                          23 |                23 |                       1018244 |                                  898673 | Delaware;District of Columbia;Maryland;North Carolina;Virginia                   |
| Huntington, West Virginia |                   9 |                 24.7 |                  34 |                           1 |                           5 |          5 | 1900           |          7 |                           0 |                 0 |                         13127 |                                   12483 | Kentucky;Ohio;Tennessee;Virginia;West Virginia                                   |
| Auburn, New York          |                   0 |                  3.2 |                   8 |                           0 |                           0 |          0 | <NA>           |          1 |                           0 |                 0 |                         38168 |                                   38168 | Pennsylvania                                                                     |

### English titles within 150 mi (excl. center city) with >= 26 issues, by year

|   year |   Wilmington, Delaware |   Richmond, Virginia |   Charlotte, North Carolina |   Harrisburg, Pennsylvania |   Wilmington center dailies |   Richmond center dailies |   Charlotte center dailies |   Harrisburg center dailies |
|-------:|-----------------------:|---------------------:|----------------------------:|---------------------------:|----------------------------:|--------------------------:|---------------------------:|----------------------------:|
|   1900 |                     49 |                   34 |                          33 |                         53 |                           2 |                         2 |                          0 |                           0 |
|   1901 |                     48 |                   33 |                          31 |                         52 |                           3 |                         2 |                          0 |                           0 |
|   1902 |                     51 |                   34 |                          29 |                         54 |                           1 |                         2 |                          0 |                           0 |
|   1903 |                     45 |                   29 |                          33 |                         44 |                           1 |                         1 |                          0 |                           0 |
|   1904 |                     42 |                   28 |                          30 |                         42 |                           1 |                         1 |                          0 |                           0 |
|   1905 |                     41 |                   30 |                          31 |                         41 |                           1 |                         1 |                          0 |                           0 |
|   1906 |                     44 |                   32 |                          31 |                         44 |                           0 |                         1 |                          0 |                           0 |
|   1907 |                     43 |                   32 |                          27 |                         45 |                           1 |                         1 |                          0 |                           0 |
|   1908 |                     41 |                   30 |                          30 |                         43 |                           1 |                         1 |                          0 |                           0 |
|   1909 |                     44 |                   29 |                          29 |                         47 |                           1 |                         1 |                          0 |                           0 |
|   1910 |                     44 |                   32 |                          28 |                         46 |                           1 |                         2 |                          0 |                           0 |
|   1911 |                     41 |                   28 |                          27 |                         41 |                           1 |                         2 |                          0 |                           0 |
|   1912 |                     43 |                   23 |                          26 |                         42 |                           1 |                         2 |                          0 |                           0 |
|   1913 |                     39 |                   20 |                          25 |                         38 |                           1 |                         2 |                          0 |                           0 |
|   1914 |                     40 |                   21 |                          31 |                         38 |                           1 |                         2 |                          0 |                           1 |
|   1915 |                     41 |                   20 |                          34 |                         38 |                           1 |                         2 |                          0 |                           1 |
|   1916 |                     41 |                   20 |                          28 |                         38 |                           1 |                         2 |                          0 |                           1 |
|   1917 |                     35 |                   18 |                          26 |                         33 |                           1 |                         2 |                          0 |                           1 |
|   1918 |                     35 |                   20 |                          31 |                         34 |                           2 |                         2 |                          0 |                           1 |
|   1919 |                     36 |                   22 |                          27 |                         35 |                           1 |                         2 |                          0 |                           1 |
|   1920 |                     35 |                   19 |                          22 |                         33 |                           2 |                         1 |                          0 |                           0 |
|   1921 |                     36 |                   24 |                          26 |                         34 |                           2 |                         1 |                          0 |                           0 |
|   1922 |                     36 |                   22 |                          23 |                         32 |                           2 |                         1 |                          0 |                           0 |
|   1923 |                     23 |                   16 |                          19 |                         23 |                           0 |                         0 |                          0 |                           0 |
|   1924 |                     21 |                   13 |                          18 |                         19 |                           0 |                         0 |                          0 |                           0 |
|   1925 |                     20 |                   12 |                          20 |                         17 |                           0 |                         0 |                          0 |                           0 |

Full per-center outputs: `center_summary.csv`, `center_year_titles.csv` (every center × year) and `center_year_ring_titles_wide.csv`.

Per-title lists for the top regions are in `region_titles_<center>.csv`. Each list gives distance, own-city flag, years with ≥26 issues, continuity, issues, pages and pages per issue.

`center_screen_provisional.csv` ranks all 159 candidate centers on a cheaper screen.

## Methods

- **Titles:** `data/raw/ca_titles.csv`, all 4,784 CA titles from <https://www.loc.gov/collections/chronicling-america/titles/?fo=json>. Of these, 2,378 have a first–last issue span overlapping 1895–1930.
- **Issue and page counts:** taken from the loc.gov search API `dates` facet, restricted to one title and one display level:
  `https://www.loc.gov/collections/chronicling-america/?dl=issue&dates=1910/1919&fa=number_lccn:{lccn}&fo=json&c=1&at=facets`
  - A range of 10 years or less returns per-year counts. A longer range returns 5-year buckets.
  - `dl=page` returns page counts in the same way.
  - This needs about 1 request per title-decade, instead of 1 calendar request per title-year.
- **Validation against the calendar endpoint and item JSON** (`validation_*.csv`):
  - Calendar endpoint: `https://www.loc.gov/item/{lccn}/?st=calendar&fo=json&year=YYYY&at=calendar_data`
  - Item JSON: `https://www.loc.gov/item/{lccn}/{date}/ed-1/?fo=json`, where pages are the entries in `resources[0].files`.
  - Issue counts: in a random sample of 6 title-years, the facet matched the calendar exactly in 4 (Washington Times 1910: 365 = 365; others 37 = 37, 104 = 104, 37 = 37).
  - An earlier manual check gave Evening Star 1915: 365 = 365 and Stark County Democrat 1905: 104 calendar vs 102 facet.
  - In the other 2 sampled title-years, and for the LA Herald, the calendar endpoint returned an empty `calendar_data` while the facet found issues. The facet is the more complete source.
  - Pages: sampled issues have 14–18 pages for the Washington Times 1910 (facet average 16.4); 4 and 4 for a weekly averaging 4.9; and 8 and 4 for one averaging 4.7. Item JSON agrees with the facet averages.
- **Screen (step 1, reduced):** one `dates=1895/1930` request per title gives 5-year bucket issue counts. This ran for 794 of 2,130 titles before LoC rate-limited us; titles with fewer than 26 total issues were skipped. The result is `data/raw/ca_title_5yr_issues.csv`.
- **Per-year counts:** `data/raw/ca_title_year_issues.csv` has lccn, year, n_issues, n_pages_est and pages_per_issue_5yr. It covers 356 titles within 150 mi of six candidate centers: Harrisburg, Charlotte, Augusta, Richmond, Huntington and Wilmington. Those were chosen from the screen plus title metadata: span covering 1900–1925 and at least 676 issues.
  - Pages per title-year = issues in the year × pages per issue for that 5-year bucket. Page facets were fetched for the 245 titles in the Wilmington, Richmond, Charlotte and Harrisburg rings.
- **Center metric:** English titles (language contains "English") within 150 mi by haversine on the CA title lat/lon, with at least 26 issues in the year, excluding the center's own papers.
  - Own papers are those matching the city name and state, or within 5 mi. They are reported separately.
  - "Daily" means at least 250 issues in the year.
  - A center is "complete" only if every title within 150 mi whose run overlaps 1900–1925 with at least 26 issues was fetched per year.
- **Centers:** `data/ref/cities_1910.csv` lists 159 US cities with 1910 population 25k–250k. Populations and coordinates are approximate, transcribed by hand, and should be checked against the 1910 census before citing.
- **State tables and heatmaps:**
  - `state_year_metadata_est.csv` and `heatmap_state_year_*_est.png` cover all titles. They are estimates: each title's issue_count is spread evenly over its first–last span.
  - `state_year_issues_titles.csv` and `heatmap_state_year_issues.png` / `heatmap_state_year_titles_ge26.png` are exact, but cover only the fetched candidate-region titles.
  - `state_5yr_issues_titles.csv` and `heatmap_state_5yr_dense_titles_screened.png` are exact 5-year counts for the screened subset.

## Caveats and failures

- **Rate limits.** loc.gov's JSON API limit is 20 requests per minute. Exceeding it blocks the IP for about 10–60 minutes, and the block applies to every loc.gov endpoint (see <https://www.loc.gov/apis/json-and-yaml/working-within-limits/>). The suggested 8 concurrent workers trips this immediately: we were blocked twice.
  - All fetching ran at 15 requests per minute or less.
  - State-level facet queries (`fa=location_state:X`) time out with HTTP 503 after 45 s, so state totals are built from title-level data.
  - The old chroniclingamerica.loc.gov JSON endpoints return 404.
- **Incomplete coverage of the country.** The full per-title, per-year pass was not run for all 2,378 titles; it would take about 4–5 h at the allowed rate. Regions outside the six candidate clusters are ranked only by the provisional screen. That screen uses exact 5-year counts where screened and metadata spans otherwise.
  - The Midwest (MN, NE, KY, AR, TX) has high statewide issue totals but scored lower on dense titles within 150 mi of one city.
  - A full pass could still surface a competitor. `scripts/02_fetch_coverage.py screen` resumes from the checkpoint.
- **Continuity is per LCCN.** CA gives a renamed or merged paper a new LCCN; for example the Richmond *Times* and *Dispatch* became the *Times Dispatch* in 1903. "Continuous titles" therefore understates continuous *papers*. Linking LCCN successions would raise the counts, especially for the center dailies.
- **"≥26 issues/yr" counts digitized issues, not publication frequency.** A daily with a partly digitized year can fall below 250 issues; Wilmington 1906 is an example.
- **Page estimates** use 5-year average pages per issue. They count all pages, ad-heavy or not.
