# Printed-table queue: `stat_table` and `news_items` (branch `claude/table-queue`, 2026-12-13)

Volunteers' agents transcribe printed statistical tables, one page per task, for the shipments, surplus, entry and
crop-statistics work. Three source branches documented the sources, page ranges, schemas and pilots:
- `claude/shipments`: `notes/shipments_terminal.md` section 6, `data/shipments/sources_catalog.csv`,
  `data/terminal/cbot_table_pages.csv`, pilot `data/shipments/pilot.csv`;
- `claude/entry-surplus`: `notes/entry_surplus.md`, `data/surplus/surplus_sources.csv`,
  `data/surplus/terminal_sources.csv`, per-leaf OCR `data/{surplus,entry}/ocr/`, pilots
  `data/surplus/pilot_missouri_1903.csv` and `data/entry/pilot_iowa_regular_dealers_1903.csv`;
- `claude/crop-stats`: `notes/crop_stats.md` section 5 (`crop_table_transcribe`), `data/crops/crop_table_tasks.csv`
  (1,542 pages, Kansas excluded), gold pilot `data/crops/kansas_pilot.csv`.

Those branches proposed one type per source (`shipments_table`, `surplus_mo_block`, `surplus_ne`, `dealer_dir_ia`,
`polk1900_grain`, `terminal_prices`, `crop_table_transcribe`, `gdj_news`). This branch makes them **one generic type,
`stat_table`**, with per-source hints, and a second type, **`news_items`**, for the Grain Dealers' Journal news pages,
whose output is a list of items, not a table.

## What a task is and what it returns
- `stat_table` (`work/types/stat_table.md`): one archive.org leaf. The reader rotates it if needed, reads it in crops
  (`scripts/stat_tables/fetch_page.py`), and either closes it (`not_a_table`, `not_target_table`, `image_unreadable`,
  `duplicate`) or writes `page.json` (tables, printed column headings, units) and `cells.csv`, long format, one row per
  printed row x column: `task_id, table_id, row, row_group, row_label, col_id, column, unit, value, is_total, flags,
  note`. Values are as printed: no commas, fractions as `87 1/2`, blanks empty with flag `blank`, `?` for an illegible
  digit. Every column is checked against its printed total. A mismatch that survives a re-read is kept as printed
  and flagged `total_mismatch`.
- `news_items` (`work/types/news_items.md`): one GDJ page; one row per dateline item of the task's states (now IA, KS,
  NE): town, state, firms, events (built, bought, sold, leased, burned, closed, opened, coop_organized ...), capacity
  in bushels, and the verbatim snippet.

## Code
- `scripts/stat_tables/validate.py`: the checks for both types (standard library). `queue.py done` and `done-many`
  run it and refuse a result that needs fixing (`FIX NEEDED`, exit 6). Readers run it themselves first.
- `scripts/queue.py`: sources with `"kind": "pages"` (`page_candidates`, `materialize_page`). One index row is one
  task, and the params come from the row. Tiers are strict: candidates come from the first tier that still has an
  unclaimed task, so the batch claim's random 2,000-wide window never reaches a later tier early. `table_check` is
  called in `done`. If an uncalibrated reader asks for a type whose only work is in such a source, the claim says
  `CALIBRATION NEEDED`, not `NO WORK OPEN`.
- `scripts/stat_tables/build_tasks.py` builds `data/stat_tables/tasks.csv` from `data/stat_tables/sources.csv` (one row
  per volume, with leaf lists), `crop_pages.csv` (from crop-stats) and `gdj_news_pages.csv` (GDJ pages with dateline
  counts). It uses no network.
- `scripts/stat_tables/seed_queue.py` writes the two queue sources (`tasks/sources/stat_tables.json`,
  `news_items_gdj.json` + gzipped TSV indexes) and pushes them through `queue.py`'s `push_change`.
- `scripts/stat_tables/build.py` reads the finished tasks (done records + results, sparse queue folder OK), validates
  them, and writes `data/stat_tables/cells.csv`, `pages.csv`, `news_items.csv` and `news_pages.csv`. Second readings
  (`_R`, every 10th task) are kept as `reading=replicate`. `--pilots` adds the pilots as `reading=pilot`. The
  committed files hold the pilots only (6 pages, 1,190 cells).
- `scripts/stat_tables/pilots.py` converts the four pilots to results folders (they all pass the validator) and writes
  the calibration set `work/gold/stat_table/`. The set has three pages: Kansas 1879 crops leaf 10, Missouri 1903
  surplus leaf 25, and Iowa 1869 stations leaf 150 (sideways). `scripts/stat_tables/score_gold.py` matches (row label,
  value) pairs. A pass needs at least 97% recall and 97% precision and every page valid. `stat_table` claims need a
  pass. `news_items` has no gold set yet.
- Tests: `python3 scripts/tests/test_stat_tables.py`.

## How the page lists were made
- Missouri 1897 / 1894: leaves whose OCR (entry-surplus `data/surplus/ocr/`) shows at least 3 "commodity, unit" pairs.
  Missouri 1896: leaves with "surplus"/"shipped" (one county per two leaves; the block is on the odd leaf). Missouri
  1903: leaves 25-81, two counties per page. Missouri 1915-16: 536-579. Missouri 1890: 80-162 (layout not checked).
  Nebraska 1903: 144-155. Nebraska 1913: 80-105. Nebraska 1898-99: 99-180.
- Minnesota 1877-1884: leaves whose archive.org OCR matches "commodities shipped" / "going eastward/westward", plus
  the following leaf if it is dense with numbers and not a "business and revenue" table (147 pages; the shipments
  note estimated about 120). Colorado: leaves with "commodities sh" (12). LS&MS: leaves whose head reads "freight
  forwarded (and received)" (1870-1888 and 1892; 1878 not found, 104 pages). Michigan Central 1869-1876: 10 pages.
  South Dakota 1891: 49-75. Montana: 3 pages. Iowa 1869: 151-158 (150 is the pilot).
- CBOT receipts by railroad: the 151 leaves in shipments' `cbot_table_pages.csv` (OCR regex: expect false positives).
- Iowa dealers 1903: the 57 "Names of dealers on ..." and "Line houses" pages, at OCR leaf minus 1. The pilot's leaf 12
  (p. 13) is OCR leaf 13. Polk 1900: grain-dealer pages of IA, KS, MN, MO, NE by the OCR running heads (281-305,
  310-326). Terminal prices: the leaves in `terminal_sources.csv` (St. Louis 51, Minneapolis 6).
- Crop tables: crop-stats' 1,542 pages. 12 Nebraska pages are the Nebraska 1903 surplus pages and are kept once, in
  the surplus tier.
- GDJ news: the 567 issues' hOCR from HF `entry/journals_ocr/`, counted per page with entry-surplus's dateline regex.
  4,752 pages have at least 5 datelines (the note's "4,750 news pages"). 1,741 of them have at least 3 IA/KS/NE
  datelines (about 41,700 items) and are queued now. The other 3,011 are listed in `gdj_news_pages.csv` with empty
  `queue_states`, ready for a later tier.
- archive.org leaf numbers sometimes differ by one from the OCR's. The reader checks n-1 and n+1 and records
  `leaf_read`, and the validator accepts a leaf within one of the task's.

## Tasks (data/stat_tables/tasks.csv)
| Tier | What | Tasks |
|---|---|---|
| 1 | Missouri surplus 1897 (111) and 1903 (57) | 168 |
| 2 | Nebraska surplus 1903 (12) and 1913 (26) | 38 |
| 3 | crop tables priority 1: Ohio Secretary of State (277), Iowa Year Book (293) | 570 |
| 4 | Minnesota station shipments 1877-1884 | 147 |
| 5 | crop tables priority 2: Illinois (68), Minnesota (140), Michigan farms (7) | 215 |
| 6 | CBOT receipts by railroad 1880-1922 | 151 |
| 7 | the rest: Missouri 1894 (106), 1896 (117), 1915-16 (44), 1890 (83); Nebraska 1898-99 (82); stations: Iowa 1869 (8), Colorado (12), South Dakota (27), Montana (3), LS&MS (104), Michigan Central (12); Iowa dealers 1903 (57); Polk 1900 (42); terminal prices (57) | 754 |
| 8 | crop tables priorities 3-5 (Ohio BoA, Indiana, Iowa and Michigan census, Missouri, Michigan BoA, Wisconsin, Dakota, Nebraska) | 745 |
| | **stat_table total** | **2,788** |
| news 1 | GDJ pages with IA/KS/NE items | 1,741 |

The `est_minutes` add up to about 2,400 volunteer-hours, most of it in the crop pages. Model cost by the source notes:
about 13-15k tokens for a full table page and much less for a closed one.

The coordinator's order puts crop priority 1 after the Missouri and Nebraska surplus and before Minnesota. To change
the order, edit `tier` in `sources.csv` / `crop_pages.csv` (`build_tasks.py` maps crop priority 1 to tier 3, 2 to 5,
and 3-5 to 8), rerun `build_tasks.py`, and seed again.

## Seeding the queue after the merge (owner)
The sources go on `queue-state` only after this branch is on `main`. Seed them `held` first: an old `queue.py` skips a
held source, but a `ready` "pages" source would break an old `queue.py` claim made without `--type`. Open them once
volunteer machines run the new `main`. `lanes.py` and the feeder pull `main` every 10 minutes. From a checkout of
`main` with this branch merged:
```
git pull --ff-only origin main
python3 scripts/tests/test_stat_tables.py                                    # expect "all stat_table tests passed"
python3 scripts/stat_tables/build_tasks.py                                   # tasks.csv unchanged unless sources changed
python3 scripts/stat_tables/seed_queue.py --out /tmp/table-seed              # dry run: inspect the files
python3 scripts/stat_tables/seed_queue.py --push --who "<owner name>" --status held
# after the hand check, and >= 15 minutes after the merge reached main:
python3 scripts/stat_tables/seed_queue.py --push --who "<owner name>" --status ready
```
This writes `tasks/sources/stat_tables.json`, `tasks/sources/index_stat_tables.tsv.gz`,
`tasks/sources/news_items_gdj.json` and `tasks/sources/index_news_items_gdj.tsv.gz` (in the sparse cone). To hold
them again, run the same command with `--status held`.

Then readers run `python3 scripts/queue.py calibrate --who "<who>" --type stat_table` once, followed by
`claim --type stat_table` / `claim --type news_items`. Build the data with
`python3 scripts/stat_tables/build.py --queue ~/.newspaper-queue`.

## Open points
- Missouri 1890 (car-load lots) and the Polk pages have not been image-checked: their first tasks will show whether
  the hint fits.
- Several sources were located by OCR searches, so expect closed tasks: crop pages about 30%, CBOT receipts, Minnesota
  continuation leaves, Missouri 1894/1896 pages without a block.
- `news_items` has no gold set. The 1-in-10 second readings (`_R`) give agreement rates once tasks come in.
- Not queued: Oklahoma surplus (scans not located), AEGT news (pages not filtered), HathiTrust-only volumes, the
  remaining 3,011 GDJ news pages (other states), Kansas crops (ICPSR 7594).
