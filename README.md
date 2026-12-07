# Newspaper-scans: local market prices from historical newspapers

**The work right now: local market prices (`market_local`).** Small-town newspapers (1870–1922) printed what local dealers paid for wheat, corn, oats, hogs, butter, eggs and the like ("Local Markets", "Corrected weekly by..."). We transcribe those prices from one issue per paper per month in Chronicling America (about 288,000 issues), starting with Kansas, Nebraska, Iowa, Ohio and Michigan. Everything else in this repository (Dun Reference Books, newspaper ads) comes after.

## Start here

**One-time:** get write access (send the owner your GitHub username), clone this repository, and run the setup check:
```
python3 scripts/queue.py check --who "Your Name"
```

**Claude (Claude Code), the fastest way:** from the repository folder, in a terminal on your own computer:
```
python3 scripts/lanes.py --who "Your Name" --engine claude --lanes 20
```
This runs 20 readers at once with no permission prompts, pauses at your usage limit, and goes on after the reset. Add `--until 07:30` to stop at a set time; Ctrl-C stops it and releases unread issues.
Inside one Claude Code session instead: follow [`COLLABORATE.md`](COLLABORATE.md) ("What the session does") and [`work/types/market_local.md`](work/types/market_local.md) ("Steps").

**Codex (OpenAI) or Gemini:** follow [`AGENTS.md`](AGENTS.md). In short:
- **Codex,** 40 readers at once: `python3 scripts/lanes.py --who "Your Name (GPT-6.1 Sol, medium)" --engine codex --lanes 40`
- **Inside one chat:** `python3 scripts/markets/feeder.py solo --who "Your Name (<model, setting>)"`

OpenAI models must be **GPT-6.1 Sol at medium**. Claude re-reads a share of every other model's issues to check them.

## What to read
- [`COLLABORATE.md`](COLLABORATE.md): how the shared queue works, budgets, rules.
- [`work/types/market_local.md`](work/types/market_local.md): the task, worker rules and output format.
- [`AGENTS.md`](AGENTS.md): for agents that are not Claude Code.
- [`notes/optimization.md`](notes/optimization.md): everything done to cut the cost per issue, and why (useful when adapting the pipeline to another model).
- Progress dashboard: [docs/index.html](https://htmlpreview.github.io/?https://github.com/captgouda24/Newspaper-scans/blob/main/docs/index.html).

Never push to `main`; the queue scripts push your work to the `queue-state` branch. Data storage rules: [`DATA_STORAGE.md`](DATA_STORAGE.md).
