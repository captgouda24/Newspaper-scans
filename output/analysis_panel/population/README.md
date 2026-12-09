# Local farm-gate prices and population: first regressions (2026-12-09, exploratory)

Script: `pop_price_regs.py` (about 4 minutes at `nice 19`). Every coefficient is in `out/results.csv` (241 rows);
the analysis panel is `out/panel.csv.gz`, the buy/sell spread cells are `out/spreads.csv.gz`, and the paper → town →
county → DH-county map is `out/papers.csv`. Coverage by decade is in `out/coverage.csv`.

**Short version.** Within a state and year, local prices in more populous counties are no higher than elsewhere
(pooled elasticity about 0.00, SE 0.02, whether or not freight cost to Chicago is controlled). Population growth
within a county does not predict price changes once state × year effects are absorbed (−0.01 to −0.04). In Kansas and
Nebraska it predicts *lower* prices (−0.08 to −0.11, SE 0.04). That fits the supply story (settlement adds producers
faster than buyers) and is the opposite of what the buyer-competition story predicts. The sell–buy spread, the cleanest
margin measure here, does not narrow with population (cross-section −0.015, SE 0.010; within county noisy). The one
pattern that holds across specifications is that **local-consumption goods (butter, eggs, potatoes) carry a population
gradient 5–8 log points per log population higher than export goods (wheat, corn, hogs)**: cross-section 0.056 (0.022),
within county 0.082 (0.029), in both Kansas/Nebraska and Ohio/Iowa/Michigan. That is what a local-demand story
predicts. It rests on about 100 papers for butter and eggs, and it could also come from quality or grade differences.

## Data

| input | source, licence | file, size, checksum |
|---|---|---|
| Local prices | `output/analysis_panel/rows.parquet` (claude/analysis-panel) | 366,717 first-reading rows |
| Paper → town → GNIS, county | claude/dun-near-papers `data/dun_near/paper_towns.csv` | 1,308 towns |
| **County population 1790–2010** | Schroeder, J. P. (2016), *Historical Population Estimates for 2010 U.S. States, Counties and Metro/Micro Areas, 1790–2010*, DRUM, doi:10.13020/D6XW2H, **CC BY 4.0**. URL: `https://conservancy.umn.edu/server/api/core/bitstreams/c3a5e48f-1462-49a1-b371-78d8cf4aefd4/content` | `county2010_hist_pops.xlsx`, 9,166,710 B, md5 `73ceb2443b00e0d2c0388c1cccc920d1`, sha256 `937407f51b115d7611b99d18e5f95ea6c8a6fdf2ce1786be3fe8de507d72b274` |
| its documentation | same item, `.../bitstreams/0e3f809b-7ce1-42ac-9a68-8f0a4f416652/content` | `Schroeder_HistPopEst_1790-2010.pdf`, 621,376 B, md5 `b605686bb11ee467a2bc3a807421d645`, sha256 `ab00b82d…b8ba86` |
| **Town (place) population 1790–2010** | Stanford CESTA, *United States Historical City Populations* (US Census Bureau places that reached 2,500 at some census, plus state data centers and Lahmeyer/populstat). README: "The data compiled here is public domain"; scripts MIT. `https://raw.githubusercontent.com/cestastanford/historical-us-city-populations/master/data/1790-2010_MASTER.csv` | `1790-2010_MASTER.csv`, 2,157,987 B, md5 `ad9c9b6304efd70e6e2563944df9e6c6`, sha256 `4beb74cf86adb57bdd8d8481022b670af7299447dad78a5ed27c99337c0a83d7` (CR line endings) |
| **Rail/transport cost** | Donaldson & Hornbeck (2016) network database, HF `captgouda24/newspaper-ads-data` `maps/nber/DH2015.rar` (sha256 `a3da71cddfbdce3003b800ca5a9abdd9ddf6ed69a5ebc3c354a84502b82fdd1d`), file `Data/Transportation_Costs_AllDecades/NSFtranspCost.dta` (375,522,907 B, sha256 `642e9054…c899cc799`): county-to-county least cost by decade network 1830–1920 plus no-railroad cost, **1890 county definitions and 1890 freight rates** ($/ton) | extract `data/dh_cost_to_markets.csv` (cost from all 2,797 counties to 23 market counties, 64,331 rows, 11,291,865 B, sha256 `faf56a67371b553bc333ac4435743cbea9d7f25f1f39c82e6f8c38e2b53cefe6`); `data/dh_cost_to_markets_ids.csv`; `data/Cost_ID_county.xlsx` (sha256 `62182c5c…5778b28`); `data/DH_AllDecades_ReadMe.docx` |
| Rail arrival | `data/national/town_rail_arrival.csv.gz` (main), 2 km bracket; rail = year ≥ bracket midpoint | |
| Markets | `data/market_cities.csv` tier A (47 of 47 located in the CESTA file, for great-circle miles) | |

The rar and the 375 MB `.dta` were deleted after extraction. Only the small extract is kept. Forstall's 1996 Census
volume (the source behind the 1870–1890 county counts) is public domain, 14.9 MB of PDF tables
(`www2.census.gov/library/publications/decennial/1990/population-of-states-and-counties-us-1790-1990/…`). It was not
needed because Schroeder's file already contains these counts, built from NHGIS/Forstall. NHGIS and ICPSR 2896 were
not used, because both need accounts.

**County boundaries.** Schroeder's file holds populations for *2010* counties at every census. Where a county's
boundary did not change, the value is the census count (an integer). Where it did change, the historical counties'
populations are reallocated with cartographic-dasymetric weights from 1990 block groups. For our 214 sample counties,
the share holding an exact count is 0.61 in 1870, 0.74 in 1880, 0.83 in 1890 and 0.86–0.93 after 1900. In Kansas and
Nebraska it is 0.49 in 1870 (frontier counties carved up later), 0.79 in 1880 and 0.98 in 1890. Fixed boundaries are
what the within-county design needs: growth is never a boundary artefact. The cost is that 1870s Plains values are
model estimates. Eight sample counties had zero estimated population in 1870 (unsettled), so those county-months have
no log population before 1880. Papers are placed in the modern county named in `paper_towns.csv` (state + county
name match: 314 of 316 papers. Washington DC and Julesburg NE, coded "Sedgwick;Deuel", are dropped). The DH 1890 county
is the same-named 1890 county (306 papers) or the nearest 1890 county centroid (10, all western). The median distance
from town to the DH county centroid is 8 km (max 87 km, western counties).

**Population interpolation.** Log-linear between census dates (1 June; 15 April 1910; 1 January 1920), using 1930 for
1920–22. "Census years ±1" uses only issues within 12 months of a census date, with the census value itself. Town
population is interpolated only between two positive CESTA values (zeros in that file mean "not listed"). DH costs are
interpolated log-linearly between decade networks.

**Prices** (as in claude/rail-price-regs): place_tier home; nine products (wheat, corn, oats, potatoes $/bu; hogs, cattle
$/cwt; butter $/lb; eggs $/doz; hay $/ton). The default sample is `analysis_default==1` (farm/dual goods, buy side,
high/medium side confidence). Accepted repairs are `repaired_std` at high/medium confidence. Dropped: low-confidence
repairs, decimal shifts, '?' fills (`illegible_digit`), illegible, missing print, ambiguous, conflict, unparsed (3,373
rows); price_flag not ok/inferred/guessed or failed `price_check` without an accepted repair (746); more than 4× from
the product-decade median (160). 100,638 clean home rows → default sample → **46,780 issue × product observations
(median log price of the issue's rows), 314 papers, 214 counties**. Of these, 42.9k observations, 168 papers and
111 counties are in KS/NE/OH/IA/MI. The other ~30 states add 146 papers but only 3.5k observations. Benchmarks: the
`chi` column (Chicago grains and livestock, NY butter 1890–1916, eggs 1890–1913).

### Coverage (papers matched to county population, by decade of the issue)

| decade | obs | papers | with county pop | within ±1 yr of a census | with town pop (CESTA) | counties |
|---|---|---|---|---|---|---|
| 1870s | 10,559 | 99 | 99 | 56 | 40 | 79 |
| 1880s | 8,297 | 114 | 114 | 53 | 51 | 93 |
| 1890s | 8,244 | 98 | 98 | 52 | 53 | 84 |
| 1900s | 11,050 | 95 | 95 | 62 | 57 | 78 |
| 1910s | 7,691 | 69 | 69 | 52 | 43 | 60 |
| 1920–22 | 939 | 28 | 28 | 18 | 17 | 26 |

Town population covers 153 papers (26k observations). CESTA lists mainly places that reached 2,500 at some census
(134 of these papers' values are Census Bureau, 18 include Lahmeyer's rounded figures for places under 2,500). **The
town-population sample is therefore the larger towns, not a random half.** Building a full place series (every
incorporated village, 1870–1920) would mean transcribing the census "population of minor civil divisions" tables, which
is more than an hour's work. It was skipped, so county population is the main regressor.

**How much within-county variation is there?** Over each county's observed span, the median range of log county
population is 0.05 (IQR 0.00–0.28). In Kansas/Nebraska the median range is 0.33, in Ohio/Iowa/Michigan 0.08, and in
the other states ~0. So the within-county estimates come mostly from the Plains.

## 1. Cross-section: log price on log county population (state × year FE)

Pooled with product × year-month FE and state × year FE (columns 1–3) or product × state × year FE (column 4). SEs are
clustered by county. "DH cost" is log least-cost freight to Cook County IL on the network of that date; "miles" is log
great-circle miles to Chicago plus log miles to the nearest tier-A market.

| sample | (1) no cost | (2) + DH cost | (3) + miles | (4) + DH cost, prod×state×year FE | N | papers | counties |
|---|---|---|---|---|---|---|---|
| all states | −0.004 (0.019) | 0.003 (0.019) | −0.001 (0.019) | 0.009 (0.017) | 46,519 | 305 | 207 |
| 5 states | −0.003 (0.019) | 0.004 (0.019) | 0.001 (0.019) | 0.009 (0.017) | 42,913 | 168 | 111 |
| KS, NE | −0.003 (0.027) | 0.018 (0.020) | 0.015 (0.019) | 0.022 (0.022) | 10,679 | 67 | 43 |
| OH, IA, MI | −0.003 (0.027) | 0.002 (0.027) | −0.002 (0.026) | 0.009 (0.024) | 31,015 | 101 | 68 |

Cost coefficients (column 2): DH cost 0.044 (0.036) for all states, 0.111 (0.089) for KS/NE, 0.038 (0.041) for the
east. Within a state and year, farther from Chicago does **not** mean a lower farm-gate price. In Ohio, farther from
Chicago means closer to the eastern seaboard, and within KS/NE the cost range is narrow, so state × year FE leave little
of the freight gradient. In KS/NE the miles specification gives +0.59 (0.20) on Chicago miles and −0.12 (0.04) on
nearest-market miles, i.e. the nearest market (Kansas City, Omaha, St Joseph) matters there. Adding rail status and min
cost to any market: population −0.002 (0.019), rail 0.053 (0.027). Gap to Chicago/NY (product × year + product ×
month FE): population 0.007 (0.017).

By product (year-month + state × year FE; without / with DH cost):

| product | no cost | + DH cost | N | papers | counties |
|---|---|---|---|---|---|
| wheat | 0.024 (0.008) | 0.019 (0.010) | 8,756 | 223 | 150 |
| corn | −0.027 (0.033) | 0.007 (0.033) | 8,921 | 238 | 163 |
| oats | −0.054 (0.021) | −0.033 (0.020) | 8,793 | 224 | 153 |
| hogs | 0.031 (0.012) | −0.000 (0.021) | 5,573 | 149 | 114 |
| cattle | −0.009 (0.036) | −0.024 (0.033) | 3,771 | 121 | 94 |
| hay | 0.024 (0.042) | 0.070 (0.041) | 3,785 | 131 | 100 |
| potatoes | −0.020 (0.030) | −0.028 (0.029) | 1,610 | 65 | 51 |
| **butter** | **0.122 (0.044)** | **0.109 (0.039)** | 2,425 | 96 | 78 |
| **eggs** | **0.056 (0.021)** | **0.049 (0.023)** | 2,600 | 102 | 83 |

Town population (CESTA subsample, 148 papers, 95 counties): log town pop 0.022 (0.010) alone. With county pop and DH
cost, town 0.008 (0.027) and county 0.039 (0.060). The two are too collinear in this subsample to separate.

## 2. Within county: population growth and price changes

| sample | county FE + prod×ym | + state×year | + DH cost + rail | paper FE + prod×ym | county FE + prod×state×year | census ±1, county FE | census ±1, + state×year | N (main) | papers | counties |
|---|---|---|---|---|---|---|---|---|---|---|
| all | 0.076 (0.022) | −0.014 (0.027) | −0.010 (0.038) | 0.070 (0.032) | −0.043 (0.030) | 0.066 (0.067) | −0.050 (0.052) | 46,524 | 307 | 207 |
| 5 states | 0.086 (0.023) | −0.012 (0.027) | −0.009 (0.039) | 0.075 (0.035) | −0.043 (0.030) | 0.071 (0.070) | −0.045 (0.053) | 42,913 | 168 | 111 |
| **KS, NE** | −0.083 (0.039) | **−0.082 (0.032)** | −0.094 (0.039) | −0.086 (0.035) | **−0.085 (0.036)** | −0.214 (0.074) | −0.212 (0.057) | 10,681 | 67 | 43 |
| OH, IA, MI | 0.111 (0.050) | 0.050 (0.032) | 0.054 (0.064) | 0.120 (0.055) | 0.048 (0.036) | 0.146 (0.094) | 0.053 (0.035) | 31,015 | 101 | 68 |

The census ±1 samples are 2,540 observations (45 papers, 35 counties) for KS/NE and 6,795 (76, 58) for the east.
Without state × year FE the pooled positive coefficient (0.076) is mostly cross-state differences in trends: it goes to
zero once state × year is absorbed. KS/NE checks (county FE + product × state × year): 1880–1922 only −0.113 (0.047);
wheat/corn/hogs only −0.066 (0.042); butter/eggs/potatoes only −0.44 (0.55, 13 papers, uninformative); gap to
Chicago/NY −0.081 (0.030). By product (county FE + year-month + state × year): butter 0.61 (0.09, 80 papers), oats
−0.17 (0.02), wheat −0.05 (0.02), hay −0.13 (0.06), eggs −0.12 (0.06), others ~0 with large SEs. The butter number
rests on a few counties with long butter series, so I would not lean on it. Town population, within county: 0.039
(0.046); with state × year and county pop, −0.057 (0.044).

## 3. The monopoly idea: margins rather than levels

**Sell − buy spread.** Same issue, product and grade, both sides quoted at high/medium side confidence: 3,058 cells,
3,056 kept (|spread| < log 4), 4% negative. This is a small sample: **about 50 papers and 38 counties**, mostly
butter (809 cells), eggs (695), corn (457), potatoes (346), oats (322), hay (246), wheat (149).

| spec | log county pop | N | papers | counties |
|---|---|---|---|---|
| product×year + product×month FE | −0.038 (0.024) | 3,029 | 51 | 39 |
| + state FE + DH cost | −0.003 (0.013) | 3,028 | 50 | 38 |
| product×year + state×year FE + DH cost | −0.015 (0.010) | 3,023 | 48 | 38 |
| county FE + product×year | 0.048 (0.072) | 3,026 | 48 | 36 |
| county FE + product×year + state×year | −0.141 (0.100) | 3,021 | 46 | 36 |
| 5 states, state×year + DH cost | −0.021 (0.010) | 2,658 | 43 | 34 |
| 5 states, county FE | 0.058 (0.075) | 2,660 | 43 | 32 |
| town pop, state FE + DH cost | 0.020 (0.026) | 2,361 | 36 | 27 |
| town pop, county FE | 0.056 (0.085) | 2,360 | 35 | 26 |

By product (state FE + DH cost): butter −0.010 (0.029), eggs −0.022 (0.012), potatoes −0.005 (0.025), corn 0.071
(0.060), oats −0.084 (0.041), wheat 0.20 (0.04, 8 papers), hay 0.32 (0.15, 7 papers). Within county, all are noisy.
Spreads in bigger counties are at most a point or two narrower (−0.015 to −0.021 per log point of population,
marginal). A doubling of population (log 0.69) would mean about a 1-point narrower spread, which is economically
small. Within county, nothing.

**Buy price relative to Chicago net of freight.** For wheat, corn, oats, hogs, cattle and potatoes:
netgap = log p_local − log(p_Chicago − τ), with τ the DH cost to Chicago converted to $/unit (1890 rates; median τ/p_Chicago:
corn 0.24, potatoes 0.20, oats 0.17, wheat 0.13, cattle 0.05, hogs 0.04, which is plausible). Cross-section with
state × year FE: −0.074 (0.035), N 32,970, 295 papers, 199 counties. Within county with state × year: −0.100 (0.037).
5 states: −0.073 (0.036) and −0.098 (0.038). Taken literally, more populous counties pay farmers *less* relative to the
freight-adjusted Chicago price. That is the wrong sign for "more buyers, less monopsony". But the measure imposes a
one-for-one pass-through of 1890-rate freight, and the coefficient on population shifts with how wrong τ is (bigger
counties have more rail lines and lower true rates), so I read it as "no sign of a population-competition premium".
I would not read it as evidence of more monopsony.

## 4. Export goods vs local-consumption goods

Pooled over wheat, corn, hogs (export) and butter, eggs, potatoes (local). The interaction is log pop × local. With a
common state × year FE the interaction is 0.010 (0.023); with product × state × year FE (preferred, because each good
gets its own state-year level):

| sample | export slope | local − export | N | papers | counties |
|---|---|---|---|---|---|
| cross-section, all | 0.007 (0.017) | **0.056 (0.022)** | 29,885 | 274 | 187 |
| cross-section, 5 states | 0.007 (0.018) | 0.052 (0.022) | 27,530 | 166 | 110 |
| cross-section, KS NE | 0.020 (0.020) | 0.061 (0.053) | 6,843 | 66 | 43 |
| cross-section, OH IA MI | 0.005 (0.027) | 0.057 (0.028) | 20,027 | 100 | 67 |
| within county, all | −0.027 (0.034) | **0.082 (0.029)** | 29,878 | 268 | 181 |
| within county, 5 states | −0.026 (0.034) | 0.078 (0.029) | 27,528 | 164 | 108 |
| within county, KS NE | −0.065 (0.042) | 0.049 (0.022) | 6,842 | 65 | 42 |
| within county, OH IA MI | 0.061 (0.059) | 0.065 (0.033) | 20,026 | 99 | 66 |
| town pop, cross-section | 0.023 (0.010) | 0.031 (0.019) | 17,028 | 146 | 94 |
| town pop, within county | 0.067 (0.054) | 0.015 (0.020) | 17,036 | 147 | 93 |

## What is and is not identified

- **Population levels (1).** Not identified, as the owner says. Land quality, settlement date, county seat status,
  rail lines and the paper's own selection (bigger towns kept papers and got digitized) all move with population. The
  estimate is a zero with a tight SE (±0.04). That rules out a large *unconditional* population premium in farm-gate
  prices for the bulk goods, but it does not say population has no causal effect.
- **Population growth (2).** With county and state × year FE, the coefficient compares counties that grew faster than
  their state in the same years. Growth is not random either: in KS/NE it is settlement of new land, which adds supply.
  The negative Plains coefficient (−0.08, robust to rail status, freight cost, dropping the 1870s and the Chicago-gap
  version) is what supply expansion predicts, and the opposite of a buyer-competition effect. With 43 Plains counties
  and much of the 1870s population estimated (Schroeder's 1870 values are reallocations for half the KS/NE counties),
  treat it as suggestive. Elsewhere there is too little within-county change in population (median range 0.05 log
  points) to say anything.
- **Margins (3).** The sell–buy spread differences out a common supply shock, so it is the best available test of the
  monopoly idea. It shows no material narrowing with population, but it rests on ~50 papers, mostly butter and eggs,
  where "sell" is often a retail price, so the spread mixes a retail markup with the dealer margin. The net-of-freight
  gap depends on DH 1890 rates and is not a clean test.
- **Heterogeneity (4).** This is the most informative result. Supply shocks from land quality should hit wheat, corn
  and hogs at least as hard as butter and eggs, so a *differential* gradient differences out much of the land-quality
  confound. The differential is positive (+0.05 to +0.08) in levels and within county, in both regions. That is
  consistent with local demand (population) raising prices of goods that are not priced off Chicago. What remains
  unidentified: butter and eggs grades and channels may differ with town size (creamery vs dairy butter, fresh vs
  storage eggs, a dealer's buying price drifting toward retail in bigger towns). The panel pools grades within an issue.
  Potatoes, the third local good, are thin (65 papers).
- **Small samples.** KS/NE: 67 papers, 43 counties. Spreads: ~50 papers. Butter/eggs: ~100 papers each, and
  butter/eggs/potatoes within KS/NE: 13 papers. With 40–70 clusters the CRV1 SEs are roughly right, but no wild
  bootstrap was run.

## Next steps that would identify more

1. A within-product **grade control** for butter and eggs (creamery/dairy, fresh/storage from `grade_text`) before
   reading the local-goods differential as demand.
2. **Place populations for all incorporated places** (census MCD tables 1880–1920), so that the town (number of
   buyers) can be separated from the county (number of sellers).
3. **Number of buyers directly**: Dun & Bradstreet counts of grain dealers, elevators, creameries and produce merchants
   per town (claude/dun-near-papers) are closer to the monopsony mechanism than population. The spread or netgap on
   the count of dealers, within town over Dun years, would be the direct test.
4. A shift-share or settlement-timing instrument for Plains population (e.g. land-office openings, distance to the
   frontier line by decade) to separate the supply effect of settlement from the demand effect of town growth.

## Files

- `pop_price_regs.py`: the whole pipeline (arguments are paths; run with `python3 -I`)
- `out/results.csv`: table, spec, term, est, se, p, n, papers, counties, note
- `out/panel.csv.gz`: issue × product panel with population, costs, gap, netgap
- `out/spreads.csv.gz`: buy/sell spread cells
- `out/papers.csv`: paper → town → county (GEOID10) → census populations, CESTA town populations, DH county, costs by decade, miles
- `out/coverage.csv`
- `data/dh_cost_to_markets.csv` (+ `_ids.csv`, `Cost_ID_county.xlsx`, `DH_AllDecades_ReadMe.docx`): the DH extract
- `dl/`: the downloaded Schroeder and CESTA files (small; keep or re-download from the URLs above)
