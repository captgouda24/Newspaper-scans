# Cost test #7: cheap-model triage of market_local zooms (2026-12-07)

**Idea:** before the Opus reader, a cheap model looks at each issue's pre-fetched zoom images and says whether they
hold a LOCAL market price report. Opus then reads only flagged issues (or only flagged zooms). Transcription stays
on Opus.

**Verdict: a small net saving, about 6% of Opus reading cost, and only in one setup: Haiku with a 3-class prompt,
skipping an issue only when every zoom is NONE (no market prices at all).** The YES/NO "local?" version the task
proposed loses a real local report with either Haiku or Sonnet, so it fails the recall bar. Sonnet never pays:
its triage costs about as much as the extra issues it lets Opus skip. Skipping single zooms inside an issue that
is read anyway is not safe either: Haiku labels individual images unreliably. Whether 6% is worth one more
`claude -p` step per issue, plus the recall risk, is the owner's call. It is a small lever, not a big one.

## Setup

- 63 issues from the finished Opus readings (`~/.newspaper-queue/results/market_local/<id>/issue.json`, used as
  labels): the 13 reference-test issues, plus a seeded random 32 with local reports and 18 without (some with
  distant reports only, some with nothing). In total 41 issues have local reports and 22 do not. Every issue has
  at least one region; issues with 0 regions are already skipped by the feeder. The 63 issues hold 126 zooms,
  fetched with `scripts/markets/prefetch_zooms.py` (the same padded boxes the feeder uses) through `scripts/loc_rate.py`.
  The 13 reference issues reused already-fetched zooms.
- One headless call per issue sends all its zooms in one user message: `claude -p --model haiku|sonnet
  --input-format stream-json --tools "" --system-prompt <1 line> --effort low --no-session-persistence
  --strict-mcp-config`. The paper's name, town and state go in the prompt. The calls were served by
  claude-haiku-5-5 and claude-sonnet-5-5.
- A zoom is labelled local if a local report's bbox lies at least 25% inside it. 7 local reports (in 5 issues) lay
  outside every zoom: Opus found them by following a column past the zoom edge. Such a report counts as kept if
  any zoom on the same page is kept.
- Opus baseline: 3 compact reads with the feeder's reader prompt (`prefetch_zooms.reader_prompt`), run as
  `claude -p --model opus`. They averaged **$0.212 and 71k tokens per issue**: about 14k cache-write, 52k
  cache-read and 3-6k output tokens. That matches the ~65-73k "tokens" in the done records. One zoom is about
  2,000 image tokens, so it adds about $0.017 to an Opus read.
- Prices are current list prices per million tokens (input / output):
  - Opus 5.5: $4 / $20
  - Sonnet 5.5: $2 / $10
  - Haiku 5.5: $0.10 / $0.50

  So Opus costs 2x Sonnet and 40x Haiku per token, not the 5x and 15x in the brief. All costs below are the
  `total_cost_usd` that `claude -p` reported, which includes its 1-hour cache writes.
- Rates are population-weighted: in all 340 finished issues, 75% of issues that have regions have a local report.
  The sample has 65%.

## Results (63 issues, 126 zooms)

| triage | triage $/issue (tokens) | local issues read | non-local issues skipped | zooms skipped | local reports kept (rows) | issue skip, pop.-weighted | net saving per issue, issue gate | net saving per issue, zoom gate |
|---|---|---|---|---|---|---|---|---|
| Haiku YES/NO | $0.0014 (6.8k) | 40/41 | 7/22 | 37% | 50/53 (95.9%) | 9.9% | +$0.020 | +$0.028 |
| Sonnet YES/NO | $0.0269 (6.8k) | 40/41 | 16/22 | 52% | 50/53 (95.9%) | 20.2% | +$0.016 | +$0.028 |
| **Haiku 3-class, skip NONE only** | $0.0014 (6.8k) | **41/41** | 6/22 | 29% | issue gate **53/53 (100%)**; zoom gate 51/53 (99.1%) | 6.9% | **+$0.013 (6.3%)** | +$0.022, but loses reports |
| Haiku 3-class, skip DISTANT+NONE | $0.0014 | 39/41 | 10/22 | 50% | 42/53 (80.4%) | 15.2% | (fails recall) | (fails recall) |

How to read the table:
- "Net saving" = Opus cost avoided minus triage cost, per issue that has regions. An Opus read costs $0.212.
- "Issue gate": Opus reads every zoom of an issue in which any zoom is flagged.
- "Zoom gate": Opus reads only the flagged zooms.

What failed:
- **The YES/NO miss (both models):** ML_sn92056106_18781225e1_R lost 3 local reports, 62 rows. The flagged zoom
  shows the telegraphic Chicago, St. Louis and New York column. The Ottumwa local markets continue below the zoom
  edge, and Opus found them by following the column. "Distant only" is therefore no reason to skip an issue: the
  local report is often printed next to the distant one.
- **Zoom-level gating:** Haiku is unreliable on single images. In ML_sn88077272_18750826e1 it called the Eaton
  Markets zoom NONE and a telegraphic-markets zoom LOCAL. In ML_sn83035595_18700826e1 it called a one-line local
  item NONE. The issue gate saves these issues because another zoom in each was flagged.
- Sonnet labels single zooms better: 44/44 local zooms flagged, against Haiku's 43/44. It skips twice as many
  issues, but at $0.027 per issue its triage eats most of the saving.

## Caveats

- n is small. 41/41 local issues kept gives a 95% lower bound of about 91% recall. The skip rate rests on 6
  skipped issues.
- The saving scales with Opus cost per issue. If production subagent reads are cheaper than `claude -p` reads
  (for example through a shared cached system prompt), the saving shrinks, but Haiku's $0.0014 still leaves it
  positive.
- Measured over all queued issues, including those with 0 regions (31%, already free), the saving is about 4%.
- Not counted: about 6 s of added latency per issue, one more process per issue on an account shared by 24
  lanes, and the cost of building this into the feeder.

## Files

- Scripts:
  - `scripts/experiments/triage_cheap_model.py`: select, fetch, run (`--model`, `--v3`), score
  - `scripts/experiments/triage_economics.py`: policies, recall and money
  - `scripts/experiments/triage_opus_baseline.py`: the Opus per-issue cost runs
- Scratch: `work/cost_tests/triage/`:
  - `issues/<id>/`: params, regions, labels, zooms, and `triage_haiku.json`, `triage_sonnet.json`,
    `triage_haiku_3c.json`
  - `opus/`: the Opus baseline runs
  - `economics.txt` and `economics.json`
