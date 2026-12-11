# Newspaper-scans: local market prices from historical newspapers

**The work right now: local market prices (`market_local`).** Small-town newspapers (1870–1922) printed what local dealers paid for wheat, corn, oats, hogs, butter, eggs and the like ("Local Markets", "Corrected weekly by..."). We transcribe those prices from one issue per paper per month in Chronicling America (about 288,000 issues), starting with Kansas, Nebraska, Iowa, Ohio and Michigan. Everything else in this repository (Dun Reference Books, newspaper ads) comes after.

## Start here

1. **Get write access.** Send the project owner your GitHub username and ask to be added as a collaborator; accept the invitation GitHub sends you. (Without it you can read everything but can't save work to the queue.)
2. **Clone the repository and run the setup doctor** from the repository folder:
   ```
   git clone https://github.com/captgouda24/Newspaper-scans.git
   cd Newspaper-scans
   python3 scripts/doctor.py --who "Your Name"
   ```
   On Windows use `py scripts\doctor.py --who "Your Name"`. Codex: add `--engine codex` (lanes.py adds the project's central model to your name in the queue). Inside one Codex or Gemini chat (solo mode), add the chat's model and setting to your name: `--who "Your Name (GPT-6.1 Terra, xhigh)"`. Use exactly the same `--who` every time.
3. **Fix every line that starts with `FAILED`** (each says how), and run the doctor again until its last line is `READY`. It then prints the exact command to start with, which is one of these:
   - **Claude (Claude Code), the fastest way,** in a terminal on your own computer: `python3 scripts/lanes.py --who "Your Name" --engine claude --auto --every-week --lanes 20` (recommended). It runs readers at once with the project's central reader settings and no permission prompts, scales the lane count to use your whole week, pauses at your usage limit and goes on after the reset. Add `--until 07:30` to stop at a set time; Ctrl-C stops it and releases unread issues. Inside one Claude Code chat instead: [`COLLABORATE.md`](COLLABORATE.md), "What the session does" (that loop reads with the chat's own model, not the central Sonnet single-shot reader).
   - **Claude Platform API credits** (a Max, Team or Ultra plan with monthly API credits, which Claude Code cannot spend): `python3 scripts/lanes.py --who "Your Name" --engine api --auto --lanes 8 --max-usd 190` reads with the same Sonnet single shot through the Anthropic SDK, paid from the credits, first readings only; how to set it up and check the spend: [`notes/api_lane.md`](notes/api_lane.md).
   - **Codex (OpenAI),** 40 readers at once from a normal terminal: `python3 scripts/lanes.py --who "Your Name" --engine codex --auto --every-week --lanes 40` (the central model, GPT-6.1 Terra at xhigh single-shot, is set by the project). Inside one Codex chat: `python3 scripts/markets/feeder.py solo --who "Your Name (GPT-6.1 Terra, xhigh)"`. In **Codex Cloud** (chatgpt.com/codex) the usage meter can't be read and lanes.py can't run: use solo with an explicit budget, `--no-meter --max-issues N` (AGENTS.md, "Codex Cloud"). Details: [`AGENTS.md`](AGENTS.md).
   - **Gemini or any other agent without Claude subagents:** `python3 scripts/markets/feeder.py solo --who "Your Name (<model>, <setting>)"`, following [`AGENTS.md`](AGENTS.md).

OpenAI models must be **GPT-6.1 Terra at xhigh** (GPT-6.1 Sol at medium is still accepted); the queue refuses others and says what to run instead. Claude re-reads a share of every other model's issues to check them.

## What to read
- [`COLLABORATE.md`](COLLABORATE.md): how the shared queue works, budgets, rules.
- [`work/types/market_local.md`](work/types/market_local.md): the task, worker rules and output format.
- [`AGENTS.md`](AGENTS.md): for agents that are not Claude Code.
- [`notes/optimization.md`](notes/optimization.md): everything done to cut the cost per issue, and why (useful when adapting the pipeline to another model).
- Progress dashboard: [docs/index.html](https://htmlpreview.github.io/?https://github.com/captgouda24/Newspaper-scans/blob/main/docs/index.html).

Never push to `main`; the queue scripts push your work to the `queue-state` branch. Data storage rules: [`DATA_STORAGE.md`](DATA_STORAGE.md).
