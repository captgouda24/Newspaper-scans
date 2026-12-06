# Local market prices: finding them from OCR text (test, 2026-12-06)

**Scope (owner decision, 2026-12-06):** only local prices, meaning the paper's own town or nearby. Distant-city wire markets (Chicago, Kansas City, Omaha, New York...) and stock or money reports get heading, place and box only. National series for those already exist.

## Sample
29 issues of small-town papers in KS, NE, IA, OH and MI, 1876–1917, drawn at random (seed 20261207, `rural_sample.json`); 192 pages. One more issue failed the loc.gov lookup.

## Arms
- **Reference** (`ref/`): the current method under the local scope. One Opus worker per issue looks at the overview of every page, zooms on every report and transcribes the local ones (`card_local.md`).
- **T** (`armT_out/`): prelocated. `scripts/markets/local_test/locate.py` reads LoC's ALTO OCR, finds blocks of short lines with commodity words and prices, and finds market headings. `screen.py` keeps only market-like blocks (drops retail ads and articles). Issues with no such block are skipped, at no model cost. For the rest, one worker per issue opens only zooms of the flagged regions (`card_T.md`).

## Results
| | Reference | T |
|---|---|---|
| Issues opened by the model | 29 | 21 (8 skipped by the OCR screen) |
| Cost per issue, API-list equivalent | $0.267 | **$0.101** (−62%) |
| Local market-report rows | 167 | 166 |
| Same price text as the reference | | 156 |
| T wrote `?` where the reference gave a digit | | 9 |
| Two confident readings that disagree | | 0 |

What T did not get, and why:
- 20 rows: a township assessors' tax valuation list. The reference counted it as local "when unsure"; T judged it not a market report. T is right.
- 4 rows: prize-corn auction results. Borderline.
- 4 rows: prose price mentions in the local news (raspberries 15c a quart, wool 27c, wheat $1). The screen skipped those issues. The reference only found them because its workers happened to zoom into local-news columns. Both methods are unreliable for prose items.
- 1 row: one South Omaha sale line.

## The bigger finding: most small-town issues have no local market report
Only 11 of 29 issues carried a local market table. Many papers never ran one in the issues sampled: the Logan *Ohio Democrat* (1888, 1893), the *Oskaloosa Herald* (1885, 1892, 1912), the *Hays Free Press*, the *Red Cloud Chief*, the *Barbour County Index*. Others ran one every week: Decorah, Columbus, Owosso, Hillsdale, Dowagiac, Wauseon, Beatrice.
So **choosing papers matters more than reading cost.** Running the OCR screen on a few issues per paper and year (CPU only) can list the papers that carry local markets, before any model spending.

## Wilmington 1872 dailies (OCR quality check)
On the 109 finished Wilmington tasks the OCR is much worse (1872 type, ALTO accuracy about 45%). The finder caught 17 of 25 local reports by count, holding 179 of 214 quotes (`evalw.py`). Most misses were prose reports. For early dailies with poor OCR, the screen needs a fallback: overviews for issues where it finds nothing.

## Files
- `scripts/markets/local_test/`: locate.py, screen.py, mkcand.py (regions), evalr.py (finder vs reference), scoreT.py (rows vs reference), evalw.py (Wilmington), fetch scripts.
- ALTO files are not stored: they are re-fetchable from tile.loc.gov.
