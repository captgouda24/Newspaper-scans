# Dead decades: how often the screen misses a local market (2026-12-13)

Owner's question: "Can you explain the dead decades problem? How frequently are we finding missing markets?"

Script: `scripts/markets/dead_decades.py` (read only; imports `scripts/queue.py`). Per-decade table:
`data/markets/dead_decades_eras.csv`. Data: queue-state `84b89a39f6` (2026-12-13 00:45 UTC), 174,984 finished
market_local readings of Kansas, Iowa, Michigan, Ohio and Nebraska.

## The problem in plain words

The queue does not read every issue of every paper. For each paper-decade (an "era", e.g. the Logan *Hocking
Sentinel* in the 1890s) it first reads a **screen**: a run of 4 consecutive issues (the sample), then 1 more run (2 if
the paper printed distant markets), and closes the decade only once at least 2 of those empty issues had every page
checked by the Haiku screen (`queue.py era_status`). One local market report in a screen issue opens the decade, and
the rest of it is read. A closed decade is a **dead decade**: we assume the paper printed no local prices then.

The risk: a paper that printed local prices only some weeks, or whose report the reader missed in those 8-12 issues,
is wrongly closed. Since 2026-12-11 the focus states are "read all", so those dead decades are now being read issue by
issue anyway. That gives us a direct measurement of what the screen missed.

## What counts as a find

The queue opens a decade on any report the reader did not mark distant (`_facts_of`). A hand check (below) showed
that a third of such "local" finds in dead decades are really **terminal-market quotations the reader did not flag**:
Indianapolis or Pittsburgh price lists in syndicated "Market quotations" columns, St. Paul and Sioux City stock
yards, USDA Bureau of Markets reports. So the headline numbers use a **place-checked** definition: a report counts
only if its market place (`scripts/markets/market_place_lookup.py`, `place.cls` in issue.json, resolved here for
readings made before the feeder stored it on 2026-12-09) is the paper's own town, or a non-terminal place within 50
miles (`own`, `local`, `nearby`). The queue's own (reader) definition is given alongside.

Both definitions rebuild each era's screen verdict from its screen issues only (sample run + extension runs, first
readings), with queue.py's own rules (`extension_ids`, `HAIKU_CLOSE_MIN`, ...). "Dead" = closed, or "stuck" (every
allowed run read, too few Haiku-screened; queue.py treats them like closed).

## Screen verdicts (place-checked)

| state | eras | open (sample / extension) | closed | stuck | incomplete |
|---|---|---|---|---|---|
| Kansas | 133 | 57 (38 / 19) | 66 | 6 | 4 |
| Iowa | 91 | 62 (45 / 17) | 23 | 2 | 4 |
| Michigan | 71 | 35 (29 / 6) | 31 | 1 | 4 |
| Ohio | 133 | 102 (84 / 18) | 23 | 5 | 3 |
| Nebraska | 123 | 66 (38 / 28) | 51 | 6 | 0 |

With the reader's definition the four states have 275 open decades instead of 256: **19 decades are "open" only
because of a terminal-market list** the reader called local.

## Headline: how often dead decades turn out to have local markets

Non-screen first readings (read-all, audits, prepared skip-screen issues, earlier deprioritised reads) of each era,
compared with the same kind of readings in decades the screen opened.

| states | screen verdict | eras (with reads) | eras with >= 1 find | issues read | issues with a local report | hit rate | local price lines | lines per 1,000 issues | est. $ | $ per line |
|---|---|---|---|---|---|---|---|---|---|---|
| KS+IA+MI+OH | dead | 157 (135) | **84 (62%)** | 27,944 | 1,642 | **5.9%** | 43,988 | 1,574 | 1,180 | 0.027 |
| KS+IA+MI+OH | open | 256 (253) | 251 (99%) | 70,422 | 35,685 | 50.7% | 1,176,693 | 16,709 | 2,630 | 0.002 |
| Nebraska | dead | 57 (48) | **28 (58%)** | 10,413 | 509 | **4.9%** | 4,465 | 429 | 435 | 0.097 |
| Nebraska | open | 66 (64) | 62 (97%) | 22,890 | 11,475 | 50.1% | 170,756 | 7,460 | 930 | 0.005 |

By state (dead decades): Kansas 40 of 64 decades with reads have a find, hit rate 4.2%; Iowa 13/20, 8.4%; Michigan
19/30, 6.8%; Ohio 12/21, 6.3%. Reader definition (the queue's): KS+IA+MI+OH 76 of 117 dead decades, 8.9% of issues,
43,499 lines; Nebraska 28/45, 7.2%, 10,749 lines (Nebraska's reader-definition lines are more than double the
place-checked ones: much of it is terminal quotes).

So: **most dead decades do have some local market report somewhere** (about 60%), but **a dead decade yields about a
tenth of the local lines per issue read** (1,574 vs 16,709 per 1,000 issues; Nebraska 429 vs 7,460), and each line
costs 10-20 times as much. Cost estimates: $ from the "cost=$" and screen "$" amounts in the done records' notes;
Codex readings (no $ stated) at the $/token of the others. Tokens: 309 M in dead decades of the four states, 40 M in
Nebraska's.

### By kind of reading (dead decades)

| states | kind | issues | hit rate | lines | lines / 1k |
|---|---|---|---|---|---|
| KS+IA+MI+OH | read-all (done since 2026-12-11) | 11,826 | **2.1%** | 6,314 | 534 |
| KS+IA+MI+OH | audit (1 in 50) | 544 | 5.3% | 617 | 1,134 |
| KS+IA+MI+OH | prepared (bulk OCR score >= 0.55) | 1,453 | 32.3% | 12,403 | 8,536 |
| KS+IA+MI+OH | other, before read-all | 14,121 | 6.3% | 24,654 | 1,746 |
| KS+IA+MI+OH | second readings `_R` (separate) | 7,254 | 6.0% | 10,174 | 1,403 |
| Nebraska | read-all | 6,314 | **2.7%** | 1,642 | 260 |
| Nebraska | audit | 211 | 5.2% | 157 | 744 |
| Nebraska | prepared | 352 | 44.6% | 1,494 | 4,244 |
| Nebraska | other, before read-all | 3,536 | 4.8% | 1,172 | 331 |
| Nebraska | second readings `_R` | 3,262 | 5.8% | 1,440 | 441 |

The read-all issues in dead decades are what you saw coming back empty: 72% of them (four states) and 90%
(Nebraska) ended "nothing to read" with no region found, and only 2-3% have a place-checked local report. (In open
decades, read-all issues hit 47% / 64%.) The pre-located "prepared" issues are the productive part of dead decades:
their bulk-OCR score already picks the issues that hold a market column.

### By decade (dead decades, KS+IA+MI+OH)

| decade | dead eras | with find / with reads | issues | hit rate | lines / 1k | (open eras: hit rate, lines / 1k) |
|---|---|---|---|---|---|---|
| 1870s | 11 | 7 / 11 | 2,449 | 16.7% | 6,365 | 59.5%, 25,012 |
| 1880s | 23 | 11 / 18 | 2,933 | 7.9% | 2,275 | 40.9%, 13,919 |
| 1890s | 54 | 31 / 46 | 9,846 | 4.4% | 1,252 | 49.7%, 13,904 |
| 1900s | 29 | 15 / 24 | 6,645 | 3.9% | 489 | 52.5%, 17,395 |
| 1910s | 20 | 10 / 19 | 4,991 | 2.5% | 431 | 49.3%, 13,562 |
| 1920s | 20 | 10 / 17 | 1,080 | 16.6% | 3,706 | 55.5%, 10,373 |

Nebraska: 1880s 2/4 decades, 8.0%; 1890s 7/15, 0.9%; 1900s 9/14, 6.1%; 1910s 7/11, 5.2%; 1920s 3/4, 3.7%. The
1870s and 1920s figures in the four states are driven by one paper each (below).

### By whether the paper printed distant markets

| states | dead decade printed distant markets (any reading) | eras | with find / with reads | hit rate | lines / 1k |
|---|---|---|---|---|---|
| KS+IA+MI+OH | yes | 106 | 76 / 102 (75%) | 6.1% | 1,650 |
| KS+IA+MI+OH | no | 51 | 8 / 33 (24%) | 2.5% | 557 |
| Nebraska | yes | 35 | 26 / 32 (81%) | 6.4% | 559 |
| Nebraska | no | 22 | 2 / 16 (12%) | 0.1% | 9 |

A paper that never printed any market column (local or distant) in the decade almost never turns out to have local
prices: Nebraska 23 lines from 2,467 issues. Whether the *screen* issues alone showed distant markets predicts less
(four states: 5.8% vs 5.9% hit rate; Nebraska 7.4% vs 2.3%), because the screen read only 8-12 issues.

## Hand check of the finds

25 random reader-definition finds in dead decades (seed 20261213), opened in issue.json:

* 13 real local market reports (e.g. Logan Markets, Troy Markets, Owosso Markets, Dubuque Wholesale Marktbericht,
  Hartington Lokalmarktbericht, O'Neill market report, Medicine Lodge "This Week's Market", Lincoln produce prices);
* 4 real but marginal (prices in a town-correspondence item; a one-line hay price; Wichita stock yards 41 miles away;
  Marietta "Oil Market");
* **8 false (32%)**: terminal-market quotations not flagged distant (Indianapolis x4 in syndicated "Market
  Quotations" columns of the Crawford Avalanche and Diamond Drill; Pittsburgh / East Liberty x2; St. Paul and Sioux City
  stock yards in the Decorah-Posten; USDA Bureau of Markets report in the Hays Free Press). No wrong dates seen.

25 random place-checked finds (seed 7): **0 false**; all 25 are the paper's own-town prices, 2 marginal (a potato
price in a gossip column; a creamery advertisement's buying prices). So the place check removes the false finds, and
the place-checked numbers above are the ones to use.

## When in the decade do the missed markets appear?

| states | single find | scattered | in blocks (runs of 3+ issues) | regular (>= 40% of issues) |
|---|---|---|---|---|
| KS+IA+MI+OH: dead decades (lines) | 18 (144) | 48 (12,321) | 16 (14,921) | 2 (16,602) |
| Nebraska | 7 (49) | 17 (2,589) | 4 (1,827) | 0 |

* There is **no late-onset pattern**: hit rates are flat across years 0-9 of the decade (four states 4-8% every
  year); in the years the screen sampled 7.0% vs 5.7% in other years. In Nebraska finds lean to years the screen did
  not sample (12.9% vs 4.9%), i.e. stretches of reporting between the screen runs.
* Most finds are scattered (a price column now and then) or in blocks of months to a couple of years (e.g. the
  Hocking Sentinel's "Logan Markets" for ~20 consecutive reads in 1891, the O'Neill Frontier's local market column in
  1904-06).
* Two decades are plain screen misses of a regular column: the **Luxemburger Gazette (Dubuque) 1870s** (all 10
  screen issues "nothing to read", yet 289 of 430 later issues have the German "Dubuque Wholesale Marktbericht",
  13,504 lines) and the **Owosso Times 1920s** (8 screen issues empty, read 2026-12-07/08; 108 of 131 later issues
  have "Owosso Markets"). These two hold **38% of all lines** found in the four states' dead decades; the top 10% of
  decades hold 70%.
* Lines are concentrated: of the 84 decades with a find, 18 have one find and 18 have 2-3 (together 1,140 lines, 2.6%);
  48 decades with 4+ finds carry the rest.

## Rules compared (replaying the reads already made, in queue order)

Each rule is applied to the dead decades' non-screen readings in index order (layers 1-3: one issue per paper-year,
quarter, month; then 4-5: twice a month, every week; Nebraska also 6-7). A find re-opens the decade, after which
everything is read (as `era_status` does).

| states | rule | issues saved | $ saved | lines lost | $ saved per line lost |
|---|---|---|---|---|---|
| KS+IA+MI+OH | keep read-all | 0 | 0 | 0 | - |
| KS+IA+MI+OH | stop reading dead decades | 27,944 (100%) | 1,180 | 43,988 (100%) | 0.03 |
| KS+IA+MI+OH | **monthly layers only until a find** | 6,374 (23%) | 366 | **1,304 (3.0%)** | 0.28 |
| KS+IA+MI+OH | next 4 issues, then stop | 23,743 (85%) | 1,023 | 16,941 (39%) | 0.06 |
| KS+IA+MI+OH | next 12 issues, then stop | 18,212 (65%) | 818 | 9,223 (21%) | 0.09 |
| KS+IA+MI+OH | next 20 issues, then stop | 14,505 (52%) | 710 | 7,778 (18%) | 0.09 |
| Nebraska | stop | 10,413 (100%) | 435 | 4,465 (100%) | 0.10 |
| Nebraska | **monthly layers only until a find** | 2,614 (25%) | 137 | **86 (1.9%)** | 1.59 |
| Nebraska | next 12 issues, then stop | 5,606 (54%) | 243 | 579 (13%) | 0.42 |
| Nebraska | next 20 issues, then stop | 4,992 (48%) | 222 | 526 (12%) | 0.42 |

(Reader definition, for comparison: monthly-only saves 13% / 22% of issues and loses 1.9% / 1.8% of lines.)

"Stop after N more empties" rules lose a fifth to two fifths of the lines, because finds are scattered rather than
front-loaded. "Monthly until a find" loses 2-3% of the lines while saving a quarter of the reads: the weekly issues of
decades whose monthly issues showed nothing yield ~0.2 lines per issue ($0.28 per line, vs $0.002 in open decades).

## What is left

The read-all of dead decades is nearly finished: Nebraska's is done (1 row left), and the four states have **4,796**
in-scope rows unread in dead decades (L1-3: 1,047; L4-5: 3,749), 836 in decades that already have a find. At the
read-all hit rate they would cost ~$300 and give ~2,600 lines (expected from the observed rate). Of these, 3,068 are
weekly rows (L4-5) of decades with no find yet: the monthly rule would skip them (~$190) for an expected loss of
~600 lines.

## Recommendation

1. **Middle rule: monthly, then weekly only on a find.** In a screen-dead decade read the monthly layers (index layers
   1-3, i.e. one issue per paper-month); read the weekly fill (layers 4-5, and Nebraska's 6-7) only once a
   *place-checked* local report re-opens the decade. Measured on what was read: saves 23-25% of dead-decade reads and
   loses 2-3% of their lines. In queue.py terms: `screen_state` would return "later" instead of "focus" for read-all
   rows in `WEEK_FILL_LAYERS` (and every-issue layers 4-7) of a decade that is not open. For the four focus states
   this now matters little (3,068 rows, ~$190, ~600 lines); it matters for any later read-all of other states, where
   dead decades would otherwise cost ~10 times as much per line as open ones.
2. **Do not stop reading dead decades altogether**: 60% of them have some own-town market, and they have given
   44,000 lines in the four states and 4,500 in Nebraska (3.6% and 2.5% of those states' non-screen local lines).
   Nor use "stop after N empties" (loses 18-39%).
3. **Re-open (and count finds) only on place-checked reports.** A third of the reader's "local" finds in dead decades
   are terminal-market lists, and 19 decades of the four states are "open" only because of such lists. `_facts_of` /
   `_has_local` could require `market_place_lookup.is_local` (or own/local/nearby) on the report's place.
4. **Deprioritise dead decades of papers that print no market column at all.** Where neither the screen nor any
   later reading shows distant markets, finds are rare (four states 2.5% of issues; Nebraska 0.1%): after the monthly
   layers come back with no market column of any kind, such a decade can wait behind everything else.
5. The two big misses (Luxemburger Gazette, Owosso Times) were regular columns the early pipeline (2026-12-07/08)
   read as "nothing to read". A one-off re-read of dead decades' screen issues read before the 2026-12-09 locator
   and Haiku-screen fixes would catch such cases more cheaply than reading whole decades (not measured here).

## Reproduce

```
QUEUE_WORKTREE=~/.newspaper-queue nice -n 19 python3 scripts/markets/dead_decades.py \
    --cache /tmp/dd.pkl --json /tmp/dd.json --issues /tmp/issues.pkl --md /tmp/tables.md \
    [--definition own|policy|reader] [--sample 25]
```

The first run reads every finished issue of the five states (~15 min at nice 19); later runs use the cache.
`--definition reader` gives the queue's own numbers; `policy` keeps `market_place_lookup.is_local` places (adds
terminal-near and unknown places). `--sample N` lists N random finds in dead decades for a hand check.

## Implemented (2026-12-13)

Owner: "One a month, then, will do." `scripts/queue.py`:

* `DEAD_DECADE_MONTHLY_ONLY` (`dead_week_held`, used by `screen_state` and `screen_split`): in the read-all and
  every-issue focus states, a decade that is closed or extending (stuck included; pending decades unchanged) offers
  only its monthly layers 1-3 (with its samples and extension runs); its weekly fill (layers 4-5) and Nebraska's
  extra layers (6-7) wait until the decade opens. Audit issues (`AUDIT_EVERY`) and prepared issues still go through.
* `PLACE_CHECK` (`_facts_of`, so `_has_local`, `era_status` and the `_R` path): a report opens its decade, and covers
  a month's fall-backs, only if its place class is own / local / nearby (stored `place.cls`, else resolved by
  `market_place_lookup` and cached in `work/bulk/queue_places.json`). Papers the lookup cannot place keep the
  reader's definition. `dead_decades.py` sets `PLACE_CHECK = False` so its "reader" definition stays reproducible.

Effect on the queue at queue-state `e6220c6547`: 170 paper-decades lose "open" (113 now extend, 31 pending, 15 closed,
11 portal decades without a screen); in the focus states 14 decades close (Kansas 5, Michigan 4, Nebraska 3, Iowa 1,
Ohio 1). Of the focus states' unread rows in dead decades (948 monthly, 3,525 weekly), 3,500 weekly rows are now held
(3,417 in decades already dead, 83 in decades the place check closed); the 948 monthly rows and 97 audit or prepared
weekly rows are still offered. Claim time unchanged within noise (era_status 36-38 s before and after on a copy;
the place check itself costs about 0.1 s; a machine's first claim also resolves about 2,600 older reports, ~5 s once).
Side effects of the place check: about 90 focus-state month fall-backs (and ~700 elsewhere) become due because the
month's first issue held only a terminal list; outside the focus states the decades that lost "open" hold ~7,500 rows
again until their screen decides (their extension runs, ~250 rows, are offered).
