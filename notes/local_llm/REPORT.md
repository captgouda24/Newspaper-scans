# Can a local / open-weight model do the market_local work? (2026-12-08)

Branch `claude/local-llm-markets`. Scripts are in `scripts/markets/local_llm/`; eval data is in
`data/markets/local_llm_eval/` (crops on Hugging Face, see `data/MANIFEST.md`). The running log is `PROGRESS.md`.
Detailed notes: `screen_results.md`, `ocr_text_results.md`, `blind_check.md`, `cpu_results.md` and
`pricing_research.md`.

## Answer in short
- **Screen (does this page carry a local market report?): yes.** Qwen4-35B-A3B matches the current Haiku screen:
  25/26 local pages with 2 false alarms, against Haiku's 26/26 with 4, on the 334-page screen test, at half the cost
  per page. It can replace Haiku now.
- **Transcription (the price rows): not as a full replacement, but close, and usable in a hybrid.** The best open
  model, Qwen4-35B-A3B, scores F1 58% against Opus on 210 issues. Single-shot Claude scores 62% (Haiku and Sonnet),
  and the production agent readers 77%. Qwen4 gets about 15% of prices wrong where Claude gets about 10%. Every
  other open model scores 46% or less.
- **Hybrid that works:** Qwen4 reads every issue, and the third of issues where its output fails the validator go
  to Claude. That reaches 62–63%, the same as Claude single-shot alone. It still trails the production agent
  readers (77%).
- **Not viable:** OCR-text-only (it loses half to two thirds of the rows), models under ~30B (they invent rows or
  return nothing), CPU inference at volume, and Qwen4 with reasoning off (40%).
- **Cost:** open models are cheap either way. Hosted Qwen4 costs about $2.60 per 1,000 issues to transcribe, and
  your own GPU would cost cents in electricity. The binding question is accuracy, not price.

## How it was tested
- **Eval set:** 210 finished market_local issues from `queue-state`: 170 with local price rows and 40 with candidate
  regions but no local report. Stratified by state × decade, at most 2 per paper. Inputs are the exact production
  zoom crops (prefetch_zooms on each issue's regions.json).
- **Gold:** Opus 5.5 (the owner's gold standard), single shot, the same crops and the production prompt, through
  our own `claude -p`. Every model gets the same single request: the production reader rules plus the compact TSV
  spec, with all crops in one message.
- **Scoring** (`score_transcribe.py --ref claude_cli_opus`):
  - Row F1 on (commodity+grade, price) with ranges and units normalised.
  - "Price right when the commodity matches".
  - Schema validity and invented rows on the 40 negative issues.
  - 95% CIs by bootstrap over issues.
- **Noise floor:**
  - Two production readers of the same issue agree on only 74% of rows (1,179 queue replicates).
  - In a blind hand-check of 40 Qwen4-vs-Opus disagreements, Opus was right 17 times and Qwen4 11, and 8 were
    formatting only. Opus single-shot is a good but imperfect gold, so gaps of a few points are within noise.
- **Claude models were run only through our own CLI.** The early OpenRouter-Claude replies are kept in
  `superseded_openrouter_claude/` and not used.

## Transcription results (F1 against Opus; 210 issues unless noted)

| reader | F1 [95% CI] | price right when commodity matches | failed issues | local report where Opus has none (of 42 issues) | $/issue (list) |
|---|---|---|---|---|---|
| production queue readings (agents; mostly Codex) | 77.3 [73.9–80.8] | 90.5 | 0 | 3 issues | – |
| Claude Sonnet 5.5, single shot | 62.5 [57.2–67.8] | 91.4 | 0 | 3 | 0.027 |
| Claude Haiku 5.5, single shot | 62.0 [57.7–66.5] | 88.7 | 0 | 4 | 0.0035 |
| **Qwen4-35B-A3B** (open, 35B MoE, 3B active) | **58.3 [54.0–63.0]** | **85.0** | 3 | 6 | 0.0027 |
| Qwen4 → Haiku when Qwen4's output is invalid (71 issues routed) | 61.6 | 86.0 | 0 | | ~0.004 |
| Qwen4 → Sonnet when invalid | 62.8 | 88.6 | 0 | | ~0.012 |
| Qwen3.8-27B (119 issues) | 45.6 [37.2–54.1] | 87.3 | 35 (reasons past 16k tokens) | 0 of 22 | 0.018 |
| Qwen4-35B-A3B, reasoning off | 40.2 [35.1–45.3] | 81.5 | 0 | 2 | 0.0004 |
| GLM-4.6V (72 issues) | 29.0 | 74.5 | 3 | 1 of 13 | 0.006 |
| Qwen3-VL-235B-A22B | 24.1 | 80.6 | 3 | 9 | 0.002 |
| Gemma 4 31B | 23.0 | 66.1 | 0 | 7 | 0.0004 |
| Nemotron 3.5 Super VL, Mistral Small 3.2, Ministral 3/14B, Llama 4 Scout, Gemma 4 26B, Qwen3-VL 8B/30B, Qwen3.5-9B, Gemma 3 | 1–25 | | | many invent rows | ≤0.004 |
| small VLMs on CPU, 20 issues (Gemma 4 E4B best: row recall 22.6% vs the queue reference; Qwen3-VL-4B 8%, Gemma 4 E2B 4%, Qwen3-VL-2B 2%, MiniCPM-V 4.7 1B 0%) | | | | | free; 1–5 min per issue on 4 CPUs, see cpu_results.md |

The full per-model table, including models with fewer issues, comes from
`python3 -I scripts/markets/local_llm/score_transcribe.py --ref claude_cli_opus`.

**Prompt optimisation (dev split, 69 issues; the test split was never used for tuning):**

| variant | Qwen4 F1 | Qwen3-VL-235B F1 | Gemma 4 31B F1 |
|---|---|---|---|
| v1 production prompt | 59.4 | 33.9 | 23.1 |
| v2 + error checklist | 58.0 | 32.7 | 26.7 |
| v3 + copy the lines first | 58.5 | | |
| few-shot (2 worked examples) | 42.5 (10 failures) | 29.6 | 28.7 |
| one crop per request | 51.4 | | |

Prompting did not help the best model; the production prompt is already about right. Few-shot helps weak models
slightly but leaves them far behind. The remaining lever is **fine-tuning** (a LoRA on Qwen4 with Opus readings as
labels; not run here, needs a GPU; see "Next steps").

**Failure modes of the open models** (examples in `blind_check.md` and `disagreements.py` output):
1. **Faint digits and fractions misread:** "1 25@1 35" read as "1 25@1 25", "35" as "25", "5 00" as "4 00", "8¼" as
   "8".
2. **Long lists stopped partway:** in one issue Qwen4 transcribed 6 of 31 rows. Rows are also skipped in two-column
   tables.
3. **Distant markets recorded as local:** Cincinnati coffee, East Liberty stock yards.
4. **Format slips that void an issue under strict validation:** a page field "1 3", local reports with no rows,
   shifted TABs. One third of Qwen4 replies need the deterministic repair, which is what makes the "route invalid
   to Claude" hybrid cheap.
5. **Reasoning loops:** Qwen3.8-27B and Qwen3.6-35B think until the token limit and return nothing on 20–45% of
   issues.
6. **Small models (≤12B) invent fluent, well-formed price tables.** Format compliance says nothing about accuracy.

## Screen results (334 pages of the 50-issue screen test; 26 local pages)

| screen | local pages found | false alarms (of 308) | $/page | prompt tokens/page |
|---|---|---|---|---|
| Haiku via our CLI (production) | 26/26 | 4 | 0.0017 | 16.3k |
| **Qwen4-35B-A3B** | **25/26** | **2** | **0.0008** | 11.0k |
| Qwen3.5-9B | 26/26 | 12 | 0.0013 | 11.0k |
| Gemma 4 26B / Qwen3-VL-8B | 21/26 | 13 / 19 | ≤0.003 | |
| Qwen4, overview image only | 22/26 | 6 | 0.0003 | 2.2k |
| LoC OCR (old screen) | 21/26 | 33 | 0 | |

Qwen4's one miss is the page every model missed: a one-sentence news item, arguably not a market report.

## Throughput and cost

Measured per request on OpenRouter for Qwen4: transcription about 4k prompt tokens plus 6.8k output tokens (mostly
reasoning) per issue, 33 s wall time; screen about 11k prompt tokens plus 300 output tokens per page.

**Cost per 1,000 issues** (8 pages screened per issue; API list prices or rental):

| setup | screen | transcription | total | notes |
|---|---|---|---|---|
| current production (Haiku screen + Claude/Codex agents) | ~$14 | ~$55–80 | **~$70–95** | API-equivalent; billed against plans |
| Qwen4 via OpenRouter (screen + transcribe) | $6 | $2.7 | **~$9** | accuracy as in the tables above |
| Qwen4 screen + Qwen4 transcribe + Haiku for invalid third | $6 | $2.7 + $1.2 | **~$10** | F1 ≈ Claude single shot |
| Qwen4 screen + current agent readers | $6 | $55–80 | ~$60–85 | keeps production accuracy, saves the screen cost |
| your own RTX 4090 (electricity ~$0.07/h) | | | **~$0.3–1** | ~150–300 issues/h, see below |
| rented 1× H100 (~$2–4/h) | | | **~$3–6** | ~700–1,000 issues/h, see below |

**What 1,000+ issues per hour needs** (estimated from published vLLM numbers; not measured on our crops; the
container has no GPU):
- **The screen dominates the compute:** 8 pages × 11k image tokens is about 90k prefill tokens per issue, so about 25k
  prefill tokens/s at 1,000 issues/hour. Transcription needs about 2k output tokens/s at that rate (6.8k per issue).
- **One RTX 4090 (24 GB, Qwen4 at 4-bit):** fits, but leaves little room for batching. Roughly 150–300 issues/hour
  with screen plus transcription, or 400–700 with transcription only.
- **RTX 5090 (32 GB):** roughly 2× a 4090.
- **Mac (M-series, ≥32 GB):** one request at a time, about 30–50 issues/hour. Fine for testing, not for volume.
- **1× H100 80 GB (FP8, vLLM, large batches):** roughly 700–1,000 issues/hour for both stages; 2× H100 to be safe
  above 1,000. Rented at $2–4 per GPU-hour (Runpod, Lambda, Vast), that is about $3–8 per 1,000 issues.
- **Cutting reasoning would multiply throughput ~5×**, but it costs 18 F1 points. Not recommended.

## Recommendation
1. **Replace the Haiku page screen with Qwen4-35B-A3B now** if you want to cut Claude usage. Its quality is equal
   (25/26, 2 false alarms) and its cost is half via OpenRouter, or near zero on your own GPU. Keep all five images
   per page.
2. **Do not replace the transcription readers with an open model yet.** Qwen4 single shot is about 4 points below
   Claude single shot and about 19 below the production agents, with 15% vs 10% wrong prices.
3. **If cost matters more than the last few points, use the hybrid.** Qwen4 reads, and Claude re-reads the ~1/3 of
   issues whose Qwen4 output fails validation. That matches Claude single-shot accuracy at about 1/5–1/10 of the
   reader cost. A Claude audit sample (5–10%) would keep measuring the error rate.
4. **Most promising next step: fine-tune Qwen4 on Opus readings.** Use 2–5k issues, either our finished issues
   re-read by Opus or the existing Claude-read issues. A LoRA run on one rented H100 for a few hours costs about
   $10–30, then re-test on this eval's held-out split. Domain fine-tuning typically fixes exactly the failure modes
   seen here (format, digit conventions, completeness).
5. **For 1,000+ issues/hour on your own hardware:** one H100-class GPU (or two RTX 5090s) running vLLM with
   Qwen4-35B-A3B in FP8/AWQ. A single RTX 4090 gives a few hundred issues/hour.

## Caveats
- The gold is Opus single shot, not the production agent. It is right in about 60% of its disagreements with
  Qwen4, so absolute F1s are understated for every model.
- Hosted endpoints were used as stand-ins for local inference. They run the same open weights, but provider
  quantization (often fp8) and image resizing differ, and temperature 0 is not deterministic across providers.
- GPU throughput figures are estimates from published benchmarks and token counts, not measurements on our crops.
- Some open models have fewer than 210 issues (runs stopped by the budget or rate limits); their CIs are wide.
- llama.cpp could not be built in this container (refused by the session's permission policy), so CPU numbers use
  PyTorch, which is slower than llama.cpp would be.

## Whole-project cost implied (about 280k market_local issues remaining of 288k; ~6.7 pages per issue)

| setup | F1 vs Opus | cost for the rest | time |
|---|---|---|---|
| current production (Haiku screen + agent readers) | 77 | ~$16k–27k API-equivalent | current pace |
| Qwen4 screen + agent readers | 77 | ~$13k–24k | same |
| Qwen4 both stages, OpenRouter | 58 | ~$1.9k | days, depending on rate limits |
| Qwen4 + Haiku for the invalid third | ~62 | ~$2.0k | same |
| Qwen4 + Sonnet for the invalid third | ~63 | ~$3.2k | same |
| Qwen4 on own RTX 4090 | 58 | ~$100 electricity (+ $0.6–1.3k for the Claude fallback) | ~1,400 GPU-hours |
| Qwen4 on rented H100s | 58 | ~$1,000 (+ fallback) | ~330 GPU-hours |

A fine-tuning trial (Opus labels for 2–5k issues plus a few H100-hours) would cost about $100–200. This study
spent about $21 on OpenRouter and about $20 (list price) on Claude through the CLI.
