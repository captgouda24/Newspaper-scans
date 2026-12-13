# For Codex, Gemini and any agent that is not Claude Code

**First, from the repository root:** `python3 scripts/doctor.py --who "<who>"` (Windows: `py scripts\doctor.py --who "<who>"`, and `py` in place of `python3` everywhere below). Fix each `FAILED` line as it says and run it again until its last line is `READY`; it then prints the exact command to start with. The work is local market prices (`market_local`): every market report in an issue is transcribed with its market place as printed (the town's own, nearby and regional markets); wire reports from the big terminal markets are only noted. Codex: `python3 scripts/doctor.py --who "<your name>" --engine codex`.

**Start the run unless doctor prints `NOT READY`.** Warnings are not reasons to stop. Retry transient git/network errors yourself; don't stop to ask the owner. Automatic deletion of regenerable caches under `work/` is expected and allowed. Only blockers print `NOT READY`: Python older than 3.9, no git checkout or no fetch from GitHub, no write access to the queue branch, no `--who`, a model the queue refuses, or a reader CLI (`codex` / `claude`) whose login has expired (the doctor makes one tiny test call to check). Everything else is a `WARN` line and the doctor still prints `READY` with the command to start. That includes no usage meter (Claude/Gemini: start with `--no-meter` and a budget; Codex runs unmetered anyway), a busy queue branch ("rejected", "non-fast-forward", "remote contains newer commits"), low disk, a slow network and a missing optional tool. A push that loses a race to someone else's is contention: the scripts fetch, rebase and retry by themselves.

**`LOGIN EXPIRED`** (from the doctor, `lanes.py` or a reader log): the `codex` or `claude` command's sign-in is dead ("Your access token could not be refreshed", "Please sign in again", "Invalid API key", "Please run /login"). Don't retry: every reader would fail the same way. The run has already stopped and released its claimed issues. Tell the human the one command to sign in again, Codex: `codex logout && codex login` (no browser on that computer: `codex logout && codex login --device-auth`); Claude: `claude /login` (no browser: `claude setup-token`). Then start again with the command the line prints.

You can't start Claude subagents, so don't use `feeder.py run`/`next` or any step that says "Agent", "scan-worker" or "subagent". Use **solo mode** inside a chat (you read each issue yourself, one at a time), or `scripts/lanes.py --engine codex` from a terminal.

**Your own workflow around a background `feeder.py run` (e.g. a lean batch reader that calls `next`/`finish`):** to restart it (new `main`, a new wave), run `python3 scripts/markets/feeder.py stop --handoff --who "<who>"`, wait for the `run` process to exit, then start `run` again with the same `--who` on the same checkout: it adopts every issue the old run held (prepared, being prepared, handed out, read but not yet submitted) and releases nothing, as `lanes.py` restarts do. Don't release your open claims before a run (they are the read-ahead the new run would adopt); a plain `stop` releases unread issues and is for ending work. Portal issues (Nebraska sites, ids `ML_adv…`/`ML_unl…`): if one fails to prepare on your machine, the feeder and `queue.py claim` stop giving you portal issues for an hour, then until a probe reads a portal page again; nothing to do on your side.

## Codex Cloud (a task at chatgpt.com/codex, not the codex CLI)
The doctor detects Codex Cloud and says so. There, `lanes.py` can't run (it starts nested `codex exec` readers, which need the Codex CLI logged in on the machine, and a cloud task has a time limit), and your plan's usage meter can't be read (the cloud agent runs outside the task container). That no longer matters: **Codex runs unmetered** (see below). So:
1. `python3 scripts/doctor.py --who "<your name> (GPT-6.1 Terra, xhigh)"` until `READY`. It says Codex runs unmetered.
2. `python3 scripts/markets/feeder.py solo --who "<your name> (GPT-6.1 Terra, xhigh)"`, then follow "The loop" below. If the human gave a budget, add `--max-issues N` or `--hours H` (inside the task's time limit) on the first call; later `solo --who "..."` calls keep it, and it prints `FINISHED` when it is used.
3. Stop when Codex says its usage limit is reached (or at the human's budget).
4. Before the task ends, run `python3 scripts/markets/feeder.py stop --who "<who>"`. Each finished issue is already pushed to the queue branch. There is nothing to commit and no diff or PR to make. To do more, start a new task (it resumes).
Run the task on GPT-6.1 Terra at xhigh reasoning (or GPT-6.1 Sol at medium) and name that model in `--who`; the queue refuses other GPT models. The network needs www.loc.gov, tile.loc.gov, huggingface.co, us.aws.cdn.hf.co and github.com (without the two Hugging Face hosts the feeder claims no Nebraska portal issues, whose page images are only there), and the agent needs git push access to the repository (the doctor checks it).

## Codex runs unmetered
Since 2026-12-09 the scripts read no usage meter for Codex and stop at no usage percentage (the Codex meter, read from session logs, kept stopping runs falsely). No `--no-meter` or budget is needed. A run stops when Codex's own usage limit is hit: `lanes.py` readers release their issue and lanes.py pauses new lanes (15, 30, then 60 minutes) and tries again; in a Codex chat, stop and run `feeder.py stop`. `--max-issues N` / `--hours H` still cap a run if given. `--meter` (lanes.py, feeder.py run/solo) or `QUEUE_CODEX_METER=1` turns the old metered behaviour below back on.

## No usage meter (Claude, Gemini): run with an explicit budget
`lanes.py` and `feeder.py` stop at a usage percentage only when they can read the plan meter. Except for Codex (above), they never run without one by default. The doctor says when it can't be read here (Gemini, Claude without a reading). Without a meter, `feeder.py solo` stops with `METER UNAVAILABLE` (exit code 8), and `lanes.py` stops if the meter stays unreadable for 30 minutes. To run anyway, give the budget yourself: `--no-meter --max-issues N` or `--no-meter --hours H` (`lanes.py` also takes `--until HH:MM`). `--max-issues` and `--hours` also work as caps when the meter is readable. With a meter, `solo` stops at `--week-stop-at` (default 97%) and `--stop-at` (5-hour window, default 95%). For example, `--week-stop-at 90` stops at 90% of the week.

## Files the scripts delete
Only regenerable caches under `work/` in this checkout:
- page images and OCR of issues the queue has already accepted (`work/queue-tasks/<id>/`; they can be downloaded again from the Library of Congress);
- per-reader logs in `work/lanes/` older than 2 days;
- the scripts' own temporary files.

Never results, data, the repository's files or anything else of yours. `feeder.py solo` prunes no caches at all (only its own temporary downloads); `lanes.py` and `feeder.py run` prune the caches above. If your instructions say never to delete files, add `--keep-cache` (`lanes.py`, `feeder.py run`, `disk_guard.py`) or set `MARKET_KEEP_CACHE=1`, and nothing is deleted. The disk then fills quickly (a 32-lane run once filled 30 GB in a few hours), and below 4 GB free the feeder stops claiming, so watch the free space.

## Before you start
0. **Ask the human how much to do** (a number of issues, or until a time) and stick to it; if they don't answer, do 5 issues and stop.
1. **Your `--who`.** With `scripts/lanes.py --engine codex` (recommended): just your name, e.g. `--who "Jane Doe"`. lanes.py reads with the project's central Codex model and setting (`scripts/reader_settings.json`) and records your issues under your name with that model (`Jane Doe (GPT-6.1 Terra, xhigh)`). Inside one chat (solo mode) the chat's own model reads, so name it: your name, then the model and setting in brackets, the same every time, e.g. `"Jane Doe (GPT-6.1 Terra, xhigh)"` or `"Jane Doe (Gemini 3 Pro, high)"`.
2. **Model: GPT-6.1 Terra at xhigh reasoning** for Codex (in Codex: `/model`, pick GPT-6.1 Terra, reasoning xhigh; `lanes.py` sets it itself). GPT-6.1 Sol at medium is still accepted. Don't use other models or settings: they were less accurate or cost far more usage. The queue refuses other GPT models (exit code 9) and prints the command to run instead. Gemini: its most capable model at its highest setting.
3. **No test to run first for `market_local`: go straight to real work.** Claude sessions re-read your issues blind (all of your model's first 40, then 1 in 8), and the owner compares the two readings. Other task types still need the test in COLLABORATE.md ("If you are not Claude").
4. **Write access:** the doctor checks that you can push to the queue branch. If it can't, it says so: send the project owner your GitHub username and ask to be added as a collaborator, then accept the invitation.
5. **Network and sandbox:** your tool needs network access (www.loc.gov, tile.loc.gov, huggingface.co, us.aws.cdn.hf.co, github.com) and permission to write the queue folder. That is `~/.newspaper-queue`, or `work/.newspaper-queue` inside this folder when the home folder is read-only (the doctor prints which).
   - **Codex:** `codex --sandbox workspace-write -c sandbox_workspace_write.network_access=true --add-dir ~/.newspaper-queue --ask-for-approval never`. If git pushes still fail inside the sandbox, use `--sandbox danger-full-access`.
   - **Gemini CLI:** `gemini --yolo --include-directories ~/.newspaper-queue`.
   - Check `--help` if a flag has changed.

## Fastest: 40 readers at once (Codex), from a terminal
Codex has no subagents, but many Codex processes can run side by side. From the repository folder, in a normal terminal (not inside Codex):
```
python3 scripts/lanes.py --who "Your Name" --engine codex --auto --every-week --lanes 40
```
This is the recommended path. It starts one feeder and up to 40 headless readers (single-shot: one `codex exec` per issue with its images attached, GPT-6.1 Terra at xhigh, set centrally), each lane reading issue after issue and restarting fresh every 6 issues; `--auto --every-week` moves the lane count so the weekly allowance is used by its reset. It pauses when your Codex usage limit is reached and goes on after the reset. Add `--until 07:30` to stop at a time; Ctrl-C stops it and releases unread issues. Logs are in `work/lanes/`. If Codex rejects a flag, pass your own sandbox flags with `--codex-args "..."` and tell the project owner. Details: COLLABORATE.md, "A large Codex plan: use the whole week". The solo loop below is for working inside one Codex chat.

## Usage is recorded automatically (Codex)
The queue reads Codex's own session log (`~/.codex/sessions/`) for the tokens each issue took and your plan's usage meters (5-hour and weekly), and records them with each task. Pass `--tokens 0` to `finish`; don't guess. If `CODEX_HOME` is set elsewhere, that folder is used. Keep the default sandbox's read access to it. Gemini in Antigravity: tokens per issue are read from Antigravity's transcripts (`~/.gemini/antigravity/brain/`), but it keeps no plan meter there, so write your plan's usage percentage into `--notes` every 10 issues. For a full report of a test run (scores, tokens per issue, meter): `python3 scripts/models/report_antigravity.py --who "<name> (<model>)" --plan "<plan>" --meter-before N --meter-after M --window weekly`.

## The loop
1. `python3 scripts/markets/feeder.py solo --who "<who>" --notes "<model, setting>"` (first call of a session: add the human's budget, `--max-issues N` or `--hours H`, if any; Gemini also needs `--no-meter`. Codex needs neither)
   - `READ <task_id>`: read that issue yourself, following its instructions (the rules are inline, with the images already fetched for it; if it says to, follow `work/types/market_local.md`, sections "Worker rules" and "Output"). Then run the `finish` command it prints. `FIX NEEDED` means: fix the file as the validator says, then run `finish` again.
   - `AGAIN`: run `solo` again. In the meantime it has finished empty issues by itself.
   - `RESUME`: an issue you started wasn't finished. Do it now.
   - `FINISHED`: no work is open, or the budget or usage limit is reached. Stop.
   - `METER UNAVAILABLE` (exit code 8; not Codex, which runs unmetered): the usage meter can't be read here. Ask the human for a number of issues or hours, then run the command it prints with `--no-meter --max-issues N` or `--hours H`.
   - `MODEL NAME NEEDED` or `WRONG MODEL` (exit code 9): your `--who` or model is not allowed. Switch the model if it says so, then run the exact command it prints.
2. Repeat. Each `solo` call returns within about 4 minutes, and nothing runs in the background.
3. Stop when the human's budget (a number of issues, or a time) is reached, your usage runs low, or Codex says its usage limit is reached. Then run `python3 scripts/markets/feeder.py stop --who "<who>"`, which releases the issues you claimed but didn't read.
4. To save context, open only the zooms you need. If your tool doesn't compact its context, start a fresh session about every 15 issues (`solo` resumes where you left off).

## Optional: Advantage page fetching (adv_fetch)
Reading needs no Hugging Face token. To also fetch Advantage Archives pages, a human makes their own free Hugging Face
token with the write role, runs `hf auth login` (or sets `HF_TOKEN`), then `python3 scripts/portal/adv_fetch.py work --who "<name>"`
(details: COLLABORATE.md, "Optional: fetch Advantage Archives pages"). Shards go to their own dataset; never use a
token of the project's account.

## Rules
Never push to `main`. Pushes to `queue-state` go only through `scripts/queue.py`. Don't edit instruction files, prompts or schemas. Transcribe exactly what is printed and never infer. Use no paid APIs.
