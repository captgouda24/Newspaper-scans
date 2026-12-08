# Cheaper Claude readers (Sonnet 5.5, Haiku 5.5) vs Opus 5.5: local markets, ad pages, Dun (2026-12-07)

Question: with the simplified readers, can Sonnet 5.5 ($2/$10 per M tokens) or Haiku 5.5 ($0.10/$0.50) replace Opus 5.5
($4/$20) on local market reports, ad pages and Dun Reference Books at the same accuracy?
Harness: `scripts/experiments/cheap_models.py` (setup / run / score); raw outputs in `work/cost_tests/cheap/`
(gitignored); per-item scores in `output/cost_tests/cheap_models_results.json`.

**Short answer: Sonnet single-shot passes for Dun only. It holds Opus-level rating accuracy at half of single-shot
Opus's cost and about a quarter of the production reader's. Nothing cheap is close enough for local markets or ads.**

- **Local markets.** The best cheap arm is Sonnet single-shot: 196/225 at $0.024 an issue, 16 rows (7%) below Opus's
  212.
- **Ads.** Sonnet single-shot gets 68% of prices against Opus's 90-92% on the same pages. Haiku gets 26-28%.
- **Opus single-shot** (one message, no tools) is itself a cheaper reader for local markets and Dun. It is not cheaper
  for ads.
- **Re-checks.** The Opus re-check of a Haiku reading and the validator + Opus fix add almost Opus's own cost and
  recover less accuracy. Confidence routing does not work: the cheap models call nearly every item "unsure".

## Set-up (identical per task; only `--model` differs)
- **Inputs, instructions and scorers are the same as in the earlier tests.**
  - Local markets: 13 issues, 225 reference rows. Inputs are the 75% pre-fetched zooms of the production test run
    (`work/model_tests/market_local/combined_prod`). Scored with `market_local_test.py`'s row matching, strict and
    repaired, using `openweight_test.py`'s `_local_variant` and `local_tsv_fix`. The scorer reproduces the earlier
    Opus 212/225.
  - Ads: 10 pages, 307 reference prices, overview plus 75% tiles from the opt75 run, scored with
    `ads_reader_cost.score_page`. The scorer reproduces 290/307.
  - Dun: the three held-out gold pages from branch `claude/dun`.
- **Effort** is the production setting for each task: medium for markets and ads (lanes.py), low for Dun (the Dun
  guide). Every run uses `FORCE_PROMPT_CACHING_5M=1` and `CLAUDE_CODE_MAX_OUTPUT_TOKENS=64000`.
- **Retry policy (all arms):** one retry if `claude` returns no result. No retry was needed. There is no validator
  round trip, which matches the earlier tests.
- **$ = Claude Code's `total_cost_usd` (list price).** "Turns" is the result's `num_turns`.

### The arms and their exact commands
**lean**: the production structure.
- Local markets: `scripts/lanes.py`'s Claude flags, with prompt `prefetch_zooms.reader_prompt(..., out="tsv")`:
  ```
  claude -p <PROMPT> --system-prompt <lanes.MIN_SYS> --tools Read,Write,Bash --setting-sources "" --strict-mcp-config --disable-slash-commands --no-session-persistence --permission-mode dontAsk --settings .claude/settings.json --model <MODEL> --effort medium --output-format stream-json --verbose
  ```
  The cwd is the repository root.
- Ads: the opt75 reader (`ads_reader_cost.opt_prompt`):
  ```
  claude -p <PROMPT> --system-prompt <ads_reader_cost.MIN_SYS> --tools Read,Write,Bash --allowedTools Read Write "Bash(python3 -I <repo>/scripts/ads/fetch_page_tiles.py:*)" --setting-sources "" --strict-mcp-config --disable-slash-commands --no-session-persistence --permission-mode dontAsk --add-dir work/cost_tests/cheap --model <MODEL> --effort medium --output-format stream-json --verbose
  ```
  The cwd is a neutral directory.
- Dun: a scan-worker with the production worker brief (`work/types/dun_refbook_pages.md` on `claude/dun`), limited to
  the page's 6 crops, as the calibration step does:
  ```
  claude -p <BRIEF> --agent scan-worker --strict-mcp-config --permission-mode dontAsk --settings .claude/settings.json --no-session-persistence --model <MODEL> --effort low --output-format stream-json --verbose
  ```

**single**: one design for all three tasks. One call per issue, page or Dun page; all images in ONE user message;
compact instructions; rows out; no tools.
- Instructions:
  - local: `prefetch_zooms.RULES_BASE` plus the compact TSV spec with "reply with only these lines";
  - ads: `ads_reader_cost.RULES`, same edit;
  - Dun: `scripts/dun/dun_prompt.md` plus "for each crop a line `=== <crop name>` and its lines".
- Every prompt ends with one confidence line: `C<TAB>sure|unsure<TAB>why` (Dun: `C|...`). It is used for routing.
- Command (message on stdin):
  ```
  claude -p --input-format stream-json --output-format stream-json --verbose --tools "" --system-prompt "You are a careful transcriber of historical newspaper and directory scans. Reply with the transcription only, in the exact format the user gives. Never ask questions." --setting-sources "" --strict-mcp-config --disable-slash-commands --no-session-persistence --model <MODEL> --effort <medium|low>
  ```

**recheck**: Opus single-shot with the same message, plus the cheap model's single-shot reply. Opus is told to check
every line against the images, correct it and never guess.

**Dun only:**
- **single_key (K):** the single arm, plus the edition's rating key (allowed capital→credit codes from
  `data/dun/keys_ratings.csv`) and the look-alike pairs. Nothing else changes.
- **vfix (V):** the cheap single-shot reading goes through a script. It flags F| lines whose capital or credit code is
  not a valid code, or whose pair the edition's key does not allow. Opus (single-shot, no tools, low effort) gets each
  crop that has flags, with its flagged lines, and returns corrected lines, which replace the flagged ones.

**prior_opus**: the earlier Opus runs (`combined_prod`: 212/225 at $0.072; opt75: 290/307 at $0.548), imported and
rescored with this script, not re-run.

### Screening and coverage
- Screens came first, on the 3 local issues of the open-model screen, 3 ad pages (the dense 1872 page, 1905 and 1910)
  and the 1905 Dun page.
- Full sets were run only for promising or cheap arms.
- Opus was re-run only where needed as a same-structure control, because the plan meter was at 95-96% of the week.

## Results

### Local markets (13 issues, 225 reference rows)
| arm | model | n | strict /225 | repaired /225 | differ / missed / extra (repaired) | invalid files | $/issue | turns | filled-in "?" digits |
|---|---|---|---|---|---|---|---|---|---|
| lean, earlier run (prior_opus) | Opus | 13 | **212** | 212 | 8 / 5 / 5 | 0 | **0.072** (live 0.086) | 4.6 | 3 |
| lean (fresh control) | Opus | 3 | 87/96 | 87/96 | 4 / 5 / 5 | 0 | 0.090 | 4.0 | 2 |
| lean | Sonnet | 13 | 141 | 141 | 10 / 74 / 34 | 1 | 0.031 | 4.2 | 4 |
| lean | Haiku | 13 | 98 | 136 | 10 / 79 / 38 | 4 | 0.0036 | 4.6 | 5 |
| single | Opus | 13 | 201 | 201 | 8 / 16 / 12 | 0 | **0.049** | 1 | 1 |
| single | **Sonnet** | 13 | **196** | 196 | 11 / 18 / 36 | 0 | **0.024** | 1 | 3 |
| single | Haiku | 13 | 128 | 137 | 10 / 78 / 79 | 2 | **0.0026** | 1 | 2 |
| Haiku single + Opus re-check | Haiku → Opus | 13 | 203 | 203 | 10 / 12 / 30 | 0 | 0.055 (0.0026 + 0.053) | 1 + 1 | 2 |
| routing: Haiku single, Opus single on "unsure" | | 13 | 201 | | | | 0.048 | | 11 of 13 routed |
| routing: Haiku single, Opus lean on "unsure" | | 13 | 212 | | | | 0.069 | | 11 of 13 routed |
| routing: Sonnet single, Opus lean on "unsure" | | 13 | 212 | | | | 0.093 | | 12 of 13 routed |

On the 3-issue screen (96 reference rows):

| arm | Opus | Sonnet | Haiku |
|---|---|---|---|
| single | 87 | 83 | 85 |
| lean | 87 (earlier lean Opus: 89) | 69 | 41 (60 repaired) |
| Haiku single + Opus re-check | 90 | | |

### Ad pages: screen of 3 pages, 146 reference prices, 124 ads (the cheap arms did not justify the full 10)
| arm | model | prices /146 | ads /124 | price differ / decimal / missed / extra | $/page (these pages) | turns | filled-in "?" |
|---|---|---|---|---|---|---|---|
| lean (opt75), earlier run, same 3 pages | Opus | **132 (90%)** | 121 | (all 10 pages: 290/307 = 94%, $0.548) | 0.724 | 14 | 3 |
| single | Opus | **135 (92%)** | 122 | 2 / 0 / 9 / 3 | 0.749 | 1 | 3 |
| single | Sonnet | 100 (68%) | 122 | 2 / 0 / 44 / 9 | 0.299 | 1 | 2 |
| lean | Sonnet | 66 (45%) | 122 | 3 / 0 / 77 / 7 | 0.297 | 14 | 2 |
| single | Haiku | 38 (26%) | 91 | 2 / 1 / 105 / 7 | 0.023 | 1 | 0 |
| lean | Haiku | 41 (28%) | 81 | 2 / 0 / 103 / 5 | 0.041 | 15 | 0 |

### Dun Reference Books (3 held-out gold pages, 802 gold rows)
- The gold pages are Ohio 1905 (232 rows), Indiana 1920 (290) and the Iowa 1910 calibration page (280). Each is two
  columns of a printed left page: 6 crops.
- The crops were re-made with the branch's `scripts/dun/crops.py`. They were not on disk or on HF; there are 93 LoC
  requests in `work/cost_tests/cheap/dun/crops`.
- Rows come from the branch's `build_rows.py`, using the workers' towns. Rows are matched by `heldout_eval.py`'s
  alignment.
- The scorer reproduces the stored 1905 (232/232) and 1920 scores of the earlier held-out runs.
- Town is scored only where the gold names a town on the page. Production now takes towns from the town index (step
  4b, no model), so town matters less than the codes.

| arm | model | rows found | firm name | trade | capital code | credit code | town (worker) | $/6 crops | $/page side (x2.5) | turns |
|---|---|---|---|---|---|---|---|---|---|---|
| lean (production structure), p1905 only | Opus | 232/232 | 232 | 232 | 232 | 232 | 228/228 | 0.512 | 1.28 (production measured 1.07) | 21 |
| lean, p1905 only | Sonnet | 232/232 | 231 | 231 | 232 | 232 | 228/228 | 0.319 | 0.80 | 21 |
| lean | Sonnet | 802 | 796 | 788 | 777 (96.9%) | 771 (96.1%) | 787/787 | 0.313 | 0.78 | 19 |
| lean | Haiku | 802 | 782 | 788 | 758 (94.5%) | 749 (93.4%) | 743/787 | 0.028 | 0.07 | 18 |
| single | **Opus** | 802 | 798 | 797 | **800 (99.8%)** | **801 (99.9%)** | 781/787 | **0.257** | **0.64** | 1 |
| single | **Sonnet** | 802 | 795 | 791 | **798 (99.5%)** | **798 (99.5%)** | 590/787* | **0.123** | **0.31** | 1 |
| single | Haiku | 790 | 772 | 776 | 760 (94.8%) | 732 (91.3%) | 730/775 | 0.015 | 0.037 | 1 |
| K: single + key | Haiku | 800 | 782 | 792 | 779 (97.1%) | 772 (96.3%) | 741/785 | 0.018 | 0.046 | 1 |
| K: single + key | Sonnet | 802 | 796 | 789 | 780 (97.3%) | 760 (94.8%) | 590/787* | 0.123 | 0.31 | 1 |
| V: Haiku single + validator + Opus fix | Haiku → Opus | 790 | 772 | 776 | 781 (97.4%) | 753 (93.9%) | 730/775 | 0.123 (0.015 + 0.108) | 0.31 | 1 + 3.7 |
| V: Sonnet single + validator + Opus fix | Sonnet → Opus | 802 | 795 | 791 | 798 | 798 | 590/787* | 0.146 | 0.37 | 1 + 0.3 |
| routing: cheap single, Opus single on "unsure" | either | (all 3 pages routed: = Opus single) | | | 800 | 801 | | 0.27-0.38 | | |

\* Sonnet single put 197 Davenport rows of the 1910 page under the town above them (the continuation-band case). The
town index replaces worker towns in production.

**What the validator catches (V).** The capital/credit key check flags a code error only when the result is an
invalid code or an impossible pair:

| reading | code errors caught / total |
|---|---|
| Haiku single | **50 / 87 (57%)** |
| Haiku with key | 38 / 48 |
| Haiku lean | 79 / 95 |
| Sonnet single | 4 / 6 |
| Sonnet lean | 43 / 54 |

- The missed errors land on a valid code and pass silently. Most of them are a dropped credit code (gold `3` or `4`,
  read blank): a capital code without a credit code is legal (15% of gold rows), so the key cannot flag it. The rest
  are misreads such as AA→A+ and 1½→1¼.
- Opus fixed 21 capital and 21 credit codes of Haiku's 87 errors. 45 remain.
- Sonnet's 4 flagged lines were notes ("See Jacob Fachings", "Br Van Wert, O.") written one field too far left. Opus
  confirmed the wording but kept the format, so nothing changed.

## Typical errors
- **Field misalignment is the cheap models' main failure, more than misreading.**
  - Local markets: rows with an extra or missing TAB, so the section lands in the commodity field. 3 cheap-model
    files fail the validator outright: Haiku single 2, Sonnet lean 1.
  - Ads: Sonnet wrote cents into `price_text` and the range high into `price_cents` on a 1910 page (10 of 37 prices).
    Haiku lists far fewer items and leaves most prices off.
  - Dun: dropped or extra `|` fields put the capital code in the credit column, or a note in the credit field (Sonnet
    single 4 lines, Sonnet with key 67 eight-field lines, Haiku 98).
- **Missing parts of reports:**
  - Lean Sonnet and Haiku dropped the St. Joseph / St. Louis columns of the three-town White Cloud table (18 and 17 of
    40 rows).
  - Lean readers skipped the McGregor groceries "as not farm produce".
  - Haiku single lost whole issues to format (ML_sn84027239: 0 of 46).
- **Dun, Haiku:** dropped credit codes (`F|...|G||` for `G 3`), look-alikes (E/F, H/K, 3/3½), dropped rows (12 of
  802), and towns off in 1905 (179/218). The key in the prompt halves Haiku's code errors (87 → 48 field errors) but
  leaves it at 96-97%.
- **Filling in illegible digits** (the reference has `?`, the reader a digit). This was rare and not specific to the
  cheap models:
  - Local markets, per arm: Opus lean (earlier run) 3, Opus single 1, Sonnet single 3, Haiku single 2, Opus re-check 2,
    Sonnet lean 4.
  - Every arm read oats `4?` as `48` (Opus included). Sonnet and Haiku also read `95@1?0` as `95@160`.
  - Ads: Opus 3, Sonnet 2, Haiku 0. Haiku mostly omits prices rather than inventing them.
  - Dun: the gold has no `<?>` cells on these pages, so this cannot be measured there.

## Verdict
**Within about 1-2% of Opus at materially lower cost:**

- **Dun: yes, Sonnet single-shot.**
  - Rating codes: 798/802 capital and 798/802 credit (99.5%). Opus single-shot gets 99.8-99.9%; the production lean
    Opus gets 100% on 1905.
  - Names and trade: 99.1% and 98.6%.
  - Cost: $0.31 a page side, against $0.64 for Opus single-shot and about $1.07-1.28 for the production scan-worker
    Opus.
  - Its errors are 4 notes written one field left, plus 2 misreads (AA→A+, a stray M). On the 1905 page it was perfect
    (232/232 on every field).
  - Caveats: one run, 3 pages. Sonnet's lean run was clearly worse (96-97% on codes), and its key arm was worse too
    (94.8% credit), from field shifts. So Sonnet's Dun accuracy is sensitive to the prompt and should be replicated on
    more pages before switching.
  - Opus single-shot alone already halves Dun's cost at Opus accuracy, which is the safer change.
  - Haiku, with or without the key or the validator + Opus fix, stays at 91-97% on codes.
- **Local markets: no.**
  - Sonnet single-shot: 196/225 (-7%) at $0.024. Opus single-shot: 201 (-5%) at $0.049. Haiku: 128-137.
  - Haiku + Opus re-check: 203 at $0.055 (-23% cost, -4% rows).
  - Routing on the cheap model's "unsure" sends 11-12 of 13 issues to Opus, so it saves nothing.
  - The production lean Opus reader (212, $0.072) remains the accuracy bar. Opus single-shot is the cheapest option
    within about 5%.
- **Ads: no.**
  - Sonnet: 68% of prices single-shot, 45% lean. Haiku: 26-28%. Opus: 90-92% on the same pages.
  - Opus single-shot costs no less than the opt75 lean reader on ads, because output dominates.
  - An Opus re-check of a cheap reading would cost about as much as reading with Opus, so it was not run.

**Projected cost** (per-item $ from this test):

| task | arm | $ per item | projected total |
|---|---|---|---|
| local, 288,419 issues | Opus lean (production) | $0.072 (live $0.086) | **$20.8k** ($24.8k live) |
| | Opus single | $0.049 | $14.1k |
| | Sonnet single | $0.024 | $7.1k |
| | Haiku + Opus re-check | $0.055 | $15.9k |
| | Haiku single | $0.0026 | $0.75k |
| ads, 17.1 M pages | Opus opt75 lean (central, `ads_reader.md`) | | **$8.4 M** |
| | Opus single | | $8.7 M |
| | Sonnet single or lean | | $3.5 M |
| | Haiku single | | $0.27 M |
| Dun, 66,012 queued page sides (16,503 tasks x 2 images x 2 sides) | Opus production | $1.07-1.28 a side | **$71-85k** |
| | Opus single | $0.64 a side | $42k |
| | Sonnet single | $0.31 a side | **$20k** |
| | Haiku single | | $2.5k |

- The ads figures are scaled from the 3 screen pages by their ratio to the Opus opt75 cost on the same pages ($0.724).
  At Sonnet's 68% and Haiku's 26% of prices, the cheap ads totals buy much less data.
- The Dun test calls cover 2 columns. Production single-shot would send a column or a page side per call, so the
  fixed prompt is spread over more crops and the per-side cost should be a little lower.

**Plan meter.**
- What was measured: this whole test cost **$10.19** at list price, and the seven-day meter moved from **95% to 96%**.
  The meter is read from the `rate_limit_event` in each run's stream. It is reported in whole percent and the account
  is shared with other work, so this is only a bound of roughly 0.1 points per dollar, in line with the 0.07-0.13 in
  `ads_reader.md`.
- What could not be measured: whether Sonnet or Haiku tokens count against the weekly limit at their dollar ratio
  (Sonnet 1/2, Haiku 1/40 of Opus), or under a separate or lighter allowance. The meter's resolution (1 point is
  about $8-14 of use) is far too coarse to separate the models in a $10 test.
- Plans meter models differently and can have model-specific limits, so expect meter use to fall with Sonnet. The
  size of the fall needs a dedicated run: say $20-30 of Sonnet only, on an otherwise idle account, reading the meter
  before and after.
- Opus single-shot uses fewer turns (1 against 4-21) and fewer cache writes, so it should lower meter use about in
  proportion to its dollar saving.

## Caveats
- One run per arm. Reader-vs-reader noise on local markets is about ±5 rows (two Opus baseline runs gave 206 and 211).
  Ads used a 3-page screen, Dun 3 pages and 802 rows.
- Opus lean was re-run only on the screens: local 87/96 on 3 issues, Dun 232/232 on 1905. The full-set Opus lean
  numbers are the earlier runs, rescored here.
- No validator round trip (production's `feeder.py finish` sends invalid files back). It would rescue some of the
  cheap models' invalid local files, but not their missing rows.
- The references are earlier Opus readings for markets and ads (agreement, not truth). The Dun gold is hand-adjudicated.
- **Local markets, adjudicated (`adjudication.md`, 2026-12-08).** A blind Opus check of every disputed row, on
  native-resolution crops, found these errors in the reference:
  - 4 over-cautious `?`s;
  - a 22-row Tama City lumber price list that it left out (Sonnet had it).
  
  13 of Sonnet's misses and extras are the same row under a differently split label. Counting those right, the
  adjudicated scores are Sonnet single 213/225 and Opus lean 219/225 with the lumber list out of scope, or 235/247
  and 219/247 with it in scope. A re-run of Sonnet single scored only 156/225: it called the St. Joseph and Toledo
  (Iowa) reports distant, so its local/distant calls vary from run to run.
- A deterministic repair of field shifts (for ads and Dun, as `local_tsv_fix` does for markets) might recover part of
  Sonnet's ads and Dun losses. It was not built or scored.

## Files
- `scripts/experiments/cheap_models.py`: setup, run, score, prompt.
- `output/cost_tests/cheap_models_results.json`: every arm's per-item scores, costs, served model, confidence line,
  row diffs, Dun field errors with validator flags, projections, exact commands, spending and meter.
- `work/cost_tests/cheap/` (scratch, gitignored):
  - `inputs/`: the copied zooms, tiles, Dun crops and gold;
  - `<task>/<arm>_<model>/`: prompts, stream logs and records;
  - `_score/`: converted outputs.
- Dun crops: `work/cost_tests/cheap/dun/crops/` (made with `crops.py` from branch `claude/dun`, run from a detached
  worktree; nothing was committed to that branch).
