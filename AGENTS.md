# For Codex, Gemini and any agent that is not Claude Code

**First, from the repository root:** `python3 scripts/doctor.py --who "<who>"` (Windows: `py scripts\doctor.py --who "<who>"`, and `py` in place of `python3` everywhere below). Fix each `FAILED` line as it says and run it again until its last line is `READY`; it then prints the exact command to start with. The work is local market prices (`market_local`).

You can't start Claude subagents, so don't use `feeder.py run`/`next` or any step that says "Agent", "scan-worker" or "subagent". Use **solo mode** inside a chat (you read each issue yourself, one at a time), or `scripts/lanes.py --engine codex` from a terminal.

## Before you start
0. **Ask the human how much to do** (a number of issues, or until a time) and stick to it; if they don't answer, do 5 issues and stop.
1. **Your `--who`: your name, then the model and setting in brackets**, the same every time, e.g. `"Jane Doe (GPT-6.1 Terra, xhigh)"` or `"Jane Doe (Gemini 3 Pro, high)"`.
2. **Model: GPT-6.1 Terra at xhigh reasoning** for Codex (in Codex: `/model`, pick GPT-6.1 Terra, reasoning xhigh; `lanes.py` sets it itself). GPT-6.1 Sol at medium is still accepted. Don't use other models or settings: they were less accurate or cost far more usage. The queue refuses other GPT models (exit code 9) and prints the command to run instead. Gemini: its most capable model at its highest setting.
3. **No test to run first for `market_local`: go straight to real work.** Claude sessions re-read your issues blind (all of your model's first 40, then 1 in 4), and the owner compares the two readings. Other task types still need the test in COLLABORATE.md ("If you are not Claude").
4. **Write access:** the doctor checks that you can push to the queue branch. If it can't, it says so: send the project owner your GitHub username and ask to be added as a collaborator, then accept the invitation.
5. **Network and sandbox:** your tool needs network access (www.loc.gov, tile.loc.gov, huggingface.co, github.com) and permission to write the queue folder. That is `~/.newspaper-queue`, or `work/.newspaper-queue` inside this folder when the home folder is read-only (the doctor prints which).
   - **Codex:** `codex --sandbox workspace-write -c sandbox_workspace_write.network_access=true --add-dir ~/.newspaper-queue --ask-for-approval never`. If git pushes still fail inside the sandbox, use `--sandbox danger-full-access`.
   - **Gemini CLI:** `gemini --yolo --include-directories ~/.newspaper-queue`.
   - Check `--help` if a flag has changed.

## Fastest: 40 readers at once (Codex), from a terminal
Codex has no subagents, but many Codex processes can run side by side. From the repository folder, in a normal terminal (not inside Codex):
```
python3 scripts/lanes.py --who "Your Name (GPT-6.1 Terra, xhigh)" --engine codex --lanes 40
```
It starts one feeder and 40 headless `codex exec` readers, each reading issue after issue and restarting fresh every 6 issues. It pauses when your Codex usage limit is reached and goes on after the reset. Add `--until 07:30` to stop at a time; Ctrl-C stops it and releases unread issues. Logs are in `work/lanes/`. If Codex rejects a flag, pass your own sandbox flags with `--codex-args "..."` and tell the project owner. On a large plan (Pro or bigger), add `--auto --every-week` to use the whole weekly allowance unattended: see COLLABORATE.md, "A large Codex plan: use the whole week". The solo loop below is for working inside one Codex chat.

## Usage is recorded automatically (Codex)
The queue reads Codex's own session log (`~/.codex/sessions/`) for the tokens each issue took and your plan's usage meters (5-hour and weekly), and records them with each task. Pass `--tokens 0` to `finish`; don't guess. If `CODEX_HOME` is set elsewhere, that folder is used. Keep the default sandbox's read access to it. Gemini in Antigravity: tokens per issue are read from Antigravity's transcripts (`~/.gemini/antigravity/brain/`), but it keeps no plan meter there, so write your plan's usage percentage into `--notes` every 10 issues. For a full report of a test run (scores, tokens per issue, meter): `python3 scripts/models/report_antigravity.py --who "<name> (<model>)" --plan "<plan>" --meter-before N --meter-after M --window weekly`.

## The loop
1. `python3 scripts/markets/feeder.py solo --who "<who>" --notes "<model, setting>"`
   - `READ <task_id>`: read that issue yourself, following its instructions (the rules are inline, with the images already fetched for it; if it says to, follow `work/types/market_local.md`, sections "Worker rules" and "Output"). Then run the `finish` command it prints. `FIX NEEDED` means: fix the file as the validator says, then run `finish` again.
   - `AGAIN`: run `solo` again. In the meantime it has finished empty issues by itself.
   - `RESUME`: an issue you started wasn't finished. Do it now.
   - `FINISHED`: no work is open. Stop.
   - `MODEL NAME NEEDED` or `WRONG MODEL` (exit code 9): your `--who` or model is not allowed. Switch the model if it says so, then run the exact command it prints.
2. Repeat. Each `solo` call returns within about 4 minutes, and nothing runs in the background.
3. Stop when the human's budget (a number of issues, or a time) is reached, or your usage runs low. Then run `python3 scripts/markets/feeder.py stop --who "<who>"`, which releases the issues you claimed but didn't read.
4. To save context, open only the zooms you need. If your tool doesn't compact its context, start a fresh session about every 15 issues (`solo` resumes where you left off).

## Rules
Never push to `main`. Pushes to `queue-state` go only through `scripts/queue.py`. Don't edit instruction files, prompts or schemas. Transcribe exactly what is printed and never infer. Use no paid APIs.
