# Task type `dun_refbook_pages` (status: OPEN)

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
- Its `params.json` has `only_crops`. In calibration, make the crops for image 300 as usual, but transcribe **only** the 6 listed crops, with one worker (the page-side brief, limited to those 6 crops). Then run `build_rows.py` (with `--towns-from-index`) and step 4b (`town_index.py jan1910v167p1 299 300`) on that folder.
- The scorer is `scripts/dun/score_gold.py`. It matches rows on firm name within each column. To pass you need:
  - at least 97% of lines found;
  - at least 95% firm names exact (ignoring case and punctuation);
  - at least 97% capital codes exact;
  - at least 95% credit codes exact;
  - at least 97% towns exact (added 2026-12-06: a run that put 101 Davenport rows under the town above them used to pass).
- Do not look at `output/dun/handcheck/` or the gold answers before calibrating.

## Model and effort (required)

Use **Claude Opus 5.5 at low effort** for all transcription work: the main session and every worker.
- When you dispatch a worker with the Agent tool, set `subagent_type: "scan-worker"`, `model: "opus"` and `effort: "low"`. scan-worker (repo `.claude/agents/scan-worker.md`, only Read, Write, Bash) carries about 55k fewer setup tokens per turn than general-purpose: a page side cost 31% less with the same accuracy (`output/lean_worker_test/` on branch `claude/lean-worker`). If it is "not found", start a new session from the repo folder; use general-purpose only if that is impossible. These are the project's instructions for this task type.
- Choose Opus for the main session too. If your session lets you set an effort level, set it to low.
- **Why:** a held-out test on pages never seen in any prompt (Ohio 1905, 232 hand-adjudicated entries) compared the models. All runs cost about the same, roughly 80–130k tokens per 6 crops:
  - **Opus low:** 100% on firm name, trade, capital code, credit code and town.
  - **Sonnet** (3 runs): capital codes 94.0–99.1%, credit codes 93.1–98.7%.
  - **Haiku** (3 runs): capital codes 96–100%, towns as low as 84%. Two of its three runs also broke the file-naming rule.

  Higher Opus effort levels cost 25–70% more on the gold page and gained at most one rating out of 280.
- Don't substitute another model or a higher effort without asking the project owner. Outputs must stay comparable.

## Working efficiently (read this first)

Everything in a session's conversation is sent to the model again on every turn. A task that views 60 crop images in one conversation pays for those images again on each later turn, which roughly squares the cost. The work itself needs none of that: each crop is read once and its text is written to a file. So:

1. **Read the images in subagents, never in the main session.** The main session only coordinates: it claims the task, runs the scripts, dispatches workers, runs the checks and submits. It never opens a crop or page image itself.
2. **One subagent per scan image: all 30 crops (left page L, then right page R; columns c1–c5, segments s1–s3).** Each worker starts with an empty context, reads `scripts/dun/dun_prompt.md` and its 30 crops (a column or more per turn), writes the `.txt` files with one script call per side, and returns one line. Changed 2026-12-06 (twice): from one worker per column to one per page side (14% cheaper per column), then to one per image. Each worker carries a large fixed setup cost, and a whole-image worker spreads it over 10 columns: on three images it cost $2.14–2.16 against $2.40–2.47 for two page-side workers, with the same rating accuracy (1 disagreement in 3,050 lines, and the page-side worker was the wrong one; 100% on the gold page). Details: `notes/efficiency.md` on branch `claude/efficiency`, sections 25–28. Seeing the columns in order also keeps towns right across columns.
3. **Workers return one line, not the transcription.** For example `L: 15 files, 702 lines, 1 X note`. The transcription lives only in the files.
4. **Dispatch up to 4 workers at a time** (four images, several Agent calls in one message; start them together, since a worker started more than 5 minutes after the last one pays about $0.33 more to load its setup). Workers write to different files, so they never collide.
5. **Never read the `.txt` files back into the main session.** `build_rows.py` checks them and prints a 3-line summary plus only the errors.
6. **Keep shell output short.** Every script here prints a line or two. Don't `cat` files or print CSVs; use `head -3` or a count if you must look.
7. **Bank lists, maps and collection laws are not transcribed.** Workers stop at the end of the firm listing and write an `X|` line. If a worker transcribed them anyway, delete those lines (and any town headings from the bank list) before building.
8. **Fix errors with a worker, too.** For each hard error, dispatch a worker with just that crop's file name, the error line, and the full-resolution URL from `crops.json`. Ask it to correct the file and return one line. The 10-row spot check is also one worker, returning `spot-check n/10`.
9. **Start fresh often.** After 3–4 tasks, or when the session warns that its context is long, end the session and paste the collaborator prompt into a new one. Claims and results live on `queue-state`, so nothing is lost.
10. **No subagent tool?** Then work crop by crop in the main session: write each file right after viewing its crop, never view a crop twice, and start a new session after every task.

Worker brief (dispatch with `model: "opus"`, `effort: "low"`; fill in the angle brackets and send exactly this):

> Transcribe all 30 crops of one Dun Reference Book scan image (both printed page sides, left page L then right page R). Work in `<repo root>`. First read `scripts/dun/dun_prompt.md` and follow it exactly for every crop. Then view `<W>/crops/<loc_id>_<img>_<side>_c<1..5>_s<1..3>.jpg` in order (side L column 1 segments 1–3, then column 2, and so on to column 5; then side R the same way), one column or more per turn with parallel Read calls. The crops are at full resolution. Each column continues from the bottom of the previous one, and below a full-width city heading all five columns belong to that city. Write the 30 transcriptions with as few tool calls as possible (ideally one script per side) to `<W>/<image name with .jpg replaced by .txt>`. If you can't see which town a column starts in, use `T|?|||||cont`. Don't read any other files. Reply with one line only: `<files written>, <total lines>, <number of X notes>`.

## Steps

1. Set up, from the repo root. The Dun files live on branch `claude/dun`; copy them into your checkout once per session (this does not change `main`, and you never push it):
   ```bash
   git fetch -q origin claude/dun && git checkout FETCH_HEAD -- scripts/dun data/dun/keys_ratings.csv data/dun/key_ratings_1910.csv work/types/dun_refbook_pages.md
   pip install -q numpy pillow
   command -v tesseract >/dev/null || apt-get install -y -q tesseract-ocr || sudo apt-get install -y -q tesseract-ocr || brew install tesseract || echo "no tesseract"   # free; for the town index (step 4b)
   W=work_dun/<task_id>; mkdir -p $W/crops
   for i in <images>; do python3 scripts/dun/crops.py <loc_id> $i $W/crops; done
   ```
   `crops.py` writes ~30 crops per image (full resolution, since 2026-12-06) named `<loc_id>_<img>_{L,R}_c{1..5}_s{1..3}.jpg` (L/R = printed left/right page, c = column, s = vertical segment) and `<loc_id>_<img>_crops.json` with each crop's full-resolution IIIF URL. A spread with no columns (map, title page, bank list in a different layout) gives fewer or no crops; note it with an `X|` line in a file named `<loc_id>_<img>_L_c1_s1.txt` containing `T|(no listings)|||||cont` and the X line, or just record it in `--notes`.
2. (Optional) Each image's overview is at `https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:<loc_id>:<img 4 digits>/full/pct:12.5/0/default.jpg`. Don't open it in the main session; workers don't need it either.
3. Dispatch one worker per scan image with the brief above, up to 4 workers at a time. Each worker follows `scripts/dun/dun_prompt.md`, which is the same text as the PROMPT section below.
   - Workers must not skip lines. If a line can't be read, they write their best reading plus an `X|` line describing the problem.
   - Check that 30 crop `.txt` files exist per image (`ls $W/*_c?_s?.txt | wc -l`; `check_report.txt` is not one). Re-dispatch the image if files are missing (or a one-side worker with the same brief limited to that side).
4. Run the checks:
   ```bash
   python3 scripts/dun/build_rows.py $W --edition <edition_date> --loc-id <loc_id> --state <state_hint>
   ```
   Add `--towns-from-index` (step 4b sets the towns, so town-check errors become warnings and need no worker). Fix every other HARD ERROR by having a worker look at the crop again (see Working efficiently, item 8; same model and effort as the transcription workers). Never edit a rating just to make the check pass: if the print really shows an odd pair, keep it and add an `X|` note. Then rerun until the check is clean, or until every remaining error has an `X|` note.
4b. Set the towns from the page (no model; about 2 minutes of CPU):
   ```bash
   python3 scripts/dun/town_index.py <loc_id> <first image - 1> <last image> --crops $W/crops --cache $W/ocr --out $W/town_index.csv
   python3 scripts/dun/assign_towns.py $W/rows.csv $W/town_index.csv --crops $W/crops --cache $W/ocr --replace --out $W/rows.csv
   ```
   The image before the task gives the town carried in at the top. `town_index.py` finds every town and city heading in the Library of Congress OCR and in tesseract's reading of each column, checks they run in alphabetical order, and `assign_towns.py` gives each firm the last heading above it. The workers' towns stay in `town_worker`. If tesseract could not be installed, it warns and uses the LoC OCR only (95% of towns on the gold page instead of 100%): say `no tesseract` in `--notes`, and the owner reruns the index. Rerun 4b after any re-run of `build_rows.py`.
5. Submit `rows.csv`, `check_report.txt` and all the `.txt` files. Don't submit any images.
   ```bash
   mkdir -p $W/out && cp $W/*_c?_s?.txt $W/rows.csv $W/check_report.txt $W/town_index.csv $W/out/
   python3 scripts/queue.py done --who "<name>" --id <task_id> --results $W/out --items <rows> --notes "<problems>"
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

- `build_rows.py` reports 0 hard errors. It checks:
  - every crop starts with `T|`;
  - populations are numeric;
  - capital codes are valid;
  - each credit code is one the edition's key allows for that capital code (for example, `K 2` is impossible; `K 3` is allowed from 1912 on but not in 1910);
  - no new town heading is left without a name (`T|?|...` without `cont` is an error);
  - no firm names are empty.
- No segment has fewer than 20 rows unless it really is short (the end of a page or a state, or a map). The report lists such segments; look at each one again.
- Spot-check 10 random rows against the full-resolution crop and record the result in `--notes`, e.g. "spot-check 10/10" or "9/10, fixed".
- Town count is plausible: the number of `T|` headings roughly matches the headings visible on the overview images.

## Output schema (`rows.csv`, written by `build_rows.py`)

`edition_date, loc_id, image, side, column, segment, line, state, town, county, town_population_if_given, banking_note, margin_trade_symbol, firm_name, line_of_trade, capital_rating_code, credit_rating_code, divided_liability_d, worth_low_usd, worth_high_usd, credit_grade, notes, check_flag, key_id, town_index, county_index, town_source, town_pos, town_disagree, town_worker, county_worker`

- `town`, `county`: from the town index (step 4b). `town_source`: `index`, `index_worker_spelling` (same town, the worker's spelling kept), `worker_name` (the OCR could not read the heading's name; the worker's name fits the alphabetical order) or `none` (the worker's town kept). `town_pos`: `found` if the firm name was found in the OCR, `carried` if placed after the row before it. `town_disagree` = 1 where the worker read a different town.

- `worth_low_usd`, `worth_high_usd`, `credit_grade` (high, good, fair or limited) and `key_id` are decoded from `data/dun/keys_ratings.csv` according to the edition year. The keys were read from the 1900, 1905, 1910 and 1912–1920 editions (k1912 differs from k1910 only in allowing `K 3`; the 1911 and 1915 keys are hidden by bookplates, and 1921–24 were not seen, so in those years an off-key credit code is a warning, not an error). The codes you type are what matter; decoding can be redone later.
- `page` (the printed page number) is not in the schema, because the microfilm images are numbered, not paged. The page is recoverable from `image` and `side`.

## Expected effort

These figures were measured on one page; the pilot will refine them.

- **Per printed page:** about 700 lines, 15 crops, about 9.5k image tokens and about 10k output tokens.
- **Per task, done the old way:** the first real task was done in one conversation, with every crop viewed in the main session. Its context grew to roughly half a million tokens, and that context is re-sent on every turn, so the billed total was many times larger.
- **Per task, with workers (measured 2026-12-06):** one whole-image worker (30 full-resolution crops, Opus low) cost $2.14–2.16 at API list prices on three images: about 180k tokens written to the cache, 1.4M cache reads and 48k output. That is about $0.215 per column, against $0.24 for one worker per page side and $0.28 for one per column.
- **Please measure it.** Note your usage meter (Settings → Usage, or `/usage`) before and after a task, and put both figures in `--notes`, e.g. `usage 12%→15% weekly`.
