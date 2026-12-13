# US passport applications (NARA M1490), extraction pilot, 5 rolls (2026-12-13)

> **Owner's rule (2026-12-13): no paid model APIs.** The OpenRouter calls in this pilot were a test only. At scale, reading is done through the repo's queue (`scripts/queue.py`), with collaborators' sessions claiming chunks; the dollar estimates below do not apply.


**Goal:** see whether we can turn NARA's free M1490 microfilm scans (1915–Mar 1925, photo required from
21 Dec 1914) into a table of applicants (name, birth date and place, father, residence, occupation,
physical description) with each applicant's face, for linking to later census and death records.

**Answer:** yes. A vision-language model (VLM) reads the forms well (about 92% of checked fields right). The face
crop is the applicant's in about 95% of checked applications. The cost is about $0.003 an application. The
limit is NARA's download rate, not processing: one polite downloader would take about 40 days for the whole
1915–25 series.

Scripts are in `scripts/passports/` and data in `data/passports/`. Images are on HF at
`captgouda24/newspaper-ads-data/passports/pilot/`.

## 1. Rolls and method

| Roll | Catalog title (file unit) | Dates checked on the forms | Frames |
|---|---|---|---|
| 330 | October 28–November 3, 1916: Certificate No. 37901–38400 | Sep–Oct 1916 (mostly consular applications sworn abroad) | 1,087 |
| 540 | June 24–25, 1918: Certificate No. 23250–23549 | Apr–Jun 1918 | 782 |
| 1200 | May 7–9, 1920: Certificate No. 31500–31875 | Apr–May 1920 | 764 |
| 1975 | May 17, 1922: Certificate No. 171976–172349 | Apr–May 1922 | 715 |
| 2540 | May 27–28, 1924: Certificate No. 427350–427849 | May 1924 | 823 |

I looked the rolls up in the NARA catalog (`scripts/passports/catalog_roll.py`). The catalog record gives the
frame count, so I did not need to probe for the last frame. Watch out: a frame number past the end returns
**HTTP 200 with an HTML page**, not a 404. The downloader therefore checks the Content-Type.

**Pipeline**, one roll at a time:

1. **Download** (`download_roll.py`)
   - One request at a time, at least 1.6 s between request starts, generic User-Agent, retries with backoff.
   - Resumes from a manifest and stops on repeated 403/429.
   - There were no errors, 403s or 429s in 4,171 requests.
   - Frames are 0.33–0.42 s each to transfer and 6.2 MB on average. The measured cycle is 1.64 s a frame.
2. **Process** (`process_roll.py`), at `nice 19` on 2 cores, frame by frame while the download runs:
   - **Gutter and halves.** Each frame is a two-page spread of a bound volume. The gutter is found as the column
     with the most dark pixels in 40–64% of the width. The frame is split into left and right half-pages.
   - **Saved page images.** Each half is saved at ≤1600 px, JPEG q85.
   - **Faces.** RetinaFace (InsightFace `buffalo_l` det_10g, CPU) finds faces. Crops are cut from the
     full-resolution frame with margin (≤512 px).
   - **VLM read.** Each non-blank half goes to the VLM (`google/gemini-3.1-flash-lite` via OpenRouter, the
     1600 px JPEG, temperature 0, JSON output). The VLM classifies the page and transcribes the fields
     (`vlm.py`).
   - **Tesseract.** Tesseract (psm 4, 3000 px) also ran on the halves of the first 40–70 frames of each roll, for
     the method comparison.
3. **Assemble** (`assemble.py`): pairs half-pages into applications (layout rules below) and writes the CSVs.
4. **Upload and pack** (`finalize_roll.py`, `pack_raw.py`): page images and face crops go to HF. The raw
   frames are packed as one tar per roll and uploaded with size and sha256 checked (owner rule, see §7).

## 2. Layout rules found

- **Two pages per frame.** Every application is a sheet bound into a volume.
  - **Page 1** (the oath, with name, birth, father, residence and so on) is a **right-hand page**.
  - Its back, the **"Description of Applicant"** page with identification, mailing address and the **glued
    photo** (lower right, about 600–700 px a side at full resolution), is the **left page of the next frame**.
  - Supporting documents follow: affidavits, birth certificates, letters, consular notes, and "extension and
    amendment" forms.
  - An application is therefore **page 1 → the next left page (description + photo) → attachments, up to the
    next page 1**.
- **Short attachments do not cover the whole page.** A short letter bound in over a page leaves the page beneath
  visible. So:
  - The same photo shows up on 2–4 consecutive frames.
  - A page 1 can be seen first half-covered and then in full.
  - Handling:
    - The VLM marks `covered` pages, and these count as attachments.
    - Only the **first** description page after a page 1 supplies the applicant's faces.
    - A face whose 24×24 appearance signature matches (r > 0.93) a face of one of the previous two applications
      is dropped as a re-filmed earlier photo.
    - A page 1 that reappears within 3 frames is merged with the earlier one.
- **Left-page "applications" are not real.** These are bleed-through, backs of attachments or re-filmed pages
  (2–7% of application pages). They are counted as attachments.
- **Roll targets:** the first 4–5 frames and the last few frames.
- **Form types:** native, naturalized, and "person claiming citizenship through naturalization of husband or
  parent" (`derivative`, mostly wives). In 1916–18 there are also many **consular forms** (Form 176/177/178,
  sworn at US consulates abroad), most of them typed. Rare "other" forms also occur.
- **Father or husband.** On derivative forms the "father" line is struck through and reads **husband**. The VLM
  now returns `relative_type` (rolls 540, 1975 and 2540); for rolls 330 and 1200 it is inferred, marked
  `husband?`.
- **Several people per photo.** Families travelling together were put on one passport, with one group photo
  (wife and children). 7–26% of applications have more than one face. All faces are kept and flagged
  `multi_face`.
- **Volume per roll.** Applications found per roll fit the certificate range in the title:
  - roll 1200: 370 vs 376 certificates
  - roll 540: 299 vs 300
  - roll 1975: 334 vs 374
  - roll 330: 491 vs 500
  - roll 2540: 376 vs 500, where the 1924 numbering seems to skip; this is not checked.

## 3. Results per roll

| roll | frames | applications | apps with ≥1 applicant face | multi-face apps | applicant faces | raw GB | pages MB | crops MB | VLM calls | VLM $ | $/app | mean dl s/frame | mean local proc s/frame |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1200 | 764 | 370 | 358 (97%) | 66 | 449 | 4.89 | 833 | 39.0 | 1676 | 1.06 | 0.0029 | 0.34 | 0.76 |
| 1975 | 715 | 334 | 326 (98%) | 76 | 436 | 5.15 | 838 | 49.2 | 1410 | 0.91 | 0.0027 | 0.42 | 1.16 |
| 2540 | 823 | 376 | 368 (98%) | 96 | 502 | 5.66 | 909 | 45.6 | 1620 | 1.04 | 0.0028 | 0.39 | 1.64 |
| 330 | 1087 | 491 | 476 (97%) | 43 | 537 | 7.12 | 1198 | 48.1 | 2017 | 1.23 | 0.0025 | 0.34 | 1.09 |
| 540 | 782 | 299 | 289 (97%) | 18 | 327 | 4.82 | 807 | 31.1 | 1542 | 0.97 | 0.0033 | 0.33 | 1.41 |

Totals: 4171 frames, 1870 applications, raw 27.6 GB, pages 4.58 GB, crops 213 MB, VLM 8265 calls $5.22 ($0.0028/application, $0.0013/frame).

Local processing time is wall time per frame at nice 19, sharing the CPU with the reading run and the yearbooks pilot.

The CSV `n_faces` counts applicant faces. `pilot_faces.csv` also lists repeat views and earlier applicants'
photos, with their `role`.

## 4. Accuracy (hand check)

I checked the work by looking at the images: review sheets showing the page-1 field region, the description
block and the face crops (`review_sheet.py`).

**Face crop belongs to the applicant on that application.** 194 applications were checked: about 40 per roll, the
first 15–20 of each roll plus a random 20–25 (seeds = roll number). The verdicts are in
`data/passports/facecheck_notes.csv`.

| Roll | Checked | Correct | Wrong person | Doubtful | No face extracted | Multi-person photos |
|---|---|---|---|---|---|---|
| 1200 | 40 | 39 (98%) | 0 | 0 | 1 | 3 |
| 1975 | 35 | 32 (91%) | 1 | 1 | 1 | 7 |
| 2540 | 39 | 38 (97%) | 0 | 0 | 1 | 7 |
| 330 | 40 | 38 (95%) | 0 | 0 | 2 | 4 |
| 540 | 40 | 37 (92%) | 1 | 1 | 1 | 4 |
| **All** | 194 | **184 (95%)** | 2 | 2 | 6 | 25 |

- A **correct** crop includes multi-person photos where the applicant is one of the faces (25 of the checked
  applications).
- The **2 wrong-person cases** came from two errors, and both are now fixed in `assemble.py`:
  - a re-filmed previous photo (540-0007R). This is now dropped by the appearance check.
  - a bleed-through on a left-page "application" (1975-0016L). This is now demoted to an attachment.
- The **2 doubtful cases**: the photo looks like a man while the form reads as a woman, or the reverse. They
  were not resolved.
- **No face** cases:
  - Detector misses on dark or side-lit photos: 2 (330, 540).
  - A blacked-out photo on the film: 1.
  - A faint description page that was read as a roll target: 1.
  - An "other" form with no photo: 1.
  - A spurious left-page application (now removed): 1.
- **Single-scale detection missed about 5% of photos.**
  - Rolls 1200 and 330 ran single-scale. A second pass on the saved pages added 52 and 85 faces
    (`rescue_faces.py`). These crops come from the 1600 px pages and are flagged `rescued_lowres`.
  - Rolls 540–2540 used multi-scale detection on the full-resolution frame: 2048 and 1024 px on the whole frame,
    and 1024 px on each half.
- **Overall:** 97–98% of applications got at least one applicant face.

**Fields.** 33 applications were fully checked on 15 fields: 19 from roll 1200 and 3–7 from each other roll.
This is fewer than planned, because reading each sheet carefully is slow. The labels are in
`data/passports/handcheck_notes.txt`, and `compare_methods.py` produces `handcheck.csv` and
`method_comparison.csv` from them. A field counts as correct if a census search would match it; a one-letter
surname change counts as wrong.

Per field (VLM n = applications where the field is present on the form):

| field | n (VLM) | VLM correct | n (tess) | tesseract correct |
|---|---|---|---|---|
| age | 32 | 94% | 21 | 81% |
| birth_date | 33 | 91% | 22 | 0% |
| birth_place | 33 | 100% | 22 | 5% |
| complexion | 33 | 100% | 22 | 5% |
| eyes | 33 | 100% | 22 | 0% |
| father_birthplace | 28 | 86% | 19 | 0% |
| father_name | 27 | 81% | 19 | 0% |
| form_type | 33 | 100% | 22 | 68% |
| given_names | 33 | 88% | 22 | 0% |
| hair | 33 | 100% | 22 | 5% |
| occupation | 28 | 79% | 18 | 17% |
| residence_city | 33 | 97% | 22 | 0% |
| residence_state | 33 | 97% | 22 | 9% |
| stature | 33 | 94% | 22 | 0% |
| surname | 33 | 88% | 22 | 0% |

By roll (field-level, all checked fields):

| roll | n | VLM | n tess | tess |
|---|---|---|---|---|
| 1200 | 279 | 94% | 236 | 13% |
| 1975 | 30 | 90% | 15 | 13% |
| 2540 | 30 | 97% | 0 | - |
| 330 | 98 | 93% | 56 | 11% |
| 540 | 41 | 90% | 12 | 8% |

By form type:

| form | n | VLM | n tess | tess |
|---|---|---|---|---|
| derivative | 58 | 86% | 28 | 11% |
| native | 247 | 93% | 189 | 15% |
| naturalized | 173 | 96% | 102 | 9% |

Summary by form type: native 93%, naturalized 96%, derivative 86%. The derivative rate is low because the
"father" line names the husband.

**VLM versus tesseract.** Tesseract with layout regexes ran on the same 22 applications as the VLM. It is
**unusable** on these scans:

- It gets 0–9% of the name, date and place fields, including the **typed** 1916 consular forms. Stamps, form
  rules, the binding curve and interleaved handwriting break its reading order.
- It got age (81%) and form type (68%), so it can help to classify pages.
- The VLM was used for the whole pilot.
- A hybrid is not worth building. The VLM is cheap and also does the page classification.

**VLM failure modes seen:**

- `occupation` is filled from the trip purpose when the occupation line is blank (`Shipping Business`,
  `Commercial Business`). The prompt was tightened after roll 1200.
- `father_name` and `father_birthplace` are the husband's on wives' forms. This is fixed with `relative_type`.
- Handwritten digits are misread: birth day 15 read as 12, 3 read as 10, 1858 read as 1888, age 54 read as 27,
  stature 6 ft read as 5 ft.
- Spelling drift in handwritten surnames: Sutro read as "Sutas", Crean as "Creen", Edmund as "Edmunds". Typed
  names are almost always right.
- On consular forms (1916–18), domicile and present residence abroad get mixed up.
- The VLM's own `confidence` is almost always ≥0.9 and tells nothing (fewer than 1% of rows are below 0.8).
- `name_on_desc_page` versus surname is a weak cross-check. It often picks up the identifying witness's name.

**By year:**

- **1916:** typed consular forms are easy. Handwritten domestic forms read as well as later years. The 1916
  pages are faint (191 blank-looking halves, so more were classified "blank" or "target").
- **1918:** many consular forms and covered pages; "page 1 seen twice" happened 33 times; 72% of certificate
  numbers were read.
- **1920–24:** standard 1919/1922 editions, mostly handwritten; best pairing.
- **1924:** the most multi-person photos (26% of applications).

## 5. Cost, time, storage

- **VLM:** google/gemini-3.1-flash-lite, about 1,550 input and 160–250 output tokens per half-page.
  - Each call is about $0.0006–0.0008, with about 2 s latency (8 parallel calls).
  - The pilot used 8,265 calls (including re-runs after prompt fixes) for $5.22, which is **about $0.0028 an
    application** and $0.0013 a frame.
  - `google/gemini-2.5-flash-lite` costs about ¼ as much (about $0.00016 a call) with similar output on the test
    pages. It was not hand-checked.
- **Time:**
  - Download cycle is 1.64 s a frame (polite gap; the transfer itself is 0.33–0.42 s).
  - Local processing is 0.8–1.6 s a frame on 2 cores at nice 19 (multi-scale detection about 1 s, the rest is
    JPEG decode and resize). Tesseract would add 4–10 s a frame.
  - Processing keeps up with the download, so a roll takes about 25 minutes per downloader.
- **Storage per roll:**
  - raw frames 4.8–7.1 GB (avg 6.6 MB a frame)
  - half-page JPEGs 0.8–1.2 GB (about 545 KB each)
  - face crops 31–49 MB

**Extrapolation** (from `pilot_stats.py`; ~2.1M frames is the approximate size of M1490 for 1915–Mar 1925):


- applications ≈ 941,501 (at 0.45 per frame)
- download time with 1 polite downloader(s) at 1.64 s/request: 40 days
- download time with 3 polite downloader(s) at 1.64 s/request: 13 days
- raw bytes passing through: 13.9 TB (the size of keeping raw tars)
- HF storage: half-page images 2.31 TB, face crops 107 GB
- VLM cost (this model, every non-blank half-page): $2,629
- local CPU per frame 1.21 s -> 29 core-days


## 6. Recommendation for the full run

1. **Go, with the VLM pipeline as built** (multi-scale detection, `covered` and `relative_type` prompt,
   appearance-based duplicate drop, left-page demotion).
2. **The download is the bottleneck.**
   - At 1 request / 1.6 s it takes about 40 days; with 3 polite parallel downloaders, about 13 days.
   - Ask NARA (the owner has emailed them) whether bulk access is possible: the AWS open-data export of the
     catalog has metadata, but are images also on S3?
   - Run at most 3 downloaders and watch for 429s. None were seen at 1 downloader.
3. **Storage.**
   - Raw frames for 1915–25 are about 14 TB. That is too much for this HF dataset's best-effort public quota
     (about 5 TB), so decide before the full run whether raw frames are kept. The URL pattern makes them
     re-downloadable.
   - Half-page JPEGs at 1600 px q85 come to about 2.3 TB. Cut this to about 1 TB with q70 or 1200 px. 1200 px is
     probably still enough for the VLM, but test it first.
   - Face crops are about 100 GB.
4. **Cost.**
   - VLM, every half-page: about $2,600–2,800 with flash-lite 3.1, or about $700 with 2.5-flash-lite.
   - A cheap page classifier (or tesseract keywords) that skips attachment pages, about 40% of halves, would cut
     this by roughly a third.
5. **Before scaling, fix these:**
   - a second-chance face detector for dark or side-lit photos (or a crop-and-retry on the description page's
     photo box)
   - re-run 1200 and 330 with the final prompt, if they are kept
   - a check that matches certificate numbers to applications and lists gaps
   - a larger field hand check of about 200 applications, to get per-field error rates by year
   - a dedupe of repeat applicants across rolls

## 7. Data locations

- **GitHub** (branch `claude/inspiring-pascal-psng8u`):
  - `data/passports/pilot_applications.csv`, `pilot_faces.csv`, `pilot_roll_stats.json`, `pilot_stats.md`
  - `handcheck_notes.txt`, `handcheck.csv`, `facecheck_notes.csv`, `method_comparison.csv`
  - per roll in `data/passports/rolls/`:
    - `RRRR_halves.jsonl.gz`: every half-page with its VLM output, token usage and tesseract text
    - `RRRR_faces.jsonl.gz`, `RRRR_facehash.json.gz`, `RRRR_timing.jsonl.gz`
    - `RRRR_download_manifest.jsonl.gz`, `RRRR_summary.json`, `RRRR_rawtar.json`
  - processing logs in `data/passports/logs/`.
- **HF dataset** `captgouda24/newspaper-ads-data` (public):
  - `passports/pilot/roll_RRRR/pages/*.jpg` (half-pages ≤1600 px)
  - `passports/pilot/roll_RRRR/faces/*.jpg` (crops)
  - `passports/pilot/raw/M1490-RRRR.tar` (raw frames).
- **Raw frames.**
  - The brief said to delete raw frames after processing, and that is what happened for rolls **1200 and 330
    (all frames) and 540 (frames 1–555)** before the owner's rule change. They can be fetched again from the URL
    pattern:
    `https://catalog.archives.gov/medialz/dc-metro/rg-064/301671960/M1490/M1490-RRRR/M1490-RRRR-NNNN.jpg`.
  - Kept and uploaded as tars: roll 540 frames 556–782, and rolls 1975 and 2540 in full.
- **Licence:** US federal records (NARA), public domain.
