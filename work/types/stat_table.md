# Task type `stat_table` (v1): transcribe one printed statistical table page

One task is **one page** (one archive.org leaf) of a printed report: county surplus shipments, station shipments by
railroad, Chicago receipts by railroad, county crop tables, grain-dealer directories, terminal price tables. Every
task's params say which source it is (`family`, `title`, `hint`) and where the page image is. Background, sources and
priorities: `notes/table_queue.md`.

The output is the same for every source: `page.json` (what is on the page, the tables and their columns) and
`cells.csv` (one row per printed row x column, long format). The validator checks both and adds up every column
against its printed total.

## Before the first task
`python3 scripts/queue.py calibrate --who "<who>" --type stat_table`, transcribe the three gold pages it gives you
(same rules as below), then `python3 scripts/queue.py calibrate-score --who "<who>" --type stat_table --results
<folder with one sub-folder per gold task id>`. Claims of this type open after a pass.

## Steps
1. `python3 scripts/queue.py claim --who "<who>" --type stat_table` (or `--batch 5`). Each task gives a
   `params_file`; read it (`leaf`, `archive_id`, `image_url`, `image_alt`, `ocr_url`, `family`, `hint`).
2. Get the image: `python3 scripts/stat_tables/fetch_page.py --params <params_file> --out <workdir>`. It downloads the
   page (archive.org, at most one request every 2 seconds, with the project's User-Agent; Hugging Face copy for
   crop pages) and writes overlapping crops (`crop_1.jpg` ...) for reading. Add `--rotate 90` (or 270) when the page
   is printed sideways; `--strips N` for more, narrower crops. Without Pillow it saves the full page only: read it in
   pieces with your own image tool.
3. **Read the image, not the OCR.** The OCR (`ocr_url`) may help you find the table, never for values.
4. Decide first: is the page the table the task is for (see `hint`)? If not, write `page.json` with
   `"is_table": false` and `close_reason`:
   - `not_a_table`: no statistical table on the page (text, ads, an index, blank);
   - `not_target_table`: a table, but not the kind the task is for (e.g. a revenue table where station shipments were
     expected);
   - `image_unreadable`: the scan is too damaged or cut off;
   - `duplicate`: the same table is printed on another leaf that is its own task.
   Give one line in `notes` saying what the page shows. Many pages of some sources were picked by OCR search, so
   closing a task this way is a normal, quick result.
5. If the page shown is not the expected one (archive.org's leaf numbers sometimes differ by one), look at leaf
   `n-1` and `n+1` (change `n<leaf>` in the image URL) and read the right one; put the leaf you read in `leaf_read`.
6. Transcribe every table of the target kind on the page, every row and every numeric column, in printed order:
   - `row_label`: the row's label exactly as printed (county, station, railroad, month, commodity ...). Ditto marks
     and "do." are replaced by the label they repeat, flagged `carried_label`.
   - `row_group`: the heading the row sits under (the county of a block, the railroad of a station list, the
     division), carried down; empty if none.
   - `value`: the number exactly as printed: digits only, **no commas, no $**, a decimal point where printed, a
     fraction as printed with a space (`87 1/2`, `3/4`). Never compute, round, fill in or correct a value.
   - **Blanks stay blank.** A cell printed empty, with dots or with a dash: `value` empty and flag `blank`. A zero is
     a zero only where `0` is printed.
   - A digit you cannot read: write `?` for it (`13?49`) and flag `illegible`; a digit you read but doubt: flag
     `uncertain` and give the alternative in `note`.
   - Total rows ("Total", "Total, each class", "Aggregate"): keep them, `is_total` 1. A total of one group (a
     railroad's stations, a county block) has that group's `row_group`; the grand total has `row_group` empty.
     Total-like rows that are not sums (averages, per cent) get flag `not_a_sum`.
7. **Check the columns against the printed totals** (the validator does it too: `python3
   scripts/stat_tables/validate.py <folder> --params <params_file>`). Where a column does not add up, re-read that
   column at full resolution (crop it narrow). If the rows are as printed and still do not add up, keep the printed
   values, flag the total cell `total_mismatch` and write the difference in its `note`.
8. `python3 scripts/queue.py done --who "<who>" --id <task id> --results <folder> --items <rows> --tokens <n>
   --notes "..."`. `done` runs the validator and refuses results that need fixing (`FIX NEEDED`): fix and run it
   again.

Read in crops: a page of 80 counties x 9 columns is about 700 values; read 3-6 crops so every digit is legible, and
keep the row labels in each crop (or overlap the crops) so rows do not shift.

## Output
`page.json`:
```json
{"task_id": "ST_annualreportbur00inspgoog_n0025", "leaf_read": 25, "extra_leaves": [], "printed_page": "17",
 "rotation": 0, "is_table": true, "close_reason": "",
 "tables": [{"table_id": "t1", "title": "Surplus products shipped in 1903", "period": "1903",
             "row_dim": "commodity", "group_dim": "county",
             "columns": [{"col_id": "c1", "heading": "quantity", "unit": "", "kind": "num"}]}],
 "notes": ""}
```
- `rotation`: 0, 90, 180 or 270 (how far you turned the image to read it).
- `row_dim`: county, station, railroad, town, state, market, month, week, day, year, commodity, dealer, township or
  other.
- `columns`: one per printed value column, `heading` exactly as printed (with the spanning head, e.g. "Wheat -
  Bushels produced, 1890"), `unit` (head, bu, bbl, lb, tons, cars, acres, dollars ...), `kind` `num` or `text`
  (text only for directories: dealer names).
- `extra_leaves`: leaves besides `leaf_read` you transcribed (only when the hint says a table continues onto the next
  leaf and that leaf is not a task of its own).

`cells.csv` (UTF-8, header exactly):
```
task_id,table_id,row,row_group,row_label,col_id,column,unit,value,is_total,flags,note
ST_annualreportbur00inspgoog_n0025,t1,1,ADAIR,Cattle,c1,quantity,head,4583,0,,
ST_annualreportbur00inspgoog_n0025,t1,2,ADAIR,Hogs,c1,quantity,head,13249,0,uncertain,"first digit 1 or 8"
```
- `row`: 1, 2, ... in printed order within the table (one number per printed row; all its columns share it).
- `flags`: `;`-separated, from: blank, illegible, uncertain, printed_error, total_mismatch, not_a_sum, carried_label,
  continued, starred, line_house, farmers_coop, junction.

## Source notes (`family` in the params; the `hint` repeats the key points)
- `surplus_mo_block` (Missouri BLS 1894-1903): county blocks "Surplus products shipped ...": a two-column list
  (left column, then right column) of commodity, unit and quantity, then the county's total value. `row_group` =
  county as printed, `row_label` = commodity ("Cattle"), unit from the label ("head"), one column `c1` "quantity";
  the total value line is a row with unit dollars and `is_total` 0. County descriptions (text) are ignored. A block
  cut by the page break: transcribe the part on this leaf and flag its rows `continued`. Commodity names vary between
  counties: copy them as printed. In some volumes (1897) the county heading and description come before
  the table, so a block at the top of a leaf belongs to the county named on the previous leaf: open leaf n-1 for
  the name; `row_group` is never blank.
- `surplus_mo_1915` (1915-16): three columns per page grouped by class ("Live Stock", "Farm Crops" ...): same rows;
  the class goes in `note` of its first row.
- `surplus_mo_1890` (car-load lots 1890): layout not yet checked; county or railroad rows, commodity columns.
- `surplus_ne_matrix` (Nebraska 1903, 1913): county rows x commodity columns; totals row per page.
- `surplus_ne_block` (Nebraska 1898, 1899): county blocks as in Missouri, with estimated value.
- `stations_by_railroad` (Minnesota 1877-1884, Colorado 1885, LS&MS, Michigan Central, Montana, South Dakota, Iowa
  1869): station rows x commodity (or tons, revenue) columns; `row_group` = railroad or division from the page head;
  eastward and westward in the column heading. Only the commodities / freight forwarded table: other tables on the
  same page (business and revenue, employees) are skipped. "Continued" tables: the railroad from the table's first
  page.
- `cbot_receipts` (Chicago Board of Trade annual reports): receipts at Chicago by railroad (and lake, canal) by
  commodity and unit; rows = railroads or routes (or months, with railroads as columns); keep the totals.
- `crop_county` (state crop reports, Iowa Year Book, Ohio Secretary of State ...): one row per county (or township
  under a county) and crop columns (acres, bushels, yield, value) with the year in the heading. About 30% of these
  pages are not county crop tables: close them `not_a_table` or `not_target_table`.
- `dealer_directory` (Iowa grain dealers 1903): one row per dealer name; `row_group` = railroad from the page head,
  `row_label` = station (carried down: `carried_label`), column `c1` "Names" of kind text, value = the name exactly
  as printed (with `*` and parentheses). Flags: `starred` (asterisk), `line_house` (in parentheses), `farmers_coop`,
  `junction` (junction road in note).
- `polk_directory` (Polk's Flour Mill and Grain Directory 1900, grain dealer pages): one row per firm;
  `row_group` = state, `row_label` = town, columns of kind text: firm, business as printed (elevator, grain, mill).
  Skip the advertisements.
- `terminal_prices` (St. Louis Merchants' Exchange, Minneapolis Chamber of Commerce): rows = dates, weeks or months as
  printed; columns = grade and low/high; prices as printed (`87 1/2`).

## Rules
Don't change this file, the validator or the params. Transcribe exactly what is printed and never infer. Use no
paid APIs. The page images are public-domain government and trade documents.
