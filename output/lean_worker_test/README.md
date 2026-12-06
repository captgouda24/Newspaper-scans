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

## 3. Newspaper ads (`ads_page` v2.1), added at the parent session's request

Two pages already finished by collaborators (records on `queue-state`, `results/ads_page/<task>/<page_id>/`):
- **1872:** Wilmington Daily Commercial `sn84020594_18720110_e1_s02` (task `AP_sn84020594_18720110e1_p01`, 51 collaborator ads).
- **1910:** Evening Journal `sn85042354_19100101_e1_s07` (task `AP_sn85042354_19100101e1_p07`, 54 ads).

The current method on `main` (`work/types/ads_page.md`): one worker per page doing steps A–E, Opus at **medium** effort as the
file says, tiles pre-fetched with `fetch_page_tiles.py`, `validate_page.py` run by the worker. The same brief went to each
worker except for the folder names, and all 4 runs were launched in one turn. All four validated with 0 errors.
Matching (`ads/compare.py`): an ad matches if its box centre falls in the other's box (either way), one-to-one. Prices are
compared as the multiset of non-null `price_cents` within each matched pair.

| page | worker type | setup tokens | turns | zooms | cache write | cache read | output | $ | ads matched / missing / extra | prices matched / missing / extra (in matched ads) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| 1872 s02 | general-purpose | 63,577 | 18 | 9 | 151,602 | 1,821,450 | 35,269 | **1.83** | 51 / 0 / 2 | 52 / 7 / 1 (of 59) |
| 1872 s02 | scan-worker | 6,842 | 26 | 20 | 121,385 | 1,679,488 | 46,317 | **1.87** | 51 / 0 / 0 | 59 / 0 / 2 (of 59) |
| 1910 s07 | general-purpose | 63,577 | 18 | 7 | 199,910 | 2,241,977 | 54,510 | **2.54** | 53 / 1 / 0 | 10 / 0 / 0 (of 10) |
| 1910 s07 | scan-worker | 6,842 | 22 | 7 | 118,564 | 1,534,218 | 35,336 | **1.61** | 52 / 2 / 2 | 9 / 1 / 1 (of 10) |

Between the two worker types on the same page: 1872, 51 of 53/51 ads match, prices 53 matched + 8 extra in scan-worker
(the prices general-purpose missed); 1910, 50 of 53/54 ads match.

### Verdict (ads)

With n = 1 per page and arm, behaviour varies more than the setup saving. The ~56.7k smaller setup is worth about $0.28 on
the first call plus about $0.011 per later call: $0.47 at 18 turns, $0.57 at 26. On the 1910 page, scan-worker cost $1.61
against $2.54 (−37%). On the 1872 page it cost about the same ($1.87 vs $1.83), because that worker chose to take 26 turns
and 20 zooms against 18 and 9. Its records were also the most faithful: all 59 collaborator prices in matched ads,
against 52. At equal turns it would have cost about $0.57 less than a general-purpose worker. Accuracy shows no
systematic difference: scan-worker was better on 1872 prices and one ad worse on 1910. Recommendation: use `scan-worker`
for ads workers too. The saving per call is certain; the total per page depends mostly on how many turns and zooms the
worker takes.

Raw outputs: `ads/<page_id>_<gp|sw>/` holds the `aNNN.json` records, `page.json` and `compare_vs_collaborator.json`.

## Overall verdict

The `scan-worker` type removes ~56–60k tokens of setup from every worker turn: 66.6k → 6.3k on the probe, 62–64k → 6.7–6.8k
in real tasks. On the Dun page side, where turn counts are fixed by the method (8), it cut real cost by 31%
($1.21 → $0.83) with equal or better accuracy (towns 100% vs 97.8% on the gold). On ads pages the saving holds per call,
but turn and zoom counts vary from run to run and swamp it in a single comparison.
