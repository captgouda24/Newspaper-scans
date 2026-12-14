# Accuracy of the Codex and Gemini lanes on market_local (2026-12-14)

The question (owner): how accurate are the non-Claude lanes (Codex GPT-6.1 Terra xhigh and GPT-6.1 Sol medium,
Gemini 4 Neon), and what needs correcting? The audit uses only readings that already exist: every issue a non-Claude
lane read that Claude read again, blind (`<id>_R`: check re-reads, rescues, replicates). Data: queue-state at
fb7d753f743 (256,657 market_local done records, 208,559 first readings).

## Short answer

- **The model reads well; the lanes close too many issues unseen.**
  - Codex and Gemini lanes run where there is no `claude` CLI, so the Haiku page screen never runs. An issue whose OCR
    keyword locator finds no candidate region is closed empty without anyone looking at a page image ("0 regions:
    nothing to read (feeder)"). That is 25,303 of the lanes' 42,247 empty closes.
  - In Claude's blind check re-reads, **Claude found a local report in 17.8% (95% CI 16.7–19.0) of GPT-6.1 Terra's
    empty closes**, and in 14.2% (12.7–15.8) of its OCR-only closes of English papers. For Claude lanes' screened
    closes the rate is **0.9% (0.5–1.6)**.
  - **Foreign-language papers are the worst case.** Of the non-Claude lanes' OCR-only closes of papers whose LoC
    record lists a language other than English (mostly German, Danish and Norwegian), **52% (48–56)** have a local
    report. The locator's commodity words are English, and on a
    Claude machine such papers skip the locator and are screened by Haiku on every page; that path does not exist
    on a Codex machine.
- **On issues both read, row accuracy is as good as Claude against Claude.**
  - Where both readings have local rows: GPT-6.1 Terra recall 88.9%, precision 86.4%, price agreement 92.1%.
  - Claude first reading against a Claude replicate: 79.1%, 80.0%, 92.5%.
  - No reading needs to be superseded for row accuracy.
- **Corrections made:**
  - 9,057 rescue re-reads queued for the non-Claude empty closes not yet covered. Expected yield is about 1,160
    issues with a local report.
  - `queue.py` now queues the rescue itself when a non-Claude lane finishes such an issue (`unscreened_rescue`), so the
    pool stops refilling.
  - The dataset build lets a Claude check re-read that found local rows replace an empty first reading (1,164 issues
    regain a local report).

## 1. What existed before

- **13-issue reference set** (`scripts/models/market_local_test.py`, notes/codex_single.md, notes/optimization.md
  section 6). Rows matched out of 225:
  - Terra xhigh 213, 213, 214;
  - Sol medium 207;
  - GPT-6.2 Astra 214;
  - Gemini 4 Neon 186, mostly one St. Joseph "distant" call;
  - GPT-6.2 Sol xhigh 178 (models_tested.md).
  These are issues known to hold a report: the set measures reading, not finding.
- **Check re-reads** (`queue.py trial_check`, `checks/` on queue-state). They cover every model's first 40 readings,
  then 1 in 8 by task-id hash, so they are a random sample of all of a model's readings:
  - Terra 5,383;
  - Sol 2,324;
  - Gemini 883;
  - Astra 4.
  `scripts/models/compare_checks.py` compares their rows. Nothing summarised the empty closes.
- **notes/screen_misses.md section 8** gave rescue rates for OCR-only Codex closes by state (2–6%, Kansas 14%). With the
  re-reads finished since, and the place check applied, the rates are higher (section 2).

## 2. False negatives: issues closed with no local report

**Method.**
- Take every first reading with no local report (`queue.py _facts_of`: no non-distant report with rows that passes the
  place check), then its Claude second reading `<id>_R`.
- Count the share where Claude's reading has a local report.
- **Checks** are the unbiased sample: picked by hash, whatever the content. **Rescues** came from requeue lists that
  targeted unscreened closes, mostly in focus states. They are reported separately.
- CIs are Wilson 95%.

**All empty closes, check re-reads:**

| first reading by | empty first readings | checked by Claude | Claude found a local report |
|---|---|---|---|
| GPT-6.1 Terra xhigh | 28,271 | 4,248 | **17.8% (16.7–19.0)** |
| GPT-6.1 Sol medium | 9,004 | 1,630 | 7.4% (6.2–8.8) |
| Gemini 4 Neon | 4,971 | 843 | 6.8% (5.3–8.7) |
| non-Claude pooled | 42,247 | 6,722 | 13.9% (13.1–14.7) |
| Claude lanes (replicates, every 20th) | 97,375 | 4,421 | 6.1% (5.4–6.8) |

**By close class, check re-reads** (rescues in brackets where there are 100 or more):

| lane | class | n | Claude found local | 95% CI |
|---|---|---|---|---|
| Terra | OCR-only close, English paper | 1,967 | **14.2%** | 12.7–15.8 (rescues 16.9%, n 1,994) |
| Terra | OCR-only close, foreign-language paper | 481 | **61.7%** | 57.3–66.0 (rescues 70.6%, n 678) |
| Terra | read OCR regions, no screen, found nothing | 1,800 | 10.0% | 8.7–11.5 (rescues 11.0%) |
| Sol | OCR-only close, English | 533 | 8.1% | 6.0–10.7 (rescues 20.8%) |
| Sol | OCR-only close, foreign | 98 | 33.7% | 25.1–43.5 (rescues 70.5%) |
| Sol | read, no screen, nothing | 970 | 4.5% | 3.4–6.0 (rescues 12.7%) |
| Gemini | OCR-only close, English | 434 | 6.5% | 4.5–9.2 (rescues 8.3%) |
| Gemini | OCR-only close, foreign | 79 | 16.5% | 9.9–26.1 |
| Gemini | read, no screen, nothing | 330 | 4.8% | 3.0–7.7 |
| Claude | **screened on every page, closed empty** | 1,310 | **0.9%** | 0.5–1.6 |
| Claude | screened, read, nothing | 1,269 | 4.2% | 3.2–5.4 |
| Claude | read, no full screen, nothing | 1,016 | 9.8% | 8.2–11.8 |
| Claude | OCR-only close (screen failed or absent) | 67 | 19.4% | 11.7–30.4 |

- **No non-Claude lane ever had a screened close.** Every non-Claude first reading is either an OCR-only close or a read
  of the OCR's regions.
- The class drives the rate, not the model. On the same unscreened inputs, Terra's "read, nothing" rate (10.0%)
  equals Claude's own unscreened reads (9.8%).
- Terra's higher overall rate comes from its mix: more OCR-only closes, in the 1870s–1900s, and many foreign-language
  papers.

**By state** (checks; non-Claude lanes against Claude lanes, states with 40 or more checked):

| state | non-Claude | Claude lanes |
|---|---|---|
| Iowa | 15.0% (13.0–17.1), n 1,177 | 8.8%, n 501 |
| Kansas | 6.4% (5.3–7.8), n 1,505 | 6.3%, n 694 |
| Michigan | 8.5% (6.6–10.8), n 686 | 8.5%, n 433 |
| Missouri | 29.7% (19.9–41.8), n 64 | 8.9%, n 203 |
| Nebraska | 18.4% (16.2–20.8), n 1,093 | 3.0%, n 957 |
| Ohio | 20.2% (17.6–23.1), n 836 | 12.5%, n 456 |
| Pennsylvania | 20.7% (13.5–30.4), n 87 | 9.1%, n 44 |
| South Carolina | 36.4% (27.6–46.2), n 99 | — |
| Tennessee | 25.4% (16.7–36.6), n 71 | — |
| West Virginia | 19.2% (12.6–28.0), n 99 | 2.0%, n 49 |
| Illinois / Kentucky / Vermont | 27% / 26% / 22% (n 42–54) | — |

**By decade** (checks):

| decade | non-Claude | Claude lanes |
|---|---|---|
| 1860s | 32% (18–51), n 28 | 5.2%, n 97 |
| 1870s | 20.7% (18.6–23.0), n 1,283 | 11.4%, n 341 |
| 1880s | 14.0% (11.8–16.5), n 821 | 10.5%, n 714 |
| 1890s | 7.8% (6.5–9.3), n 1,445 | 4.7%, n 948 |
| 1900s | 16.2% (14.5–18.1), n 1,567 | 4.6%, n 997 |
| 1910s | 12.2% (10.5–14.1), n 1,247 | 4.3%, n 864 |
| 1920s | 6.5% (4.2–9.9), n 294 | 4.5%, n 179 |

- The 1900s peak is mostly foreign-language papers (Iowa, Ohio, Nebraska German and Danish weeklies).
- In the 576 checked Terra OCR-only closes where Claude found a local report, 633 of its 795 non-distant reports with
  rows are in the paper's own town. The median issue has 16 rows, so these are full market columns, not one-line
  items. Examples: "Wöchentlicher Marktbericht",
  "Marktberichte. Für den Großverkauf" (Dubuque), "Markedsberetning. Decorah Noteringer", "BELFAST PRICE CURRENT".

## 3. Row accuracy on issues both read

- **Pairs:** a non-Claude first reading and Claude's check re-read of the same issue. Both are market_local/v2.
- **Rows compared:** the rows of reports not marked distant whose place passes the place check (own, local, nearby).
- **Matching:** rows are matched greedily, in this order:
  1. same commodity, grade and price;
  2. then same commodity and grade;
  3. then same commodity and price.
  Text is normalised as `market_local_test.rows_of` does.

| first reading | pairs | both have rows | recall (of Claude rows) | precision | price agrees (matched rows) | unit agrees | buying/selling flipped |
|---|---|---|---|---|---|---|---|
| GPT-6.1 Terra xhigh | 2,580 | 1,676 | **88.9%** | **86.4%** | 92.1% | 80.1% | 22 of 11,410 |
| Gemini 4 Neon | 171 | 104 | 89.4% | 94.3% | 97.0% | 85.1% | 0 of 667 |
| GPT-6.1 Sol medium (all schemas) | 1,060 | 874 | 84.9% | 87.4% | 91.4% | 77.4% | 46 of 5,936 |
| **Claude first vs Claude replicate** | 2,387 | 2,055 | 79.1% | 80.0% | 92.5% | 70.6% | 19 of 8,363 |

- Recall and precision are on issues where both readings have local rows. Sol's readings are mostly market_local/v1,
  so its row is on all rows.
- With the issues where only one reading has rows included, Terra's recall falls to 66% (2,580 pairs). That drop is
  the false negatives of section 2, not row errors.
- **Report dates:** date_text agrees on 73.5% of Terra's matched rows, against 74.0% for Claude against Claude.
- **Issues where the model found local rows and Claude none:** Terra 5.2%, Claude against Claude 7.8%.

## 4. Systematic problems

1. **No image screen on non-Claude machines (material).** See section 2. Every OCR-negative issue was closed unseen,
   and every read saw only the OCR's regions.
2. **Foreign-language papers (material).**
   - The OCR locator searches English words; the Fraktur OCR is poor.
   - The feeder's foreign-language path (`feeder.screen_filter`) runs only where Haiku is available.
   - Non-Claude lanes closed 4,548 such issues OCR-only. Claude finds a local report in about half (checks 52%,
     rescues 71%).
3. **Wrong place: no lane-specific problem.**
   - Rows of big-exchange reports not marked distant ("terminal" places: Pittsburgh, Cincinnati, Louisville,
     Indianapolis): Terra first readings 15.2% of rows, Gemini 24.4%.
   - Claude's own first readings on replicate pairs: 17.3%. Claude's re-reads: 7–10%.
   - This is a first-reading pattern, not a Codex one. The place check (`_facts_of`) and the dataset's place_tier
     already keep these rows out of "local".
4. **Units, side, year-ago lists: no problem.**
   - Units agree more often than Claude against Claude.
   - Buying and selling flips: 0.2%.
   - Terra transcribed no "years ago" rows where Claude transcribed 11 (of 51,325). The dataset flags such rows
     (`flag_years_ago_reprint`) in any case.
5. **Check re-reads that found what the first reading missed were not used (fixed).**
   - The panel used only rescues to replace a first reading.
   - So 920 issues closed empty by non-Claude lanes, and 244 Claude issues, kept "no local report" in the dataset
     although Claude's check re-read had transcribed the column (`superseding_rereads` before and after the change;
     934 and 268 with section 2's place check).

## 5. Corrections

### Queued: 9,057 rescue re-reads (queue-state)

- **Which:**
  - first readings by non-Claude lanes with no local report (any non-distant report counts) and no Haiku screen of
    every page;
  - left out: any issue on another `requeue_*.txt` list, in `checks/`, or whose `<id>_R` was already a task, claimed
    or done.
- **List:** `data/markets/rescreen/requeue_codex_unscreened.txt` (id, state, class, lane model).
- **How:** `crop_requeue.plan` / `make_rescue`, pushed with `queue.push_change` in chunks of 2,500. The push-time check
  skipped none.

| class | issues | expected with a local report (check rates) |
|---|---|---|
| OCR-only close, English | 5,453 | ~700 |
| OCR-only close, foreign-language | 341 | ~170 |
| read unscreened, nothing found, English | 3,109 | ~270 |
| read unscreened, nothing found, foreign | 128 | ~23 |
| other | 26 | ~1 |
| **total** | **9,057** | **~1,160 (13%)** |

- Largest states: Nebraska 1,612, South Carolina 621, West Virginia 594, Pennsylvania 511, Louisiana 363,
  Illinois 351. The focus states other than Nebraska were mostly covered by the 23,689 + 1,247 queued earlier today.
- **Cost:** the measured cost of earlier rescues of the same classes is $0.034 (OCR-only) and $0.030 (read-empty) per
  issue: Haiku screen on every page, plus a read for the 28–32% the screen flags. About 50,000 pages. In total about
  **$290 API-equivalent, 0.26 Ultra-weeks** (at 35,000 market issues an Ultra-week).
- **queue-state commits:**
  - 24090f7308f: 2,500 (all 469 foreign-language, 2,031 English OCR-only);
  - b9fd075c756: 2,500 English OCR-only;
  - 0d93aff585f: 922 English OCR-only, 1,578 read-unscreened;
  - 0e464fcc131: 1,531 read-unscreened, 26 other.

### The leak: `scripts/queue.py unscreened_rescue`

- **Options considered:**
  - The Haiku screen on Codex machines: it needs a Claude login, which those volunteers do not have.
  - The Codex model looking at page images: untested accuracy, and about 30 images an issue on the volunteer's plan.
  - **Chosen:** route the issue to a Claude screen. The issue is finished as before, and in the same commit queue.py
    makes `<id>_R` a ready rescue (`"reread": "rescue"`, the first reading's priority), as `trial_check` does for
    checks.
- **Conditions for a rescue:** a market_local first reading by a non-Claude `--who`, with no local report, whose
  regions.json has no Haiku screen of every page, that is not picked for a check, and whose `<id>_R` does not exist.
- **What happens next:**
  - Non-Claude models never claim `_R` (`no_rereads`), so the rescue goes to a Claude feeder, which screens every page.
  - In the panel the rescue replaces the first reading when it finds rows (`commodities.superseding_rereads`).
- **Robustness:**
  - It runs in `queue.py done` / `done-many`, the one path every lane, solo chat and feeder uses to finish an issue.
  - It needs nothing installed on the volunteer's machine.
  - It does not depend on the feeder version: the rescue comes with the queue code a lane runs after self-update.
- **Switch:** `QUEUE_UNSCREENED_RESCUE=0` turns it off.
- **Cost going forward:**
  - Non-Claude lanes finished 2,100–12,000 such empty issues a day between 2026-12-07 and 12-13 (mean about
    5,600).
  - At $0.032 each that is about $180 a day, or about 1.1 Ultra-weeks a week at that pace. About 13% of these issues
    are expected to hold a local report.
  - Codex lanes still do every OCR-positive read, which is most of the reading cost.
- **Test:** `scripts/tests/test_unscreened_rescue.py`.

### Dataset: a check re-read with rows replaces an empty first reading

`scripts/markets/commodities.py superseding_rereads`:
- A check re-read (`"reread": "check"`) still never replaces a first reading that has local rows.
- It now replaces a first reading with **no** local rows when it has some. That covers 920 non-Claude and 244 Claude
  issues today, and every future check of an OCR-only close.
- In coverage.parquet these issues show as `reading_used = rescue_reread`. Model clearance (`compare_checks.py`)
  still compares the raw readings.
