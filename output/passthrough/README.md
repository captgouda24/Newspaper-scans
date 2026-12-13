# Pass-through of Chicago prices to town prices, 1870-1922

Script: `scripts/passthrough/passthrough.py` (`nice -n 19 python3 scripts/passthrough/passthrough.py --reps 999`, ~10 s).
Data: `output/market_access/panel_ma.csv.gz` (market_local town prices as of the `claude/rail-price-regs` branch; no newer
queue-state readings pulled) averaged to town x commodity x month; benchmark `data/rail_price_regs/chicago_benchmarks.csv`
(Chicago for grains, potatoes, livestock; **New York** for butter and eggs; none for hay, so hay is not estimated).

Specs (all per commodity, SEs clustered by town, WCR wild cluster bootstrap p, Rademacher, 999 reps):
1. **Levels**: log P_local = a_town + b log P_Chicago + month-of-year FE.
2. **Changes, matched intervals**: for consecutive local observations s < t (gap h <= 12 months; only ~45% are 1 month apart),
   lp_t - lp_s = sum_{k=0..3} beta_k (lc_{t-k} - lc_{s-k}) + town FE + h + start- and end-month FE. For h = 1 this is the usual
   distributed lag in first differences. Impact = beta_0; 3-month = sum beta_k. `changes_h1` = 1-month pairs only.
3. **Heterogeneity**: each lag interacted with demeaned log freight cost to Chicago (`het_lntau`) or log market access
   (`het_lnma`), reported as the shift for +1 SD across towns; asymmetry splits each Chicago change into rises and falls.

## Results (`results.csv` has everything)

| commodity | towns | obs (changes) | years | levels b | impact beta_0 | 3-mo cum | 1-mo pairs: impact / cum | cum: rises vs falls |
|---|---|---|---|---|---|---|---|---|
| wheat | 93 | 3528 | 1870-1922 | 1.00 (0.01) | 0.57 (0.04) | 0.96 (0.03) | 0.42 / 0.87 (n=1767) | 1.01 vs 0.90 (diff p~0.19) |
| corn | 94 | 3404 | 1870-1922 | 0.99 (0.03) | 0.53 (0.07) | 1.05 (0.06) | 0.24 / 0.56 (n=1759) | 0.95 vs 1.17 (p~0.09) |
| oats | 57 | 1230 | 1890-1922 | 0.97 (0.02) | 0.56 (0.09) | 0.94 (0.04) | 0.74 / 1.11 (n=122) | 0.85 vs 1.03 (p~0.17) |
| hogs (live) | 72 | 1992 | 1870-1922 | 1.02 (0.02) | 0.71 (0.07) | 1.00 (0.04) | 0.48 / 1.01 (n=815) | 0.97 vs 1.03 |
| cattle | 53 | 1290 | 1870-1921 | 0.63 (0.03) | 0.25 (0.09) | 0.46 (0.11) | 0.08 / -0.16 (n=457) | 0.39 vs 0.51 |
| potatoes | 44 | 376 | 1890-1922 | 0.92 (0.03) | 0.58 (0.11) | 0.86 (0.06) | – | 0.64 vs 1.04 (p~0.05) |
| butter (NY) | 54 | 1165 | 1890-1916 | 1.06 (0.05) | 0.49 (0.06) | 0.84 (0.07) | 0.73 / 1.06 (n=110) | 0.81 vs 0.92 |
| eggs (NY) | 51 | 1038 | 1890-1913 | 0.92 (0.03) | 0.52 (0.08) | 0.80 (0.08) | 0.78 / 1.30 (n=101) | 0.93 vs 0.66 (p~0.05) |

Town-clustered SEs in parentheses. Wild bootstrap p < 0.002 for every levels b, impact and cumulative coefficient
(H0: zero) except cattle impact (p = 0.014). Levels N (town-months) is slightly larger than the change N (e.g. wheat 3761 obs, 101 towns).

**Heterogeneity by distance (freight cost to Chicago), +1 SD:** mostly small and insignificant. Wheat impact is 0.11 lower
in more remote towns (se 0.04) but the 3-month cumulative is unchanged (+0.04, se 0.04): remote towns adjust more slowly, not
less. Corn shows the opposite sign (+0.18 impact, +0.17 cum, both ~2 SE). Butter cum +0.17 (se 0.08) with freight, -0.22
(se 0.06) with market access. Nothing else is distinguishable from zero.

![impulse responses](fig_irf_by_commodity.png)

## Plain words
- A 10% rise in Chicago wheat raises town wheat by ~5.7% within the same window and ~9.6% after 3 months; in levels the
  long-run elasticity is 1.00. Corn, oats and hogs look the same: ~5-7% on impact, essentially complete (9.4-10.5%) within
  1-2 months. Most of the adjustment lands in month 0-1; beta_2, beta_3 are ~0.
- Potatoes, butter and eggs (local goods; butter/eggs vs New York) pass through ~5% on impact and ~8-8.6% after 3 months,
  significantly below 1 at 3 months, though levels b is ~0.9-1.06.
- Cattle is the exception: ~2.5% on impact, ~4.6% after 3 months, levels 0.63 — likely a quality/unit mismatch (town quotes
  for mixed stock vs Chicago beeves) rather than true segmentation.
- Little sign of asymmetry ("rockets and feathers"); where differences appear (corn, potatoes) falls pass through more, not less.

## Caveats
- Levels b mostly picks up the shared 1870-1922 trend and long cycles; the change specs are the cleaner pass-through estimate.
- Matched intervals: with a 3-month gap the "impact" coefficient is the response over that 3-month window, so impact is
  an upper bound on true within-month pass-through. The 1-month-pair subsample (smaller, noisier) gives lower impact for
  wheat (0.42) and corn (0.24) and lower corn cumulative (0.56).
- OCR measurement error in town prices attenuates the change coefficients (towards 0) — pass-through estimates are lower bounds.
- Weekly local quotes are averaged to months; Chicago is a monthly average; timing mismatch within the month shifts mass from beta_0 to beta_1.
- ~100 town clusters, so the wild bootstrap and conventional inference agree; the panel is not the newest market_local data.
