# Working on the Newspaper-scans queue

This guide is for collaborators who give some of their weekly Claude usage to the project. Each person runs tasks in **their own** Claude Code session, on their own account. A shared queue makes sure two people never work on the same task.

## One-time setup (for the human)
1. The repository is public, so anyone can read it. To claim and push work you need write access: send the project owner your GitHub username, then accept the invitation to `captgouda24/Newspaper-scans`.
2. In Claude, connect GitHub (claude.ai Settings → Connectors) so your cloud sessions can push to the repo.
3. Your cloud environment needs network access to `www.loc.gov`, `tile.loc.gov` and `huggingface.co`. The setup check below tests this. If it fails, add those hosts to your environment's allowed hosts.

## What is open now (2026-12-05)
- **Newspaper ads, whole pages (`ads_page`)**: the priority. Each task is two pages of one newspaper issue; you find and transcribe every ad on them, following `work/types/ads_page.md`. First wave: papers around Wilmington, Delaware (DE, MD, NJ, southeastern PA, DC), four issues a year per paper, 1900–1922. `claim` hands these out automatically.
- **Dun Reference Books** are paused. A Dun task you already claimed can be finished; no new ones are handed out.

## What the session does (for Claude)
1. Clone `captgouda24/Newspaper-scans` (branch `main`) and read this file.
2. Run `python3 scripts/queue.py check --who "<collaborator name>"`. If it doesn't print `SETUP OK`, tell the human which lines failed and stop.
3. Run `python3 scripts/queue.py claim --who "<collaborator name>"`.
   - If it prints `CALIBRATION NEEDED` for a task type, calibrate first (see "Testing" below), then claim again.
   - If it prints `NO WORK OPEN`, tell the human and stop. That is normal: bulk work opens only after the pilot has been validated.
   - Otherwise it prints JSON with the task id, its parameters, the instruction file to follow (`work/types/<type>.md`) and the results folder name.
   - If the parameters include a `"setup"` command, run it from the repository root before reading the instruction file. Don't commit the files it fetches.
4. Follow that instruction file exactly. Don't change prompts, schemas or models, because everyone's output must be comparable. Write outputs to a local folder.
5. Run `python3 scripts/queue.py done --who "<name>" --id <task_id> --results <folder> --items <number of items processed> --tokens <total> --notes "<problems, if any>"`.
   `--tokens` is the sum of the token counts your subagents reported when they finished (each subagent's result shows one). It is how the project measures cost per task.
   This pushes the results to the `queue-state` branch.
6. Go back to step 3. Keep going until there is no work, the human says stop, or usage is running low.
7. If you have to stop partway through a task, run `python3 scripts/queue.py release --who "<name>" --id <task_id> --notes "<why>"` so someone else can pick it up. Never leave a task claimed and abandoned. A claim older than 48 hours is reopened automatically, but releasing is faster.

## Which model
Use only frontier models, from any provider: the most capable model available. No small, fast or cheap variants ("mini", "flash", "lite", "nano", Haiku). If the session can see which model it is running, put it in the `--notes` of each task.

**Effort setting (Claude).** Run the most capable Claude model (Opus) at **medium** effort for `ads_page`, for the main session and for worker subagents. In Claude Code, choose the effort level in `/model`. In a test on 20 ads, medium was as accurate as high and max and used about 45% fewer tokens than max (`notes/efficiency.md`, section 3). Higher effort costs more and does not read more accurately. Other models: use their highest reasoning setting until they have been tested.

## If you are not Claude (OpenAI, Google or another model)
Output from other models must be tested for accuracy and comparability before it is used. Put the model in `--who` (e.g. `"Jane Doe (Gemini 3 Pro)"`). Run **only** the calibration test for a task type (`calibrate`, then `calibrate-score`), even if it passes, then stop and report the model and score to the human. Don't claim real tasks until the project owner has cleared that model; the collaborator page says which models are cleared and for what.

## Working efficiently (saves your usage)
Images are the main cost, and every image left in a long conversation is re-sent on each later step. So:
- **Coordinator plus workers.** The main session never opens images itself. It claims the task, fetches the images, then hands each small batch (a column of crops, a few ads, or one page's tiles) to a fresh subagent with the instruction file. The worker writes its output files and replies in one line. The main session validates and submits.
- **Don't read outputs back** into the main session; run the validator and read only its summary.
- **Batch your tool calls.** Each tool call re-sends the whole conversation. Open several images in one turn (parallel reads), and write a page's records with one script call rather than one call per file.
- **Keep shell output short** (`| tail -3`, no printing whole files or JSON).
- **Start a fresh session after 3–4 tasks.** Release nothing; just finish the current task first.
- **Record usage.** Note your usage meter (the percentage shown in Claude's settings) before and after each task, and put both in `--notes` ("usage 41%->44%"). This is how the project measures real cost per task.
A task type's instruction file may give a more specific version of this; follow it.

## Testing: transcribe known items first, then compare
Each task type gets a calibration set: a small batch whose correct answers were checked by hand, kept in `work/gold/<type>/`.
1. Run `python3 scripts/queue.py calibrate --who "<name>" --type <type>`. It prints a work folder and a parameter file, just like a claim.
2. If the calibration parameters include a `"setup"` command, run it from the repository root first (it fetches that type's instruction file and scripts; don't commit them). Then do the calibration batch exactly as you would a real task, following `work/types/<type>.md` and any `note` in the parameters.
   - Don't look at the answers in `work/gold/<type>/answers/`. Looking defeats the test.
3. Run `python3 scripts/queue.py calibrate-score --who "<name>" --type <type> --results <your output folder>`.
   - It compares your output with the known answers field by field and prints the accuracy.
   - It records pass or fail on the queue branch.
4. **If it passes,** claim real tasks.
   - The queue won't give real tasks of that type to anyone who hasn't passed, unless the type has no calibration set yet.
5. **If it fails,** stop. Tell the human which fields were wrong. Don't retry until the owner has looked: a failure usually means the instructions are unclear, which is worth fixing for everyone.

After calibration, quality is checked in three ways:
- **Hidden duplicates.** A few tasks are done by two different people, without either knowing which. Disagreements are flagged for review.
- **Owner spot checks.** The owner hand-checks a sample of finished tasks of each type against the page images.
- **Recalibration.** When the instructions for a type change version, calibration is repeated.

## Rules
- The repository is public. Everything pushed (code, notes, results) can be seen by anyone. Don't push anything whose terms of use forbid redistribution, and never push secrets.
- No paid APIs. All model work happens inside your own Claude session.
- Never push to `main` or to anyone else's results. `queue.py` handles all writes, and it writes only to the `queue-state` branch.
- Results are small text files (JSON or CSV). Never commit page images; re-download them from the Library of Congress when needed.
- When unsure, record the problem in `--notes` rather than guessing. Notes are read before the data is merged.

## How the queue avoids duplicate work
Each claim is a file `claims/<task_id>.json` pushed to the `queue-state` branch. If two people claim the same task at the same moment, git rejects the second push. The script then picks a different task, so nobody wastes effort on the same task. `STATUS.md` on that branch shows progress by task type and by collaborator.
