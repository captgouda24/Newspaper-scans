# market_local: "combined" reader, production code, 13-issue reference test (2026-12-07)

Readers: headless `claude -p` (Opus 5.5, effort medium) with exactly the flags `scripts/lanes.py` gives Claude lanes
(replaced short system prompt, tools Read/Write/Bash, no setting sources/MCP/slash commands, `--settings
.claude/settings.json --permission-mode dontAsk`, `FORCE_PROMPT_CACHING_5M=1`), one issue per call, the prompt from
`python3 scripts/models/market_local_test.py prepare --compact --tsv` (pre-fetched zooms at 75%, compact TSV output).
`<id>.tsv` is what the reader wrote; `<id>.json` the market_local/v1 file `compact_tsv.py` made of it.

Result (`score.txt`): 212 of 225 reference rows matched exactly, 8 differ, 5 missed, 5 extra, 0 invalid files;
distant reports 21 of 23. Usage (`usage.txt`): $0.072 per issue, 3.6 API turns per issue, 0 permission denials.
Earlier runs on the same issues: before the change $0.146-0.153 with 206/211 matched
(`output/cost_tests/reader_variants.md`).
