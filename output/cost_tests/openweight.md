# Open-weight vision models (OpenRouter) as newspaper price readers, tested (2026-12-07)

Question: can an open-weight vision model, served through OpenRouter, transcribe our prices nearly as accurately as
Claude, and at what cost? Everything below was run except the projection in the last section. Harness:
`scripts/experiments/openweight_test.py` (run / score); raw responses and converted files:
`work/cost_tests/openweight/` (scratch); per-item scores: `output/cost_tests/openweight_results.json`.

## Set-up (same inputs, instructions and scorers as the Claude tests)
- **Local markets**: the 13-issue test of `output/cost_tests/reader_variants.md` (225 reference rows). Images: the
  same pre-fetched zooms every Claude variant got (`work/model_tests/market_local/compact2`, full size). Instructions:
  `prefetch_zooms.RULES_BASE` + the compact TSV spec (`scripts/markets/compact_tsv.py`), with "write issue.tsv" changed
  to "reply with only these lines". The reply goes through `compact_tsv.parse`, `validate_local.py` and the counting of
  `scripts/models/market_local_test.py score`.
- **Ad pages**: the 10 pages of `output/cost_tests/ads_reader.md` (307 reference prices, 272 ads). Images: overview +
  all 6-12 tiles (`work/cost_tests/ads/prefetch`, full size). Instructions: `ads_reader_cost.RULES` (same edit). Reply
  converted with `ads_reader_cost.tsv_to_json` and scored with `ads_reader_cost.score_page`.
- **Single shot**: one chat-completions request per issue / page with all its images (at most 13), temperature 0,
  provider pinned with `allow_fallbacks: false`, cost from each response's `usage.cost`. Unlike Claude's agent reader
  there is no extra zoom, no second turn, and no "FIX NEEDED" round trip from the validator.
- **Two local scores.** *strict* = the reply as it is (code fences removed), exactly as a Claude file is scored: one
  bad row makes the whole issue invalid (0 rows). *repaired* = after a deterministic clean-up applied to every model
  the same way (`local_tsv_fix`): drop stray prose lines, re-align price rows with one TAB too many or too few, drop
  rows with no commodity or price and local reports with no rows. Repaired is the fairer measure of what a model
  *read*; strict shows how well it follows the format. *joined* (a side measure) also counts a row as matched when
  only the commodity/grade split differs ("Hides, flint" vs "Hides" + grade "flint", "No. 2" vs "2"); Claude's run
  scores 211 strict, 215 joined.
- Every model was checked for a public Hugging Face weights repo (safetensors): all nine have one (below).

## Results

Claude baselines: local **212/225 at $0.086/issue** (best optimized reader; the COMBINED run in
`reader_variants.md` scored 211 = 215 joined; on the 3 screen issues it matched **89/96**); ads (opt75) **prices
290/307 = 94%, ads 260/272, $0.55/page**.

### Screen: 3 local issues (96 reference rows; Claude 89)

| model | weights (HF repo, licence) | provider pinned (precision) | strict /96 | repaired /96 | $/issue | notes |
|---|---|---|---|---|---|---|
| qwen/qwen4-35b-a3b | Qwen/Qwen4-35B-A3B, apache-2.0 | Featherless (bf16) | 58 | **85** | **0.0023** | reasoning model, ~4k output tokens |
| moonshotai/kimi-k3 | moonshotai/Kimi-K3, licence "other" (custom) | Moonshot AI (first party) | **85** | **85** | 0.224 | costs 2.6x Claude; 402 credit errors, retried |
| qwen/qwen3.8-27b | Qwen/Qwen3.8-27B, apache-2.0 | Alibaba (first party) | 63 | 84 | 0.024 | long reasoning (~7k tokens) |
| z-ai/glm-4.6v | zai-org/GLM-4.6V, MIT | Z.AI (fp8, only endpoint) | 23 | 73 | 0.0066 | |
| mistralai/mistral-large-2512 | Mistral-Large-3-675B-Instruct-2512, apache-2.0 | Mistral (only endpoint) | 52 | 73 | 0.0034 | adds an extra TAB column |
| nvidia/nemotron-3.5-super-vl | NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-BF16, licence "other" (NVIDIA) | Together (precision not stated) | 69 | 71 | 0.0077 | Crusoe bf16 accepts only 1 image a request (2 of 3 failed: 11/96); first Together try ran out of tokens at 24k (retried at 64k) |
| qwen/qwen3-vl-235b-a22b-instruct | Qwen/Qwen3-VL-235B-A22B-Instruct, apache-2.0 | Parasail (fp8; all endpoints fp8) | 25 | 47 | 0.0028 | puts units in the grade field, drops second/third market columns |
| google/gemma-4-31b-it | google/gemma-4-31B-it, apache-2.0 | OpenInference (bf16) / Crusoe | 0 / 35 | 0 / 35 | 0.0003-0.0005 | ~300 image tokens an image: invents plausible markets (OpenInference) |
| meta-llama/llama-4-maverick | Llama-4-Maverick-17B-128E-Instruct, Llama 4 licence (gated) | Parasail (fp8, only endpoint) | 10 | 10 | 0.0023 | misreads most figures |

### Full sets (best models)

| model | local strict /225 | local repaired /225 (joined) | differ / missed / extra (repaired) | invalid (strict) | $/local issue | ad prices matched /307 | ads matched /272 | price differ / decimal / missed / extra | $/ad page | provider | failures |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Claude Opus 5.5 (baseline)** | **212** (211) | (215) | 9 / 5 / 5 | 0 | **0.086** | **290 (94%)** | 260 | 2 / 0 / 15 / 13 | **0.55** | Anthropic | - |
| qwen/qwen4-35b-a3b | 133 | **189** (197) | 13 / 23 / 39 | 3 of 13 | **0.0018** | 143 (47%) | 181 | 3 / 1 / 160 / 58 | **0.0066** | Featherless bf16 (all 23) | none |
| qwen/qwen3.8-27b | 154 | 175 (181) | 14 / 36 / 14 | 4 of 13 | 0.020 | not run | | | | Alibaba | 3 local requests refused (402, account out of credit; all 3 are issues with 0 reference rows, so the row score is complete) |
| z-ai/glm-4.6v | 52 | 135 (138) | 19 / 71 / 89 | 7 of 13 | 0.0057 | not run | | | | Z.AI fp8 | none |
| mistral, nemotron, kimi | screen only (above) | | | | | not run | | | | | stopped: account out of credit |

**Why the ad runs stopped.** The OpenRouter key has a $50 limit, but the *account* behind it had only $95 of credits,
$93.9 already used by other work when this test began. After $1.16 of this test's spend the account ran dry
(`/api/v1/credits`: 95.01 used of 95) and OpenRouter refused further requests (HTTP 402 "would exceed your available
credits"). qwen4-35b-a3b (the best and cheapest) got all 10 ad pages; qwen3.8-27b, glm-4.6v, mistral, nemotron and
kimi got no ad pages, and mistral, nemotron and kimi got only the 3 screen issues. Topping up the account and running
`openweight_test.py run --set ads --models ...` finishes the test from the cache.

## Typical open-model errors (qwen4-35b-a3b and qwen3.8-27b, the best two)
- **Guessing unclear digits instead of writing "?"** (against the "never infer" rule): reference `2?75@3.25` read
  `2.75@3.25`; `4?` read `48`; `95@1?0` read `95@100` (qwen4) and `95@160` (qwen3.8); `80 to 0?` read `80 to 09`.
- **Misread figures**: `8 1/2@9` read `81@9`; `3 to 3 1/2` read `3 to 3 1/4`; Wheat No. 2 `65` read `66`; tea `85 to 1 80`
  read `85 to 1 50`.
- **Missing whole parts of a report**: qwen4 dropped the first half of a Waynesburg list (wheat 1.10, rye 90, oats 40,
  butter, cheese, eggs) in ML_sn83035083; qwen3.8 dropped 8 rows of ML_sn87058333 (flour, middlings, bran, buckwheat,
  corn meal); qwen3-vl and glm dropped the St. Joseph and St. Louis columns of a three-town table.
- **Format slips that void a whole issue under strict scoring**: a row with no price (`Bacon ... ?` left empty), a local
  report with no rows, an extra or missing TAB that shifts commodity into the section field ("White Cloud | Wheat"),
  units in the grade field ("per bushel"). The repair recovers most of these (qwen4: 133 -> 189).
- **Ads**: fields slide one column, so `price_text` = "each" and `price_cents` = 1 on dozens of unpriced items
  (1872 Delaware page: 33 "prices", 0 of the 9 real ones); most of a dense 1905 page's prices missed (18 of 50); one
  decimal error (x10). Far fewer ads found (247 vs 272 in the reference; 181 matched).
- Gemma 4 (OpenInference) and Llama 4 Maverick produce fluent, well-formatted market tables that are largely invented
  or misread: format compliance says nothing about accuracy.

## Verdict
- **No open-weight model tested can be the main reader yet.** The best, **qwen4-35b-a3b**, is extraordinarily cheap
  ($0.0018 an issue, 1/48 of Claude) and reads most local rows (189/225 = 84% after repair, 197 counting
  split-only differences) but still has about 3x Claude's disagreements (36 vs 14 rows not matched) and fills
  unclear digits with guesses, the error the project cares most about. qwen3.8-27b is no better (175) at 10x the price,
  and Kimi K3 matched Claude on the screen (85 vs 89) but costs more than Claude ($0.22 an issue).
  On ad pages qwen4 matched only **47% of prices** (Claude 94%) and invents cent values from misaligned fields.
- **Claude blind re-reads on 5-10% would not rescue it.** The errors are spread over most issues (qwen4 disagreed with
  the reference in 7 of the 9 issues with local prices), so a 5-10% re-read sample can *measure* the error rate but
  leaves 90-95% of the errors in the data. To use a model as main reader it would need to reach roughly Claude's
  level on this test (about 205+/225 strict, 90%+ of ad prices); then a 5-10% Claude re-read would be an audit.
- **Projected cost if one were used anyway** (list prices of the endpoints tested, single shot):

| reader | local sample (288,419 issues) | ad pages (17.1 M) |
|---|---|---|
| Claude optimized (baseline) | $24,800 ($0.086) | $8.4 M (central, `ads_reader.md`; $0.55 on the test pages) |
| qwen4-35b-a3b alone | $520 ($0.0018) | $113,000 ($0.0066) |
| qwen4 + Claude blind re-read of 5% | $1,760 | $0.53 M ($0.42 M re-reads at $0.49/page central) |
| qwen4 + Claude blind re-read of 10% | $3,000 | $0.95 M |
| qwen3.8-27b alone | $5,800 ($0.020) | not measured |

  For local markets the whole Claude run is only about $25k, so the saving from an open model (at most about $22-24k)
  does not justify 84% accuracy. For ads the saving would be large ($8 M -> $0.1-1 M), so it is worth re-testing
  as open models improve, or with a two-pass design (open model finds ads and boxes, Claude reads prices), but not
  with today's models at 47% of prices.

## Spending
This test: **$1.16** in total (screen $0.83 including Kimi K3 $0.67, full local runs, 10 ad pages for qwen4 $0.07).
Per request costs and providers are in `openweight_results.json` (`items[].cost`, `items[].provider`).

## Caveats
- One run per model; temperature 0, but providers do not guarantee determinism. Screen results are on 3 issues only.
- Single shot vs Claude's agent: Claude could fetch one extra zoom and was sent back by the validator; the open models
  were not. The repaired score is meant to offset the second; the first matters on a few issues only.
- Providers resize images differently (Gemma got ~300 tokens an image on OpenInference); a provider with higher image
  resolution could do better for the same weights. Few endpoints are full precision (several only fp8).
- The references are earlier Claude readings (agreement, not truth); a model that differs from Claude is not
  necessarily wrong, but the examples above are checked misreadings or rule breaks.
