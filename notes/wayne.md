# City of Wayne (NE) newspaper archive: OCR, issues, local market column, crops (2026-12-13)

Branch `claude/wayne-archive`. This repeats for Wayne, Nebraska what `notes/ord_quiz.md` (branch `claude/ord-quiz`)
did for the Ord Quiz, reusing its code. The collection itself (3,352 whole-issue PDFs, 32,810 pages, 1876-1922, eight
titles) is described in `data/MANIFEST.md` and `data/sources/wayne_files.csv`.

**Storage rule.** The archive's terms say "All material remains the property of the Wayne Herald. These files are
available for personal research". Page images, crops and OCR therefore live only in the **private** HF dataset
`captgouda24/newspaper-scans-data` (under `wayne/`). Git holds only code and derived tables (dates, boxes, quotes).
Nothing goes to the public `newspaper-ads-data`.

## 1. OCR of every page (`scripts/portal/wayne_ocr.py`, `.github/workflows/wayne_ocr.yml`)

- All 32,810 pages of the 3,352 PDFs were OCRed with tesseract 5.3.4 (eng, `--psm 3`). It ran on GitHub Actions
  (run 49096478923, 2026-12-13 10:07-17:55 UTC): a matrix of 40 shards, 4 pages in parallel per runner, with the
  existing `HF_TOKEN` secret. The workflow runs **on push to `claude/wayne-archive` when `.github/wayne_ocr_trigger`
  changes**. A re-run skips files whose output is already on HF.
- The scans are 1-bit JBIG2. Most are at 300 ppi, but **3,223 pages are at 150 ppi**: 2,619 of the Wayne Republican's
  3,451 pages, 347 of the Herald Tribune's, 189 Herald pages, 60 Logan Valley Herald pages and all 8 Wayne Journal
  pages. Each page is rendered in grey at its native pixel size times `round(400/ppi)`, so 150-ppi pages are read
  upscaled 3x. In tests on a 1899 Republican page this read about 4x more common words than native 1-bit. Many
  150-ppi pages remain nearly illegible, to the eye as well.
- **Output:** one tarball per PDF, `wayne/ocr/<title>/<year>/<stem>.tar.gz`, in the **private** dataset. There are
  3,352 tarballs, 2.80 GB in all. Each holds `pNNNN.hocr` (word boxes in rendered pixels, with confidence), `pNNNN.txt`
  and `meta.json` (per page: ppi, native size, scale and rendered size).
- **HF commit limit:** HF allows 128 commits per hour per repository, and that limit is shared with other jobs. Each
  shard therefore batches its uploads into one commit per 40 files or 40 minutes, about 90 commits in all, and waits
  out any 429 response.
- **Result:** 32,568 of 32,810 pages have 20 or more words, 103 million words in all. Median line confidence by title:

  | Title | Confidence |
  |---|---|
  | Nebraska Democrat | 80 |
  | Wayne Democrat | 75 |
  | Wayne Herald | 72 |
  | Review | 69 |
  | Logan Valley Herald | 67 |
  | Wayne Republican | 42 |
  | Herald Tribune | 37 |
  | Journal | 29 |

  Text layers before this OCR (`pdftotext`) were thin and noisy, especially in the Herald.
- **Local cache** (not stored): `scripts/portal/wayne_build.py cache` turns the hOCR into one line file, 0.33 GB gz.
  `issues` and `locate` read that file one PDF at a time.

## 2. Issues (`wayne_build.py issues` -> `data/portal/wayne/issues.csv`)

- **Columns:**
  - `title`, `issue_date`, `file` (`<title>/<year>/<stem>`), `first_page`, `last_page`, `pages`;
  - `date_source`: `file name`, `read` or `calendar`;
  - `date_confidence`;
  - `read_date`: the date read from the masthead, dateline or running heads in the top 14% of the pages, snapped to
    the paper's publication weekday;
  - `ocr_pages`, `hf_path`, `evidence`.
- **Normal case: one PDF = one issue,** dated from the file name. Confidence levels:
  - `high`: the read date agrees with the file name.
  - `medium`: no date was read, and the file name falls on the title's usual weekday. The usual weekday is the
    modal weekday of the file names per title and year.
  - `low`: no date was read, and the file name falls on another weekday.
- **"FILE NAME ... DIFFERS FROM READ DATE":** 25 issues carry this note in `evidence`, mostly one week apart. Examples:
  Herald 1919-05-08 has running heads "MAY 1, 1919"; Herald 1920-02-25, 1922-02-15 and 1922-02-22 are named for a
  Wednesday but read the Thursday. These are flags for review, not corrections.
- **Bundles: 12 monthly files of the Wayne Republican 1903** (`1903-MM.pdf`, 31-41 pages, 3-5 issues each). They are
  split at front pages (masthead, dateline "WAYNE, NEBRASKA, WEDNESDAY", VOL./NO.) or evenly at 8 pages. Each
  segment is dated by the dates read on its pages, with gaps filled from the month's Wednesdays. The pages are partly
  out of order, and issues spill across months: 1903-01 p17-24 is Feb 11, also in 1903-02. So 14 of these issues
  have `low` confidence and 2 have none.
- **Odd files:**
  - `nebraska_democrat/1908/1-1909.pdf` holds the four January 1909 issues again (SAME DATE ALSO as the single files).
  - `nebraska_democrat/1915/11-1934.pdf` is the issue of 1914-10-01 (a duplicate).
  - `wayne_herald/1922/PDFsam_merge.pdf` is the issue of **1923-04-12**, which is outside 1876-1922.
  - `wayne_herald/1914/1914-07-SouvenirEdition.pdf` is one 64-page issue with no date read.
  - `nebraska_democrat/1910/1905-05-12.pdf` is a 1910 issue misnamed by the archive (see the collector's notes).
  - `wayne_herald/1890/1890-12-4.pdf` is the issue of 1890-12-04.
- **`SAME DATE ALSO`** in `evidence` marks 20 issues whose date also belongs to another file (duplicates).
- **Totals:** 3,395 issues; 821 high, 2,474 medium, 86 low, 3 none. Most `medium` dates come from file names that are
  correct but could not be confirmed because the top of the page OCRs badly.
- **One date error found by eye:** `wayne_herald/1904/1904-02-21` (a Sunday) is the issue of **Thursday 1904-04-21**.
  The page carries a notice dated "the 14th day of April, 1904", and the archive has no April 1904 Herald. This is
  recorded in the pilot's `issue_date_final`. Other wrong-month names may exist.

## 3. The local market column (`wayne_build.py locate` -> `data/portal/wayne/market_locs.csv`)

**Formats, by title and period:**
- **Logan Valley Herald 1884:** "The Wayne Markets. The ruling prices of Wayne markets this morning are as follows:".
- **Wayne Herald:**
  - 1889-1899: "Local market;—corn 43, wheat 76, flax ..." in the local news (1891). In 1895-99 an unheaded list at the
    top of the front-page column "Wayne County / Events of the Week ..." ("Wheat is 37 cents. Oats 12 ...").
  - 1894: "THE MARKETS. These quotations are the prices paid by our merchants to producers".
  - 1898-99: "The Markets for Today".
  - 1903-06: "MARKET REPORT. Prices in Wayne today, Thursday."
  - 1907: "WAYNE MARKET REPORTS / Corrected every Thursday".
  - 1910-11: "TODAY'S LOCAL MARKET".
  - 1912-19: "WAYNE MARKETS." and "LOCAL MARKETS."
  - 1919-22: "Markets, <date>" (sometimes "Wayne Markets, <date>"). This one often shows the previous week's list too.
- **Nebraska Democrat:**
  - 1899-1908: "Markets today—Wheat 59¾, oats 39, corn 48 ..." as one sentence in the local news.
  - 1912-22: "WAYNE MARKET REPORT / Following are the market prices quoted us up to the time of going to press
    Thursday", on the editorial page under the subscription rates.
- **Wayne Republican 1902:** "THE MARKETS. Following are the markets quotations at Wayne today:".
- **Wayne Democrat 1897:** an unheaded list like the Herald's.

**Accepted candidates** (one per issue, highest score; `rule` column):
- `heading`: a Wayne / local / dated "Markets" heading at the start of its line, with at least one commodity under it
  or in the same sentence.
- `heading, rows not read`: the heading alone on its line, in one of the usual forms, where the OCR lost the
  dot-leader price lines. This is common in the Democrat.
- `cluster`: 5 or more commodity-price lines in one column with no heading read.
- `weak heading + commodities`: "MARKET REPORT" or "THE MARKETS" with 3 or more commodities.
- `usual place`: Democrat 1912-22 only, on a page other than the front. The column under the subscription rates in
  the masthead box, accepted only if some OCR text there mentions a commodity, "following" or "quoted", and the text
  is not a legal notice. It catches lists whose heading the OCR missed.

**Excluded:**
- Omaha, South Omaha, Sioux City, Chicago and other wire reports ("THE MARKETS." over "Sioux City Live Stock").
- Neighbouring towns: "Wakefield Markets" and 20 nearby town names.
- Grocery and feed-store ads (sugar, coffee, cwt, tankage, "cash for poultry").
- Tables: crop statistics, "per cent", the 1896-vs-1900 "prices under Republican rule" table.
- Sentences ("... put on the Wayne Market"; "the local market: Scarcity of ...").
- The meat market's advertisements under its name "Wayne Market" (Democrat 1913-14).
- **Reprint columns.** "Twenty years ago" and "From the Wayne Herald, November 24, 1892: Local market: Corn, 25 cents
  ..." appear in the Herald from 1911. They are found by the retro heading up to 35% of a page above, and the Herald's
  1911-15 inline "Local market:" prose is dropped. A dated heading two or more years older than the issue is also
  dropped.

**Located columns: 546 of 3,395 issues.** By rule: 367 `heading`, 112 `heading, rows not read`, 34 `cluster`, 27
`usual place`, 6 `weak heading + commodities`. By title and year (located / issues):

| Year | Herald | Democrat | Republican | Wayne Democrat | Logan Valley Herald | Herald Tribune | Review | Journal |
|---|---|---|---|---|---|---|---|---|
| 1876 |  |  |  |  |  |  | 0/2 |  |
| 1884 |  |  |  |  | 2/32 | 0/15 |  |  |
| 1885 |  |  |  |  |  | 0/45 |  |  |
| 1888 | 0/47 |  |  |  |  |  |  |  |
| 1889 | 2/50 |  |  |  |  |  |  |  |
| 1890 | 0/41 |  |  |  |  |  |  |  |
| 1891 | 14/46 |  |  |  |  |  |  |  |
| 1892 | 0/1 |  |  | 0/1 |  |  |  | 0/1 |
| 1893 | 0/23 |  |  | 0/1 |  |  |  |  |
| 1894 | 4/34 |  |  |  |  |  |  |  |
| 1895 | 3/16 |  | 0/19 | 0/4 |  |  |  |  |
| 1896 | 11/49 |  | 0/53 | 3/23 |  |  |  |  |
| 1897 | 3/52 |  | 0/51 | 2/13 |  |  |  |  |
| 1898 | 9/52 | 0/6 | 0/52 |  |  |  |  |  |
| 1899 | 11/52 | 2/39 | 0/50 |  |  |  |  |  |
| 1900 | 1/52 | 1/41 | 0/47 |  |  |  |  |  |
| 1901 | 4/52 | 0/52 | 0/51 |  |  |  |  |  |
| 1902 | 0/48 | 10/46 | 4/53 |  |  |  |  |  |
| 1903 | 10/51 | 3/45 | 0/52 |  |  |  |  |  |
| 1904 | 5/52 | 4/52 |  |  |  |  |  |  |
| 1905 | 2/52 | 0/53 |  |  |  |  |  |  |
| 1906 | 6/52 | 0/52 |  |  |  |  |  |  |
| 1907 | 10/50 | 10/52 |  |  |  |  |  |  |
| 1908 | 1/54 | 13/53 |  |  |  |  |  |  |
| 1909 | 0/52 | 2/56 |  |  |  |  |  |  |
| 1910 | 6/52 | 0/50 |  |  |  |  |  |  |
| 1911 | 7/52 | 0/4 |  |  |  |  |  |  |
| 1912 | 12/52 | 24/52 |  |  |  |  |  |  |
| 1913 | 2/52 | 4/55 |  |  |  |  |  |  |
| 1914 | 14/52 | 7/51 |  |  |  |  |  |  |
| 1915 | 10/49 | 10/52 |  |  |  |  |  |  |
| 1916 | 4/53 | 22/51 |  |  |  |  |  |  |
| 1917 | 11/53 | 14/52 |  |  |  |  |  |  |
| 1918 | 17/52 | 23/52 |  |  |  |  |  |  |
| 1919 | 15/52 | 12/52 |  |  |  |  |  |  |
| 1920 | 47/53 | 20/53 |  |  |  |  |  |  |
| 1921 | 33/52 | 13/52 |  |  |  |  |  |  |
| 1922 | 37/52 | 29/52 |  |  |  |  |  |  |
| 1923 | 1/1 |  |  |  |  |  |  |  |
| all | 312/1655 | 223/1175 | 4/428 | 5/42 | 2/32 | 0/60 | 0/2 | 0/1 |

**Spot checks** (crops looked at by eye with the Read tool):
- **During development, about 45 crops.** They found the false-positive types excluded above (stats and political
  tables, feed ad, Wakefield list, St. Louis/Cincinnati wire column, a sentence, an ad heading, retro columns) and
  missed formats (Republican "THE MARKETS ... at Wayne", Herald "MARKET REPORT. Prices in Wayne today", "Markets,
  <date>", "Markets today").
- **After the rules were fixed, 3 random samples:**

  | Sample | Correct |
  |---|---|
  | All rules | 19 of 20 |
  | Rows not read, clusters and weak headings | 14 of 14 |
  | `usual place` | 14 of 15 |

  - In the first sample, the one miss was the meat market ad (now excluded).
  - In the `usual place` sample, a front-page hit (now excluded) and two legal notices were dropped by the final rule.
    Of the boxes kept after the final rule, every one seen holds the WAYNE MARKET REPORT.
- **The located count is a lower bound,** limited by the OCR:
  - The Democrat's "WAYNE MARKET REPORT" ran almost every week from 1912. Its bold heading and dotted price lines are
    often not read; one example is 1914-07-16, where the column is plainly there on the page image.
  - The Herald 1920-22 is found in 64-89% of issues.
  - 150-ppi scans (Republican, Herald Tribune) are rarely readable.
  - Before 1912, many issues may have no local list.

## 4. Crops (`wayne_build.py crops` -> private `wayne/market_crops/`, manifest `data/portal/wayne/market_crops.csv`)

- One grey PNG per located column, rendered from the PDF at 300 dpi (page points).
- **The box is extended to the column's end with the hOCR** (`ext_bbox`). Following list-like lines extend it: a
  commodity, a figure, dot leaders or low OCR confidence. It stops where the next other text in the column starts,
  because the OCR often drops dotted price lines altogether. The stretch can be up to 15% of the page, or 10% when
  nothing follows.
- Margins are then added: 0.03 left and right, 0.02 above (0.05 without a heading), 0.05 below.
- `usual place` boxes are a fixed 21% x 17% of the page under the subscription rates.
- Names: `wayne/market_crops/<title>/<issue_date>_p<page>.png`. A date that occurs twice in a title, or an undated
  issue, gets `<date or undated>_<stem>_p<page>.png`.
- The manifest gives title, date, file, page, located, extended and cropped boxes, pixel size, bytes, sha256, crop
  path, heading read, rule and date confidence.
- All crops go up in one HF commit. A re-run renders only missing crops and deletes stale ones.

- **Result: 546 crops, 57.8 MB.** A few lists still run to the bottom edge of the page itself (Herald 1894 "THE
  MARKETS" ends at "Cattle"); workers mark those `cut off`.
- **Remaining to transcribe: 536 crops** (546 minus the pilot's 10).

## 5. Transcription: pilot and instruction for workers

- **Pilot:** `data/portal/wayne/quotes_pilot.csv`, 10 crops and 89 rows, transcribed by eye. The crops are Logan
  Valley Herald 1884-03-21; Herald 1896-08-20, 1904-02-21 (= 1904-04-21), 1910-11-03, 1918-07-18 and 1920-06-17 (two
  dated lists); Democrat 1899-11-24, 1907-04-25, 1912-02-01 and 1918-10-17.
- The columns are those of `data/portal/ord_quiz/quotes.csv` (on `claude/ord-quiz`): the market_local row fields plus
  `issue_date_final`, `date_fix_note`, `flag_same_as_prev`, `same_as_prev_crop`, `duplicate_scan_of`.
- `file` is the `<title>/<year>/<stem>` key.

**Per-crop instruction for workers:**

1. Take one row of `data/portal/wayne/market_crops.csv`. Download its `crop_path` from the **private** dataset
   `captgouda24/newspaper-scans-data` (repo_type dataset; needs a token with read access). Never copy it anywhere
   public: the archive's terms allow personal research only.
2. Find the **Wayne** local price list in the crop. Its forms are listed in section 3: "WAYNE MARKET REPORT",
   "WAYNE MARKETS", "LOCAL MARKETS", "Markets, <date>", "Markets today—Wheat ...", "MARKET REPORT. Prices in Wayne
   today", "The Markets for Today", or an unheaded list at the top of the local column.
   - If the crop holds no such list, write one row with an empty commodity and the note `no Wayne market list in
     crop`, and stop. This can be a false location, a neighbouring town's list (Wakefield, Winside, Carroll ...), an
     Omaha/Sioux City/Chicago wire report, or a store ad.
   - If the list is a reprint from an old issue ("Twenty years ago", "From the Wayne Herald, <1890s date>"), write one
     row with the note `reprint of <date>` and stop.
   - If the list runs past the crop's edge, transcribe what is visible and add the note `cut off`.
3. Write one CSV row per printed price, in printed order.
   - Two side-by-side columns (Herald 1903-06): read the left column first.
   - A list in one sentence ("Markets today—Wheat 64, corn 31, ..."): one row per commodity.
   - **Two dated lists in one crop** (Herald 1919-22 often reprints the previous week's): `report` = 1 for the first,
     2 for the second, each with its own `heading` and `date_text`.

   Fill the fields as follows:
   - `report` = 1 unless there are two lists.
   - `heading`: as printed (empty if none).
   - `market_place` = `Wayne`.
   - `date_text`: time words or the printed date ("today", "this morning", "up to the time of going to press,
     Thursday", "June 14, 1920").
   - `row` = 1, 2, ... within each report.
   - `section`: empty unless a sub-heading is printed (e.g. "FARM PRODUCTS", "HAY AND GRAIN", "LIVE STOCK" in 1894).
   - `commodity_text`: as printed ("Spring wheat", "Butter Fat", "Corn, Yellow" -> `Corn`).
   - `grade_text`: the qualifier ("Yellow", "White", "new", "No. 2", "at Wayne mill", "shelled", "in the ear").
   - `price_text`: **exactly as printed**, with "$", "c", "cents", fractions ("29½"), ranges ("$5.00 @ $8.00", "4.25
     to 4.75") and ditto marks.
   - `per_text`: only if a unit is printed.
   - `side`: `buying` where the paper says these are prices paid by merchants or elevators to producers (1894 Herald);
     otherwise `unspecified`.
   - `legible`: 1, or 0 if you had to guess. Put "?" for an unreadable digit, or the guessed digit in [brackets].
   - `note`: anything odd.
   - A commodity printed with no price is left out, and the note says so.
4. Copy `issue_date`, `file` and `page` from the manifest, and set `issue_date_final` = `issue_date`.
   - If the crop shows a date that differs (a "Markets, <date>" heading a week off, a running head, a notice dated in
     another month), set `issue_date_final` and explain in `date_fix_note`.
   - Check the `read_date` and `evidence` of the issue in `data/portal/wayne/issues.csv`.
   - Set `flag_same_as_prev` = 1 (and `same_as_prev_crop`) when the whole list equals the previous issue's of the same
     title. Set `duplicate_scan_of` when the issue is a duplicate file (`SAME DATE ALSO` in issues.csv: `1-1909.pdf`,
     `11-1934.pdf`, the 1903 Republican overlaps).
5. Append the rows to `data/portal/wayne/quotes_<batch>.csv` with the same header as `quotes_pilot.csv`.


## 6. Transcription results (2026-12-13)

- `data/portal/wayne/quotes.csv`: all 546 crops (10 pilot + 536 read by six parallel workers, by eye), 4,540 rows,
  4,523 with a commodity, 276 with `legible` = 0. Checked: every crop has rows, none outside its batch, no duplicate
  (crop, report, row) keys.
- Year-ago comparison lists (Herald 1920-21 print the same week of the previous year under the current list) carry
  the note `reprint of <date>: year-ago comparison list`; some workers transcribed their prices, others left one
  placeholder row. Drop them for current prices.
- **Place: 55 Herald crops (1919-1923, 481 rows) are probably Wakefield, not Wayne.** From mid-1919 the Herald prints
  two kinds of unlabelled "Markets, <date>" list: one on the front page (or p4-5) dated the issue's Thursday, and one
  on back pages (10-18) dated the Monday or Tuesday before, inside the Wakefield news column and in a different
  commodity order with different prices (e.g. 1921-03-03 p1 vs 1921-03-10 p14). The back-page ones are tagged
  `PLACE UNCERTAIN (probably Wakefield)` in `note`; `market_place` is left as transcribed.
- Nebraska Democrat 1912-02-01 wheat corrected from the pilot's `8[3]c` to `93c` (standing type, clear on 1912-01-25).
- `flag_same_as_prev` set where a title's report-1 list (3+ rows) equals the previous issue's (10 crops).
- The 1923-04-12 issue (`PDFsam_merge.pdf`) rows are noted `OUT OF PERIOD`.
- Date fixes by workers: Herald `1917-07-30` file is 1914-07-30; Herald 1920-02-25 -> 02-26, 1922-02-15 -> 02-16,
  1922-02-22 -> 02-23 (front-page read dates; the lists are dated the market day before).
