# Small open VLMs on CPU (transformers, no GPU): market_local transcription

Date: 2026-12-08. Branch `claude/local-llm-markets`. Runner: `scripts/markets/local_llm/run_hf_local.py`.
Replies: `data/markets/local_llm_eval/runs/cpu_*/<id>.json`. Scorer: `score_transcribe.py`.

## Bottom line

- **None of these models is usable for production on a CPU.** The best one, **Gemma 4 E4B**, gets 22.6% strict row
  recall on 20 issues. On the same 20 issues, hosted Qwen4-35B-A3B gets 48.1%, at about $0.0025 per issue. Gemma 4 E4B
  takes about 3.5 minutes per issue on this 4-core box. That works out to roughly 17 days for the 9,150 production
  issues, or about a week on a fast desktop.
- **Size and image resolution matter most.** Below 4B effective parameters the models mostly fail. At lower image
  resolution, Qwen 2B fell from 9.7% to 0% strict recall and Gemma E2B from 12.9% to 7.3% (6 issues each).
- **Many misses come from the output format, not from reading.** The 4B models often read the prices correctly but
  break the 8-field TSV schema. For example, they put the grade or unit into the commodity field, or drop columns.
  The strict scorer then rejects those rows, or the parser drops the whole report. Two lenient measures show this.
  - "Schema-free recall" counts a reference row when one line of the raw reply contains its commodity word and its
    price.
  - On it, Qwen3-VL-4B scores 32% on the 20 issues against 8% strict. Gemma E4B scores 35% against 23% strict.
  - These two lenient measures are upper bounds, because small numbers like "25" can match a different row by chance.
- **Gemma E4B beat hosted Gemma 4 31B on this subset** (22.6% vs 18.2% strict; schema-free recall 35% vs 52%, so
  this is mainly better schema compliance). The confidence intervals are wide, so do not read much into it.

## Setup

- **Machine:** 4 vCPU Intel Xeon (Sapphire Rapids class, with AVX-512 and AMX-BF16), 15 GB RAM, no GPU.
  - Software: torch 2.15 CPU, transformers 5.27, and torchvision 0.29.2 (installed with `--no-deps`; the Qwen3-VL
    processor needs it).
  - Microbenchmarks: bf16 GEMM about 1.5 TFLOPS (AMX), fp32 GEMM about 0.29 TFLOPS. Memory copy about 38 GB/s.
- **dtype:** bf16. fp32 was slower (Qwen 2B: 44 s vs 30 s to the first token on a cold run, 2.6 vs 3.1 tok/s
  decode) and used twice the RAM (12.9 GB vs 5.7 GB).
  - `torch.set_num_threads(4)`.
  - A static KV cache made no measurable difference (5.7 vs 5.3 tok/s), so I kept the dynamic cache.
- **Prompt:** exactly `common.transcribe_messages(tid)`, with each image passed as a PIL image. All zooms of an issue
  go in one request.
- **Decoding:** greedy, `max_new_tokens` 2000.
  - Small models loop a lot, so the runner stops generation once the last 48 generated tokens already appeared
    verbatim earlier in the output. These replies are marked `finish: "loop"`, and the text up to that point is kept
    and scored.
  - The loops I inspected were real: the same `R` line repeated, or "The price is 3c per pound..." over and over.
- **Image caps:**
  - Qwen-VL: each image is downscaled so that width × height ≤ `--max-pixels`. The default is 1.1 MP, which is
    roughly native for our crops of up to about 700×1500. The processor's own `max_pixels` is raised so that it does
    not resize again. One 16-px patch is merged 2×2, so one image token covers 32×32 px: a full-resolution crop is
    about 1,000 image tokens.
  - Gemma 4: the soft-token budget per image is set with `--gemma-budget`. The allowed values are 70, 140, 280, 560
    and 1120; the default is 280, about 0.65 MP. I used 560 (about 1.3 MP, so native for our crops).
  - MiniCPM-V 4.7: the processor's own slicing (up to 9 slices) applies after the 1.1 MP cap.
- **Issues:** the first 15 ready positive issues in `sample.csv` order, plus the first 5 negatives. The IDs are listed
  at the end.
  - Qwen 2B, Gemma E2B, MiniCPM, Qwen 4B and Gemma E4B all ran on all 20 issues.
  - The low-resolution checks ran on the first 6 positive issues.
- **Timing caveat:** the parent session's `claude -p` reader processes shared the 4 vCPUs during these runs. Decode
  speed for the same model varied by up to 2× (for example Qwen 2B ran at 1.6 to 7.5 tok/s), so the per-issue times
  below are somewhat pessimistic.
  - The first issue of each process also pays about 40 to 60 s of oneDNN/AMX warm-up.
  - Medians are more reliable than means here.

## Quality

### All 5 CPU models on the same 20 issues (15 with local rows, 549 reference rows; 5 negatives)

`python3 -I scripts/markets/local_llm/score_transcribe.py --common cpu_gemma-4-E4B-it_st560 cpu_Qwen3-VL-4B-Instruct cpu_gemma-4-E2B-it_st560 cpu_Qwen3-VL-2B-Instruct cpu_MiniCPM-V-4.7-1B qwen_qwen3-vl-8b-instruct google_gemma-4-31b-it google_gemma-4-26b-a4b-it qwen_qwen4-35b-a3b mistralai_ministral-3b-2512 google_gemma-3-4b-it`

(The rows without the `cpu_` prefix are the hosted OpenRouter runs on the same 20 issues.)

| run | issues | row recall [95% CI] | row precision [95% CI] | commodity recall | price exact given commodity | unit err | valid strict / repaired | issue recall | false local on neg issues (rows) | s/issue | out tok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **cpu_gemma-4-E4B-it_st560** | 20 | **22.6** [9.5–41.4] | 32.5 [15.1–46.5] | 26.7 | 29.0 | 27.3 | 45 / 90 | 93.3 | 20.0 (34) | 208 | 609 |
| cpu_Qwen3-VL-4B-Instruct | 20 | 8.0 [0.0–21.4] | 16.8 [0.0–45.1] | 10.9 | 10.6 | 10.0 | 75 / 100 | 60.0 | 20.0 (1) | 281 | 782 |
| cpu_gemma-4-E2B-it_st560 | 20 | 4.2 [0.4–11.0] | 13.7 [1.9–30.9] | 6.4 | 7.5 | 6.7 | 65 / 75 | 66.7 | 20.0 (21) | 72 | 334 |
| cpu_Qwen3-VL-2B-Instruct | 20 | 2.4 [0.0–7.4] | 24.1 [0.0–53.8] | 4.3 | 5.0 | 2.4 | 20 / 90 | 33.3 | 20.0 (1) | 102 | 370 |
| cpu_MiniCPM-V-4.7-1B | 20 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0 / 0 | 0.0 | 0 | 61 | 594 |
| hosted qwen3-vl-8b | 20 | 13.1 [4.2–28.3] | 6.0 [1.4–30.7] | 8.2 | 9.4 | 16.4 | 80 / 100 | 80.0 | 20.0 (13) | 86 | 4442 |
| hosted gemma-4-31b | 20 | 18.2 [8.4–35.0] | 21.3 [10.0–40.3] | 19.6 | 22.8 | 23.5 | 50 / 90 | 100.0 | 0 | 4 | 657 |
| hosted gemma-4-26b-a4b | 20 | 11.7 [2.6–27.2] | 5.8 [1.1–27.4] | 7.7 | 8.2 | 14.9 | 50 / 90 | 100.0 | 20.0 (1) | 20 | 2306 |
| hosted qwen4-35b-a3b | 20 | 48.1 [29.8–76.6] | 60.0 [43.5–76.6] | 53.4 | 54.6 | 53.6 | 75 / 100 | 93.3 | 20.0 (16) | 27 | 6872 |
| hosted ministral-3b | 20 | 6.9 [1.6–16.0] | 9.3 [1.8–20.8] | 7.9 | 8.1 | 8.0 | 50 / 100 | 80.0 | 40.0 (117) | 4 | 787 |
| hosted gemma-3-4b | 20 | 1.6 [0.0–4.6] | 3.4 [0.0–10.1] | 2.2 | 2.2 | 3.3 | 50 / 90 | 93.3 | 40.0 (49) | 25 | 1267 |

(The scorer's "perfect issues" and "$/issue" columns are left out. "perfect issues" is 0 for every model except
Qwen4-35B-A3B, at 6.7%; the CPU runs cost $0.)

### Lenient measures

These are upper bounds on what a format-tolerant parser could recover. The scripts are in the session scratchpad,
not in the repo; they reuse `score_transcribe.rows` and `norm`.

On the 15 positive issues (549 reference rows):

| run | strict row recall | price-only recall (parsed rows) | schema-free recall (raw text) |
|---|---|---|---|
| cpu gemma-4-E4B (st560) | 22.6 | 38.6 | 35.3 |
| cpu Qwen3-VL-4B | 8.0 | 17.1 | 32.4 |
| cpu gemma-4-E2B (st560) | 4.2 | 13.7 | 23.9 |
| cpu Qwen3-VL-2B | 2.4 | 7.1 | 12.2 |
| cpu MiniCPM-V-4.7-1B | 0.0 | 0.0 | 9.8 |
| hosted Qwen3-VL-8B | 13.1 | – | 33.9 |
| hosted Gemma 4 31B | 18.2 | – | 52.1 |
| hosted Qwen4-35B-A3B | 48.1 | – | 59.9 |

On the first 13 issues (10 positive, 262 reference rows), before the 5 large issues from 1900–1911 were added:

- Strict row recall:
  - Gemma E4B: 40.1%
  - Qwen 4B: 16.8%
  - hosted Gemma 4 31B: 30.9%
  - hosted Qwen4-35B-A3B: 81.3%
- Schema-free recall:
  - Gemma E4B: 58%
  - Qwen 4B: 57%
  - hosted Qwen3-VL-8B: 61%
  - hosted Gemma 4 31B: 67%
  - hosted Qwen4-35B-A3B: 85%

All models do much worse on the long reports of the 1900s and 1910s (65 to 102 rows). The small models stop early or
loop on them.

### Resolution test (first 6 positive issues, `--common`)

| run | image cap | prompt tok | strict row recall | price-only recall | s/issue |
|---|---|---|---|---|---|
| Qwen3-VL-2B | 1.1 MP (native) | ~3,100 | 9.7 | 22.6 | 120 |
| Qwen3-VL-2B | 0.45 MP | ~2,070 | **0.0** | 0.8 | 61 |
| Gemma 4 E2B | 560 soft tokens/image (~1.3 MP) | ~2,350 | 12.9 | 35.5 | 70 |
| Gemma 4 E2B | 280 (default, ~0.65 MP) | ~1,700 | 7.3 | 12.1 | 47 |

Keep crops at native resolution, about 1 MP. Halving the pixels saves only about 1/3 of the time, because decoding
dominates the run time, and it destroys digit accuracy.

## Speed and memory (this 4-vCPU box, bf16)

| model | params (total incl. vision) | prompt tok (mean) | prefill tok/s (median) | decode tok/s (median / best) | s/issue mean (median) | pos / neg s/issue | peak RSS |
|---|---|---|---|---|---|---|---|
| MiniCPM-V-4.7-1B | ~1.5 B | 1,977 | 212 | 12.0 / 13.0 | 61 (36) | 63 / 58 | 5.2 GB |
| Qwen3-VL-2B | 2.1 B | 3,108 | 178 | 5.6 / 7.5 | 102 (56) | 126 / 28 | 7.6 GB |
| Gemma 4 E2B (560) | ~5 B (2 B effective) | 2,349 | 155 | 6.3 / 6.7 | 72 (59) | 82 / 43 | 7.6 GB |
| Qwen3-VL-4B | 4.4 B | 3,108 | 122 | 3.4 / 3.9 | 281 (264) | 306 / 206 | 12.2 GB |
| Gemma 4 E4B (560) | ~8 B (4 B effective) | 2,349 | 106 | 3.4 / 3.8 | 208 (189) | 242 / 104 | 12.4 GB |

- **Prefill** is the time to the first token, including the vision encoder. On Qwen 2B, the vision encoder took 7 s
  of 17 s for one 1,893-token issue in a warm profile.
- **Decode** is memory-bandwidth bound. Decoding is 70–80% of the time per issue for the 4B-class models.
  - In the Qwen 2B profile, 57% of decode time was `mm` and 24% was KV-cache `cat`.
  - Peak RSS includes mmapped weights and grows with prompt length; the 8-zoom issue reached 7.7k prompt tokens.
- **Qwen3-VL-8B was not run.** In bf16 it needs about 17.5 GB, which does not fit in 15 GB. I did not try a quantized
  transformers path such as torchao or bitsandbytes CPU kernels. The hosted 8B scores only 13% strict on the same
  20 issues (below Gemma E4B), so it was not worth the time.
- **MiniCPM-V 4.7** loads natively in transformers 5.27 (`minicpmv4_7`). Its linear-attention layers fall back to slow
  reference PyTorch kernels without `flash-linear-attention`. It is still the fastest model here, but it is useless.

### Throughput extrapolation

- **Production mix:** about 38% of the 9,150 finished issues have local rows (3,443).
- **Expected output:** a correct transcription is about 15–20 output tokens per row. With about 33 rows per positive
  issue, that is about 700 output tokens.

| model | est. s/issue (prod mix) | issues/hour, this 4-vCPU box | 9,150 issues | likely on 8–16-core desktop (DDR5, transformers bf16) |
|---|---|---|---|---|
| Gemma 4 E4B | ~150 (0.38×240 + 0.62×100) | ~24 | ~16 days | ~45–60/h, ~6–8 days |
| Qwen3-VL-4B | ~240 | ~15 | ~25 days | ~30–40/h |
| Gemma 4 E2B | ~60 | ~60 | ~6 days | ~110–150/h (but about 4% recall) |
| Qwen3-VL-2B | ~65 | ~55 | ~7 days | ~100–140/h (but about 2% recall) |

- **Desktop estimate:** decode is bandwidth-bound. A dual-channel DDR5 desktop has about 60–90 GB/s, versus the
  roughly 25–40 GB/s effective seen here, so decode should be about 1.5–2.5× faster.
  - Prefill is compute-bound. This VM has AMX, which most consumer CPUs lack; 8–16 desktop cores without AMX should
    land at about 1–2× this box.
- **Quantized runtimes:** llama.cpp or ollama with Q4/Q8 weights would cut the bytes read per token by 2–4×, so decode
  should be another 2–3× faster. I could not test this because building llama.cpp was refused in this session.
- **Hosted comparison:** the whole set costs about 9,150 × $0.0025 ≈ $23 with hosted Qwen4-35B-A3B, at twice the
  recall.

## Failure examples

1. **`ML_sn2003060105_18810826e1`, Qwen3-VL-4B: correct reading, broken schema, zero credit.**
   - The model transcribed the Owosso City Market almost perfectly: Patent Flour per bbl $7 50, Flour 6 50,
     Meal fine bolted 1 50, Wheat No. 1 1 00 to 1 09, Corn in ear 20 to 25. The only clear misread is Oats "10 to 30"
     where the reference has "? to 30". It also correctly marked the Detroit Markets report as distant.
   - But it wrote each row as `\t\tcommodity\tprice`, without the grade, unit, b/s/u or confidence fields. The repair
     step cannot rebuild those rows, so the scorer counts 0 of 28.
   - Schema-free recall on this issue is high.
2. **`ML_sn82015486_18700113e1`, Gemma 4 E4B: column attribution.**
   - The table has a local column plus columns for St. Joseph and St. Louis. The model emitted all three columns as
     local rows: Wheat 50@80, 50@95 and 85@120; Corn 50@60 and 72@81. That gave 58 rows against 40 in the reference.
   - The local values themselves (Wheat 50@80, Oats 25@30, Barley 65@80, Potatoes 20) are right.
   - Qwen 2B on the same table invented a grade "No. 2" and the unit "per bu" for every row, including Flour.
3. **`ML_2010270509_18851009e1`, Gemma 4 E4B: prices shifted by one row.**
   - Reference: Wheat $ 40, Rye 30, Oats 20, Corn 30, Barley 25@30, Potatoes 25.
   - Model: Wheat No. 2 60@65 (invented), Rye 40, Oats 30, Corn 30, then Potatoes 25. Barley is dropped.
   - The model reads the prices of the row above or below. This is a typical small-model failure on dense,
     dot-leadered columns.
4. **Other recurring problems:**
   - `ML_sn82015080_18921130e1` (negative issue): Gemma E2B and E4B transcribed the Kansas City livestock sales table
     as a local report (Gemma E4B: 34 rows).
   - `ML_sn82014635_18941016e1` (8 zooms): Gemma E4B found the Wichita Markets and Campbell Produce headers but wrote
     no rows for them. It also left a spurious "Wheat No. 2 60@65" row.
   - `ML_sn82016419_18790829e1` (97 rows): Gemma E4B wrote 15 rows correctly (Wheat No. 3 75, Corn white 25, Oats
     18to22...) and then stopped. Even these 15 put the grade in the commodity field ("Wheat, No. 3" | ""), which the
     strict key does not match.
   - MiniCPM-V-4.7-1B never produced the schema. It put the bbox, title and prices in the wrong fields and invented an
     "OSKALOOSA MARKETS" heading on the North Platte issue. 0 of its rows parse.
   - Qwen3-VL-2B loops in 15 of 20 replies.

## If someone pursues CPU/local further

- Use a simpler output format, then convert it deterministically. For example, one line per row with
  `commodity | grade | price | unit`, and move the P/R metadata to a separate short call. Most of the 4B models'
  remaining loss is schema compliance. Constrained decoding (a grammar) would also fix this, but needs llama.cpp or
  outlines.
- Use a quantized runtime (llama.cpp or ollama, Q4_K_M or Q8) for a 2–3× faster decode. Use Gemma 4 E4B, or a larger
  model if there is a GPU.
- Keep crops at about 1 MP (Gemma budget 560).

## Reproduce

```
V=<venv with torch 2.15 CPU, transformers 5.27, torchvision 0.29.2>
IDS=ML_2010270502_18851107e1,ML_2010270509_18851009e1,ML_2018270201_18921229e1,ML_sn2003060105_18810826e1,ML_sn82014635_18941016e1,ML_sn82015485_19210929e1,ML_sn82015486_18700113e1,ML_sn82015486_18720321e1,ML_sn82015854_18750429e1,ML_sn82015854_18750812e1,ML_sn82016014_19000831e1,ML_sn82016014_19031015e1,ML_sn82016014_19111016e1,ML_sn82016419_18760616e1,ML_sn82016419_18790829e1,ML_2010270504_18960828e1,ML_2010270504_19150528e1_R,ML_2023271001_19001019e1,ML_sn82015080_18921130e1,ML_sn82016419_18740417e1_R
$V/bin/python -I scripts/markets/local_llm/run_hf_local.py google/gemma-4-E4B-it --ids $IDS --gemma-budget 560 --tag cpu_gemma-4-E4B-it_st560
$V/bin/python -I scripts/markets/local_llm/run_hf_local.py Qwen/Qwen3-VL-4B-Instruct --ids $IDS            # max_pixels 1.1M default
$V/bin/python -I scripts/markets/local_llm/run_hf_local.py Qwen/Qwen3-VL-2B-Instruct --ids <first 6> --max-pixels 450000 --tag cpu_Qwen3-VL-2B-Instruct_px450k
python3 -I scripts/markets/local_llm/score_transcribe.py --common cpu_gemma-4-E4B-it_st560 cpu_Qwen3-VL-4B-Instruct ...
```
