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
     "every report's page is one of the pages shown". An invalid reply is sent back once with the list of problems;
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
| Sonnet single, run 4 (final code: padding 0.10/0.10, bridging, page rule) | **216** | 213 | 233 | 7 / 2 / 1 | 0 | 0 | 20/20 | 40 | 19 | 0.023 |

- **Gate 1 (>= 213/225, valid files): passed by every Sonnet run** (216-219 canonical, all files valid). Run 4's 9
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

### Gate: 25 double-read issues, 1880-1919
GATE2_TABLE

## Cost
COST_TABLE

## Open questions for the owner
OPEN_QUESTIONS
