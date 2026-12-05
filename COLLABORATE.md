# Working on the Newspaper-scans queue

This guide is for collaborators who give some of their weekly Claude usage to the project. Each person runs tasks in **their own** Claude Code session, on their own account. A shared queue makes sure two people never work on the same task.

## One-time setup (for the human)
1. The repository is public, so anyone can read it. To claim and push work you need write access: send the project owner your GitHub username, then accept the invitation to `captgouda24/Newspaper-scans`.
2. In Claude, connect GitHub (claude.ai Settings → Connectors) so your cloud sessions can push to the repo.
3. Your cloud environment needs network access to `www.loc.gov`, `tile.loc.gov` and `huggingface.co`. The setup check below tests this. If it fails, add those hosts to your environment's allowed hosts.

## What the session does (for Claude)
1. Clone `captgouda24/Newspaper-scans` (branch `main`) and read this file.
2. Run `python3 scripts/queue.py check --who "<collaborator name>"`. If it doesn't print `SETUP OK`, tell the human which lines failed and stop.
3. Run `python3 scripts/queue.py claim --who "<collaborator name>"`.
   - If it prints `NO WORK OPEN`, tell the human and stop. That is normal: bulk work opens only after the pilot has been validated.
   - Otherwise it prints JSON with the task id, its parameters, the instruction file to follow (`work/types/<type>.md`) and the results folder name.
4. Follow that instruction file exactly. Don't change prompts, schemas or models, because everyone's output must be comparable. Write outputs to a local folder.
5. Run `python3 scripts/queue.py done --who "<name>" --id <task_id> --results <folder> --items <number of items processed> --notes "<problems, if any>"`.
   This pushes the results to the `queue-state` branch.
6. Go back to step 3. Keep going until there is no work, the human says stop, or usage is running low.
7. If you have to stop partway through a task, run `python3 scripts/queue.py release --who "<name>" --id <task_id> --notes "<why>"` so someone else can pick it up. Never leave a task claimed and abandoned. A claim older than 48 hours is reopened automatically, but releasing is faster.

## Rules
- The repository is public. Everything pushed (code, notes, results) can be seen by anyone. Don't push anything whose terms of use forbid redistribution, and never push secrets.
- No paid APIs. All model work happens inside your own Claude session.
- Never push to `main` or to anyone else's results. `queue.py` handles all writes, and it writes only to the `queue-state` branch.
- Results are small text files (JSON or CSV). Never commit page images; re-download them from the Library of Congress when needed.
- When unsure, record the problem in `--notes` rather than guessing. Notes are read before the data is merged.

## How the queue avoids duplicate work
Each claim is a file `claims/<task_id>.json` pushed to the `queue-state` branch. If two people claim the same task at the same moment, git rejects the second push. The script then picks a different task, so nobody wastes effort on the same task. `STATUS.md` on that branch shows progress by task type and by collaborator.
