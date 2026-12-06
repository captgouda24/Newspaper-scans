# Dun carry-forward test (2026-12-06)

Question: can last year's book (1909) let us skip reading firms in this year's book (1910)?
Test page: Jan 1910 Reference Book (LoC `jan1910v167p1`), image 300, left page, columns 1-2:
280 firm rows with a hand-checked gold answer (`work/gold/dun_refbook_pages`).
Prior year: Jan 1909 (`jan1909v163p1`), images 293 R and 294 L, transcribed fresh (1,437 rows, `prior_1909/`).
All workers: Opus, low effort, one worker per column (3 crops), same `scripts/dun/dun_prompt.md`.

## How much repeats year to year (gold page vs 1909)

| | rows |
|---|---|
| firms on the 1910 page | 280 |
| same firm in 1909 | 218 (78%) |
| new or renamed since 1909 | 62 (22%) |
| same firm, rating changed | 26 (12% of repeat firms) |

## Arms

| arm | what the model does | recall | name | trade | capital | credit | rating changes caught | cost per column* |
|---|---|---|---|---|---|---|---|---|
| A blind | reads every line | 1.000 | 0.989 | 0.996 | 0.996 | 0.996 | 24 / 26 | 88k |
| C check | gets 1909 list, writes `=N` for unchanged lines | 1.000 | 1.000 | 0.996 | 0.993 | 0.993 | **21 / 26** | 120k (+36%) |
| D no model | free OCR (tesseract) matched to 1909; auto-carry only exact name+trade+rating matches | – | – | – | – | – | – | carries only 8% of lines (22 of 23 right) |

*Cost in Opus input-token equivalents from the workers' own usage records
(cache write ×1.25, cache read ×0.1, output ×5). Not the "subagent tokens" figure, which understates use.

Canaries (check arm): 22 altered or invented lines were planted in the 1909 list (wrong names, trades, capital;
two invented firms). All 15 that matched a firm on the page were corrected; neither invented firm was copied.

## Findings

1. **Check mode is worse, not cheaper.** It costs more (the 1909 list adds input on every turn, and `=N` saves
   little output because Dun lines are short). It also anchors on last year exactly where the information is:
   it copied the 1909 rating for 5 of the 26 firms whose rating changed (e.g. Fisk Melvin E 2½ → E 2;
   Doellinger Nelson Co. J 3½ → no rating), against 2 missed when reading blind. Planted canaries were all
   caught, so canaries alone would not have revealed this: the real changes are subtler than the planted ones.
   Names did improve (0.989 → 1.000).
2. **Free OCR is too poor on ratings to skip reading.** At thresholds safe enough to trust (exact rating, close
   trade), tesseract supports auto-carrying only 8% of lines; loosening to 27% gave 5% wrong carries, including a
   planted canary. And the model must still view the crop for the other lines, so skipping 8% saves almost nothing.
3. **Where the cost actually goes.** Per column: ~350k cache-read tokens (the worker's fixed setup re-read on each
   of ~6 turns), ~21k cache-write (prompt + 3 images), ~5.5k output. In equivalents: ~35k setup re-reads,
   ~26k writes, ~28k output. Fixed per-worker setup is about 40% of the cost, so fewer workers each doing more
   columns, and fewer turns per worker, is the promising lever, not carry-forward.
4. Arm A labelled 101 Davenport rows with the wrong town (CUMMING); `score_gold.py` does not score town, so this
   passed. The town assignment needs its own check.

## Recommendation

Keep blind reading for Dun. Use last year's book after the fact, not during: link firms across years in code,
and send every link whose rating or name differs to a second blind read. That costs nothing extra on the 78% that
match and double-checks the 12% that change.

## Files
`arm_A/`, `arm_C/` (raw `=N` output and the numbered prior), `arm_C_expanded/`, `prior_1909/` (1909 rows, clean
and canary priors, canary lists), `tools/make_prior.py`, `tools/arm_d.py`.
