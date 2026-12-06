# Dun town-heading index: test (2026-12-06)

Towns now come from the page, not from the workers. `scripts/dun_geo/town_index.py` finds every town heading
(`CUMBERLAND, Cass Co.--5 D` / `Population 637`) and every big-city heading (`DAVENPORT, IOWA.`) on each scan,
places it by page side, band, column and height, and checks that headings run in alphabetical order.
`scripts/dun_geo/assign_towns.py` then places each transcribed firm on the page (by finding its name in the OCR
of its column) and gives it the last heading above it in reading order. No model, no cost.

Sources: the Library of Congress OCR (ALTO, word positions) and our own tesseract on each column strip. Each
misses headings the other reads: on Jan 1910 image 300 the LoC OCR lost CURLEW, and on Jan 1909 it runs lines
across the whole spread.

## Results

| test | firms | workers' town right | index town right |
|---|---|---|---|
| Jan 1910, image 300 L, columns 1-2 (answer key), blind reading | 271 | 173 (64%) | **271 (100%)** |
| same page, check-mode reading | 273 | 175 | **273 (100%)** |
| Jan 1909, images 293 R + 294 L (not used to build the method; no answer key) | 1,437 | - | agrees with workers except 24 rows; all 24 checked by hand: index right |

The workers' errors are the kind the index removes: a block of 101 Davenport firms put under CUMMING (the
city heading was missed), and crops that start mid-town given the wrong carried-over town (on 1909 image 294
the tops of columns 3-5 were labelled CYLINDER; they are the ends of Dallas Center, Dana and Danbury).

Where the OCR could not read a heading's name (town "?"), the worker's town is used if it sorts between the
neighbouring headings (164 of 1,437 rows on 1909). Where the OCR spelling differs slightly from the worker's
(e.g. DAVEHNPORT), the worker's spelling is kept.

## Cost
About 40 seconds of CPU per scan image here (10 column strips of tesseract, 4 at a time), plus the LoC OCR
download. A 642-image volume is about 7 hours on 4 cores; per Dun task (2 images plus the one before, for the
town carried in) about 2 minutes.

## Files
`data/dun_geo/town_index/` (the two indexes), `jan1910_p300_armA_rows_with_towns.csv`,
`jan1909_img293R-294L_rows_with_towns.csv` (rows with `town_index`, `town_source`, `town_disagree`),
`score_towns.py` (scores town against the answer key).
