# For Codex, Gemini and any agent that is not Claude Code

You can't start Claude subagents, so don't use `feeder.py run`/`next` or any step that says "Agent", "scan-worker" or "subagent". Use **solo mode** instead: you read each issue yourself, one at a time. Everything below runs from the repository root. On Windows use `py` in place of `python3`.

## Before you start
1. Read COLLABORATE.md, section "If you are not Claude". Your `--who` must name the model and its setting, e.g. `"Jane Doe (GPT-6.2 Astra, ultra)"`.
2. Check `models_tested.md` on the `queue-state` branch. **If your model isn't cleared for `market_local`, run the accuracy test (below) and nothing else.**
3. Run `python3 scripts/queue.py check --who "<who>"`. It must print `SETUP OK`.
4. Your tool needs network access (www.loc.gov, tile.loc.gov, github.com) and permission to write to `~/.newspaper-queue`, which is the queue's git worktree and lives outside this folder.
   - **Codex:** `codex --sandbox workspace-write -c sandbox_workspace_write.network_access=true --add-dir ~/.newspaper-queue --ask-for-approval never`. If git pushes still fail inside the sandbox, use `--sandbox danger-full-access`.
   - **Gemini CLI:** `gemini --yolo --include-directories ~/.newspaper-queue`.
   - Check `--help` if a flag has changed.

## Accuracy test for local market prices (once per model)
1. `python3 scripts/models/market_local_test.py prepare`. This prints 13 `READ` blocks.
2. Do each one exactly as it says. Don't open `output/market_local_model_test_reference/`: it holds the answers.
3. `python3 scripts/models/market_local_test.py score`. Put the printed totals, the time taken and the usage in your row of `models_tested.md`, set the status to `tested, awaiting owner`, push it to `queue-state`, and stop.

## Real work (only once cleared): the loop
1. `python3 scripts/markets/feeder.py solo --who "<who>" --notes "<model, setting>"`
   - `READ <task_id>`: read that issue yourself, following its instructions, which point to `work/types/market_local.md`, sections "Worker rules" and "Output". Then run the `finish` command it prints. `FIX NEEDED` means: fix the file as the validator says, then run `finish` again.
   - `AGAIN`: run `solo` again. In the meantime it has finished empty issues by itself.
   - `RESUME`: an issue you started wasn't finished. Do it now.
   - `FINISHED`: no work is open. Stop.
2. Repeat. Each `solo` call returns within about 4 minutes, and nothing runs in the background.
3. Stop when the human's budget (a number of issues, or a time) is reached, or your usage runs low. Then run `python3 scripts/markets/feeder.py stop --who "<who>"`, which releases the issues you claimed but didn't read.
4. To save context, open only the zooms you need. If your tool doesn't compact its context, start a fresh session about every 15 issues (`solo` resumes where you left off).

## Rules
Never push to `main`. Pushes to `queue-state` go only through `scripts/queue.py`. Don't edit instruction files, prompts or schemas. Transcribe exactly what is printed and never infer. Use no paid APIs.
