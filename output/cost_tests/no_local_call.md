# Readers transcribe every market; a lookup decides "local" (2026-12-09)

Owner's point: local vs distant should not be the reader's job. The reader transcribes every market report with
its market town as printed. A lookup decides local afterwards. It geocodes the town, measures the distance to the
paper and checks a list of terminal markets.

Why this came up: in the re-run in `adjudication.md`, Sonnet single-shot fell from 196 to 156/225. It called whole
local reports distant (St. Joseph for White Cloud, Kan., and Toledo, Iowa) and wrote one invalid file.

Scripts:
- `scripts/experiments/no_local_call.py`: re-scoring, the new prompt, the validator with one retry, scoring.
- `scripts/markets/market_place_lookup.py`: the lookup prototype.
- `scripts/experiments/two_readers.py`: two Sonnet readers, with Opus called only where they disagree.

Results:
- `no_local_call_results.json`: every arm, per issue, with the texts.
- `two_readers_results.json`
- `no_local_call_lookup_queue600.json`

All runs here use the rules of the commit that wrote `cheap_models.md` (fe8234a6ab: `?` for an unclear digit). The only
change is the local/distant part, so the runs compare directly with the earlier ones.

## Headline
- **The no-local-call prompt removes the collapse.**
  - Sonnet single-shot + lookup scored **202, 214 and 213 / 225** (mean 209.7) on 3 runs. The re-run with the old
    prompt scored 174, and the earlier run 213 (both re-scored against the adjudicated reference).
  - The 202 is one invalid file: the 11-row Delaware report, whose bbox was written as 4 TAB-separated fields, again
    after the retry. Without it the run scores 213.
  - On valid files Sonnet is steady at 213-214. Opus lean is at 218-219.
- **Even with the flag ignored, the old outputs cannot be rescued.**
  - Under the old rules a report called distant gets no rows. So the 37 St. Joseph and Toledo rows of the re-run
    were never transcribed.
  - Ignoring the flag changes nothing for any stored run. Only the new prompt recovers them.
- **Cost per issue:**
  - Transcribing every report (about 220 non-local rows across the 13 issues) costs Sonnet nothing extra:
    $0.016-0.026 an issue, retries included, against $0.024 before.
  - Opus single: $0.049 → $0.062.
  - Haiku: $0.0026 → $0.0035.
- **The lookup:**
  - It agrees with the reference on all 34 reports in the 13 issues.
  - Against the readers' current local flag on random `results/market_local` report headers from `queue-state`, it
    agrees on **591/600 (98.5%)** and on **1945/2000 (97.2%)**.
  - Almost all disagreements are one judgement call: a terminal market within 30 miles of the paper (see below).
- **Two Sonnet readers + Opus on the disagreements:** **214-215 / 225 at $0.044-0.056 an issue.** Opus lean alone
  gets 219 at $0.072-0.081. Two Opus lean readings + Opus on their disagreements get 220 at $0.163.
- **Recommendation:**
  - Sonnet single-shot + lookup is not yet a drop-in replacement for Opus lean. On valid files it is about 5-6 rows
    (2.5%) below; with an invalid file it is up to 17 below.
  - It costs about 70% less: about $6.2k against $21.6k for 300k issues.
  - Two cheap fixes (zoom padding, a bbox repair before validation) remove most of the gap here. Re-test after them
    on a larger sample before switching. Details at the end.

## 1-2. Rows matched, by model and arm (adjudicated reference; reader's local flag ignored; label splits counted right)
- **Target:**
  - Lumber out: the 225 local rows of the reference, with the 4 adjudicated price corrections (Flour `2 75@3.25`,
    Oats `48`, Wheat `95@1 60`, Oats `30to35`).
  - Lumber in: the same 225 rows plus the 22-row Tama City lumber list (247 rows).
- **Matched** = the same commodity and grade with the same price. Two things also count:
  - a label split differently (`Hides|flint` / `Hides flint`, one-letter typos, the section or a per-unit word put
    into the label);
  - and, for lumber in, the lumber rows written as `Fencing` instead of `Lumber|Fencing`.
- **Differ:** the same label with another price.
- **Missed / extra:** a target row with no reading, or a reader row in a local report that is not in the target.
- **Non-local rows:**
  - These are rows in reports that the lookup (for the earlier and re-run arms, the reader's own flag) does not call
    local.
  - They are not penalised; they are counted.
  - Under the old prompt they are always 0, because distant reports carried no rows.
- **An invalid file scores 0.** The production validator (`validate_local.py`'s checks) would reject it. In the new
  arms it gets one automatic retry, with the images, its reply and the list of problems. Its rows are counted only if
  the retry is valid.
- **Earlier runs:** only their row diffs are stored (`cheap_models_results.json`). Their local rows are rebuilt as
  reference − missed + extra, from the repaired text, as the diffs were made.

| model | arm | rows matched /225 (lumber out) | /247 (lumber in) | differ / missed / extra (lumber out) | non-local rows (not penalised) | invalid files (after retry) | retries | $/issue |
|---|---|---|---|---|---|---|---|---|
| Opus | lean, earlier production run | **219** | 219 | 6 / 0 / 0 | 0 | 0 | | 0.072 |
| Opus | lean, re-run | 218 | 218 | 6 / 1 / 1 | 0 | 0 | | 0.081 |
| Opus | single, earlier | 212 | 212 | 8 / 5 / 1 | 0 | 0 | | 0.049 |
| Sonnet | single, earlier | 213 | 235 | 7 / 5 / 1 | 0 | 0 | | 0.024 |
| Sonnet | single, re-run (old prompt) | 174 | 193 | 3 / 48 / 1 | 0 (37 rows flagged distant were never transcribed) | 1 (Canton, inverted bbox) | none | 0.024 |
| Haiku | single, earlier (repaired) | 190 | 210 | 7 / 28 / 12 | 0 | 0 (2 before repair) | | 0.0026 |
| **Sonnet** | **single, no local call + lookup, run 1** | **202** | 202 | 5 / 18 / 2 | 216 | 1 (Delaware: bbox in 4 fields) | 1 | 0.026 |
| **Sonnet** | **run 2** | **214** | 236 | 2 / 9 / 4 | 219 | 0 | 2 | 0.019 |
| **Sonnet** | **run 3** | **213** | 234 | 6 / 6 / 1 | 219 | 0 | 1 | 0.016 |
| Opus | single, no local call + lookup | 209 | 209 | 10 / 6 / 1 | 219 | 0 | 1 | 0.062 |
| Haiku | single, no local call + lookup | 192 | 212 | 8 / 25 / 8 | 160 | 2 (Lancaster; McConnelsville's New York report: empty price fields, again after retry) | 3 | 0.0035 |

### Variance of Sonnet single-shot under the no-local-call prompt (3 runs)

| | lumber out /225 | lumber in /247 | $/issue |
|---|---|---|---|
| mean | **209.7** | 224.0 | 0.0205 |
| range | 202 - 214 | 202 - 236 | 0.016 - 0.026 |
| mean, valid files only (run 1's Delaware file counted as if valid) | 213.3 | | |

**What Sonnet still loses (lumber out, runs 2-3):**
- **5 Ravenna rows** (Wheat, Rye, Oats, Butter, Cheese) lie above the pre-fetched zoom. Every single-shot arm misses
  them, Opus included. Opus lean fetches another zoom. This is an input gap.
- **2-6 prices**, mostly `?` conventions (Eggs `2?@25`, Dried Peaches `1?`, pickerel `6,0?`). There is one misread
  word: Hogs → Hens (run 3).
- **Gallipolis rows** where the label is fine but the price differs: Flax Seed `1 50 to 1 60` where no "to" is
  printed, and Molasses `80 to 09`.

**The whole-report decisions are gone:**
- Every run transcribed St. Joseph, St. Louis, Toledo and Ravenna.
- The lumber list was read in runs 2 and 3, not in run 1.
- The retry fixed 3 of 4 invalid Sonnet files and the one invalid Opus file (empty price fields). The failure that
  remains is a field-format slip a deterministic repair would fix.
- Run 1 and run 3 also put the Ravenna report on page 1 instead of page 2. Its town ended up in the date field. The
  lookup still calls it local, because an empty market place means the paper's own town. Mapping by page and box to
  the reference would have lost it (`lumber_out` rows in the JSON).

## 3. The lookup prototype (`scripts/markets/market_place_lookup.py`)
**Data:**
- **Paper towns:** `data/raw/ca_titles.csv` (LoC title list, lccn → town, state, lat/lon), with
  `data/ref/ca_title_coord_fixes.csv` applied.
- **Places:** the GNIS gazetteer `data/national/gazetteer_gnis_us.csv.gz` (188k populated places, built for the
  rail-arrival work, on `main`; read through `git show origin/main:` when the checkout lacks it).
- **Terminal markets:** `data/market_cities.csv` tier A (Chicago, New York, St. Louis, Kansas City, Omaha, Toledo,
  Cincinnati, Cleveland, Milwaukee, Buffalo, Peoria, St. Joseph, ...). Foreign exchanges are added: Liverpool, London,
  Glasgow, Antwerp, Montreal, Havana, ... So are aliases: Brighton/Cambridge/Watertown cattle → Boston, Union / National
  / Bourbon stock yards, East Liberty → Pittsburgh, East Buffalo, South Omaha.

**Classes:** own, local (≤15 mi), nearby (≤50 mi), terminal_near (a terminal ≤30 mi), terminal, distant
(non-terminal >50 mi), unknown. The rules are in the script's docstring. In short:
- The printed state is parsed ("Toledo, Iowa", "St. Joseph, Mo."), and old abbreviations are understood.
- **own** is the paper's own town, matched fuzzily against every name LoC gives the paper. An empty market place
  ("Street Market"), "home" and "local" also count as own.
- **A terminal name stays terminal.** A non-terminal namesake wins only if it lies within 5 miles of the paper, or
  within 50 miles when its state is printed. So New York, Iowa (33 mi from Knoxville) and Baltimore, Ohio (9 mi from
  Lancaster) do not turn the New York and Baltimore reports local.
- **Other names** go to the nearest GNIS namesake, in the printed state if there is one, and are classed by distance.
  If the nearest is more than 300 miles away and no state is printed, the result is "unknown". That is usually a
  local place GNIS lacks (Orford, Iowa).
- **A list** ("Kansas City; Chicago; St. Louis", as some queue readers merged reports) is local if any part is local.

**Proposed policy:** local = own, local, nearby, terminal_near, unknown (flagged for review).

| test | reports | agreement with the reader's / reference's local flag |
|---|---|---|
| 13 test issues, reference reports | 34 | **34/34** (with terminal_near off: 33/34, St. Joseph for White Cloud) |
| 13 test issues, all reports written by the 5 new runs | 148 | no flag to compare; every class checked by hand is right. 6 "unknown" are Orford, Iowa (kept as local) |
| queue-state `results/market_local`, 600 random issues, one report each (seed 20261209) | 600 | **591/600 (98.5%)**; with terminal_near off 594 (99.0%) |
| the same, 2000 issues (seed 7) | 2000 | **1945/2000 (97.2%)**; with terminal_near off 1970 (98.5%) |

**Disagreements (the 2000-report sample, 55):**
- **25: a terminal market within 30 miles, which readers called distant.**
  - Toledo for Perrysburg (8 mi; 21 reports, one paper), Cleveland for Painesville (28 mi), Philadelphia for
    Wilmington, Del., and Kansas City for Leavenworth.
  - The reference instead calls St. Joseph local for White Cloud (28 mi).
  - No distance separates these cases: White Cloud is 27.8 mi from St. Joseph, Painesville 28.0 from Cleveland,
    Ravenna 33.3 from Cleveland.
  - **The owner's decision:** is a terminal market next door the paper's local market (terminal_near = local), or
    is it always terminal (switch terminal_near off)? Switched off, the queue agreement goes up (98.5-99.0%) and
    White Cloud's St. Joseph column (20 rows) stops counting as local.
- **14: a regional non-terminal city 57-146 miles away that the reader called local.** Wichita for Dodge City, Chanute
  and Hays; Charlotte and Wilmington for a Raleigh/Goldsboro/Clinton paper whose LoC coordinates sit at one of its
  towns; Coffeyville for Leavenworth.
  - Either the 50-mile limit or the reader is wrong there. A "regional" class (tier B of `market_cities.csv`) could
    settle it.
- **About 10: gazetteer and spelling gaps.** "Pittsburg, Pa." (GNIS: Pittsburgh), "Exeter (Ontario)", "Winston" for
  Winston-Salem, and markets beside the paper with no name printed.
- **5: "nearby"** classed local where readers said distant.

## 4. Two Sonnet readers, Opus only where they disagree
**Method:**
- For each pair of the 3 Sonnet no-local runs, and for the two Opus lean readings (earlier production run + re-run):
  - local rows are taken via the lookup;
  - the target is 225 rows, lumber out;
  - an invalid file gives no rows.
- **Canonicaliser (before comparing the two readers):**
  - Prices are compared on digits, fractions and `?` only. That ignores spaces, punctuation, decimal point
    placement (275 = 2.75 = 2 75), `@`/`to`/`-`, c/cts/¢/$ and case, and treats ½ as 1/2.
  - Labels are compared without the commodity|grade split, per-unit words or one-letter typos. Row order is
    ignored.
- **What goes to Opus:** only what is left after canonicalising. That is a digit or fraction difference, a row one
  reader lacks, or another commodity.
- **Arbitration:** one Opus single-shot call per issue that has disputes. It gets that issue's images, and each
  disputed row with both readings, and answers the printed price or NONE.
  - The calls were actually run: 19 calls, $0.47.
  - Arbitration cost is counted as the issue's uncached call (the test's pairs shared a warm cache).
- **Final rows** = the rows the two readers agree on canonically + Opus's answers.

| pair | A | B | both right | both agree but WRONG: same reading / both missed | disagree (one right) | extras both share / one side | raw disagreements → resolved by canonicaliser → left for Opus | final /225 | $/issue: readers + arbitration |
|---|---|---|---|---|---|---|---|---|---|
| Sonnet r1 + r2 | 202 | 214 | 201 | **4 / 5** | 15 (14) | 0 / 1 | 37 → 21 → **16** (4 issues) | **215** (+3 extra) | 0.045 + 0.009 = **0.055** |
| Sonnet r1 + r3 | 202 | 213 | 200 | **3 / 5** | 17 (15) | 0 / 1 | 59 → 41 → **18** (6 issues) | **215** (+2) | 0.042 + 0.014 = **0.056** |
| Sonnet r2 + r3 | 214 | 213 | 211 | **3 / 5** | 6 (5) | 0 / 2 | 44 → 36 → **8** (4 issues) | **214** (+4) | 0.036 + 0.009 = **0.044** |
| Opus lean earlier + re-run | 219 | 218 | 216 | 2 / 0 | 7 (5) | 0 / 0 | 11 → 5 → **6** (5 issues) | **220** (+0) | 0.153 + 0.010 = **0.163** |
| *Opus lean alone* | | | | | | | | *219* | *0.072-0.081* |

**Reading the table:**
- **Correlated errors:** the two Sonnet readers share 8-9 wrong rows per pair.
  - 5 are the Ravenna rows outside the zoom (an input gap).
  - 3-4 are the same wrong reading in both, and they repeat in every pair:
    - Lancaster Wheat `95@1 00`, which the adjudicator read `95@1 60`. Opus lean's re-run read `95@1 00` too.
    - Gallipolis Molasses `80 to 09`, where the reference has `80 to 0?` (a low-confidence verdict).
    - Gallipolis Flax Seed `1 50 to 1 60`, where no "to" is printed. Its digits are the same, so it is wrong only
      under the strict scorer.
    - Once, Apples `2 00 to 3 00` (reference `2 ?0`).
  - So there are 2 real correlated misreads per pair, plus the 5-row input gap.
  - Two Opus readings share 2.
- **What the canonicaliser resolves:** 57-70% of raw disagreements are spacing, decimal point, range-separator or
  label-split differences.
- **What is left** is mostly whole files (run 1's invalid Delaware file: 11 rows, all of which Opus filled correctly),
  then `?`-vs-digit cases. On those Opus sometimes keeps the `?` (Eggs `?2@25`, pickerel `6,0?`), which scores as
  wrong against the adjudicated reading.
- **"Opus lean + a second Opus reading"** here means two Opus lean readings + the same arbitration. Production's
  second reading is used to clear models (`compare_checks.py`), so 220 is what it would reach if used this way. Its
  cost assumes every issue is read twice; production reads twice only issues with local reports.

## Cost at about 300,000 issues (per-issue $ from these 13 issues, retries included)

| set-up | rows /225 | $/issue | 300k issues | vs Opus lean |
|---|---|---|---|---|
| Opus lean (production) | 219 (218 re-run) | 0.072 (0.081 re-run) | **$21.6k** ($24.2k) | |
| Opus single, no local call + lookup | 209 | 0.062 | $18.7k | -$2.9k |
| **Sonnet single, no local call + lookup** | **209.7 mean (202-214); 213-214 on valid files** | **0.0205** | **$6.2k** | **-$15.4k (-72%)** |
| Sonnet × 2 + Opus on disagreements | 214-215 | 0.044-0.056 (mean 0.052) | $15.5k | -$6.1k |
| Opus lean × 2 + Opus on disagreements | 220 | 0.163 | $48.8k (all issues read twice) | +$27k |
| Haiku single, no local call + lookup | 192 | 0.0035 | $1.1k | |

## Recommendation
- **The owner was right that the local call should leave the reader.**
  - With it gone, Sonnet single-shot stopped dropping whole reports: 213-214/225 on valid files across 3 runs,
    against 156-196 with the call.
  - The lookup reproduces the reference's local set exactly, and the readers' flags 97-99% of the time.
- **Sonnet single + lookup cannot yet replace Opus lean one-for-one.** Measured here: mean 209.7 against 219 (-4%),
  or about -2.5% on valid files.
- **Two cheap fixes would close most of the measured gap:**
  1. **More zoom padding** above a report (the 5 Ravenna rows, lost by every single-shot arm).
  2. **A deterministic repair before the validator.** For example, join a bbox written as 4 TAB fields, and swap
     inverted coordinates. Two of the three invalid Sonnet files seen in these tests (Delaware, Canton) were of this
     kind, and a retry with the error list did not always fix it.

  With both, the runs here would score about 218-219/225, the same as Opus lean. That projection still has to be
  measured.
- **Sonnet × 2 + Opus arbitration does not pay.** It reaches 214-215 for $0.052 an issue. That is 2.5× Sonnet single
  for +2-5 rows, and still below Opus lean, because the shared misses are an input gap that a second reading of the
  same zoom cannot see.
- **Next step:** apply the two fixes, then run Sonnet single + lookup on a larger, newer sample (not only 1870, and
  with the current `[bracket]` digit rule). Switch if it holds within about 1% of Opus lean. Expected saving at 300k
  issues: about **$15k (72%)** of the local-market reading bill. The owner must also decide the terminal_near question
  above (St. Joseph / Cleveland / Toledo next door: local or terminal?).

## Caveats
- **Small sample:** 13 issues, all 1870, 225 rows. Variance: 3 Sonnet runs; Opus and Haiku 1 run each under the new
  prompt.
- **The adjudicated reference is still Opus-made.** Its 4 corrections and 22 lumber rows come from a blind Opus
  adjudicator (`adjudication.md`). The owner's hand grades are the independent check.
- **Prompt rules:** all new runs use the old `?` rule (fe8234a6ab). The current branch rule (best reading, doubtful
  digits in [brackets]) would likely remove most `?` disputes for every arm.
- **Earlier runs are rebuilt from row diffs,** made on repaired text (`local_tsv_fix`). Haiku's earlier score is
  therefore of its repaired output.
- **The canonicaliser's label rule** (per-unit words, a leading section word, one-letter typos) was also applied to
  matching against the target. That is why Haiku's earlier score reads 190 here, not the 137 of `cheap_models.md`:
  many of its misses were `Sugar|per pound Cuba` against `Sugar|Cuba`.
- **The lookup is a prototype:**
  - GNIS lacks extinct or renamed places (Orford, Iowa).
  - LoC coordinates for multi-town titles sit at one town.
  - The 15/50/30-mile limits were not tuned beyond these samples.
