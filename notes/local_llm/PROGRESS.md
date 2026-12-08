# Local / open-weight LLMs for market_local: progress log

Branch `claude/local-llm-markets`. The report will go in `notes/local_llm/REPORT.md`.

## 2026-12-08
- Read the pipeline and the earlier 13-issue OpenRouter test (`output/cost_tests/openweight.md`). There, the best
  cheap open model, Qwen4-35B-A3B, matched 189 of 225 rows (repaired) against Claude's 212.
- Reference labels: the 9,150 finished market_local issues on `queue-state`, 3,443 of them with local price rows.
  They are catalogued in `data/markets/local_llm_eval/catalog.csv` (`scripts/markets/local_llm/catalog.py`).
- Eval sample: 210 issues (`sample_eval.py`, `sample.csv`).
  - 170 issues with local rows: 5,633 reference rows. 45 were read by Claude, 95 by Codex and 30 by other readers.
  - 40 issues that have candidate regions but no local report.
  - Stratified by state × decade, at most 2 issues per paper.
- Inputs: the exact production zooms (prefetch_zooms on each issue's regions.json), plus a zoom of any reference
  report the reader found outside them (`fetch_eval.py`). These are being fetched from LoC now.
- Runner: `run_transcribe.py`. It makes one request per issue to any OpenAI-compatible endpoint (OpenRouter or a
  local server).
- Scorer: `score_transcribe.py`. It reports row recall and precision with bootstrap CIs, commodity, price and unit
  agreement, schema validity, and hallucinated rows.
- OpenRouter key added (about $134 of credit). Pricing research is saved in `pricing_research.md`.
- Running now on OpenRouter, 10 models: Qwen4-35B-A3B, Gemma 4 26B and 31B, Qwen3-VL 8B and 30B, Qwen3.5-9B, Mistral
  Small 3.2, Gemma 3 4B and Ministral 3B, plus Claude Haiku 5.5 in the same harness as a baseline.
- The permission classifier refused two ways of building llama.cpp: compiling a git clone, and installing
  llama-cpp-python from PyPI. CPU tests use PyTorch + transformers instead.

### Later on 2026-12-08
- Inter-reader ceiling: on 1,179 queue replicate pairs (the same issue read twice by production readers, mostly
  Codex vs other readers), the second reading matches the first on only **74% of exact rows** (F1 0.740, 95% CI
  0.717–0.764; 0.757 with commodity and grade joined). No model can be expected to score much above ~75% against a
  single reference. Script: `replicate_agreement.py`; output: `data/markets/local_llm_eval/replicate_agreement.json`.
- About 20 OpenRouter models are running, plus a Qwen4 variant with reasoning off (`--tag qwen4-35b-a3b_noreason`;
  ~950 output tokens instead of ~6,500). Background agents are running the screen stage (`run_screen.py`), small
  VLMs on CPU (`run_hf_local.py`), and the OCR-text-only route (`ocr_text.py`, `run_text.py`).
- First hand-check (Qwen4, ML_sn83035216_18710916e1): the reference was right on both price disagreements. Qwen4
  read "1 25@1 35" as "1 25@1 25" and "35" as "25". Another issue showed Qwen4 stopping after 6 of 31 rows.
- Interim failure modes: Qwen3.6-35B reasons until it hits the 16k-token limit (11 of 25 empty replies); Qwen3-VL-8B
  sometimes loops until the length limit; Gemma 3 12B returns nothing usable; small models invent rows on the
  negative issues (Qwen3.5-9B produced 683 rows on 6 negative issues).

### Scored against Opus (gold; owner: "Opus is the gold standard"), 2026-12-08 evening
Claude arms now run only through our own headless CLI (`run_claude_cli.py`). The earlier OpenRouter-Claude replies
are in `data/markets/local_llm_eval/superseded_openrouter_claude/` and are not used. Gold = Opus 5.5, single shot,
same crops and prompt, all 210 issues (`runs/claude_cli_opus`). Scorer: `score_transcribe.py --ref claude_cli_opus`.

| reader | issues | F1 vs Opus [95% CI] | price right when commodity matches | $/issue |
|---|---|---|---|---|
| production queue readings (agents, mostly Codex) | 210 | 77.0 [73.7–80.4] | 90.2 | – |
| Sonnet 5.5, single shot (CLI) | 210 | 61.9 [56.6–67.2] | 90.5 | 0.027 |
| Haiku 5.5, single shot (CLI) | 210 | 61.8 [57.6–66.3] | 88.4 | 0.0035 |
| **Qwen4-35B-A3B (open)** | 142 | **52.7 [46.6–58.9]** | 79.5 | 0.0027 |
| Qwen3.8-27B | 60 | 45.5 [33.8–56.9] | 90.0 (fails on 19 of 60 issues) | 0.018 |
| Qwen4, reasoning off | 210 | 38.1 [33.4–43.2] | 77.4 | 0.0004 |
| GLM-4.6V, Nemotron 3.5, Qwen3-VL-235B, Gemma 4 31B, Mistral Small 3.2 | 60–142 | 20–31 | 57–77 | ≤0.006 |

Prompt variants, dev split (71 issues), scored against Opus. Qwen4: v1 53.5 (47 issues), v2 checklist 56.4, v3 copy
first 57.8, v2 one zoom per request 50.7. Gemma 4 31B: 26.4 → 25.2 (no gain). Qwen3-VL-235B: 23.5 → 29.6.
Prompting gives Qwen4 about +3–4 F1 points (noisy). It does not rescue the weaker models.

Screen stage done (`screen_results.md`): Qwen4-35B-A3B 25/26 local pages with 2 false alarms; CLI Haiku 26/26
with 4. OCR-text route done (`ocr_text_results.md`): it loses one half to two thirds of the rows; not viable.

### Corrections after the hand-check (2026-12-08, late)
- The price normalisation now treats "20 a 22" = "20@22" and drops "cents" and "c". With it, and Qwen4 on all 210
  issues, the F1 against Opus is: production queue 77.3, Sonnet 62.5, Haiku 62.0, **Qwen4 58.3 [54.0–63.0]**,
  Qwen4 with reasoning off 40.2, Qwen3.8-27B 45.6 (fails on 35 of 119 issues), Qwen3-VL-235B 24.1, Gemma 4 31B 23.0.
- Prompt variants, rescored with Qwen4 v1 on the same 69 dev issues: v1 59.4, v2 58.0, v3 58.5, few-shot 42.5
  (10 failures), one zoom per request 51.4. **No prompt beats the production prompt for Qwen4**; the earlier "+3–4"
  came from comparing against only 47 v1 issues. Few-shot helps Gemma 4 31B a little (23 → 29) but it stays far
  behind.
- Blind hand-check, 40 Qwen4-vs-Opus disagreements (`blind_check.md`): Opus right 17, Qwen4 right 11, formatting
  only 8, unreadable 3, both wrong 1.

### "?" digits, and the blind check of production vs Opus (2026-12-08, late)
- **Blind check, 40 production-vs-Opus disagreements** (`data/markets/local_llm_eval/blind_check_queue/`):
  production right 21, Opus right 11, both 3, neither 2, unreadable 3. On price disagreements, production was right
  11 times and Opus 3. The main pattern: Opus (single shot) writes "?" for a faint ½, ¼ or 0 that the print shows.
  So Opus single shot is a cautious gold, and the production agent readers are better on prices.
- **"?" rates:** Opus writes "?" in 7.8% of eval price rows; production readers 5.0% in the eval and 2.8% of all
  125,091 finished rows (3,453 rows); Qwen4 5.1%, Sonnet 4.3%, Haiku 4.5%. Of the 428 Opus "?" rows, other readers
  filled the digit in 198; where two or more filled it, they agreed in 87 cases and disagreed in 39.
- **Scorer:** a reading that fills a gold "?" consistently now counts as a match (`wild`; `--no-wild` gives the old
  behaviour). With it, F1 vs Opus: production 80.0, Sonnet 63.9, Haiku 63.9, Qwen4 59.9.
- Owner (2026-12-08): we want the best guess at a digit, not "?". Proposed change in REPORT/answer; not applied to
  main (needs the owner's go-ahead, since the queue requires main's instructions).

### Re-screen of finished issues and the paper-decade gate (2026-12-08, night)
- **Gate check** (queue's own definition, `queue.py era_status`): 278 paper-decades are closed (every screen sample
  read, none with a local report). 25 of them also had other issues read: 2 of those 25 turned out to print local
  reports (sn84022835 in the 1870s, 19 issues; sn84020107 in the 1890s, 2). The 1-in-50 audits so far: 2 local
  in 31. Small numbers, but a closed decade is not a certain "no".
- **Re-screen running** (`scripts/markets/local_llm/rescreen.py`, Qwen4-35B-A3B, production screen prompt and
  views). Target: 4,231 finished issues (23,472 pages) with no local report whose paper prints local reports in
  other finished issues. Replies go to `data/markets/local_llm_eval/rescreen/`. The LoC page images are the
  bottleneck (one catalogue lookup per issue at 15 a minute, then 1–2 MB per page). Nothing is written to the
  queue; flagged pages are kept in work/ for checking.
- **Re-screen, first 1,815 pages (333 issues, random order):** Qwen4 flagged a local report in 111 issues. Opus (our CLI,
  same screen question and views) confirms 103 of them, and in 95 the report is on a page the reader never saw (no
  OCR region, no overview). **Confirmed miss rate among finished no-report issues of papers that print markets:
  30.9% [26.0–35.9%], about 1,300 [1,100–1,500] of the 4,231 issues.** Hand-checked examples:
  - Tipton, Iowa, 1872-04-18 p4: a full "THE MARKETS" column.
  - Toledo, Iowa, 1872-12-19 p3: the paper's own "Market Reports, Toledo"; the name probably sent it to the
    distant filter as Toledo, Ohio.
- Best-guess digit rule pushed to main (a860ae5dd) at the owner's request.
- Correction: the Toledo, Iowa miss was NOT the distant filter (home_cities() already treats a paper's own town as
  home). Page 3 had OCR but the pre-locator found 0 candidate regions on it. These misses are the pre-locator's,
  which the page screen catches.
- Page screen for every machine (branch claude/screen-fallback, ready to merge into main): haiku_screen.backend()
  chooses claude (Haiku), then OpenRouter Qwen4 (OPENROUTER_API_KEY), then the codex CLI. The feeder prints the
  backend or warns. OpenRouter was tested end to end; Codex only with a stand-in codex program.

### Synthetic test: Qwen4 misses about 3 in 10 two-price changes; do not skip reads on its word (2026-12-08)
Script `scripts/markets/local_llm/synth_repeat.py` (branch `claude/local-llm-markets`), results in
`data/markets/local_llm_eval/repeat_synth*.json`, images in `repeat_synth_img/`. For each of the 58 distinct
earlier-issue report crops of the 72 pairs:
- **copy test:** the crop against a re-scanned copy of itself (rotated up to 0.6°, rescaled ±3%, blurred, gamma,
  noise). Truth: identical.
- **swap test:** the same, but two price figures on different lines are swapped first (located from LoC's ALTO OCR:
  words with at least two digits, similar size, different text). Truth: changed.

| model (same prompt) | copies called identical | swaps missed (called identical) | cost / pair |
|---|---|---|---|
| Qwen4-35B-A3B | 56/58 (97%) | **17/58 (29%)** | $0.0006 |
| Qwen4, prompt that lists every price first | 53/58 | 20/58 | $0.001 |
| Qwen3-VL-235B | 53/58 | 24/58 | $0.0002 |
| Opus (our CLI) | 55/58 | **6/58 (10%)** | $0.017 |
| Qwen4 and Opus must both say identical | 53/58 | 5/58 | |

- Qwen4's misses include clean, legible swaps (Painesville 1872: corn 65 ↔ shoulders 10; Urbana 1870: Timothy
  1.00 ↔ Middlings 4.00). Asking twice does not help: the misses repeat.
- Opus's 6 misses are on figures that are nearly illegible in both prints (Wichita 1884 live stock, Ottumwa 1870
  coffee).
- The pixel comparison (`samecheck.py`) passes almost all swaps: it allows two mismatched words for a new date line,
  and a two-figure swap fits within that.
- A swap is the hardest change to see (same figures, same column, only their order changes). Real changes usually
  alter more figures, so these rates are an upper bound on real misses. But a 29% miss rate on a two-figure change
  is far from the target (well under 1%).

**Verdict:** the 11/11 above was luck on a small sample. Do not copy rows on a Qwen4 "identical". Opus is much better
but still misses 1 in 10 two-figure swaps and costs about a fifth of a read, so skipping reads saves little. The safe
uses are the audit (compare two readings of a likely reprint) and flagging stale lists, not replacing a read.
Hand grading of the 72 real pairs: https://claude.ai/artifact/VZLhkfmf6Qo6Gc1Ls5QqDs (grades are saved with the page).
