# Lean worker test: `general-purpose` vs `scan-worker` subagents

Date: 2026-12-06. Branch `claude/lean-worker`. Model Opus 5.5 for every subagent.

Question: a subagent re-reads its system prompt and tool definitions on every turn. A `general-purpose` subagent carries
every MCP tool definition. `.claude/agents/scan-worker.md` allows only Read, Write and Bash. Does it cut the real cost of a
Dun page-side task without hurting accuracy?

Prices used (API list, $/M tokens): input 4, cache write 5, cache read 0.20, output 20.
Usage is summed over every API call in each subagent transcript, de-duplicated by message id
(`scripts/efficiency/agent_usage.py` from `origin/claude/efficiency`).

## 1. Probe: setup cost of an empty subagent

Prompt "Reply with exactly: OK. Do not use any tools." First assistant message of each transcript:

| subagent type | cache_creation_input_tokens | cache_read | output | $ |
|---|---:|---:|---:|---:|
| general-purpose | 66,588 | 0 | 167 | 0.34 |
| scan-worker | 6,345 | 0 | 52 | 0.03 |

## 2. Dun page side (Jan 1910 Reference Book, LoC `jan1910v167p1`, image 300, side L, 15 full-resolution crops)

The method is exactly as live on `origin/claude/dun` (`work/types/dun_refbook_pages.md`, `scripts/dun/crops.py`,
`build_rows.py`, `dun_prompt.md`, unchanged): one page-side worker, model opus, effort low, the live worker brief word for
word (only the paths filled in). All four runs were launched in one turn. Scored with `score_gold.py` from `main`
(gold = columns 1–2, 280 lines; town ≥ 0.97 required).

"Setup tokens" = the context of the worker's first API call (cache write + cache read), i.e. system prompt + tools + brief.

| run | worker type | setup tokens | turns | cache write | cache read | output | $ | recall | names | capital | credit | town |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gp1 | general-purpose | 62,121 | 8 | 123,842 | 610,025 | 23,412 | **1.21** | 1.000 | 0.989 | 1.000 | 1.000 | 0.978 |
| gp2 | general-purpose | 62,121 | 8 | 124,397 | 611,920 | 23,957 | **1.22** | 1.000 | 1.000 | 1.000 | 1.000 | 0.978 |
| sw1 | scan-worker | 6,667 | 8 | 62,969 | 220,814 | 23,540 | **0.83** | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| sw2 | scan-worker | 6,667 | 8 | 63,457 | 179,573 | 24,126 | **0.84** | 1.000 | 0.996 | 1.000 | 1.000 | 1.000 |

All four pass the gold bar. All have 695 rows after build. `build_rows.py` reported 0 hard errors for gp1, gp2 and sw2.
sw1 had 1: crop `c1_s3` starts with `T|?` (the town check asks for DAVENPORT); its rows still carry the right town in
`rows.csv`, but the live procedure would send one fix-up worker.

**Columns 3–5 (no gold), agreement between runs** (415 firm rows each; multiset match on column + normalised name, then + ratings, then + town):

| pair | name | name+ratings | name+ratings+town |
|---|---:|---:|---:|
| gp1–gp2 | 1.000 | 1.000 | 1.000 |
| sw1–sw2 | 0.998 | 0.998 | 0.998 |
| gp–sw (any pair) | 0.998–1.000 | 0.998–1.000 | 0.865 |

The gp–sw town gap is all in segment 1 of columns 2–5: the lines at the top of each column, which continue the town
from the previous column, *above* the full-width DAVENPORT heading. Both general-purpose runs put these 62 rows
(6 + 8 + 20 + 28) under DAVENPORT. Both scan-worker runs gave them the continuing town (CUMMING, CYLINDER, DALLAS CENTER,
DANBURY). The gold confirms the scan-worker reading for column 2: the general-purpose runs' town score of 0.978 is
exactly those 6 rows. So on columns 3–5 the scan-worker towns are almost certainly the right ones too.
Names and ratings agree to within one row in every pair.

sw2 wrote 58 `X|` notes against 5–6 for the others. Almost all of them flag a margin symbol not in the list (a slanted
pencil mark for cigar dealers). This is extra caution, not an error.

### Verdict (Dun)

`scan-worker` cut the real cost of a page-side task from $1.21–1.22 to $0.83–0.84 (**−31%**, about $0.38 saved per page
side, so ≈ $1.50 per 4-page task) with the same number of turns and the same output. The saving comes from carrying ~55k
fewer setup tokens on each of 8 turns: cache reads drop from 0.61M to 0.18–0.22M and cache writes from 124k to 63k.
Accuracy did not suffer. Both worker types got 100% recall, capital and credit on the gold. The scan-worker runs got towns
100% right on the gold, where both general-purpose runs mis-assigned the 6 top-of-column rows. The town difference
repeats on columns 3–5. With n = 2 per arm the accuracy edge may be chance, but there is no sign of harm. Recommendation:
dispatch Dun page-side workers with `subagent_type: scan-worker`.

Raw outputs: `dun/<run>/` holds the 15 `.txt` files, `rows.csv`, `check_report.txt` and `score.json` for each run.
