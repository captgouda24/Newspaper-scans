# Non-Claude models: accuracy tests and clearance

Read `COLLABORATE.md`, section "If you are not Claude", before using a model listed here or adding one.
The first collaborator to use a model runs the accuracy test and adds the row; the project owner sets the status.
**Local market prices (`market_local`) need no test first:** a non-Claude model works real issues at once, and Claude sessions re-read its first 40 read issues and 1 in 4 after that, blind (`checks/` on this branch; the re-reads are `<id>_R` tasks offered only to Claude, ahead of new issues). Scores: `python3 scripts/models/compare_checks.py` on main. Other task types still need the test and `cleared: <types>` here before the queue lets a non-Claude model claim them.

Status values: `testing` (someone is running the test), `tested, awaiting owner`, `cleared: <task types>`,
`cleared with checks: <task types>` (some tasks are redone by Claude for comparison), `not cleared`.

Claude (Opus 5.5) is the reference and isn't listed.

| Model and setting | Status | Tested by | Date | ads_page test (recall; ads; prices reproduced) | Calibration scores | Usage for the test | Owner's note |
|---|---|---|---|---|---|---|---|
| GPT-6.2 Astra, ultra | tested, awaiting owner | Santiago | 2026-12-06 | recall 36/38 (95%); 54 ads vs 44; prices 35/36 (97%) | Dun FAIL: recall 100%; names 99.29%; trade 99.64%; capital 100%; credit 100%; towns 94.42% (requires 97%) | tokens/meter unavailable; duration in report; no schedules | User confirmed Codex clearance; stopped on Dun calibration failure. No tesseract; LoC OCR town fallback. Report: model_tests/gpt-6.2-astra-ultra-santiago-20261206/REPORT.md |

| GPT-6.2 Sol, xhigh | tested, awaiting owner | naish-nem | 2026-12-07 | — | market_local (13 issues): 178/225 exact (79%), 5 price differences (2%), 42 missed (19%), 43 extra. Local reports 11 vs 11, distant 25 vs 23, 0 invalid. | 6m 19s elapsed | — |
