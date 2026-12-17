# County-week coverage of the market_local readings (2026-12-17)

**Corrected totals.** Every finished market_local issue on queue-state `b877d755` (2026-12-17 01:12 UTC) is now linked to
its historical county, for all states. The result is **82,726 county-weeks with a local price report in 967 counties**
(74,223 county-weeks in 919 counties for 1870-1922 only). The earlier figure, 53,297 county-weeks in 161 counties, came
from the 341-paper link; on the same six states (KS NE IA OH MI MO) the new link gives 63,624 county-weeks in 209
counties.

## How it is counted

- **Issues**
  - Source: `queue.issue_facts("market_local", tids)` from main's `scripts/queue.py`, run on every finished task: 323,731 result folders (first readings and `<id>_R` re-reads), which are 244,483 distinct issues.
  - It read a sparse detached worktree of queue-state through QPath, archive included (`output/coverage/code/issue_facts_all.py`, about 2 minutes).
  - **Local price:** an issue counts as having a local price if its first reading or any `_R` re-read has a local report with price rows that passes queue.py's place check (own town, or a non-terminal place within 50 miles).
  - `_R` re-reads add 12,469 issues that the first reading missed. Of the 244,483 issues, 91,070 have a local price.
  - Per-issue facts are in `output/coverage/issue_facts_market_local.csv.gz`.
- **County:** paper and year are matched to an AHCB county through `data/link/paper_county_year.csv.gz` (below). 244,212 issues link, as do 91,020 of the 91,070 with a local price. The unlinked issues are Hawaii before 1900, Puerto Rico, the Virgin Islands, and two lccns with no LoC title record.
- **Week:** the ISO year-week of the issue date. A county-week "has a local price" if any issue from any paper in that county that week has one.
- **State:** the paper's state.
- **Files:**
  - `output/coverage/county_week_summary.csv`: state x decade, plus state totals and an overall row. Columns cover issues, papers, county-weeks, county-years and counties, each as read and as with a local price.
  - Code: `output/coverage/code/county_weeks.py`.

## Paper -> county link (`data/link/paper_county_year.csv.gz`)

- **Papers:** all 6,227 market_local papers, meaning every paper with an issue in scope or read: 3,879 LoC lccns, 2,347 portal title ids (adv, unl, ga, ok, tx, fl, sc) and the Ord Quiz.
- **Rows:** one per paper and year held.
- **County:** the AHCB county version alive on 1 June of that year, taken from the Newberry national file, which also covers territories (Dakota, Indian and Oklahoma Territories). It is found by point in polygon, or the nearest polygon within 5 km. This is the method of `scripts/gaez/link_papers_counties.py`, with the same county ids.
- **Coordinates:** from the canonical dataset's papers table (LoC title coordinates plus fixes, and the portal reading titles). Two repairs were made:
  - **141 papers** whose LoC point was more than 10 km from the GNIS point of the title town, inside LoC's own place-of-publication county, now use the GNIS point. LoC's geocoder had picked a same-name town: Rich Hill, Mo. had been put in Livingston Co., not Bates; Benton, Mo. in Crawford, not Scott; and the Pomeroy, O. paper at Columbus.
  - **17 papers** whose point fell in another state were re-geocoded. One example is the Julesburg Grit-Advocate (Colo.), which the old link had put in Deuel Co., Neb.
- **Match rate:**

  | Papers | Matched |
  |---|---|
  | All papers | 6,201 / 6,227 (99.6%) |
  | Read papers | 5,275 / 5,292 (99.7%) |
  | Papers with a local report | 2,654 / 2,661 (99.7%) |

- **Paper-years:** 98.8% fall in the paper's own state or its territory. The exceptions are pre-statehood years and multi-town papers.
- **Unmatched:**
  - Honolulu papers before 1900, which have no AHCB county;
  - Puerto Rico (6 papers);
  - St. Croix;
  - sn85038313 (a Connecticut batch, 1879-80) and sn87093109 (a Washington batch, 1875), which have no LoC title record here: loc.gov returned 503 and chroniclingamerica 403;
  - two papers with no town.
- **Cautions:**
  - **Multi-town LoC records** (266 papers, 105 of them with local reports) are placed at one town: the title's town where it could be checked.
  - **Agreement with the old link:** on the 341 papers it covered, 99.1% of overlapping paper-years give the same county.

## Totals by state (all years)

| state | issues read | issues w/ local | papers w/ local | county-weeks read | county-weeks w/ local | county-years read | county-years w/ local | counties read | counties w/ local |
|---|---|---|---|---|---|---|---|---|---|
| all | 244,212 | 91,020 | 2,454 | 212,849 | 82,726 | 17,451 | 8,482 | 1,405 | 967 |
| OH | 33,188 | 20,305 | 108 | 30,967 | 20,069 | 893 | 769 | 57 | 52 |
| NE | 43,782 | 19,926 | 167 | 31,600 | 14,161 | 1,381 | 1,045 | 56 | 54 |
| IA | 28,452 | 13,519 | 60 | 24,626 | 12,740 | 584 | 513 | 22 | 22 |
| KS | 31,193 | 8,980 | 52 | 28,472 | 8,798 | 623 | 461 | 32 | 31 |
| MI | 19,148 | 6,644 | 29 | 18,798 | 6,603 | 470 | 320 | 23 | 21 |
| GA | 5,502 | 1,723 | 308 | 5,074 | 1,649 | 1,919 | 709 | 137 | 95 |
| PA | 3,933 | 1,607 | 50 | 3,605 | 1,556 | 382 | 237 | 35 | 28 |
| SC | 3,646 | 1,419 | 71 | 3,508 | 1,379 | 601 | 282 | 37 | 29 |
| TX | 5,299 | 1,430 | 254 | 4,858 | 1,316 | 1,673 | 562 | 155 | 89 |
| MO | 6,577 | 1,255 | 42 | 6,546 | 1,253 | 428 | 230 | 40 | 29 |
| WI | 2,212 | 1,298 | 31 | 2,105 | 1,249 | 237 | 197 | 19 | 13 |
| OK | 5,623 | 1,202 | 340 | 3,892 | 1,019 | 1,166 | 459 | 76 | 66 |
| MN | 1,133 | 576 | 33 | 1,112 | 571 | 221 | 137 | 25 | 18 |
| SD | 963 | 225 | 42 | 924 | 209 | 206 | 70 | 34 | 22 |
| ND | 677 | 129 | 23 | 662 | 126 | 141 | 59 | 18 | 16 |

The other 35 states and territories are in the CSV. Between them they have about 10,000 county-weeks with a local price.

## By decade (all states)

| decade | issues read | issues w/ local | county-weeks read | county-weeks w/ local | county-years w/ local | counties w/ local |
|---|---|---|---|---|---|---|
| 1820-60s | 28,800 | 8,847 | 25,486 | 8,503 | 1,518 | (see CSV) |
| 1870 | 34,480 | 18,058 | 32,937 | 17,761 | 1,478 | 350 |
| 1880 | 34,709 | 13,329 | 32,850 | 12,989 | 1,355 | 379 |
| 1890 | 43,234 | 13,013 | 37,163 | 12,418 | 1,145 | 395 |
| 1900 | 49,695 | 18,480 | 40,731 | 15,618 | 1,403 | 446 |
| 1910 | 43,164 | 15,856 | 35,745 | 12,933 | 1,256 | 337 |
| 1920 | 10,130 | 3,437 | 7,944 | 2,505 | 327 | 186 |

County-weeks with a local price in the grain states, by decade:

| decade | IA | KS | MI | MN | MO | ND | NE | OH | SD |
|---|---|---|---|---|---|---|---|---|---|
| 1870 | 2,633 | 1,455 | 463 | 151 | 217 | 0 | 792 | 6,366 | 14 |
| 1880 | 1,427 | 1,693 | 1,059 | 81 | 320 | 25 | 1,923 | 3,406 | 72 |
| 1890 | 1,738 | 1,951 | 1,450 | 170 | 213 | 37 | 3,292 | 2,310 | 43 |
| 1900 | 3,279 | 2,216 | 1,377 | 59 | 222 | 36 | 4,539 | 2,463 | 51 |
| 1910 | 2,676 | 1,112 | 1,652 | 25 | 207 | 20 | 2,958 | 3,062 | 25 |
| 1920 | 210 | 259 | 371 | 4 | 56 | 8 | 612 | 627 | 4 |

## Notes

- **The "local" definition is stricter than the dataset's `has_local_report`.** That flag counts any report the reader did not mark distant. The place check here moves about 11,000 issues out of "local". These are syndicated price lists of other places that the reader did not mark distant.
- **Thin states:** Minnesota, the Dakotas and the 1920s are thin. MN, ND and SD papers are barely read, which matters for the co-op work (`notes/coop_event_first_look.md`).
- **Snapshot:** these counts are for queue-state `b877d755`. Reading continues, so they grow.
