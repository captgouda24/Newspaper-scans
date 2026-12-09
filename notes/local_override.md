# Local override for the distant-market filter (2026-12-08)

**Problem.** The distant filter (scripts/markets/distant_filter.py, on by default in feeder.py's pre-locate) drops
a pre-located market region whose heading names a big city (Chicago, New York, Kansas City, Omaha, St. Louis,
Minneapolis, Liverpool ...). Many small papers print one MARKETS column: the telegraphed big-city tables first and the
local prices below them. The local part is often not a candidate of its own (short, garbled), and a bulk-OCR region
carries only a 160-character hint, so the whole column was dropped and the local prices were never read. Example:
Beatrice Daily Express (sn84020107), 1914-03-16, p. 3: Kansas City live stock and grain, Chicago futures, then "Local
Grain Market. Furnished by the Pease Grain and Seed Co. Wheat 79c, White oats .., Mixed oats 36. Cash Poultry and
Produce. Furnished by the Beatrice Poultry and Cold Storage Co. Springs, smooth, per pound 10c; Stags 8c".

## How it works (distant_filter.override, called by feeder.distant_filter after apply)

1. **Column.** For each dropped region (and each kept region whose heading names a distant city, at most 0.3 of the
   page wide), take the page's ALTO lines whose centres fall in the region's x-range, from its top down to 0.45 below
   its bottom, stopping at a vertical gap over 0.035 or at three lines of running prose (`column_lines`). Bulk-OCR
   issues have no ALTO in the work directory: the feeder fetches the page's ALTO from tile.loc.gov (once per page with
   a dropped region, through the machine-wide LoC rate limiter).
2. **Sub-blocks.** Split the column at its headings (`split_subblocks`): a short line with a market word ("Local
   Grain Market.", "Cash Poultry and Produce.", "Chicago Futures."), a big-city dateline ("Kansas City, Kans., March
   16."), a short centred title, or a "Furnished by / Corrected by" line right after price rows (a dealer's own list).
   Two-line headings are joined; commodity sub-heads ("WHEAT--", "Oats") do not split.
3. **Classify** each sub-block (`classify_subblock`) on its first 3 lines only (heading and attribution):
   * LOCAL if a STRONG cue appears;
   * otherwise DISTANT if a big city is named in its first lines (also "Kan. City", "N. Y. City" abbreviations), or a
     broker / board of trade is named ("furnished by A. J. Clark, broker, member Chicago board of trade");
   * otherwise LOCAL if one of its first two lines is a market heading and a WEAK cue or the paper's own town
     (OCR-fuzzy) appears;
   * otherwise REGIONAL if one of its first two lines is a heading naming a regional market town (`REGIONAL`, an
     explicit list: St. Joseph, Wichita, Peoria, Denver, Topeka, Sioux City, Lincoln ...; never a wire terminal:
     `TERMINAL` = the core big cities + Duluth, Philadelphia, Boston, Elgin, Pittsburg, Cleveland, St. Paul ...).
     Owner's decision 2026-12-09 (notes/all_markets.md on claude/all-markets): readers transcribe every market report
     by place and skip only wire reports of the big terminal markets, so "St. Joseph Live Stock" for White Cloud and
     "Wichita Markets" for Dodge City come back too. A first try that took any "<Word> Market" heading as a place let
     "Pork market", "Tallow market" and garbled "St. LouU Grain" through (13 of 62 crops wire-only), hence the list;
     the place tiers of `market_place_lookup.py` (claude/all-markets) should replace it once merged;
   * otherwise no cue: a headless continuation goes with the sub-block above, a new heading after a local block stays local.
4. **Crop.** Adjacent local sub-blocks are merged into one crop (padded 0.008 x 0.012), kept only if list-like: at
   least 2 price lines, a third of lines with figures, at most a quarter prose (`_listlike`). A dropped region gets
   these crops as new regions (`source: "local_override"`, recorded in `distant_filter.local_override`); a kept region
   that mixes distant and local sub-blocks is narrowed to its non-distant part (`narrowed_from`; `distant_filter.narrowed`).
5. **Haiku page screen** (haiku_screen.merge): a `local_override` crop, or an OCR region whose hint has a STRONG cue,
   survives a page verdict of "none"/"distant" (Haiku sees the big-city tables and can miss the small block below).

## Cue phrases and precision

STRONG (enough alone): `local` (OCR variants l0cal, 1ocal, |ocal, Iocal, locaI ...; not "local manager / office /
agent / butchers / buyers": a Chicago board-of-trade office or packers' report), home market, our market,
buying prices, paying prices/for, we pay / we are paying / we buy, what we pay, street prices/quotations/market,
on our streets, delivered here / at the elevator/mill, at the elevator/mill, farmers' prices/market, in exchange.
WEAK (need a market heading and no big city or broker nearby): furnished by (furnlshed, furnished hy ...), corrected
(by/weekly/daily), prices paid, paid for, paid here, cash poultry/produce, butter and eggs, produce (heading), retail,
grocers, selling prices. Plus the paper's own town in a market heading ("Emporia Markets", "Great Bend Market").

Precision measured on finished market_local reads (origin/queue-state 4ed057db15; second rule): 744 issues whose page ALTO was
fetched (1093 pre-located regions; a sub-block is labelled local/distant when a reader's report centre falls in it).
`scripts/experiments/local_override_eval.py`. Counts are sub-blocks local/distant, cue in the first 3 lines:

| cue | local / distant | precision | (no big city in heading) |
|---|---|---|---|
| => classified local (whole rule) | 124 / 20 | 0.86 | 124/18 0.87 |
| paper's town | 54 / 7 | 0.89 | 0.90 |
| local (OCR-fuzzy) | 43 / 10 | 0.81 | 0.84 |
| furnished by | 36 / 11 | 0.77 | 0.90 (0/7 under a big-city heading: brokers' futures) |
| produce (heading) | 34 / 4 | 0.89 | 0.92 |
| in exchange | 20 / 0 | 1.00 | |
| retail | 14 / 3 | 0.82 | |
| cash poultry/produce | 8 / 0 | 1.00 | |
| grocers | 3 / 3 | 0.50 | |
| corrected | 1 / 1 | 0.50 | |
| street prices | 1 / 0 | 1.00 | |
| "<Place> MARKET" heading (dropped as a cue) | 29 / 34 | 0.46 | |
| here (dropped) | 1 / 11 | 0.08 | |

Reader headings over all finished reads (the cue mining of the first commit): "local ..." 1428 local / 1 distant,
"home market" 144/0, "buying prices" 25/0, "retail" 604/0, but "furnished by" 9/28 and "corrected" 96/65 (brokers
furnish Chicago futures; "Markets corrected daily. Kansas City"): why those two are weak.

Distant-labelled sub-blocks: "=> classified distant" 658 distant / 31 local (the 31 are mostly local reports
printed under a big-city dateline in the same block, e.g. a South Omaha column for a Nebraska paper).

## Hand check (false positives)

* **First rule (commit 08bd0a6dcb), 41 reopened empty issues: 9 true, 32 false positives (78%).** The false ones:
  "<commodity> MARKETS" headings ("Cattle Markets. Buffalo ... East Liberty", "Potato Market. Chicago", "Horse and
  Mule Market", "the general market"), "here"/"this city"/"this market" in news, the paper's town in a news or ad
  line ("Drug Store ... Wichita, Kansas", "Thursday in Ottumwa"), "retail"/"grocers" in ads, "delivered at the
  meeting", a broker's "furnished by", a garbled "Kan. City" produce report, interleaved prose columns. Each class is
  now in `test_hand_checked_false_positives_stay_dropped`.
* **Second rule (local only, commit edacc0a518), first 310 checked issues:** 19 reopened + 10 crops on read
  issues: 28 local price lists, 1 false positive ("and local butchers" in a Chicago packers' report).
* **Final rule (local + regional), all 51 reopened empty issues hand-checked** (output/cost_tests/
  local_override_requeue.tsv, status `reopen`): 37 local price lists (Beatrice 1914/1916/1919, Webster City "Local
  Markets" x5, sn89067274 "Local Market" x5, Belding Markets x6, Canton Retail Market x4, Topeka x5, Keokuk local
  grain / live stock, Great Bend, Iola, Logan merchants' prices paid, Ottumwa grocers/packers pay ...), 8 regional
  reports (Peoria Grain x7, St. Joseph Live Stock), **6 wire-only false positives (12%)**: ML_2017270205_19001115e1,
  ML_sn82016419_18771228e1 ("Butter and Eggs Unchanged. Pork dull; jobbing"), ML_sn83025182_19110815e1 (Chicago live
  stock interleaved with want ads), ML_sn85049554_19041116e1 (broker's quotations), ML_sn86086632_18980730e1_R and
  ML_sn98066406_19201230e1 (wire produce under a "Produce:" / "Butter and Eggs." heading). On issues with local reads
  (eval, 1,141 issues): 33 new crops, 6 hold a read local report, 4 hold only reports the readers flagged distant
  (all regional: Peoria x2, South St. Joseph for Beatrice, a Topeka broker for a Topeka paper), 23 unlabelled.
  Recall is traded for precision: 3 true local blocks of the first rule (Brownville street markets 1876, Marshalltown
  livestock 1910, Ottumwa 1913) are lost because their OCR interleaves prose from the next column.

## Impact (origin/queue-state 4ed057db15, 46,786 finished market_local issues, 33,886 with no local report)

The old filter dropped 2,019 regions in 1,822 issues; 1,146 of those issues are "empty" (no local report read).
Rerun on queue-state d15335a02b (more issues finished meanwhile): 1,273 empty issues with a dropped region; page ALTO
fetched for 1,154 (119 unchecked: fetch failures and issues finished after the cache was filled; a rerun of the
lister picks them up):

| | issues |
|---|---|
| reopen (a new local or regional crop) | **51** (4.4% of those checked) |
| no change (no local/regional sub-block in the dropped columns) | 1,103 |
| unchecked | 119 |

Of the 51: 45 true (37 local, 8 regional), 6 wire-only (12% false positives). Extrapolated to the unchecked 119:
about 5 more. They fall in 23 paper-decades (20 papers); only 3 reopens are in paper-decades with no local report
yet (2010270509:1920 true; sn86086632:1890 and sn98066406:1920 are false positives), so **about 1 paper-decade
flips** from empty to having local prices: the dropped local blocks are mostly in papers whose other issues were
already read. Each reopen adds one crop (one zoom) per issue. The narrowing of kept regions saves reader area: 46
kept mixed regions in the evaluated issues narrowed to 47% of their height.

List of issues to re-queue (does not requeue anything):

    python3 -I scripts/markets/local_override_requeue.py --cache DIR --out local_override_requeue.tsv

Rows with status `reopen` are the issues to re-queue; `era_has_local` = "no" marks paper-decades the reopen would
open. ALTO is fetched once per page into DIR (tile.loc.gov via the page's IIIF address, or the legacy
chroniclingamerica.loc.gov ALTO address for feeder-located issues that kept no address); reruns reuse the cache.

## Tests

`python3 scripts/tests/test_distant_filter.py` (19 tests): Beatrice column (real ALTO lines) gives exactly the local
crop, end to end through apply() + override() with a fake fetcher, national-only columns (Chicago / Kansas City /
Omaha / St. Louis / Minneapolis / Liverpool / New York) stay dropped, cue variants under city tables, the hand-checked
false positives, regional markets (St. Joseph for White Cloud, Wichita for Dodge City) surviving while Kansas
City / South Omaha / Elgin / Duluth and commodity headings do not, narrowing a kept mixed column, and the Haiku screen keeping a local_override crop.
