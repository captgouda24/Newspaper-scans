# Codex Cloud, no usage meter, and cache deletion (2026-12-09)

> **Update (2026-12-09, later): Codex runs unmetered by default.** The owner: "turn off the usage filter on codex
> models, it's constantly bugging out." The Codex meter exists only in the codex CLI's session logs: it is missing
> until a reader has answered, missing in Codex Cloud, and missing or stale once the logs age out of the 6-hour
> window, so Codex runs exited with `METER UNAVAILABLE` (exit 8), refused to start without `--no-meter` and a budget,
> or drained after the 30-minute grace. Now, for engine codex: no meter is read, nothing stops at a usage percentage,
> no `--no-meter` or budget is needed (`--max-issues` / `--hours` / `--until` still cap a run), and a missing meter
> stops nothing. When Codex's own usage limit is hit, the single-shot readers release their issue (NO READING) and
> lanes.py, seeing a usage-limit error in the quick-exiting lanes' logs (`reader_auth.log_limit_error`), pauses new
> lanes 15, 30, then 60 minutes and tries again, without shrinking `--auto`'s lane count. The doctor says Codex runs
> unmetered and prints no `--no-meter` for it (Codex Cloud: `feeder.py solo --who ...`, budget optional). Opt back in
> with `--meter` (lanes.py, feeder.py run/solo) or `QUEUE_CODEX_METER=1` (`queue.codex_metered()` /
> `queue.meter_off()`). Claude and Gemini metering is unchanged. The rest of this note describes the metered behaviour.

A collaborator ran this in **Codex Cloud** (a task at chatgpt.com/codex, not the codex CLI on their own computer).
They reported three things:
- the doctor printed READY;
- the weekly usage probe returned null, so their agent couldn't hold to the human's "stop at 90% of my week" and
  started no readers;
- the run deletes cached files, which conflicted with the agent being told never to delete files.

## What Codex Cloud exposes (from the docs and the base image; it could not be run here)
- Tasks run in a container built from OpenAI's `universal` image (github.com/openai/codex-universal). Markers:
  - `/opt/codex/setup_universal.sh`;
  - `CODEX_ENV_<LANG>_VERSION` variables (runtime pins; the image's setup script reads them).
- The agent itself runs outside the container and runs commands inside it. There is no `codex` CLI session there
  and no `~/.codex/sessions/rollout-*.jsonl`, the only place a script can read the plan's rate limits from
  (`queue.codex_probe`).
- The docs mention no environment variable or file that carries usage or rate-limit numbers. **The meter can't be
  read in Codex Cloud.**
- The network is off by default in the agent phase. When it is on, traffic goes through a proxy with an allowlist.
  Containers are cached for up to 12 hours.
- A task has a time limit, and its result is a diff or PR. The queue pushes every finished issue to `queue-state` at
  once, so nothing in the checkout needs committing.

## What changed
- `queue.codex_cloud()` detects Codex Cloud from those markers. `NEWSPAPER_HOST=codex-cloud` (or `=local`)
  overrides the guess, and a Claude Code session never counts.
  - `non_claude()` counts Codex Cloud as non-Claude, so a `--who` without a model is asked to name one there. Before,
    it passed as Claude.
  - The gate accepts `Name (GPT-6.1 Terra, xhigh)` and `Name (GPT-6.1 Sol, medium)` for solo reading, as before.
- `queue.meter_reading(engine)` returns a reading only when it has a percentage (Gemini: never).
  `queue.meter_unavailable_reason(engine)` gives the reason in one plain sentence.
- **doctor.py**:
  - checks the meter. When it can't be read, it prints `WARNING USAGE METER NOT AVAILABLE: <why>` and what that
    means, adds `--no-meter --max-issues 20` to the commands it suggests, and prints a `NO USAGE METER HERE` line
    just before `READY`.
  - With Codex CLI installed but no session log yet, it only notes that the reading appears after Codex's first
    reply.
  - In Codex Cloud it recommends `feeder.py solo ... --no-meter --max-issues 20` and `feeder.py stop` before the task
    ends, not lanes.py.
  - It always prints what the scripts delete, and mentions `--keep-cache`.
- **No silent unmetered runs**:
  - `feeder.py solo` refuses to start (`METER UNAVAILABLE`, exit 8) unless the meter is readable or it gets
    `--no-meter` with `--max-issues N` or `--hours H`. The first call of a session sets the budget, and later calls
    keep it.
    - When the meter is readable, solo stops at `--week-stop-at` (default 97) and `--stop-at` (default 95).
    - When the budget or limit is reached, it releases the unread issues and prints `FINISHED`.
  - `feeder.py run` (not lanes.py's fixed width) exits 8 at start without a meter unless it has `--no-meter`. It also
    stops if the meter is gone for 30 minutes.
  - `lanes.py` drains and stops if the meter stays unreadable for `LANES_METER_GRACE` (30 min), unless it has
    `--no-meter` with `--max-issues`, `--hours` or `--until`.
    - Its budget survives self-update restarts (`LANES_BUDGET_T0` and `LANES_BUDGET_N0`).
    - It passes the remaining budget to its feeder, which then hands out no more issues than that.
- **Cache**:
  - `disk_guard` deletes only regenerable caches under `work/`: images and OCR of issues already accepted, and lane
    logs older than 2 days.
  - `--keep-cache` (`lanes.py`, `feeder.py run`, `disk_guard.py`) or `MARKET_KEEP_CACHE=1` turns that off, with a
    disk-space warning. The low-disk stop on claiming (4 GB) still applies.
  - This is documented in AGENTS.md and COLLABORATE.md.

Tests: `scripts/tests/test_codex_cloud.py`.
