# Yearbook faces: Phase 2 pilot (20 books, 1920–1940)

> **Owner's rule (2026-12-13): no paid model APIs.** The OpenRouter calls in this pilot were a test only. At scale, reading is done through the repo's queue (`scripts/queue.py`), with collaborators' sessions claiming chunks; the dollar estimates below do not apply.


Status: pilot run on 2026-12-13 (owner-approved). Scripts: `scripts/yearbooks/pilot/`. Tables:
`data/yearbooks/pilot/`. Page images, OCR and crops: Hugging Face `captgouda24/newspaper-ads-data` under
`yearbooks/pilot/`. Local caches, kept, not in git: `/home/user/yb_cache/pilot/`.

The pipeline runs in stages, and every stage writes its own cache, so any stage can be re-run alone:

```
audit_sample.py → download_books.py → ocr_pages.py → page_numbers.py → structure.py → units.py
  → transcribe.py → upload_hf.py → build_tables.py → handcheck_panels.py → make_tasks.py
(run_pilot.sh chains download→structure per book; run_post.sh chains units→transcribe→crop upload)
```

## Summary

- **Audit** (105 random in-scope 1920–40 books): after a second look, 94 of 105 (90%) are real yearbooks with
  individual student portraits. All Classmates, DigitalNC, Newark, Texas and KC copies sampled qualify; among plain IA
  rows 34 of 45 (76%) do. Weighted by pool size, about 84% of the 1920–40 in-scope pool qualifies.
- **Pilot** (20 books, 2,750 pages): 725 senior pages, **4,551 faces cut into units**, 99% with a name.
  - For 2,616 faces (57%), two independent readings agree on the name: a per-unit read (portrait plus linked
    caption) and a read of the whole page with numbered faces.
  - A small visual hand check of 20 faces: 17 right person, 1 right person with a name cut short, 1 wrong person
    (flagged low), 1 unverifiable.
- **Cost**: $9.92 of OpenRouter calls for the whole pilot, including tests and re-runs, which is about $0.0022 per
  face. CPU: about 1 s per page for face detection.
- **Recommendation**: scale up, but make the page-level read the primary name source. Use geometric caption
  linking only where the page has caption name lines, as in row_bio layouts. Details are at the end.

## Stage 0: sample audit

`audit_sample.py` drew a stratified random sample (seed 20261213) of in-scope books dated 1920–1940 from
`data/yearbooks/inventory/yearbooks_inventory.csv`. It fetched 4 IIIF thumbnails per book (at 15/30/45/60% of
the scan) into contact sheets, and I classified each sheet by eye. Books with no portraits on the first sheet got
6 more thumbnails (`audit_second_look.py`, 8–42% of the scan). Results: `data/yearbooks/pilot/audit_results.csv`
(columns `class` = first look, `class_after_second_look`); raw labels: `audit_labels_raw.tsv`.

| stratum (pool size) | n | individual portraits | no portraits | magazine | other | undetermined / no images |
|---|---|---|---|---|---|---|
| IA regular (6,483) | 45 | 34 | 1 | 3 | 5 | 2 |
| IA Classmates (2,386) | 20 | 20 | 0 | 0 | 0 | 0 |
| DigitalNC (554) | 15 | 15 | 0 | 0 | 0 | 0 |
| Newark PL (155) | 10 | 10 | 0 | 0 | 0 | 0 |
| Texas Portal (74) | 10 | 10 | 0 | 0 | 0 | 0 |
| KC schools on IA (25) | 5 | 5 | 0 | 0 | 0 | 0 |
| all | 105 | 94 | 1 | 3 | 5 | 2 |

- The first look found 15 books without individual portraits. On the second look, 14 of them did have portraits:
  4 thumbnails often miss the senior section. Only MEHS1926Images (a text-only class book) truly lacks them.
- "Other" covers an alumni class book (Brown), a Toronto dental academy, a reunion booklet, a text-only grade book,
  and an Ontario year book. The three magazines are The Quill (1925) and two junior-high "Wizard" issues.
- The non-yearbooks all sit in the plain IA stratum, so a cheap first-pass classifier is worth running there only.
- KCHistory hosts its images behind per-asset tokens, which the pilot did not use. KC schools were covered through
  their IA copies.

## Stage 1: pilot books

20 books, listed with reasons in `data/yearbooks/pilot/pilot_books.csv`. 8 are from the 1920s and 12 from the
1930s:

| Group | Books |
|---|---|
| MA (5) | Gloucester 1932, Beverly 1939, Springfield Central 1934, New Bedford 1938 (write-ups printed sideways, a stress test), Rindge Tech 1932 |
| IN (4) | Elkhart 1924 and 1937, Emerson (Gary) 1928, Jeffersonville 1934 |
| KC MO (3) | Central 1923, Lincoln 1925 and 1935 |
| VA (2) | Handley 1929, Morrison 1939 |
| NC (2) | Reidsville 1922, Chapel Hill 1937 |
| Newark (2) | Central 1926, Weequahic 1938 |
| Classmates (2) | Commerce HS Worcester 1924, Morton HS Hammond 1930 |

Layouts covered: row_bio (photo beside its write-up), grid_side (photo grid with write-ups to the side),
grid_below, name_block (photo grid with all names in a list), ovals_below, zigzag columns, and rotated text.

## Stage 2: download

`download_books.py`:
- fetches each book's `_jp2.zip` (all full-resolution pages in one request), plus `_djvu.xml`, `_djvu.txt`,
  `_page_numbers.json` and `_scandata.xml`;
- waits at least 1 s between requests, resumes with Range requests, and uses per-file locks so a prefetcher can
  run alongside.

Download time was 4–50 s per book (70–90 MB). One outlier, Gloucester, took 827 s at a slow moment.
`upload_hf.py pages` copies the zip and OCR files to HF `yearbooks/pilot/pages/<id>/`.
Logged in `data/yearbooks/pilot/hf_uploads.csv` (path, bytes, sha256): 112 files, 1.98 GB including crops.

## Stage 3: OCR

`ocr_pages.py` reads IA's own `_djvu.xml` (word boxes with confidence) into one JSON per page. All 20 books had IA
OCR (ABBYY on older items, tesseract 5 on newer ones), so the tesseract fallback in the script was never needed.
Quality per book is in `ocr_quality.csv`:
- the word-likeness rate is 0.81–0.94 for 19 books and 0.70 for New Bedford, whose sideways text IA did not rotate;
- mean confidence ranges from 33 to 93 and is not comparable between engines.

Small-caps names (Springfield) come out in random case. That defeats the "uppercase name line" detector in
Stage 5, but the vision model reads them fine. OCR time is nil, since it is only parsing.

## Stage 4: printed page numbers

`page_numbers.py` combines:
- IA `page_numbers.json`, which was present for 6 books;
- lone numbers in the top or bottom 9% of the OCR'd page (arabic, roman, or spelled out, e.g. "Page Twenty");
- a leaf→page offset model (an offset counts if it is seen on at least 3 leaves), which also fills gaps.

`pages.csv` has `printed_page` and `page_source` (ia / ocr / inferred / ocr_unconfirmed). Coverage is 1,248 of
2,750 pages (45%):
- over 85% for books with IA numbers or with page numbers printed on every page (Gloucester, Beverly,
  Springfield, KC Central);
- near zero for books that print few page numbers, or print them in ornaments OCR misses (Warwick, Chapel Hill,
  Jeffersonville, Commerce).

The vision page classifier also returns `vlm_printed_page`, which is a second source if needed.

## Stage 5: structure, faces, caption linking

`structure.py`, per page:
- InsightFace `buffalo_l` detection only, on CPU, on a 1600 px copy, with a 0.5 score threshold. This takes
  0.4–1.0 s per page.
- Page features and a rule-based type.
- A cheap vision call (`google/gemini-3.5-flash-lite`, 1024 px greyscale) giving:
  - the page type (senior_portraits, underclass_portraits, faculty, group, activities, ads, snapshots, …);
  - the senior layout;
  - the section heading;
  - the printed page number.

Structure time was 30–223 s per book (about 0.85 s per page overall at 4 threads), with face detection taking
about 70% of it.

`units.py`, per senior page:
- **Face filtering**: faces must have a score of at least 0.6 and be at least 0.55× the page's median face height.
  Faces are numbered in reading order (rows, then x).
- **Caption entries**: OCR lines are grouped into caption entries. An entry starts at a "name line" (mostly
  uppercase, 2–6 tokens).
- **Pages without detectable name lines** (mixed-case or small-caps names): text blocks are used instead. Pieces
  left unassigned are merged into the nearest face's caption after the dominant offset is applied.
- **Matching**: the dominant face→caption offset is the median of each face's nearest-entry vector. Faces and
  entries are then paired one-to-one by Hungarian assignment on offset-corrected distance (in face heights).
- **Link confidence** (`pipeline_link`):
  - high: as many entries as faces and residual < 1.5;
  - medium: counts within 1 and residual < 2.5;
  - low: otherwise;
  - page_level: the layout is name_block.

Output per face:
- a portrait crop;
- a **side-by-side unit image** (portrait outlined in red, then the linked caption crop);
- the OCR text of the caption as a hint;
- per page, an image with the faces numbered.

All of it is tarred per book to HF `yearbooks/pilot/crops/<id>.tar`.

## Stage 6: transcription test

`transcribe.py` sends every unit image (with year, school and the OCR hint) to `google/gemini-3.8-flash` (low
reasoning effort) using the prompt `UNIT_PROMPT`. The schema is the same as
`prompts/yearbooks/yearbook_senior_v1.schema.json`. Fields returned:
- name as printed, surname, given names, nicknames;
- activities, quote, plans, course, other text;
- sex and its basis;
- `match` = ok / unsure / wrong_unit / no_text: whether the caption belongs to the outlined portrait.

Separately, every senior page image with numbered faces is read once (`PAGE_PROMPT`: name for each number). This
is an independent second reading.

`build_tables.py` decides the name:
- the unit name if the unit read says `match: ok`;
- otherwise the page-read name.

`match_confidence`:
- **high**: both readings agree (similarity ≥ 0.85);
- **medium**: only one reading is available, or the page read is confident;
- **low**: the readings disagree.

Results over 4,551 faces:
- 2,616 high, 1,351 medium, 550 low, 34 without a name;
- unit read verdicts: 3,434 ok, 776 no_text, 236 wrong_unit, 103 unsure;
- 1,345 faces took the page-read name.

Time: 29–348 s per book at 6 parallel requests (about 0.4 s per face wall time; 2.9 s latency per unit call,
3.4 s per page call).

## Stage 7: accuracy

**Visual hand check.** The plan was ~200 faces. The owner asked to keep image viewing small, so I checked 20 faces
(5 sheets of `handcheck_panels.py`; the sample of 200 is fixed by seed in `handcheck.csv`, `viewed = 1`):

| verdict | n | notes |
|---|---|---|
| correct | 17 | includes New Bedford's sideways write-ups, KC zigzag columns, and a Classmates copy |
| correct person, name incomplete | 1 | caption crop cut off the first given name (ANNA) |
| wrong person | 1 | KC Lincoln 1935 name_block: names listed column by column, photos row by row; the page read had it right; flagged low |
| unverifiable | 1 | grid_below; the two readings disagree, the page read gives the wrong sex |

**Agreement of the two independent readings**, on the full sample of 200:
- 117 agree (high), 61 have only one reading, 21 disagree, 1 has no name.

By layout, over all 4,551 faces (share of faces with both readings agreeing):

| layout | faces | agree | one reading | disagree |
|---|---|---|---|---|
| row_bio | 2,338 | 75% | 17% | 9% |
| grid_side | 1,043 | 55% | 30% | 16% |
| ovals_below | 133 | 53% | 42% | 5% |
| grid_below | 273 | 27% | 38% | 30% |
| name_block | 738 | 21% | 64% | 13% |

By book, agreement ranges from 5% (Chapel Hill, grid_side with small type) to 96% (Newark Central, row_bio).
Above 85%: Gloucester, Beverly (after the mixed-case fix), KC Lincoln 1925, Warwick, Newark Central, and the
Commerce Classmates copy.

**Failure modes, by the stage that caused them:**

- **Page classification.** Some pages labelled senior_portraits are not seniors:
  - underclass grids in Elkhart 1937 are headed "JUNE 1938" and "JANUARY 1940". `faces.csv` flags these with
    `later_class_heading` (193 faces);
  - Gloucester's baby-picture page is keyed on another page (23 faces with no name);
  - class-officer pages.

  Layout labels are noisy: facing pages with the same layout get different labels.
- **Face detection.** Very few misses on studio portraits. Small faces in mass grids are filtered by the 0.55×
  median-height rule. Drawings or decorative heads are sometimes detected (on non-senior pages).
- **Caption linking**, the main geometric weakness:
  1. name lines that are not uppercase (mixed case, small caps) break the entry segmentation (Beverly,
     Springfield, Weequahic);
  2. lists ordered column by column under a row-by-row photo grid (name_block, grid_below);
  3. text printed sideways.

  In all three cases the page-level read is the better source, and the decision rule falls back to it whenever
  the unit read says wrong_unit or no_text.
- **Transcription.** Few outright misreads among the faces checked. Remaining issues:
  - nicknames sometimes left inside the name ("JOHN RABER—"Big Boy"");
  - form labels ("NAME—") are now stripped by `clean_name`;
  - names cut off when the caption crop is too tight.
- **Sources and scans.** Some Classmates copies are low resolution (Morton is 52 pages at about 1000 px).
  Warwick is printed on one side of each leaf, so half its leaves are blank. Two JPEG 2000 leaves failed to decode
  once; `load()` now retries at other reduction levels.

## Stage 8: outputs

- `data/yearbooks/pilot/faces.csv`: 4,551 rows, one per detected senior-page face. Columns:
  - book: yearbook id, school, town, state, year;
  - position: leaf, printed page, face number, bbox (in full-resolution pixels);
  - text: name, surname, given names, nicknames, activities, quote, plans, course, other text;
  - person kind, sex guess and basis, layout, link and residual, both readings, name source, match confidence;
  - crop path on HF, as `yearbooks/pilot/crops/<id>.tar::<id>/face/<unit_id>.jpg`, and the unit image path.
- `data/yearbooks/pilot/pages.csv`: 2,750 rows, one per leaf: printed page and its source, rule and vision page
  types, layout, heading, face and word counts.
- `data/yearbooks/pilot/handcheck.csv`, `ocr_quality.csv`, `hf_uploads.csv`, and the audit files.
- `data/yearbooks/pilot/tasks/`: 81 draft queue tasks (see below).

## Draft queue task type: `yearbook_seniors` (not registered)

The reading pipeline can take the final transcription as tasks, in the style of `dun_refbook_pages`:

- **One task** = up to 10 senior pages of one book, about 20–90 units, 10–40 minutes.
- **Params**: `make_tasks.py` writes `data/yearbooks/pilot/tasks/<task_id>.json` and a `tasks_index.csv` whose
  rows (status `held`) have the shape of `tasks/tasks.csv` rows, with the large-params form `{"file": ...}`.
  Each params file lists:
  - book metadata;
  - the HF tar;
  - the pages (leaf, printed page, layout, numbered page image);
  - the units (unit_id, face number, face/caption boxes, pipeline link, unit image, OCR hint).
- **Worker steps**:
  1. `fetch_task_images.py <params> <dir>`: one HF download, then extract only this task's images;
  2. read `prompts/yearbooks/yearbook_senior_v1.md`, write one record per unit;
  3. `validate_task.py <params> <records.json>`: schema plus a check of one record per unit;
  4. `queue.py done --results`.
- **Tested**: replaying the pilot's readings for one task through steps 1 and 3 passes. Nothing was added to
  `tasks/`, `lanes.py` or `work/types/`. Registering the type needs the owner's decision, and the prompt should
  first be changed to read the numbered page image before the units (see the recommendation).

## Costs and timing

| item | calls | cost | mean latency |
|---|---|---|---|
| page classification (flash-lite) | 2,198 | $1.38 | 1.3 s |
| unit reads (flash, low effort; includes tests and re-runs) | 3,657 | $7.57 | 2.9 s |
| page reads (flash, low effort) | 441 | $0.97 | 3.4 s |
| **total** | | **$9.92** | |

Per page: classification $0.0006. Per face: about $0.0021 for the unit read and $0.0022 per senior page read
(about 6 faces each). CPU time for 20 books was about 40 minutes of structure (4 threads, nice 19, shared machine).
Wall time end to end was about 2.5 hours.

## Recommendation and scaling estimate

There are about 15,300 in-scope books dated 1910–45 (about 1.72M pages; 3,672 of them Classmates copies). With
roughly 85% being real yearbooks with portraits and the pilot's mean of about 230 faces per book, expect
**about 2.5–3M faces**. Most are seniors; underclass grids can be flagged by heading year or dropped.

**Pipeline changes before scaling:**
1. **Make the page read primary.** A page read with numbered faces costs $0.0022 per page and is the more robust
   reader for every layout except clean row_bio. Read units (or the queue's `yearbook_seniors` tasks) only where
   the page read is unsure or disagrees with the OCR caption order.
2. **Find senior pages cheaply.** Use OCR (headings "Seniors"/"Class of", face counts from a fast detector, page
   position) and the flash-lite classifier, and download full resolution only for those pages. Use IIIF at 1600 px
   instead of the whole `_jp2.zip`: about 26% of pages are senior pages.
3. **Fix linking.** Detect names by font height rather than case, and detect column-major name lists by matching
   name order to an alphabetical sequence.
4. **Keep the hand check** at about 200 faces per batch of 1,000 books.

**Cost at scale**, OpenRouter route:

| step | basis | cost |
|---|---|---|
| page classification | all 1.72M pages | about $1,100 |
| page reads | about 450k senior pages | about $1,000 |
| unit reads (if kept) | about 30% of faces | about $1,800 |
| **total** | | **about $4k** |

Doing the reads through the queue's Claude readers instead costs reading time, not dollars: about 260k units at
roughly 30 s each would be a large job, so use the queue only for the disagreement tail (about 15%).

**CPU**: face detection on senior candidates only is about 0.5M pages at about 1 s each, or about 140 CPU-hours,
which is about 2 days on a 4-core session at nice 19.

**Storage**: the pilot used 0.7 MB per page for zips. Keeping all pages would be about 1.2 TB, too much for
HF-as-backup. Keep only senior-page images at 1600 px plus crops, about 60 KB per face: about 150 GB of crops and
about 100 GB of pages.

**Downloads**: at a polite 1 request per second and per-page IIIF, about 0.5M requests is about 6 days for one
worker.

