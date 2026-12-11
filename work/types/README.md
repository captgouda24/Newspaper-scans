# Task types

Each task type has a pinned instruction file here: `<type>.md`. The file gives the exact steps, prompt, output schema and checks. A type opens (its tasks become `ready` in `queue-state:tasks/tasks.csv`) only after its pilot has passed the owner's hand checks.

| Type | What a task is | Status |
|---|---|---|
| `ads_transcribe` | Transcribe price-bearing ad crops from one paper-month into line items | Held: waiting for the 500-ad pilot validation |
| `market_local` | **Top priority.** Local market prices in one small-town issue, pre-located from the OCR | Open (v1, 2026-12-06) |
| `market_tables` | Transcribe every market report (grain, live stock, produce, cotton, gold, securities) in one newspaper issue | Held 2026-12-06: superseded by `market_local` (local prices only) |
| `map_edges` | Extract town-to-town road edges from one georeferenced map tile, or one Blue Book page range (`work/types/map_edges.md`) | Held: pilot done on branch `claude/maps`; waiting for the owner's hand check |
| `freight_tables` | Transcribe one rate table (state × rate period) | Held: being designed on branch `claude/freight-rates` |
| `dun_refbook_pages` | Transcribe a block of 10–20 pages of one Dun Reference Book edition | Not offered in the main queue (owner, 2026-12-11): read by a collaborator with local OCR models on GPUs; tasks and done records kept |
| `sanborn_sheets` | Extract buildings from one Sanborn town-edition or a block of about 10 sheets | Held: being designed on branch `claude/sanborn` |
