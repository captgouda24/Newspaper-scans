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
