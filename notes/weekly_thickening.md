# Weekly thickening of local market prices in the five focus states (2026-12-09)

Owner, 2026-12-09: "I'd far rather get thick data from five states, than thin data from every state. So let's focus
on that, and we'll expand nationally later." The five are the existing focus states: **Kansas, Nebraska, Iowa, Ohio,
Michigan** (`notes/market_local_coverage.md`, `scripts/markets/scope_order.py --states`). This note records the rule
before the change, what weekly costs, and how the queue now orders the work.

## The rule before this change

- **Scope: one issue per paper per calendar month** (per paper, not per place or state-decade).
  `scripts/markets/month_sample.py` (`order_key`, line 21; `KEEP = 3`, line 18) gives each paper-month a `month_rank` 0:
  the month's screen-sample issue if any, else the first issue on or after the 15th (edition 1 first), else the last
  one before the 15th. Ranks 1-2 are fall-backs, read only if the earlier ones had no local report
  (`queue.py _fallback_due`). Every other issue gets era `m:<era>` and is never read.
- **Screen: per paper-decade.** A sample run per paper-decade is read first; the rest of a decade is offered once
  an issue in it has a local report (`queue.py era_status`, line 593; `screen_state`, line 767). Empty decades are
  not skipped. They are read after all open work (`LATER_PRIORITY`, line 1984). Non-commercial papers come last
  (`defer_noncommercial`, line 512).
- **Order: index order.** `source_candidates` (line 853) walks the queue-state index in order, and batch claims draw
  front-weighted from the first 2,000 candidates (`CLAIM_WINDOW`, `_claim_picks`, lines 2038/2057).
  `scope_order.py` puts the five focus states first, in layers: 0 screen samples, 1 one issue per paper-year,
  2 quarterly, 3 monthly, 9 never read. All other states follow, with screen samples first and then the rest by date.

## What weekly costs

Reading rate: **47,918 market_local issues in the 24 hours to 2026-12-09 04:54 UTC** (status.json; 2,176 in the
last hour; about half of that came from one volunteer). The 7-day total is 58,328, but the run only ramped up in
the last two days. Days below use 48k/day. The low column uses 24k/day.

### The five focus states (counted on the real index after `scope_order.py --weekly`)

Era status is approximated from results on queue-state (open = some finished issue has a local report, or the
decade is in `reopen.json`; pending = an unread screen-sample issue; empty = the rest).
`scripts/markets/weekly_focus_analysis.py` produces `notes/weekly_thickening_five.tsv`.

| State | papers | towns | paper-decades open / pending / empty | issues done | read issues with a local report | price rows per local issue | monthly left (open decades) | monthly left (all) | weekly fill left, open decades (2/month + rest) | days @48k (open) | days @24k |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Kansas | 71 | 36 | 74 / 5 / 50 | 9,998 | 20% | 30.1 | 578 | 2,293 | 11,994 (5,066 + 6,928) | 0.26 | 0.5 |
| Nebraska | 56 | 25 | 78 / 6 / 36 | 8,059 | 21% | 14.6 | 709 | 2,239 | 11,025 (4,354 + 6,671) | 0.24 | 0.5 |
| Iowa | 39 | 23 | 70 / 2 / 18 | 8,582 | 29% | 26.7 | 843 | 1,553 | 13,574 (5,188 + 8,386) | 0.30 | 0.6 |
| Ohio | 77 | 57 | 115 / 1 / 17 | 9,832 | 44% | 35.3 | 583 | 1,087 | 17,520 (6,403 + 11,117) | 0.38 | 0.8 |
| Michigan | 26 | 18 | 44 / 3 / 21 | 4,989 | 27% | 24.4 | 453 | 1,734 | 7,088 (2,831 + 4,257) | 0.16 | 0.3 |
| **Total** | 269 | 159 | 381 / 17 / 142 | 41,460 | | | 3,166 | 8,906 | **61,201** (23,842 + 37,359) | **1.3** | **2.7** |

- Monthly is mostly done in the five: 72% of the 31,313 monthly-scope issues are read (Ohio 85%, Iowa 74%, Kansas
  69%, Nebraska 65%, Michigan 61%). Only 3,166 monthly issues are left in open decades. Most of the 8,906 left sit in
  empty decades, which are read last anyway.
- Weekly fill: 99,720 fill issues across all decades of the five states. Of these, **61,201 are in open decades and
  unread**. 2,267 more are in pending decades and become readable if those decades open. 17,539 are in empty decades
  and are never read as fill.
- **Total to make the five weekly in their open decades: about 64,400 issues, about 1.3 days at the current rate
  (2.7 days at half that).** The "read issues with a local report" column counts every read issue, including the
  samples of empty decades. Within open decades the yield is much higher.
- The fill layers take 58,000 month_rank-1/2 fall-backs (mostly the other weeks of weekly papers) out of the monthly
  layers: layers 1-3 now hold 35,475 issues, against 89,889 before. In open decades these issues are now read as
  fill, in fill order. In other decades they behave as before.

### Every state (upper bound: weekly extra across all decades, open or not)

`scripts/markets/weekly_analysis.py` produces `notes/weekly_thickening.tsv` (all 55 states/territories).
"Weekly extra left" = paper-weeks with no monthly-scope issue and no finished issue. Nationally: monthly scope 300,501
(30,822 done); weekly extra 862,181 unread, about 18 days at 48k/day before the screen removes empty decades. Top
20 by extra cost:

| State | CA titles | CA places | CA issues 1870-1922 | in-scope issues | monthly scope | monthly done | % done | paper-weeks | weekly extra left | days @48k/day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| West Virginia | 110 | 48 | 79,207 | 79,207 | 11,109 | 201 | 1.8 | 42,891 | 31,987 | 0.67 |
| Minnesota | 89 | 37 | 71,691 | 47,714 | 10,396 | 21 | 0.2 | 42,235 | 31,862 | 0.66 |
| Louisiana | 93 | 54 | 51,642 | 46,194 | 10,410 | 126 | 1.2 | 40,621 | 30,246 | 0.63 |
| Missouri | 83 | 45 | 50,775 | 45,627 | 10,456 | 2,379 | 22.8 | 42,311 | 29,221 | 0.61 |
| Kentucky | 108 | 40 | 66,715 | 63,163 | 9,916 | 332 | 3.3 | 38,436 | 28,698 | 0.6 |
| Wisconsin | 52 | 26 | 47,954 | 38,110 | 8,895 | 18 | 0.2 | 36,898 | 28,009 | 0.58 |
| South Dakota | 80 | 42 | 48,691 | 48,691 | 9,151 | 86 | 0.9 | 36,411 | 27,307 | 0.57 |
| South Carolina | 86 | 38 | 49,513 | 45,679 | 9,597 | 264 | 2.8 | 36,313 | 26,783 | 0.56 |
| Idaho | 83 | 46 | 46,537 | 46,537 | 8,922 | 187 | 2.1 | 35,511 | 26,690 | 0.56 |
| Arizona | 104 | 37 | 54,781 | 54,781 | 8,867 | 260 | 2.9 | 34,436 | 25,712 | 0.54 |
| Mississippi | 124 | 58 | 40,184 | 40,040 | 9,798 | 407 | 4.2 | 35,300 | 25,567 | 0.53 |
| Arkansas | 129 | 53 | 55,325 | 54,986 | 9,038 | 264 | 2.9 | 33,912 | 25,028 | 0.52 |
| Vermont | 45 | 22 | 47,388 | 47,388 | 8,130 | 99 | 1.2 | 31,750 | 23,703 | 0.49 |
| Colorado | 73 | 40 | 43,703 | 40,452 | 7,524 | 76 | 1.0 | 30,320 | 22,859 | 0.48 |
| North Dakota | 49 | 27 | 43,838 | 42,853 | 7,162 | 55 | 0.8 | 29,029 | 21,935 | 0.46 |
| Maryland | 43 | 21 | 56,529 | 37,624 | 7,467 | 280 | 3.7 | 29,618 | 21,877 | 0.46 |
| Virginia | 48 | 27 | 57,517 | 55,968 | 7,284 | 160 | 2.2 | 28,914 | 21,492 | 0.45 |
| Nevada | 52 | 25 | 69,650 | 69,650 | 6,858 | 108 | 1.6 | 27,294 | 20,628 | 0.43 |
| Pennsylvania | 67 | 40 | 44,999 | 37,898 | 6,877 | 432 | 6.3 | 26,961 | 20,015 | 0.42 |
| Tennessee | 89 | 49 | 38,146 | 32,117 | 7,036 | 175 | 2.5 | 26,884 | 19,899 | 0.42 |

For the five in this table: Ohio 19,365, Kansas 18,238, Iowa 16,276, Nebraska 16,264, Michigan 11,862 (all decades,
counted before the fill layers were drawn, so slightly different from the table above). Illinois (14,
in-scope places 11) is small in scope because its market-city papers (Chicago) are left out. Only the five focus
states, plus Missouri at 23%, have more than 10% of their monthly sample read.

## Mechanism (built on scope_order.py)

- `scripts/markets/scope_order.py --weekly` adds two layers to the focus states' order, after monthly (layer 3) and
  before every other state:
  - **layer 4: twice a month.** In each paper-month, the fill issue nearest the 1st, about two weeks from the
    monthly issue.
  - **layer 5: weekly.** Every other fill issue.

  A fill issue is one per paper per ISO week with no screen-sample or month_rank-0 issue. If the week has an issue
  outside the monthly sample, that one is used: edition 1 first, then for a daily the weekday of the paper-month's
  monthly issue (or the next weekday after it), then the earliest. Otherwise the week's fall-back issue (month_rank
  1-2) is used and moves into the fill layer. Within a layer, issues go in date order.
- `scripts/queue.py` (`WEEK_FILL_LAYERS`) reads a fill issue only when its paper-decade is open (`screen_state`, and
  `screen_split` for released tasks). Fill issues in pending decades wait. Fill issues in empty decades are never read
  as fill. Nothing else changes: an index without layers 4/5 gives exactly the old candidates in the old order
  (`scripts/tests/test_weekly_fill.py` compares against origin/main's `queue.py` and `scope_order.py`).
- Order inside the five, which is the recommendation: **finish monthly in all five first** (layers 0-3, about 3,200
  issues in open decades, a couple of hours), **then twice a month** in all five, **then weekly**. This is the same
  scope-before-thickness logic as the existing layers. If capacity drops partway, the panel is uniformly biweekly
  instead of weekly for some decades and monthly for others. At the current rate the whole fill takes about a day,
  so the order mostly matters as insurance.
- National work resumes by itself once the five have no open work left. While fill issues of pending decades wait,
  claims fall through to the other states as before, so nobody sits idle.
- To switch it on, run on a queue-state checkout:
  `python3 scripts/markets/scope_order.py --states "Kansas,Nebraska,Iowa,Ohio,Michigan" --weekly --wt <queue-state worktree>`
  and push the index. Old and new `queue.py` are both safe with either index: an old `queue.py` never reads fill
  issues.
- Later, nationally: the same flag with other states in `--states`. Weekly for all states costs about 860k issues
  in all decades, fewer after the screen.

## Caveats

- Staged page images: since 2026-12-09 the GitHub Actions images job (`loc_prep.py`) also stages the open fill issues
  as `<batch>.fill4` / `.fill5` shards, in claim order after the focus states' monthly images
  (`notes/loc_prep_actions.md`: about 290 GB on HF and ~43 hours of the images job for the ~61k issues). Until a shard
  is up, and for fill issues of decades that open later, readers fetch zooms from loc.gov. Bulk regions
  (`bulk_prelocate.py`) cover every issue of a batch, fill included.
- `status.json` scope counts (`issues_total`, `expected_left`) do not count fill issues: `issues_total` (300,501) is the
  monthly sample of every state (screen samples + month_rank 0, `month_sample.py` n_tasks); `issues_done` counts every
  first reading (not `_R`), fill and fall-backs included. Since 2026-12-10 `local_markets.focus` (`queue.py
  focus_progress`) gives per focus state the monthly / twice-monthly (layer 4) / weekly (layer 5) issues done and left,
  split by paper-decade (open, undecided = pending or extend, empty), plus `others` (the other states' monthly sample)
  and `issues_done_in_scope`; the dashboard (`docs/index.html`) shows it as the "focus states" panel.
- Era status in the five-state table is an approximation of `queue.py era_status` (see the script's docstring).

## National fill: thicker panels for every other state (2026-12-11; built, NOT yet applied to the queue)

Owner, 2026-12-11: "I endorse just doing thicker panels for the states we already have if we're not doing anything
else." Built on branch `claude/national-fill`; the queue-state index is not rewritten until the owner settles the
order (the coordinator put the order on hold the same day).

- `scripts/markets/scope_order.py --weekly --fill-others` draws the same weekly fill (`week_fill`) for every non-focus
  paper and puts it at the very end of the index: **all other states' layer 4 (twice a month), then all their layer 5
  (weekly), each by date across states** (no state ahead of another; Illinois/Indiana/Minnesota/North Dakota get no
  priority). The five focus states and every other state's monthly sample keep their order exactly
  (`scripts/tests/test_national_fill.py`). `queue.py` reads the fill, as for the focus states, only in open
  paper-decades (`WEEK_FILL_LAYERS`); empty decades' monthly issues still come after everything (`LATER_PRIORITY`),
  their fill is never read. `defer_noncommercial` keeps the national fill after the non-commercial papers' rows, so
  their monthly sample is not delayed either.
- Illinois/Indiana: the IL/IN staging list (`ilin_stage.py`, `data/markets/ilin_staging/`) is the same `week_fill`
  computation, so its `.fill4/.fill5` shards are exactly the IL/IN fill issues the queue would hand out; loc_prep
  skips shards already on HF.
- status.json `local_markets.focus.national` (`queue.py focus_progress`): per other state and in total, monthly /
  twice-monthly / weekly done and left (open, pending, empty decades). The dashboard shows it below the focus-states
  panel ("Then every other state", with a per-state table).
- Image staging (`loc_prep.py`): other states' twice-monthly shards are staged after every monthly-sample shard with
  open issues (median queue position), at the images job's usual LoC pace; their weekly layer is not staged
  (`LOC_PREP_NATIONAL_FILL`, default `4`); readers fetch those from LoC.

### Counts (queue-state of 2026-12-10 10:12 UTC; per state in `notes/national_fill.tsv`)

Other 49 states (the five focus states excluded). Open = the paper-decade printed a local market; pending = its sample
or extra runs are still being read (nearly every non-focus decade so far); empty = sample and runs found none.

| layer | issues | done | left, open decades | left, pending | left, empty (fill: never read) | days @41k/day (left open + pending) | cost @$0.037 |
|---|---:|---:|---:|---:|---:|---:|---:|
| monthly sample (layers 0-3) | 269,188 | 8,414 | 10,681 | 249,809 | 284 | 6.4 | $9,600 |
| twice a month (layer 4) | 246,769 | 279 | 13,385 | 232,899 | 206 | 6.0 | $9,100 |
| weekly (layer 5) | 537,452 | 3,764 | 25,213 | 508,024 | 451 | 13.0 | $19,700 |

The fill numbers are upper bounds: pending decades that turn out empty drop out (in decided decades so far about 70%
open). Expected fill ≈ 0.7 × 780k ≈ 550k issues, about 13 days and $20k; all of it at most 19 days and $29k after the
~6.4 days of monthly sample left. The focus states at the same snapshot: monthly 1,123 left open, twice-monthly 1,777,
weekly 26,729.

Speed (same machine, warm cache, nice 19, real queue-state checkout, before → after the rewrite): batch-claim pool
(`_claim_pool`, 24 picks) 25.0 / 24.6 s → 26.0 / 25.3 s; status `local_market_progress` 23.4 → 24.7 s;
`scope_order.py --fill-others` itself 45 s; index 36.0 → 34.5 MB.

Staging sizes (4.5 MB a staged page, ~1 market page an issue): open twice-monthly fill now ~13k issues ≈ 60 GB; all
twice-monthly fill if every pending decade opened ≈ 1.1 TB; the weekly layer (not staged) would be ≈ 2.4 TB.

### Open point: fall-backs

As for the focus states, a week whose only unread issue is a month's fall-back (month_rank 1-2) takes that fall-back
into the fill layer, which now sits at the end of the queue. In an open decade a fall-back that is due (the month's
issue had no local report) is then read with the fill rather than right after its month. At the snapshot: 20,611
fall-backs in open decades moved, 232 of them due now (28 in layer 4, 204 in layer 5).
