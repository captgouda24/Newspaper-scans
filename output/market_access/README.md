# Local commodity prices and county market access, 1870–1922 (2026-12-08)

Branch `claude/rail-price-regs`. Scripts: `scripts/market_access/build_county_ma.py` (MA by county and decade, about 2
min) and `scripts/market_access/ma_price_regs.py` (regressions, bootstrap and figures, about 4 min). This follows on from
`output/rail_price_regs/README.md`, where the own-depot design had only 4–7 switching towns.

**Short version.**
- **Every town has within-town MA variation**, unlike the own-depot design. The within-town SD of log MA (θ = 8.22),
  net of town and product × month FE, is 0.049; the biggest changes are 1870–1890 in KS and NE.
- **The pooled elasticities are not distinguishable from zero.** The elasticity of local prices with respect to MA is
  +0.13 (SE 0.10; wild-bootstrap p = 0.19). For the gap to Chicago it is +0.23 (0.14; p = 0.15). Holding population
  at 1870 (network-only MA) barely moves either: 0.11 and 0.20.
- **The pooled sign does not survive within-state comparisons.** With product × state × year FE the estimate is
  −0.07 (0.14).
- **The freight cost to Chicago predicts the export-good gap with about the arbitrage slope.**
  - Theory: if a town ships grain and livestock to Chicago, its price should be the Chicago price less freight, so the
    coefficient on log(1 + c/P̄) should be −1.
  - Across towns (no town FE): −1.65 (0.62).
  - Within towns: −1.09 (1.15). That is close to −1 but uninformative, because the within-town variation in freight
    to Chicago is tiny (SD 0.006).
- **Hay is the one robust product result.** Hay is the bulkiest, lowest-value good, so freight is the largest share
  of its price. Its elasticity is 0.64 (0.13; wild p = 0.005). It comes from 1870s cross-state differences in trends:
  - 0.62 (0.39) with state × year FE;
  - 0.51 (1.54) within Ohio alone.
- **Dispersion falls with MA across towns, not clearly within them.** High-MA towns sit closer to the cross-town
  monthly mean: −0.19 (0.02) per log point of MA. Within towns the estimate is −0.19 (0.10).
- **Town pairs.** Bilateral freight cost predicts the absolute price gap between two towns in the same month:
  - +1.02 (0.23) per log point, holding distance fixed;
  - −0.15 (0.35) within pairs over time, which is not significant.

## 1. Market access construction

MA_o,t = Σ_{d ≠ o} τ_od,t^(−θ) · N_d,t, over all 2,797 counties of the US (1890 county definitions).

| ingredient | source | notes |
|---|---|---|
| least-cost freight c_od,t ($/ton) | Donaldson & Hornbeck network database, `RR_NetworkDatabase_DH_Oct2015/Data/Transportation_Costs_AllDecades/NSFtranspCost.dta` (HF `captgouda24/newspaper-ads-data`, `maps/nber/DH2015.rar`) | County-centroid to county-centroid lowest cost on the network of each decade (1870, 1880, 1890, 1900, 1910 = the 1911 rail file, 1920). Cost parameters are held at their 1890 values (see below); county definitions are 1890. The 1870 and 1890 matrices are DH's factual scenarios. DH caution that other decades "received less close scrutiny". No cells are missing. |
| link costs (DH baseline, 1890 $) | DH `ReadMe_GIS_NetworkConstruction_Oct2015.docx` | rail 0.63¢ per ton-mile; water (rivers, canals, lakes/sea) 0.49¢; wagon 23.1¢; transshipment 50¢ per ton; coast-to-coast sea route $8 |
| iceberg conversion | Hornbeck & Rotemberg (2024) replication code (`SolveMultTheta.m`: `tau = 1 + cost/avgprice`) | τ = 1 + c/P̄ with P̄ = $38.7 per ton, HR's calibrated average value of shipped goods (the `AvgPrice_38.7` files) |
| θ | DH (2016) baseline 8.22 (main); HR (2024) estimate 3.05 (robustness) | Also a "raw" version that raises c ($/ton) itself to the power −8.22, with no iceberg conversion. Its scale is not comparable (log MA SD 4.8 vs 1.0). |
| population N_d,t | Haines, ICPSR 2896 county files (DS 11, 15, 18, 20, 22, 24 = 1870 … 1920, `totpop`), as shipped in HR's public replication package (Harvard Dataverse doi:10.7910/DVN/RTFFRU, `generate_prestructural.zip`; the needed members were read by HTTP range requests, not by downloading the 22 GB zip) | Moved to 1890 boundaries by area overlap, using HR's `borderfix/Intersections1890_<year>.csv`: each census county's population is split in proportion to the share of its area inside each 1890 county. This keeps 99.8 / 99.2 / 98.3 / 99.8 / 99.7 % of the census totals in 1870 / 1880 / 1900 / 1910 / 1920; the 1900 loss is AK/HI/IT. Oklahoma Territory's 1890 counties lack ICPSR codes in DH's key and were matched by name. |
| own county | excluded (d ≠ o), as in DH | Own-county log population is a separate control. |
| network-only MA | N_d fixed at 1870 | Variation comes only from the network. |
| freight to Chicago / New York | c_o,Cook IL and c_o,New York NY from the same matrices | log τ = log(1 + c/38.7) |

Files (`data/market_access/`, entries in `data/MANIFEST.md`):
- `county_ma_1870_1920.csv.gz`: gisid × decade, with `ma822`, `ma305`, the `_pop1870` versions, `ma822raw`, and their
  logs; `cost_chicago` and `cost_newyork`; `pop_own`.
- `county_pop_1890bounds.csv.gz`.
- `pair_cost_sample.csv.gz`: c_ij,t among the 107 sample counties.
- `town_county1890.csv`.

The MA numbers look sensible. For the sample counties, mean log MA (θ = 8.22) rises 15.50 → 16.17 → 16.54 → 16.82 →
17.03 → 17.17 from 1870 to 1920. Its cross-county SD falls from 1.00 to 0.25. Three examples:
- **Webster Co., NE (Red Cloud):** freight to Chicago falls from $15.7 to $6.4 a ton between 1870 and 1880.
- **Tama Co., IA:** $5.7 → $3.35.
- **Sedgwick Co., KS (Wichita):** $10.6 → $7.5 → $5.8 over 1870–1890.

Network-only MA flattens after 1890 (`fig_ma_by_county.png`): almost all of the network variation is in the 1870s–80s.

**Towns to counties.** The 113 price towns (GNIS coordinates) are placed by point-in-polygon in DH's
`US_county_1890.shp`. That gives 107 counties; one town shares a county with another. The placement agrees with the
GNIS county name for all but one town (Yale, MI: "St. Clair" vs "St Clair", a spelling difference). No town-level MA
(from the nearest network node) was built: DH's network is county-centroid based, and rebuilding it with town nodes
means reconstructing the centroid connectors (DH ReadMe). Within-county placement therefore adds no variation.

**Timing.** Decade values are linearly interpolated in logs to the issue's month; values are held at 1920 for
1921–22. The decade-step version (`_step`) uses the network and population of the census at or before the year (for
example, 1870 for 1870–1879).

## 2. Sample

- 27,515 issue × product observations from `output/rail_price_regs/panel.csv.gz`; every one gets an MA.
- 113 towns in 107 counties (IA, KS, MI, NE, OH), 1870–1922. 17,212 observations (72 towns) are from 1870–1889.
- Products and observations: butter 3,879; eggs 3,813; oats 3,798; wheat 3,797; corn 3,690; potatoes 3,097; hogs
  2,202; hay 1,797; cattle 1,442.
- Export goods (wheat, corn, oats, hogs, cattle) have 14,595 observations; local goods (butter, eggs, potatoes, hay)
  have 12,331.
- The gap to Chicago or New York is available for 15,798 observations. Hay has no benchmark, and butter and eggs
  have one only from 1890.
- Usable variation: SD of log MA 0.42 raw, 0.049 within town and product × month; network-only 0.26 and 0.045; log
  freight factor to Chicago 0.030 and 0.006.

## 3. Results

SEs are clustered by 1890 county. Town clustering is almost identical, since nearly every county has one town; both
are in `results.csv` (`se`, `se_town`). The wild p-value comes from a wild-cluster restricted bootstrap-t of β = 0:
FE partialled out (FWL), Webb six-point weights, 999 draws, by county. It is implemented in the script, because the
`wildboottest` package builds dense FE dummies and ran out of memory here.

**Main estimates (θ = 8.22, interpolated)**

| outcome | regressor | FE | est | SE | wild p | N | towns |
|---|---|---|---|---|---|---|---|
| log p | log MA | town + product×year-month | **0.130** | 0.098 | 0.19 | 26,931 | 113 |
| log p | log MA, network only (pop 1870) | same | 0.113 | 0.100 | 0.26 | 26,931 | 113 |
| log p − log p_Chicago/NY | log MA | town + product×year + product×cal. month | **0.234** | 0.138 | 0.15 | 15,798 | 110 |
| gap | log MA, network only | same | 0.197 | 0.154 | 0.28 | 15,798 | 110 |
| gap | log MA | town + product×year-month | 0.234 | 0.146 | | 15,370 | 110 |
| log p | log MA | town×product + product×year-month | 0.122 | 0.096 | | 26,857 | 113 |
| log p | log MA | + product×state×year | **−0.066** | 0.136 | 0.66 | 26,771 | 113 |
| log p | log MA + own-county log pop | town + product×year-month | 0.209 | 0.134 | | 26,931 | 113 |
| gap | log MA + own-county log pop | town + p×y + p×m | 0.316 | 0.232 | | 15,798 | 110 |

**Robustness to the MA definition** (log p and gap; same FE as rows 1 and 3)

| MA | log p | gap |
|---|---|---|
| θ 8.22, interpolated (main) | 0.130 (0.098) | 0.234 (0.138) |
| θ 8.22, decade step | 0.052 (0.055) | 0.120 (0.061) |
| θ 3.05 (HR), interpolated | 0.365 (0.267) | 0.655 (0.378) |
| θ 3.05, step | 0.145 (0.151) | 0.333 (0.170) |
| θ 3.05, network only | 0.295 (0.270) | 0.509 (0.426) |
| raw $ (DH-literal), θ 8.22 | 0.016 (0.013) | 0.032 (0.011) |

Why the θ = 3.05 coefficients are about 2.8× larger: log MA(3.05) varies about a third as much as log MA(8.22) (SD
0.37 vs 1.00 in 1870), so the implied effect of a given network change is similar. The step versions are smaller,
because the decade jump is dated to the census year rather than spread over the decade.

**By group and product** (log p, town + product×year-month FE; by product: town + year-month FE)

| sample | log MA | network-only | N | towns |
|---|---|---|---|---|
| export goods | 0.134 (0.120), wild p 0.32 | 0.109 (0.128) | 14,595 | 107 |
| local goods | 0.123 (0.126), wild p 0.34 | 0.112 (0.129) | 12,331 | 109 |
| wheat | 0.095 (0.198) | 0.054 (0.207) | 3,733 | 101 |
| corn | 0.104 (0.170) | 0.071 (0.177) | 3,612 | 103 |
| oats | 0.131 (0.124) | 0.133 (0.127) | 3,734 | 101 |
| hogs | 0.199 (0.133), wild p 0.15 | 0.163 (0.132) | 2,125 | 84 |
| cattle | 0.075 (0.164) | 0.115 (0.193) | 1,348 | 64 |
| butter | −0.098 (0.154) | −0.121 (0.157) | 3,811 | 108 |
| eggs | −0.108 (0.133) | −0.102 (0.133) | 3,746 | 103 |
| potatoes | 0.309 (0.304) | 0.263 (0.310) | 3,033 | 93 |
| **hay** | **0.642 (0.129), wild p 0.005** | 0.671 (0.123) | 1,715 | 70 |
| hay, decade step | 0.211 (0.047) | | 1,715 | 70 |
| hay, excluding KS and NE | 0.848 (0.085), wild p 0.002 | | 1,429 | 48 |
| hay, 1870–1889 | 0.765 (0.118), wild p 0.02 | | 1,200 | 47 |
| hay, + state×year FE | 0.621 (0.386), wild p 0.13 | | 1,685 | 70 |
| hay, Ohio only | 0.514 (1.54) | | 852 | 25 |

Periods: 1870–1889 gives 0.060 (0.083), N 17,212; 1890–1922 gives 0.624 (0.362), N 9,717. The later period has
little network variation, so its estimate leans on population growth.

**Freight cost to Chicago (DH arbitrage).** Regressor: log(1 + c_o,Chicago / 38.7).

| outcome | sample | FE | est | SE | N |
|---|---|---|---|---|---|
| gap | export goods | product×year + product×month (no town FE) | **−1.65** | 0.62 | 12,526 |
| gap | export goods | + town | −1.09 | 1.15 | 12,522 |
| gap | export, decade step | + town | −0.71 | 0.49 | 12,522 |
| log p | export goods | town + product×year-month | −0.76 (wild p 0.46) | 0.97 | 14,595 |
| gap | hogs / cattle / wheat / corn | town + year + month | −1.19 / −1.21 / −0.32 / −0.54 | 0.95 / 1.58 / 1.64 / 1.40 | |

The signs match theory and the magnitudes are close to −1, but only the cross-sectional estimate is precise
(`fig_gap_vs_chicago_cost.png`).

**Dispersion**

| outcome | regressor | FE | est | SE | N |
|---|---|---|---|---|---|
| \|log p − leave-one-out product-month mean\| (cells with 3+ towns) | log MA | product×month | −0.190 | 0.024 | 26,230 |
| same | log MA | + town | −0.194 | 0.105 | 26,228 |
| same | network-only log MA | + town | −0.154 | 0.106 | 26,228 |
| same | log freight to Chicago | product×month | +1.08 | 0.24 | 26,230 |
| \|gap to Chicago/NY\| | log freight to Chicago | town + p×y + p×m | +1.21 | 0.44 | 15,798 |
| \|log p_i − log p_j\|, same product-month (town pairs) | log(1 + c_ij/38.7) | product×month | +1.52 | 0.11 | 152,451 |
| same | + log distance | product×month | +1.02 | 0.23 | 152,451 |
| same | log(1 + c_ij/38.7) | product×month + pair | −0.15 | 0.35 | 152,305 |

The pair regressions use two-way clustering by both towns.

## 4. Figures

- `fig_ma_by_county.png`: log MA by decade for each sample county, with census population and with 1870 population.
- `fig_map_dlnma_1870_1890.png`: change in network-only log MA, 1870–1890, across ten Midwestern states, with the
  price towns.
- `fig_binscatter_logp_ma.png`: residualized log price vs residualized log MA, export and local goods.
- `fig_coef_by_product.png`: elasticity by product with 95% CIs, census vs 1870 population.
- `fig_gap_vs_chicago_cost.png`: gap to Chicago vs freight to Chicago, across towns and within towns, against the
  slope-−1 line.

Other files: `results.csv` (every coefficient, with N, towns, counties, SEs and wild-bootstrap p-values) and
`panel_ma.csv.gz` (the panel with every MA variable attached).

## 5. Caveats

1. **Little identifying variation.** Within town and product-month, log MA moves by 0.05 SD. It moves mostly in the
   1870s–80s and mostly in KS/NE, the counties being settled. With 107 county clusters inference is fine, but the
   effective number of "events" is still small. Pooled estimates rest on comparing KS/NE with IA/MI/OH; the
   product × state × year FE removes that comparison, and with it the positive estimate (−0.07, SE 0.14).
2. **MA conflates the network with population growth.** The census-population MA rises everywhere after 1890 through
   population growth, which is correlated with local demand and prices. The network-only (1870-population) version
   is the cleaner one; its estimates are similar but no more precise.
3. **DH's network is decadal, and its non-1870/1890 decades are less vetted.** Interpolation spreads each change
   linearly over the decade; the true line openings are lumpy (the Atack 1-year brackets in `data/national/` could
   time them). The decade-step results are smaller (0.05 vs 0.13), so timing matters.
4. **1890 county geography.** Areal reallocation assumes population is uniform within each census county. Towns
   inherit their county's MA (no town-level network node), and the own county is excluded, so a town's own depot
   enters only through its county's centroid connectors.
5. **The iceberg conversion matters.** P̄ = $38.7/ton is HR's economy-wide value per ton. It is far too high for hay
   (about $8–10/ton) and far too low for butter or eggs, so ad valorem freight is mismeasured product by product.
   A product-specific τ = 1 + c/p_product would sharpen the arbitrage tests. The DH-literal raw-$ variant (c^−8.22)
   is dominated by the 1870 frontier counties.
6. **Benchmarks.** Chicago covers wheat, corn, hogs and cattle throughout, and oats and potatoes only from 1890; New
   York butter and eggs from 1890; there is no hay benchmark. The gap sample is therefore mostly grain and livestock.
7. **Wild bootstrap.** The bootstrap is my own WCR implementation; it was not checked against `boottest`/`fwildclusterboot`.
   It matches the CRV1 t-statistic at weight 1 by construction.

## References

- Donaldson, D., and R. Hornbeck (2016). "Railroads and American Economic Growth: A 'Market Access' Approach."
  *QJE* 131(2): 799–858. Network data: "Railroad Network Data 1830–1920" (RR_NetworkDatabase_DH_Oct2015).
- Hornbeck, R., and M. Rotemberg (2024). "Growth Off the Rails: Aggregate Productivity Growth in Distorted
  Economies." Replication package, Harvard Dataverse doi:10.7910/DVN/RTFFRU.
- Haines, M. R., and ICPSR. "Historical, Demographic, Economic, and Social Data: The United States, 1790–2002." ICPSR 2896.
- Hornbeck, R. (2010). "Barbed Wire," *QJE*: the border-fix (areal reallocation) procedure.
- Cameron, A. C., J. Gelbach, and D. Miller (2008). "Bootstrap-Based Improvements for Inference with Clustered
  Errors." *REStat*. Webb, M. (2023), six-point weights.
