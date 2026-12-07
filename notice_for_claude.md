CURRENT INSTRUCTIONS (2026-12-07 02:00 UTC). These replace every earlier notice.

THE WORK: LOCAL MARKET PRICES (task type market_local, prefix ML_). One task is one issue of a small-town paper. Find the local market report, if any, and transcribe its prices. Follow work/types/market_local.md on main. Dun and ads come later: don't pick them unless the owner asks.

HOW, IN A CLAUDE CODE SESSION: use the feeder (work/types/market_local.md, "Steps"). Start `python3 scripts/markets/feeder.py run --who "<name>" --budget <points or window>` in the background. Then loop: `feeder.py next` (start every reader it prints, all in one turn, as scan-worker subagents) and `feeder.py finish <id>` as each returns. Restart your feeder after pulling main to get the newest code.

HOW, FROM A TERMINAL (fastest, no prompts): `python3 scripts/lanes.py --who "<name>" --engine claude --lanes 20`.

CODEX / OPENAI AND GEMINI: follow AGENTS.md on main.
- Codex: `scripts/lanes.py --engine codex`, or `feeder.py solo` inside one chat.
- OpenAI models must be GPT-6.1 Sol at medium; the queue refuses others.
- No test first for market_local: Claude re-reads a share of your issues to check the model.

CLAUDE SESSIONS: you may get `<id>_R` market_local tasks first. They are blind re-reads of issues a non-Claude model read. Do them like any issue, and don't look at the first reading.

AUTOMATIC: the monthly sample (one issue per paper per month, since 2026-12-07; the queue offers only those), the paper screen (a sample of each paper-decade first; the rest of a decade only if it prints local markets), finishing empty issues, the usual-pages filter, and bulk OCR pre-location. Nothing to do on your side.
