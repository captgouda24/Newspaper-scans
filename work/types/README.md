# Task types

Each task type has a pinned instruction file here: `<type>.md`. The file gives the exact steps, prompt, output schema and checks. A type opens (its tasks become `ready` in `queue-state:tasks/tasks.csv`) only after its pilot has passed the owner's hand checks.

| Type | What a task is | Status |
|---|---|---|
| `ads_transcribe` | Transcribe price-bearing ad crops from one paper-month into line items | Held: waiting for the 500-ad pilot validation |
| `market_local` | **Top priority.** Local market prices in one small-town issue, pre-located from the OCR | Open (v1, 2026-12-06) |
| `market_tables` | Transcribe every market report (grain, live stock, produce, cotton, gold, securities) in one newspaper issue | Held 2026-12-06: superseded by `market_local` (local prices only) |
| `rail_town` | When the railroad reached one town: dated statements from cropped Poor's Manual / Railroad Gazette paragraphs (`work/types/rail_town.md`) | Open 2026-12-13: claimed a few at a time by the feeder, ahead of market_local |
| `rail_segment` | One page of the Railroad Gazette's annual construction record or a Poor's construction table: segment rows (`work/types/rail_segment.md`) | Open 2026-12-13: as `rail_town` |
| `map_edges` | Extract town-to-town road edges from one georeferenced map tile, or one Blue Book page range (`work/types/map_edges.md`) | Held: pilot done on branch `claude/maps`; waiting for the owner's hand check |
| `freight_tables` | Transcribe one rate table (state × rate period) | Held: being designed on branch `claude/freight-rates` |
| `dun_refbook_pages` | Transcribe a block of 10–20 pages of one Dun Reference Book edition | Held: being designed on branch `claude/dun` |
| `sanborn_sheets` | Extract buildings from one Sanborn town-edition or a block of about 10 sheets | Held: being designed on branch `claude/sanborn` |
| `stat_table` | Transcribe one printed statistical table page (county surplus shipments, station shipments, CBOT receipts by railroad, county crop tables, dealer directories, terminal prices) into long-format cells checked against the printed totals (`work/types/stat_table.md`) | Held: sources to be seeded on queue-state after merge (`notes/table_queue.md`); calibration set `work/gold/stat_table/` |
| `news_items` | Transcribe the dateline news items (elevator built, bought, sold, burned ...) of one Grain Dealers' Journal page, Iowa, Kansas and Nebraska first (`work/types/news_items.md`) | Held: as `stat_table` |
| `bluebook_routes` | The routes on 5-8 pages of an Automobile Blue Book / Goodrich route book: totals, surface, running miles town by town (`work/types/bluebook_routes.md`). Images from archive.org, never LoC | Open 2026-12-14: the feeder's fallback work for Claude lanes when no market_local issue can be prepared (LoC failing, no work); calibration set `work/gold/bluebook_routes/` |
| `coop_cards` | 12 farmers' co-operative record cards from NARA microfilm T947 (one card per co-op: name, town, county, state, line, year organized / incorporated / out of business and cause, members and sales by year; `work/types/coop_cards.md`). Images on Hugging Face, never LoC | Open 2026-12-17: the feeder's fallback work, after bluebook_routes; calibration set `work/gold/coop_cards/` |
