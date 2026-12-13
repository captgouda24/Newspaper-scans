# Dun Reference Books: switch to Sonnet 5.5 single-shot (2026-12-07)

**Decision (owner):** read Dun pages with Claude Sonnet 5.5 single-shot, plus a validator and an Opus re-read of the
flagged lines. This note shows the regression and replication tests run before switching.

**Result: switched.**
- Rating codes:
  - On the 3 gold pages, every readable capital and credit code is right.
  - On 4 new page sides, Sonnet agrees with the production Opus reader on 99.9% of codes. Checked against the image,
    Sonnet was right in 5 of the 6 code disagreements.
- Cost: **$0.50 per page side** at list price, Opus fixes included, against $1.10 for the Opus workers on the same pages.
- Weak spot: unusual surnames in the narrow 1918-24 columns. On a 1923 Chicago page Sonnet got 98.6% of names and
  Opus 99.5%.

## What a volunteer runs
The volunteer's Claude runs only these scripts. It does not open crops, dispatch workers or edit transcriptions.

```bash
W=work_dun/<task_id>; mkdir -p $W/crops
for i in <images>; do python3 scripts/dun/crops.py <loc_id> $i $W/crops; done
python3 scripts/dun/read_images.py --task-dir $W --loc-id <loc_id> --edition <edition_date> --images <images>
python3 scripts/dun/build_rows.py $W --edition <edition_date> --loc-id <loc_id> --state <state_hint> --towns-from-index
python3 scripts/dun/town_index.py <loc_id> <first image - 1> <last image> --crops $W/crops --cache $W/ocr --out $W/town_index.csv
python3 scripts/dun/assign_towns.py $W/rows.csv $W/town_index.csv --crops $W/crops --cache $W/ocr --replace --out $W/rows.csv
```
Then submit with `--notes "reader: sonnet-5.5 single-shot + opus fix; ..."`. Full steps are in
`work/types/dun_refbook_pages.md`.

## The reader (`scripts/dun/read_images.py`)

### Reading
- One `claude -p --model sonnet --effort low` call per printed page side. All 15 crops of the side go in ONE message,
  with no tools.
- The prompt is exactly the "single" arm of the cost test on main (`scripts/experiments/cheap_models.py`, commit
  fe8234a6):
  - the same system prompt;
  - the rules of `scripts/dun/dun_prompt.md`;
  - the CROPS sentence, now listing columns 1-5;
  - `crop <name>` labels;
  - the `=== <crop name>` reply format and the `C|sure/unsure` line.
- Flags: the market lanes' minimal set:
  - `--setting-sources ""`, `--strict-mcp-config` and `--disable-slash-commands`;
  - `--no-session-persistence`;
  - `--permission-mode dontAsk` and `--settings .claude/settings.json`;
  - `FORCE_PROMPT_CACHING_5M=1` and `CLAUDE_CODE_MAX_OUTPUT_TOKENS=64000`.
- Up to 4 calls run at once.
- **Why a side and not a whole image:**
  - The API limits each image to 2000 px a side once a message holds more than 20 images. The full-resolution crops
    are up to about 2300 px tall, so 30 crops in one message would break the limit.
  - A side (15 crops) stays within the conditions the cost test measured.
  - Both sides of an image are read in parallel.
- A crop missing from the reply is re-read on its own. This did not happen in the tests.

### Validator
Every F| line is checked for:
- a capital code in the allowed list (AA ... M);
- a credit code in the allowed list (A1 ... 4);
- a capital→credit pair that the edition's key (`data/dun/keys_ratings.csv`) allows;
- exactly 6 fields after `F`;
- no field shift: no rating code in the trade, name or notes field, and no rating glued to the end of the trade.

Lines that end in extra empty fields are trimmed, not flagged.

### Fix
- Each crop with flagged lines goes to `claude -p --model opus --effort low` single-shot, with that crop and its flagged
  lines. The corrected lines replace the flagged ones.
- If a line still fails, the script moves values between fields, but only when exactly one move makes the line pass.
  It never changes a value. This fixed `See Atlanta.` notes that both models put in the credit field.
- Otherwise the line keeps Opus's reading, plus an `X|validator: ...` note. No line needed this in the tests.

### Log and restarts
- `reader.json` holds the reader name, the models served (`claude-sonnet-5-5`, `claude-opus-5-5`), the cost, the counts
  per side and the meter. The logs of these tests are in `logs/`.
- The script can be restarted: finished sides and fixes are kept.
- It stops with exit code 3 on a usage refusal and does not retry.

## Regression: the 3 gold pages (802 hand-adjudicated lines)
- The crops are from the branch's `crops.py` (the cost test's copies).
- The whole printed left page was read, as one 15-crop side, and only the gold columns were scored.
- Scoring:
  - `heldout_eval.py`'s alignment for all three pages;
  - `score_gold.py` for the calibration page.

| page | rows found | firm name | trade | capital | credit | town (index) | flagged → fixed | $ read + fix |
|---|---|---|---|---|---|---|---|---|
| Ohio 1905 (p.171 L, c2-3) | 232/232 | 232 | 232 | 232 | 232 | 223/228 | 1 → 1 | 0.32 + 0.03 |
| Iowa 1910 (p.300 L, c1-2; calibration) | 280/280 | 279 | 279 | 280 | 280 | 269/269 | 1 → 1 | 0.30 + 0.03 |
| Indiana 1920 (p.317 L, c2-3) | 290/290 | 286 (of 289 readable) | 283 | 288 (all 288 readable) | 290 | 289/290 | 57 → 57 | 0.34 + 0.40 |
| **total** | **802/802** | **797 (99.4%)** | **794 (99.0%)** | **800/800 readable (100%)** | **802 (100%)** | **781/787 (99.2%)** | 59 → 59 | **$0.47 a side** |

- **Calibration scorer** (`score_gold.py`, 1910 page): pass. Recall 1.0, names 0.996, capital 1.0, credit 1.0,
  town 1.0.
- **Remaining errors.**
  - Names: Brauncker/Braucker, Gugle/Gugie, Johnstone/Johnestone and Morvi/Moryl.
  - Trades: Res't/Rest't, Implts/Impts ×2, Dirs/Dlrs, Pig/Plg, and Rep/&c. Two more gold cells are `?`.
  - No code errors.
- **1920 page fixes.** Here Sonnet put 47 credit-only ratings one field to the right, into notes. With 15 crops per
  message it did this; with 6 crops in the cost test it did not.
  - The validator flagged all 47, plus 10 other lines, and Opus corrected all of them, for $0.40.
  - This is the prompt sensitivity the cost test warned about. The safety net catches it because a shifted code always
    lands in a field where a code is not allowed.
- **Towns via the index.** Step 4b had only been checked on the 1910 calibration page. At first it put 62% of these
  towns right:
  - 1905: 89%. A short firm name ("Harris J. T.") matched a different firm two inches lower, and every later row of
    the column was placed after it.
  - 1920: 6.5%. The 1918-24 type prints headings the OCR reads as `LAKETON Wabash Co.` (no comma),
    `LAPEL. Madison Co.`, `LAKEVILLE. st. Joseph Co.`, and the two-line `LAPORTE,` / `LAPORTE CO.—1 C`. The heading
    pattern missed all of them.
  - Fixed in `town_index.py` and `assign_towns.py`, in commit 85b41d66: **99.2%** (1910 still 100%).
  - The 6 remaining misses are KINGSTON CENTER (3 rows; the index has no such heading), KIRKWOOD (1), KYLE (1) and
    LAPEL (1).
  - The reader's own towns, kept in `town_worker`, score 781/787 too. Their errors are elsewhere: 6 Davenport rows put
    under CUMMING.

## Replication: 4 new page sides, Sonnet + validator vs the production Opus reader
- Pages: printed left pages, from four decades and states, none of them gold pages:
  - Georgia 1902 (`jan1902v135p1` image 121);
  - North Carolina 1908 (`jan1908v159p2` image 122);
  - Colorado 1916 (`jan1916v191p1` image 120);
  - Chicago 1923 (`jan1923v219p2` image 122).
- Opus: the production reader. That is a `scan-worker`, Opus low, given the guide's brief limited to the page side, run
  headless (`harness/opus_lean.py`).
- Rows from both readers went through `build_rows.py` and were aligned by firm name within each column
  (`harness/agree.py`).
- Every disagreement was checked against the crop (`harness/montage.py` cuts the strips).

| page side | lines (S/O) | paired | name agree | trade agree | capital agree | credit agree | Sonnet $ (read + fix) | Opus $ |
|---|---|---|---|---|---|---|---|---|
| 1902 Georgia | 621 / 622 | 621 | 615 | 621 | 621 | 620 | 0.46 + 0.22 | 0.97 |
| 1908 North Carolina | 672 / 672 | 672 | 671 | 670 | 672 | 672 | 0.30 + 0.11 | 0.96 |
| 1916 Colorado | 634 / 634 | 634 | 633 | 634 | 632 | 632 | 0.45 + 0.00 | 1.43 |
| 1923 Chicago | 841 / 841 | 841 | 822 | 840 | 840 | 841 | 0.54 + 0.03 | 1.02 |
| **total** | 2768 / 2769 | 2768 | **2741 (99.0%)** | **2765 (99.9%)** | **2765 (99.9%)** | **2765 (99.9%)** | **$0.53 a side** | **$1.10 a side** |

### Who was right (checked on the crop)

| field | Sonnet wrong | Opus wrong | unclear |
|---|---|---|---|
| **rating codes** (6 cells, 4 lines) | 1: Brenner Aaron, "D G & R E" read as trade "D G & R" + capital E (1923) | 5, all with Sonnet right on the print: 1916 Barnes Andrew W. (unrated; Opus gave it the next line's G 3) and Bateman-Dobbin Shoe Co. (G 3; Opus gave it the next line's E 2½), a one-line slip; 1902 Goldin D. (H 3½, faint; Opus left the credit blank) | 0 |
| **missing line** | 1: David G. M., G. S. K 4 (1902) | 0 | |
| **firm names** (27) | 15: 1923 ×12 (Adomowicz, Armormino, Baglinca, Battlo, Berman, Diciancia, Bogchuck, Boguszensby, Gioranni, Boyaljy, Bardogiy, Robert), Huie, Dunie, Smihula | 8: 1902 Groodzinsky, Heard, Shappel, Cochakus; 1923 Ahlemyer, Gangiohiodo, Bochmiale, Ippollito | 4: Chavous/Clavous, Steckman/Stockman, Tre.s/Treiss, Bournique/Bourmique |
| **trades** (3) | 2: added "Gro" where no trade is printed (Toisnot Grocery Co.), and the Brenner split above | 1: printed "Mrs." (a misprint) written as "Mfrs." | |

- **Rating codes.**
  - Sonnet made 1 code error in 2,769 lines, and lost 2 more codes with the dropped line: 99.9%.
  - Opus made 5 code errors (2 capital, 3 credit): 99.9%.
  - Sonnet is at least as good on codes, so the switch criterion (about 99% on codes) is met.
- **The validator cannot catch two kinds of error:**
  - a dropped line;
  - a misread that is still a legal code (Brenner's "E" with no credit is legal).

  Both kinds are rare: 1 of each in 2,769 lines.
- **Names.**
  - Sonnet is a little worse overall: 15 against 8 errors on 2,768 lines (99.5% against 99.7%).
  - Almost all of its errors are on the 1923 Chicago page: long, unfamiliar surnames in the narrow 1918-24 type.
  - On 1902-1916, Sonnet made fewer name errors than Opus (3 against 4).
- **Flagged and fixed lines:**
  - 1902: 13, all notes such as "See Atlanta." in the wrong field. Opus put 3 of them in the credit field too; the
    script moved those to the notes field.
  - 1908: 4.
  - 1916: 0.
  - 1923: 1.
- **What the volunteer's Claude did:** nothing but run the script. No subagents and no crop views.

## Cost and spending
- **Per page side, at list price:**
  - Sonnet reader with Opus fixes: $0.33-0.74, **$0.50 average** over 7 sides (reading $0.38, fixes $0.12).
  - Production Opus scan-worker on the same 4 sides: $0.96-1.43, **$1.10 average**. That matches the $1.07-1.28 measured
    earlier.
  - Saving: about 55% per side.
  - Sonnet's reading cost varies with its output: 21-38k tokens a side, part of it thinking.
- **At scale:** the 66,012 queued page sides would cost about $33k with Sonnet, against about $73k with the Opus
  workers.
- **This test's spending:**
  - Sonnet reading: $2.71.
  - Opus fixes: $0.85, including one re-fix after a prompt change.
  - Opus production comparison: $4.38.
  - Total: **about $7.9**.
  - The seven-day meter read 96% at the start and **97%** at the end (shared account). Model runs stopped there.

## Caveats
- One run per page side, and 7 page sides in all.
- The replication compares two readers. Only their disagreements were checked against the print, so errors that both
  readers made the same way are not counted.
- The 1920 field shift shows that Sonnet's formatting depends on the prompt and the batch size. The validator and the
  Opus fix make the result safe, but that page's fix cost $0.40. If a later prompt change makes shifts common, Opus fix
  costs rise first. Watch `reader.json` (`flagged`).
- Setting the reader up still uses `git checkout FETCH_HEAD -- scripts/dun ...` into a main checkout. Main's new queue
  check (commit 4752d63f) refuses to hand out work while files under `scripts/` differ from main. So Dun tasks cannot be
  claimed this way until the Dun scripts are merged to main, or the queue makes an exception for them. Dun is still
  "held" on main, so nothing is blocked yet.

## Files
- `scripts/dun/read_images.py`: the reader.
- `scripts/dun/town_index.py` and `scripts/dun/assign_towns.py`: the town-index fixes.
- `work/types/dun_refbook_pages.md`: the task guide (version 2026-12-07).
- `logs/`:
  - `<loc>_reader.json`: each run's reader log;
  - `<loc>_agree.json`: every Sonnet/Opus disagreement;
  - `gold_scores.txt`: per-row gold errors;
  - `opus_production_costs.txt`.
- `harness/`: scoring, agreement, the production-Opus runner and the strip cutter used here.
