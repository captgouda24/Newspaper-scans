# Task type `dun_refbook_pages` (status: OPEN)

Version 2026-12-07: **the reader is a script.** `scripts/dun/read_images.py` reads every page side with Claude Sonnet 5.5 in one message (no tools), checks every line, and has Claude Opus 5.5 re-read only the flagged lines. Your Claude runs the scripts below and nothing else: it does not open crops, dispatch workers or edit the transcriptions. About $0.50 per page side instead of about $1.10, with the same rating accuracy (`output/dun_sonnet_switch/README.md`). The town index (step 4b) also reads 1918–24 headings now.
Version 2026-12-06: one worker per page side, full-resolution crops, and a town check in `build_rows.py`. Output format unchanged.
Version 2026-12-06c: one worker per scan image (both page sides, 30 crops): about 12% cheaper than one per side, same accuracy.
Version 2026-12-06d: towns come from the page's own town-heading index (`scripts/dun/town_index.py`, no model), not from the workers: 100% of towns right on the gold page against 64% for the workers' reading, and town-check errors no longer need a fix-up worker. New step 4b; `rows.csv` gains `town_worker`, `county_worker`, `town_source` and related columns.
Version 2026-12-06b: key k1912 (1912–1924 editions allow `K 3`), and an unnamed new town heading is a hard error.

Transcribe every firm line from a block of Dun Reference Book pages (Library of Congress scans, 1900–1924) into rows.

Do not change the prompt, the line format, the crop script or the key. Everyone's output has to be comparable.

## What one task is

One task covers **2 consecutive LoC images of one edition**. Each 1900–1924 LoC image is a two-page microfilm spread, so a task is **4 printed pages**: about 2,000–2,800 firm lines and 60 crops.

That is smaller than the "10–20 pages" first proposed. One printed page holds about 700 firm lines (measured on Jan 1910, Iowa, p.16), so 10–20 printed pages would be about 7,000–14,000 lines per task. That is too much for one session. The owner can change `images` in the task params after the pilot, if collaborators find 2 images too few.

Task params (in `queue-state:tasks/tasks.csv`, column `params`, JSON):

```json
{"loc_id": "jan1910v167p1", "images": [300, 301], "edition_date": "1910-01", "state_hint": "IOWA", "replicate_of": null}
```
`state_hint` comes from an automatic scan of running heads and can be wrong near state boundaries: always record the state you actually see (`S|` lines). `replicate_of` is set on a few deliberate duplicate tasks used to measure agreement between transcribers; do them exactly like any other task and do not look at the other result.

## Calibration (once per collaborator)

The gold set lives in `work/gold/dun_refbook_pages/`. It is the hand-checked January 1910 Iowa page 16, left page, columns 1–2: 6 crops, 280 lines.
- Its `params.json` has `only_crops`. In calibration, make the crops for image 300 as usual (step 1), then read **only** the 6 listed crops, build the rows and set the towns:
  ```bash
  W=work_dun/calibration; mkdir -p $W/crops; python3 scripts/dun/crops.py jan1910v167p1 300 $W/crops
  python3 scripts/dun/read_images.py --task-dir $W --loc-id jan1910v167p1 --edition 1910-01 --images 300 --only-crops jan1910v167p1_0300_L_c1_s1.jpg jan1910v167p1_0300_L_c1_s2.jpg jan1910v167p1_0300_L_c1_s3.jpg jan1910v167p1_0300_L_c2_s1.jpg jan1910v167p1_0300_L_c2_s2.jpg jan1910v167p1_0300_L_c2_s3.jpg
  python3 scripts/dun/build_rows.py $W --edition 1910-01 --loc-id jan1910v167p1 --state IOWA --towns-from-index
  python3 scripts/dun/town_index.py jan1910v167p1 299 300 --crops $W/crops --cache $W/ocr --out $W/town_index.csv
  python3 scripts/dun/assign_towns.py $W/rows.csv $W/town_index.csv --crops $W/crops --cache $W/ocr --replace --out $W/rows.csv
  python3 scripts/dun/score_gold.py work/gold/dun_refbook_pages $W
  ```
- The scorer is `scripts/dun/score_gold.py`. It matches rows on firm name within each column. To pass you need:
  - at least 97% of lines found;
  - at least 95% firm names exact (ignoring case and punctuation);
  - at least 97% capital codes exact;
  - at least 95% credit codes exact;
  - at least 97% towns exact (added 2026-12-06: a run that put 101 Davenport rows under the town above them used to pass).
- Do not look at `output/dun/handcheck/` or the gold answers before calibrating.

## The reader (required): `scripts/dun/read_images.py`

Run exactly the commands in Steps. Your Claude **only runs these scripts**. It never opens a crop or page image, never dispatches a worker or subagent for this task, never edits a `.txt` file or `rows.csv`, and never changes a script. If a script fails, report the failure (in `--notes`, or to the project owner) instead of working around it. Everyone has to run the same code so the results are comparable.

What `read_images.py` does, per task:
- **Reading:** one `claude -p --model sonnet --effort low` call per printed page side (its 15 crops in ONE message, no tools), with the prompt in `scripts/dun/dun_prompt.md` (the PROMPT section below). Sides run 4 at a time. The reply is split into one `.txt` per crop.
- **Validator:** every firm line is checked: capital code in the list, credit code in the list, the capital→credit pair allowed by the edition's key (`data/dun/keys_ratings.csv`), exactly 6 fields, and no rating code in the trade, name or notes field (a field shift).
- **Fix:** each crop with flagged lines goes to `claude -p --model opus --effort low`, one call with that crop and its flagged lines; the corrected lines replace them. If a line still fails, the script only moves values between fields where exactly one move makes it pass, and otherwise keeps Opus's reading with an `X|validator: ...` note.
- **Log:** `<task dir>/reader.json` records the reader (`sonnet-5.5 single-shot + opus fix`), the models actually served, the cost at list price, the lines flagged, fixed and noted per side, and the usage meter. It prints one summary line.
- It uses the minimal flags of the market lanes (`--setting-sources ""`, no MCP or slash commands, `--no-session-persistence`, `--permission-mode dontAsk`, `--settings .claude/settings.json`, `FORCE_PROMPT_CACHING_5M=1`). It needs the `claude` command logged in to your account.
- **Time:** about 2–5 minutes for a task of 2 images. Run it with a 10-minute command timeout. If it is stopped by a time limit or a network error, run the same command again: finished sides and fixes are kept in `<task dir>/read/`.
- **Usage limits:** if Claude refuses a call for usage, the script stops at once (exit code 3) and says so. Then stop working on Dun tasks and tell the owner; do not retry later in the same session or switch models.

**Why Sonnet:** on the three hand-checked gold pages (802 lines) this reader got every readable capital and credit code right, 99.4% of names and 99.0% of trades, at $0.47 a page side. On four other page sides (1902, 1908, 1916, 1923; 2,768 lines) it agreed with the Opus workers on 99.9% of capital and credit codes, and on the image Sonnet was right in 5 of the 6 code disagreements. Its weak spot is unusual surnames in the narrow 1918–24 columns (98.6% against Opus's 99.5% on a 1923 page). It cost $0.42–0.69 a side there, against $0.96–1.43 for the Opus workers. Details: `output/dun_sonnet_switch/README.md`.

**Context:** keep shell output short (every script prints a line or two). Don't `cat` the `.txt` files or CSVs. After 3–4 tasks, start a new session; claims and results live on `queue-state`.

## Steps

1. Set up, from the repo root. The Dun files live on branch `claude/dun`; copy them into your checkout once per session (this does not change `main`, and you never push it):
   ```bash
   git fetch -q origin claude/dun && git checkout FETCH_HEAD -- scripts/dun data/dun/keys_ratings.csv data/dun/key_ratings_1910.csv work/types/dun_refbook_pages.md
   pip install -q numpy pillow
   command -v tesseract >/dev/null || apt-get install -y -q tesseract-ocr || sudo apt-get install -y -q tesseract-ocr || brew install tesseract || echo "no tesseract"   # free; for the town index (step 4b)
   W=work_dun/<task_id>; mkdir -p $W/crops
   for i in <images>; do python3 scripts/dun/crops.py <loc_id> $i $W/crops; done
   ```
   `crops.py` writes ~30 crops per image (full resolution, since 2026-12-06) named `<loc_id>_<img>_{L,R}_c{1..5}_s{1..3}.jpg` (L/R = printed left/right page, c = column, s = vertical segment) and `<loc_id>_<img>_crops.json` with each crop's full-resolution IIIF URL. A spread with no columns (map, title page, bank list in a different layout) gives fewer or no crops; `read_images.py` reads whatever crops there are. Record such an image in `--notes` (e.g. `image 301: no columns`).
2. Read the crops (Sonnet single-shot, validator, Opus fix):
   ```bash
   python3 scripts/dun/read_images.py --task-dir $W --loc-id <loc_id> --edition <edition_date> --images <images>
   ```
   It ends with one line such as `reader: sonnet-5.5 single-shot + opus fix | 60 crop files, 2810 firm lines | flagged 14, changed by Opus 14, ...`. Exit code 3 means a usage limit or an interrupted call: see "The reader" above.
3. (Removed 2026-12-07: workers. Do not dispatch any.)
4. Build the rows and run the checks:
   ```bash
   python3 scripts/dun/build_rows.py $W --edition <edition_date> --loc-id <loc_id> --state <state_hint> --towns-from-index
   ```
   Do not fix anything by hand. Remaining HARD ERRORS (rare after the validator) are reported to the owner: put their count in `--notes`, e.g. `2 hard errors left`.
4b. Set the towns from the page (no model; about 2 minutes of CPU):
   ```bash
   python3 scripts/dun/town_index.py <loc_id> <first image - 1> <last image> --crops $W/crops --cache $W/ocr --out $W/town_index.csv
   python3 scripts/dun/assign_towns.py $W/rows.csv $W/town_index.csv --crops $W/crops --cache $W/ocr --replace --out $W/rows.csv
   ```
   The image before the task gives the town carried in at the top. `town_index.py` finds every town and city heading in the Library of Congress OCR and in tesseract's reading of each column, checks they run in alphabetical order, and `assign_towns.py` gives each firm the last heading above it. The reader's own towns stay in `town_worker`. If tesseract could not be installed, it warns and uses the LoC OCR only (95% of towns on the gold page instead of 100%): say `no tesseract` in `--notes`, and the owner reruns the index. Rerun 4b after any re-run of `build_rows.py`.
5. Submit `rows.csv`, `check_report.txt`, `reader.json` and all the `.txt` files. Don't submit any images.
   ```bash
   mkdir -p $W/out && cp $W/*_c?_s?.txt $W/rows.csv $W/check_report.txt $W/town_index.csv $W/reader.json $W/out/
   python3 scripts/queue.py done --who "<name>" --id <task_id> --results $W/out --items <rows> --notes "reader: sonnet-5.5 single-shot + opus fix; <problems>"
   ```

## PROMPT (follow this for every crop)

> You are transcribing one crop of a column from R. G. Dun & Co.'s *Mercantile Agency Reference Book*: a printed list of every rated business, by state and town.
>
> Write one line per printed entry, top to bottom, in this exact pipe format. No header, no commentary.
>
> **Every crop file starts with a `T|` line** for the town in effect at the top of the crop:
> - If the crop starts in the middle of a town's list, write `T|TOWN NAME|||||cont`, using the town whose heading is above this crop. For a column below a full-width city heading, like `DAVENPORT, SCOTT CO., IOWA`, that city is the town for all five columns under it.
> - At the very top of the first crop of a task, if the heading is on an earlier page, write `T|(continued from previous page)|||||cont`.
>
> When the state changes (a new state's first page, or a running head showing a new state), write `S|STATE NAME` before the next `T|` line.
>
> **Town heading**, e.g. "CUMBERLAND, Cass Co.—5 D / (R. D. to Briscoe) / Population 637—A Banking Town":
> `T|CUMBERLAND|Cass|5 D|637|A Banking Town|R. D. to Briscoe`
> - Fields: TOWN in capitals, as printed | county without "Co." | map grid | population as digits only (blank if not printed) | banking note as printed ("A Banking Town", or "Banking Town Ottumwa", meaning the nearest bank town) | anything else in the heading.
> - "Pop. 357" is the same as "Population 357".
> - Cross-references such as "DALKEITH, Sac Co. (See Wall Lake.)" get a `T|` line with the note in the last field, and no firm lines.
>
> **Firm line**, e.g. "■ Hopkins Geo.......Hardware G 3":
> `F|■|Hopkins Geo.|Hardware|G|3|`
> - Fields: margin symbol | firm name | line of trade | capital code | credit code | notes.
> - **Margin symbol:** the small mark at the far left, or blank. Use the closest of `■ S T * Z C ‖ ¬ ⊐ ● ◆ ▲ + ─ ═ ✓ X O □ V U L >`. If none fits, describe it in an `X|` line.
> - **Firm name:** exactly as printed, including "(not inc.)", "(Inc.)", "& Co.", "jr.", and "(Mrs. W. H.)". Keep the surname-first order. Fold continuation lines into the same entry.
> - **Line of trade:** as printed ("G. S", "Gro., &c", "H'ware, Furn. & Implts"). Blank if none is printed.
> - **Capital code:** one of AA A+ A B+ B C+ C D+ D E F G H J K L M, or blank.
> - **Credit code:** one of A1 1 1½ 2 2½ 3 3½ 4, or blank. Always write the fraction as ½.
>   - "AAA1" is capital AA with credit A1. "A+A1" is A+ with A1. "D+1½" is D+ with 1½. "C+1" is C+ with 1.
>   - A lone number with no letter, e.g. "...(not inc.) 3", is a credit-only rating: leave the capital field blank.
> - **Notes:** write `(d)` if an italic (d) precedes the rating. Then add any parenthetical line under the entry, without the parentheses: "Branch of Greenfield", "Also Branches", "See Henry Bremer".
>
> **Margins and overlap**
> - Ignore partial text cut off at the left or right edge; it belongs to the neighbouring column.
> - Crops overlap by a few lines at the top and bottom. Transcribe every whole line you see, exactly the same way each time; the build script removes the repeated lines at segment joins (and keeps a note such as "(Also Beaman.)" that only appears in the lower crop).
> - Do not transcribe running heads ("Cum—IOWA", "Dar"), letter dividers ("B", "C"), page numbers, or rules.
>
> **Problems:** write `X|<what and where>` for anything you could not read or that looks odd. Never guess silently.

## Self-checks before submitting

- `read_images.py` printed its summary line and wrote one `.txt` per crop (`ls $W/*_c?_s?.txt | wc -l`; `check_report.txt` is not one).
- `build_rows.py` reports 0 hard errors, or the number left is in `--notes`. It checks that every crop starts with `T|`, populations are numeric, capital codes are valid, each credit code is one the edition's key allows for that capital code (for example, `K 2` is impossible; `K 3` is allowed from 1912 on but not in 1910), no new town heading is left without a name, and no firm name is empty.
- The report lists segments with fewer than 20 rows. They are usually real (the end of a page or a state, a map); just give their count in `--notes`.
- No manual spot check: the volunteer does not look at crops any more. The owner's `replicate_of` tasks measure agreement.

## Output schema (`rows.csv`, written by `build_rows.py`)

`edition_date, loc_id, image, side, column, segment, line, state, town, county, town_population_if_given, banking_note, margin_trade_symbol, firm_name, line_of_trade, capital_rating_code, credit_rating_code, divided_liability_d, worth_low_usd, worth_high_usd, credit_grade, notes, check_flag, key_id, town_index, county_index, town_source, town_pos, town_disagree, town_worker, county_worker`

- `town`, `county`: from the town index (step 4b). `town_source`: `index`, `index_worker_spelling` (same town, the worker's spelling kept), `worker_name` (the OCR could not read the heading's name; the worker's name fits the alphabetical order) or `none` (the worker's town kept). `town_pos`: `found` if the firm name was found in the OCR, `carried` if placed after the row before it. `town_disagree` = 1 where the worker read a different town.

- `worth_low_usd`, `worth_high_usd`, `credit_grade` (high, good, fair or limited) and `key_id` are decoded from `data/dun/keys_ratings.csv` according to the edition year. The keys were read from the 1900, 1905, 1910 and 1912–1920 editions (k1912 differs from k1910 only in allowing `K 3`; the 1911 and 1915 keys are hidden by bookplates, and 1921–24 were not seen, so in those years an off-key credit code is a warning, not an error). The codes you type are what matter; decoding can be redone later.
- `page` (the printed page number) is not in the schema, because the microfilm images are numbered, not paged. The page is recoverable from `image` and `side`.

## Expected effort

- **Per printed page side:** about 700 lines and 15 crops.
- **Cost at API list prices (measured 2026-12-07, `output/dun_sonnet_switch/README.md`):** Sonnet reading $0.30–0.54 per page side, plus $0.00–0.40 of Opus fixes (most sides under $0.05; a 1920 page whose credit-only ratings Sonnet put one field to the right needed $0.40). $0.50 per side on average over 7 sides, against $0.96–1.43 ($1.10 average) for the Opus workers on the same pages.
- **Please measure it.** Note your usage meter (Settings → Usage, or `/usage`) before and after a task, and put both figures in `--notes`, e.g. `usage 12%→15% weekly`.
