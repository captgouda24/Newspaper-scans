# Rail window first, and no lower year bound (2026-12-13)

Branch `claude/rail-window` (not merged: it changes `scripts/`, which restarts volunteer machines). Follows
`notes/rail_event_2026-12-13.md`: only 18 towns had local prices read both before and after their railroad, because
almost every paper read so far starts after its town's railroad.

Owner's decisions (2026-12-13): (a) read the years around each town's railroad arrival first; (b) "as far back as we
can go. We need a before period." The upper bound stays 1922.

## What changes

**1. The study's years: no lower bound** (`scripts/markets/years.py`: `MARKET_YEAR_MIN = 1690`, the first American
newspaper, so every Chronicling America issue, back to the 1730s, is inside; `MARKET_YEAR_MAX = 1922`).
Why not 1830 (the first railroads): the rail window starts 15 years before a town's railroad and the earliest Atack
brackets are 1827–1830, so windows start in 1812; and whatever a paper printed before its railroad is the before period,
however early. The issues before 1812 (no window reaches them) are few (~3,500 in the monthly sample) and read last.
Where the 1870 bound was enforced, and what now:

| place | before | now |
|---|---|---|
| the queue's market_local index (`build_local_index.py --years`) | 1870-1922 | `years.py`; `--add-years 1690-1869` appends the earlier issues from the CA batch manifests (`data/raw/_ckpt/batch_manifests`, every CA issue; the all-CA index the queue holds starts in 1850) |
| `scripts/portal/reading_stage.py` `UNT_YEAR_MIN` (Texas/Oklahoma portal queue) | 1870 | `years.py` (the portals serve 1850s–60s issues; they enter at the next `queue-files`) |
| `scripts/dataset/build.py` `YEARS` (coverage, papers) | 1870-1922 | `years.py` (market-city papers' issues only from 1850, the all-CA index's first year) |
| `scripts/rail_event/prep.py` (price and read-issue panels) | 1870-1922 | `years.py` |
| `work/types/market_local.md`, `COLLABORATE.md`, `README.md`, `docs/DATASET.md`, queue.py status text, scope_order docstring | "1870–1922" | updated |
| `scripts/queue.py`, feeders, `lanes.py`, `validate_local.py` | no year check (the index is the scope) | unchanged |

Not changed (dated analyses, not the queue's scope): `scripts/markets/weekly_analysis.py`, `state_archive_titles.py`
(columns named `years_1870_1922`), `scripts/ads/`, `scripts/region/`, `docs/issue_target.json` (a census of CA, 2026-12-06).

Reader instructions for older issues (`work/types/market_local.md` rule 6a; `prefetch_zooms.RULES_BASE`, three lines):
a "Prices Current" list is a market report; prices in shillings and pence ("4s 6d", "York shillings"), fractions, or
marked "in gold" / "currency" (1862–1878) are transcribed exactly as printed, never converted. This names forms the
existing "exactly as printed" rule already covers, so `RULES_VERSION` is not bumped (readings stay comparable).
`commodities.parse_price` now flags shillings and pence `shillings` (not converted: a shilling's dollar value
differed by state and decade) instead of reading "4s 6d" as $4; in the readings on queue-state that changes 28 of
~217,000 price texts, all Liverpool/sterling quotes. A slash form ("3/9") is still parsed as before.

**2. Rail window priority** (`scripts/markets/rail_window.py`; queue.py `RAIL_WINDOW`).
Every CA paper whose town has a first-railroad date: the Atack/Donaldson-Hornbeck bracket matched as the dataset build
does (`build.rail_match`; towns it cannot place matched by name and state), replaced by the hand-read Wikipedia year
where one exists (`output/rail_arrival/pilot_wiki_years.csv`), as `scripts/rail_event/prep.py` does: 4,089 papers in
`data/markets/rail_window_papers.csv` (`rail_window.py dates`; 851 exact Atack years, 3,161 brackets, 75 Wikipedia,
2 DH 1920). Window = **[rail_lo − 15, rail_hi + 10]**.

In the window, the monthly sample (screen samples and month_rank 0) gets an index column `rail`:
**R1** one issue per paper-year (October, else April, July, January, else the earliest month), **R2** quarterly,
**R3** monthly, like scope_order's layers 1–3. These rows move to the **front of the index, ahead of every ordinary
layer** (the Nebraska every-issue rows and the focus states' layers included): towns with digitized issues on both
sides of the railroad inside the window first (R1, R2, R3), then the other window papers (R1, R2, R3); within each,
focus states first, then date. Every other row keeps its order (focus states first).

The queue reads a window row **whatever its paper-decade's screen says** (pending, extend or closed): the before
period is mostly decades the screen would hold back or read last (a pre-railroad paper rarely prints a local market,
and that absence is the newspaper-side result). **The dead-decade monthly-only rule is not overridden**: the window
holds monthly rows only, which that rule never held; a dead decade's weekly fill still waits for a find.
**Fall-backs (month_rank 1/2) are not marked**: they keep their place and the screen's rules. Marking them would add up
to ~133,000 reads (~$2,700), nearly all in pre-railroad decades with no market (the fall-back is read when the month's
issue has no local report). Non-commercial papers' undecided decades are still deferred (`defer_noncommercial`).
`RAIL_WINDOW = False` in queue.py turns the override off (the rows keep their place at the front).

## Dry run (queue-state 252a0b96ce, 2026-12-13 03:07 UTC; copy of tasks/sources in a scratch folder)

Steps run on the copy: `build_local_index.py --add-years 1690-1869`, `month_sample.py`, `scope_order.py --states
Nebraska,Kansas,Iowa,Ohio,Michigan --weekly --read-all --every-issue Nebraska` (the current flags: the layers of the
1870–1922 rows came out identical, 0: 2,290 … 9: 33,272), `rail_window.py apply --done-from ~/.newspaper-queue`.

**Issues added to the index (before 1870)**: 355,504 issues of 1,232 papers (992 new to the index), 1,717 new
paper-decades with 6,938 screen-sample issues; 72,373 issues of market-city papers left out. The monthly sample
(`n_tasks`) grows from 302,211 to 364,276 (+62,065). 4 new papers are missing from the queue's titles list (no state).

| added before 1870, monthly sample | issues |
|---|---|
| in a rail window (front of the queue) | 31,131 |
| outside, other states (end of the index, behind the screen as usual) | 27,577 |
| outside, focus states (monthly layers 0–3, read in the focus phase: read all) | 3,357 |
| focus states' weekly fill (layers 4–5; read all, but held in dead decades) | 28,148 |

By decade (monthly sample outside windows): 1730s–1790s 1,941; 1800s 1,175; 1810s 1,304; 1820s 1,476; 1830s 2,048;
1840s 3,974; 1850s 7,705; 1860s 11,311.

**Rail window**: 1,377 papers in 679 towns; 87,377 window issues, 11,366 already read, **76,011 to read**
(31,131 before 1870, 44,880 from 1870 on, which were in the scope already and only move forward).

| layer | both-sided towns | other towns | total |
|---|---|---|---|
| R1 one per paper-year | 4,877 | 3,060 | 7,937 |
| R2 quarterly | 11,030 | 6,809 | 17,839 |
| R3 monthly | 30,929 | 19,306 | 50,235 |
| total | 46,836 | 29,175 | 76,011 |

By decade (to read; both-sided + other): 1820s 1,094; 1830s 2,362; 1840s 5,774; 1850s 10,041; 1860s 11,860;
1870s 6,832; 1880s 11,209; 1890s 12,443; 1900s 6,936; 1910s 6,449; 1920s 1,011.

By state (to read, largest): Louisiana 4,746; Pennsylvania 3,554; Ohio 3,361; Idaho 3,283; West Virginia 3,267;
South Dakota 3,076; Vermont 2,756; Montana 2,750; Arizona 2,450; Arkansas 2,422; Minnesota 2,421; Iowa 2,376;
Wisconsin 2,361; South Carolina 2,337; North Dakota 2,172 … Kansas 495, Michigan 463, Nebraska 94 (the Nebraska
window issues are already read or do not exist, as the rail-event note found). Full table:
`rail_window.py apply --dry-run`.

**Towns**: 221 towns have digitized issues on both sides of their railroad inside the window (109 in the rail-event
note, ±10 years and 1870–1922 only). 76 have read issues on both sides now; once the window is read, **221: +145 towns**
(Ohio 12, South Carolina 10, Mississippi 10, Pennsylvania 9, West Virginia 7, Vermont 6, …, Iowa 5, Kansas 2,
Michigan 1). These are towns with READ issues on both sides; how many print prices on both sides is what the reading
will show (in the rail-event study about a quarter of switching towns had prices).

**Cost** (~$0.02 per issue, measured): the window **~$1,520** (both-sided towns alone ~$937); the other pre-1870
monthly issues ~$620; the focus states' pre-1870 weekly fill at most ~$560. At the current pace the window is a few
days of the queue.

## What merging does, and what the owner's session runs

Merging changes only scripts and text; **nothing in the queue changes until the steps below are run on queue-state**:
queue.py honours a `rail` column that does not exist yet; `parse_price` flags shillings (28 rows in the next build);
every reader prompt gains the three older-issue lines; the UNT portal's next `queue-files` keeps 1850s–60s issues;
the dataset build and the rail-event prep keep pre-1870 rows. Volunteer machines restart on the scripts change.

On queue-state (the owner's session, one commit; order matters):

    python3 scripts/markets/build_local_index.py --add-to ~/.newspaper-queue --add-years 1690-1869 \
        --titles data/raw/ca_titles.csv --exclude-cities data/market_cities.csv
    python3 scripts/markets/month_sample.py --wt ~/.newspaper-queue
    python3 scripts/markets/scope_order.py --states Nebraska,Kansas,Iowa,Ohio,Michigan --weekly --read-all \
        --every-issue Nebraska --wt ~/.newspaper-queue
    python3 scripts/markets/rail_window.py apply --wt ~/.newspaper-queue

(`--dry-run` on the first and last prints the counts without writing.) After any later `month_sample.py` or
`scope_order.py`, run `rail_window.py apply` again (it is idempotent). To refresh the rail dates:
`rail_window.py dates` (needs pandas).

## Tests

`scripts/tests/test_rail_window.py` (bound, `--add-years`, shillings, window layers and order, queue override,
`RAIL_WINDOW` off); `test_portal_unt.py` updated (1865 is now inside, 1923 still out).
