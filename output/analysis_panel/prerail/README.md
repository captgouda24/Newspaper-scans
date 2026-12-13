# Chronicling America papers that predate their town's railroad (2026-12-09)

Question: for which towns does Chronicling America (CA) hold issues from before the railroad arrived, so that a
before/after event study of rail arrival on local prices is possible (extending reading back before 1870 where needed)?

## Method

- **Issues**: every CA issue 1850-1922 from `data/ads/issue_index/all_ca_1850_1922.tsv.gz` (main; 2.64M issues, built
  from all 3,017 NDNP batch manifests) plus the 139,531 pre-1850 issues (556 titles, back to 1736) read from the same
  local manifests (`data/raw/_ckpt/batch_manifests/`) into `pre1850_issues.csv.gz`. So issue counts are exact and complete
  for all years; no LoC API calls were needed. The queue's `index_markets_local.tsv.gz` covers only 1870-1922, so it was
  not used for counting.
- **Paper -> town**: `data/dun_near/paper_towns.csv` (claude/dun-near-papers; GNIS matches by name+county or name+near)
  for 2,645 titles; the rest matched here to GNIS by CA city + state + county (nearest same-name place), then name +
  state within 40 km, then nearest GNIS place within 5 km. Coordinates from `data/ref/ca_title_coord_fixes.csv` applied.
  Titles listing several places (and the 91 lccns that `ca_titles.csv` lists once per state) use the place named in the
  title's parentheses. 4,497 of 4,693 distinct titles matched (unmatched: mostly AK, HI, PR, VI). **250 titles whose CA
  coordinate lies >25 km from the matched town, or whose matched town is not the place named in the title, are kept in
  `titles_prerail.csv` but left out of the town totals** (the paper moved, e.g. Montana Post Virginia City -> Helena,
  Bellevue -> Benton LA, Treasure City -> Ely NV, Williamsport -> Linton ND).
- **Rail**: `data/national/town_rail_arrival.csv.gz` (2 km). Arrival T in (lower, upper]. Windows per issue year y:
  **pre** = y < lower (strictly before the bracket, so one year of map lag is already absorbed); **in** = lower <= y <= upper;
  **post10** = upper < y <= upper+10. Same for the second railroad (`second_rr_year_lower/upper`, first time 3 tracks
  cross the 2 km circle); second-rail candidates require the second bracket to start at or after the first bracket's
  upper year (120 towns whose "second" line is in the same Atack interval as the first are not a separate event).
- **Candidates**: town-level (all of a town's papers pooled): >= 20 pre and >= 20 post10 issues; `cand2y` adds >= 2
  distinct years on each side. "Old town" = earliest paper starts >= 30 years before the bracket (river/colonial towns).
- **Prices**: `output/analysis_panel/rows.parquet` (issues with price rows, by lccn) and the list of market_local tasks
  read on queue-state (`results/market_local/ML_<lccn>_<date>`). **Assumption**: a paper printing local market prices in
  1870+ very likely carried a market column before 1870 too; not verified.
- **Reading cost**: monthly sample = one issue per town-month with any issue, in the 5 or 10 years before `lower`
  (pages = pages of the first issue in each month); post-window months before 1870 are counted separately since they
  are also outside current scope.

Code: `code/build.py`, `code/summarize.py` (run with `nice -n 19 python3 -I code/build.py <repo> <workdir>`).

## Files

- `titles_prerail.csv`: one row per CA title (4,693): town match (`gnis_id`, `match`, `match_km`, `place_far`,
  `moved_or_multi`), bracket, second-rail bracket, pilot `narrowed_year`, `n_r1_pre/in/post10` (+ `_lt1870`, pre 5/10-year
  windows), `r1_pre_years`, `r1_post_years`, the same with `r2_` for the second railroad, `price_issues`, `ml_issues_read`.
- `towns_prerail.csv`: one row per GNIS town with CA papers (1,439), pooled counts, monthly-sample cost columns
  (`r1_months_pre_w5/w10`, `r1_pages_pre_w5/w10`, `r1_months_post10`, `..._lt1870`), flags `r1_cand`, `r1_cand2y`,
  `r2_cand`, `r2_cand2y`, `old_town`, `has_prices`.
- `candidates_first_rr.csv` (145, not old towns, ranked), `candidates_first_rr_old_towns.csv` (28), `candidates_second_rr.csv` (121).

## Headline counts

- CA titles: 4693; matched to a GNIS town: 4497; town has a rail bracket (line within 2 km by 1920): 4142
- Titles with >=1 strictly pre-rail issue (year < bracket lower): 923; with >=20: 744; with >=20 pre and >=20 in the 10 yrs after the bracket: 137
- Titles set aside from town totals because the CA coordinate is >25 km from the matched town or the town is not the place named in the title (paper moved / ambiguous place): 250
- Towns (GNIS) with CA papers: 1439; with a rail bracket: 1281; with >=1 pre-rail issue: 361
- **first railroad**: towns with >=20 pre and >=20 post issues: **187**; also >=2 distinct years each side: **173**; of those, not an old town (paper starts <30 yrs before the bracket): 145
- **second railroad**: towns with >=20 pre and >=20 post issues: **141**; also >=2 distinct years each side: **133**; of those, not an old town (paper starts <30 yrs before the bracket): 121

## First railroad: candidates (>=20 issues and >=2 years each side) by state and decade of arrival (bracket upper year)

| state   |   1830.0 |   1840.0 |   1850.0 |   1860.0 |   1870.0 |   1880.0 |   1890.0 |   1900.0 |   1910.0 |   1920.0 |   total |
|:--------|---------:|---------:|---------:|---------:|---------:|---------:|---------:|---------:|---------:|---------:|--------:|
| AR      |        0 |        0 |        0 |        1 |        1 |        2 |        0 |        3 |        0 |        0 |       7 |
| AZ      |        0 |        0 |        0 |        0 |        0 |        2 |        0 |        1 |        1 |        0 |       4 |
| CA      |        0 |        0 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |        0 |       1 |
| CT      |        2 |        0 |        1 |        0 |        1 |        0 |        0 |        0 |        0 |        0 |       4 |
| DC      |        1 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |        0 |        0 |       2 |
| IA      |        0 |        0 |        2 |        1 |        1 |        0 |        0 |        0 |        0 |        0 |       4 |
| ID      |        0 |        0 |        0 |        0 |        0 |        0 |        0 |        2 |        2 |        1 |       5 |
| IL      |        0 |        0 |        2 |        1 |        0 |        0 |        0 |        0 |        0 |        0 |       3 |
| IN      |        0 |        0 |        4 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |       5 |
| KS      |        0 |        0 |        0 |        0 |        2 |        0 |        0 |        0 |        0 |        0 |       2 |
| KY      |        0 |        0 |        1 |        0 |        1 |        0 |        0 |        0 |        1 |        0 |       3 |
| LA      |        0 |        0 |        0 |        1 |        0 |        5 |        2 |        3 |        2 |        0 |      13 |
| MA      |        1 |        0 |        0 |        0 |        0 |        0 |        0 |        0 |        0 |        0 |       1 |
| MD      |        0 |        0 |        0 |        0 |        2 |        1 |        0 |        0 |        0 |        0 |       3 |
| ME      |        0 |        0 |        1 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |       2 |
| MI      |        0 |        0 |        1 |        0 |        1 |        1 |        0 |        1 |        0 |        0 |       4 |
| MN      |        0 |        0 |        0 |        1 |        1 |        1 |        0 |        0 |        1 |        0 |       4 |
| MO      |        0 |        0 |        0 |        0 |        1 |        0 |        1 |        0 |        0 |        0 |       2 |
| MS      |        0 |        1 |        3 |        0 |        2 |        1 |        0 |        0 |        1 |        0 |       8 |
| MT      |        0 |        0 |        0 |        0 |        0 |        3 |        0 |        0 |        1 |        0 |       4 |
| NC      |        0 |        1 |        2 |        2 |        1 |        0 |        0 |        0 |        0 |        0 |       6 |
| ND      |        0 |        0 |        0 |        0 |        0 |        0 |        0 |        1 |        0 |        0 |       1 |
| NE      |        0 |        0 |        0 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |       1 |
| NH      |        1 |        2 |        0 |        0 |        0 |        0 |        0 |        0 |        0 |        0 |       3 |
| NJ      |        0 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |        0 |        0 |       1 |
| NM      |        0 |        0 |        0 |        0 |        0 |        2 |        0 |        0 |        0 |        0 |       2 |
| NV      |        0 |        0 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |        0 |       1 |
| NY      |        0 |        0 |        0 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |       1 |
| OH      |        0 |        1 |        6 |        0 |        3 |        1 |        0 |        0 |        0 |        0 |      11 |
| OR      |        0 |        0 |        0 |        0 |        1 |        1 |        1 |        0 |        1 |        0 |       4 |
| PA      |        0 |        1 |        1 |        2 |        4 |        1 |        0 |        0 |        0 |        0 |       9 |
| RI      |        1 |        0 |        1 |        0 |        0 |        0 |        1 |        0 |        0 |        0 |       3 |
| SC      |        0 |        1 |        3 |        0 |        1 |        1 |        1 |        0 |        0 |        0 |       7 |
| SD      |        0 |        0 |        0 |        0 |        0 |        0 |        1 |        1 |        0 |        0 |       2 |
| TN      |        0 |        0 |        0 |        3 |        0 |        0 |        0 |        0 |        0 |        0 |       3 |
| TX      |        0 |        0 |        0 |        1 |        1 |        1 |        0 |        0 |        0 |        0 |       3 |
| UT      |        0 |        0 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |        0 |       1 |
| VA      |        1 |        0 |        3 |        0 |        0 |        1 |        0 |        0 |        0 |        0 |       5 |
| VT      |        0 |        0 |        4 |        0 |        3 |        0 |        0 |        0 |        0 |        0 |       7 |
| WA      |        0 |        0 |        0 |        0 |        0 |        3 |        0 |        0 |        0 |        0 |       3 |
| WI      |        0 |        0 |        2 |        0 |        2 |        3 |        0 |        0 |        0 |        0 |       7 |
| WV      |        1 |        1 |        1 |        0 |        1 |        6 |        0 |        0 |        0 |        0 |      10 |
| WY      |        0 |        0 |        0 |        0 |        0 |        0 |        0 |        0 |        1 |        0 |       1 |
| total   |        8 |        8 |       38 |       15 |       33 |       40 |        7 |       12 |       11 |        1 |     173 |

## Where the issues sit: already in reading scope (>=1870) vs needing pre-1870 reading (candidates, first railroad)

| set                 |   towns |   pre issues >=1870 |   pre issues <1870 |   post10 issues >=1870 |   post10 issues <1870 |   towns with all pre issues >=1870 |   towns needing pre-1870 reading |   towns with prices in our data |   towns with any market_local issue read |
|:--------------------|--------:|--------------------:|-------------------:|-----------------------:|----------------------:|-----------------------------------:|---------------------------------:|--------------------------------:|-----------------------------------------:|
| all candidates      |     173 |               47496 |             126831 |                  81420 |                 47415 |                                 41 |                              132 |                              48 |                                       82 |
| excluding old towns |     145 |               32226 |              42967 |                  61288 |                 26972 |                                 40 |                              105 |                              44 |                                       73 |

By arrival decade:

|   arrival_decade |   towns |   pre_ge1870 |   pre_lt1870 |   post_ge1870 |   post_lt1870 |   with_prices |   old_towns |   median_bracket_w |
|-----------------:|--------:|-------------:|-------------:|--------------:|--------------:|--------------:|------------:|-------------------:|
|             1830 |       8 |            0 |        18853 |             0 |          9948 |             0 |           6 |                  0 |
|             1840 |       8 |            0 |         5577 |             0 |          3124 |             2 |           2 |                  0 |
|             1850 |      38 |            0 |        21362 |             0 |         25038 |             9 |           4 |                  2 |
|             1860 |      15 |            0 |        26042 |          4183 |          9305 |             5 |           1 |                  3 |
|             1870 |      33 |         1306 |        16938 |         19977 |             0 |            15 |           4 |                  4 |
|             1880 |      40 |        19478 |        36976 |         39650 |             0 |             8 |           6 |                  4 |
|             1890 |       7 |         7445 |          450 |          5797 |             0 |             2 |           1 |                  5 |
|             1900 |      12 |         7466 |          244 |          6063 |             0 |             4 |           2 |                  5 |
|             1910 |      11 |        11476 |          389 |          5648 |             0 |             3 |           2 |                  8 |
|             1920 |       1 |          325 |            0 |           102 |             0 |             0 |           0 |                  9 |

## Reading cost under a monthly sample (one issue per town-month; first railroad, candidates)

| set                         |   towns |   pre 5 yrs: town-months |   pre 5 yrs: pages |   pre 10 yrs: town-months |   pre 10 yrs: pages |   pre 10 yrs <1870 (new reading) |   post 10 yrs: town-months |   post 10 yrs <1870 (new reading) |
|:----------------------------|--------:|-------------------------:|-------------------:|--------------------------:|--------------------:|---------------------------------:|---------------------------:|----------------------------------:|
| all candidates              |     173 |                     7082 |              30869 |                     12462 |               53156 |                             7102 |                      15325 |                              5702 |
| excluding old towns         |     145 |                     5798 |              25193 |                      9958 |               42100 |                             5570 |                      12568 |                              4409 |
| arrival bracket ends <=1880 |     102 |                     4003 |              16269 |                      6888 |               27805 |                             6718 |                       8814 |                              5702 |
| needs pre-1870 reading      |     132 |                     5261 |              21869 |                      9201 |               37781 |                             7102 |                      11624 |                              5702 |

## Midwest focus states (OH IA MO KS IL IN WI MN NE MI)

| state   |   towns_with_papers |   with_any_pre |   cand |   cand2y |   cand2y_with_prices |   second_rr_cand2y |
|:--------|--------------------:|---------------:|-------:|---------:|---------------------:|-------------------:|
| IA      |                  28 |             13 |      6 |        4 |                    2 |                  3 |
| IL      |                  21 |              7 |      3 |        3 |                    0 |                  4 |
| IN      |                  14 |              6 |      5 |        5 |                    0 |                  1 |
| KS      |                  34 |              9 |      2 |        2 |                    2 |                  5 |
| MI      |                  24 |              8 |      4 |        4 |                    2 |                  4 |
| MN      |                  31 |              9 |      5 |        4 |                    0 |                  6 |
| MO      |                  38 |              8 |      2 |        2 |                    2 |                  1 |
| NE      |                  25 |              5 |      1 |        1 |                    1 |                  1 |
| OH      |                  76 |             21 |     12 |       11 |                    8 |                  9 |
| WI      |                  24 |              9 |      7 |        7 |                    0 |                  1 |

All Midwest first-railroad candidates (>=20 issues, >=2 yrs each side):

| town              | st   |   lower |   upper |   wiki yr | first issue   |   pre |   pre yrs |   post10 |   pre<1870 |   mo pre10 |   mo post10 |   prices | old town   |
|:------------------|:-----|--------:|--------:|----------:|:--------------|------:|----------:|---------:|-----------:|-----------:|------------:|---------:|:-----------|
| Davenport         | IA   |    1852 |    1854 |       nan | 1847-08-26    |   223 |         5 |     3275 |        223 |         53 |         117 |        0 | False      |
| Burlington        | IA   |    1854 |    1856 |       nan | 1839-06-06    |   564 |        11 |      432 |        564 |         72 |         102 |        0 | False      |
| Ottumwa           | IA   |    1858 |    1861 |      1859 | 1849-11-02    |   393 |         9 |      461 |        393 |         98 |         111 |      295 | False      |
| Tipton            | IA   |    1868 |    1872 |       nan | 1853-11-12    |   707 |        15 |      248 |        707 |        120 |          57 |       62 | False      |
| Joliet            | IL   |    1850 |    1852 |       nan | 1846-05-05    |   122 |         3 |      102 |        122 |         32 |          24 |        0 | False      |
| Ottawa            | IL   |    1852 |    1854 |       nan | 1840-05-23    |   578 |        12 |      451 |        578 |        120 |         118 |        0 | False      |
| Canton            | IL   |    1861 |    1863 |       nan | 1849-01-26    |   440 |        11 |      354 |        440 |        108 |          85 |        0 | False      |
| Indianapolis      | IN   |    1845 |    1850 |       nan | 1841-07-21    |   182 |         4 |      184 |        182 |         42 |          47 |        0 | False      |
| Evansville        | IN   |    1850 |    1852 |       nan | 1840-10-14    |   415 |         9 |     2887 |        415 |         67 |         120 |        0 | False      |
| Richmond          | IN   |    1852 |    1854 |       nan | 1831-01-08    |   755 |        20 |      313 |        755 |        112 |          95 |        0 | False      |
| Plymouth          | IN   |    1854 |    1856 |       nan | 1851-04-16    |    76 |         3 |      982 |         76 |         20 |         120 |        0 | False      |
| Jasper            | IN   |    1877 |    1881 |       nan | 1858-03-19    |   884 |        19 |      518 |        538 |        120 |         120 |        0 | False      |
| Leavenworth       | KS   |    1868 |    1871 |       nan | 1854-09-15    |    52 |         2 |      365 |         52 |          0 |          88 |       68 | False      |
| Emporia           | KS   |    1868 |    1872 |      1869 | 1857-06-06    |   443 |        11 |      519 |        443 |        112 |         120 |      171 | False      |
| Grand Haven       | MI   |    1856 |    1858 |       nan | 1851-07-02    |   221 |         5 |      317 |        221 |         53 |          80 |        0 | False      |
| Paw Paw           | MI   |    1868 |    1872 |       nan | 1858-01-14    |    44 |         2 |      519 |         44 |         13 |         120 |      111 | False      |
| Alpena            | MI   |    1881 |    1889 |      1886 | 1871-06-29    |   485 |        10 |      261 |          0 |        115 |          60 |        0 | False      |
| Belding           | MI   |    1898 |    1903 |       nan | 1895-05-02    |    94 |         3 |      440 |          0 |         24 |         105 |      226 | False      |
| Saint Paul        | MN   |    1863 |    1868 |       nan | 1849-04-28    |  1918 |        14 |     1249 |       1918 |        120 |         120 |        0 | False      |
| Saint Cloud       | MN   |    1868 |    1872 |       nan | 1857-12-10    |   433 |        11 |      524 |        433 |        114 |         120 |        0 | False      |
| Princeton         | MN   |    1881 |    1889 |       nan | 1877-06-01    |   154 |         4 |      492 |          0 |         42 |         114 |        0 | False      |
| Redwood Falls     | MN   |    1903 |    1911 |       nan | 1873-05-01    |  1096 |        23 |      517 |          0 |        120 |         120 |        0 | True       |
| Lexington         | MO   |    1868 |    1872 |       nan | 1866-04-25    |    87 |         2 |      544 |         87 |         21 |         120 |      119 | False      |
| Sainte Genevieve  | MO   |    1893 |    1898 |       nan | 1872-06-14    |   736 |        18 |      503 |          0 |         97 |         120 |      342 | False      |
| Red Cloud         | NE   |    1877 |    1881 |       nan | 1873-10-09    |   113 |         4 |      398 |          0 |         36 |         102 |       95 | False      |
| Cincinnati        | OH   |    1840 |    1840 |       nan | 1823-01-01    |  1915 |        13 |      495 |       1915 |         69 |          20 |        0 | False      |
| Ravenna           | OH   |    1850 |    1852 |      1851 | 1837-05-04    |   243 |         7 |      547 |        243 |         55 |         104 |      218 | False      |
| Upper Sandusky    | OH   |    1852 |    1854 |       nan | 1845-09-12    |   147 |         6 |      457 |        147 |         50 |         109 |       38 | False      |
| Cadiz             | OH   |    1854 |    1856 |      1854 | 1844-03-21    |   293 |         7 |      488 |        293 |         72 |         120 |        0 | False      |
| Lancaster         | OH   |    1854 |    1856 |       nan | 1847-07-02    |   332 |         7 |      447 |        332 |         78 |         107 |        7 | False      |
| Carrollton        | OH   |    1854 |    1856 |       nan | 1836-01-01    |   523 |        12 |      103 |        523 |         89 |          24 |        0 | False      |
| Perrysburg        | OH   |    1856 |    1858 |       nan | 1854-01-16    |   100 |         2 |      506 |        100 |         24 |         120 |      513 | False      |
| Pomeroy           | OH   |    1868 |    1872 |       nan | 1844-02-07    |   567 |        15 |       42 |        567 |         74 |          10 |        1 | False      |
| Woodsfield        | OH   |    1868 |    1872 |       nan | 1844-03-08    |  1158 |        24 |      492 |       1158 |        120 |         120 |      199 | False      |
| Gallipolis        | OH   |    1868 |    1872 |       nan | 1850-07-04    |   554 |        15 |      197 |        554 |         79 |          49 |       48 | False      |
| Saint Clairsville | OH   |    1877 |    1881 |       nan | 1853-01-07    |  1158 |        24 |      517 |        808 |        119 |         120 |       69 | False      |
| Kenosha           | WI   |    1854 |    1856 |       nan | 1840-06-16    |   688 |        14 |      520 |        688 |        120 |         120 |        0 | False      |
| Mineral Point     | WI   |    1854 |    1856 |       nan | 1847-09-03    |   315 |         7 |      523 |        315 |         76 |         120 |        0 | False      |
| Manitowoc         | WI   |    1872 |    1877 |       nan | 1859-07-12    |   847 |        13 |      538 |        671 |        120 |         120 |        0 | False      |
| Wisconsin Rapids  | WI   |    1872 |    1877 |       nan | 1858-02-17    |   334 |         9 |      512 |        292 |         49 |         120 |        0 | False      |
| Lancaster         | WI   |    1877 |    1881 |       nan | 1843-03-18    |  1224 |        31 |      567 |        869 |        120 |         120 |        0 | True       |
| River Falls       | WI   |    1877 |    1881 |       nan | 1857-06-13    |   452 |        10 |      520 |        177 |         53 |         120 |        0 | False      |
| Superior          | WI   |    1881 |    1889 |       nan | 1870-09-08    |   526 |        11 |      522 |          0 |        120 |         120 |        0 | False      |

## Top 30 first-railroad candidates (not old towns), ranked by min(town-months with an issue in the 10 pre-rail years, in the 10 post years)

Bracket = (lower, upper]; `pre` = issues in years < lower; `post10` = issues in upper+1..upper+10; `pre<1870` = pre issues outside current reading scope; `prices` = issues with price rows in output/analysis_panel/rows.parquet.

| town              | st   |   lower |   upper |   wiki yr | first issue   |   papers |   pre |   pre yrs |   in |   post10 |   pre<1870 |   mo pre10 |   mo post10 |   prices |
|:------------------|:-----|--------:|--------:|----------:|:--------------|---------:|------:|----------:|-----:|---------:|-----------:|-----------:|------------:|---------:|
| Woodsfield        | OH   |    1868 |    1872 |       nan | 1844-03-08    |        1 |  1158 |        24 |  261 |      492 |       1158 |        120 |         120 |      199 |
| Hartford          | KY   |    1903 |    1911 |       nan | 1875-01-06    |        2 |  1948 |        28 |  938 |     1014 |          0 |        120 |         120 |        3 |
| Tombstone         | AZ   |    1903 |    1911 |       nan | 1881-12-19    |       11 |  2067 |        20 |  290 |      509 |          0 |        120 |         120 |        0 |
| Saint Paul        | MN   |    1863 |    1868 |       nan | 1849-04-28    |       36 |  1918 |        14 |  490 |     1249 |       1918 |        120 |         120 |        0 |
| Ellsworth         | ME   |    1881 |    1889 |       nan | 1855-01-12    |        1 |  1343 |        26 |  472 |      525 |        776 |        120 |         120 |        0 |
| Covington         | LA   |    1903 |    1911 |       nan | 1878-10-26    |        1 |  1244 |        25 |  452 |      524 |          0 |        120 |         120 |        0 |
| Colfax            | LA   |    1898 |    1903 |       nan | 1876-07-15    |        2 |  1093 |        22 |  313 |      524 |          0 |        120 |         120 |        0 |
| Jasper            | IN   |    1877 |    1881 |       nan | 1858-03-19    |        1 |   884 |        19 |  252 |      518 |        538 |        120 |         120 |        0 |
| Grangeville       | ID   |    1903 |    1911 |       nan | 1886-06-18    |        2 |   855 |        17 |  674 |     1030 |          0 |        120 |         120 |        0 |
| Manitowoc         | WI   |    1872 |    1877 |       nan | 1859-07-12    |        2 |   847 |        13 |  543 |      538 |        671 |        120 |         120 |        0 |
| Pascoag           | RI   |    1893 |    1898 |       nan | 1880-02-12    |        5 |   713 |        13 |  382 |      517 |          0 |        120 |         120 |        0 |
| Kenosha           | WI   |    1854 |    1856 |       nan | 1840-06-16    |        8 |   688 |        14 |  153 |      520 |        688 |        120 |         120 |        0 |
| Saint Johnsbury   | VT   |    1850 |    1852 |       nan | 1837-08-08    |        6 |   645 |        13 |  156 |      523 |        645 |        120 |         120 |        0 |
| Superior          | WI   |    1881 |    1889 |       nan | 1870-09-08    |        1 |   526 |        11 |  461 |      522 |          0 |        120 |         120 |        0 |
| Saint Clairsville | OH   |    1877 |    1881 |       nan | 1853-01-07    |        2 |  1158 |        24 |  260 |      517 |        808 |        119 |         120 |       69 |
| Charlotte         | NC   |    1852 |    1854 |       nan | 1836-01-01    |        6 |   763 |        16 |   45 |      505 |        763 |        119 |         120 |       20 |
| Olympia           | WA   |    1877 |    1881 |       nan | 1852-09-11    |        5 |  1279 |        25 |  260 |      585 |        921 |        119 |         120 |        0 |
| Ebensburg         | PA   |    1861 |    1863 |       nan | 1849-04-12    |        5 |   652 |        12 |  284 |      634 |        652 |        120 |         119 |        0 |
| Ottawa            | IL   |    1852 |    1854 |       nan | 1840-05-23    |        5 |   578 |        12 |  137 |      451 |        578 |        120 |         118 |        0 |
| Prescott          | AZ   |    1881 |    1889 |       nan | 1868-08-01    |        8 |   611 |        13 |  369 |      607 |         71 |        115 |         120 |        0 |
| Saint Cloud       | MN   |    1868 |    1872 |       nan | 1857-12-10    |        4 |   433 |        11 |  259 |      524 |        433 |        114 |         120 |        0 |
| Emporia           | KS   |    1868 |    1872 |      1869 | 1857-06-06    |        3 |   443 |        11 |  259 |      519 |        443 |        112 |         120 |      171 |
| Staunton          | VA   |    1854 |    1856 |       nan | 1827-04-13    |        9 |   990 |        21 |  284 |      832 |        990 |        120 |         112 |        0 |
| Bel Air           | MD   |    1881 |    1889 |       nan | 1861-01-19    |        3 |   941 |        20 |  466 |      520 |        419 |        110 |         120 |        0 |
| Saratoga          | WY   |    1903 |    1911 |       nan | 1888-06-07    |        2 |  1158 |        15 |  468 |      469 |          0 |        120 |         109 |        0 |
| Little Rock       | AR   |    1858 |    1861 |       nan | 1830-03-31    |       44 |  2064 |        28 |  383 |     1360 |       2064 |        120 |         108 |        4 |
| Clearfield        | PA   |    1868 |    1872 |       nan | 1854-06-15    |        2 |  1195 |        14 |  432 |      449 |       1195 |        120 |         108 |        0 |
| Burlington        | VT   |    1845 |    1850 |       nan | 1836-01-08    |        3 |   486 |         9 |  229 |      520 |        486 |        108 |         120 |        0 |
| Seattle           | WA   |    1881 |    1889 |       nan | 1871-12-04    |       22 |  1582 |        10 | 2525 |     3933 |          0 |        104 |         120 |        0 |
| Dallas            | TX   |    1868 |    1872 |       nan | 1855-12-08    |        4 |   440 |        13 |  252 |     2802 |        440 |        101 |         101 |        0 |

## Second railroad (third crossing track within 2 km): candidates (>=2 yrs each side, not old towns) by state and decade

121 towns; with prices in our data: 42; pre issues >=1870: 59320, <1870: 55985

| state   |   1850 |   1860 |   1870 |   1880 |   1890 |   1900 |   1910 |   total |
|:--------|-------:|-------:|-------:|-------:|-------:|-------:|-------:|--------:|
| AR      |      0 |      0 |      0 |      2 |      0 |      0 |      2 |       4 |
| AZ      |      0 |      0 |      0 |      0 |      1 |      0 |      1 |       2 |
| CO      |      0 |      0 |      0 |      0 |      0 |      0 |      2 |       2 |
| CT      |      1 |      0 |      1 |      0 |      0 |      0 |      0 |       2 |
| FL      |      0 |      0 |      0 |      0 |      1 |      0 |      0 |       1 |
| GA      |      0 |      0 |      0 |      0 |      1 |      0 |      0 |       1 |
| IA      |      1 |      0 |      2 |      0 |      0 |      0 |      0 |       3 |
| ID      |      0 |      0 |      0 |      0 |      0 |      2 |      1 |       3 |
| IL      |      1 |      1 |      2 |      0 |      0 |      0 |      0 |       4 |
| IN      |      1 |      0 |      0 |      0 |      0 |      0 |      0 |       1 |
| KS      |      0 |      0 |      1 |      3 |      1 |      0 |      0 |       5 |
| KY      |      0 |      0 |      1 |      1 |      3 |      0 |      0 |       5 |
| LA      |      0 |      0 |      0 |      0 |      1 |      1 |      2 |       4 |
| MA      |      1 |      0 |      0 |      0 |      0 |      0 |      0 |       1 |
| MD      |      0 |      0 |      0 |      0 |      0 |      1 |      0 |       1 |
| ME      |      0 |      1 |      0 |      0 |      0 |      0 |      0 |       1 |
| MI      |      0 |      0 |      1 |      0 |      1 |      2 |      0 |       4 |
| MN      |      0 |      0 |      1 |      3 |      0 |      1 |      1 |       6 |
| MO      |      0 |      0 |      0 |      1 |      0 |      0 |      0 |       1 |
| MS      |      1 |      0 |      0 |      2 |      1 |      0 |      2 |       6 |
| MT      |      0 |      0 |      0 |      0 |      1 |      0 |      0 |       1 |
| NC      |      1 |      1 |      0 |      0 |      1 |      1 |      1 |       5 |
| ND      |      0 |      0 |      0 |      0 |      0 |      0 |      1 |       1 |
| NE      |      0 |      0 |      0 |      0 |      0 |      0 |      1 |       1 |
| NH      |      1 |      0 |      0 |      0 |      0 |      0 |      0 |       1 |
| NJ      |      0 |      1 |      2 |      0 |      1 |      0 |      0 |       4 |
| NM      |      0 |      0 |      0 |      0 |      0 |      0 |      1 |       1 |
| NV      |      0 |      0 |      0 |      0 |      1 |      0 |      1 |       2 |
| NY      |      1 |      0 |      0 |      0 |      0 |      0 |      0 |       1 |
| OH      |      0 |      3 |      6 |      0 |      0 |      0 |      0 |       9 |
| OK      |      0 |      0 |      0 |      0 |      0 |      0 |      1 |       1 |
| OR      |      0 |      0 |      0 |      1 |      1 |      0 |      1 |       3 |
| PA      |      1 |      0 |      1 |      2 |      1 |      0 |      0 |       5 |
| RI      |      0 |      0 |      2 |      0 |      0 |      0 |      0 |       2 |
| SC      |      0 |      0 |      0 |      3 |      2 |      1 |      0 |       6 |
| SD      |      0 |      0 |      0 |      0 |      0 |      0 |      1 |       1 |
| TN      |      0 |      2 |      1 |      1 |      0 |      0 |      1 |       5 |
| TX      |      0 |      0 |      0 |      1 |      0 |      0 |      0 |       1 |
| UT      |      0 |      0 |      1 |      0 |      0 |      1 |      0 |       2 |
| VA      |      0 |      0 |      1 |      0 |      0 |      0 |      0 |       1 |
| VT      |      1 |      0 |      1 |      0 |      1 |      0 |      0 |       3 |
| WA      |      0 |      0 |      0 |      0 |      2 |      0 |      1 |       3 |
| WI      |      0 |      1 |      0 |      0 |      0 |      0 |      0 |       1 |
| WV      |      0 |      0 |      0 |      2 |      0 |      0 |      0 |       2 |
| WY      |      0 |      0 |      0 |      1 |      0 |      0 |      1 |       2 |
| total   |     11 |     10 |     24 |     23 |     21 |     10 |     22 |     121 |

Top 20:

| town            | st   |   first rr upper |   2nd lower |   2nd upper | first issue   |   pre |   pre yrs |   post10 |   pre<1870 |   prices |
|:----------------|:-----|-----------------:|------------:|------------:|:--------------|------:|----------:|---------:|-----------:|---------:|
| Albany          | OR   |             1872 |        1877 |        1881 | 1865-08-21    |   894 |        12 |      518 |        252 |        1 |
| Hood River      | OR   |             1893 |        1903 |        1911 | 1889-06-08    |   601 |        14 |      522 |          0 |        1 |
| Warren          | MN   |             1881 |        1903 |        1911 | 1880-12-01    |   695 |        16 |      520 |          0 |        0 |
| Saint Paul      | MN   |             1868 |        1868 |        1872 | 1849-04-28    |  2313 |        19 |     2350 |       2313 |        0 |
| Bridgeton       | NJ   |             1863 |        1872 |        1877 | 1852-11-20    |   976 |        20 |      521 |        877 |        0 |
| Anderson        | SC   |             1861 |        1881 |        1889 | 1860-08-14    |  1071 |        18 |      637 |        274 |        0 |
| Madison         | SD   |             1881 |        1903 |        1911 | 1890-04-07    |  3903 |        13 |     3067 |          0 |        0 |
| Saint Johnsbury | VT   |             1852 |        1868 |        1872 | 1837-08-08    |  1585 |        31 |      515 |       1585 |        0 |
| Olympia         | WA   |             1881 |        1889 |        1893 | 1852-09-11    |  1904 |        37 |      521 |        921 |        0 |
| Kenosha         | WI   |             1856 |        1858 |        1861 | 1840-06-16    |   893 |        18 |      522 |        893 |        0 |
| Charles Town    | WV   |             1837 |        1877 |        1881 | 1830-01-06    |  2763 |        44 |     1118 |       2045 |        0 |
| Carson City     | NV   |             1877 |        1893 |        1898 | 1866-08-01    |  7998 |        27 |     3020 |       1043 |        0 |
| York            | SC   |             1854 |        1881 |        1889 | 1855-04-05    |  1261 |        26 |      758 |        724 |        0 |
| Ottawa          | IL   |             1854 |        1868 |        1872 | 1840-05-23    |  1311 |        28 |      532 |       1311 |        0 |
| Raleigh         | NC   |             1840 |        1854 |        1856 | 1836-01-07    |  1394 |        18 |     2101 |       1394 |       14 |
| Blackfoot       | ID   |             1881 |        1898 |        1903 | 1887-06-11    |   554 |        11 |      701 |          0 |        0 |
| Point Pleasant  | WV   |             1872 |        1877 |        1881 | 1862-03-06    |   535 |        14 |      456 |        225 |        0 |
| Hopkinsville    | KY   |             1872 |        1889 |        1893 | 1879-02-18    |   798 |        10 |     1013 |          0 |        5 |
| Emporia         | KS   |             1872 |        1872 |        1877 | 1857-06-06    |   650 |        15 |      518 |        548 |      171 |
| Guthrie         | OK   |             1889 |        1903 |        1911 | 1893-09-03    |  2773 |        10 |     2887 |          0 |        0 |

## Caveat numbers

- Bracket width among first-rr candidates (yrs): 0: 18, 2: 34, 3: 11, 4: 47, 5: 34, 8: 28, 9: 1
- Candidates whose paper starts >=30 yrs before the bracket (old towns): 28 of 173; >=50 yrs: 8
- Second-railroad brackets in the same Atack interval as the first (simultaneous lines, dropped from r2 candidates): 120 towns
- Candidates with a title flagged moved/multi-place: 22
- Candidates with a pilot Wikipedia year (narrowed_year): 5; of those the wiki year is < lower (map lag would move issues from pre to in): 0

## Caveats

1. **Bracket width / map lag.** Atack benchmark brackets are 2-9 years wide (median 4; 1881-89 is 8). Validation found
   the true year often equals the bracket's lower year or one before it, and early maps sometimes show lines a year or
   two before they opened. Counting only years < lower as pre-rail protects the pre-period from map lag by one year,
   but the true date can still be 2 years earlier (pilot: 11 of 46 wiki years fell before the bracket). Any event study
   should first pin the year (pilot Wikipedia years exist for only 5 candidates; Poor's Manual or the paper's own "first
   train" item would date the rest) and drop the bracket years.
2. **Old towns.** 28 of the 173 candidates have papers starting 30+ years before the bracket (Richmond VA, Boston,
   Portsmouth NH, New York, Washington DC, Alexandria ...). Most are coastal or river ports where rail was one more link
   in an existing market; GNIS points in big cities can also sit >2 km from the terminal (New York's bracket 1877-81 is an
   artifact of ferry-terminated lines). They are listed separately and excluded from the top lists.
3. **River towns and the 2 km rule.** The circle can pick up a line across a river before the town itself is served
   (Davenport IA gets Rock Island's 1854 line; the bridge came 1856).
4. **Papers that moved.** 250 titles that moved or sit >25 km from the named town are excluded from town totals
   (they could be split by date of move and reassigned; not done); 22 candidate towns still include a title listing several places or a fixed coordinate (`moved_or_multi`). Check
   these titles' place of publication in the pre-period.
5. **Pooled papers.** Town counts add issues of all papers in the town; a town-month counts once in the cost.
6. **Many late-arrival candidates are already in scope.** Arrivals 1881-1911 (LA, AZ, ID, MT, WA, WV, KY ...) have
   pre-periods after 1870, so the existing monthly reading covers them once those papers are read; 40 of the 145
   non-old-town candidates need no pre-1870 reading at all.
7. **Prices.** Only 48 of 173 candidate towns have price rows in the current panel (much of the reading is still
   unread there); the pre-1870 market column is an assumption.
