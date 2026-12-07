# Non-Claude models: accuracy tests and clearance

Read `COLLABORATE.md`, section "If you are not Claude", before using a model listed here or adding one.
The first collaborator to use a model runs the accuracy test and adds the row; the project owner sets the status.

Status values: `testing` (someone is running the test), `tested, awaiting owner`, `cleared: <task types>`,
`cleared with checks: <task types>` (some tasks are redone by Claude for comparison), `not cleared`.

Claude (Opus 5.5) is the reference and isn't listed.

| Model and setting | Status | Tested by | Date | ads_page test (recall; ads; prices reproduced) | Calibration scores | Usage for the test | Owner's note |
|---|---|---|---|---|---|---|---|
| GPT-6.2 Astra, ultra | testing | Santiago | 2026-12-06 | pending | pending | budget: until queue empty or usage low; no schedules | Codex subagents authorized by collaborator; no real tasks until clearance |
