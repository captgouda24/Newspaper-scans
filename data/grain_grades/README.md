# Terminal-market grain inspection by grade

Aggregate counts of grain inspected on arrival at terminal markets, by grade, year by year. The figures were
transcribed by hand from the page images of the printed reports (the OCR text layer scrambles the table columns).

**Coverage so far: Chicago, 1878–1922 (45 years).** No by-grade tables were found for Chicago 1871–1877, and
Minneapolis/Duluth have not been started (see *Gaps* below).

## Files

| File | What it is |
|---|---|
| `terminal_raw/chicago_YYYY.txt` | One transcription per year: header (report, archive.org id, leaf, printed page), then one block per table with the printed totals, monthly totals, per-grain totals and notes, and one `label \| value [\| overrides]` line per grade row. This is the master copy; fix errors here. |
| `terminal_grades.csv` | Long-format data (3,802 rows) built from the raw files by `scripts/grain_grades/build_terminal_grades.py`. |
| `terminal_grades_checks.csv` | One row per table, comparing the sum of the rows with the printed grand total, the printed monthly totals and the printed per-grain totals. |
| `terminal_grade_shares.csv` | Cars and share graded No. 2 or better, by market, grain and year (rail tables), built by `scripts/grain_grades/plot_terminal_grade_shares.py`. |
| `terminal_grade_sources.csv` | Candidate source volumes (archive.org ids). |
| `../../output/caps_downgrading/fig_terminal_grade_shares.png` | Figure: share No. 2 or better, by grain, with the law dates marked. |

To rebuild, run `python3 scripts/grain_grades/build_terminal_grades.py`, then
`python3 scripts/grain_grades/plot_terminal_grade_shares.py`.

## Columns of `terminal_grades.csv`

| Column | Meaning |
|---|---|
| `market` | Market (currently always Chicago). |
| `year` | Year of the data. |
| `year_type` | `calendar`: the CBOT tables cover January–December. |
| `table` | Which table the row comes from (see below). |
| `period` | `year`, or the months covered when a year's table is split. |
| `unit` | `cars` or `bushels`. |
| `grain` | wheat, corn, oats, rye, barley; also `kafir` and `milo` (counted in footnotes, 1909+). |
| `wheat_class` | For wheat only, the class (e.g. `spring`, `red winter`, `hard winter`, `northern spring`, `velvet chaff`, `durum`, `mixed red winter`, `white western`). |
| `grain_class` | The class for any grain (e.g. corn `yellow`/`white`/`mixed`, oats `white`/`mixed`, barley `bay brewing`/`chevalier`). |
| `grade` | The grade: `1`–`6`, `standard`, `purified`, `clipped (no number)`, `rejected`, `no grade`, `feed`, `low grades`, a named grade, etc. |
| `grade_rank` | Numeric rank used for shares (see coding below). |
| `label_printed` | The row label as printed. Abbreviations are expanded only in the parsed columns. |
| `value` | The figure as printed. |
| `report`, `printed_page`, `archive_id`, `leaf`, `url` | Exact source. `leaf` is the 0-based index in archive.org's page list. The URL serves that page image. |
| `note` | Table-level notes, including totals-check remarks. |

## Tables

| Table | Contents |
|---|---|
| `rail_in_cars` | The main table, "Number of cars inspected in [on arrival], by months" (rail receipts). |
| `rail_in_cars_dec` | 1884 only: December 1884 is printed separately (new rules from Dec 1, 1884). The main 1884 table covers January–November. |
| `rail_in_cars_wheat_state` / `rail_in_cars_wheat_federal` | 1917 only: wheat graded under the Illinois rules (January–July) and under the federal grades (winter wheat from July 1, spring wheat from Aug 1). In 1917, `rail_in_cars` holds corn, oats, rye and barley only. |
| `rail_in_cars_note` | Footnote counts of kafir and milo cars (1909–1917). |
| `canal_bu`, `lake_canal_bu`, `lake_bu`, `lake_vessels_bu`, `canal_lake_bu` | Grain received by lake and/or canal and inspected, in bushels. The table names follow the printed titles. These are absent or ungraded after 1917. |

For a full year of rail arrivals, sum every `rail_in_cars*` table except `_note`.

## Grade coding (`grade_rank`)

- **0**: "Extra" (e.g. Extra No. 1 / Extra clean). "Extra No. N" is coded as N.
- **1–6**: numbered grades. "Standard" oats = 2. "Purified", "clipped" with no number, and named grades with
  no number (Turkish red, Scotch barley, ...) = 3. "High mixed" corn = 2. "White"/"yellow" corn with no number
  (pre-1880s) = 1. "New high mixed", "new mixed" and "mixed" with no number = 3.
- **7**: "Low Grades" (1918–1922 condensed tables). This lumps federal No. 5 / No. 6 (where no column is
  given) and sample grade.
- **8**: Rejected.
- **9**: No grade, sample grade (S.G., N.G., "not graded"), unmerchantable, condemned, feed, and unspecified
  (kafir/milo).

"No. 2 or better" in the figure means `grade_rank <= 2`. No. 2 was the contract grade for most grains. For
barley, No. 3 was the usual delivery grade, so barley's share is low throughout.

## Breaks in grade definitions (read before comparing years)

- **1871 Illinois warehouse act / state inspection.** The CBOT reports for 1871–1877 print only the inspection
  *rules*, not counts by grade. The Illinois Railroad and Warehouse Commission reports for 1876–1878 give
  in-inspection by grain only. So the series starts in 1878.
- **1878–1884 grade names.** These years include High Mixed, New Mixed, Rejected, Unmerchantable and Extra No. 3
  barley.
- **Barley renumbered Aug 5, 1880.** Classes before and after the change are flagged in 1880.
- **New rules from Dec 1, 1884.** Corn colours are numbered (yellow/white/mixed Nos. 1–4), and No. 4 grades
  appear (December 1884 is a separate table).
- **Wheat classes.** Over the years the wheat classes include spring, Northern (Minnesota/Dakota hard), red,
  long red and amber winter, hard winter, Turkish red, white, and mixed. **Velvet Chaff, Durum and Pacific
  coast/western** classes appear in the 1900s. Western and mixed-western sections start in 1915.
- **"Standard" oats** run from about 1902 to June 1919 (coded 2).
- **Sample grade (S.G.)** replaces "No Grade" from 1910.
- **Six-grade corn from July 1914** (Nos. 5 and 6 appear). Chicago adopted the federal corn grades on
  Dec 1, 1916, without visible change to the table's grade names.
- **Federal wheat grades in 1917** (U.S. Grain Standards Act, Aug 11, 1916). Winter wheat was graded under them
  from July 1, 1917 and spring wheat from Aug 1, 1917. They bring five numbered grades plus sample, and new
  classes: dark hard winter, yellow hard, dark northern spring, red spring, amber durum, hard/soft white, white
  club, mixed wheat, mixed grain. The 1917 report prints the two regimes separately.
- **1918 onward: condensed layout.** Months are printed in rows; each grain gets only Nos. 1–4 (corn 1–6) plus
  "Low Grades"; wheat is split into Winter / Spring (Northern Spring from 1920) / Mixed. Feed and rejected barley
  disappear after 1919. Federal oats grades take effect in 1919 ("Standard" ends in June).
- **Comparative rows (not transcribed).** The 1918–1922 tables reprint "Total, 1916/1917/..." rows. Some of
  these differ from the original reports (e.g. corn 1917: 45,197 there vs 44,961 in the 1917 report), apparently
  because they were reclassified. The original-year figures are used here.

## Totals checks

Every table is checked against its printed grand total, printed monthly totals and printed per-grain totals
(`terminal_grades_checks.csv`). Misreads were fixed by re-reading the figure at full resolution and by summing
that row's twelve monthly entries. 87 of 98 tables match exactly. The remaining mismatches are printed
inconsistencies or unresolved:

- 1878: printed monthly totals sum 10,000 short of the grand total (the rows agree with the grand total).
- 1893: the canal printed total is off by 50,000.
- 1894: the rows are 1 car short.
- 1897: printed monthly totals short by 180.
- 1903: printed grand total 190,716. Both the rows and the monthly totals give 190,816 (misprint).
- 1907: rows +10 (unresolved).
- 1908: rows −43. 34 of these come from No. 3 white winter, printed 3 while its months sum to 37 (kept as
  printed). The grand total is cut off in the scan.
- 1910: rows +3 (unresolved).
- 1911: printed monthly totals −5.
- 1914: wheat −1 and oats −3. The white-oats rows were verified against their monthly entries; the residual is
  unresolved.
- 1918: corn −2 and oats +1. These are printed column totals that disagree with their own monthly entries; the
  monthly grid matches the printed grand total.
- 1919: mixed wheat No. 1 is printed 741, but its months, the section total and the grand total all imply 641.
  641 is recorded (noted in the raw file).

## Gaps

- **Chicago 1871–1877**: no by-grade counts were found. Checked: the CBOT volumes for those years
  (5222970_14 to _20; they contain rules and narrative only) and the IL RWC reports for 1872 and 1876–78. Not
  checked: the Google-scan duplicates of the CBOT reports.
- **Lake/canal bushels**: transcribed where printed with grades. In 1915–1917 only a few wheat lines appear;
  1918+ is not graded.
- **Minneapolis / Duluth**: not transcribed. `terminal_grade_sources.csv` notes that no Minnesota RWC report
  was found on archive.org. HathiTrust is the next place to look.
