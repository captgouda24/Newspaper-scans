# Local commodity prices and the arrival of the town's own railroad: first regressions (2026-12-08)

Branch `claude/rail-price-regs`. Script: `scripts/rail/rail_price_regs.py` (30 s). Benchmark download:
`scripts/rail/fetch_chicago_benchmarks.py`. **Short version: the sample that can identify an arrival effect is 4–7
towns. Point estimates say local prices rose 8–10 log points (and the gap to Chicago narrowed by about as much) once
the railroad arrived, but no estimate is distinguishable from zero once you account for how few towns switch, and one
town (Red Cloud, NE) carries most of it.** Treat everything below as a pipeline test and a power calculation, not a finding.

## Data

| input | where |
|---|---|
| Local prices | `queue-state` `results/market_local/*/issue.json`, 15,505 results on 2026-12-08 09:44 UTC (all `issue.json`; no `issue.tsv`), flattened by `scripts/markets/commodities.py flatten` (main's version: product rules from `claude/commodity-lookup`, units, dollars, `[digit]` = `guessed`, `?` = `illegible`) |
| Paper towns | `claude/dun-near-papers` `data/dun_near/paper_towns.csv` (LCCN → town → GNIS id). One town without a GNIS id (Hillsborough OH) is matched to the nearest GNIS place within 5 km |
| Rail arrival | `data/national/town_rail_arrival.csv.gz` (main): 2 km bracket `(earliest_year_lower, earliest_year_upper)`, treated as **[L, U]** (map lag: the true year is often L); 1 km / 3 km brackets; second railroad = 3+ track crossings, bracket `second_rr_year_lower/upper`. Exact years: `output/rail_arrival/pilot_wiki_years.csv` `narrowed_year`, else Atack one-year brackets |
| Benchmark | NBER Macrohistory ch. 4 monthly wholesale prices via FRED (`data/rail_price_regs/chicago_benchmarks.csv`): Chicago wheat, corn, hogs, cattle (whole period), oats and potatoes (1890–); New York creamery butter (1890–1916), eggs (1890–1913). No hay series. Readers record distant-market reports only as headings (no rows), so they cannot serve as a benchmark |

**Price cleaning.** First readings only (Claude check re-reads dropped). Nine products: wheat, corn, oats, potatoes
($/bu), hogs, cattle (live, $/cwt; per-lb quotes × 100), butter ($/lb), eggs ($/doz), hay ($/ton; per-cwt × 20). Rows
dropped: `?` digits or unparseable (1,939), `price_check` ≠ ok (more than 8× off the product's typical price), retail
(`selling`) rows, and rows more than 4× from the product-decade median. Rows with a doubtful digit in brackets are kept
(109 rows) and flagged in `panel.csv.gz` (`guessed`). One observation = median log price of an issue's rows for a
product (grades pooled). 185,122 price rows → 38,278 used → **27,515 issue × product observations, 4,500 issues,
161 papers, 113 towns (IA, KS, MI, NE, OH), 1870–1922.** Product counts are in `sample.md`.

## (1) Sample: who has prices before and after arrival?

Almost nobody. The market_local results cover 1870–1922; for 90 of the 112 rail towns the whole bracket ends before
their first price, and for 104 it starts at or before it. Only 1,333 observations (9 towns) are dated before the town's bracket.

| | towns |
|---|---|
| all towns / rail within 2 km by 1920 | 113 / 112 (never: Nicodemus KS, 13 obs) |
| prices before L **and** after U (strict) | **4**: Toledo IA [1872,1877] (24 obs before, 2 after), Red Cloud NE [1877,1881] (47/106), McConnelsville OH [1881,1889] (105/33), Belding MI [1898,1903] (35/169) |
| prices on both sides of the bracket midpoint | 7 (the 4 + Yale MI, O'Neill NE, Saint Clairsville OH) |
| before and after an exact (Wikipedia) year | 1 (Knoxville IA, 1875) |
| before and after a second railroad | 4 (Independence IA, Emporia, Iola, Wichita KS) |
| stable controls (never rail, or every price 15+ years after U) | 60 |

`fig_sample_timeline.png` shows each town whose bracket ends after its first price: price years against the rail bracket.
`towns.csv` has every town (price years, bracket, counts before/in/after).

## (2) Event study / DiD of log price and of the local–Chicago gap

Specifications: log local price with town FE + product × year-month FE (also town × product FE); log(local/Chicago-or-NY)
gap with town FE + product × year FE + product × calendar-month FE (with product × year-month FE the gap and the log
price regressions are identical, since the benchmark is product × month). SEs clustered by town. Event bins (years
from arrival) `<-10, -10..-6, [-5..-1 ref], 0..4, 5..9, 10..19, 20+`. Timing (a) bracket midpoint; (b) years inside
[L, U] dropped; (c) exact-year towns. "All" uses every town; "clean" uses only switchers and stable controls, because
in the full sample the post-period bins are identified mainly from towns that only ever appear after arrival, i.e. from
comparisons across arrival cohorts.

Post-arrival DiD (coefficient on post; `results.csv` has every term):

| outcome | timing | sample | est | SE | N obs | towns |
|---|---|---|---|---|---|---|
| log price | (a) midpoint | all | 0.078 | 0.055 | 26,931 | 113 |
| log price | (b) drop in-bracket | all | 0.072 | 0.042 | 25,238 | 110 |
| log price | (c) exact year | exact-year + never | −0.030 | 0.020 | 5,668 | 28 (1 switcher) |
| log price, town×product FE | (b) | all | 0.051 | 0.033 | 25,153 | 110 |
| **log price** | **(a)** | **7 switchers + 60 stable** | **0.090** | **0.060** | 11,841 | 67 |
| **log price** | **(b)** | **4 strict switchers + 60 stable** | **0.087** | **0.053** | 11,269 | 64 |
| gap to Chicago/NY | (a) | all | 0.065 | 0.052 | 15,798 | 110 |
| gap to Chicago/NY | (b) | all | 0.075 | 0.047 | 15,051 | 107 |
| **gap** | **(a)** | **switchers + stable** | **0.084** | **0.063** | 7,060 | 66 |
| **gap** | **(b)** | **strict switchers + stable** | **0.105** | **0.066** | 6,762 | 63 |
| log price, 1 km bracket | (b) | all | 0.018 | 0.026 | 25,335 | 110 |
| log price, 3 km bracket | (b) | all | 0.113 | 0.035 | 25,403 | 111 |

Leave one switcher out (clean (b), log price): without Red Cloud 0.009 (0.035); without Belding 0.148 (0.040); without
Toledo 0.093; without McConnelsville 0.091. **The positive estimate is Red Cloud.** With 4–7 treated clusters,
cluster-robust SEs are too small (a wild-cluster bootstrap was not run: the package could not be installed here), so the
true uncertainty is larger than shown.

By product ((a)/(b), all towns, town + year-month FE): wheat 0.014 (0.052) / 0.065 (0.078); corn 0.110 (0.105) /
0.101 (0.067); oats 0.060 / 0.117; hogs 0.106 (0.047) / 0.024 (0.039); cattle 0.138 / 0.006; butter −0.007 / −0.132
(0.096); eggs 0.024 / −0.001; potatoes 0.283 (0.206) / 0.246 (0.177); hay 0.005 / 0.097. Export goods (grain,
livestock) 0.078 (0.056) vs local perishables 0.075 (0.072): no separation.

Event studies (clean sample, log price, (b)): `<-10` 0.006 (0.064); `0..4` 0.030 (0.038); `5..9` 0.033 (0.044);
`10..19` 0.122 (0.051); `20+` 0.081 (0.057). The `-10..-6` bin is empty under (b). Each bin rests on 1–3 switcher
towns (counts in `event_*.csv`, columns `n`, `towns`). Exact-year (c) event study: the ref bin holds one town's few
issues, so its coefficients (e.g. −0.26 at 5..9) are not interpretable.

**Second railroad** (rail towns only; controls = rail towns with no second line by 1920): log price (a) 0.056 (0.032),
(b) 0.000 (0.097); gap (a) 0.075 (0.029), (b) 0.093 (0.072). Four strict switching towns, all in KS/IA. In the (b) event study every bin
is negative relative to the −5..−1 reference (−0.13, −0.09 before; −0.10 to −0.01 after), so the reference years are
unusually high rather than anything changing at the second line: no evidence of a second-railroad effect.

**What is identified.** With town and product × month FE, the post coefficient compares a switching town's prices
before vs after its bracket with the same-month prices of towns whose rail status did not change. Identification rests
on (i) the 4 (strict) or 7 (midpoint) switchers, (ii) arrival timing being unrelated to the town's price trend (no
evidence either way: there is at most one pre-bin per design and it has 1 town), (iii) the Atack bracket being right
(the 1 km vs 3 km contrast, 0.02 vs 0.11, shows that which towns count as "on the line" matters). The sign is what
Donaldson–Hornbeck / the trade-cost story predicts for a farm-gate price (local price rises toward the Chicago price
less freight), but it is not established here.

## (3) Cross-town dispersion by rail status

- |log price − leave-one-out product × month mean| (cells with 3+ towns), on rail status ((b) timing):
  −0.066 (0.034) with product × month FE; 0.009 (0.027) adding town FE. Rail towns are closer to the cross-town mean,
  but not within town.
- |log gap to Chicago/NY|: −0.110 (0.057) without town FE; 0.032 (0.039) with.
- Town pairs, same product and month (132,084 pairs, two-way clustered by both towns): |Δ log p| is 0.045 (0.017) lower
  when one town has rail and 0.071 (0.018) lower when both do, holding log distance (+0.075 per log km, SE 0.005)
  fixed. This is cross-sectional (mostly the 1870s–80s, when non-rail towns existed), so rail towns may differ in other ways.
- `fig_dispersion_sd.png` (`dispersion_sd_by_product_year.csv`): SD of log price within product × year across rail vs
  not-yet-rail towns, cells with 3+ towns in both groups (25 cells): most points sit at or below the 45° line, i.e.
  lower dispersion among rail towns.

## Figures

- `fig_event_logp_clean.png`: log price event study, switchers vs stable controls, timings (a) and (b)
- `fig_event_gap_clean.png`: same for the gap to Chicago/NY
- `fig_event_logp.png`, `fig_event_logp_townXprod.png`, `fig_event_gap.png`: all towns, timings (a), (b), (c)
- `fig_event_second_rr.png`: second railroad, timing (b)
- `fig_sample_timeline.png`: price years vs rail bracket per town
- `fig_dispersion_sd.png`: cross-town dispersion, rail vs no rail

Files: `panel.csv.gz` (analysis panel), `towns.csv`, `sample.md`, `results.csv` (every coefficient), `event_*.csv`.

## What would most improve it

1. **Pre-arrival prices.** This is the main problem: digitized papers in these five states mostly start after the
   railroad. More towns with pre-arrival prices means (i) finishing the queue for the rest of the US, where western and
   southern towns got lines 1880–1915 while their papers ran (Dakotas, Oklahoma, Texas, Washington, Montana; the
   1911–1920 DH additions); (ii) papers before 1870 (scope starts 1870; the Midwest's arrival wave is the 1850s–60s).
   A quick count from `data/national/town_rail_arrival.csv.gz` × Chronicling America title-years of towns whose
   bracket lies inside their paper run would size this before reading anything.
2. **Exact arrival years** for the switchers and their neighbours (Poor's Manual "new mileage", Railroad Gazette track
   laying, the town paper's own "first train" item): with 4–8-year brackets, (b) throws away the years around the event.
3. **More issues per switcher town**: the monthly sample gives ~12 issues a year; for the handful of switchers, reading
   every issue around arrival is cheap and would tighten the within-town comparison.
4. A **benchmark for 1870s oats, butter, eggs, hay** (Cincinnati / Chicago Board of Trade annual reports) so the gap
   regressions use all nine products.

## How the market-access approach would extend this (see `notes/market_access.md`)

This regression uses one bit of the network: whether a line passes within 2 km of the town. Market access
(Donaldson–Hornbeck 2016; `scripts/maps/26_market_access.py`) replaces it with a continuous measure,
MA_o,t = Σ_d P_d,t c_od,t^−θ, and has three advantages here:

- **Many more "events".** Every town's MA changes whenever a line opens anywhere nearby, not only at its own depot, so
  the 100+ towns that already had a line in 1870 still get within-town variation (branch lines, connections, the
  1870s–80s western build-out that cut the cost to Chicago). The thin-switcher problem largely goes away.
- **The right price prediction.** For goods sold to Chicago, theory predicts p_local = p_Chicago − τ_o,Chicago, so the
  natural regressor for the gap is the least-cost freight cost to Chicago (or to the nearest of the big markets in
  `data/market_cities.csv`) from the same network, c_o,Chicago,t; for local goods (butter, eggs, hay), MA itself.
  The gap regression above becomes log(p_local/p_Chicago) on log c_o,Chicago,t with town and product × month FE.
- **Spillovers and a placebo.** Neighbours' rail changes a town's MA without a line reaching it; the own-depot effect
  (this study) and the network effect can be separated. Pairwise price gaps can be regressed on the pair's bilateral
  least-cost cost c_ij,t (a Donaldson-style price-gap test), which is what the pair regression in (3) approximates with
  distance and rail dummies.

What it needs: the current MA covers 1900–1925 (Atack 1898/1903/1911 + DH 1920) for 1,220 newspaper places. For the
1870s–80s, where most price observations and nearly all switchers are, the same Dijkstra on Atack benchmarks 1868–1893
(the `rail_atack_*_edges` builder, `scripts/maps/22_national_atack_edges.py`, run for those years), with county
populations from the 1870/1880/1890 censuses, and annual interpolation inside each benchmark interval — which brings
back the same bracket problem, now for every segment rather than each town.
