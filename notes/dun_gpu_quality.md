# Dun GPU-pipeline release: quality check and scale-up verdict (2026-12-12)

What was checked: the Hugging Face dataset `captgouda24/r-g-dun` (firm listings of the January 1913 and January 1920 Dun
Reference Books, read by the collaborator's small-model GPU pipeline, packager 7, uploaded 2026-12-12). Question from
the owner: is the quality good, and can we now run the pipeline on all Dun editions?

Evidence files are in `data/dun_qa/` (this branch, `claude/dun-qa`); the machine checks are reproducible with
`scripts/dun_qa/checks.py`, the comparison with the Claude labels with `scripts/dun_qa/cmp_claude.py`.

## Verdict

**Reading quality: yes, good enough to scale. Town assignment: not yet. Fix the packaging rules first, then scale
edition by edition, not all at once.**

- Firm names, lines of trade and rating codes are read very well. Rating codes are right on about 99.8% of rows,
  names on about 98-99%, trades on about 99%. Three independent checks agree: my hand check against the scans, the
  Claude Opus labels of 12 tasks, and the hand-adjudicated 1920 gold page.
- Towns are right for ordinary small towns (0 errors in 120 random rows). On city pages they fail systematically.
  Where a big city's listing starts or ends partway down a page, whole columns of city firms get the wrong town,
  often the name of a *real other town* (Salem firms filed under ESSEX and ROANOKE, Winston-Salem firms under WISE and
  WORTHVILLE). A lower-bound count of rows in such runs is about 1.5-2% per edition (20-30k rows per edition). They are
  concentrated in exactly the firms that matter most (city firms, larger ratings).
- Most of the fixes are packaging-only. The rows are rebuilt from the stored readings in about ten minutes
  (`package_tasks.py`, EDITIONS.md step 8), so fixing the rules costs no GPU time. Do that, re-package 1913 and 1920,
  re-run the checks below, and then start new editions.
- Scaling to all editions is a different question from scaling these two. The readers were fine-tuned on 1905, 1910
  and 1920 labels. 1920 needed fine-tuning: zero-shot, it read only 95.6-97% of full rows right. 19th-century editions
  have other layouts, other rating keys and other typefaces. Each new edition needs the EDITIONS.md loop (8 Claude-labelled
  tasks, held-out score) and the acceptance checks below before its output is trusted.

## 1. What the release claims (README)

- Two editions, from the LoC scans (collection `stbdandb`, public domain). 1913: `jan1913v179p1`, `p2`, 515 tasks,
  1,194,440 firm rows. 1920: `jan1920v207p1`, `p2`, 730 tasks, 1,793,726 rows. Released as CC0.
- Method: every page is cut into 15 strips (5 columns x 3 segments). Two fine-tuned small VLMs (a GLM-OCR model and an
  OvisOCR model, fine-tuned on Claude-transcribed pages) read each strip. Their lines are merged by rules and model
  confidence. The released GLM-OCR reads the running heads, which give the state and, inside a city, the city. Rows are
  built with the project's `scripts/dun/build_rows.py` and decoded with key `k1912`.
- Fields: the project's 24 `rows.csv` columns (edition, LoC id, image, side, column, segment, line, state, town, county,
  population, banking note, margin symbol, firm, trade, capital and credit codes, decoded worth and credit grade, notes,
  check flag, key, sources, running head), plus `task_id` and `credit_grade_rank`. `towns.parquet` has 122,510 town
  headings.
- The README's own check: 657 rows on 30 pages, compared by Claude Opus. It found capital codes wrong on 0.3%, credit
  0.5%, trade 0.9%, name 1.6%, town 2.4% (plus 1.1% misspelt). The README is candid: "Nobody has proofread this data",
  and it lists the city-edge town fault, misspelt towns and the unchecked margin symbols.
- Note: the dataset is **public** (`private=False` on HF), not private. I changed nothing on HF.

## 2. Schema and coverage

| | 1913 | 1920 |
|---|---|---|
| Tasks (done markers) | 515 (274 + 241) | 730 (410 + 320) |
| Tasks with no rows (maps, bank lists, legal text) | 44 | 61 |
| Page sides with rows | 1,749 | 2,494 |
| Rows per listing page side (median, 5-95%) | 704 (513-816) | 737 (572-852) |
| States | 36: IOWA (part) to WYOMING | 51: ALABAMA to WYOMING, Alaska, Hawaii, DC |
| Worker versions | 0.5.0, 0.5.1, 0.6.1 (all packager 7) | same |

- **Every task in the queue for these four volumes is done.** The done markers match the queue's task list exactly,
  with no gaps.
- **The January 1913 edition is incomplete at the source.** The LoC has only two parts (554 + 613 images; January 1912
  has 728 + 729). Part 1 starts in the middle of Iowa (running head "Roc—IOWA"), so Alabama through Indiana and Iowa
  A-R are not in LoC's 1913 at all. The 1913 file therefore covers 36 states, and Iowa only partly (8,815 rows; Iowa
  has 42,969 in 1920). This matters for any 1913-1920 panel. Check whether the missing part is at IA (University of
  Toronto copies are Canada editions) or under another LoC id.
- **Canada is not in the queue** for either edition: 1913 p2 images 489-613 and 1920 p2 images 643-777 are not
  tasks. If Canada is out of scope, nothing is lost. Otherwise it is about 260 more images.
- **Strips missing on full pages.** 1913 has 76 and 1920 has 57 column strips missing on pages that otherwise have
  more than 400 rows (18 and 15 page sides). That is at most about 0.3% of rows; worth a look per edition.
- `towns.parquet` agrees with the rows: summed firms match the row counts to within 30 per edition, and 16/10
  (task, town) pairs differ.

## 3. Field validity (whole files)

| Check (whole file) | 1913 | 1920 |
|---|---|---|
| Rating pair valid under k1912 (capital code; credit allowed for it; blanks allowed) | 99.75% | 98.96% |
| Rows with a *word* in the capital field (fields shifted one place right) | 859 (0.07%) | 12,432 (0.69%) |
| Strips where at least 20% of rows are shifted (whole strip probably shifted) | 45 strips, 1,208 rows | 438 strips, 33,240 rows |
| Rows in repetition loops (same row 4 or more times in a strip) | 173 | 592 |
| Rows on page sides with a wrong state (isolated state between other states) | 1,441 (0.12%) | 4,295 (0.24%) |
| Firm name empty | 91 | 176 |
| Line of trade empty | 8.0% | 10.2% |
| Capital / credit code empty | 22.9% / 24.2% | 24.1% / 24.1% |

Main faults found by these checks:

1. **Field shift in big-city listings (1920).** In the long surname runs of New York City, Chicago, Philadelphia and
   Boston, the readers often split the surname from the given name: firm `Goldberg`, trade `Jacob`, capital `W & R
   Baby Carriages`, credit `3`. 7,291 of the 12,432 shifted rows are in New York City and 2,489 in Chicago. Whole
   strips go this way. Some NYC page sides have only 72-78% valid rating pairs (p2 images 10, 27, 28, 60). This is
   easy to detect and repair in packaging: rejoin the surname and given name, then shift the remaining fields back.
2. **Wrong state from a misread running head.** For example, "(Fairbluff, N. O., P. O.)" became OHIO for a South
   Carolina page; "TERRE HAUTE, IND." became NORTH DAKOTA; "KANSAS CITY, MO." became KANSAS; "CHARLESTON, KANAWHA CO.,
   W. VA." became VIRGINIA. There are 3 such page sides in 1913 and 11 in 1920, each one a whole page of rows. The fix
   is to smooth the state over the page sequence: states come in alphabetical blocks.
3. **Non-firm lines.** State maps and county tables are read as firms: 1913 image 78 L (Louisiana parish table, 51
   rows, all invalid) and 93 R; 1920 image 12 R (24 copies of "Roscoe | Gaswell | Tarrell | Gulf"), 734 R ("74°" 74
   times), and p2 22 L ("Feinberg Japan" 64 times). Also front matter: the first 1920 row is "LOUIS, MO / Mechanics-Amer.
   Bank Building". `loop_strips.csv` lists them. They are small in number but easy to drop.
4. **Formatting is not uniform.** 1913 keeps the printed periods ("G. S.", "Gro.") and 1920 mostly drops them ("G S",
   "Gro"). Firm names in the Claude labels drop final periods where the GPU output keeps them. Normalise before any
   matching. New York City is one town in both editions; the borough (Manhattan and Bronx, Brooklyn, Queens) is only
   in the running head. Keep it as its own column.

## 4. Accuracy

### 4a. Hand check against the scans (this note)

I read 120 rows against the LoC scans at full resolution: 12 blocks of 10 consecutive rows, one per page side, drawn
at random (seed 20261212) from 6 strata along each edition. The pages were Kansas, Missouri, New York (Lestershire),
Ohio, Providence and Virginia in 1913, and Idaho, Maine, New Hampshire, New York City, Philadelphia and Providence in
1920. Rows and verdicts are in `data/dun_qa/handcheck_rows.csv` and the rates in `handcheck_summary.csv`.

| Field | Wrong / rows | Error rate (95% Wilson CI) | Character error rate |
|---|---|---|---|
| Firm name | 1 / 120 | 0.8% (0.2-4.6%) | 0.3% |
| Line of trade | 2 / 120 | 1.7% (0.5-5.9%) | 2.2% |
| Capital code | 1 / 120 | 0.8% (0.2-4.6%) | |
| Credit code | 1 / 120 | 0.8% (0.2-4.6%) | |
| Town | 0 / 120 | 0% (0-3.1%) | 0 |
| Whole row right | 118 / 120 | 1.7% wrong (0.5-5.9%) | |

1913 had 60 of 60 rows right in every field. The two 1920 errors:

- In New York City, a printed line ("Friedman Morris ... Corsets, Gloves & Hosiery K 4") was replaced by a
  field-shifted copy of a later line ("Friedman | Morris (Hoe Ave.) | Gro | L | 4"). This is the field-shift and
  duplication fault from section 3.
- "Sweater Coals" was read for "Sweater Coats".

Blocks of consecutive rows are clustered, so the CIs are a little optimistic. With 120 rows this check can rule out a
high error rate, but it cannot measure rates below about 1%. The two larger comparisons below can.

### 4b. Against the Claude Opus labels of the same tasks (about 32,000 rows)

The small-model branch (`origin/small-model-pipeline`, `output/smallmodel_test/dun/editions/`) holds Claude Opus
transcriptions of 4 tasks of 1913 and 8 of 1920. They were made under the project's worker brief and used to fine-tune
and score the readers. I aligned the published rows to them strip by strip (`claude_label_agreement.csv`). Agreement
ignores case and punctuation. Holdout tasks were not used for training.

| | rows | name | trade | capital | credit | town |
|---|---|---|---|---|---|---|
| 1913 holdout (2 tasks) | 4,840 | 98.97% | 99.55% | 99.94% | 99.90% | 96.1% |
| 1920 holdout (2 tasks) | 5,987 | 98.85% | 99.32% | 99.85% | 99.83% | 87.1% |
| 1920 training (6 tasks) | 15,084 | 99.11% | 99.36% | 99.91% | 99.84% | 66.6% |

The Claude labels are not gold either, especially for towns, so I looked at the six pages with the largest town
disagreements on the scans (`town_adjudication.csv`):

- The GPU rows were right on two of them, where the Claude labels carried a small town into a city band: California
  image 88 R (about 410 rows) and New Jersey 1913 image 373 L, apart from about 70 rows at the bottom of column 5.
- The GPU rows were wrong on the other four: Massachusetts 528 R (Salem), North Carolina p2 155 L (Winston-Salem),
  Virginia p2 547 R (Roanoke) and New York 820 R (Lowville). On these pages 120-570 rows each sit under a wrong town.

### 4c. Against the hand-adjudicated gold page (1920 image 317 L, columns 2-3, Indiana; `claude/dun`)

On the 290 gold rows, all row counts matched. Names were wrong on 7 (2.4%: Klepper/Klepfer, Kell/Keil, Morvi/Moryl,
"Win." for "Wm.", Grandstaff Royal/Boyd). Trades were wrong on 3-4 ("Furn & Land" for "Furn & Und"; "House Kurng").
One capital code was wrong (A for AA). Credit codes were 0 wrong and towns 0 wrong.

### 4d. What goes wrong with towns on city pages

The page layout causes this. A city listing that starts or ends partway down a page is printed in a horizontal band
across all five columns, under a full-width heading ("SALEM, ESSEX CO., MASS."). The small towns run in another band
above or below it. The pipeline cuts that heading into five column strips. The fine-tuned readers then:

- read the slices as separate towns: ESSEX from "Essex Co.", ROANOK / ROKE / ROANES from "ROANOKE", BARRE from
  "WILKES-BARRE", and county names such as LUZERNE, NORTHAMPTON and FAYETTE;
- or **invent a whole heading from their training data**. On the Salem page, column 1 has "ROANOKE | Roanoke | 6 J |
  48562", which is Roanoke, Virginia, a page the readers were trained on, with Salem's population. ROANOKE appears as a
  town in 1913 New York, Montana, West Virginia and Rhode Island, and in 1920 Massachusetts, Georgia, Arkansas and
  North Carolina. CHICAGO appears in South Carolina and Tennessee, BOSTON in Texas and Michigan, SIOUX CITY in
  Massachusetts.

On pages where the city band comes first, the top of each column inherits the last small town of the previous
column's lower band (Winston-Salem firms became WISE and WORTHVILLE). A merge bug also turns firm lines into headings:
a line read only by the second reader becomes a `T|` line. "Arthur Manufacturing Co. (not inc.)" thus became the town
of 122 Lowville firms. There are 454 lower-case "headings" in 1920 (6,632 rows), though most are only "TOWN County"
run together.

Lower-bound counts from two detectors (`checks.py`; lists in `suspect_town_headings.csv` and `band_carryover.csv`):

| | 1913 | 1920 |
|---|---|---|
| Rows under big town runs (30 or more rows) outside the alphabetical span of that page's own small towns | 11,891 (1.0%) | 13,219 (0.7%) |
| Rows at column tops that inherit the previous column's town although the firm names restart the alphabet | 7,336 (0.6%) | 15,643 (0.9%) |

Both detectors miss cases. The first counts only pages with 3 or more small headings, and the second only clear
alphabet restarts. A random check is blind to the problem because it hits whole pages at once. The README's figure of
2.4% wrong towns plus 1.1% misspelt, from a sample weighted toward town changes, fits all of this. My reading: **about
2-4% of rows have a wrong or misspelt town, mostly firms of cities and large towns.** That is enough to bias
anything by town size.

The "1918-24 heading problem" of the old Claude pipeline (`claude/dun`, step 4b town index) does not appear here for
small towns: they are read right. The weak point has moved to city headings.

## 5. Linkage 1913 to 1920

The 36 states in both editions, excluding partial Iowa, hold 1,185,625 rows in 1913 and 1,352,068 in 1920. Script:
`scripts/dun_qa/linkage.py`.

- 94.6% of 1913 rows are in a town (state + normalised name) that also appears in 1920.
- 34.3% of 1913 firms have an exact match on state + town + normalised firm name in 1920. Normalisation drops
  punctuation, "& Co.", "Bros." and parentheses, and unifies Wm/Chas/Jas/Geo. 31.6% are unique one-to-one matches.
- 42.6% match on name within the state (any town).
- Firms rated D+ or better (worth $50k or more): 52.5% exact match. Big-city firms: 45%. These rates are plausible
  for seven-year survival. Fuzzy names and the town fixes will raise them.

So linkage works with simple keys, but it inherits the town faults: a Salem firm filed under ESSEX does not link.
Fix the towns before building the panel. Then link on (state, town, name) with a fuzzy name score and the trade as a
tie-breaker.

## 6. What to fix before scaling (priority order)

All of 1-6 are in packaging (`build_rows.py` / `scripts/smallmodel/dun_towns.py`, `dun_heads.py`), so 1913 and 1920
can be re-packaged without re-reading.

1. **City bands.** Treat a town heading as a city band mark (not a town) when any of these holds: the same heading
   row appears in 2 or more adjacent columns at the same height; it is out of alphabetical order for the page; it has
   no county, or the county names a different place; or it matches the city in the running head of the page before or
   after. Take the city's name from the running heads (`CITY, ST.—Abc`) of the neighbouring pages. Assign the band
   by height, not by column order: the top band of every column belongs to the city when the city ends on the page,
   and the bottom band when it starts. Fix the training labels too, as the open point in EDITIONS.md already says:
   heading slices labelled as band marks. Otherwise the readers keep inventing ROANOKE.
2. **Merge bug.** Never turn a line that one reader read as a firm (`F|`) into a heading (`T|`). The Lowville case
   came from the "line read only by the second reader" path.
3. **Field-shift repair** for surname runs. Where the capital field holds a word and the trade field holds a given
   name or initials, rejoin the name and shift the fields back. Re-check with the rating-pair validity.
4. **State smoothing** over the page sequence. Never take a state from a running head that names a city of another
   state.
5. **Drop non-firm lines.** Drop repetition loops (same row 4 or more times), pages with under 20% valid rating pairs,
   and rows from map and county-table pages.
6. **Normalise** punctuation in trades and names; keep the NYC borough; add a town match key.
7. **Coverage:** find the missing first part of Jan 1913 (Alabama to Iowa), or record that LoC lacks it; decide on
   Canada.
8. **For editions not yet trained on:** run the EDITIONS.md label/holdout loop and accept only if it clears the
   gates below. Check the rating key per edition (k1900 / k1910 / k1912 differ; earlier editions differ more).

## 7. Checks to run during scale-up (per edition, before publishing)

Run `scripts/dun_qa/checks.py` on each packaged edition and block publication unless:

- **Coverage:** tasks = images / 2 of every volume of the edition. States come in alphabetical order with no gap
  against the edition's own state list. Fewer than 0.5% of strips are missing on full pages.
- **Codes:** at least 99.5% of rating pairs valid under the edition's key. Fewer than 0.1% field-shifted rows. No page
  side with listings under 90% valid (reread those).
- **Structure:** no repetition loops; rows per listing page within the edition's normal range; 0 isolated-state pages.
- **Towns:** count big town runs outside the page's alphabetical span, column-top carry-overs, headings without a
  county holding 30 or more rows, and lower-case headings. Aim for under 0.2% of rows, and look at every flagged page
  with more than 100 rows.
- **Held-out score** (EDITIONS.md step 3/5) of at least 98% full row and 99% codes. Re-score the older editions'
  holdouts after every fine-tune.
- **Hand check:** 100 random rows per edition, plus 5 flagged city-edge pages read in full against the scan, by
  Claude Opus or a person. Record the results in `data/dun_qa/`. The owner's pending "200-row Dun hand check" can be
  this sample for two editions.
- **Cross-edition:** at least 90% of rows in towns that exist in the neighbouring edition, and firm persistence
  within the 1913-1920 range above.

## Method notes

- Images were fetched as LoC JPEG 2000 spreads, one request per spread, through `scripts/loc_rate.py`'s shared limiter
  with an honest user agent. Strips were cut with `scripts/smallmodel/dun_crops_local.py` (small-model branch), the
  same cuts the workers use. 19 spreads were fetched.
- From HF only the two parquets, `towns.parquet`, the done markers and about 15 strip files were downloaded, not the
  693 MB `results/` tree.
- Claude-label alignment: difflib on normalised firm names per strip. Equal-length replace blocks count as matched
  pairs. About 0.2% of label rows were left unmatched.
