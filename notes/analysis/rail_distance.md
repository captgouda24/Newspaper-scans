# Farm prices and distance along the railroad: descriptive regressions

## Rerun on the 2026-12-16 dataset (2026-12-17)

Everything below section "Short version" of the original note (2026-12-11) is kept for the record. The outputs in
`output/rail_distance/` and `data/rail_distance/town_rail_dist.csv.gz` are now the rerun. Nothing in the scripts changed.

- **Data.** Dataset `2026-12-16+main.0608525c4b+queue.683e5c8bda`. Rail distances for 2,117 papers (was 753). Buy panel:
  942 towns, 118,708 town-product-months (was 446 and 75,193). West of Chicago: 237 towns (was 140), 89 of them in
  Nebraska; the new towns come from more issues read and from the state portals (Nebraska Advantage/UNL, GA, OK, TX, SC).
- **Not a location fix.** The old regressions already used every paper's own coordinates; only 4 of the old 446 towns
  moved more than 10 km under the new paper-county link (`data/link/paper_county_year.csv.gz`).
- **Soil controls did not grow.** `data/gaez/link/lccn_year_measures.csv.gz` still covers the 341-paper link, so the
  soil specifications (`e_gaez_*`) have 99 western towns (was 91). They need the soil measures rebuilt on the new link.

Per 100 rail miles to Chicago, coef ×100 (SE), commodity × year-month FE; west of Chicago unless noted:

| | old (12-11) | rerun (12-17) | rerun, no Nebraska |
|---|---|---|---|
| pooled, 8 goods | −0.90 (0.60), 140 towns | **−1.68 (0.54)**, 237 | −1.00 (0.53), 148 |
| pooled, gap to Chicago/NY | −1.27 (0.56) | −1.71 (0.51) | |
| export goods / local goods | −1.14 (0.80) / −0.30 (0.70) | **−2.08 (0.72)** / −0.71 (0.55) | |
| pooled, + state FE | +0.24 (1.15) | +0.67 (0.86) | |
| wheat | −1.66 (0.60), 125 towns | **−2.60 (0.54)**, 218 | −1.32 (0.70), 132 |
| wheat, + state FE | −3.12 (0.63) | −2.64 (0.45) | −2.76 (0.75) |
| wheat 1880s | −4.61 (0.71) | −4.57 (0.62) | −3.70 (0.76) |
| wheat 1890s | −3.12 (0.90) | −3.85 (0.72) | −2.28 (0.92) |
| wheat 1900s | −1.69 (0.65) | −2.39 (0.62) | −0.87 (0.86) |
| wheat 1910–22 | −0.45 (0.61) | **−1.76 (0.53)** | −0.26 (0.55) |
| corn | −2.06 (1.43) | −3.46 (1.30) | |
| rail and straight-line together (rail / crow) | −1.16 (5.63) / +0.30 (6.20) | −4.62 (2.32) / +3.39 (2.47) | |
| all US, rail miles to New York | −1.58 (0.20), 429 towns | −1.46 (0.18), 920 towns | |

What changed:
- **The gradient is steeper and now significant when pooled.** The export/local split is clearer (−2.1 vs −0.7).
- **"Gone by the 1910s" no longer holds in the full sample, but that is Nebraska.** Without Nebraska the 1910s wheat
  gradient is still zero (−0.26, SE 0.55) and the 1900s is −0.87 (0.86). Nebraska towns keep a steep gradient into the
  1910s. The Nebraska-heavy sample is the thing to report with and without.
- **Within-state wheat gradient is stable** (−2.6 to −2.8 with state FE, with or without Nebraska): it is not a
  between-state artifact.
- **State FE still kill the pooled gradient** (+0.67, SE 0.86); corn and oats still turn positive within state.
- **Rail vs straight-line: a hint, not a result.** With both in, rail is −4.6 (2.3) and straight-line +3.4 (2.5).
  Correlation across towns is still about 0.99, so this rests on circuity alone.
- East of Chicago barely changed (64 → 68 towns).

Reproduce: the four commands in "Reproduce" below, with `prices.parquet` and `papers.parquet` from HF
`market_local/dataset/latest/` (version above) and `lccns.csv` = every lccn with a home-tier quote of the eight
products (2,117). `output/rail_distance/tools/make_tables.py results.csv tables.md` writes the tables.

## Original note (2026-12-11)

Branch `claude/rail-distance-regs`. Descriptive only: nothing here is causal, and the land-fertility instrument the
owner wants is not built yet (section 7 lists what it has to deal with).

## Short version

- **Wheat is the clean case.**
  - Towns west of Chicago: each extra 100 rail miles to Chicago goes with a farm-gate buying price **1.7% lower**
    (SE 0.6; 5,798 town-months, 125 towns). Against Chicago's own price (the gap), it is **2.5% lower** (SE 0.6).
  - Across all US price towns, using rail miles to **New York**: **2.4% lower per 100 miles** (SE 0.18; 294 towns).
    Distance to New York explains a third of the within-month variation in wheat prices (within R² 0.32).
- **The gradient is steepest in the 1880s and gone by the 1910s.** For wheat west of Chicago, per 100 rail miles:
  - 1880s: −4.6% (SE 0.7), which is 3.2¢ a bushel, about **1.1¢ per ton-mile**. That is roughly what railroads
    charged on average then.
  - 1890s: −3.1% (0.9), about 0.55¢ per ton-mile.
  - 1900s: −1.7% (0.65), about 0.36¢ per ton-mile.
  - 1910–22: −0.5% (0.6), about zero.
  - After the 1880s the gradient is well below average freight rates (ICC average about 0.75–0.95¢ per ton-mile;
    Donaldson–Hornbeck's rail rate 0.63¢). That fits rates that taper on long hauls, western towns selling to Kansas
    City, Omaha or Minneapolis rather than Chicago, and markets converging.
- **Pooled over the eight goods, the gradient is small.** West of Chicago it is −0.9% per 100 rail miles (SE 0.6)
  with commodity × month FE, and −1.3% (0.6) for the gap. Wheat, corn, hogs, butter and eggs slope down. Oats and
  cattle are flat. Potatoes slope **up** (+4.9%, SE 2.2), as expected if the Plains imported potatoes.
- **The export-vs-local contrast is weak, not the clean split predicted.**
  - Export goods −1.1% (0.8) vs local goods −0.3% (0.7).
  - Butter (−2.1%) and eggs (−1.3%) have gradients as large as wheat's, and theirs get steeper after 1900 (refrigerator
    cars and creameries turned western butter and eggs into goods shipped east).
- **East of Chicago (Ohio, Michigan, Indiana), prices rise with distance from Chicago.** Wheat is +1.9% per 100 miles
  (0.6). These towns price off the seaboard: against rail miles to New York, wheat is −1.0% (0.5), eggs −3.9% (1.0),
  butter −5.3% (2.2). Chicago distance is the right regressor only west of Chicago.
- **Rail miles and straight-line miles cannot be told apart in this sample.**
  - Their correlation across towns is 0.993; rail miles run 1.13× the straight line at the median town.
  - With both in the regression, neither is significant.
  - The data give no evidence that distance *along the railroad* matters more than distance as the crow flies.
- **Wagon distance cannot be estimated in this sample.** Median paper town is 0.27 miles from an open line, and only
  16 of 204 North Central towns are over 5 miles away. Hogs (−4.1% per 10 wagon miles, SE 0.5) and cattle (−4.7%,
  1.1) slope down; grains are noise.
- **The pooled gradient is across states, and soil controls change it.**
  - With state FE, the pooled gradient west of Chicago goes to +0.2% (1.1). Wheat survives at −3.1% (0.6); corn and
    oats turn positive.
  - Adding soil/suitability controls (six states only) steepens it from −0.7% to −4.2% (0.8). Land quality is
    correlated with rail distance, which is exactly the problem the instrument has to solve.
  - With town FE (identification only from network changes), the estimate is uninformative (+1.1%, SE 4.2).

## 1. Measuring distance along the railroad

`scripts/rail/rail_network_distance.py` → `data/rail_distance/town_rail_dist.csv.gz` (lccn × year, 1870–1911; about
5 min, 4 cores).

- **Network.** Atack 1826–1911 railroad GIS (`data/raw/maps/atack/RR1826-1911Modified103123.zip`); lines with
  `InOpBy` ≤ year.
  - Geometry is densified to 500 m and vertices are snapped to a 50 m grid (1.29 M vertices).
  - Each of the 3,700 dangling line ends is joined to the nearest vertex of another line within 1.5 km (3,685
    connectors). A connector opens when both of its lines are open.
  - Edge weight is track miles. Distances come from scipy Dijkstra (networkx is not installed here, and the scipy
    sparse graph is the same thing, faster).
- **Town distance.** min over open vertices within (wagon + 8 km) of [straight-line access + network miles].
  - **Wagon** = straight-line miles to the nearest open line vertex.
  - Coordinates are the `papers` lat/lon.
  - After 1911 the 1911 network is used.
- **Markets.** The ten interior terminal markets, plus New York, kept separately for towns east of Chicago:
  Chicago, Kansas City, Omaha, St. Louis, Minneapolis, Milwaukee, Toledo, Detroit, Cincinnati, Buffalo.
  - "Nearest terminal" = least rail miles among the ten. All ten are used for every good; they were not split by
    commodity flows. That is crude: Omaha's stockyards date from 1884, and Toledo, Detroit and Buffalo are grain and
    lake ports rather than livestock markets.
  - The nearest terminal for North Central towns: west of Chicago, Omaha 42, Kansas City 34, Minneapolis 32,
    St. Louis 13, Chicago 12, Milwaukee 7; east, Toledo 30, Cincinnati 20, Detroit 10, Chicago 3, Buffalo 1.
- **Checks.**
  - Circuity (rail / straight-line to Chicago) is 1.04–1.58 (median 1.13) for North Central price towns
    (`fig_rail_vs_crow.png`).
  - Examples, 1900: Red Cloud NE 658 rail mi (578 straight); Emporia KS 541 (510), nearest market Kansas City 109;
    Wichita 632.
  - Towns not reachable from Chicago: 308 in 1870 → 79 in 1881 → 9 by 1893 → 2 in 1911. Almost all are in the
    Pacific Northwest and Mountain West before the Northern Pacific was finished (1883), so this is mostly real.
    These town-years are dropped.
- **Caveat: Atack's years are lumpy.** `InOpBy` comes from benchmark maps. Cumulative track is 35.8k miles in 1871
  and 66.1k in 1872; 76.4k in 1880 (the US had about 93k); 99.4k in 1888 and 151.4k in 1889.
  - Lines built between benchmarks enter late, by up to about 7 years.
  - 1870–71 is the worst case: a robustness check dropping those years (`e_from1872`) gives the same pooled
    estimates.
  - For cross-town gradients this matters little. For within-town timing it matters a lot (`claude/rail-arrival`
    brackets have the same problem).
- **Not modelled.** Water routes are left out: Great Lakes shipping from Chicago, Milwaukee, Toledo and Detroit,
  canals, and the Ohio and Mississippi. So is gauge, which matters for 1870s narrow-gauge lines. Freight *cost*
  (rates that taper with haul length, transshipment) is not modelled either; this is miles.
  Donaldson–Hornbeck county freight costs (`claude/rail-price-regs`, `data/market_access/`) are the cost-based
  alternative, but they are county-centroid and decadal at 1890 rates. Miles along the actual network were feasible,
  so this note uses them.

## 2. Sample

- **Source.** `prices.parquet`, dataset `2026-12-11+main.8d1fed89fa+queue.fff0e9397e` (HF `market_local/dataset/latest/`).
- **Quotes kept.**
  - `place_tier == home`; products wheat, corn, oats, potatoes ($/bu), hogs_live (dressed dropped) and cattle ($/cwt),
    butter ($/lb), eggs ($/doz).
  - `unit_std` = the product's standard unit; `price_check == ok`; `price_flag` ok, inferred or guessed;
    `price_std_best`.
  - Within 3× of the product-year median, which trims unit slips.
- **Sides.**
  - **Buy** = `analysis_default == 1`: 305,902 quotes.
  - **Sell** = `price_side == sell`: 30,244 quotes, mostly butter, eggs, potatoes and corn; too thin for grains and
    livestock.
- **Unit of observation.** The median log price of a town's quotes in a month: papers and grades pooled, median 3
  quotes. Buy: 75,193 town-months, 446 towns. Sell: 9,392 town-months, 203 towns.
- **Benchmark.** `data/ref/chicago_benchmarks.csv` (NBER via FRED).
  - Chicago: wheat, corn, hogs and cattle from 1870; oats and potatoes from 1890.
  - New York: butter 1890–1916; eggs 1890–1913.
- **Samples.**
  - **west_nc**: North Central states (OH IN IL MI WI MN IA MO ND SD NE KS), towns west of Chicago's longitude.
    38,098 town-months, 140 towns. This is the main sample.
  - **east_nc**: the same states, east of Chicago. 31,272 town-months, 64 towns: Ohio, Michigan, Indiana.
  - **all_us**: 74,643 town-months, 429 towns.
- **Clustering.** SEs are clustered by county (paper state + county; 137, 60 and 404 clusters). Clustering by town
  gives the same SEs (`e_cluster_town`).

Town-months by product and decade (buy, all states):

| | 1870s | 1880s | 1890s | 1900s | 1910–22 |
|---|---|---|---|---|---|
| wheat | 3,248 | 2,343 | 1,936 | 2,549 | 2,244 |
| corn | 3,389 | 2,391 | 2,237 | 3,011 | 2,321 |
| oats | 3,200 | 2,403 | 2,055 | 2,783 | 2,369 |
| hogs | 1,278 | 1,214 | 1,232 | 2,004 | 1,676 |
| cattle | 833 | 883 | 1,244 | 1,598 | 915 |
| butter | 1,414 | 1,236 | 1,662 | 2,254 | 2,065 |
| eggs | 1,490 | 1,328 | 1,675 | 2,279 | 2,223 |
| potatoes | 1,262 | 1,181 | 1,416 | 1,465 | 887 |

## 3. Pooled results (buy side; coefficient × 100 = % per 100 rail miles; SE in parentheses)

All with commodity × year-month FE, which absorb the Chicago price, unless noted. Within R² is net of the FE; the
overall R² (0.96–0.98) is almost all FE. The complete list is in `output/rail_distance/tables.md` and
`results.csv` (every term, N, towns, clusters, R², within R²).

| spec | west of Chicago | east of Chicago | all US |
|---|---|---|---|
| (a) log p on rail miles to Chicago /100 | **−0.90 (0.60)** | +2.22 (1.28) | +0.57 (0.50) |
| (a) log p on log rail miles (elasticity ×100) | −4.71 (2.36) | +6.08 (3.12) | −0.07 (2.19) |
| (a) straight-line miles /100 instead | −1.02 (0.67) | +2.73 (1.54) | −0.03 (0.59) |
| (a) rail and straight-line together: rail / crow | −1.16 (5.63) / +0.30 (6.20) | −0.45 (4.67) / +3.22 (5.64) | +11.4 (1.4) / −13.7 (1.7) |
| (a) rail miles to **New York** /100 | −1.39 (0.75) | −2.90 (1.06) | **−1.58 (0.20)** |
| (b) gap to Chicago/NY, product × calendar-month FE | −1.27 (0.56) | +3.68 (1.40) | +0.06 (0.47) |
| (b) gap, + product × year FE | −1.18 (0.60) | +2.26 (1.33) | +0.09 (0.46) |
| (c) nearest of 10 terminals /100 | −0.33 (1.47) | +2.58 (1.98) | +2.51 (0.65) |
| (c) Chicago + nearest terminal | −0.95 (0.52) / +0.30 (1.32) | +1.54 (1.66) / +1.57 (2.55) | −1.65 (0.76) / +4.30 (1.03) |
| (c) Chicago + wagon /10 mi | −0.91 (0.61) / +0.31 (2.55) | +2.26 (1.30) / −2.39 (2.58) | +0.56 (0.50) / +0.08 (0.35) |
| (d) export goods / local goods | −1.14 (0.80) / −0.30 (0.70) | +2.14 (1.39) / +2.38 (1.79) | +0.60 (0.60) / +0.48 (0.44) |
| (e) + product × state FE | +0.24 (1.15) | +1.97 (1.29) | +1.78 (0.74) |
| (e) export / local, + state FE | +0.94 (1.35) / −1.51 (1.25) | +2.45 (1.45) / +1.01 (1.73) | +2.35 (0.85) / +0.43 (0.89) |
| (e) stale-reprint town-months dropped | −0.96 (0.59) | +2.47 (1.28) | +0.62 (0.50) |
| (e) labelled-side quotes only | −1.16 (0.75) | +2.20 (1.30) | +0.63 (0.57) |
| (e) years ≤ 1911 (no network capping) | −0.89 (0.65) | +2.36 (1.41) | +0.75 (0.53) |
| (e) years ≥ 1872 (Atack 1870–71 thin) | −0.88 (0.61) | +2.14 (1.32) | +0.33 (0.47) |
| (e) soil sample, no controls | −0.69 (0.64) | +2.01 (1.33) | −2.45 (0.50) |
| (e) soil sample + NCCPI, corn and oats suitability | **−4.23 (0.84)** | −0.31 (1.46) | −2.89 (0.76) |
| (g) + town FE (network changes only) | +1.09 (4.18) | +0.37 (7.43) | −0.91 (1.39) |

- **Sample sizes.**
  - West: N 38,098, 140 towns, 137 county clusters, within R² 0.006.
  - East: N 31,272, 64 towns, 60 clusters.
  - All US: N 74,643, 429 towns, 404 clusters.
  - The soil sample is the six states of `claude/gaez`: 91 towns west, 59 east, 151 in all.
- **"All US" mixes regimes.** It puts eastern towns, which price off New York, together with western towns, which
  price off Chicago. That is why the rail and straight-line horse race explodes there: +11 and −14 is collinearity,
  not a finding.

## 4. By commodity, west of Chicago (buy; % per 100 rail miles)

| | wheat | corn | oats | hogs | cattle | butter | eggs | potatoes |
|---|---|---|---|---|---|---|---|---|
| (a) rail miles to Chicago | **−1.66 (0.60)** | −2.06 (1.43) | +0.31 (1.35) | **−1.31 (0.46)** | −0.98 (0.92) | −2.09 (1.12) | **−1.25 (0.51)** | +4.87 (2.16) |
| (a) elasticity, log miles (×100) | −6.8 (2.6) | −11.0 (5.5) | −0.7 (5.2) | −5.5 (1.9) | −3.6 (3.6) | −10.3 (5.1) | −6.0 (2.1) | +20.6 (9.1) |
| (b) gap to Chicago/NY | **−2.50 (0.64)** | −1.93 (1.37) | −0.11 (1.50) | −0.97 (0.49) | +0.01 (1.00) | −3.10 (1.36) | −1.54 (0.60) | +3.26 (2.60) |
| (a) rail miles to New York | −2.60 (0.47) | −2.98 (1.73) | −0.67 (1.89) | −1.30 (0.51) | −0.67 (1.03) | −2.07 (1.16) | −1.23 (0.53) | +3.97 (2.30) |
| (c) nearest terminal (with wagon) | −4.69 (1.12) | +0.90 (3.30) | +0.38 (3.50) | −0.02 (0.77) | −4.04 (2.31) | +0.54 (1.56) | −0.05 (1.04) | +4.57 (3.00) |
| (c) wagon, per 10 mi | −0.94 (1.37) | +6.80 (5.66) | +6.30 (3.65) | −4.11 (0.53) | −4.66 (1.10) | −3.16 (2.16) | +1.18 (1.15) | −9.95 (4.30) |
| (e) + state FE | −3.12 (0.63) | +2.08 (2.73) | +4.39 (2.23) | −1.27 (0.60) | +1.85 (2.93) | −2.39 (1.92) | −1.93 (0.92) | +0.94 (2.93) |
| (e) soil sample, no controls | −1.26 (0.62) | −1.70 (1.55) | +0.69 (1.47) | | | | | |
| (e) + soil/suitability controls | −4.04 (0.89) | −8.66 (1.31) | −5.57 (1.30) | | | | | |
| N / towns / clusters, row (a) | 5,798 / 125 / 122 | 6,873 / 117 / 114 | 6,179 / 111 / 108 | 4,940 / 101 / 97 | 3,436 / 92 / 91 | 4,171 / 104 / 102 | 4,318 / 100 / 98 | 2,383 / 90 / 88 |

- The gap regressions (b) use fewer observations because the benchmarks are shorter: oats and potatoes from 1890,
  butter and eggs 1890–1913/16.
- Within R² in (a) is small: 0.03 for wheat, 0.02 for corn, 0.03 for hogs. Rail distance explains little of the
  cross-town dispersion in a given month west of Chicago. Most of it is grade, timing within the month, local
  conditions and reading noise.
- The east-of-Chicago and all-US by-product tables, and the sell side, are in `output/rail_distance/tables.md`.
- **Sell side.** It is usable only for butter, eggs, potatoes and corn: 290–430 town-months each west of Chicago.
  Gaps to New York fall more steeply than on the buy side: butter −7.4% (2.7), eggs −6.7% (1.3) per 100 rail miles.
  Grain and livestock selling prices have under 100 town-months and are not interpretable.

## 5. Over time (`fig_gradient_by_decade.png`)

West of Chicago, % per 100 rail miles; brackets give [N, towns]:

| | 1870s | 1880s | 1890s | 1900s | 1910–22 |
|---|---|---|---|---|---|
| export goods | +0.02 (1.11) [4,288; 45] | **−2.83 (1.03)** [4,498; 62] | −2.38 (1.95) [5,308; 79] | −0.54 (0.93) [8,228; 56] | −0.17 (0.51) [4,904; 50] |
| local goods | +1.30 (1.29) [1,104; 34] | +1.20 (1.97) [1,681; 42] | +0.83 (1.20) [2,530; 52] | −0.78 (0.82) [3,529; 46] | **−2.48 (1.26)** [2,028; 47] |
| wheat | +1.03 (1.83) | **−4.61 (0.71)** | **−3.12 (0.90)** | −1.69 (0.65) | −0.45 (0.61) |
| corn | +0.29 (2.01) | −5.42 (2.13) | −3.82 (3.75) | −1.27 (1.67) | −0.08 (0.81) |
| hogs | −2.25 (0.36) | −1.23 (0.76) | −1.35 (0.72) | −1.36 (0.91) | −0.61 (0.35) |
| butter | +1.45 (1.63) | −1.92 (1.97) | −2.42 (1.32) | −2.05 (1.99) | −2.94 (1.75) |
| eggs | +0.13 (1.84) | +0.86 (1.41) | −1.18 (0.87) | −1.48 (0.55) | −2.45 (1.10) |

- **Export goods** have a gradient in the 1880s–90s that has faded by 1900–1920, consistent with falling rates and
  market integration.
- **Local goods** start flat and develop a gradient after 1900, as butter and eggs become shipped goods.
- **The 1870s are flat for grain.** Western towns then were near the Mississippi (Iowa, eastern Kansas and
  Nebraska), the Atack network is thin, and river shipping is not modelled. Treat the 1870s as unreliable.

## 6. Comparison with freight rates

Gap in dollars (local − Chicago, $/unit) on rail miles, with commodity × month FE. It is converted to ¢ per ton-mile
with 60 lb/bu for wheat, 56 for corn, 32 for oats, and 100 lb for livestock.

| west of Chicago | 1870s | 1880s | 1890s | 1900s | 1910–22 | all years |
|---|---|---|---|---|---|---|
| wheat: ¢/bu per 100 mi | +1.8 (2.0) | **−3.2 (0.5)** | −1.6 (0.5) | −1.1 (0.5) | 0.0 (0.8) | −0.8 (0.5) |
| wheat: implied ¢/ton-mile | — | **1.08 (0.16)** | 0.55 (0.17) | 0.36 (0.16) | 0.00 (0.26) | 0.26 (0.18) |
| corn: implied ¢/ton-mile | — | 0.60 (0.27) | 0.43 (0.48) | 0.20 (0.27) | −0.08 (0.22) | 0.17 (0.20) |
| hogs: ¢/cwt per 100 mi | −7.7 (1.6) | −5.8 (2.9) | −5.7 (3.3) | −10.2 (7.7) | −5.9 (2.9) | −7.6 (3.4) |
| hogs: implied ¢/ton-mile | 1.54 (0.32) | 1.15 (0.58) | 1.13 (0.66) | 2.03 (1.54) | 1.18 (0.58) | 1.52 (0.67) |

**Benchmarks.** These are approximate and quoted from memory of the standard series, so check them against ICC
*Statistics of Railways* or *Historical Statistics of the US* before citing.
- Average freight revenue per ton-mile, all US: about 1.2¢ in the early 1880s, 0.94¢ in 1890, about 0.73¢ in 1899,
  about 0.75¢ in 1910.
- Donaldson–Hornbeck's rail cost parameter: 0.63¢ per ton-mile (1890 $).

**How the estimates compare.**
- Wheat in the 1880s matches the average rate.
- From the 1890s the wheat and corn gradients are half or less of average revenue per ton-mile. Several things push
  that way:
  - long-haul through rates were far below average revenue (rates tapered with distance);
  - competitive points had lower rates;
  - many western towns sold to Kansas City, Omaha or Minneapolis rather than paying the full haul to Chicago;
  - corn was largely fed locally.
- Livestock gradients are close to, or above, average revenue per ton-mile. Livestock rates were higher per ton,
  and shrinkage in transit adds a further cost.
- These are rough comparisons. The proper test needs actual grain tariffs by origin (`claude/freight-rates` is
  collecting them).

## 7. Caveats

- **Selection of towns.**
  - The towns are those whose digitized papers printed local market reports, read so far. They are heavily OH, IA,
    KS, MI and NE.
  - Nearly all sit on a railroad, so the wagon margin is not identified.
  - The far-west and isolated towns, where gradients should be steepest, are few.
  - Coverage weights are not applied.
- **Stale reprints.** 6.8% of quotes are in stale-reprint reports. Dropping town-months that are mostly stale
  changes nothing (−0.96 vs −0.90).
- **Units and grades.**
  - Grades are pooled within town-month. A town that quotes No. 2 and rejected wheat in some months and only No. 2 in
    others adds noise.
  - Cattle and hogs mix grades and live/stocker quotes, which probably explains the flat cattle gradient.
  - Butter mixes dairy/roll and creamery; eggs are not graded.
  - The New York benchmarks for butter and eggs are creamery and fresh, which is why the local level sits 30–45%
    below them.
- **Sample by decade.**
  - The 1870s west sample is mostly towns near the Mississippi.
  - Different towns enter in different decades, so the decade gradients compare different town sets.
  - The 1910s include the war-years price spike.
- **The distance measure.**
  - It covers rail miles only: no lake or river routes, and no rate structure.
  - It uses Atack's lumpy benchmark years.
  - Paper coordinates are used for the town; a few multi-town papers carry one coordinate.
  - Chicago and New York regimes split at Chicago's longitude. That is a crude boundary: Michigan towns ship by lake,
    and southern Illinois and Indiana ship toward St. Louis and Cincinnati.
- **Identification.** Distance to Chicago is a fixed geography, and the network barely moves it within towns (town
  FE give an SE of 4%). Everything here is cross-sectional, so anything correlated with distance (soil, settlement
  date, crop mix, grade, population) loads onto the coefficient. The state-FE and soil-control results show it does.

## 8. What a land-fertility instrument would need to address (for later)

**Why fertility confounds the gradient.** Fertility affects the farm-gate price through local supply. It also
correlates with rail distance through two channels:
- the line placement problem (railroads were built toward good land);
- the settlement frontier (distant western land was settled later and differs in soil and rainfall).

Here, adding NCCPI and suitability (modern soils, 1961–90 climate; preview only) moves the western gradient from −0.7%
to −4.2%. Fertility and distance are negatively confounded: more fertile land lies farther out within this sample,
and fertile towns have different prices.

**Candidate designs.**
- **Time-invariant pre-settlement land quality as a control or instrument.** Candidates: NCCPI soil
  productivity and historical-yield-based suitability (`claude/gaez` `suit_*`; GAEZ itself is excluded per the
  owner's 2026-12-09 decision). These are exogenous to *prices*, but not excludable for distance or rail placement.
  They work as controls, or as instruments for local supply, only if soil affects prices only through supply. It
  does not: soil also drives population (demand), crop mix, and which grades get quoted.
- **Weather shocks** (`edd29`, growing-season precipitation, LBDA PDSI: county-year).
  - These are time-varying supply shifters, plausibly excludable conditional on town FE and product × month FE.
  - The natural design is Donaldson-style: interact the local shock with rail distance or connectedness. Isolated
    towns' prices should respond more to their own harvest; integrated towns should take the terminal price. This
    is the cleanest use of the price panel.
  - It needs the weather panel extended beyond the six states, and harvest-year timing (crop year, not calendar year).
- **For distance itself:**
  - straight-line distance, which here is nearly collinear with rail miles anyway;
  - least-cost-path or "planned" networks (Banerjee–Duflo–Qian; Faber), or the pre-1870 lines, as instruments for
    the 1880s–1900s network;
  - town FE with network changes, which needs the annual, not benchmark-year, Atack dates.
- **What it has to rule out:**
  - Fertility → town and newspaper existence → selection into the sample.
  - Fertility → grade mix of quotes, so standardize grades (No. 2 wheat or corn) before IV.
  - Fertility → local demand via population.
  - Weather → Chicago price for large regional shocks (the 1890s Plains droughts): absorb them with product × month
    FE and check with region × month FE.

## Files

| file | what |
|---|---|
| `scripts/rail/rail_network_distance.py` | Atack graph, Dijkstra from 11 markets, wagon distance: `data/rail_distance/town_rail_dist.csv.gz` |
| `scripts/rail/rail_distance_panel.py` | town × product × month panel (buy, sell): `output/rail_distance/panel_{buy,sell}.parquet` |
| `scripts/rail/rail_distance_regs.py` | all regressions: `output/rail_distance/results.csv` (pyfixest 0.70, CRV1 by county) |
| `scripts/rail/rail_distance_figs.py` | figures |
| `output/rail_distance/tables.md` | every pooled and by-product table, all samples, both sides |
| `output/rail_distance/fig_binscatter_gap_rail.png` | log gap vs rail miles, by commodity, west vs east of Chicago (raw slopes, seasonality removed; differ slightly from the FE estimates) |
| `output/rail_distance/fig_gradient_by_decade.png` | export vs local gradient by decade |
| `output/rail_distance/fig_rail_vs_crow.png` | rail vs straight-line miles |

Reproduce:

```
python scripts/rail/rail_network_distance.py data/raw/maps/atack/RR1826-1911Modified103123.zip papers.parquet lccns.csv town_rail_dist.csv.gz
python scripts/rail/rail_distance_panel.py prices.parquet town_rail_dist.csv.gz lccn_year_measures.csv.gz panel/
python scripts/rail/rail_distance_regs.py panel/ out/
python scripts/rail/rail_distance_figs.py panel/ out/results.csv out/
```

Here `lccns.csv` is the 753 lccns with home-tier quotes of the eight products, and `lccn_year_measures.csv.gz` comes
from `claude/gaez` `data/gaez/link/`.

![gap vs rail distance](../../output/rail_distance/fig_binscatter_gap_rail.png)
![gradient by decade](../../output/rail_distance/fig_gradient_by_decade.png)
