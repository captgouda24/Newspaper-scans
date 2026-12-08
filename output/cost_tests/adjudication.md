# Blind adjudication of the cheap-model local-market disagreements (2026-12-08)

Question: of the gap between Sonnet single-shot (196/225) and the production Opus lean reader (212/225) in `cheap_models.md`, how much is real Sonnet error and how much is error in the reference, which is itself one Opus reading that nobody checked by hand?

Script: `scripts/experiments/adjudicate_cheap.py` (items, crops, ask, report, grade). Per-row table: `adjudication.csv`. Hand-grading page for the owner: `grade/index.html`.

## Headline

| reader | as scored in `cheap_models.md` (vs one unchecked Opus reading) | adjudicated, label splits counted wrong (as the scorer does) | **adjudicated, label splits counted right** | adjudicated, label splits right, Tama City lumber list out of scope |
|---|---|---|---|---|
| Sonnet single-shot | 196/225 | 222/247 | **235/247** | **213/225** |
| Opus lean (production run) | 212/225 | 214/247 | **219/247** | **219/225** |

- **The reference was wrong on 4 of the 14 distinct price disagreements, and it left out a 22-row price list.**
  Most of the 16-row gap between Sonnet (196) and Opus (212) is scoring and reference error, not Sonnet misreading.
- **Sonnet's 36 "extras":**
  - 13 are the same printed row with the same price under a differently split label (`Hides | flint` vs
    `Hides flint`, `Wheat | 2` vs `Wheat | No. 2`, `Honev` vs `Honey`, and one row whose label the zoom cut off).
  - 22 are real printed prices the reference missed: the whole "Price Current of Lumber, etc. TAMA CITY" list
    (lumber, shingles, lath, pickets) on page 3 of sn87058333 1870-08-25. The adjudicator confirmed every one, all
    with high confidence. Whether a lumber dealer's list belongs in local market prices is a scope call: the
    production rules list "wood" but not building materials. With the list counted, Sonnet beats Opus lean (235 vs
    219 of 247). With it ruled out of scope, Opus lean still leads by 6 (219 vs 213 of 225).
  - 1 is a misread commodity: Sonnet's `Hens, live 7c` is the reference's `Hogs, live 7c` (Toledo). The adjudicator
    sided with "Hogs" (medium confidence: the word is damaged).
- **"Differ" (same row, different price), which way they went:**
  - Sonnet, 11: reference right 7, Sonnet right 4.
  - Opus lean, 8: reference right 5, Opus lean right 3.
  - The reference's errors are all over-cautious `?`s on digits that can be read: Flour `2?75@3.25` (2 75@3.25),
    Oats `4?` (48), Oats `30to?5` (30to35), Wheat `95@1 ?0` (95@1 60). The readers' errors are mostly `?`s too, put
    on digits the adjudicator could read: Eggs `?2@25`, white fish `7,0?`, Dried Peaches `1?`, Dried Apples `?` for
    the printed `0`, Hogs `7to7?` for `7to7¾`, and Apples `2 60` where the adjudicator kept `2 ?0`. Then come Flax
    Seed `1 50 to 1 60` where no "to" is printed, Coffee `21@23` for `21@25`, and Molasses `80 to ?9` for `80 to 0?`.
- **Sonnet's 18 "missed":**
  - 13 are the label splits above.
  - 1 is Hogs → Hens.
  - 4 are in the Ravenna report (sn83035083): Wheat, Rye, Butter and Cheese. The report's top lines lie above the
    pre-fetched zoom (the rebuilt zoom starts at y = 0.757, the report at 0.740).
  - Sonnet single-shot cannot fetch more images. It saw the Oats price on the cut edge and wrote `label cut off 40`.
    Opus lean fetched another zoom itself.
  - So these 4 are an input gap of the single-shot design (fixable with more zoom padding), not misreading.
- **What remains of Sonnet's deficit** (lumber out of scope, labels forgiven, 225 rows): 12 rows wrong against 6 for
  Opus lean. Sonnet: 4 cut-off Ravenna rows, 7 prices, 1 commodity. Opus lean: 6 prices.


## How the disagreements were settled

| reader | kind | n | reference right | reader right | both wrong | not printed | illegible |
|---|---|---|---|---|---|---|---|
| Sonnet single-shot | differ | 11 | 7 | 4 | 0 | 0 | 0 |
| Sonnet single-shot | missed | 4 | 4 | 0 | 0 | 0 | 0 |
| Sonnet single-shot | commodity differs, same price | 1 | 1 | 0 | 0 | 0 | 0 |
| Sonnet single-shot | extra | 22 | 0 | 22 | 0 | 0 | 0 |
| Sonnet single-shot | label only (same price; commodity/grade split differently or one-letter spelling) | 13 | not adjudicated | | | | |
| Opus lean (production run) | differ | 8 | 5 | 3 | 0 | 0 | 0 |
| Opus lean (production run) | label only (same price; commodity/grade split differently or one-letter spelling) | 5 | not adjudicated | | | | |

## Did the earlier runs reproduce?

The raw outputs in `work/cost_tests/cheap/` and the inputs in `work/model_tests/market_local/combined_prod/` were not
on this disk. So:
- The inputs were rebuilt with `market_local_test.py prepare --dir work/model_tests/market_local/combined_prod
  --compact --tsv` (same regions code; the page images now come from the staged JPEG shards on Hugging Face
  before LoC, which the earlier run did not do).
- The two arms were re-run with the harness at the commit that wrote `cheap_models.md` (fe8234a6ab, a detached
  worktree), because the current branch has since changed the reader prompt (digits in [brackets]).
- Cost $1.37: Sonnet single $0.32, Opus lean $1.05.

| arm | earlier run (strict, repaired) | re-run | differ / missed / extra (re-run) |
|---|---|---|---|
| Opus lean | 212/225 | **208/225** | 9 / 8 / 8 |
| Sonnet single | 196/225 | **156/225** (173 with labels joined) | 5 / 64 / 39 |

- **Opus lean reproduces** within the ±5 reader noise in `cheap_models.md`. Its disagreements are the same kind:
  label splits, the same `?` rows (Flour, Oats `4?`, Dried Apples, Dried Peaches), and Wheat `95@1 00`.
- **Sonnet single-shot did not reproduce (-40 rows).** Its readings of the prices were as good as before. The loss
  is in decisions about whole reports:
  - It marked the St. Joseph column of the White Cloud table distant (-20 rows). St. Joseph, Mo. is across the
    river from White Cloud, Kan.
  - It marked Toledo distant (-17 rows). This is Toledo, Iowa, next to Tama City, not Toledo, Ohio.
  - It wrote an inverted bbox on the Canton report, so the validator rejected the file (-6 rows).
  - It again read the Tama City lumber list (22 rows) and the Ravenna report again lost its top lines.
- So Sonnet's per-row reading is close to Opus's, but its local/distant calls vary from run to run. The earlier
  196 was a good draw. This variance matters more for a switch decision than the gap in reading.
- The disputed rows above are the **earlier** runs' disagreements, taken from the row diffs stored in
  `cheap_models_results.json`. The re-runs were used only for the readers' own wording of rows (labels such as
  "1st Clear all thicknesses") and as the reproducibility check.

## Caveats
- **The adjudicator is Opus too**, the same model as the reference. It worked blind, from a different crop (a
  native-resolution LoC IIIF crop of 3-4 lines, not the 75% zoom), and it overruled the reference on 4 prices and
  22 left-out rows. Still,
  errors shared by Opus readings would survive. The owner's hand grades (`grade/`) are the independent check.
- Only disputed rows were adjudicated. Rows where both readers agree with the reference count as right, so
  errors common to all three readings are not measured.
- Three verdicts are low confidence: Molasses (reference `80 to 0?` kept), Apples, Green (reference `2 ?0` kept
  over Opus lean's `2 60`), and Hogs/Hens (medium). Several `?`-vs-digit verdicts are medium.
- Under the current branch's rule (best reading of every digit, doubtful digits in [brackets], `?` only for a digit
  that cannot be read at all), most `?` disputes would read the same digit. Both the reference and the readers lose
  rows here only through the old `?` convention.
- One run per arm, 13 issues, all 1870.

## Every adjudicated question

X/Y order was random per question; the adjudicator never saw which reader wrote which reading. "model" = the reader(s) in the last column.

| id | issue | row | reference | model reading | readers | Opus verdict | reading | conf. | why |
|---|---|---|---|---|---|---|---|---|---|
| q8d86aff4 | sn82015486_18700113e1 p3 | Flour (per 100) | 2?75@3.25 | 275@3.25 | sonnet, opus | model | 2 75@3.25 | high | The digits 2, 7, 5 and 3.25 are all clearly printed; the only gap is a faint or missing decimal point, not an unreadable digit. |
| qd2e000bc | sn83035083_18700113e1 p2 | Eggs | 22@25 | ?2@25 | sonnet | reference |  | high | The Eggs line clearly reads 22@25, and both leading digits are legible. |
| qb2f04ffe | sn83035083_18700113e1 p2 | Wheat | $1 10 | absent | sonnet | reference |  | high | The Wheat line clearly reads "$1 10". |
| q86e70655 | sn83035083_18700113e1 p2 | Rye | 90 | absent | sonnet | reference |  | high | The Rye line clearly reads "Rye....90" in the price column. |
| qf05e6c5f | sn83035083_18700113e1 p2 | Butter | 25@28 | absent | sonnet | reference |  | high | The Butter line clearly reads '25@28'. |
| q384416df | sn83035083_18700113e1 p2 | Cheese, dull | 10@14 | absent | sonnet | reference |  | high | The line clearly reads "Cheese, dull......10@14". |
| qcc534f2c | sn83035174_18700413e1 p3 | Oats (per bushel) | 4? | 48 | sonnet, opus | model |  | medium | The Oats price reads as 48; the second digit has a closed, rounded top unlike the flag-topped 5 in Rye's 75. |
| q8bedda6c | sn83035174_18700413e1 p3 | No. 1 white fish (per barrel) | 7,00 | 7,0? | sonnet | reference |  | medium | The last digit is clipped at the right edge, but its visible curved outline matches a 0, giving 7,00. |
| qa5373dfa | sn84024207_18700113e1 p3 | Wheat (bu.) | 95@1 ?0 | 95@1 60 | sonnet | model |  | medium | The Wheat line reads 95@1 60; the slightly broken digit is still recognizably a 6, like the 6s elsewhere in the column. |
| qdd578f9c | sn84024207_18700113e1 p3 | Dried Apples (lb.) | 0 | ? | sonnet, opus | reference |  | medium | Only a single clear '0' is printed after the dotted leader for Dried Apples, though a faded leading digit cannot be fully ruled out. |
| qd33fa0c2 | sn84024207_18700113e1 p3 | Dried Peaches | 13 | 1? | sonnet, opus | reference |  | medium | The price reads '13'. The 3 sits slightly low but is clearly legible, and 13 cents per lb is plausible for dried peaches in 1870. |
| qa58e64b4 | sn85038121_18700120e1 p2 | Flax Seed (per bushel) | 1 50 1 60 | 1 50 to 1 60 | sonnet, opus | reference |  | high | The Flax Seed line reads '1 50' and '1 60' with no 'to' printed between them, unlike the lines above and below. |
| qbeee78df | sn85038121_18700120e1 p2 | Molasses, N. O. choice (per gal) | 80 to 0? | 80 to ?9 | sonnet | reference |  | low | The first digit of the upper price reads as 0 and the second is too broken to identify, which matches X; Y's trailing 9 is not clearly printed. |
| q0f369a3f | sn87058333_18700825e1 p3 | Hogs, Live | 7to7¾ | 7to7? | sonnet | reference |  | medium | The small fraction after the second 7 reads as ¾ (3 over 4), so the digit is legible and matches 7to7¾. |
| qfb01d19e | sn87058333_18700825e1 p3 | Oats (per bushel) | 30to?5 | 30to35 | sonnet, opus | model |  | medium | The second figure is partly broken, but its visible strokes fit a 3, giving 30to35, a plausible range. |
| q20cf1b79 | sn87058333_18700825e1 p3 | the commodity on the line priced 7c (which word is printed?) | Hogs, live: 7c | Hens, live: 7c | sonnet | reference |  | medium | The damaged word reads 'H?cgs' with a descender like 'g', which fits 'Hogs' better than 'Hens', and live hogs at 7c fits 1870 prices. |
| q3194cc37 | sn87058333_18700825e1 p3 | Lumber, 1st Clear all thicknesses | absent | $63 00 | sonnet | model |  | high | The line clearly reads '1st Clear all thicknesses, ....$63 00'. |
| q3650522b | sn87058333_18700825e1 p3 | Lumber, 2d Clear all thicknesses | absent | 53 00 | sonnet | model |  | high | The line '2d Clear all thicknesses' clearly shows the price 53 00. |
| q3e170fe0 | sn87058333_18700825e1 p3 | Lumber, 3d Clear all thicknesses | absent | 38 00 | sonnet | model |  | high | The line '3d Clear all thicknesses' clearly shows the price 38 00. |
| qfc28d32a | sn87058333_18700825e1 p3 | Lumber, No. 1 Dressed Flooring | absent | 42 00 | sonnet | model |  | high | The line clearly reads 'No. 1 Dressed Flooring, ........ 42 00'. |
| q7dc63ed3 | sn87058333_18700825e1 p3 | Lumber, No. 2 Dressed Flooring | absent | 32 00 | sonnet | model |  | high | The line clearly reads 'No. 2 Dressed Flooring, ........ 32 00'. |
| q8ce06d8a | sn87058333_18700825e1 p3 | Lumber, Clear Dressed Siding | absent | 27 00 | sonnet | model |  | high | The Clear Dressed Siding line shows 27 00; the first digit is a little smudged but reads as 2. |
| q8b38940b | sn87058333_18700825e1 p3 | Lumber, 2d Clear Dressed Siding | absent | 21 00 | sonnet | model |  | high | The line '2d Clear Dressed Siding' clearly shows the price 21 00. |
| q49ba5d07 | sn87058333_18700825e1 p3 | Lumber, Stock Boards Dressed | absent | 31 00 | sonnet | model |  | high | The line 'Stock Boards Dressed' clearly shows the price 31 00. |
| q2bcc353c | sn87058333_18700825e1 p3 | Lumber, Battens Dressed | absent | 32 00 | sonnet | model |  | high | The line 'Battens Dressed' clearly shows the price 32 00. |
| q97489654 | sn87058333_18700825e1 p3 | Lumber, Battens O. G. or Beveled | absent | 43 00 | sonnet | model |  | high | The line clearly reads "Battens O. G. or Beveled, ........ 43 00". |
| q4b37084f | sn87058333_18700825e1 p3 | Lumber, Stock Boards and Battens Rough | absent | 28 00 | sonnet | model |  | high | The line 'Stock Boards and Battens Rough' clearly shows 28 00. |
| qfb9c2b18 | sn87058333_18700825e1 p3 | Lumber, Common Boards 12 and 14 foot | absent | 23 00 | sonnet | model |  | high | The line clearly reads 'Common Boards 12 and 14 foot...... 23 00'. |
| q88cb1865 | sn87058333_18700825e1 p3 | Lumber, Common Boards 16 foot and over | absent | 21 00 | sonnet | model | 21 00 | high | The line 'Common Boards 16 foot and over.. .. 21 00' is clearly printed. |
| q53ff62ae | sn87058333_18700825e1 p3 | Lumber, Fencing | absent | 22 00 | sonnet | model |  | high | The Fencing line clearly shows 22 00 printed at the end of the leader dots. |
| q235ee408 | sn87058333_18700825e1 p3 | Lumber, Joist, Studding and Timber 12 and 14 foot | absent | 23 00 | sonnet | model |  | high | The 12 and 14 foot entry continues onto the line 'foot, ........ 23 00', so its printed price is 23 00. |
| q1531c3f4 | sn87058333_18700825e1 pNone | Lumber, Joist, Studding and Timber 16 foot | absent | 22 00 | sonnet | model |  | high | The line 'Joist, Studding and Timber, 16 foot,.' clearly ends with the price 22 00. |
| q9388e77f | sn87058333_18700825e1 p3 | Lumber, For each add'l foot over 16 (per M) | absent | 1 00 | sonnet | model |  | high | The line 'For each add'l foot over 16 per M,...' clearly shows the price 1 00. |
| q3f08308f | sn87058333_18700825e1 p3 | Shingles, "A" Shingles | absent | 4 70 | sonnet | model |  | high | The "A" Shingles line clearly shows 4 70. |
| q64c6d23e | sn87058333_18700825e1 p3 | Shingles, No. 1 Shingles | absent | 2 50 | sonnet | model |  | high | The No. 1 Shingles line clearly shows the price 2 50. |
| q2487d769 | sn87058333_18700825e1 p3 | Lath | absent | 3 70 | sonnet | model |  | high | The Lath line clearly shows the price 3 70. |
| qc12ede1c | sn87058333_18700825e1 pNone | Lumber, Square Pickets (per M) | absent | 26 00 | sonnet | model |  | high | The line clearly reads 'Square Pickets per M, ... 26 00'. |
| q2ed93d92 | sn87058333_18700825e1 pNone | Lumber, Flat Pickets | absent | 21 00 | sonnet | model | 21 00 | high | The image clearly prints "Flat Pickets, ........ 21 00". |
| q78c9d201 | sn82015486_18700113e1 p3 | Coffee | 21@25 | 21@23 | opus | reference |  | high | The Coffee price in the column both candidates refer to is printed as 21@25, with a clear final 5 and not a 3. |
| qf9d3d374 | sn85038121_18700120e1 p2 | Apples, Green (barrel) | 2 ?0 to 3 00 | 2 60 to 3 00 | opus | reference |  | low | The digit after the 2 is printed as an open C-like glyph that could be a broken 0 or a 6, so it cannot be read with certainty. |

## Method
1. **Disputed rows.**
   - Source: the row diffs stored for `local/single_sonnet` and `local/prior_opus` in `cheap_models_results.json`,
     in the scorer's normalised form (commodity|grade, price).
   - A missed and an extra row with the same price, whose labels are the same text split differently, differ by
     one letter, or where one label is "cut off", are **label only**. They are listed in the CSV but not
     adjudicated.
   - The rest became 40 questions: Flour, Oats, Dried Apples, Dried Peaches and Flax Seed are shared by both
     readers.
   - Raw wording comes from the reference JSON and from the re-run. A reader's value is shown in the reference's
     layout (spaces, `$`, decimal point) so the format does not give away the source.
2. **Locating the line.**
   - The LoC ALTO OCR of the page is searched within the report's bbox (or, for rows with no box, every
     pre-fetched zoom): fuzzy match of the commodity words plus the price digits.
   - Every crop was checked by eye on contact sheets. Two were on the wrong line and were set by hand
     (`OVERRIDES` in the script): Lancaster Dried Apples, and Toledo Hogs/Hens.
3. **Crops.**
   - The report region is fetched at native resolution from LoC IIIF with `fetch_page_tiles.py`'s rate-limited
     `fetch_region` (`loc_rate`, no UA changes): 40 requests.
   - The tight crop is the line ±0.9 line heights across the full report width, upscaled to at least 900 px wide.
   - The wide crop adds about 12 lines of context. Page boxes are in the CSV (`line_box`, `region_box`).
4. **Adjudication.**
   - One `claude -p --model opus --effort medium --tools ""` call per question, with one message: the tight crop,
     the commodity label and market, and the two candidates in random order as X/Y.
   - A missing reading is shown as "(no price printed for this item here)".
   - Answers: X, Y, both_wrong (+ reading), neither_present, illegible.
   - Cost $0.51 (44 calls, including 4 re-asked after a label fix).
   - For the Hogs/Hens line the label shown was neutral: "the commodity on the line priced 7c".
5. **Scoring.**
   - Rows nobody disputed count as right for both readers.
   - A disputed row counts in the denominator if the verdict says a price is printed (X/Y/both wrong). A reader is
     right on it if it holds the winning reading.
   - The adjudicated reference therefore has 225 + 22 accepted extras = 247 rows. No reference row was ruled not
     printed or illegible.

## Hand grading
`output/cost_tests/grade/index.html`: open it locally (static; crops in `grade/crops/`, 8 MB).
- 40 shuffled, blind cards with keys 1-5 and arrows. Answers stay in the browser.
- "Download CSV" saves `item_id,choice,note`. "Reveal" unblinds the cards, shows agreement with the Opus
  adjudicator, and recomputes both readers' scores from the owner's verdicts.
- The blind key is `grade/key.json`.
