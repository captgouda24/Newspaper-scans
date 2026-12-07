# Gemini / Antigravity Guide

Read and follow `AGENTS.md` in this folder for queue rules and solo mode.

## Best practices for Gemini models (Antigravity)

Measured on the 13-issue `market_local` benchmark (`notes/gemini_efficiency.md`), stripping down the worker subagent and batching pre-fetched zooms cuts worker token usage by **16× total** (275,906 → 17,247 tokens/issue) and **4.7× uncached** (53,364 → 11,463 tokens/issue) while improving accuracy (83% → 90% exact row match):

1. **Use a stripped-down read-only worker subagent (`lean-reader`)**, never `self`:
   - `EnableWriteTools: false`, `EnableMCPTools: false`, `EnableSubagentTools: false`
   - Minimal 2-sentence system prompt (cuts Turn-1 system prompt from 17.2k → 6.5k tokens).
2. **Pre-fetch all zoom images in Python before invoking the worker** (`scripts/models/gemini_batch.py prefetch`).
3. **Batch 4–5 issues (~12–16 images) per `lean-reader` call** (`scripts/models/gemini_batch.py prompt`) and open all images in ONE parallel `read_file` turn.
4. **Return compact pipe-delimited lines (`I|`, `R|`, `W|`)**, then convert to `market_local/v1` JSON and validate externally in Python (`scripts/models/gemini_batch.py apply --validate`).
5. **Keep full-resolution zooms and the frontier model** (`Gemini 4 Neon (Medium)`): downscaling to 1000 px saved 0 tokens, `flash` used more output tokens, and `flash_lite` failed accuracy.

See `notes/gemini_efficiency.md` for all 12 tested optimizations and full ablation numbers.
