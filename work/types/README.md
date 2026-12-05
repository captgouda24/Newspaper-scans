# Task types

Each task type has a pinned instruction file here: `<type>.md`. The file gives the exact steps, prompt, output schema and checks. A type opens (its tasks become `ready` in `queue-state:tasks/tasks.csv`) only after its pilot has passed the owner's hand checks.

| Type | What a task is | Status |
|---|---|---|
| `ads_transcribe` | Transcribe price-bearing ad crops from one paper-month into line items | Held: waiting for the 500-ad pilot validation |
| `market_tables` | Extract local-markets price tables from one paper-year | Held: waiting for the pilot |
| `map_edges` | Extract town-to-town edges from one georeferenced map sheet | Held: being designed on branch `claude/maps` |
| `freight_tables` | Transcribe one rate table (state × rate period) | Held: being designed on branch `claude/freight-rates` |
| `dun_refbook_pages` | Transcribe all firm lines from 2 LoC images (4 printed pages) of one Dun Reference Book edition | Held: draft on branch `claude/dun`, waiting for the owner's hand-check and the Iowa 1910 pilot |
