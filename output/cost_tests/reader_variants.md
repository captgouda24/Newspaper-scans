# market_local reader: cost-cutting variants, tested (2026-12-07)

Test bed: the 13-issue accuracy test (`scripts/models/market_local_test.py score`, reference
`output/market_local_model_test_reference/`, which readers never saw). Every reader is a headless `claude -p` on Opus 5.5,
effort medium, `--output-format stream-json`. Zooms were copied from the `compact2` test run (same pre-fetched zooms
for every variant, so no Library of Congress requests except the few extra zooms readers fetched, through
`scripts/loc_rate.py`). Harness: `scripts/experiments/reader_cost.py` (setup / run / stats); raw logs, prompts and
outputs: `work/cost_tests/<variant>/` (scratch).

- **sent** = input + cache read + cache write tokens, summed over every API call (turn) of the reader.
- **$** = Claude Code's `total_cost_usd` (list price). From a fit over all 113 calls: cache read $0.20/M, cache write $8/M (Claude
  Code writes with the 1-hour TTL, 2x), output $20/M. The cost is mostly **cache writes** (every image and every new
  turn is written once) and **output**; cache reads are cheap. So "tokens sent" overstates what matters.
- **$ at 5m cache** = the same tokens priced with 5-minute cache writes ($5/M), see "Extra" below.
- Accuracy: rows matched exactly out of 225 reference rows. **Two baseline runs gave 206 and 211**: differences of
  about 5 rows are noise.

| variant | calls | sent/issue | cache write/issue | out/issue | turns/issue | wall/call s | $/issue | $/issue at 5m cache | matched/225 | differs | missed | extra | invalid | distant (ref 23) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline (current reader, 1 issue/call) | 13 | 39,775 | 11,277 | 2,523 | 3.62 | 24 | 0.146 | 0.113 | 206 | 9 | 10 | 10 | 0 | 22 |
| baseline repeat | 13 | 41,824 | 11,638 | 2,685 | 3.77 | 35 | 0.153 | 0.118 | 211 | 6 | 8 | 30* | 0 | 21 |
| #4 batch 5 issues/call | 3 | 22,838 | 8,350 | 2,515 | 0.92 | 96 | 0.120 | 0.095 | 190/201** | 5 | 6 | 6 | 1 | 19 |
| #4 batch 5, fixed prompt (repeat) | 3 | 32,274 | 9,039 | 2,684 | 1.15 | 113 | 0.131 | 0.104 | 208 | 7 | 10 | 32* | 0 | 23 |
| #5 zooms at 75% | 13 | 36,476 | 9,548 | 2,549 | 3.77 | 32 | 0.133 | 0.104 | 207 | 9 | 9 | 9 | 0 | 21 |
| #5 zooms at 60% | 13 | 38,538 | 9,060 | 2,797 | 4.15 | 30 | 0.134 | 0.107 | 207 | 7 | 11 | 11 | 0 | 21 |
| #5 zooms at 50% | 13 | 34,256 | 8,433 | 2,629 | 3.92 | 33 | 0.125 | 0.100 | 183/199** | 10 | 6 | 6 | 1 | 17 |
| #8 compact TSV output | 13 | 41,863 | 10,482 | 1,598 | 3.85 | 24 | 0.122 | 0.091 | 213 | 7 | 5 | 5 | 0 | 21 |
| #10 minimal reader (Read, Write only) | 13 | 23,851 | 9,672 | 2,483 | 3.00 | 26 | 0.130 | 0.101 | 203 | 8 | 14 | 10 | 0 | 16 |
| COMBINED, 1 issue/call: minimal + Bash (fetch only) + TSV + 75% + 5m cache | 13 | 33,061 | 7,878 | 1,775 | 3.77 | 28 | **0.080** | 0.080 | 211 | 9 | 5 | 5 | 0 | 21 |
| COMBINED + batch 5 | 3 | 18,702 | 5,735 | 1,612 | 1.00 | 78 | **0.064** | 0.064 | 206 | 5 | 14 | 35* | 0 | 19 |

\* 24 of the extra rows are one judgement call: a "Price Current of Lumber, TAMA CITY" list (ML_sn87058333_18700825e1)
that some readers recorded as local ("wood", with a note) and the reference skips. It happened in the single-issue
baseline repeat too, so it is reader variance, not a batching effect.
\** One issue's file was invalid (a row without commodity or price), so its rows are not counted; production's
`feeder.py finish` would send it back (FIX NEEDED). On the other 12 issues the baseline matched 184/201 (batch 190/201)
and 184/199 (50%: 183/199).

## Per-turn overhead (#10)
First-turn tokens (system prompt + tools + reader prompt of about 1.5k): **6,459** with lanes.py's flags
(`--agent scan-worker`: Read, Write, Bash); **4,047** with `--system-prompt <3 lines> --tools Read,Write
--setting-sources "" --strict-mcp-config --disable-slash-commands --no-session-persistence`, run from a directory
outside the checkout (no CLAUDE.md); **5,551** with the same plus Bash (allowed only for
`fetch_page_tiles.py`). So Claude Code's own overhead falls from about 4.9k to about 2.5k tokens a turn; the Bash
tool alone costs about 1.5k a turn. (`--bare` would cut more but needs an API key, not the subscription login.)

## Verdicts
- **#4 Batching (5 issues a call): modest win.** Tokens sent -19 to -43%, cost -10 to -18%, accuracy within noise
  (208 vs 206/211) once the prompt says "one fetch per Bash call, no `;`/`&&`" (the first try chained two fetches in one
  command, was refused, and left one issue invalid). Images still have to be written to the cache once each, so the
  saving is only the repeated prompt and turns. Costs: about 100 s a call, and one failure touches 5 issues.
- **#5 Smaller images: small win at 75%.** Image tokens scale with area (images are sent near full size, about
  w x h / 750 tokens, not capped at 1568 px). 75%: cost -9%, no accuracy loss. 60%: no row loss but readers fetch more
  extra full-size zooms (4.15 turns), so no further saving. 50%: cost -14% but one invalid file, more price
  disagreements (10) and fewer distant reports. **Smallest size without loss: 60-75%; use 75%.**
- **#8 Compact output: win.** Output tokens -37% (2,523 -> 1,598), cost -17%, accuracy 213 (best of all runs, within
  noise). The converter (`tsv_to_json` in `scripts/experiments/reader_cost.py`) gave valid market_local/v1 files for
  all 13. One reader tried to fix a tab count with `sed` (refused; the file was fine).
- **#10 Minimal headless reader: win only with Bash kept.** -2.4k tokens a turn without Bash, -0.9k with it. Without
  Bash, readers can't fetch the extra zoom for a report cut off at an edge: matched 203, missed 14 (6 on one cut-off
  report), distant reports 16 of 23. With Bash restricted to the fetch command (the COMBINED rows) accuracy holds.
- **Extra, found while measuring: 5-minute prompt cache.** Claude Code writes its cache with the 1-hour TTL (2x input
  price). `FORCE_PROMPT_CACHING_5M=1` (environment variable, checked in the 2.1.337 binary and in a probe:
  `ephemeral_5m_input_tokens`) makes writes 1.25x. A reader lasts under 2 minutes, so nothing is lost: **-23% cost on
  the baseline with no change to the reader at all** (0.146 -> 0.113). The single biggest lever. Unknown: whether the
  subscription usage meter weights cache writes by TTL as the API price does.
- **COMBINED: -45% (1 issue a call) to -57% (batched) cost, accuracy kept.** One issue a call: $0.080/issue, 211
  matched (= baseline repeat), output -30%, cache writes -30%. Adding batching: $0.064/issue, 206 matched, but more
  missed rows (14) and fewer distant reports; within noise on 13 issues, so worth a second check on more issues before
  relying on it.

## Not tested / caveats
- Production lanes read up to 6 issues per process one after another, with context growing across issues; this
  test used one fresh call per issue (or per batch), as asked. The per-turn overhead and the 5m-cache findings apply
  to lanes as well; the batch numbers do not directly.
- 13 issues, one or two runs each: only large differences are real. Accuracy differences below about 5 rows are noise.
- Prefetch padding (in `scripts/markets/prefetch_zooms.py`, another session's file) decides how often readers need
  the extra zoom and so whether Bash can be dropped: 4 of 13 baseline readers fetched one.
