# Non-Claude models: accuracy tests and clearance

Read `COLLABORATE.md`, section "If you are not Claude", before using a model listed here or adding one.
The first collaborator to use a model runs the accuracy test and adds the row; the project owner sets the status.
**Every model also needs the local market test** (`python3 scripts/models/market_local_test.py prepare`, then `score`; see AGENTS.md) before it may claim `market_local`. The queue refuses claims from a non-Claude model until its status here reads `cleared: <task types>` for that type.

Status values: `testing` (someone is running the test), `tested, awaiting owner`, `cleared: <task types>`,
`cleared with checks: <task types>` (some tasks are redone by Claude for comparison), `not cleared`.

Claude (Opus 5.5) is the reference and isn't listed.

| Model and setting | Status | Tested by | Date | ads_page test (recall; ads; prices reproduced) | Calibration scores | Usage for the test | Owner's note |
|---|---|---|---|---|---|---|---|
| GPT-6.2 Astra, ultra | tested, awaiting owner | Santiago | 2026-12-06 | recall 36/38 (95%); 54 ads vs 44; prices 35/36 (97%) | Dun FAIL: recall 100%; names 99.29%; trade 99.64%; capital 100%; credit 100%; towns 94.42% (requires 97%) | tokens/meter unavailable; duration in report; no schedules | User confirmed Codex clearance; stopped on Dun calibration failure. No tesseract; LoC OCR town fallback. Report: model_tests/gpt-6.2-astra-ultra-santiago-20261206/REPORT.md |
