# All markets, and Sonnet single-shot readers (2026-12-09)

Branch `claude/all-markets`. Two owner decisions, implemented together because they change the same reader prompt:

1. **Every market report is transcribed**, each with its market place as printed. The local/distant split existed only
   to avoid transcribing the same Chicago and New York wire figures thousands of times. Regional markets printed in a
   paper (St. Joseph in the White Cloud, Kan. paper, Toledo for Perrysburg, Wichita for Dodge City, Cleveland for
   Painesville) are wanted, as that place's prices. Only **wire reports of the big exchanges** are skipped.
2. **Claude reader lanes use Sonnet single-shot** ("I believe we totally need to push the Sonnet change. This is
   huge."): one call per issue, every pre-fetched crop in one message, no tools, effort medium, with one automatic
   retry on an invalid reply. Gate: see "Gate" below.

## What changed

### Reader rules (instructions version market_local/v2)
- `scripts/markets/prefetch_zooms.py` `RULES_BASE` (used by the feeder's prompts, `lanes.py`, the single-shot reader
  and the desk), `work/types/market_local.md` (Worker rules 3 and 5, Output), `scripts/markets/compact_tsv.py` `SPEC`.
- The rule, as readers see it:
  - TRANSCRIBE EVERY MARKET REPORT, from whatever town. Do not judge whether a market is local.
  - `market_place` = the town as printed, with any printed state; empty if none is named.
  - A table with one price column per town is one report per column, and every column is transcribed.
  - ONLY EXCEPTION: wire reports of Chicago, New York, Boston, Philadelphia, Baltimore, Buffalo, Cleveland, Toledo
    (Ohio), Detroit, Cincinnati, St. Louis, Milwaukee, Minneapolis, Duluth, Kansas City, Omaha, New Orleans, Liverpool,
    London or any other foreign market (their stock yards too) are noted only (heading, place, box, no rows).
  - They are transcribed in full when:
    - they are a column of a table that also has a column for a town not on the list (White Cloud | St. Joseph |
      St. Louis: all three); or
    - the paper is printed within 50 miles of the city.
- **Near cities are computed, not judged.** The ISSUE block of every prompt now starts with
  `PAPER printed in: <town>, <state>` and, when one of the listed exchanges lies within 50 miles of the paper
  (`market_place_lookup.near_wire`, LoC title coordinates), a line naming it. Example for Ravenna:
  `NEAR THIS PAPER (not wire for it: transcribe their reports in full): Cleveland (33 mi)`.
  This is how Toledo stays in for Perrysburg (8 mi) and Cleveland for Painesville (28 mi) and Ravenna (33 mi), while
  Cleveland for Ashland (54 mi) is skipped.
- **Why these exchanges.** This is the owner's list. Cleveland and Toledo are on it because Ohio papers reprint their
  wire reports everywhere; the 50-mile rule keeps them for their own hinterland.
  - St. Joseph, Peoria, Indianapolis, Louisville, Pittsburgh, St. Paul, Denver and the other tier-A cities of
    `data/market_cities.csv` are not on the list, so they are transcribed wherever printed. Deduplication in the panel
    makes repeats cheap to store, but not to read: see "Open questions".
- **Output flag.** `"distant": true` now means only "a wire report of the list, noted without rows". In the TSV the
  third field is `M` (transcribed) or `W` (wire, noted). v1's `L`/`D` are still read.
- **Version.**
  - Schema `market_local/v2` (compact_tsv.SCHEMA, the seeded issue.json in prelocate.py and feeder.py, the JSON
    example).
  - `prefetch_zooms.RULES_VERSION`; `market_local.md` Version v2.
  - All machines switch together when main changes: `queue.py claim` pulls main before every claim, and the feeder's
    `next` builds every prompt in a fresh process.
  - `lanes.py` now reloads `prefetch_zooms` for every new lane, so a long lanes.py run picks up new rules with its
    next lane. Single-shot lanes are fresh processes anyway.
  - v1 readings stay as they are. In them, only local reports have rows.

### Market places on every report and row
- `scripts/markets/market_place_lookup.py` (prototype from claude/adjudicate-cheap, extended):
  - `resolve(market_place, lccn, heading)` → place, state, lat, lon, miles from the paper, `terminal`, and a **tier**:
    - **home**: the paper's own town, or no town printed;
    - **nearby**: any place within 50 miles, terminal cities included (St. Joseph for White Cloud, 28 mi);
    - **regional**: farther, and not a terminal market (Wichita for Dodge City, 146 mi);
    - **terminal**: a tier-A or foreign market farther than 50 miles (the St. Louis column of the White Cloud
      table);
    - **unknown**: a name the gazetteer lacks (Orford, Iowa). It keeps its printed name and no coordinates.
  - `annotate()` adds this as `place` to every report.
- `feeder.py finish` runs `place_and_repair()` before validating: the format repair below, then `annotate`, so the
  stored reading keeps the resolved place. It never fails a finish. The panel re-resolves anyway, because the lookup
  will improve.
- **Panel** (`scripts/markets/commodities.py`):
  - Every flattened row carries `schema`, `place_key` (e.g. `Saint Joseph, MO`; unplaced names stay per paper:
    `? Orford [sn87058333]`), `place_tier`, `place_miles`, `place_lat/lon` and `place_terminal`.
  - New `commodities.py panel` writes `output/market_local/panel.csv.gz`, one row per quote of a market PLACE, keyed by
    place, date, product, grade, side, unit and price.
  - Identical quotes of the same place and date printed by several papers merge into one row (`n_papers`, `papers`,
    `issues`, `min_miles`).
  - Check readings (_R) are left out; the first reading stands for the issue.

### Format and zoom fixes (adjudication tests + effort-routing findings)
- **Zoom padding 0.06 -> 0.10 above AND below a region** (`prefetch_zooms.PAD_UP`, `PAD_Y`; `spots.py` follows).
  - Ravenna's region started at y = 0.817 and its report at 0.740. With 0.06 the zoom began at 0.757 and cut 5 rows
    off for every single-shot reader. With 0.10 it begins at 0.717.
  - Below: in the gate, New Lexington's last 7 rows lay under the 0.06 margin (Hillsboro's table top is the same
    miss above).
- **Small gaps between zooms on a page are bridged** (`prefetch_zooms.plan`, the Canton gap from effort-routing):
  - two zooms of a page whose padded boxes are less than 0.08 apart (and overlap horizontally) are merged when the
    union is at most 0.5 of the page tall;
  - otherwise one extra zoom covers the gap.
- **bbox repair before the validator** (`compact_tsv.parse` / `compact_tsv.repair`, also applied to JSON readings in
  `feeder.py finish`). It handles:
  - a bbox written as four TAB fields (Sonnet's Delaware failure), which are joined;
  - swapped corners;
  - percentages;
  - numbers as strings;
  - values a hair outside 0-1.
  Anything else still goes to the validator, which asks for a fix.
- **TAB realignment** (`compact_tsv.fix_row`, ported from effort-routing's `local_tsv_fix`): a price row with a
  missing or extra TAB is realigned when the fields can be told apart (price-looking field, unit, side).
- **The page must be one of the pages shown** (`compact_tsv.repair_pages`, and a rule in `single_reader.check`).
  - Sonnet writes the IMAGE number as `page_seq` in 17-46% of reports (effort-routing; 8-16 of 30 here).
  - The repair maps the report to the page whose zoom box holds its bbox centre.
  - A page that still is not shown is sent back with the retry.
- **Large zooms are tiled** (`prefetch_zooms.TILE_MAX` 0.5): see Gate 2.
- **Cut-off reports are enlarged** (single-shot only: `MORE` lines and cut-off notes; one re-read): see Gate 2.
- **Rows printed without a price are dropped** before validation (`compact_tsv.PRICE_MARK`): see Gate 2.
- **Keying does not depend on tight boxes.** The panel keys rows by place, date, product, grade, side, unit and
  price. The bbox is kept only for checking and finding the report again. Page repair uses the box centre only, and
  the padded zoom boxes are wide enough for a loose box.

### Sonnet single-shot lanes
- `scripts/markets/single_reader.py`, started by `lanes.py` for `--engine claude` (new `--reader single`, the
  default). For each issue it:
  1. calls `feeder.py next --one`;
  2. makes ONE `claude -p` call: Sonnet, effort medium, no tools, a neutral working directory, every pre-fetched
     image in one message, with the v2 rules, the compact output format and the ISSUE block (paper, near cities,
     image list);
  3. checks the reply as `finish` would (parse + bbox/TAB/page repair + `validate_local.py`'s checks), plus
     "every report's page is one of the pages shown". A reply that asks for MORE of an image, or says a report is
     cut off where its box meets a zoom's edge, is read once more with that zoom enlarged. An invalid reply is sent
     back once with the list of problems;
  4. writes `issue.tsv` and runs `feeder.py finish --tokens N`.
- **Where Opus stays** (the Opus lean agent reader, the flags of the old Claude lane):
  - **check readings** (`_R`, the Claude re-reads that clear other models). Production read them with Opus lanes
    until now, so model clearance stays measured against Opus;
  - issues whose zooms could not be pre-fetched (the reader must fetch its own);
  - replies still invalid after the retry, and a `finish` that says FIX NEEDED.
- `--reader lean` keeps the old Opus agent lanes. Codex lanes are unchanged: same agent loop, with the v2 rules in
  JSON form. `test_lanes_caps.py` runs the agent lanes (`--reader lean`).

### Not changed here: the pre-location distant filter
`claude/local-override` owns `scripts/markets/distant_filter.py` and its feeder hook. Under this decision it should
become, once local-override is merged:
- **Drop a region only when it is a pure wire report of an exchange on the reader's list** (WIRE in
  `market_place_lookup.py`: the core list plus Boston, Philadelphia, Baltimore, Cleveland, Duluth, New Orleans,
  London), and the city is more than 50 miles from the paper (`near_wire`, which replaces the hand-made NEAR table).
- **Never drop**:
  - regional or other-town reports (St. Joseph, Peoria, Wichita, Indianapolis... are NOT wire cities now: take
    `st joseph`, `peoria`, `indianapolis`, `louisville`, `pittsburg`, `denver`, `st paul`, `elgin`, `san francisco`
    off EXTENDED, or keep using `core`);
  - **comparison tables**: a region whose text names a wire city AND another town (a column header line with two or
    more place names, or the paper's own town) is kept, as the local override already does for a local cue;
  - a region naming a wire city that is within 50 miles of the paper.
- **The Haiku page screen** (`haiku_screen.py`, also touched by local-override) has the same issue. A page it calls
  "distant" loses its regions. Its prompt should call a page DISTANT only when its only market reports are
  telegraphed reports of the wire list, and LOCAL (keep) for any other town's or city's market. Until then, regional
  reports on pages with no local report can be lost before a reader sees them.
- **The screen's era logic** (`queue.py` `_has_local` / `_has_distant`) reads `distant` flags. Under v2, a report with
  rows opens a paper-decade even when it is regional (wanted). Wire-only papers still count as "prints markets".

## Tests

### 13-issue test (1870), adjudicated reference
- Harness: `scripts/experiments/all_markets_test.py`. Reference: `output/cost_tests/adjudicated_reference.json`,
  exported from the adjudication on claude/adjudicate-cheap. Results: `output/cost_tests/all_markets_results.json`.
- Scoring is no_local_call.py's: label splits are forgiven, and an invalid file scores 0. **Canonical** also accepts
  the same digits under another separator or spacing (`1 05@1 10` for `1 05 to 1 10`; `[4]` for 4). Rows of places
  outside the reference's local reports are counted separately and not penalised.

| reader (v2 rules; runs 1-3: padding 0.10 above / 0.06 below; run 4: final zooms) | matched /225, canonical | strict | lumber in /247 (canonical) | differ / missed / extra | invalid | retries | St. Joseph rows (20, nearby) | new rows outside the reference | wire reports noted | $/issue |
|---|---|---|---|---|---|---|---|---|---|---|
| Opus lean (production lane flags) | **219** | 218 | 219 | 6 / 0 / 0 | 0 | - | 20/20 | 40: St. Louis table column 20, Cleveland for Ravenna 20 | 21 | 0.078 |
| Sonnet single, run 1 | **219** | 190 | 239 | 5 / 1 / 1 | 0 | 0 | 20/20 | 41 | 16 | 0.021 |
| Sonnet single, run 2 | **218** | 216 | 240 | 7 / 0 / 0 | 0 | 1 | 20/20 | 41 | 16 | 0.012 |
| Sonnet single, run 3 (production code path: single_reader.read_single) | **219** | 217 | 239 | 6 / 0 / 0 | 0 | 0 | 20/20 | 40 | 16 | 0.023 |
| Sonnet single, run 4 (padding 0.10/0.10, bridging, page rule) | **216** | 213 | 233 | 7 / 2 / 1 | 0 | 0 | 20/20 | 40 | 19 | 0.023 |
| Sonnet single, run 5 (final code: + tiling, enlargement on 3 issues, priceless drop) | **214** | 186 | 208 | 8 / 3 / 0 | 0 | 0 | 20/20 | 40 | 21 | 0.028 |

- **Gate 1 (>= 213/225, valid files): passed by every Sonnet run** (214-219 canonical, all files valid). Run 5
  (final code) has 214, with the misses all single readings plus two dried-fruit rows of an enlarged issue; it
  skipped the Tama lumber list (as run 1 did) and wrote `@` for Gallipolis's `to` again (strict 186). Run 4's 9
  misses are single readings (`60?` for `600`, `25@80` for `25@30`, `13¼` for `13½`, `95@1 00` as Opus, Tama `7½`)
  and one label split ("No. sugar"); no report lost.
- **Strict vs canonical.** Run 1's strict 190 is one issue: it wrote Gallipolis's 30 ranges as `1 05@1 10` where
  the paper prints `1 05 to 1 10`. Same digits; the panel parses both.
- **Before these changes:**
  - Sonnet single-shot scored 202-214 strict (mean 209.7) under the no-local-call prompt (no_local_call.md), and
    174 with the old prompt.
  - Opus lean scored 218-219.
- **Ravenna.** All 5 rows now come back for every reader: the zoom starts at y 0.717, and the report at 0.740.
- **Sonnet's remaining differences are the same rows Opus gets wrong:**
  - Ashland Oats `43` (adjudicated `48`), Lancaster Wheat `95@1 00` (`95@1 60`);
  - Gallipolis `2 00` / `80@00` against the reference's `?`;
  - Tama Hogs `7 to 7¼`/`7½` (`7¾`).
- **Page numbers.** Sonnet wrote the image number as page_seq in 16, 11 and 8 of its 30 reports. The page repair
  fixed every one: no file failed.
- **The new rule worked as written:**
  - every reader transcribed St. Joseph (20 rows), the St. Louis column of the White Cloud table (20), and Cleveland
    for Ravenna (20, 33 mi; the ISSUE block lists it as near);
  - all 16-21 wire reports were noted without rows;
  - 0 wire reports were transcribed where they should not be, and 0 reference local reports were flagged W.
- The Tama City lumber list (22 rows) was read in 3 of 4 runs.

### Gate 2: 40 double-read issues, 1880-1919, Sonnet single-shot vs Opus production
- Harness: `scripts/experiments/sonnet_gate.py`. Issues: `output/cost_tests/sonnet_gate_ids.json`, 40 in all:
  - 25 drawn from the queue's double-read issues (results/market_local, first reading + `_R` check, >= 90%
    agreement, 1880-1919, one per paper, seed 20261209);
  - the 15 other issues of effort-routing's validation set (`output/cost_tests/effort_routing_val/`).
  Results: `output/cost_tests/sonnet_gate_results.json`.
- **Target**: the rows on which the stored first and check readings agree (same words, same digits; 1,031 rows).
  Both readings were made by the production readers, mostly Opus. This favours an Opus arm.
- **Arms**:
  - "Opus production": the Opus lean agent with main's v1 prompt and main's zooms (0.06 padding, no bridging), able
    to fetch more zooms;
  - "Sonnet": `single_reader.read_single` with this branch's v2 rules and zooms.
- **Scoring**: labels are sorted word sets with plurals folded; a row whose words contain the other's also matches.
  Prices are compared on their digits, fractions and `?`. A report is "lost" if under half its target rows (of 3 or
  more) come back. Rows of reports outside the target (regional and terminal under v2) are counted, not scored.

| arm | matched /1031 | % | without `?` target rows | first 25 / effort-routing 15 | differ / missed | invalid | lost reports | rows read | retries / enlarged | $/issue |
|---|---|---|---|---|---|---|---|---|---|---|
| Opus production (lean, v1) | 1016 | **98.5** | 98.7 | 97.5 / 99.8 | 7 / 8 | 0 | 1 (Mike's stock sale, 5 rows) | 1054 | 0 / 14 zooms fetched | 0.086 |
| Sonnet r1 (before tiling, enlargement, priceless drop) | 939 | 91.1 | 91.4 | 91.0 / 91.2 | 20 / 41 | 1 | 1 (Napoleon, 16 rows) | 1185 | 6 / - | 0.031 |
| **Sonnet r2 (final code)** | 1010 | **98.0** | 98.3 | 96.8 / 99.4 | 13 / 8 | 0 | 0 | 1264 | 1 / 3 issues | **0.032** |

- **Gate 2 passed: Sonnet is 0.5 points below Opus production** (the limit was about 3), with no invalid file and no
  lost report. It reads 210 more rows, which are the regional and terminal reports v2 asks for.
- **What r1 lost, and the fix for each:**
  - **Cut-off reports** (Napoleon, 1884: 16 rows below the zoom; Yale, 1893: the price column past the right edge).
    The Opus agent fetched another zoom; a single call could not. Sonnet said so in its notes. Now:
    - a `MORE<TAB>image<TAB>side` line, or a note saying a report is cut off where its box meets a zoom's edge,
      enlarges that zoom (0.15 up/down, 0.08 sideways, tiled if long);
    - the issue is then read once more (`single_reader.more_requests` / `enlarge`).
    It fired on 3 of 40 issues and both reports came back whole.
  - **Large regions read at low resolution** (Lincoln 1895: one 0.57 x 0.66 page zoom saved at 1500 px; Wichita
    1884). Zooms longer than half the page are now cut into overlapping tiles (`prefetch_zooms.TILE_MAX` 0.5,
    `TILE_OVERLAP` 0.03; readers are told to write a row seen in two tiles once).
  - **An invalid file** (Hillsboro, 1913: rows the paper prints with no price, written with `a` as the price, failed
    twice). Rows with a commodity and no digit or `?` in the price are now dropped before validation, in
    `compact_tsv.parse` and `compact_tsv.repair` (so Codex JSON too).
- **What remains:**
  - Lincoln's German flour list: 36/42, mostly rows the target marks `?`;
  - the Lake County Star (Chase, Mich.) 1882 lumber and flour list: 40/46;
  - two Napoleon rows.
  Opus loses a 5-row stock-sale item on one issue; Sonnet keeps it.

## Cost
| | $/issue | notes |
|---|---|---|
| Opus lean, production (v1, gate) | 0.086 | agent turns, 14 extra zooms on 40 issues |
| Sonnet single-shot (v2, gate r2) | 0.032 | 1 retry, 3 enlargement re-reads on 40 issues; images tiled where large |
| Sonnet single-shot (13-issue test, runs 1-4) | 0.012-0.023 | 1870 issues are smaller |

- Spend on this branch's tests: about $8.5 of the $10 allowed (13-issue runs about $1.2, gate Opus $3.4, gate
  Sonnet runs and earlier partial runs about $3.9).
- **Opus stays for**:
  - `_R` check readings: clearance of other models is measured against them;
  - issues without pre-fetched zooms;
  - replies still invalid after the retry;
  - FIX NEEDED.
  The gate's one Sonnet r2 retry was fixed by the retry itself, so the fallback rate on these 40 is 0.

## Open questions for the owner
1. **The pre-location distant filter and the Haiku page screen must change before regional reports reach readers**
   (see "Not changed here"). Until then, regions and pages they call distant are dropped before any reader sees them.
   claude/local-override owns those files.
2. **Non-wire terminal cities are now transcribed everywhere they are printed** (St. Joseph, Peoria, Indianapolis,
   Louisville, Pittsburgh, St. Paul, Denver...). The gate's Sonnet run read 77 terminal and 130 regional rows on top
   of the 1,031 local ones. The panel de-duplicates them across papers, but each paper's copy is still read. If that
   costs too much, add the biggest of them to `market_place_lookup.WIRE`; the reader's list is generated from it.
3. **Cleveland and Toledo are on the wire list** (Ohio papers reprint their telegraphed reports), kept in full within
   50 miles (Ravenna, Painesville, Perrysburg). Ashland at 54 miles loses Cleveland. Change `WIRE_NEAR_MI` or the list
   if that is wrong.
4. **The queue's era logic** (`_has_local` / `_has_distant`) reads `distant` flags. Under v2 a regional report with
   rows counts as local for opening a paper-decade. That is probably wanted, but it is a change.
5. **Range separators.** Sonnet sometimes writes `1 05@1 10` where the paper prints `1 05 to 1 10` (Gallipolis,
   13-issue run 1). The panel parses both. Strict-text comparisons (compare_checks) will count these as
   disagreements.
6. **The gate's target is Opus agreeing with Opus.** A Sonnet-vs-Opus difference on a hard digit is not
   adjudicated, so the 0.5-point gap is an upper bound.
