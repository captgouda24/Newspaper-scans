# Standard descriptive regressions, re-run on the current data (2026-12-13)

Branch `claude/descriptive-regs`. Descriptive only, nothing causal. Every table here, with more rows, is in
[`output/descriptive_regs/tables.md`](../output/descriptive_regs/tables.md). Every coefficient is in the `results.csv`
files under `output/descriptive_regs/<family>/<sample>/`. Figures are the PNGs next to them.

## What "standard" means here

No note on `main` sets out a regression specification. The specifications are the scripts on the analysis branches.
They are re-run here as written; the only changes are input paths and guards against empty subsamples, listed under
"Changes to the code".

| family | script (copied from) | earlier numbers | what it estimates |
|---|---|---|---|
| **Rail distance** | `scripts/rail/rail_distance_{panel,regs,figs}.py`, `rail_network_distance.py` (`claude/rail-distance-regs`) | `notes/analysis/rail_distance.md` there (2026-12-11, canonical build `8d1fed89fa+queue.fff0e9397e`) | Town-month log farm-gate price, and the gap to Chicago/NY, on Atack rail miles to Chicago, New York and the nearest terminal. FE: product × year-month (gap: product × calendar month). By commodity and decade; dollar gap vs freight rates. CRV1 by county. |
| **Pass-through** | `scripts/passthrough/passthrough.py` (`claude/passthrough`) | `output/passthrough/README.md` there (2026-12-08 panel, 113 towns) | Levels: log town price on log Chicago price, town + month-of-year FE. Distributed lag k = 0..3 over matched intervals (h ≤ 12 months). Asymmetry; heterogeneity by freight and MA. CRV1 by town; wild bootstrap p. |
| **Market access and dispersion** | `scripts/market_access/ma_price_regs.py` (`claude/rail-price-regs`) | `output/market_access/README.md` there (2026-12-08) | Issue × product log price and gap on county log MA (DH/HR, θ 8.22), town + product × month FE. Freight-to-Chicago arbitrage test. Dispersion: \|deviation from the product-month mean\| on MA and freight. Town-pair \|Δ log p\| on bilateral freight. CRV1 by 1890 county; WCR bootstrap. |
| *Seasonality* (new) | `scripts/descriptive_regs/seasonality.py` | none: no branch has a seasonality spec | Month-of-year profile of local prices (town + year FE) next to the benchmark's. |

Not re-run:
- The own-depot rail-arrival event study (`claude/rail-price-regs`, `rail_price_regs.py`). Its README calls it a
  pipeline test with 4–7 switching towns, and its town→GNIS list covers only the 2026-12-08 towns.
- The population regressions (`claude/analysis-panel`). These need `paper_towns.csv` (`claude/dun-near-papers`) and
  Schroeder county populations for the new towns.
- `claude/terminal-grades` holds Chicago grade-share data, not regressions.

Three things the owner listed are covered as follows:
- Price gap to terminal markets vs distance and rail: rail distance (a)–(c), and the MA arbitrage test.
- Pass-through of Chicago price changes: pass-through.
- Price dispersion: MA dispersion and town pairs.

## Data

- **Build.** `scripts/dataset/build.py` was run fresh: version `2026-12-12+main.b4f2da67cf+queue.622b91f995`.
  - The queue worktree was fast-forwarded first and only read.
  - The build has 2,064,661 quote rows from 69,339 issues: 163,463 issues read, 1,007 papers with local reports.
  - The build used is on Hugging Face: `market_local/analysis/descriptive_regs_2026-12-13/build/` (see MANIFEST).
- **Nebraska in this build.**
  - Chronicling America: 32,731 of 37,665 in-scope issues read; 14,626 have a local report. The owner's 34,228 /
    36,898 are counted differently (status.json); these are the coverage table's counts.
  - County archives (Advantage `adv*` and UNL `unl*`): 3,771 done markers; 2,122 issues with local quotes; 26,144
    quotes from 88 papers.
- **Prep** (`scripts/descriptive_regs/prep.py`):
  - Fills the paper columns for portal papers (see data problem 1).
  - Adds `source` = ca / portal.
  - Drops reprinted old reports (data problem 2).
  - Computes rail distances for the 128 new papers. The 2026-12-11 file covered the rest; Atack network as before.
  - Places every town in a DH 1890 county. The 2026-12-08 point-in-polygon placement is used for the 104 old towns.
    The rest use a state + county-name match (385 towns). 37 towns, all in counties created after 1890 or in the far
    West, are left out of the MA regressions only.
  - Builds the issue × product panel that the MA and pass-through scripts read. It follows the 2026-12-08 rules (nine
    products, standard units, 4× product-decade trim, issue median) on the canonical columns: home tier,
    `analysis_default == 1`, `price_std_best`.
- **Samples.**
  - **all**: every state, as the scripts define their own sub-samples (`west_nc`, `east_nc`, `all_us`).
  - **ne**: Nebraska. All of Nebraska lies west of Chicago, so `west_nc` = `all_us` = the state.
  - **ne_ca**: Nebraska, Chronicling America papers only.
  - **ne_portal**: Nebraska, county-archive papers only.
- **Size of the main panels** (rail distance, buy side):
  - all: 87,464 town-months, 518 towns. Earlier run: 75,193 and 446.
  - ne: 19,949 town-months, 68 towns. CA: 10,452 and 24. Portal: 9,489 and 45.
  - Only North Platte has papers from both sources.

## 1. Rail distance (% per 100 rail miles; SE clustered by county; [N town-months; towns])

| spec (buy side) | earlier (west of Chicago) | all states, west | Nebraska | NE: Chron. Am. | NE: county archives |
|---|---|---|---|---|---|
| (a) log p ~ rail mi to Chicago | −0.90 (0.60) [38,098; 140] | −1.13 (0.59) [49,214; 193] | **+3.28 (1.67)** [18,877; 68] | +3.76 (2.17) [8,960; 24] | +1.31 (1.23) [8,401; 45] |
| (b) gap to Chicago/NY | −1.27 (0.56) | −1.47 (0.56) [42,306; 193] | +2.78 (1.52) | +2.86 (2.05) | +1.17 (1.75) |
| (a) rail mi to New York, **all US** | −1.58 (0.20) [59,928; 383] | **−1.68 (0.19)** [70,897; 451] | +3.09 (1.74) | +3.68 (2.28) | +1.18 (1.27) |
| (d) export / local goods | −1.14 (0.80) / −0.30 (0.70) | −1.39 (0.78) / −0.50 (0.62) | +3.63 (2.23) / +2.48 (1.09) | +4.43 / +1.65 | +0.23 / +3.01 |
| (e) + product × state FE | +0.24 (1.15) | +0.69 (1.06) | = (a) | | |
| (g) + town FE | +1.09 (4.18) | −0.12 (2.66) | −0.47 (2.56) | +7.95 (9.66) | −1.71 (2.37) |
| **wheat** (a) | −1.66 (0.60) [5,798; 125] | **−1.99 (0.57)** [7,482; 180] | **−3.41 (0.54)** [2,945; 67] | −3.70 (0.63) | **−3.01 (0.64)** |
| wheat (b) gap | −2.50 (0.64) | −2.67 (0.58) | −2.96 (1.32) | −3.42 (2.26) | −2.61 (1.10) |
| corn (a) | −2.06 (1.43) | −2.43 (1.45) | **+8.08 (3.46)** | +8.91 (3.83) | +1.33 (2.70) |
| oats (a) | +0.31 (1.35) | −0.23 (1.33) | +9.47 (2.51) | +10.82 (2.78) | +3.54 (2.46) |
| hogs (a) | −1.31 (0.46) | −1.22 (0.43) | −0.83 (0.93) | −2.24 (0.89) | +1.23 (1.73) |
| cattle (a) | −0.98 (0.92) | −0.71 (0.94) | −5.80 (2.44) | −6.07 (3.31) | −4.52 (1.41) |
| butter (a) | −2.09 (1.12) | −2.25 (1.08) | +3.30 (1.10) | +2.04 (1.32) | +3.86 (0.50) |
| eggs (a) | −1.25 (0.51) | −1.31 (0.49) | +2.21 (0.79) | +1.52 (1.04) | +2.56 (1.00) |
| within R² of pooled (a) | 0.006 | 0.008 | 0.029 | 0.044 | 0.005 |

Overall R² is 0.98–0.99 in every column; it is almost all fixed effects.

Wheat by decade, west of Chicago (a):

| decade | earlier | all states | Nebraska | NE: Chron. Am. | NE: county archives |
|---|---|---|---|---|---|
| 1880s | −4.61 (0.71) | −4.70 (0.68) | −3.72 (1.60) | −4.15 | −1.40 |
| 1890s | −3.12 (0.90) | −3.35 (0.83) | −3.21 (0.61) | −3.67 | −2.73 |
| 1900s | −1.69 (0.65) | −2.14 (0.64) | −3.74 (1.04) | −4.04 | −2.41 |
| 1910–22 | −0.45 (0.61) | −1.11 (0.60) | −2.99 (0.91) | −1.41 | −3.68 |

**Wheat dollar gap.** All years, west: −1.1¢/bu per 100 miles (0.5); earlier −0.8. Nebraska: −2.3¢ (0.5), which is
about 0.77¢ per ton-mile. CA and the county archives agree: −2.1 and −2.5.

**Reading.**
- **All states.** The earlier picture holds and is slightly sharper with 38% more western towns:
  - the pooled western gradient is −1.1% per 100 rail miles;
  - wheat is −2.0% (−2.7% for the gap);
  - New York distance across all US towns is −1.7%;
  - the wheat gradient again shrinks over time, from −4.7% in the 1880s to −1.1% in the 1910s. It no longer
    vanishes in the 1910s (−1.1, SE 0.6).
- **Nebraska alone.**
  - Wheat has the steepest gradient anywhere in the data: −3.4% per 100 miles, and it does not fade (−3.0% still in
    the 1910s).
  - Corn, oats, butter and eggs slope **up** with distance west. The bins show why: the eastern two-thirds of the
    state is flat, and towns more than about 750 rail miles from Chicago (western Nebraska) pay 20–48% more for corn
    and oats.
  - That is what a feed-deficit ranching region looks like. Grain flows west there, so the "farther from Chicago,
    cheaper" logic does not apply to feed grains.
  - The pooled Nebraska coefficient (+3.3) therefore mixes an export good priced off Chicago (wheat) with goods
    priced off local deficits, and should not be read as a gradient.
- **The two sources agree.**
  - On wheat: −3.7 CA vs −3.0 county archives (SEs 0.6).
  - On the wheat dollar gap, on cattle (negative in both), and on the sign of butter and eggs.
  - The corn and oats slopes are much flatter in the county archives (+1.3, +3.5 vs +8.9, +10.8). The archive towns
    lean east (Dixon, Polk, Burt, Dodge counties): only 4 of their 45 towns are more than 750 rail miles from
    Chicago, against 5 of the 24 CA towns. So the feed-deficit west carries less weight there.
- **Source levels.** Like-for-like, county-archive prices are 3.2% (SE 0.4) below CA prices in the same county,
  product and month (948 cells, 6 counties). Statewide they are 5% lower (SE 2%), mostly because the archive towns
  sit east. Corn and oats are −11%; wheat and hogs are −1% (not significant).

## 2. Pass-through of Chicago/NY prices (SE clustered by town; [N changes; towns])

| product | quantity | earlier | all states | Nebraska | NE: Chron. Am. | NE: county archives |
|---|---|---|---|---|---|---|
| wheat | levels b / impact / 3-mo cum. | 1.00 / 0.57 (0.04) / 0.96 (0.03) [3,528; 93] | 1.02 / 0.58 (0.03) / 0.95 (0.03) [13,024; 297] | 1.10 / 0.65 / 1.14 [2,821; 58] | 1.07 / 0.71 / 1.06 | 1.11 / 0.50 / 1.14 |
| corn | | 0.99 / 0.53 / 1.05 | 1.02 / 0.44 / 0.99 | 1.20 / 0.65 / 1.30 | 1.15 / 0.59 / 1.06 | 1.26 / 0.62 / 1.34 |
| oats | | 0.97 / 0.56 / 0.94 | 0.98 / 0.60 / 1.04 | 1.02 / 0.57 / 1.10 | 0.94 / 0.64 / 0.88 | 1.09 / 0.41 / 1.12 |
| hogs | | 1.02 / 0.71 / 1.00 | 0.98 / 0.59 / 0.97 | 1.05 / 0.61 / 1.07 | 1.02 / 0.78 / 1.02 | 1.06 / 0.45 / 1.06 |
| cattle | | 0.63 / 0.25 / 0.46 | 0.69 / 0.12 / 0.26 | 0.71 / 0.14 / 0.17 | 0.69 / 0.25 / 0.44 | 0.78 / 0.02 / 0.03 |
| potatoes | | 0.92 / 0.58 / 0.86 | 0.89 / 0.36 / 0.79 | 0.87 / 0.41 / 0.69 | 0.84 / 0.59 / 1.34 | 0.89 / 0.37 / 0.64 |
| butter (NY) | | 1.06 / 0.49 / 0.84 | 1.17 / 0.29 / 0.89 | 1.11 / 0.13 / 0.97 | 1.14 / 0.32 / 1.00 | 1.07 / 0.02 / 0.93 |
| eggs (NY) | | 0.92 / 0.52 / 0.80 | 0.94 / 0.53 / 0.80 | 0.92 / 0.38 / 0.77 | 0.90 / 0.52 / 0.71 | 0.93 / 0.25 / 0.73 |

**SEs.**
- All states: levels SEs 0.01–0.03; impact SEs 0.03–0.05; cumulative SEs 0.03–0.07.
- Nebraska subsamples: impact SEs 0.05–0.10, cumulative SEs 0.03–0.21.
- Full rows, N and towns are in `tables.md`.

**Reading.**
- **All states: the earlier result holds.** On 3–4 times as many town-months, grains and hogs pass Chicago changes
  through completely within about three months (cumulative 0.95–1.04). Levels elasticities are 0.98–1.02. About 60%
  of the move comes on impact.
- **What changed from the earlier run.**
  - Cattle pass-through is now lower: 3-month 0.26 vs 0.46. This is still most likely a grade/unit mismatch with
    Chicago beeves.
  - Butter impact is lower (0.29 vs 0.49), but its 3-month total is the same, 0.89.
  - The wheat asymmetry is now significant: rises pass through 0.21 (SE 0.06) more than falls. The earlier figure was
    0.11 (0.08). The potato asymmetry (falls pass through more) remains (−0.52, SE 0.17).
- **Nebraska: pass-through is above one for corn** (3-month 1.30, SE 0.05; levels 1.20). Western Nebraska corn
  prices amplify Chicago moves, which fits a deficit region whose price is Chicago *plus* freight.
- **The sources agree on long-run pass-through**: the levels b's are within 0.1 of each other.
- **The county archives have much lower impact coefficients** for butter (0.02), eggs (0.25), hogs (0.45) and cattle
  (0.02), with the same or higher 3-month totals. That is a sampling artefact, not a market difference:
  - the archive papers were read one issue a quarter or a month, so the median interval between a town's
    observations is 2–3 months (vs 1 for CA);
  - 31% of archive butter intervals show an unchanged price (21% CA), i.e. standing quotes.
- **Heterogeneity (all states).**
  - Towns with higher MA pass wheat through faster and more completely: +0.15 impact and +0.13 cumulative per SD of
    log MA, SE 0.03.
  - Towns with higher freight to Chicago pass wheat through more slowly: −0.09 (0.04) impact.
  - Most other products are flat.
  - The heterogeneity terms use the MA/freight of the 1890 county.

## 3. Market access and dispersion (CRV1 by 1890 county; wild p = WCR bootstrap, 999 reps)

| outcome ~ regressor | earlier (113 towns) | all states (489 towns) | Nebraska (68) | NE: CA (24) | NE: archives (45) |
|---|---|---|---|---|---|
| log p ~ log MA, town + prod×ym FE | +0.130 (0.098), p 0.19 | +0.098 (0.078), p 0.24 | **−0.267 (0.095)**, p 0.01 | −0.633 (0.184) | −0.188 (0.197) |
| log p ~ network-only MA | +0.113 (0.100) | +0.045 (0.084) | −0.262 (0.097) | −0.639 (0.188) | −0.187 (0.208) |
| gap ~ log MA | +0.234 (0.138), p 0.15 | **+0.232 (0.093)**, p 0.03 | −0.194 (0.120) | −0.321 (0.323) | −0.085 (0.152) |
| log p ~ log MA, + prod×state×year | −0.066 (0.136) | **−0.258 (0.096)**, p 0.01 | −0.267 (0.095) | | |
| hay: log p ~ log MA | +0.642 (0.129), p 0.01 | +0.656 (0.107), p 0.00 | −0.95 (0.97) | | |
| export gap ~ log freight to Chicago, no town FE | −1.65 (0.62) | −0.62 (0.29) | +1.14 (0.96) | +1.21 (0.99) | +0.05 (0.63) |
| same, town FE | −1.09 (1.15) | −0.96 (0.84) | +2.37 (1.13) | +5.43 (3.08) | −0.13 (1.26) |
| **\|deviation\| ~ log MA**, prod×month FE | −0.190 (0.024) | **−0.102 (0.012)** | −0.186 (0.034) | −0.189 (0.036) | −0.124 (0.028) |
| same, + town FE | −0.194 (0.105) | **−0.262 (0.054)** | −0.044 (0.055) | +0.170 (0.154) | −0.181 (0.048) |
| \|deviation\| ~ log freight to Chicago | +1.08 (0.24) | +0.74 (0.09) | +1.40 (0.28) | +1.46 (0.31) | +0.91 (0.20) |
| town pairs \|Δ log p\| ~ log bilateral freight (+ log distance) | +1.02 (0.23) | +1.01 (0.13) | +1.76 (0.30) | +1.76 (0.31) | 6 towns |
| same, pair FE | −0.15 (0.35) | +0.31 (0.34) | +5.4 (2.6) | +5.4 (2.2) | — |

**N.** Issue × product observations: earlier 26,931; all states 269,766; Nebraska 63,049 (CA 53,022, archives 9,046).
The pair regressions use only the 120 towns whose counties are in the 2026-12-08 bilateral cost file.

**Reading.**
- **Dispersion is the robust result, and it now holds within towns.** Towns with more market access sit closer to the
  cross-town monthly mean:
  - −0.10 per log point across towns;
  - −0.26 (SE 0.05) within towns. The earlier within-town estimate, −0.19 (SE 0.10), was not significant.
  - Bilateral freight predicts pair price gaps one-for-one, holding distance fixed: 1.01 (0.13). This replicates.
- **MA levels.**
  - The pooled MA elasticity of price levels is still not distinguishable from zero (+0.10, wild p 0.24).
  - The gap elasticity is now significant (+0.23, p 0.03).
  - But the within-state version flips to −0.26 (p 0.01). The cross-state comparison that drove the earlier positive
    sign is still doing the work, and identification is as fragile as before.
- **Hay replicates**: 0.66 (0.11).
- **The DH arbitrage slope for export goods** falls from −1.65 to −0.62 (0.29) with the much larger town set. That is
  further from the −1 benchmark.
- **Nebraska.** MA *lowers* local prices (−0.27). This is the same feed-deficit pattern as in section 1: the western
  counties have low MA and expensive feed grains.
- **The two sources line up** on dispersion vs freight (+1.46 vs +0.91) and on the sign of MA (both negative). The
  county archives are too few towns for pair regressions.

## 4. Seasonality (new; % above January; town + year FE)

Local buying prices follow the benchmark's seasonal shape closely:
- corn +15% in July (Chicago +13%);
- hogs +9–10% in spring and summer (Chicago +7–8%);
- butter −24% in July (New York −27%);
- eggs −53% in April (New York −54%).

Two differences:
- Local eggs stay low into summer (−55% in July vs −36% in New York) and peak later. This is consistent with a
  harvest-season local glut and slow storage.
- Local potatoes have a larger summer premium than Chicago: +20% vs +11%.

Nebraska has the same profile, with a stronger corn summer peak (+19%). The two sources are within a few points of
each other for every product except cattle and potatoes (thin cells). See `seasonality/fig_seasonality_*.png`.

## Data problems found

1. **The canonical build drops the portal papers' metadata.**
   - `paper_title/town/county/state/lat/lon` are empty for all 26,144 county-archive quotes, because `build.py`
     reads paper data from `data/raw/ca_titles.csv` only.
   - The `coverage` table has no portal issues: its 3,771 read portal issues show up as
     `read_issues_not_in_index` in `validation.json`.
   - Anyone filtering the HF dataset on `paper_state == "Nebraska"` silently loses all the county-archive data.
   - The place lookup itself already handles portal papers (`market_place_lookup.py` reads
     `data/portal/reading_titles.csv`), so `place_tier` is right. Prep fills the paper columns from
     `data/portal/reading_titles.csv`.
   - Fix: `build.py` `load_papers` should read that file too, and `build_coverage` should read
     `index_markets_portal.tsv.gz`.
2. **Reprinted old markets dated by the issue.**
   - These are 347 rows in 46 issues (183 rows in Nebraska), and 276 of them are in `analysis_default`. Headings
     include "Twenty-four Years Ago", "TWENTY-ONE YEARS AGO THIS WEEK", "Ravenna 43 Years Ago", "Markets of the day
     (Twenty-four Years Ago)", and sections "one year ago".
   - Example: `ML_adv32486_19121003e1` prints 1888 prices (corn 22¢, wheat 60¢) under a 1912 date.
   - They are all `place_tier == home` and nothing flags them. Prep drops them (`output/descriptive_regs/dropped_years_ago.csv`
     lists them). The build should flag them, ideally by shifting their date.
3. **Duplicated reports within an issue.**
   - In the same-day nightly build, 541 reports in 238 issues are printed or transcribed twice in the same issue: at
     least 3 identical rows, usually on two pages; about 4,300 default rows.
   - 36,744 rows repeat exactly (heading, commodity, grade, price) within an issue.
   - 10 lccn-dates carry two issue ids.
   - The town-month median makes these harmless here, but per-quote counts are inflated.
4. **Place tiers.**
   - Terminal markets within 50 miles of the paper are tier `nearby`, not `terminal`: about 50k rows. The largest are
     Cincinnati (28.5k), Toledo (8.7k), South Omaha (6.1k), Kansas City and Omaha.
   - In the county archives, 12% of Nebraska quotes are `nearby` (vs 0.8% in CA): South Omaha, Omaha and Sioux City
     reports printed in Plattsmouth, Scribner, Lyons and Oakland.
   - They are correctly kept out of the home-tier panels. Anyone using `terminal` as a benchmark misses them.
5. **Stale quotes and sampling interval.**
   - `flag_stale_reprint` is 18.6% of Nebraska CA quotes but 0.6% of county-archive quotes. That is not because the
     archive reports are fresher: the 35-day window rarely finds a previous read issue in the archives' quarterly or
     monthly sample.
   - Standing archive quotes (31% unchanged butter intervals) depress their pass-through impact coefficients.
6. **Units.** About 70% of Nebraska quotes have no printed unit (`unit_source = default`); 2% fail `price_check`. No new
   unit problem showed up. The 3× product-year trim and `price_check` handle the known 2–4× slips.
7. **Pre-1870 portal issues** (190 quotes, 1865–69) are outside the 1870–1922 window of every script and are dropped.
8. **Town placement for MA.** 37 of 526 price towns have no DH 1890 county; their counties were created later, or
   they are in the far West or Virginia. A county-name match places towns less precisely than point-in-polygon would
   (the DH shapefile was not downloaded).

## Changes to the code

All marked `2026-12-13` in the files:
- `ma_price_regs.py`: input/output paths from `MA_PANEL`, `MA_TOWNS`, `MA_OUT`. Towns without a county are skipped.
  Pairs are restricted to counties in the bilateral cost file. Empty-subsample specifications are skipped. The figure
  colour falls back for states outside the original five.
- `passthrough.py`: paths from `PT_PANEL` and `PT_OUT`.
- The rail-distance scripts are unchanged.

## Reproduce

```bash
python3 scripts/dataset/build.py --queue <queue-state checkout at 622b91f995> --out B    # or HF build/ below
scripts/descriptive_regs/run.sh B _build/prep        # prep, rail distances, 4 samples x 3 families, seasonality (~25 min)
python3 scripts/descriptive_regs/tables.py <old results dir> output/descriptive_regs
```

The old results are the `results.csv` files on `claude/rail-distance-regs`, `claude/passthrough` and
`claude/rail-price-regs`. `run.sh` uses inputs copied from those branches into this one:
- `data/rail_distance/town_rail_dist.csv.gz`;
- `data/market_access/*`;
- `data/gaez/link/lccn_year_measures.csv.gz` (`claude/gaez`);
- `data/rail_price_regs/chicago_benchmarks.csv`.
