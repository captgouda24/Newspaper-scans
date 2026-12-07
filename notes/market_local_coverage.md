# market_local: how local, how dense, and what's still to come (2026-12-07)

From the 6,370 results on `queue-state` at 2026-12-07 22:53 UTC (Kansas, Nebraska, Iowa, Ohio, Michigan).
Map: `output/market_local/towns_by_decade.png`.

## How local
- 2,775 local reports in 2,059 issues, 147 papers, 104 towns. A quarter of issues print 2+ local reports
  (county papers printing neighbouring towns: Tipton IA prints Stanwood and Muscatine).
- Of reports whose `market_place` could be placed (85%): 94% are the paper's own town, 2% a town 1-40 km away,
  3% a regional hub 40-160 km away (Cleveland, Columbus, Wheeling, Wichita, Davenport, St. Joseph, Lincoln),
  1% farther. Hubs and the Western Reserve cheese boards are a middle tier to decide on.
- 36% of reports name a dealer or firm ("Corrected weekly by Ketterer & Morris"). Price dates are a median of
  1 day before the issue (93% within a week).
- Same-month price gaps between towns grow with distance (wheat: 6% at 25-50 km, 8% at 100-200 km, 37% beyond
  400 km), as local prices should.

## How far apart (all decades pooled, 104 towns)
- Nearest other town: median 39 km (quartiles 27-61); 2nd nearest 63 km; 3rd 85 km. Ohio 28 km, Iowa 36,
  Michigan 48, Kansas 58, Nebraska 67. Only 9 pairs within 25 km; 70 within 50 km; 269 within 100 km.
- Within a decade the towns are fewer and sparser:

| Decade | Towns with local markets | Nearest-town median km | Pairs within 50 km | within 100 km |
|---|---:|---:|---:|---:|
| 1870s | 44 | 42 | 19 | 81 |
| 1880s | 34 | 95 | 5 | 11 |
| 1890s | 36 | 66 | 8 | 21 |
| 1900s | 41 | 61 | 6 | 22 |
| 1910s | 33 | 99 | 3 | 14 |
| 1920s | 21 | 93 | 5 | 13 |

## Is this an artefact of the 1870-76 lean? Mostly not for towns; yes for depth
- The paper screen of the five states is nearly done: of 544 paper-decades, 242 are open (local report found),
  278 closed (sample had none), 24 not finished. All 270 papers have been sampled. So **few new towns will appear
  in these five states**: the town counts per decade above are close to final (the 24 unfinished decades and the
  1-in-50 audit of closed decades could add a handful).
- What the lean affects is **depth**: in open decades, 68% of the 1870s monthly issues are read, against 5-16% for
  the 1880s-1920s (about 9,900 monthly issues left). Reading them adds months per town, not towns.
- New towns will come from the other states: 2,604 papers in 1,249 towns, 48 states, about 258,000 monthly
  issues, not yet screened.

## Coordinates corrected
`data/ref/ca_title_coord_fixes.csv`: 8 Chronicling America titles whose LoC coordinates were 172-691 km off
(McArthur OH, Harrison NE, Brownville NE, Danskeren in Blair NE), corrected from `kelvins/US-Cities-Database` with
the county checked against the title. The other 264 papers agree with that list to a median of 1 km.
