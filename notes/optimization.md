# How the cost of reading local market prices was cut, and how to do the same with another model

This document records every optimization made to the `market_local` pipeline, with the measurement behind it. It is written so that someone running OpenAI (Codex) or Google (Gemini) models can build the same pipeline, or adapt the scripts, without Claude-only features. Last updated 2026-12-07.

Numbers are API-equivalent costs or plan-meter readings as measured on the dates given. "Read issue" means an issue a model actually looked at. Issues with nothing flagged are finished by scripts at no model cost.

---

## 0. The task in one paragraph

One task is one issue of one newspaper (Chronicling America, 1870–1922). Find the local market report, if any ("Local Markets", "<Town> Markets", "Corrected weekly by J. Smith"), and transcribe each printed price as one row: commodity, grade, price text, unit, buying or selling. Markets in distant big cities (Chicago, Kansas City, Omaha...) are noted (heading, place, box) but not transcribed. Never infer; an unclear character is `?`. Output: `out/issue.json`, schema `market_local/v1` (see `work/types/market_local.md`).

## 1. Where the cost comes from (measure before optimizing)

The model's cost per issue is **not** the image. In a headless Claude reader's log (2026-12-07), one read issue took:

| Per issue | Value |
|---|---|
| Images opened | 1 |
| Assistant turns | 16.5 |
| Shell commands | 4 |
| Tokens re-read from cache | 164,000 |
| Fresh output | 2,200 tokens |

Every turn re-sends the whole conversation so far. **Cost scales with turns × context size**, so the levers, in order, are:
1. don't call a model at all where a script can decide;
2. give the model as little to look at as possible;
3. keep each call's context small;
4. cut the number of turns.

All of these apply to any model.

## 2. Don't call a model where a script can decide

### 2a. OCR pre-location (saves about 62% against reading pages)
- **Script:** `scripts/markets/prelocate.py`, with `locate.py` and `screen.py`.
- **What it does:** every Chronicling America page has free OCR (ALTO XML, with word coordinates). The script finds blocks that look like a market report: short lines ending in figures, market words, commodity names. It writes their boxes to `regions.json`, so the model opens zooms of those boxes only, never whole pages.
- **Test** (`output/market_local_test/`, 29 random issues): reading every page cost $0.267 per issue; regions only cost $0.101. Both found the same local rows: 166 of 167, with no conflicting readings.
- **For another model:** reuse the scripts as they are. They are plain Python, with no model involved.

### 2b. Empty issues finished by script
- An issue with no flagged region and OCR on every page is finished with an empty result, without a model (`feeder.py`, `done-many`, one git commit for many issues).
- **Share:** about 30% of issues so far. They cost no model usage at all.

### 2c. The paper screen: skip papers that never print local markets
- **Script:** `scripts/queue.py` (`era_status`, `screen_blocked`, `_gated`); the sample is built by `scripts/markets/build_local_index.py`.
- **How it works:** each paper's run is cut into decades (`<lccn>:<decade>`). A sample is read first: 4 issues for a weekly, up to 7 for a daily, covering every season, several years and several weekdays.
  - **Decade opens:** if any sample issue has a local market report, the rest of that decade is offered.
  - **Decade closes:** if the whole sample has none, the rest is skipped. One skipped issue in 50 is still read, to measure what the screen misses.
- **Saving:** large for papers that never print local markets. Early data shows 15 of 20 fully sampled decades do print them, so expect the screen to skip perhaps 25% of issues, not most.

### 2d. Papers in big market cities left out
- **File:** `data/market_cities.csv`. Cities whose exchange or stockyard prices already exist as published series: Chicago, New York, St. Louis, Kansas City, Omaha, Minneapolis and about 40 more.
- Their papers aren't in the queue: 301 papers and 307,590 issues, 13% of the total.

### 2e. Usual pages
- **Code:** `feeder.py`, `page_filter`. Once a paper has had 3 or more issues with a local report, regions on pages where it never printed one are dropped. 1 issue in 10 keeps every page (audit).
- **Measured:** cuts 12–16% of regions and misses 4% of local reports. The owner accepts the misses, on the reasoning that where a report sits on the page is unrelated to its prices.
- **Why the saving is modest:** pre-location already puts about 85% of regions on the market page.

### 2f. Haiku page screen (on since 2026-12-08)
- **Script:** `scripts/markets/haiku_screen.py`, called from `feeder.py` (`screen_filter`, after the OCR filters).
- **What it does:** per page, one 2300-px IIIF image cut into an overview and four quarters, then one headless Haiku
  call with those five images: no tools, one turn, prompt caching off. It returns none, local, distant or both, plus
  the quarter the local report is in.
  - Pages Haiku calls none or distant lose their OCR regions. An issue left with none is finished by script.
  - A page Haiku calls local, where the OCR found nothing, gets a locator zoom of that quarter and the page overview.
    The reader then fetches the zoom it needs.
  - Once a paper's usual pages are known, only those are screened.
  - 1 issue in 10 screens every page and drops nothing (audit).
  - `MARKET_HAIKU_SCREEN=0` turns it off. It is skipped where the `claude` CLI isn't installed, so Codex-only
    machines run as before.
- **Test:** `notes/screen_test.md`. On 224 pages Haiku found 15 of 16 local-report pages with 0 false alarms. The OCR
  screen found 15 with 28 false alarms on the same pages. Haiku also found all 4 local reports the OCR missed
  elsewhere.
- **Cost:** about $0.0018 a page, measured as 16k input tokens per call. That is about $0.012 for an average issue
  of 6.7 pages, and about $0.003 once only usual pages are screened.

## 3. Show the model as little as possible

- **Zooms of flagged regions only:** `fetch_page_tiles.py --zoom <page_id> x0 y0 x1 y1`. No page overviews, except for pages without OCR.
- **Images are fetched by script, not by the model.** In the newest version the feeder fetches the zooms in advance, so the model's first turn already has the image paths.
- **Readers don't read outputs back,** and the coordinator never opens images. Validation is a script (`validate_local.py`) that prints one line.

## 4. Keep each call's context small

- **Lean worker definition:** the Claude `scan-worker` (`.claude/agents/scan-worker.md`) carries only Read, Write and Bash. A general-purpose worker carries about 60,000 tokens of tool definitions that are re-sent every turn; a scan-worker carries about 7,000. Tested on Dun pages: 31% cheaper at the same accuracy.
  - **For Codex or Gemini:** run the reader with the fewest tools and the shortest system prompt your tool allows. Don't load project memory files the reader doesn't need.
- **Fresh context per issue (or every few issues).** One long conversation that reads issue after issue re-sends every earlier image and result on each turn. Start a fresh worker per issue. Headless lanes (`scripts/lanes.py`) restart every 6 issues, which spreads the start-up cost and caps context growth.
- **Rules inline, not a file to read.** Reading `market_local.md` costs a turn and then sits in the context. The compact prompt puts only the essential rules into the prompt itself.

## 5. Cut turns per issue

The target is about 3 turns per issue:
1. open all zoom images, several at once, in one turn;
2. write `issue.json` with one write;
3. one command that validates, submits and hands out the next issue (`feeder.py finish <id> --next`).

Avoid commands the sandbox refuses (`cd`, `&&`, pipes, heredocs, `python -c`). Each refusal costs a turn. The headless permission list (`.claude/headless-settings.json`) allows only plain `python3 scripts/...` commands.

### 5a. In production since 2026-12-07: the "combined" reader (Claude lanes)

Tested on the 13-issue set first (`output/cost_tests/reader_variants.md`), then put into `scripts/lanes.py`,
`scripts/markets/prefetch_zooms.py`, `feeder.py` and `compact_tsv.py`:
- **5-minute prompt cache** (`FORCE_PROMPT_CACHING_5M=1` for every lane; also `overnight.py`): Claude Code otherwise
  writes its cache with the 1-hour lifetime at 2x the input price; the 5-minute one costs 1.25x. -23% on its own.
- **Minimal headless reader:** `--system-prompt` (3 lines, replacing Claude Code's), `--tools Read,Write,Bash`,
  `--setting-sources ""`, `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`; permissions
  still from `--settings .claude/headless-settings.json --permission-mode dontAsk` (checked: `python3 scripts/...` and Writes
  under `work/` are allowed, no CLAUDE.md is loaded). First turn about 4k tokens instead of 6.5k.
- **Pre-fetched zooms at 75% linear size** (image tokens scale with area); zooms a reader fetches itself stay full size.
- **Compact output:** Claude lanes write tab-separated `<work dir>/issue.tsv`; `feeder.py finish --tsv` converts it to
  market_local/v1 `out/issue.json` and validates it (FIX NEEDED points at the TSV line). Codex lanes and solo mode
  (other models) still write issue.json; `finish` takes issue.json whenever there is no newer issue.tsv.
- **No polling:** a lane that gets WAIT stops instead of asking again (each poll re-sent the lane's whole context,
  39% of lane calls in one measurement); lanes.py starts only as many lanes as the feed keeps busy, and refuses to
  start twice for one `--who`.

| Measured (Opus 5.5, medium) | $/issue | turns/issue | accuracy (13-issue set) |
|---|---|---|---|
| Before (lanes' reader, test harness, 2 runs) | 0.146-0.153 | 3.6-3.8 | 206 / 211 of 225 rows |
| Combined, test harness (`reader_cost.py`, zooms reused) | 0.080 | 3.77 | 211 |
| Combined, production code (`market_local_test.py prepare --compact --tsv`, fresh 75% zooms, lanes' flags) | 0.072 | 3.6 | 212 of 225, 0 invalid, distant 21/23 |
| Combined, live 2-lane run on the real queue (7 issues with pre-fetched zooms; includes the `next`/`finish` turns) | 0.086 | 3.4 | (no reference) 0 refused commands, 0 FIX NEEDED |

## 6. Model and effort choice

| Model | Measured | Use |
|---|---|---|
| Claude Opus 5.5, medium effort | Ame (Claude Pro): 0.14% of a Pro week per read issue, about 700 read issues a week | Reference |
| GPT-6.1 Sol, medium (Codex) | 0.4–0.5% of the collaborator's week per read issue (plan tier unknown), about 220 a week | Allowed. The queue refuses GPT-6.2 Astra and ultra: far more usage, no accuracy need. |
| Gemini 4 Neon, medium (Antigravity) | 7% of a Pro week for 13 test issues, about 0.54% per issue, about 185 a week | Allowed on trial |

**Accuracy on the 13-issue reference test** (`scripts/models/market_local_test.py`; two Claude readings agreed on 166 of 167 rows):
- **Gemini 4 Neon:**
  - **Matched exactly:** 186 of 225 rows (82.7%).
  - **Price differences:** 2.6% of rows found by both models.
  - **Why the match rate looks low:**
    - 20 of the misses are one case where Gemini called St. Joseph's market distant. Our rules don't settle that case.
    - 8 are item and grade split differently, with identical prices.
- **Higher effort or bigger models:** cost more and did not read more accurately in our tests (`notes/efficiency.md`, section 3, for ads).

## 7. Throughput: parallel readers and the Library of Congress limits

- **Parallelism doesn't cost more per issue;** it only spends usage faster. Each worker pays its start-up cost either way.
- **Claude in one session:** up to 24 subagents at once (tested). The feeder sets how many run from the usage meter and the clock (`feeder.py`, `pace`).
- **Many processes:** `scripts/lanes.py --engine claude|codex --lanes N` runs N headless agent processes fed by one feeder. Use it for Codex, which has no subagents, or to go past 24.
- **The Library of Congress publishes limits per address,** and exceeding one blocks the address for an hour:
  - JSON API: 20 requests a minute;
  - image service: 150 a minute;
  - storage service (OCR files): 150 a minute.

  `scripts/loc_rate.py` keeps every process on a machine under 75–80% of each, through a shared lock file in `work/`.
- **Bulk OCR removes the per-issue lookups.**
  - **The limit:** pre-locating one issue the old way needs one JSON lookup, which caps a machine at about 15 issues a minute.
  - **The bulk files:** LoC publishes each batch's OCR as one file (`https://chroniclingamerica.loc.gov/data/ocr/<batch>.tar.bz2`; 3,065 batches, 2.5 TB). `scripts/markets/bulk_prelocate.py` downloads a batch in one request, pre-locates every issue offline, and builds each page's image address from the ALTO `<fileName>`. It uploads the result to Hugging Face (`captgouda24/newspaper-ads-data`, `market_local/bulk_regions/<batch>.jsonl.gz`). The feeder then uses it with no LoC request; only the zooms touch LoC.
  - **Progress:** the five first states are 207 batches, 164 GB.
- **Many processes on one queue:** `scripts/queue.py` holds a lock per worktree, so concurrent git commands don't fail. The feeder's state file is locked too.

## 8. Measuring usage

- **Claude:** `queue.py` reads the plan meters (5-hour, weekly) from `claude -p --output-format stream-json` and stores them with each task. Lanes' logs give dollars and tokens per run (`scripts/estimate.py`).
- **Codex:** the meters and the token total come from Codex's own session log (`~/.codex/sessions/**/rollout-*.jsonl`, `token_count` events: `queue.py codex_probe`).
- **Gemini (Antigravity):**
  - **Tokens** come from `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` (`queue.py antigravity_probe`).
  - **No plan meter** is written there; type your percentage into `--notes`.
  - **Test reports:** `scripts/models/report_antigravity.py`.
- Put the model and setting in `--who`, e.g. `"Jane Doe (GPT-6.1 Sol, medium)"`. The queue uses it for the model rules and for usage accounting.

## 9. Quality control for other models

- **Blind Claude re-reads:** claims from a non-Claude model on `market_local` are allowed at once. Claude re-reads every one of the model's first 40 read issues, then 1 in 8 (1 in 4 until 2026-12-09), blind. The re-reads are `<id>_R` tasks offered only to Claude, ahead of new issues.
- **Comparison:** `scripts/models/compare_checks.py` compares the two readings per model: exact matches, price differences, misses, extras, and disagreements on whether a local report exists. The owner clears a model in `models_tested.md` on `queue-state`.

## 10. What is still open

- **False positives** (about a third of read issues have no local market; the flagged block was a store ad or a crop table). A stricter OCR text filter could skip many without a model.
- **Sampling within a paper.** If location is unrelated to price, reading one issue a month, or 1 in 4, per paper would cut model cost by 75% or more and still give every town a series. This is the owner's decision.
- **Rules to settle for every model:**
  - Is a big-city market printed in a nearby small-town paper (for example St. Joseph in White Cloud, Kansas) local or distant?
  - Do lumber and building-material price lists count?
