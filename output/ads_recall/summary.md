# How many ads does Newspaper Navigator miss? (60-page audit, 2026-12-05)

## Question
Ad locations come from the Newspaper Navigator (NN) release on Hugging Face
([davanstrien/newspaper_navigator](https://huggingface.co/datasets/davanstrien/newspaper_navigator), `{year}_ads.jsonl.gz`),
filtered to our papers in `ads/nn_candidates/` on
[captgouda24/newspaper-ads-data](https://huggingface.co/datasets/captgouda24/newspaper-ads-data) (private).
That release keeps only boxes with detector score >= 0.9 (lowest score in our files: 0.9007).
How many ads are missing, and can they be recovered?

## Sample and method
- **Pages.** `scripts/ads/recall/01_sample_pages.py` (seed 20261206). For each year (1900, 1905, 1910, 1915, 1920, 1922):
  8 pages with at least one NN box, each from a different paper drawn at random, plus 2 pages with **zero** NN boxes (12 in total).
  The zero pages are reel-sequence gaps inside an issue of another paper (a page between two NN pages of the same issue).
  Five sampled pages returned 404 from the IIIF server. Each was replaced by a reserve page of the same year and kind
  (seed 20261207; see `audit_pages.csv`, column `replaced_page_id`).
  The result is 60 pages from 49 papers (papers can repeat across years).
- **Images.** Full pages from `tile.loc.gov` IIIF (`{iiif_base}/full/!3000,3000/0/default.jpg`) at about 1 request/s
  (`02_fetch_pages.py`). The images are not stored because the script re-fetches them.
- **Hand labels** (`hand_boxes.csv`, 563 ads). One annotator (Claude) read each page at 1600 px with a page-fraction grid
  (`03_view.py`) and boxed every advertisement. The boxes are approximate, typically within ±0.01–0.02 of page width or height.
  Each ad has a type:
  `display` (355), `card` (63; small professional or business cards and one-liners), `classified` (39; one block per contiguous
  column of classifieds, business notices, candidate cards or professional-card columns), `legal` (37; paid legal notices, bank statements, ordinances)
  and `reading_notice` (69; advertising "readers" set like news text, such as patent-medicine puffs and "adv." locals).
  "Core" ads means display + card + classified (457).
  Five ads were added after checking the detectors' unmatched boxes; they are marked "missed in first pass".
  Three pages have no ads at all: two front pages and one news page.
- **Matching** (`05_match.py`). An ad counts as *found* by a box if its centre lies in the box and the box covers at least 50% of its area.
  One large box can therefore find several ads. The strict variant requires IoU >= 0.5 with one box.
  A detector box is a *false positive* if less than 30% of its area lies inside hand-labelled ads.
- **American Stories layout model.** `layout_model_new.onnx` (YOLOv8, 1280x1280, classes include `cartoon_or_advertisement`) comes from the
  [American Stories model Dropbox](https://www.dropbox.com/sh/sfaf1nmuji9yhu6/AAAj1UGrPmCWFJUiTSP41ihpa), linked from
  [dell-research-harvard/AmericanStories](https://github.com/dell-research-harvard/AmericanStories). The whole Dropbox folder zip is 879 MB,
  and only the layout model (104 MB, sha256 `045b2e55...`) is used. It runs with onnxruntime on CPU (`04_run_as_layout.py`) and uses the
  repo's preprocessing and NMS (letterbox 1280, conf 0.01, IoU 0.1, class-agnostic).
  A mirror copy is at `models/american_stories/layout_model_new.onnx` on the HF dataset above.

## Results

### NN recall (share of hand-labelled ads found by an NN box)
| | all ads (563) | core ads (457) | core, pages with NN boxes (418) |
|---|---|---|---|
| NN (score >= 0.9) | **45%** | **55%** | 60% |
| NN, strict IoU >= 0.5 | 39% | 47% | - |

By year:

| year | n (all) | NN all | NN core | AS (>=0.10) all | AS core | NN or AS, all | NN or AS, core |
|---|---|---|---|---|---|---|---|
| 1900 | 146 | 19% | 23% | 58% | 70% | 63% | 75% |
| 1905 | 96 | 39% | 60% | 47% | 71% | 52% | 79% |
| 1910 | 98 | 56% | 70% | 60% | 73% | 67% | 82% |
| 1915 | 56 | 70% | 73% | 86% | 90% | 88% | 90% |
| 1920 | 86 | 58% | 66% | 58% | 66% | 65% | 74% |
| 1922 | 81 | 57% | 65% | 62% | 72% | 72% | 83% |
| **all** | 563 | **45%** | **55%** | **60%** | **73%** | **66%** | **79%** |

By ad type (all years): display 63% (AS 81%, union 87%), card 40% (AS 60%), classified 13% (AS 18%),
legal 5% (AS 8%), reading notices 1% (AS 3%).

By ad size (share of page area): <0.5%: 30%; 0.5-2%: 34%; 2-8%: 56%; >=8%: 57%. For AS the same bins give 52%, 57%, 65% and 60%.
Small ads are where NN loses most.

**Zero-NN pages.** The 12 sampled pages without any NN box held 50 ads (39 core); 3 of them (two front pages and one news page) have no ads. Four are full-page ads:
the Rotary Club of Wilson, the M.W.G. Star Store sale, the Herald Book Store and the Pieper Company Ford giveaway.
Five more pages carry ordinary display ads. So pages absent from the candidates file are not ad-free, and the candidates file
cannot serve as the page list for "every ad". These 12 pages are over-represented in the sample relative to the population;
on NN pages alone, NN core recall is 60%.

### What NN misses
- **Old, dense pages.** In 1900, NN finds 19% of ads.
- **Small ads and cards.** Ads under 2% of the page are found 30-34% of the time.
- **Text-like ads.** Patent-medicine testimonials set as articles (Peruna, Doan's, Tanlac), railroad timetables and column ads.
- **Almost all classified columns, legal notices and reading notices.**
- **Many full-page ads.**

### Box quality
- **NN.** Precision is high: 3 of 241 boxes (1%) are not ads, and two of those are serial-fiction headers.
  18 boxes (7%) merge 2 or more ads; 50 found ads are found only inside such multi-ad boxes.
  19 ads are cut, meaning split across boxes or only partly covered.
- **AS (score >= 0.10).** 415 boxes; 17 are not ads. Most of those are illustrations, cartoons and serial or department headers,
  because the class is "cartoon_or_advertisement". 21 boxes merge ads and 52 ads are cut, so AS splits big ads into parts more often than NN does.
  Recall is flat across thresholds: 60% at 0.05, 60% at 0.10, 59% at 0.25 and 56% at 0.50.

## Recovery options
1. **AS layout model: works and is free.** It runs on CPU at **3.1 CPU-seconds per page** (0.83 s wall with 4 threads) on this machine
   (`as_layout_run.log`). Alone it beats NN (60% vs 45% of all ads; 73% vs 55% core). The union of NN and AS reaches 66% (all) and 79% (core),
   and 87% of display ads.
   It does not recover classified columns, legal notices or reading notices: it labels them as `article`. Those need a text rule,
   for example OCR keywords such as "FOR SALE", "WANTED", "NOTICE", "adv." or prices, applied to AS `article` boxes or to CA OCR.
2. **Unfiltered NN release: not available.** The NN pipeline saved predictions above 0.05, but the public per-page JSON kept boxes >= 0.5
   ([paper, arXiv 2005.01583](https://arxiv.org/abs/2005.01583), Table 3: 64.2M ads at >= 0.9, 94.8M at >= 0.7, 117M at >= 0.5).
   The host `news-navigator.labs.loc.gov` now redirects every path (`/data/...`, `/prepackaged/...`, `/model_weights/...`) to
   [labs.loc.gov/work/experiments/newspaper-navigator](https://labs.loc.gov/work/experiments/newspaper-navigator/), which has no download.
   web.archive.org could not be reached from this environment.
   The HF mirrors hold only the >= 0.9 prepackaged files ([davanstrien/newspaper_navigator](https://huggingface.co/datasets/davanstrien/newspaper_navigator))
   or non-ad classes ([biglam/newspaper-navigator](https://huggingface.co/datasets/biglam/newspaper-navigator), 2.8 GB, no ads).
   Size unknown; nothing downloaded. The NN model weights were linked at the same dead host
   ([repo README](https://github.com/LibraryOfCongress/newspaper-navigator)).
3. **Cost of running AS on all candidate pages.** The candidate files cover 53,277 issues with 416,969 pages that have NN boxes,
   and 472,287 pages lie between the first and last NN page of each issue. Counting first and last pages without NN boxes,
   the papers' issues in the 6 years hold about **0.5 million pages**.
   - **Compute:** 0.5M x 3.1 CPU-s = about 430 CPU-hours, about 4.5 days on this 4-core container or about 1 day on 16 cores. Pages run independently.
   - **Images:** each page is fetched from IIIF at `!1280,1280`, which is all the model uses. Measured cost is about 0.9 s and 280 KB per page,
     so the job needs about 140 GB of transfer, read and discarded.
   - **Bottleneck:** at 1 request/s, fetching takes about **5.8 days** and is slower than compute.

## Files
- `sample_pages.csv`: the sample, including reserves. `audit_pages.csv`: the 60 audited pages.
- `nn_boxes.csv`: every NN box on the sampled pages. `as_layout_detections.csv`: every AS detection, all classes, score > 0.01.
- `hand_boxes.csv`: hand-labelled ads. `match_table.csv`: one row per hand-labelled ad with found, IoU, cut and merged flags per detector.
- `detector_boxes_eval.csv`: one row per detector box with its false-positive and merge flags. `recall_tables.csv`: all recall breakdowns.
- Scripts: `scripts/ads/recall/01_sample_pages.py`, `02_fetch_pages.py`, `03_view.py`, `04_run_as_layout.py` and `05_match.py`.

## Caveats
- There is one annotator and the boxes are approximate. The "found" rule (centre in box, 50% coverage) tolerates loose boxes,
  but borderline cases on large framed ads can go either way. For example, AS boxes the inner frame of the Herald Book Store page (49% coverage).
- n = 60 pages, so the year cells hold 54-146 ads each. Treat year differences under about 10 points as noise.
- Ads cluster within pages, so the effective sample size is closer to the number of pages than the number of ads.
