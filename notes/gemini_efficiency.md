# Gemini / Antigravity Efficiency Best Practices & Benchmarks (2026-12-06)

Measured on the 13-issue `market_local` accuracy test (`scripts/models/market_local_test.py`) using **Gemini 4 Neon (Medium)** in Antigravity, with exact token counts extracted from local session transcripts (`scripts/models/report_antigravity.py`).

## Headline Result (13-Issue `market_local` Test)

| Metric | Baseline (13 `self` workers) | Optimized (3 `lean-reader` batches) | Change |
|---|---:|---:|---:|
| **Exact row match** | 186 / 225 (83%) | **202 / 225 (90%)** | **+7 pp** |
| **Missed rows** | 34 (15%) | **17 (8%)** | -50% |
| **Extra rows** | 35 | **16** | -54% |
| **Invalid files** | 0 / 13 | **0 / 13** | 100% valid |
| **Worker turns (total / per issue)** | 125 / 9.62 | **9 / 0.69** | **13.9× fewer** |
| **Worker total tokens (incl. cache)** | 3,586,782 (275,906/issue) | **224,221 (17,247/issue)** | **16.0× fewer (-93.7%)** |
| **Worker uncached tokens (in + out)** | 693,733 (53,364/issue) | **149,025 (11,463/issue)** | **4.7× fewer (-78.5%)** |
| **Worker output tokens** | 106,153 (8,166/issue) | **27,416 (2,109/iss)** | **3.9× fewer (-74.2%)** |
| **Wall-clock time (all 13 issues)** | 5 min 45 s | **1 min 38 s** | **3.5× faster** |

---

## Why Baseline Was Expensive

Dissecting a single baseline `self` subagent turn-by-turn (`ML_sn84024207_18700526e1`, an **empty** issue with 0 reports) showed:
- **17,241 input tokens on Turn 1** before reading a single file — `self` inherits the full Antigravity system prompt, 20+ tool schemas, 30+ skill descriptions, marketplace listings, and browser/swarm instructions.
- **7–12 turns per issue**: 1 turn reading `market_local.md` + `params.json` + `regions.json` + `issue.json` (+5.1k tokens), 1–2 turns running `fetch_page_tiles.py` via shell, 1–2 turns opening images, 1 turn writing `issue.json`, 1 turn running `validate_local.py`, and 2 trailing turns for `send_message` + completion. Every extra turn re-sends the entire accumulated context.

---

## All 12 Optimizations Brainstormed & Tested

Controlled ablations were run on `ML_sn83035595_18701230e1` (11 local rows; baseline: 9 turns, 250,078 total tok, 48,540 uncached tok, 11/11 rows) and a 3-issue subset (`ML_sn83035595`, `ML_sn84024207_0526`, `ML_sn85038121`; baseline avg: 8.7 turns, 239,137 total tok/iss, 48,527 uncached tok/iss).

| # | Optimization | Measured Effect | Decision |
|---:|---|---|---|
| **1** | **Lean custom subagent (`lean-writer`)**: `define_subagent` with `EnableMCPTools=false`, `EnableSubagentTools=false`, `EnableWriteTools=true`, 2-sentence system prompt (mirrors `.claude/agents/scan-worker.md`). | Step-1 prompt **17,238 → 7,979 (-54%)**; total **250,078 → 87,874 (-65%)**; uncached **48,540 → 30,208 (-38%)**; 11/11 rows. | **Adopted** (superseded by #2 for pure reading) |
| **2** | **Read-only custom subagent (`lean-reader`)**: `EnableWriteTools=false` too — strips shell & file-write tool schemas; returns structured transcription directly in reply. | Step-1 prompt **7,979 → 6,640 (-61% vs baseline)**; total **34,022 (-86%)**; uncached **16,857 (-65%)**; 11/11 rows. | **Adopted (Core)** |
| **3** | **Coordinator Python pre-fetch of all region zooms** (`scripts/models/gemini_batch.py prefetch`) before spawning workers. | Eliminates 1–2 `run_command` turns per issue (~45k–70k tokens/issue) and removes shell quoting retries. | **Adopted (Core)** |
| **4** | **Inline minimal worker card (~100 words) + issue/image list** instead of having every worker `read_file` `market_local.md`, `params.json`, `regions.json`, `issue.json`. | Eliminates Turn-1 file-read round-trip (~5.1k input tokens + 1 full turn, ~25k total tokens/issue). | **Adopted (Core)** |
| **5** | **Single-turn parallel image open**: instruct worker to open all pre-fetched zoom crops in ONE parallel `read_file` turn. | Collapses multi-region image reading to 1 turn; total worker turns drop to **3** (read → reply → done). | **Adopted (Core)** |
| **6** | **External Python validation** (`validate_local.py` run by coordinator/script; re-invoke worker only on error). | Eliminates 1 full validation turn (~28k–45k tokens/issue); 0/13 invalid files in full test. | **Adopted (Core)** |
| **7** | **Zero extra message/write turns** (read-only worker returns payload directly in its single `send_message` completion). | Eliminates `write_file` + `validate` + extra status turns; combined with #8 yields **0.69 turns/issue**. | **Adopted (Core)** |
| **8** | **Multi-issue batching (K = 4–5 issues / 12–16 images per `lean-reader`)**: amortizes the 6.5k system prompt and 3-turn floor across multiple issues. | K=3: **18,498 total / 9,882 uncached per issue (12.9× total)**. K=4–5 across all 13 issues: **17,247 total / 11,463 uncached per issue (16.0× total)**, 90% exact match. | **Adopted (Core)** |
| **9** | **Compact pipe-delimited (`I\|`/`R\|`/`W\|`) output parsed to `market_local/v1` JSON in Python** (`gemini_batch.py apply`). | Output tokens **3,563 → 2,368 (-34% vs JSON)** on single issue; **8,166 → 2,109 (-74% vs baseline)** across 13 issues. | **Adopted (Core)** |
| **10** | **Downscaled 1000 px zooms vs 2000 px native zooms**. | **No token savings** (32,639 vs 31,865 total; 15,654 vs 14,936 uncached) — Gemini's vision tokenizer uses a similar token budget at 1000 px and 2000 px. | **Rejected** — keep native/2000 px zooms for legibility |
| **11** | **OCR pre-filter for digitless retail-ad hints (`no digits AND not "market"`) + explicit nearby-town / non-lumber prompt rule**. | Digitless non-"market" hints identified **10/26 (38%)** retail-ad regions with 0 false negatives on the 13-issue set; nearby-town + non-lumber rule raised exact match **83% → 90%**. | **Prompt rule adopted**; keep OCR digitless skip conservative/optional until audited on 100+ issues (always use `feeder.py`'s bulk-OCR + usual-page filter) |
| **12** | **Smaller model tiers (`flash` and `flash_lite`) vs frontier `Gemini 4 Neon (Medium)`**. | `flash` used **more** tokens than Neon Medium (37,398 vs 31,865 total; 4,178 vs 2,368 output). `flash_lite` **failed accuracy** on 9-crop batch screening (swapped image IDs). | **Rejected** — stay on frontier model (`Gemini 4 Neon (Medium)`), matching `COLLABORATE.md` |

---

## Ablation Table (Measured from Local Transcripts)

| Experiment | Turns | Step-1 Prompt / Iss | Total Tok / Iss | Uncached Tok / Iss | Accuracy |
|---|---:|---:|---:|---:|---|
| Baseline (`self`, `ML_sn83035595`) | 9 | 17,238 | 250,078 | 48,540 | 11/11 (100%) |
| Baseline (`self`, 3-issue avg) | 8.7 | 17,239 | 239,137 | 48,527 | 40/41 (98%) |
| Exp 1: `lean-writer` (1 issue) | 5 | 7,979 | 87,874 | 30,208 | 11/11 (100%) |
| Exp 2: `lean-reader` JSON (1 issue) | 3 | 6,640 | 34,022 | 16,857 | 11/11 (100%) |
| Exp 3: `lean-reader` TSV (1 issue) | 3 | 6,522 | 31,865 | 14,936 | 11/11 (100%) |
| Exp 4: `lean-reader` Batch-3 TSV (3 issues) | 1.0 | 2,367 | 18,498 | 9,882 | 41/41 |
| Exp 5: `lean-reader` `flash` TSV (1 issue) | 3 | 7,220 | 37,398 | 18,969 | 11/11 (verbose) |
| Exp 6: `lean-reader` `flash_lite` Screen (3 iss) | 1.0 | 2,325 | 15,120 | 7,693 | **FAIL** (swapped IDs) |
| Exp 7: `lean-reader` 1000px Zoom TSV (1 issue) | 3 | 6,535 | 32,639 | 15,654 | 11/11 (no saving) |
| **Full 13-issue Optimized (3 batches, K=4–5)** | **0.69** | **~1,500** | **17,247** | **11,463** | **202/225 (90%), 0 invalid** |

---

## Recommended Workflow for Gemini / Antigravity

1. **Define one stripped-down read-only subagent (`lean-reader`)** per session:
   - `EnableWriteTools: false`, `EnableMCPTools: false`, `EnableSubagentTools: false`
   - System prompt: *"You transcribe historical newspaper market reports verbatim from image crops. Read only the image paths given, in one parallel turn. Never infer unclear characters (use ?). Reply ONLY with the requested output format and nothing else."*
2. **Pre-fetch zooms in Python** for a batch of 4–5 issues (~12–16 images):
   ```bash
   python3 scripts/models/gemini_batch.py prefetch <W1> <W2> <W3> <W4>
   python3 scripts/models/gemini_batch.py prompt   <W1> <W2> <W3> <W4>
   ```
3. **Invoke `lean-reader` (`Model: "inherit"`)** with the emitted batch prompt.
4. **Parse and validate in Python** (0 LLM tokens):
   ```bash
   python3 scripts/models/gemini_batch.py apply --run-dir <RUN_DIR> --tsv-file <REPLY.txt> --validate
   ```
   Only re-invoke a worker for an issue if `validate_local.py` fails or a report is visibly cut off and needs a continuation zoom.
5. **Submit via `feeder.py finish`** (which records Antigravity tokens automatically) and stay aligned with `AGENTS.md` / `work/types/market_local.md` whenever `main` updates.
