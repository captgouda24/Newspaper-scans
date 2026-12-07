# For Codex, Gemini and any agent that is not Claude Code

You can't start Claude subagents, so don't use `feeder.py run`/`next` or any step that says "Agent", "scan-worker" or "subagent". Use **solo mode** instead: you read each issue yourself, one at a time. Everything below runs from the repository root. On Windows use `py` in place of `python3`.

## Before you start
1. **Model: GPT-6.1 Sol at medium reasoning** for Codex (in Codex: `/model`, pick GPT-6.1 Sol, reasoning medium). Don't use GPT-6.2 Astra or higher reasoning settings: they cost far more usage, and this work doesn't need them. The queue refuses other GPT models. Your `--who` must name the model and setting, e.g. `"Jane Doe (GPT-6.1 Sol, medium)"`.
2. **No test to run first for local market prices (`market_local`): go straight to real work.** Claude sessions re-read your issues blind (all of your model's first 40, then 1 in 4), and the owner compares the two readings. Other task types still need the test in COLLABORATE.md.
3. Run `python3 scripts/queue.py check --who "<who>"`. It must print `SETUP OK`.
4. Your tool needs network access (www.loc.gov, tile.loc.gov, github.com) and permission to write to `~/.newspaper-queue`, which is the queue's git worktree and lives outside this folder.
   - **Codex:** `codex --sandbox workspace-write -c sandbox_workspace_write.network_access=true --add-dir ~/.newspaper-queue --ask-for-approval never`. If git pushes still fail inside the sandbox, use `--sandbox danger-full-access`.
   - **Gemini CLI:** `gemini --yolo --include-directories ~/.newspaper-queue`.
   - Check `--help` if a flag has changed.

## Fastest: 40 readers at once (Codex), from a terminal
Codex has no subagents, but many Codex processes can run side by side. From the repository folder, in a normal terminal (not inside Codex):
```
python3 scripts/lanes.py --who "Your Name (GPT-6.1 Sol, medium)" --engine codex --lanes 40
```
It starts one feeder and 40 headless `codex exec` readers, each reading issue after issue and restarting fresh every 6 issues. It pauses when your Codex usage limit is reached and goes on after the reset. Add `--until 07:30` to stop at a time; Ctrl-C stops it and releases unread issues. Logs are in `work/lanes/`. If Codex rejects a flag, pass your own sandbox flags with `--codex-args "..."` and tell the project owner. The solo loop below is for working inside one Codex chat.

## Usage is recorded automatically (Codex)
The queue reads Codex's own session log (`~/.codex/sessions/`) for the tokens each issue took and your plan's usage meters (5-hour and weekly), and records them with each task. Pass `--tokens 0` to `finish`; don't guess. If `CODEX_HOME` is set elsewhere, that folder is used. Keep the default sandbox's read access to it. Gemini in Antigravity: tokens per issue are read from Antigravity's transcripts (`~/.gemini/antigravity/brain/`), but it keeps no plan meter there, so write your plan's usage percentage into `--notes` every 10 issues. For a full report of a test run (scores, tokens per issue, meter): `python3 scripts/models/report_antigravity.py --who "<name> (<model>)" --plan "<plan>" --meter-before N --meter-after M --window weekly`.

## The loop
1. `python3 scripts/markets/feeder.py solo --who "<who>" --notes "<model, setting>"`
   - `READ <task_id>`: read that issue yourself, following its instructions (the rules are inline, with the images already fetched for it; if it says to, follow `work/types/market_local.md`, sections "Worker rules" and "Output"). Then run the `finish` command it prints. `FIX NEEDED` means: fix the file as the validator says, then run `finish` again.
   - `AGAIN`: run `solo` again. In the meantime it has finished empty issues by itself.
   - `RESUME`: an issue you started wasn't finished. Do it now.
   - `FINISHED`: no work is open. Stop.
2. Repeat. Each `solo` call returns within about 4 minutes, and nothing runs in the background.
3. Stop when the human's budget (a number of issues, or a time) is reached, or your usage runs low. Then run `python3 scripts/markets/feeder.py stop --who "<who>"`, which releases the issues you claimed but didn't read.
4. To save context, open only the zooms you need. If your tool doesn't compact its context, start a fresh session about every 15 issues (`solo` resumes where you left off).

## Rules
Never push to `main`. Pushes to `queue-state` go only through `scripts/queue.py`. Don't edit instruction files, prompts or schemas. Transcribe exactly what is printed and never infer. Use no paid APIs.
