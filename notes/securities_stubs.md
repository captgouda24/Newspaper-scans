# Securities stubs in market_local (2026-12-14)

The owner wants to know **where** stock, bond and money tables are printed, at about zero cost. Transcribing them
is not wanted in this task (`market_tables` transcribes securities where that task runs). Until now a market_local
reader skipped them silently (worker rule 2), so nothing recorded that a paper printed one.

## The rule (work/types/market_local.md, rule 5a)

A stock, bond or money table seen in a region the reader is already reading is noted as a stub, like a wire report
of a big exchange (rule 5), but with its own mark:

```
{"page_seq": 6, "bbox": [...], "distant": false, "report_type": "securities",
 "heading": "STOCKS AND BONDS", "market_place": "New York", "rows": []}
```

- **What counts:** a "Stock Exchange" or "Stocks and Bonds" list, local bank or company stocks, government bonds,
  bid / asked lists, and also the money items: the gold premium, exchange and discount rates (what `market_tables.md`
  calls `securities` and `money_gold_exchange`). They are one kind here because the two are usually printed in one
  table, and splitting them would cost reader attention for no use: we only want the location. Commodity futures
  ("May wheat") are not securities: rule 5 applies to them as before.
- **From any town**, New York included. A securities table is never also marked `distant` (the repair clears it).
- **Mixed tables:** the commodity part is transcribed as usual; the securities part is its own stub.
- **No extra cost:** no zoom, no overview, no fetch just for a securities table; if it is cut off, the box of what
  is visible.
- **Field name:** `report_type: "securities"`, the same key and value as `market_tables` (so a filter on
  `report_type == "securities"` works on both tasks). The key is left out on every other report. In the compact
  TSV form the R line's kind is `S` (beside `M` and `W`); no row lines follow it.
- **Schema stays `market_local/v2`:** commodity rows are unchanged, so readings before and after stay comparable.
  `prefetch_zooms.RULES_VERSION` records the change ("2026-12-14: securities tables noted as stubs").

## What the code does with it

| Where | What |
|---|---|
| `scripts/markets/compact_tsv.py` | SPEC: kind `M, W or S`; `parse` gives `report_type: "securities"` for S; helpers `is_securities`, `noted_only`, `kind_letter`; `repair` spells the kind one way (`money_gold_exchange`, `bonds`, `stocks` ... -> `securities`, exact names only, never a prefix: `stock_yards` stays a market report), clears `distant` on a stub, and drops a `report_type` of any other value. Rows on a stub are **not** dropped: a stub with rows may be a commodity table marked S by mistake, so validation sends it back. |
| `scripts/markets/prefetch_zooms.py` | Rule and JSON example in the reader prompt (every reader prompt is built from `RULES_BASE` + `SPEC` / `OUTPUT_JSON`: feeder, lanes, single shot, Codex); `RULES_VERSION` bumped |
| `scripts/markets/validate_local.py` (used by `feeder.py finish`) | Stubs pass with no rows; a stub with rows, a stub marked distant, or another `report_type` value fails with a FIX message. OK line adds "N securities tables noted" |
| `scripts/markets/single_reader.py` | `check` accepts S lines and rejects rows under them; `to_tsv` writes S back |
| `scripts/queue.py` `_facts_of`, frequency check | A stub is neither a local nor a distant report: it never opens a decade, never counts as "printed distant markets" (extra screen runs) and never counts in "issues with a local report" |
| `scripts/markets/commodities.py` (`iter_rows`, `_local_rows`), `price_side.py`, `scripts/dataset/build.py` `issue_facts`, `feeder.py` (rows count, usual pages), `dead_decades.py`, `fullcheck.py` | Stubs skipped: never in the price panel (even if a stub carried rows) and never counted as a market report |
| `feeder.py finish` | Nothing new: `place_and_repair` runs the repair above and resolves each report's place, stubs included, so a stub keeps its resolved `place` (town, state, miles, tier): the location wanted |

Tests: `scripts/tests/test_securities_stubs.py` (8 tests); `test_all_markets.py` updated for the new SPEC wording.

## Can past stock tables be found retroactively? (read-only look, 2026-12-14)

**What is kept.** For every finished issue, the queue stores the reader's `issue.json` and the issue's
`regions.json` (branch `queue-state`, `results/market_local/<task id>/`, older ones in `archive/results/market_local/*.jsonl.gz`).
`regions.json` holds each region the OCR screen flagged: page, box, and `ocr_hint`, the **first 160 characters** of
that region's OCR text (plus the regions the distant filter dropped, `distant_filter.dropped`, with their hints).
The same regions exist for the whole Chronicling America corpus in the bulk pre-location files
(`data/markets/bulk_regions/<batch>.jsonl.gz` on main, HF `market_local/bulk_regions/`): 2,100,868 issues,
1,785,846 flagged regions. The full page OCR is **not** kept (the LoC OCR archives were deleted after
pre-location), but it is public and can be fetched again from LoC.

**A cheap search of the hints.** A regex for securities headings and wording ("stock exchange" but not "live stock
exchange", "stocks and bonds", "bank stock", "securities", "government bonds", "U. S. 4s", bid ... asked, "money
market", "gold opened/closed/premium", "call loans", "Wall street") over every hint in the repo copy took one
minute: **10,142 regions in 9,907 issues** (0.47% of issues, 0.57% of flagged regions). A look at 25 hits: about
half are real quotation tables or market columns ("Quotations on the stock exchange closed as follows: Atchison...",
"Par Bid Asked", "General Market. Gold opened at..."); the rest is financial prose ("American securities in London
were dull") or commodity bid/asked lines (spelter, cotton).

**What that means.**
- The hints can locate past securities tables only where the OCR screen flagged a region at all, i.e. where the
  table sits in or next to a commodity market column (the screen looks for produce words and figures). A
  stand-alone stock table is mostly never flagged, so neither the hints nor the readers have seen it. Even then
  only a heading in the region's first 160 characters is seen.
- So a retroactive pass over the stored hints would give a few thousand probable securities locations (page and
  region box, not the table's own box) for free, but it is a biased, incomplete sample: good to tell which papers
  printed money and stock news next to their markets, not to map all stock tables.
- A complete retroactive census would need the full page OCR again: re-download the LoC OCR archives batch by
  batch (each is deleted after use; disk rules apply) and search every text block for securities headings, keeping
  heading, page and block box. Equivalent cost to the bulk pre-location run (no model cost; days of downloads).
  Not run; the owner's decision.
- Going forward, rule 5a records stubs only in regions readers already open, so it has the same blind spot as the
  hints (stand-alone tables on unflagged pages stay unseen), but with a heading, a checked box and a resolved place.

## What must happen for the rule to go live

- Readers build their prompt from the code **on disk**: `feeder.py next` writes each issue's prompt with
  `prefetch_zooms.reader_prompt`, `lanes.py` reloads `prefetch_zooms` for each lane, and the single-shot reader uses
  `prefetch_zooms.RULES_BASE` + `compact_tsv.SPEC`. The worker-rule text in `work/types/market_local.md` is read
  directly only by the fallback prompts (no images pre-fetched; agent lanes).
- Everyone runs **main**: `queue.py claim` pulls main before each claim (`update_main`), and a checkout whose
  pipeline files (`scripts/`, `work/types/`, ...) differ from main is refused work (`queue.code_changes`). Long-running
  feeders and lanes check every 10 minutes whether main moved in pipeline paths and restart themselves on the new
  code (`scripts/self_update.py`), handing their prepared issues over. There is no pinned commit.
- So: **merging this branch into main is the whole switch** (the owner's decision). Within about 10 minutes plus
  the issues in flight, every running reader uses the new rule. `scripts/reader_settings.json`
  `instructions_version` stays `market_local/v2` (the schema did not change); it only labels the logs.
- Readings made before the merge have no stubs: a securities count by paper should start from the merge date (or
  from `RULES_VERSION` logged with each run).
