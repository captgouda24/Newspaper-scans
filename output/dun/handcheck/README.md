# Hand-check: Dun Reference Book, January 1910 (Vol. 167, part 1), Iowa, printed page 16

**Source:** LoC image `jan1910v167p1:0300`. It is the left page of the spread:
- Overview: https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:jan1910v167p1:0300/full/pct:12.5/0/default.jpg
- Viewer: https://www.loc.gov/resource/stbdandb.jan1910v167p1/?sp=300
- Public domain per LoC.

**Page contents:**
- 17 small towns, Cumberland through Darbyville, plus 11 lines continued from p.15.
- Davenport (Scott Co.), A through L.

## Files

- **`jan1910_iowa_p16_rows.csv`:** 695 firm rows in the agreed schema.
  - Columns: edition_date, state, town, town_population_if_given, firm_name, line_of_trade, capital_rating_code, credit_rating_code, decoded worth band (`worth_low_usd`, `worth_high_usd`), decoded `credit_grade`, page, column, line.
  - Extra columns: county, banking note, margin trade symbol, (d) flag, notes.
  - Built by `scripts/dun/03_build_handcheck.py`.
- **`raw/passA_*.txt`:** the transcription as written, in pipe format, one file per crop.
- **`crops/A_*.jpg`:** the 50% crops transcribed in pass A.
  - `A_top_c1..c5`: the small-town block.
  - `A_dav_c{1..5}{a,b}`: Davenport, upper and lower halves.
  - `spread_0300_overview_12pct.jpg`: the whole spread.
- **`key_to_ratings_jan1910_canada_ed.jpg`:** the key used for decoding, from the Canadian edition of January 1910 on Internet Archive (https://archive.org/details/mercantileagency1910dunr). The LoC microfilm of the US edition does not include the key page. Transcribed in `data/dun/key_ratings_1910.csv`.

## How it was checked

- **Pass A:** transcribed all 695 rows from 50% crops, the resolution bulk workers will use.
- **Pass B:** re-read 304 rows from full-resolution crops: the small-town block (203 rows) and Davenport column 1 (101 rows). The full-resolution regions are listed in `scripts/dun/05_tesseract_eval.py` (top block y 990–2760; columns x 370–1170, 1152–1950, 1950–2744, 2740–3552, 3540–4400; Davenport column 1 x 370–1170, y 3050–7370). There was one disagreement, Branch → Brauch John C., now corrected.
- **Key check:** all 695 rows satisfy the 1910 key: every credit code is one the key allows for its capital code.
- **Not independent.** Passes A and B were made by the same reader (Claude) at two resolutions. **The owner should spot-check rows against the crops.** Suggested order: the 391 Davenport rows that had no pass B, and the rows in the Ratings column with ½ marks.
