# Ord Quiz (Ord, Valley County, NE): download and quick assessment (2026-12-13)

Branch `claude/ord-quiz`. The owner approved the download on 2026-12-13. Source: the Ord Township Library's archive page
https://ordlibrary.org/ord-quiz-archives-2/ (697 links `ordquiz/<year>/<year> <mm>.pdf`; robots.txt disallows only
`/wp-admin/`; the page states no reuse terms). Background on the source and a permission-request draft are in
`notes/nebraska_sources.md` on `claude/nebraska-sources` (draft 2).

## Download

- Before downloading, I checked `data/MANIFEST.md` on every branch and the HF datasets. There was no earlier copy.
- `scripts/portal/ord_quiz_fetch.py` fetched all 135 links for 1870-1922 one at a time, at least 3.5 s apart, with
  the User-Agent "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)". There was no
  403, no 429 and no sign of objection.
- Result: **123 PDFs, 2,840,778,878 bytes (2.84 GB), 5,128 pages.** The 12 links for 1911 all return 404.
- Coverage:
  - 1895, 1896, 1897: one PDF per year. The 1895 file has only 135 pages, so it is a partial year.
  - 1898: May to October.
  - 1899: 9 months (January, March and July missing).
  - 1900, 1907, 1908, 1909, 1912, 1919, 1921: all 12 months.
  - 1910: 11 months. 1920: 10 months.
- The scans are Adobe Acrobat 7 Paper Capture: 1-bit, 300 ppi, with an OCR text layer.
- Storage: the **private** HF dataset https://huggingface.co/datasets/captgouda24/newspaper-scans-data, under
  `ord_quiz/<year>/<year>_<mm>.pdf` (`<year>_year.pdf` for 1895-1897), with `ord_quiz/README.md`. I created the
  dataset private for this. Because the reuse terms are unstated, nothing went to the public newspaper-ads-data.
- Files were uploaded in batches of 8. Each upload was verified against the remote size and LFS sha256 before the local
  copy was deleted.
- File list with source URL, HTTP status, bytes, sha256, page count and retrieval time:
  `data/sources/ord_quiz_files.csv`. There is also a row in `data/MANIFEST.md`.
- The same dataset also holds a `wayne/` folder written by another session (City of Wayne papers). It is not part of
  this task.

## Quick assessment (`scripts/portal/ord_quiz_assess.py`; outputs in `data/portal/ord_quiz/`)

The script takes each PDF from HF and works on it page by page:

1. It runs `pdftotext -bbox-layout` and builds a minimal ALTO page, using the same conversion as `adv_scrape.py`.
2. It runs `scripts/markets/prelocate.page_regions`, the project's region finder.
3. It applies a keyword screen with two parts:
   - a local market header ("Ord Market", "local/home market", "market report" not preceded by Omaha and similar,
     "prices paid");
   - a commodity–price cluster: wheat, corn, popcorn, oats, rye, barley, hogs, cattle, butter, eggs, potatoes, hens and
     others, each followed by a price, with no distant-market word nearby.

`pages.tsv.gz` has one row per page. `issues.tsv` has one row per estimated issue.

### What the text layer is like
- **Only 47% of pages (2,395 of 5,128) have a usable text layer** (20 or more words). Many pages have no OCR at all,
  and the rest is noisy.
- Share of pages with text, by year:

  | Year | Pages with text |
  |---|---|
  | 1895-1897 | ~48% |
  | 1898 | 40% |
  | 1899 | 32% |
  | 1900 | 29% |
  | **1907** | **97%** |
  | 1908 | 32% |
  | 1909 | 10% |
  | 1910 | 17% |
  | 1912 | 30% |
  | 1919-1921 | 56-59% |

- Even where pages have text, mastheads and running heads are rarely readable. In 1921, "ESTABLISHED APR 6, 1882"
  comes out as "~!&TIULISI~D t A P 6,1882".

### Issues
- The paper came out on **Friday** in 1896-1907 and on **Thursday** from 1908. This comes from the datelines the OCR
  does read.
- Issue length (the files hold a whole month of weekly issues):
  - 1898: 8 pages. In June 1898, 31 pages hold 4 issues.
  - 1921: 16 pages in two sections, "SECTION ONE" / "SECTION TWO". I checked this visually on 1921-03.
- **The months in the files contain 679 publication dates** (Fridays or Thursdays). The split in `issues.tsv` has
  682 segments.
- **Only 66 issue starts are confirmed from the text** (a dateline, the masthead or "VOL. nn, NO. nn" on the page).
  The other segment boundaries are nominal: pages divided by the number of publication days, with dates guessed in
  calendar order.
- Pages per expected issue, by year: 1896 8.1, 1897 10.0, 1900 8.8, 1907 8.1, 1898-99 and 1908-12 5-6, 1919-21 ~11.
  For 1898-99 and 1908-12 this means pages or issues are missing, given 8-page issues. 1895 is ~17 issues' worth.
- In page terms the set is about **540-575 complete issues**:
  - 3,503 pages for 1895-1912 at 8 pages per issue;
  - 1,625 pages for 1919-21 at 12-16 pages per issue.
- 1907-04 has 102 pages, which is probably duplicated scans.

### Local market column
- **The Quiz printed a weekly local price list, "Ord Market Top Prices"**, at least in 1907. A typical entry:
  "Wheat, spring 70c, winter 70c; Barley 38c; Rye 48c; Oats 34c; Corn 32c; Popcorn $1.50; Potatoes 50c; Butter 17c;
  Eggs; Hens; Hogs". 1908 shows similar lists, and so does 1920-01 ("Oats ---- .76; Rye ---- $1.40").
- The "THE MARKETS" columns on the inside pages of 1898-1900, and "South Omaha Market Report" in 1907, are wire quotes
  from Omaha. They are not local; prelocate's `distant_hint` and the screen above exclude them.
- **Flagged issues: 49 of 682 have a likely local market column:**

  | Year | Flagged issues |
  |---|---|
  | 1907 | 34 of 53 |
  | 1908 | 3 |
  | 1919, 1920, 1921 | 2, 4, 3 |
  | 1897, 1899, 1912 | 1 each |

  Other counts:
  - 60 issues have a non-distant prelocate region, and 33 have a "strong" one.
  - 68 issues have a local header on some page.
  - A few flags are false positives, for example 1899-09 (a news item) and 1912-08.
- 1907 is the one year with a good text layer, and there the column is found in about two thirds of issues. So **the
  low counts in other years mostly reflect missing OCR, not a missing column.** The text layer cannot settle how many
  issues actually carry it. That needs a fresh OCR of the pages without text, or a look at the images.

## What staging for the portal reading pipeline would take (not done; no pipeline or queue changes made)

`scripts/portal/reading_stage.py` (main and `claude/nebraska-sources`) reads per-issue source shards on HF:
`<site>/regions/<shard>.jsonl.gz` plus `<site>/pages/<shard>.manifest.jsonl` + `.tar`. It writes the staged shards to
`market_local/page_images/portal/` and `market_local/bulk_regions/portal/` in the **public** newspaper-ads-data.
Volunteers' feeders then fetch page images from there through `scripts/markets/staged_images.py`
(`REPO = captgouda24/newspaper-ads-data`, unauthenticated range requests).

Changes needed:

1. **Permission / storage (blocking).** The staged page images would be public. Two options:
   - Get the library's permission (draft 2 in `notes/nebraska_sources.md`) and record the terms in the dataset card.
   - Teach `staged_images.py` and `feeder.py` to read a private repo with a token. Volunteers don't have one, so this
     only works for the owner's own readers.
2. **A source-shard builder for Ord.** This would be a new `scripts/portal/ord_prepare.py` (or a site mode in
   `adv_scrape.py`). Per monthly PDF from `ord_quiz/` it would:
   - split the PDF into issues (`pdfseparate`/`qpdf` per page);
   - run the bbox → ALTO → `prelocate.page_regions` pass (already in `ord_quiz_assess.py`);
   - write regions records `{issue, pages, regions, pages_without_ocr}`;
   - write a manifest `{issue, date, edition, n_pages, pages:[{page_seq, file, src_url, regions}], title, town,
     state, host}`;
   - write a tar of the kept pages: 1-bit PNG via `pdftoppm -mono` at 300 dpi, as for Advantage.
   - Sizes: page PDFs are ~0.5 MB; PNGs are about twice that.
3. **Reliable issue dates.** Issue ids are `ML_<title>_<YYYYMMDD>e1`, and the reader is told the date. Right now only
   66 of ~680 issue starts are confirmed, so nominal splitting would mislabel issues. Fixes:
   - Find front pages from the image (masthead template match, or tesseract on just the top strip of each page, which
     is cheap).
   - Read the running-head date.
   - Check page counts against the 8- or 16-page format.
4. **Pages without OCR (53%).** `reading_stage.select()` queues only issues with a non-distant region on a kept page,
   so most Ord issues would be dropped. Either:
   - OCR the pages that have no text layer. Tesseract here takes several minutes per 150-dpi page on the shared
     4 cores, about 2,700 pages, so it would have to run on GitHub Actions like the Advantage scrape. Or:
   - Add a "usual page" rule: keep the page where "Ord Market" ran in neighbouring issues (1907: mostly the local-news
     page) and queue it whole.
5. **`reading_stage.py` itself:**
   - add a `SITES["ord"]` entry (source folders, suffixes, host label `ordlibrary.org`);
   - read the source repo per site, because the sources live in the private newspaper-scans-data;
   - add a title id (e.g. `ordquiz`) in `title_id()`;
   - add a `data/portal/reading_titles.csv` row: *Ord Quiz*, Ord, Valley County, NE, English, coordinates of Ord;
   - set `page_urls` to the monthly PDF URL plus page number.
   - `queue-files` would then add the issues to `markets_portal.json`/`index_markets_portal.tsv.gz` as for adv/unl.

Cost note: the Quiz is a single title. Its value is a local price series for Ord, which is a gap town not in
Chronicling America: about 50 issues per year in 1896-1900, 1907-12 and 1919-21. The column is short, so one zoom
per issue would do once its page is known.

## OCR, dated issues, market column and crops (2026-12-13, second pass)

Everything below keeps the page images private. Page images and crops live only in the **private** HF dataset
`captgouda24/newspaper-scans-data`. Git holds only derived tables and code.

### 1. OCR of every page (`scripts/portal/ord_quiz_ocr.py`, `.github/workflows/ord_quiz_ocr.yml`)
- All 5,128 pages were re-OCRed with tesseract 5.3.4 (eng, `--psm 3`) at the scans' native 300 ppi, 1-bit, rendered
  with `pdftoppm -mono`. This was done for consistency; the old Acrobat text layer is no longer used.
- It ran on GitHub Actions as a matrix of 20 shards, 4 pages in parallel per runner (about 15 s per page per runner).
  The workflow runs **on push to `claude/ord-quiz` when `.github/ord_ocr_trigger` changes**, so it never had to go to
  main. It reads the PDFs from the private dataset with the existing repository secret `HF_TOKEN`.
- Output: 181 chunks of up to 40 pages, `ord_quiz/ocr/<year>/<stem>_p<first>-<last>.tar.gz`, 574 MB in all. Each chunk
  holds `pNNNN.hocr` (word boxes in 300-dpi pixels, with confidence) and `pNNNN.txt` for each page.
- Re-running skips chunks that already exist.
- The first run hit HF's limit of 128 commits per hour per repository, which is shared with the Wayne collector. The
  script now waits the limit out, and a second run finished the last 19 chunks.
- Result: 5,106 of 5,128 pages now have 20 or more words, against 2,395 with the old text layer. The median line
  confidence is 83.

### 2. Issues with dates (`ord_quiz_build.py issues` -> `data/portal/ord_quiz/issues_v2.csv`)
- **Front pages** are found from the top 14% of each page, by any of:
  - the masthead ("Established April 6, 1882", "Ord, Valley County", the title in display type);
  - the dateline "ORD, NEBRASKA, FRIDAY, ...";
  - "VOL. nn, NO. nn";
  - "SECTION ONE".
- **Page dates** come from the running heads ("THE ORD QUIZ, FRIDAY, APRIL 10, 1896") and from datelines. The parser
  tolerates fuzzy month names and misread year digits ("1836", "1607").
  - A date on the publication weekday counts 2: Friday 1896–1907, Thursday from 1908.
  - Any other date is moved to the nearest publication day and counts 1.
  - Dates up to a week outside the file's month are accepted only when they fall exactly on the weekday. One example:
    `1920_11` ends with the issue of Dec. 2.
- **Issue boundaries**: a new issue starts at a front page or where the running-head date changes. A run much longer
  than one issue is split evenly. In 1919–21 the paper came in two or three sections, each with its own masthead; these
  are merged by date.
- **Dates**:
  - Each issue's date is taken by vote of its pages.
  - Issues the vote leaves undated get the free publication dates between dated neighbours, in order.
  - Short undated leftovers are merged into the previous issue.
- **Confidence levels**:
  - `high`: the issue's own date was read on the weekday, or a snapped date on its front page.
  - `medium`: a snapped date only, or placed between dated issues where the counts match.
  - `low`: calendar order without a match.
  - `none`: no date could be given.
- `evidence` lists the front-page signals and the page dates read. **SAME DATE ALSO** marks a date given to issues in
  two files. Some are an issue scanned twice at a month boundary; others are a misdated issue.
- Result: **663 issues, 604 distinct dates, 25 undated.** By confidence: 415 high, 135 medium, 88 low, 25 none. The
  months on file have 679 publication dates.
- Pages in the yearly files (1896, 1897) are sometimes out of order, which is where most of the low and none dates
  come from.
- 1907-04 contains about 70 duplicate pages. They form 2 undated issues.

### 3. The market column (`ord_quiz_build.py locate` -> `data/portal/ord_quiz/market_locs.csv`)
- **Headings by period:**
  - "Ord Markets." (1897), introduced by "Following are the top prices being paid on the Ord markets this
    morning:";
  - "Ord Market." (1898–1900);
  - "Ord Market--Top Prices" (1907–1912);
  - "THE ORD MARKET", a column boxed in "+" signs, usually on the local-news page (1919–21).
- **Screen:**
  - A heading (fuzzy) as a short line of its own, with the commodity lines below it in the same column (wheat, corn,
    oats, rye, barley, popcorn, potatoes, butter, cream, eggs, hens, springs, cocks, ducks, geese, hogs, steers...).
    No Omaha, Chicago or other wire words may appear nearby.
  - Or, from 1907 on, a cluster of 5 or more priced commodity lines in one column with no heading read.
- One location is kept per issue: the highest score.
- Columns: `bbox` is page fractions `x0 y0 x1 y1`; `score` is 6 for an Ord heading plus the number of commodities;
  `n_commodities`; `date_confidence`.
- **Result: 268 issues with a located column** (252 distinct dates, 12 undated). Located column / dated issues by
  year:

  | Year | Located | Dated issues |
  |---|---|---|
  | 1895 | 0 | 14 |
  | 1896 | 0 | 52 |
  | 1897 | 17 | 48 |
  | 1898 | 4 | 22 |
  | 1899 | 0 | 34 |
  | 1900 | 16 | 48 |
  | 1907 | 43 | 51 |
  | 1908 | 36 | 47 |
  | 1909 | 30 | 48 |
  | 1910 | 41 | 47 |
  | 1912 | 27 | 50 |
  | 1919 | 18 | 50 |
  | 1920 | 11 | 44 |
  | 1921 | 9 | 49 |

- **How complete this is, by period:**
  - The local list starts in the second half of 1897. Before it, the Quiz printed no local list in the pages checked:
    1895–96 have only "Meat Market" ads and Chicago "Grain and Provision Markets" wire reports.
  - 1899 has none found.
  - In 1907–1912 the column is found in 60–87% of issues.
  - In 1919–21 it is found much less often. The OCR does not read the boxed column in many issues, and in some issues
    it may not have been printed. A low-resolution look at one 1921 issue did not settle this.
- **Spot checks** (crops looked at by eye): 1897-10-22, 1898-10-07, 1900-04-13, 1907-01-11, 1908-04-09 (first dated 1908-04-16; the final split reads its dateline as Apr. 9), 1910-10-27,
  1912-01-18, 1919-09-11, 1920-12-02 and 1921-08-18 are all correct, as are 1897-12-24, 1910-03-03, 1919-12-04,
  1920-01-15, 1920-09-30 and 1909-06-17.
  - Three header-less clusters were false positives: 1896-07-31 (a Chicago wire report), 1898-06-17 (state crop
    statistics) and 1900-10-26 (a tariff table). Header-less clusters are therefore accepted only from 1907 on.
- 1920-11-25 in the first pass was really the Dec. 2 issue (the running head is visible on the crop). This is fixed by
  the out-of-month rule.

### 4. Crops (`ord_quiz_build.py crops` -> private `ord_quiz/market_crops/`, manifest `data/portal/ord_quiz/market_crops.csv`)
- One grey PNG per located column, rendered from the PDF at 300 dpi.
- The box plus margins (as page fractions): 0.035 left and right, 0.025 above (0.06 when no heading was read), 0.06
  below.
- Names: `<issue_date>_p<page>.png`. A date that occurs twice, or an undated issue, gets
  `<date or undated>_<file>_p<page>.png`.
- The manifest gives the date, file, page, located and cropped boxes, pixel size, bytes, sha256, crop path, heading
  read and date confidence.
- The crops go up in one commit. A re-run renders only missing crops and deletes stale ones on HF.

### 5. Transcription: pilot and instruction for workers
- **Pilot:** `data/portal/ord_quiz/quotes_pilot.csv`, 10 crops and 114 rows, all transcribed by eye: 1897-10-22,
  1898-10-07, 1900-04-13, 1907-01-11, 1908-04-09, 1910-10-27, 1912-01-18, 1919-09-11, 1920-12-02 and 1921-08-18.
- **Remaining: 258 crops** (the 268 in `market_crops.csv` minus the pilot's 10).
- **Row format** (the project's market_local row fields, `scripts/markets/compact_tsv.py`): `crop_path, issue_date,
  file, page, report, heading, market_place, date_text, row, section, commodity_text, grade_text, price_text,
  per_text, side, legible, note`.

**Per-crop instruction for workers:**

1. Take one row of `data/portal/ord_quiz/market_crops.csv`. Download its `crop_path` from the **private** dataset
   `captgouda24/newspaper-scans-data` (repo_type dataset; needs a token with read access). Never copy it anywhere
   public.
2. Find the Ord local price list in the crop. It is headed "Ord Markets.", "Ord Market.", "Ord Market--Top Prices" or
   "THE ORD MARKET".
   - If the crop holds no such list, write one row with an empty commodity and the note `no Ord market list in crop`,
     and stop. This happens with a false location or a column cut off at the edge.
   - If the list runs past the crop's bottom edge, transcribe what is visible and add the note `cut off`. The bottom
     margin is about 6% of the page.
3. Write one CSV row per printed price line, in printed order. With two side-by-side columns, as in 1897–98, read the
   left column first. Fill the fields as follows:
   - `report` = 1.
   - `heading`: as printed.
   - `market_place` = `Ord`.
   - `date_text`: any time words, e.g. "this morning" or "last evening".
   - `row` = 1, 2, ...
   - `section`: empty unless a sub-heading is printed.
   - `commodity_text`: the commodity word as printed ("Wheat", "Butcher stock", "Springs").
   - `grade_text`: the qualifier, e.g. "spring", "winter", "new", "No 2", "Tub", "Choice Dairy", "4 lbs. and over",
     "light", "heavy". Write a line printed indented under the previous commodity (Butter—Tub / Choice Dairy) as a
     separate row with the same `commodity_text`.
   - `price_text`: **exactly as printed**, including "$", "c", fractions ("52½c") and spaces ("4 90", "$3 10"). Do not
     convert anything.
   - `per_text`: only if a unit is printed ("doz.", "per lb").
   - `side`: `buying` where the paper says the prices are paid ("top prices being paid on the Ord markets", 1897–98);
     otherwise `unspecified`.
   - `legible`: 1, or 0 if you had to guess. Put "?" for an unreadable digit, or the guessed digit in [brackets].
   - `note`: anything odd, e.g. a running-head date that differs from `issue_date`.
   - A line with a commodity but no price (e.g. "Barley" with nothing after it in 1907-01-11) is left out; say so in
     `note`.
4. Copy `issue_date`, `file` and `page` from the manifest. If the crop shows the issue's date (1919–21 crops often show
   the running head), check it against `issue_date` and record any difference in `note`.
5. Append the rows to `data/portal/ord_quiz/quotes_<batch>.csv` with the same header as `quotes_pilot.csv`.
