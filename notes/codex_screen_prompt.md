# Prompt for Codex: make the low-resolution page screen work with Codex

Paste everything below the line into Codex, started in the repository folder with network access (see AGENTS.md,
"Network and sandbox").

---

You are working in the Newspaper-scans repository. The project transcribes local market prices (grain, live stock,
butter, eggs...) from Chronicling America newspapers. Read AGENTS.md and CLAUDE.md first and follow their standing
rules:
- never push to `main`;
- never delete or move the Census of Manufactures data;
- commit and push right after each step;
- record any dataset in data/MANIFEST.md.

## Branch

Start from branch `claude/commodity-lookup` (it has everything below), create `codex/screen-codex` from it, and push
only to that branch. Do not open a pull request unless I ask.

## Background: what exists and why

Read these first, in order:
1. `notes/screen_test.md`: the test and its results.
   - A model looking at five low-resolution views of each newspaper page found 15/16 local market-report pages with
     0 false alarms on 224 pages, and all 4 reports the OCR missed.
   - The current OCR screen found 21/26 with 33 false alarms.
   - Read the "Implemented" and "Expected usage" sections too.
2. `scripts/markets/haiku_screen.py`: the screen as built for Claude. Per page it does three things:
   1. `page_views()`: ONE IIIF request for the page at 2300 px wide. The image is cut locally into `overview.jpg` (long
      side 1600, light grid) and four overlapping quarters, `q_r1c1.jpg`, `q_r1c2.jpg`, `q_r2c1.jpg` and `q_r2c2.jpg`
      (6% overlap), in `WORKDIR/pages/<page_id>/screen/`.
   2. `classify()`: ONE headless model call with those five images attached, the fixed prompt (`SYSTEM`, `QUESTION`),
      no tools and one turn. It parses one JSON line:
      `{"market_report": "none|local|distant|both", "local_quarters": [...], "confidence": ...}`, plus `cost_usd`
      and `tokens`. It returns None on any failure.
   3. `screen_issue()` runs the pages in threads and writes `WORKDIR/haiku_screen.json`. `merge()` combines the
      verdicts with the OCR regions.
3. `scripts/markets/feeder.py`, function `screen_filter()` and where `fill()` calls it (inside `pre()`, after
   `distant_filter`).
   - Every engine claims issues through `fill()`: Claude subagents, `scripts/lanes.py --engine codex` and solo mode.
   - So once `classify()` can run on Codex, Codex sessions get the screen with no other change.
   - Today `haiku_screen.available()` returns False when the `claude` command is missing, so Codex-only machines skip
     the screen and run as before.
4. `scripts/markets/prefetch_zooms.py`, the `issue_block()` and STEPS text, for how a screen-only page reaches the
   reader (a LOCATOR quarter plus the overview). You should not need to change this file.
5. `scripts/lanes.py`, `lane_cmd()` and `lane_env()`, for how this repo already runs `codex exec` headless. Also
   `scripts/queue.py`, `codex_probe()`, for where Codex token counts and plan meters are logged
   (`~/.codex/sessions/**/rollout-*.jsonl`, `token_count` events).

## The task

Give `haiku_screen.classify()` a second backend that uses the Codex CLI. The page views, the prompt text, the output
format, `screen_issue()`, `merge()` and the feeder stay exactly as they are. Then prove the Codex backend is as good
as the Claude one on the saved test set before it is used in production.

### 1. Backend selection

- Add an environment variable `MARKET_SCREEN_ENGINE` with values `claude`, `codex` and `auto` (default `auto`).
  - `auto` uses `claude` when the `claude` CLI is on PATH and this process is a Claude session or a Claude lane.
  - Otherwise `auto` uses `codex` when the `codex` CLI is on PATH.
  - Otherwise there is no screen: `available()` returns False and the feeder behaves as before.
  - Look at `queue.py`'s `agent()` / `non_claude()` for how the repo tells engines apart. A Codex user's screen must
    run on Codex (their own plan), not on a Claude install they happen to have.
- `MARKET_HAIKU_SCREEN=0` must still turn the screen off whatever the engine.
- The model for the Codex backend comes from `MARKET_SCREEN_CODEX_MODEL`, with a default you choose in step 3. Keep
  `MARKET_SCREEN_MODEL` meaning the Claude model.
- Record the engine and model used in `haiku_screen.json` (`"engine"`, `"model"`) and in the `haiku_screen` summary
  that `merge()` writes into `regions.json`.

### 2. The Codex call (`_classify_codex(paths, page)`)

- Run `codex exec` non-interactively with the five JPEGs attached as images. Check `codex exec --help` for the
  current flag; it has been `-i/--image FILE`, repeatable or comma-separated. Send the same text as the Claude backend
  (`SYSTEM` followed by `QUESTION.format(...)`), with labels so the model knows which image is which: the whole page,
  then the top-left, top-right, bottom-left and bottom-right quarters in that order. If the CLI cannot interleave
  text and images, put the labels in the prompt in image order.
- The call must use no tools and no shell, and must not read or write files:
  - use a read-only sandbox;
  - `--skip-git-repo-check`;
  - no MCP servers, if there is a way to turn them off;
  - add to the prompt: "Do not run any command or use any tool. Answer from the images only."
  - If the model still tries to run commands, find the config option that disables tools for `codex exec`, and say
    in your report what you used.
- Use the lowest reasoning effort the model allows (`-c model_reasoning_effort="low"` or `"minimal"`). This is a
  yes/no look at a page; high effort only costs usage.
- Use `--json` and parse the event stream:
  - the final assistant message is the answer: take the first `{...}` in it and validate it exactly as the Claude
    backend does;
  - the `token_count` (or equivalent usage) events give the tokens used.
- Put the input, cached and output token counts in `tokens`, and the plan meter percentages if the events carry them.
- Codex prints no dollar cost: set `cost_usd` to None for Codex, and make `screen_issue()` and `merge()` cope with
  None. They sum `cost_usd` today, so change those sums to skip None.
- Set a timeout of 240 s. Return None on a timeout, a non-zero exit, an unparseable answer or an invalid
  `market_report`. A None page keeps its OCR regions (this already works).
- Respect the same semaphore `CALLS` (`MARKET_SCREEN_CALLS`, default 6), so a machine running 40 Codex lanes does not
  also start dozens of screen calls at once. The lanes are separate processes, but each feeder has one semaphore; that
  is fine.
- Every `codex exec` writes a session log under `~/.codex/sessions`. Make sure `codex_probe()` in queue.py, which
  reads the NEWEST rollout log for the plan meter, still reads a meaningful meter when screen calls run between
  reader runs. If a screen call's log has the rate limits, that is fine. If it lacks them and that breaks the meter
  reading, make `codex_probe()` skip logs without rate-limit events.

### 3. Pick the Codex model, cheapest first

- List the models your Codex CLI and plan offer, and which accept images.
- Try the cheapest image-capable model first (a "mini" or "nano" class model if one exists), at low or minimal
  reasoning.
- Fall back to GPT-6.1 Sol at low reasoning only if the cheap model fails the bar in step 4.
- Do not use GPT-6.2 Astra or high reasoning (AGENTS.md).
- Note: `queue.py` refuses claims from "other GPT models". That gate is for READERS, keyed on the `--who` name. The
  screen call is separate and must not trip it: do not change the `--who` naming or the gate.

### 4. Validate on the saved test set before turning it on

The test set is in the repository: `data/markets/screen_test/<issue>/`, 50 issues and 334 pages. Each folder has:
- `params.json`: pages with `page_id`, `page_seq`, `lccn`, `pub_date`, `edition`, and `resolve: true`. The images are
  NOT stored: `page_views()` fetches them from the Library of Congress, one request per page, through the repo's
  shared rate limiter.
- `issue.json`: the gold standard, a full-resolution read of every tile.
- `lowres_{haiku,sonnet,opus}.pages.jsonl`: the Claude verdicts, for comparison.

Write `scripts/markets/screen_bench.py`:

    python3 -I scripts/markets/screen_bench.py data/markets/screen_test --engine codex --tag codex_<model> --work /tmp/screen_bench [--limit N] [--jobs 4]

- For each issue it copies `params.json` into `WORK/<issue>/`, runs `haiku_screen.screen_issue()` with the chosen
  engine, and writes `data/markets/screen_test/<issue>/lowres_<tag>.pages.jsonl`.
  - One line per page: `{"page_seq": N, "market_report": "...", "confidence": "...", "where": <local_quarters or null>}`.
  - Skip pages whose verdict is None and count them as failures.
- The page images go to WORK, never into the repository.
- It is resumable: an issue whose jsonl already has every page is skipped.
- At the end it prints these totals:
  - pages screened and failed;
  - total and per-page tokens;
  - seconds per page;
  - the plan meter before and after, if readable.

Then score with the existing scorer, which reads every `lowres_*.pages.jsonl`:

    python3 scripts/markets/screen_test/score.py data/markets/screen_test/ML_*

Run it in two steps, to keep usage small:
1. **Smoke test:** `--limit 3`. Check that the calls work, the answers parse, no tools ran and the tokens are logged.
   Fix anything, then continue.
2. **Full run:** all 50 issues (334 pages).

The bar to pass. Here "local" means local or both, and the gold is `issue.json`.
- **LOCAL report pages:**
  - recall at least 23 of 26. Claude Haiku got 15/16 on its pages and 4/4 on the OCR misses. The one Haiku miss is
    a one-sentence news item, Wichita 1887-03-23 p8, and is arguably not a report.
  - False alarms at most 5 on all 334 pages; Haiku had 0 on 223 pages.
- **These 4 pages, which the OCR misses, must all come back local or both:**
  - ML_2018270201_18890829e1 p1
  - ML_sn84020109_18730717e1 p3
  - ML_sn84027352_18720523e1 p3
  - ML_sn85025948_18720516e1 p3
- Failed (None) pages at most 2%.

If the cheap model misses the bar, say by how much and on which pages, then try the next model. If no allowed model
passes, do NOT turn the Codex backend on: leave `auto` choosing no screen on Codex-only machines, and report.

### 5. Measure usage, then write it up

- From the full run, report:
  - tokens per page (input, cached and output);
  - seconds per page;
  - the plan-meter points used for the 334 pages, if Codex exposes the meter.
- Compare that with what a Codex READER costs per issue. Find it in `notes/optimization.md` (section 6 and the
  Codex parts), or measure it from a lanes log. Then fill in the same table as `notes/screen_test.md`, "Expected usage
  per 1,000 issues", for Codex:
  - **Screen cost:** 6.7 pages an issue at first, about 1.5 once each paper's usual pages are known.
  - **Reads:** about 700 of 1,000 issues today against about 520 with the screen.
  - **Net change** per issue, and per local report found.
- Add a "Codex backend" section to `notes/screen_test.md` with:
  - the model and effort chosen;
  - the scores table, with the Codex row next to Haiku, Sonnet and Opus;
  - the 4 OCR-miss pages;
  - usage, and the go or no-go.
- Add one line to `notes/optimization.md`, section 2f.
- Add the new `lowres_codex_*.pages.jsonl` files to the `data/markets/screen_test` entry in `data/MANIFEST.md`.

### 6. Tests

- Add `scripts/tests/test_screen_engine.py`. It must need no network and no model; mock `subprocess.run`, and the
  `shutil.which` lookups for engine choice. It covers:
  1. engine choice for each combination of installed CLIs and session type, with `MARKET_HAIKU_SCREEN=0` winning;
  2. parsing a recorded `codex exec --json` stream:
     - a good answer;
     - an answer wrapped in prose;
     - an invalid `market_report`;
     - a non-zero exit;
     - a timeout;
  3. `screen_issue()` and `merge()` with `cost_usd` None;
  4. `merge()` behaviour unchanged for Claude verdicts. Copy the cases from `notes/screen_test.md`:
     - the Ottumwa 1872 issue: OCR found nothing, Haiku said p3 local, r2c1. Expected: one region with source
       `haiku_screen` on p3, and p3 in `pages_without_ocr`;
     - an OCR region on a page Haiku calls none: it is dropped;
     - audit mode: nothing is dropped.
- Run the existing tests too and keep them passing:
  - `scripts/tests/test_distant_filter.py`
  - `scripts/tests/test_lanes_caps.py`
  - `scripts/tests/onboarding_smoke.py`

  Run them with `MARKET_HAIKU_SCREEN=0`, so they make no model calls.

### 7. Things not to do

- Do not change the prompt wording, the image sizes, the quarter overlap or `merge()`'s rules. They are what was
  tested. If you think one should change, say so in the report with evidence; don't change it.
- Do not screen issues outside the bench while developing. Do not run the feeder or lanes against the live queue.
- Do not commit page images, Codex session logs or anything from `~/.codex`.
- Do not put any API key or token in a file.

## Report back with

- the branch and commits;
- the model and effort chosen, and why;
- the scores, both the scorer's printout and the 4 OCR-miss pages;
- tokens and seconds per page, and the plan-meter points if available;
- the Codex usage table per 1,000 issues, with and without the screen;
- go or no-go;
- anything in the Claude code you think is wrong.
