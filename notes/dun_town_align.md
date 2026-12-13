# Dun towns by the book's alphabetical order: does the rule work? (2026-12-12)

Question from the owner: can we assign firms to towns by rule, using the Reference Book's structure (towns alphabetical
within a state, firms alphabetical within a town), so that a new town begins where the firm-name sequence resets and a
heading that breaks the town order (or sits at no reset) is spurious? Data: HF `captgouda24/r-g-dun` (GPU-pipeline release,
Jan 1913 and Jan 1920), read-only. Background: `notes/dun_gpu_quality.md` (towns fail on city pages, about 2-4% of rows).

Code: `scripts/dun_qa/town_align.py` (the rule) and `scripts/dun_qa/town_align_eval.py` (evaluation). Results:
`data/dun_qa/town_align_*.csv`. A full run of both editions takes about 7 minutes at nice 19.

## Verdict

**The order rule is sound, and it should be used as a check and a targeted repair. It should not replace the pipeline's
town assignment.**

- The premise holds very well. Within towns, 99.0-99.4% of adjacent firm pairs are in alphabetical order (3-letter key),
  in both editions and on the hand-adjudicated gold page (99.3%). At real town boundaries the firm names reset 87% of the
  time (80% a big reset of 3+ letters). Where the pipeline assigns towns correctly, the rule agrees with it: 0 changes on
  the 120 hand-checked rows and on the 289-row gold page.
- It finds and fixes real faults: firm lines read as headings ("Arthur Manufacturing Co." → LOWVILLE, 122 rows; "Ness City
  Farmers' Co-operative" → NESS CITY), hallucinated or sliced headings, column-top carry-overs into the wrong town, and
  misspellings (GREENBORO → GREENSBORO, CHI CAGO → CHICAGO, PHILADELPHI A → PHILADELPHIA).
- It changes 34,498 rows in 1913 (2.9%) and 45,888 in 1920 (2.6%). From 50 changed rows that I checked against the scans:
  **58% fixed, 20% broke a right town, 22% wrong before and still wrong after** (the 20% and 22% are mostly city rows).
  A running-head guard (below) cuts the broken share to about 10%: on the 41 sample rows it still changes, 26 are fixed,
  4 broken and 11 still wrong. Net: about +0.5 rows fixed per row changed, roughly 1-1.5% of all rows.
- It does **not** solve the city-edge problem it was aimed at. On a band page the city and the small towns form two
  interleaved alphabetical streams, and the city's full-width heading is sliced or not read at all. The rule can detect
  that a new town starts (a reset), but often it cannot tell *which* town. Of the four bad pages in `town_adjudication.csv`
  it fixes only Lowville. Salem, Winston-Salem and Roanoke stay wrong, and on Roanoke it moves 114 more rows to ROANES.
  The city's name has to come from elsewhere: running heads of neighbouring pages, or the full-width heading read as one
  line (`dun_gpu_quality.md` §6.1).

Recommendation: fix the pipeline's packaging first (city bands by height, the merge bug, state smoothing). Then run this
rule after packaging. Accept its changes only in the classes that were reliably right (below). Report everything else as
flags: `reset_unresolved` marks 34k (1913) and 38k (1920) rows where a new town evidently begins but no heading names
it, which is a good list of rows to review.

## Method (`town_align.py`)

1. **Reading order.** Rows are sorted by volume, image, side, column, line. Headings, including headings with no firms,
   come from `towns.parquet` (firms counts) and are placed before the row they head. Page sides whose state is isolated
   (it differs from the three sides before and after, which agree) take the neighbours' state: 2 sides in 1913, 8 in 1920.
2. **Bands.** For each page side the script tries one or two horizontal splits (a height in firm lines; in each column the
   split is chosen by a small DP within ±10 lines among heading positions, firm-name resets or, at a cost, any line). It
   reads the bands in turn when that removes enough firm-name resets that have no heading, or reversals of the pipeline's
   own town labels (cost 8 per extra band). 200 page sides in 1913 and 302 in 1920 were read as banded.
3. **Alignment.** Per state, a weighted longest non-decreasing chain of heading keys (letters only; ST./MT./FT. spelled
   out) chooses the accepted towns. A heading's weight is a prior of being real (+4) plus the log-likelihood ratio of a
   boundary given the firm-name step at it (+6 big reset, +2 small, −1.9 none; calibrated on the data). Penalties apply
   for lower-case "headings" (firm lines), a city-sized population copied from another heading on the page, no county,
   and very short names. A heading may take the spelling of a town in the *other* edition (fuzzy ≥0.8, penalised); that
   corrects misspellings. An equal key continues the current town. Rejected headings become band marks.
4. **Resets without a heading** start a segment. Its name is the next accepted heading if that heading sits at no reset
   (a slice printed after the city's first firms). Otherwise it is the segment's own rejected heading if that fits the
   order window, else the pipeline's majority town if that fits, else unknown (`reset_unresolved`: the pipeline's town is
   kept and the row is flagged).
5. **Running-head guard.** When the running head of the page side, or of the two sides before or after, names a city
   ("SYRACUSE, N. Y.—Kau", "Kos—AKRON, OHIO"), rows that the pipeline gave to that city keep it. The pipeline uses those
   heads; the rule alone does not see them.

## Evaluation

(a) **Hand check and gold page** (`town_align_eval.csv`). 120/120 hand-check rows and 289/289 gold rows have the right town
under both the pipeline and the rule. The rule breaks nothing on ordinary pages. These samples contain no city-edge rows,
so they cannot show gains.

(b) **Flagged city-edge pages** (`town_align_flagged_pages.csv`):

| Page | Pipeline | Rule |
|---|---|---|
| NY 1920 p1 820 R, Lowville | 122 rows under "Arthur Manufacturing Co." | **fixed**: LOWVILLE |
| MA 1920 p1 528 R, Salem | ROANOKE / SALEM / ESSEX slices (~570 rows) | not fixed: 650 rows flagged `reset_unresolved` (pipeline town kept), 26 Salem rows moved to SAGAMORE (broke) |
| NC 1920 p2 155 L, Winston-Salem | WINSTEADVILLE / WISE / WORTHVILLE | not fixed: the city's heading was never read on 154 R or 155 L, so no name is available; boundaries are found, and names are shuffled among the wrong towns |
| VA 1920 p2 547 R, Roanoke | ROANOKE / ROANOK / ROKE / ROANES slices | not fixed; 114 ROANOKE rows moved to ROANES (broke) |
| CA 1920 p1 88 R, Sacramento/Salinas | right | unchanged (right) |
| NJ 1913 p1 373 L, Elizabeth/Englewood | right except ~70 rows at the bottom of c5 | unchanged; the guard keeps the 61 wrong ELIZABETH rows |

NYC, Chicago, Philadelphia, Boston: their listings are not touched (0-34 rows moved out per edition). The changes are
invented city headings in other states: 1913 "CHICAGO" in South Carolina (228 rows → CHAPPELLS, CHARLESTON); 1920 "BOSTON" in
Maine (326 rows → BAR HARBOR, BATH, SEGUIN; BATH checked right); 1920 "NEW YORK CITY" in Rhode Island (224 rows → WOOD RIVER
JUNCTION, WESTERLY); and spellings (CHI CAGO 792 rows, PHILADELPHI A 837 rows). One unclear case: 1913 New York moves 688
rows into NEW YORK CITY from EVERGREEN, STAPLETON and NEW WOODSTOCK. Some of these may be Staten Island or Queens places that
Dun lists separately, so check them before using them.

(c) **Changes** (`town_align_changes.csv`, by edition, state and rule). 1913: 34,498 rows (2.9%; median state 2.3%). 1920:
45,888 rows (2.6%; median 2.2%). The largest shares are in 1913 Montana (18.8%), New Hampshire (13.7%) and South Carolina
(10.0%), and in 1920 Connecticut and Iowa (7.8-7.9%). In 1913 Montana, many rows move to GREAT FALLS, HELENA, KALISPELL and
LEWISTOWN (city fixes, by the look of it). About 500 rows go to BUSBY from CASCADE, CANYON FERRY and CHESTER, probably Butte
city rows that were wrong before and are still wrong. Check this state before using it.

**Scan check of 50 random changed rows** (seed 20261212, drawn before the guard; `town_align_sample.csv`; all 50 read on
the LoC scans by me, with column crops of the 50% spreads fetched through `scripts/loc_rate.py`):

| Verdict | Rows | Of which still changed with the guard |
|---|---|---|
| Fixed (incl. 3 right town but rule keeps a misread spelling, e.g. POUGHKEN, PAWTOCKET; 1 spelling fix) | 29 | 26 |
| Broke (pipeline was right) | 10 | 4 |
| Wrong before and after | 11 | 11 |

By rule: `heading` (rows following an accepted heading in the new order) 23 fixed / 7 broke / 3 still wrong;
`heading_out_of_order` 3 broke (city rows given a neighbouring small town; all 3 caught by the guard);
`reset_pipeline_town` 2 fixed / 0 broke / 7 still wrong (it mostly swaps one wrong town for another; drop it);
`reset_named_by_next_heading` 2 fixed / 1 still wrong; `heading_respelt` 2 fixed (one a pure spelling fix).
The broken rows are all city firms: Amsterdam, Mobile, Montgomery, Springfield Ill., Menominee (2), St. Paul (2), Akron and
Fort Worth. In each, a city band was attached to the small-town heading next to it in the alphabet. The "still wrong" rows
are cities whose heading was never read (Bangor, Wilmington N.C., Canton, Beaver Falls, Green Bay (2), East St. Louis,
South Bend, Springfield Mo., Oswego, probably Malden). The fixes are mostly the same fault the other way round: city
firms given to an invented or carried-over small town (Orange, Binghamton, Williamsport, Barre, Everett, Waterbury, Cairo,
Rock Island, Lafayette, Arkansas City, Bath, Lawrence, Meridian, Zanesville, Orangeburg). The rest are small towns after
a city (Snohomish, Stanwood, Allegany, Garrison, Conyers) and the merge bug (Ness City). The guard lost three of these
small-town fixes (Allegany, Snohomish, Stanwood): there the pipeline had carried the city's name past its end, and the
guard kept it.

(d) **How well the order holds** (`town_align_order.csv`; within towns where the pipeline and the rule agree, on unbanded
pages):

| | 1913 | 1920 |
|---|---|---|
| Adjacent firm pairs in order, towns < 300 rows | 99.44% | 99.02% |
| same, towns ≥ 300 rows (cities) | 99.35% | 99.02% |
| Big resets (first letter down 3+) inside a town | 0.08% / 0.01% | 0.24% / 0.04% |
| At accepted town boundaries: big reset / small reset / no reset | 80% / 6% / 13% | 81% / 6% / 13% |
| Gold page 317 L (hand-adjudicated, 279 pairs) | | 99.28% in order, 0 big resets |

Most out-of-order pairs come from the book's own sorting (Mc/Mac, "The", estates, initials) and a few from OCR. The
13% of real boundaries with no reset are why the rule cannot use resets alone. Small towns with 1-3 firms often continue
the alphabet across the heading.

## Failure cases and what would fix them

1. **Unread or sliced city headings** cause most of the remaining errors. The rule only knows that a new town begins.
   Fix in packaging: read the full-width heading as one line, and use city running heads (`CITY, ST.—Abc`) of the
   neighbouring pages as the band's name. The guard is a crude form of this.
2. **Band detection is heuristic.** Firm-line counts per column differ by 2 per heading, so the band edges are found
   within ±10 lines. Some band pages are missed and some normal pages are banded. With page heights from the crops (y
   coordinates) this would be exact.
3. **Wrong names from neighbouring headings.** When a band is misread, city rows attach to the small town next to the
   city in the alphabet (St. Paul → ST. PETER, Akron → AITCH). Such a change (many rows moving from a heading with a city
   population to a small-town heading on the same page) should be flagged, not applied.
4. **Spelling.** Respelling is limited to names in the other edition, so a slice that is the only reading in both editions
   (POUGHKEN, PAWTOCKET) is kept as read.

## Should it replace or check the pipeline?

Use it as a **check**, plus a few automatic repairs. Accept automatically: firm-line "headings" (lower case) and
hallucinated out-of-state city headings replaced by the accepted town; respellings to the other edition's name; and rows
after a city that the pipeline carried into the city (with a running-head check). Flag the rest for review: every
`reset_unresolved` segment, every change that moves more than about 30 rows away from a town with a city population, and
every banded page. Do not use the `reset_pipeline_town` class. Replacing the pipeline outright would trade about 1-1.5% of
rows fixed for about 0.3% newly broken, with the breakage in city firms, the rows that matter most.

Reproduce: download `data/dun_19xx.parquet` and `data/towns.parquet` from HF `captgouda24/r-g-dun` and the gold CSV from
`claude/dun` (`data/dun/model_test/gold_jan1920v207p1_0317_L_c2-3.csv`), then run
`nice -n 19 python3 scripts/dun_qa/town_align.py <hf dir> <out>` and `python3 scripts/dun_qa/town_align_eval.py <out> <gold dir> data/dun_qa`.
The per-row output (`town_align_19xx.parquet`, 21 and 32 MB) is not committed; it rebuilds in about 7 minutes.
