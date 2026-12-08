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
