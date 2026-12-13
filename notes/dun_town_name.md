# Naming the towns town_align leaves unresolved (Dun 1913 / 1920)

Date: 2026-12-12. Branch `claude/dun-qa`. Script `scripts/dun_qa/town_name.py`, evaluation `scripts/dun_qa/town_name_eval.py`.
Input: the GPU-pipeline release on HF `captgouda24/r-g-dun` (read only) and the output of `scripts/dun_qa/town_align.py`
(see `notes/dun_town_align.md`).

## Summary

- `town_align.py` leaves 34,181 rows (1913) and 38,130 rows (1920) as `reset_unresolved`: the firm names restart the
  alphabet but no heading names the new town. This step names **51.7% (1913) and 55.0% (1920)** of them and flags the rest
  with a candidate list.
- 50 changed rows checked on the LoC scans: **33 fixed, 9 broke a right town, 4 wrong before and after, 3 right place
  but a misspelt name (YAZOO, QUINCO, POUGHKEN), 1 not a firm (a map label)**. 1913: 15/6/1/1/1 of 24; 1920: 18/3/3/2/0 of 26.
- The breakage sits in one class: `name_implausible` (moving rows off a heading town that looks too big for its size) was
  5 fixed / 5 broke / 1 still wrong. The other three classes together were **28 fixed / 4 broke / 3 still wrong / 3 misspelt /
  1 junk of 39**.
- 120-row hand check and the 1920 gold page (289 rows): all correct before and after (nothing changed there).
- Recommendation: apply `name_reset_unresolved`, `name_reset_pipeline_town` and `name_pipeline_city` automatically; flag
  `name_implausible` and every `flag_*` row. Estimated effect against the town_align output: about **+12,900 fixed /
  -1,800 broken of 17,900 rows changed (1913)** and **+14,700 / -2,100 of 20,400 (1920)**, i.e. a net of about 11k and
  12.6k rows. The sample is small: the broke share in the applied classes is 4/39 (95% interval roughly 3-24%).
- Side finding: 7 spreads per edition were scanned twice by LoC and both copies are in the release (about 10k duplicate
  rows per edition), listed in `data/dun_qa/town_name_duplicate_spreads.csv`.

## Method

The Dun book lists towns alphabetically within each state and firms alphabetically within each town. `town_align.py`
splits each state into segments where the firm alphabet restarts. Segments it could not tie to a heading are the targets.

For each target segment (`reset_unresolved`; `reset_pipeline_town` segments where fewer than 80% of rows carry the
segment's town; and segments whose heading town looks far too small for the number of rows):

1. **Window.** The nearest confident headings before and after (rule `heading` or `heading_respelt`, on any page).
   Candidates are the state's towns that sort strictly between them (keys ignore spacing, punctuation, St./Saint).
   On banded city pages the window is widened to the confident headings around the page side, with a penalty.
   A segment that continues the alphabet of the previous segment also gets that segment's town as a candidate.
2. **Gazetteer.** Rows per town in each edition (all rules), town names and populations from `towns.parquet` and the
   strip `T|` lines, and "accepted" rows (heading rules only).
3. **Score** for each candidate, as log-likelihood terms:
   - size: lognormal fit of segment rows to the expected rows. Expected rows come from the other edition's count
     scaled by the state's growth, with a floor from the population fit rows = exp(-1.94) * pop^0.76; else from
     population; else (states covered by one edition only) from the same edition's count.
   - heading fragments: fuzzy matches of the candidate name in the page strips (`results/dun_refbook_pages`), excluding
     headings already accepted on neighbouring page sides; capped when the candidate is not seen in the other edition.
   - running heads: own-page city head (`SALEM, ESSEX CO., MASS.`) +6, a neighbour page's +2, the 3-letter alphabet head +1.5.
   - alphabetical span: whether the segment's position in the window fits the candidate's place in the alphabet.
   - small priors for the pipeline's own town and for continuation.
4. **Assign** only with a margin of 2 log units over the runner-up, a size fit above -3, and positive evidence
   (fragments, a head, or a good fit to the other edition). Otherwise flag, with the top candidates in `candidates`.
   A candidate that would already have many rows in the same alphabet bins is penalised (no town listed twice).
5. **City guard.** Segments whose pipeline town is a city (running head names it, or at least 150 accepted rows in every
   covering edition) are not targets; if town_align moved such rows to a non-city town, they go back to the pipeline town
   (`name_pipeline_city`).
6. **Merge.** A flagged segment between two segments named the same town takes that town (`name_merged`).

Output per row: `town_named`, `name_rule` (`kept`, `name_<class>`, `flag_<class>`), `candidates`. Runs in about 2 minutes.

Parameters (top of the script): MIXED 0.8, MARGIN 2.0, MIN_SIZE -3, CITY_ROWS 150, NEW_MAX 30, OUT_WIN -2, PASSES 3.
Tuning used the city-edge pages and a first 50-row draw that was not checked on scans (it showed city-to-city moves:
Brockton to Brookline, Galveston to Gainesville, which led to the city guard). The checked sample was drawn after the
method was frozen (seed 20261212).

## Results

| | 1913 | 1920 |
|---|---|---|
| rows | 1,194,440 | 1,793,726 |
| town_align `reset_unresolved` | 34,181 | 38,130 |
| of which named | 17,679 (51.7%) | 20,955 (55.0%) |
| target rows | 59,113 | 64,574 |
| named / flagged | 38,809 / 20,304 | 38,198 / 26,376 |
| rows changed vs town_align | 28,592 | 27,623 |
| - `name_reset_unresolved` | 10,602 | 11,857 |
| - `name_reset_pipeline_town` | 4,905 | 7,108 |
| - `name_pipeline_city` | 2,411 | 1,403 |
| - `name_implausible` | 10,674 | 7,255 |
| rows changed vs pipeline (town_align alone) | 51,818 (34,498) | 63,867 (45,888) |

### City-edge pages (`town_name_cases.csv`)

- **Salem MA 1920 (p1 528R):** 656 rows read as ESSEX / ROANOKE / SALEM under the `SALEM, ESSEX CO., MASS.` band all
  become SALEM. Fixed.
- **Winston-Salem NC 1920 (p2 154R bottom band, 155L top band):** all named WINSTON-SALEM. Fixed. The Wilson rows on
  154R keep town_align's (right) WILSON.
- **Roanoke VA 1920 (p2 546R/547R):** named ROANOKE, including rows town_align had moved to RILEYVILLE/RIVERTON. 548L
  top band (pipeline ROCKYMOUNT / SAINT PAUL / ROANES) also becomes ROANOKE; one row checked, the rest inferred.
  547L is a second scan of the Richmond page labelled ROANOKE (789 rows), see duplicates below.
- **Butte MT 1913 (p1 323L):** 653 rows read as BUSBY / CASCADE / CANYON FERRY / CHESTER become BUTTE. Fixed. 322R
  (187 rows the pipeline calls ROANOKE) is flagged; 32 rows of the "List of Counties" become ABSAROKEE (junk either way).
- **NYC 1913 (Staten Island, p1 518R-519L, 688 rows):** flagged or kept; TOTTENVILLE and WEST NEW BRIGHTON unchanged. The
  first version named some rows NEW YORK MILLS; the positive-evidence rule and the city-section running-head check stop that.
- **Elizabeth NJ (373L), Sacramento (88R), Lowville NY (820R):** unchanged. Lowville's McGRAW rows (28) stay
  `reset_unresolved`.

### Scan check of 50 changed rows (`town_name_sample.csv`)

| class | fixed | broke | still wrong | misspelt | junk |
|---|---|---|---|---|---|
| `name_reset_unresolved` | 17 | 3 | 2 | 2 | 1 |
| `name_reset_pipeline_town` | 9 | 1 | 1 | 1 | 0 |
| `name_pipeline_city` | 2 | 0 | 0 | 0 | 0 |
| `name_implausible` | 5 | 5 | 1 | 0 | 0 |
| **all** | **33** | **9** | **4** | **3** | **1** |

Fixed rows are mostly whole city listings the pipeline had given a small neighbouring town: Sioux City, Schenectady,
Syracuse, Canton, Springfield OH, Harrisburg, Kane, El Paso, San Antonio, Oshkosh, New London, Cairo, Salem, Detroit,
Duluth, Sedalia, Passaic, Ridgefield Park, Albuquerque, Elyria, McKees Rocks, Petersburg, Roanoke, Wheeling.

Failures:
- Heading town too small for its rows but right (`name_implausible`): Gloversville to Glens Falls, North Yakima to
  Northport, Zanesville to Zanesfield, Pawtucket to Newport. The size test reads a large city's rows as implausible when
  the other edition is short of rows for it (banded city listings the pipeline split).
- A small town after its heading, kept right by the pipeline, moved to a neighbour: Lomira and Louisburg (WI) to LEWIS,
  Calhoun GA to Carrollton. Two of these are on a duplicated spread (WI 1913 p2 456/457).
- Top band continuing a city: Battle Creek to Bath (2 rows).
- Banded cities named wrong: Bangor named Augusta, Atchison named Arkansas City, Menominee named Marshall, Lynchburg
  named Lyon. City bands at page bottoms run across several pages, outside the alphabetical window of the page's
  small towns.
- Misspelt names that are the only reading in both editions: YAZOO (Yazoo City), QUINCO (Quincy), POUGHKEN (Poughkeepsie).
  Right place, but the key will not join to a gazetteer; a spelling table would fix them.

## Recommendation (with town_align)

Auto-apply, in this order:
1. town_align's automatic set (firm-line "headings", out-of-state city headings, respellings, carry-over into a city).
2. This step's `name_reset_unresolved`, `name_reset_pipeline_town`, `name_pipeline_city` (and `name_merged`).

Flag for review: `name_implausible` (keep town_align's town, show the candidate), every `flag_*` row, and banded
city pages. The flag set is about 31k rows (1913) and 34k (1920).

Estimated effect of step 2 on the town_align output, using the sample shares of the applied classes (72% fixed, 10%
broke, 8% misspelt place, 10% still wrong or junk): 1913 about 12,900 fixed and 1,800 broken of 17,918 changed; 1920
about 14,700 fixed and 2,100 broken of 20,368. Applying `name_implausible` as well would add about as many breaks as
fixes (roughly 4-5k each per edition), so it should not be applied.

## Duplicated spreads

Seven spreads per edition appear twice (LoC scanned the page twice; the second copy has its own image number):
1913 p1 157/158, 207/208, 458/459, p2 33/34, 202/203, 237/238, 456/457; 1920 p1 136/137, 149/150, 174/175, 177/178,
751/752, 808/809, p2 546/547. That is about 10k duplicate rows per edition. One copy can carry the wrong town (1920 p2
547L: Richmond rows labelled ROANOKE). Drop one copy of each before counting firms.

## Reproduce

```
nice -n 19 python3 scripts/dun_qa/town_align.py <hf dir> <ta>
nice -n 19 python3 scripts/dun_qa/town_name.py <hf dir> <ta> <tn>
python3 scripts/dun_qa/town_name_eval.py <tn> <gold dir> <hf dir> <ev>
```
`<hf dir>` holds `data/dun_19xx.parquet`, `data/towns.parquet` and `results/dun_refbook_pages/` from HF
`captgouda24/r-g-dun`; the gold CSV is on `claude/dun`. Per-row output (`town_name_19xx.parquet`) is not committed.
The sample verdicts were added by hand after reading the LoC images (fetched with `scripts/loc_rate.py` limits).
