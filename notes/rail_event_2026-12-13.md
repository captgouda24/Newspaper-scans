# Before and after the railroad: what changes in a town's market prices and in its newspaper? (2026-12-13)

Branch `claude/rail-event` (not merged: these are pipeline scripts). Scripts `scripts/rail_event/` (prep, counts,
rail_event). Outputs `output/rail_event/` (main timing) and `output/rail_event/timing_mid/` (robustness timing).
Data: a fresh canonical build from the queue of 2026-12-13 02:56 UTC (`2026-12-13+main.e83bb4e679+queue.179e066100`,
2,099,985 quotes, 171,747 read issues, Nebraska county-archive papers included), on Hugging Face at
`market_local/analysis/rail_event_2026-12-13/build/`.

## The short version

1. **Very few towns have price readings from before their railroad.** Only **18 towns** (16 within ±5 years) have
   local farm prices both in the ten years before and the ten years after the railroad reached them, in 14 states.
   **Nebraska has just 2 (Crete, Neligh)**, despite 70 Nebraska towns with papers: almost every Nebraska paper we have
   (Chronicling America and the county archives alike) starts printing prices after its town already had a railroad,
   and the county-archive runs mostly start in the late 1880s–1890s, after the 1870s–80s railroad boom. So the
   Nebraska-only price event study cannot be done; the Nebraska numbers below rest on 2 towns (4 with the looser
   timing) and are shown only for completeness.

2. **The clearest finding is on the newspaper side: the railroad brings the farm price column.** Across 77 towns whose
   papers were read on both sides of the arrival, the share of issues that print prices paid to farmers (grain, hogs,
   butter, eggs bought by local dealers) rises by **14 percentage points (SE 4.4; wild-bootstrap p = 0.01)** from a
   base of about 10% before the railroad. The jump is immediate (+24 pp in the first two years, +18 pp in years 3–4)
   with **no pre-trend** (the four pre-arrival bins are all within ±8 pp of zero), then fades relative to other papers
   by years 5–10 (`fig_event_buy_side.png`). Before the railroad, the "market" a paper prints is often a *retail*
   list (what the store charges for sugar, coffee, calico: e.g. Red Cloud, NE, 1874–76 "Red Cloud Retail Market");
   after it, the paper prints what grain buyers pay. Whether the paper has any local market report at all moves less
   and noisily (+4 pp, SE 6). In the 6 Nebraska towns with read issues on both sides, the buy-side column appears in
   +28 pp more issues (SE 11), but 6 towns is too few for a reliable p-value (wild p = 0.25).

3. **Local farm prices, relative to the same month's prices in other towns, fell rather than rose after the railroad,
   by about 8 log points (SE 3.1; wild-bootstrap p = 0.09; 17 switching towns, ±10 years).** Equivalent statement: the
   gap to Chicago widened by 7 log points (SE 2.9, wild p = 0.17, months with a Chicago/NY benchmark), and the
   absolute gap grew by 3.4 points (SE 1.9). This is **not** robustly different from zero (with 17 clusters the wild
   bootstrap is the honest p-value), and it is the opposite of the textbook prediction (railroad raises the farm-gate
   price toward the city price less freight). It holds when any one town is dropped (range −5.4 to −9.0) and with
   the looser bracket-midpoint timing (−5.1, SE 2.3, wild p = 0.10, 25 towns). Part of it is that the two years just
   before the bracket (the reference) sit high: the pre-arrival bins −6..−3 are themselves −6 to −7. Read it as "no
   sign that the railroad raised local prices relative to other towns within ten years", not as a negative effect.
   By product (±10 years, all states): wheat −2 (SE 3, 16 towns), corn −13 (7, 14), oats −8 (5, 16), hogs +13 (10, 12),
   butter −15 (9, 14), eggs −9 (7, 14) (`fig_did_by_product.png`).

4. **Volatility, seasonality and co-movement with Chicago: nothing detectable.** Month-to-month price changes
   +1.3 log points (SE 1.5; 15 towns); seasonal amplitude (max − min within the year) +6 (SE 7; only 6 towns have 4+
   months a year on both sides); pass-through of monthly Chicago changes +0.12 (SE 0.15) on a pre-arrival base of
   0.36 (15 towns); within-year co-movement in levels +0.23 (SE 0.17). All signs point to *more* integration with
   Chicago after the railroad, none is distinguishable from zero.

5. **A second railroad changes nothing visible.** Among towns already on a line, local prices relative to other towns
   +2 (SE 4; 19 towns switching within ±10 years); absolute gap to Chicago −7 (SE 3, wild p = 0.17).

6. **Extra, and better supported than the railroad results: harvest failures show up clearly in Nebraska and Kansas
   prices.** In the drought crop years 1890/91 and 1894/95 the local corn price rose relative to Chicago by
   **31 log points in Nebraska (SE 7; 16 of 47 towns observed in those years)** and **27 in Kansas (SE 5; 9 of 22)**,
   comparing each town with itself in other crop years 1885–1900. Wheat rose less (+11 NE, +7 KS) and hog prices
   *fell* (−5 in both: farmers sell off hogs they cannot feed). In the grasshopper years 1874/75–1876/77 corn rose
   +9 (NE, SE 2, 5 towns) and +18 (KS, SE 18, 6 towns), wheat +9 in Kansas (SE 3): same direction, far fewer towns
   (`fig_ne_ks_gap_by_year.png`, `grasshopper_drought.csv`). In the cross-section, towns that got their railroad
   recently price 12–14 points below towns with an old railroad in the same month (1–19 years vs 30+; ~80–200 towns
   per group), but in Nebraska alone there is no gradient (−3 to +2): rail age mostly proxies for being on the frontier.

## How many towns identify each estimate

| estimate (±10 years, main timing) | switching towns | control towns | estimate | SE | wild-bootstrap p |
|---|---|---|---|---|---|
| local price vs other towns, 6 products | 17 | 246 | −0.080 | 0.031 | 0.09 |
| gap to Chicago/NY (benchmark months) | 17 | 244 | −0.071 | 0.029 | 0.17 |
| absolute gap to Chicago/NY | 17 | 244 | +0.034 | 0.019 | 0.22 |
| same, switchers only, no controls | 17 | 0 | −0.035 | 0.020 | 0.19 |
| month-to-month volatility | 15 | 157 | +0.013 | 0.015 | 0.65 |
| seasonal amplitude | 6 | 111 | +0.064 | 0.069 | 0.69 |
| pass-through of Chicago monthly changes (post × Δ Chicago) | 15 | 0 | +0.12 | 0.15 | – |
| issue prints farm buying prices | 77 | 638 | **+0.141** | **0.044** | **0.010** |
| issue has a local market report | 77 | 638 | +0.043 | 0.062 | 0.55 |
| products quoted per issue (of 9) | 77 | 638 | +0.58 | 0.47 | 0.34 |
| buy-side share of local quotes (issues with quotes) | 50 | 327 | +0.32 | 0.19 | 0.22 |
| Nebraska: price vs other towns | 2 | 18 | +0.056 | (2 clusters) | – |
| Nebraska: prints farm buying prices | 6 | 21 | +0.28 | 0.11 | 0.25 |
| second railroad: price vs other towns | 19 | 221 | +0.020 | 0.040 | 0.70 |

±5-year windows give the same picture (price −6.5, SE 3.4, 15 towns; buy-side column +16 pp, SE 6, wild p = 0.015, 60
towns). Every coefficient, window and sample (all, ne, ne_ca, ne_portal, not_ne) is in `output/rail_event/results.csv`;
event-time coefficients with the number of switching towns per bin in `event_coefs.csv`.

**Nebraska, county archives vs Chronicling America.** The price event study has 0 Chronicling America and 2
county-archive switching towns in Nebraska, so no comparison is possible. For the newspaper side, the 3 Nebraska CA
towns with read issues on both sides (Red Cloud with 113 pre-rail issues; Dannebrog and O'Neill with 1 each) show the buy-side column appearing (+27 pp, SE
11); the 3 county-archive towns (Crete, Neligh, Osceola) have 3–7 pre-rail issues each, too few to say anything (`fig_event_buy_side_ne_sources.png`). Outside Nebraska
the price estimates are close to the pooled ones (−6.1, SE 3.4, 15 towns).

## Figures (in `output/rail_event/`)

- `fig_event_buy_side.png`: **the newspaper starts printing prices paid to farmers when the railroad arrives** (best figure)
- `fig_event_price_gap.png`: local price relative to other towns (= gap to Chicago), event time, pre-trends
- `fig_timeline.png`: the 18 towns with prices on both sides: years with prices vs the rail-arrival bracket
- `fig_ne_ks_gap_by_year.png`: Nebraska and Kansas price gap to Chicago by crop year, grasshopper and drought years marked
- also `fig_event_absgap.png`, `fig_event_gap_raw.png`, `fig_event_volatility.png`, `fig_event_seasonal_amp.png`,
  `fig_event_market_column.png`, `fig_event_n_products.png`, `fig_event_buy_share.png`, `fig_event_second_rr.png`,
  `fig_did_by_product.png`; the same set with the midpoint timing in `timing_mid/`.

Tables: `counts.md` / `counts_by_state.csv` / `towns_before_after.csv` (which towns have readings before and after,
±5 and ±10, by state, for prices, market reports and any read issue), `results.csv`, `event_coefs.csv`,
`leave_one_out_price.csv`, `rail_age_cross_section.csv`, `grasshopper_drought.csv`, `ne_ks_gap_by_year.csv`.

## What was done (methods in plain terms)

- **Prices**: the conventions of the 2026-12-13 descriptive regressions (`scripts/descriptive_regs/prep.py`
  `build_ma_panel`): quotes for the paper's own town, farm buy side (`analysis_default`), standard units ($/bu wheat,
  corn, oats; $/cwt live hogs; $/lb butter; $/doz eggs), `price_check` ok, rows more than 4× from the product-decade
  median dropped, one observation = median log price of an issue's quotes for a product; rows flagged
  `flag_years_ago_reprint` (6,113 incl. `flag_duplicate_report`) dropped. Benchmark: NBER Macrohistory Chicago
  (wheat, corn, oats, hogs) and New York (butter 1890–1916, eggs 1890–1913) monthly prices (`data/ref/chicago_benchmarks.csv`).
- **Rail dates**: `papers.rail_first_year_lower/upper` (Atack railroad GIS + Donaldson–Hornbeck 1920, first line
  within 2 km of the town, `data/national/town_rail_arrival.csv.gz`), towns the build could not match filled by name +
  state; replaced by the hand-read Wikipedia year where one exists (34 towns, `output/rail_arrival/pilot_wiki_years.csv`).
  Atack dates are brackets between map years ([1872, 1877], [1877, 1881], [1881, 1889]…). **Main timing**: years inside the
  bracket are dropped; "before" counts from the bracket's first year, "after" from its last, so every "before" year
  surely had no railroad and every "after" year surely had one. **Robustness** (`timing_mid/`): arrival = bracket
  midpoint, no years dropped (more towns, more misdated years).
- **Regressions**: switching towns (observations on both sides within the window) against control towns whose rail
  status never changes while observed (no line by 1920, or always 10+ years after arrival). Fixed effects: town ×
  product and product × year-month for prices (so the estimate equals the change in the gap to Chicago), town × product
  and product × year for seasonal amplitude, paper and year for the newspaper side. SEs clustered by town; with few
  switching towns, the wild-cluster bootstrap p-value (Rademacher, 999 draws, restricted) is the one to trust.
  Event-time bins of two years, reference = the two years before the bracket.

## Caveats

- **Rail dates are approximate.** Atack brackets are 4–8 years wide in the 1870s–80s; checked against Wikipedia, the
  true year falls inside the bracket about 70% of the time and is often the bracket's first year (maps lag). Dropping
  the bracket years protects the before/after split but discards the years right at arrival; the midpoint timing
  gives the same signs.
- **Which towns have papers before the railroad is not random.** Towns with a paper (and a market report) before the
  railroad are older, larger, or were already trading by river or wagon road (Sainte Genevieve on the Mississippi,
  Manitowoc on Lake Michigan, Olympia on Puget Sound). The newspaper-side result is partly *about* this selection: a
  farm-price column is a sign of a grain trade, which the railroad brings.
- **Composition**: the pooled price estimate mixes products whose availability changes (butter and eggs are quoted
  more after the railroad), and controls are concentrated in 1880–1910. Product-specific fixed effects
  absorb level differences, not changes in which products are quoted.
- **Small N**: 17 switching towns for prices, many with only a handful of pre-arrival readings (Cottonwood ID: 1;
  Pickens SC: 3; Ellsworth ME: 10). The ±5 and ±10 windows, leave-one-out and the two timings agree, but cluster SEs
  with this few towns are too small; Nebraska price results (2 towns) are not interpretable.
- **More data would help mostly outside Nebraska**: 109 towns have digitized issues on both sides of their railroad
  (±10 years) and 78 have read issues on both sides; ~35,000 held pre-arrival issues are not yet read (almost none in
  Nebraska, where the pre-rail issues are already read or do not exist). Reading those could raise the number of
  price-side switching towns from 18 towards ~100 at most (not every paper prints prices).
- **Drought/grasshopper estimates** compare a town with itself in other crop years; they say nothing about the cause
  beyond timing, and the grasshopper cells have 3–6 towns.

## Reproduce

```
python3 scripts/dataset/build.py --queue <queue-state checkout> --out BUILD      # ~30 min, ~5 GB RAM
python3 scripts/rail_event/prep.py BUILD PREP
python3 scripts/rail_event/counts.py PREP output/rail_event
python3 scripts/rail_event/rail_event.py PREP output/rail_event                  # ~5 min
TIMING=mid python3 scripts/rail_event/rail_event.py PREP output/rail_event/timing_mid
TIMING=mid python3 scripts/rail_event/counts.py PREP output/rail_event/timing_mid
```
