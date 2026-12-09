# Larger minimum crops, a second MORE round, the headnote-columns rule (2026-12-09)

One combined change to the single-shot reader:
- the crop fix of notes/crop_errors.md (claude/hand-grade);
- the headnote rule of notes/headnote_columns.md (claude/headnote-columns).

It was tested on the 80-issue gold set of notes/cost_levers_test.md (claude/cost-accuracy, the same harness and
scorer) and passed the owner's gate.

## What changed

1. **`prefetch_zooms.plan`: minimum crop.**
   - A region narrower than `MIN_W` = 0.17 of the page is widened to 0.17 about its centre (then padded 0.01).
   - When a region's zooms stop short of `MIN_BELOW` = 0.40 below its top, a separate **continuation zoom** covers
     the rest. It overlaps the zoom above by 0.03.
   - Zooms of the same column already on the page count as coverage, so stacked regions get no duplicates.
   - A heading-only region gets its table this way too.
   - Gold set: zoom area 0.172 → 0.209 page per issue, images 2.26 → 3.10.
   - **Not a taller zoom.** The first version stretched each zoom to 0.40 below the region's top, as
     crop_errors.md proposed. It failed the gate, by −3.1 points:
     - zooms are saved at most 2,000 px on the long side (`fetch_page_tiles.MAX_PX`; 39 of 42 fetched zooms were
       at that cap), so a zoom 0.5 of the page tall has less resolution per line;
     - readers wrote "image low resolution … omitted" and skipped rows (Ashtabula 1880, Grand Rapids 1882,
       Wichita 1886);
     - stacked regions each stretched gave overlapping near-duplicate images (Napoleon 1895).
2. **`single_reader.read_single`: `MORE_ROUNDS` = 2.**
   - A re-read that still says a report is cut off gets one more enlargement. No third.
   - It also stops when the enlarged zooms cannot grow (page edge).
   - The record has `more_rounds`.
3. **Reader rule 8** (work/types/market_local.md and the matching bullet in `prefetch_zooms.RULES_BASE`), worded as
   the owner gave it: a headnote that says what the columns mean → one row per column with side buying/selling and
   the note's words in `section`; "a@b" or "a / b" that the note calls two columns is two rows, not a range.
   - `RULES_VERSION` text extended. The schema stays `market_local/v2`: the output shape is unchanged.
   - Worker rule 1 now mentions the minimum crop.
4. **`price_side.py`:** a **buying-column** row (`price_side_source` column) gets level `wholesale`, confidence low,
   and is out of `analysis_default` when either holds:
   - its commodity or grade says City, "S. C." or sugar cured: new flag `city_packed_buy`;
   - it is a store good: the existing `store_good_buy` flag.

   A plain "Hams" bought stays farmgate. Tests are in test_price_side.py.
5. **onboarding_smoke fixes:**
   - The sandbox now takes "main" from `origin/main`. A worktree's local `main` was days stale, which is why
     `self_update.py` was "missing". `SMOKE_MAIN_REF=HEAD` tests a branch before it is merged.
   - `scripts/maps/26_market_access.py` and `27_queue_clason_shards.py` default to `work/` paths instead of a
     scratchpad. Both still take `DH_ALLYEARS` / `OCR_DIR`.

## Gate (80 issues, 1,986 target rows, 1,300 cells; production = cost_levers_test.md's 5 runs)

Gate: mean accuracy ≥ 94.99 − 0.5 = **94.49**, and mean cells lost ≤ 51.8 + 10.3 (production's SD) = **62.1**.

| arm | runs | accuracy per run (%) | mean | cells lost per run | mean | digits differ / rows missed | MORE re-reads (2nd rounds) | $/issue | verdict |
|---|---|---|---|---|---|---|---|---|---|
| production | 5 | 95.92, 93.86, 94.86, 95.42, 94.91 | 94.99 | 37, 64, 54, 47, 57 | 51.8 | 36.8 / 62.6 | 12.6 | 0.0293 | - |
| **adopted: continuation zooms + rule + 2 rounds** | 3 | 95.37, 95.12, 96.88 | **95.79** | 38, 48, 28 | **38.0** | 38.3 / **45.3** | 4.0 (1.3) | **0.0313** (+7%) | **pass** |
| first try: stretched zooms + rule + 2 rounds | 3 | 93.30, 90.58, 91.79 | 91.89 | 50, 69, 67 | 62.0 | 57.0 / 104.0 | 5.3 (0.3) | 0.0285 | fail |
| ablation: stretched zooms, old rule, 2 rounds | 2 | 94.51, 92.20 | 93.36 | 43, 64 | 53.5 | 53.0 / 79.0 | 3.0 (0.5) | 0.0283 | (fail) |
| ablation: old zooms + rule + 2 rounds | 2 | 97.03, 95.07 | 96.05 | 26, 36 | 31.0 | 35.5 / 43.0 | 13.5 (1.5) | 0.0326 | (pass) |

- **Adopted arm against production:**
  - paired Δ +0.79 points (95% CI −1.26 to +2.93);
  - missed rows 45.3 against 62.6 per run; digits differ unchanged (38.3 against 36.8).
- **Largest gains** (matched rows per run):
  - Alma 1889: +10.6 (29 of 29 in 2 of 3 runs);
  - Napoleon 1884: +6.9;
  - Lexington 1884: +6.3;
  - sn85038161 1913-07-17: +5.8;
  - Wichita 1905: +3.6 (6 of 6 in every run).
- **Largest loss:** Napoleon 1895, −12.1 (one run lost 32 rows to a field-misalignment slip, the noise source in
  cost_levers_test.md).
- **Tokens per issue:** input (uncached) 6,940 against 5,880; output 1,698 against 1,724; thinking 547 against 569.
  The cost is +$0.002 per issue (+7%).
- **The old-zoom ablation (rule + 2 rounds alone) scored as well, at about the same cost.** On these 80 issues,
  production's MORE re-reads already recover much of what the crops miss (13.5 re-reads per run there, against 4.0
  with the continuation zooms).
  - The two arms are within noise of each other.
  - The continuation zooms win on the issues that MORE cannot fix: Wichita 1905, where no reader asks for more.
  - They also need fewer re-reads.
- The ablations ran 2 runs each, to locate the first try's loss. They are not gates.

## Spot check: the 5 headnote issues, read with the final code

| issue | stored reading | new reading | fixed? |
|---|---|---|---|
| Lexington 1885-04-18 | 51 rows, all unspecified | 51 rows: 22 buying ("Merchants paying"), 29 selling ("Retail" / "Merchants selling"); price_side 21 buy farmgate, 29 sell retail, 1 city_packed_buy | yes |
| Lexington 1887-06-18 | 51 rows, all unspecified | 51 rows: 22 buying "Merchants paying", 29 selling "Retail" | yes |
| Emporia 1871-05-05 | 46 rows, "35 / 40" merged | 38 rows, 18 buying / 17 selling; 13 store goods in the buying (jobbing) column → buy wholesale, out of analysis_default; 15 rows still a pair in one row; the reader omitted small print | partly |
| Lexington 1876-05-27 | 34 rows, "10@20" as ranges | 88 rows (the continuation zoom shows the whole report); still unspecified, 35 "a@b" pairs kept as ranges | no |
| Lexington 1887-01-22 | 48 rows, unspecified | 29 rows, ranges; the headnote is hidden by a pasted scrap and the reader says so | no (cannot be: nothing printed) |

So the rule works where the headnote is legible and set as prose (1885, 1887-06). The 1876 layout, where the
headnote is set as part of the table head and figures are printed "10@20", still reads as ranges.

## Re-reads (not requeued: the owner decides)

`data/markets/rescreen/requeue_crop.txt`, made by `scripts/experiments/crop_requeue_list.py` from queue-state at
0be73bcfb6. It is not read by scripts/queue.py.
- Method: crop_errors.md's survey (each non-distant report with rows, is its box ≥ 90% inside the zooms the reader
  got), applied to the single-shot readings.
- **The list: 561 + the 5 headnote issues = 566 readings, about $18 at $0.0313.**
  - 11,274 single-shot readings, 1,444 of them rescue `_R` re-reads.
  - 7,324 of them have a non-distant report.
  - 561 (7.7%) have a report < 90% inside the old zooms and more inside the new ones.
- An `edge` signal can be added with `--edge`: 1,020 more readings with a report at an old zoom's edge that the new
  zoom passes. With them the list is 1,521 readings, about $48.
  - A single-shot reader's box ends where its zoom ends, so cut reports often look 100% inside.
  - But most reports at an edge simply fill their zoom, so this is the weaker signal.

## Spend

| part | $ |
|---|---|
| first try (stretched zooms), 3 runs × 80 | 6.84 |
| ablation, stretched zooms and old rule, 2 runs | 4.53 |
| ablation, old zooms + rule, 2 runs | 5.22 |
| adopted arm, 3 runs | 7.51 |
| spot checks (5 issues, twice) | 0.33 |
| **total** | **≈ 24.4** |

## Reproduce
```
export COST_LEVERS_DIR=<scratch>   # with readings/ from cost_levers.py prep
python3 scripts/experiments/crop_headnote_test.py prep | run 1 | run 2 | run 3 | score | table | spot
CROP=old / RULE=old / MORE_ROUNDS=1 select the ablations (each in its own COST_LEVERS_DIR, CROP_OUT=<file>)
python3 scripts/experiments/crop_requeue_list.py --write [--edge]
```
Results:
- `output/cost_tests/crop_headnote_results.json` (adopted arm);
- `crop_headnote_stretched_results.json`;
- `crop_headnote_stretched_oldrule_results.json`;
- `crop_headnote_oldcrops_results.json`.

The production runs are in `cost_levers_results.json`, brought over from claude/cost-accuracy with `cost_levers.py`
and its ids file (unchanged copies).

## Requeue of the old-crop readings (2026-12-09, owner approved)

- Lists: `data/markets/rescreen/requeue_crop.txt` (571: cut + headnote) and `requeue_crop_edge.txt` (821: edge),
  made by `scripts/markets/crop_requeue.py lists` (see data/MANIFEST.md). Not requeued: 239 readings that are
  themselves rescue re-reads (`<id>_R`; no id for a third reading), 70 issues with a finished second reading (Opus
  lean checks), 34 readings already made on the fixed code; at queue time also issues whose `<id>_R` was already a
  task, claimed or done.
- Queued by `crop_requeue.py queue` as rescue re-reads (`<id>_R`, `"reread": "rescue"`): the Sonnet single shot on
  the current code (new crops, second MORE round, rule 8), never an accuracy check. Codex volunteers take no `_R`
  (queue.py `no_rereads`), so Claude volunteers read them.
- Panel: `commodities.superseding_rereads` makes a rescue re-read the issue's reading and labels the first reading
  `superseded` (left out like a check reading), so no issue is counted twice. An empty rescue re-read never
  replaces a first reading that has rows. This also applies to the earlier failed-screen and reopen rescues, which
  until now never reached the panel (every `_R` was treated as a check).
