# Prompt: test OpenAI (Codex) readers on local market prices, and tune their usage

Paste everything below the line into a Codex session (`codex` CLI, signed in with the ChatGPT plan whose usage you
want to measure). Run it on a machine with git, Python 3.11+, and network access to github.com, huggingface.co and
loc.gov.

---

You are testing how accurately, and how cheaply in plan usage, OpenAI models read local market prices from 1870s–1910s
newspaper scans, and you will recommend the reader settings that get the most correctly transcribed prices per unit of
weekly plan usage. Work carefully and report numbers, not impressions.

## 0. Setup

```bash
git clone https://github.com/captgouda24/Newspaper-scans.git && cd Newspaper-scans
git fetch origin claude/adjudicate-cheap && git checkout -b codex/openai-reader-test origin/claude/adjudicate-cheap
```

Read, in this order, before doing anything else:
- `CLAUDE.md` and `COLLABORATE.md` (project rules: LoC rate limits, never fake a browser user agent, never spread
  requests across IPs, never delete or modify anything under `census_manufactures` on Hugging Face, keep secrets out of
  git).
- `work/types/market_local.md` (the reader's task and output format).
- `output/cost_tests/cheap_models.md`, `output/cost_tests/adjudication.md`, `output/cost_tests/no_local_call.md`
  (the earlier Claude results you are comparing against, and how they were scored).
- `scripts/experiments/no_local_call.py` (the harness you will extend), `scripts/experiments/cheap_models.py`,
  `scripts/models/market_local_test.py`, `scripts/experiments/adjudicate_cheap.py`, `scripts/markets/compact_tsv.py`.
- `scripts/lanes.py` (how production runs Codex: `codex exec -m <model> -c model_reasoning_effort="<effort>" ...`)
  and `scripts/queue.py` `codex_probe()` (how the plan's 5-hour and weekly usage meters are read from the Codex
  session log).

Do not open `output/market_local_model_test_reference/` or the adjudicated reference rows until scoring: reading the
answers before transcribing defeats the test.

## 1. The task being tested

13 test issues (all 1870), 225 adjudicated local reference rows (247 with the Tama City lumber list). For each issue
the reader gets the pre-fetched zoom crops of the located market regions and must output one line per printed price
in the compact TSV format, transcribing EVERY market report tagged with its market place as printed, making no
local/distant judgement (the no-local-call prompt, `no_local_call.py prompt`). A script decides local afterwards.

Rebuild the inputs exactly as `no_local_call.py` / `adjudicate_cheap_repro.py` do (`market_local_test.py prepare
--compact --tsv`; images from the Hugging Face staged copies, else LoC IIIF through the repo's rate-limited helpers).

Current Claude results on this test (adjudicated reference, label splits counted right, local call ignored):

| reader | /225 | $/issue (API list) |
|---|---|---|
| Opus lean (production) | 218–219 | 0.072–0.081 |
| Sonnet single-shot, new prompt (3 runs) | 213, 214, 202* | 0.016–0.026 |
| Opus single-shot | 209 | 0.062 |
| Haiku single-shot | 192 | 0.0035 |

\* one invalid file (bbox written as 4 tab fields) that the retry did not fix.

Every one-shot reader missed the same 5 Ravenna lines above the zoom. Count those separately as an input gap.

## 2. Arms to run

Add a `codex` backend to the harness (a new function next to the Claude one; keep the same prompt text, images,
validator and single automatic retry on invalid output). Two structures:

- **single**: one `codex exec` call per issue, all crop images attached (`-i img1 -i img2 ...`), the full prompt on
  stdin, no tools needed (use the most restrictive sandbox, `--sandbox read-only`), write the TSV to stdout; capture
  stdout and the session's token usage.
- **lean**: the production structure, `lanes.py`'s exact `codex exec` command, with the reader able to read the crop
  files from disk and fetch an extra zoom with `prefetch_zooms.py` as Claude lanes do.

Models and effort: every model your plan offers that production could use (at least the default `gpt-6.1-sol` and the
smallest/cheapest one offered), at `model_reasoning_effort` = minimal (if offered), low, medium, high (and xhigh if
offered). Start with a 3-issue screen (the same 3 as the earlier screens: see `cheap_models.md`) for every
model×effort×structure; run the full 13 only for arms within ~10% of the best screen score, or that are much cheaper.
Run the two most promising full arms twice more to measure run-to-run variance.

## 3. Measure usage, not dollars

The plan's binding constraint is the weekly usage meter. For every run record:
- the 5-hour and weekly `used_pct` from `codex_probe()` (or the session log's rate-limit lines) immediately before and
  after the run, with nothing else using the account during the run;
- input, cached-input, output and reasoning tokens per issue from the session logs;
- wall-clock seconds per issue.

Compute **weekly-meter % per issue** for each arm. The meter has 1% resolution, so batch enough issues (repeat the 13
if needed) to move it by several points, or fit the per-token weights from token counts across arms and check them
against the meter. Also report the implied **issues per full week of plan** = 100 / (% per issue), and
**correct rows per week** = issues per week × (matched rows / reference rows).

## 4. Scoring

Use `no_local_call.py score`'s logic (extend it to your outputs): adjudicated reference, label splits counted right,
reader's local/distant flag ignored, rows in non-local reports counted but not penalised. Canonicalise before
comparing (spaces, punctuation, `@`/`to`/`-`, `c`/`cts`/`¢`, `½` vs `1/2`, row order, case, fuzzy commodity label). For
each arm report: matched, differ (same row, different digits), missed, extra, invalid files after retry, input-gap
misses (Ravenna), and "?" or bracketed doubtful digits filled in. List every differ row with both readings.

## 5. Tuning experiments (after the sweep)

Run each on the best 1–2 arms, on the 13 issues:
1. **Effort by size.** Compute per issue: number of crops, crop pixel area, number of price-like tokens in the LoC OCR
   of the crops, reference rows. Does higher effort reduce misses mainly on large issues? Propose a rule (e.g. low for
   ≤15 expected rows, medium/high above) and evaluate it.
2. **Completeness re-read.** If the returned row count is well below the OCR's price-line count, or one column of a
   multi-town table has no rows, re-run once with "You returned N rows; the region has about M price lines; list
   every printed price line". Measure recall gain and added usage.
3. **Image detail.** If the CLI exposes image detail/resolution, compare default vs high detail on the 3-issue screen.
4. **Prompt caching.** Keep the instructions as an identical prefix across calls and check cached-input tokens; report
   the usage saved.

## 6. Larger validation

Pick ~25 issues with local reports from the 1880s–1910s from `results/market_local/` on the `queue-state` branch,
preferably ones with two independent readings that agree on ≥95% of prices (quasi-gold), mixing small and large
reports. Run the recommended Codex setting and compare with the stored readings the same way. Report agreement and any
systematic loss (whole reports, cut-off top lines, table columns).

## 7. Deliverables

- `output/cost_tests/openai_readers.md`: setup (exact CLI version, model names, commands), the results table
  (model × effort × structure: /225, /247, differ/missed/extra/invalid, weekly-% per issue, issues per week, correct
  rows per week, seconds per issue), variance, tuning results, the validation, typical errors with examples, and a
  recommendation: the `lanes.py` settings (`--model`, `--effort`, structure, any size rule) that maximise correct rows
  per week for a Codex plan, and how it compares with Claude Sonnet single-shot and Opus lean.
- Raw outputs in `work/cost_tests/openai/` (gitignored); per-item scores in
  `output/cost_tests/openai_readers_results.json`; harness changes in `scripts/experiments/`.
- Commit with clear messages and push branch `codex/openai-reader-test`. Do not merge to main, do not change
  `scripts/lanes.py` defaults on main, and do not claim live queue work during the test.
- Keep total usage under about 15% of one week's plan; stop and report if a 5-hour limit is hit mid-sweep.
