# Market access for newspaper places, 1900–1925

Branch `claude/maps`. Script: `scripts/maps/26_market_access.py`. Output: `data/maps/market_access_newspaper_places.csv.gz`, one row per newspaper place and year.

## Definition
Market access follows Donaldson & Hornbeck (2016), measured to county populations:

MA_o,t = Σ_{d ≠ own county} P_d,t · c_od,t^(−θ)

- θ takes three values:
  - 1, a gravity-style benchmark;
  - 3.8, a lower trade elasticity used in robustness work;
  - 8.22, Donaldson & Hornbeck's baseline.
- Logs are included: `lnMA_theta*`.
- c_od,t is the least-cost freight route from place o to the centroid of county d, in dollars per ton, on the year-t network.
- P_d,t is county population, linearly interpolated between the 1900, 1910, 1920 and 1930 censuses. Source is the NBER `cencounts` file (R. Forstall, Census Bureau), keyed by county FIPS. Centroids are internal points from the 2020 Census gazetteer.
- The origin's own county is excluded. Counties not yet created in a census year have population 0 that year.

## Origins: newspaper places
- Every Chronicling America title with any issue between 1900 and 1925 (`data/raw/ca_titles.csv` on `main`).
- Places are grouped by (state, city, lat, lon). That gives 1,220 places, carrying title counts and LCCNs.
- Each place is snapped to the nearest network town within 5 km. If none is that close, it is added as its own node with dirt-road links.

## Network by year
Each town has two layers, rail and road, plus county-centroid nodes.

| Link | Source | Cost (per ton-mile unless noted) |
|---|---|---|
| Steam rail | Atack GIS node-link edges (`data/national/rail_atack_{1898,1903,1911}_edges.csv.gz`). Benchmark 1898 for 1900–02, 1903 for 1903–10, 1911 for 1911–19. From 1920: Atack 1911 plus the Donaldson–Hornbeck 1920 additions (`rail_atack_1920_*`, 7,837 new miles, mostly TX, FL, MT, CA, OK, OR). Unioned with steam edges from the regional map panel for year t. | 0.63¢ (DH) |
| Road, observed | Regional panel road edges (Harrisburg region; Blue Books, AAA, Clason) that exist in year t, with surface class | dirt/unknown 23.1¢ (DH wagon). Macadam/gravel/"improved" 15¢ and hard-surfaced/concrete 12¢ are **assumptions** (see below). |
| Road, fallback | Everywhere: each town is linked to its 6 nearest towns within 30 miles, at crow-fly × 1.25 | 23.1¢ |
| Water | DH Components 0, 1, 4 (rivers, canals, sea/lake routes) | 0.49¢ (DH) |
| Transshipment between rail, road and water | at every town (water: within 3 km of a waterway) | 50¢ per ton (DH) |
| County centroid | linked to its 3 nearest towns, at crow-fly × 1.25 | 23.1¢ |

**Improved-road costs.** Contemporary Office of Public Roads estimates put hauling on good macadam at roughly half the cost of hauling on dirt. The 15¢ and 12¢ figures are placeholders until those sources are cited and parameterized. Sensitivity runs should vary them.

## What changes over time in the current version
- **Rail, nationally:** at the 1903, 1911 and 1920 benchmarks. Timing within 1912–1919 is not yet resolved, because Atack stops at 1911 and DH is decadal. The plan is to time those additions from ICC state mileage and RM 1912/1924 map reading.
- **Roads, Harrisburg region only:** year by year, from the panel. That covers new links and surface upgrades from Blue Books 1910–1923, AAA 1916–1924 and Clason 1926.
- **Roads, rest of US:** the dirt fallback only, which never changes. National Clason 1926 (all 44 sheets downloaded and being georeferenced) will add improved roads for 1926. Earlier years need Blue Books, OPR county shares and state highway maps (`notes/national_network_plan.md`).
- **Population:** every year, by interpolation.

The current output is therefore a first version. Rail market access is right at benchmark years. Road market access is only meaningful in the Harrisburg region until the national road network is read.

## Caveats
- County populations are on historical county definitions as reported in each census, keyed to modern FIPS; centroids are modern internal points. Counties that were split are approximated.
- Dirt-road fallback distances are crow-fly × 1.25, not real roads.
- Interurbans are excluded from the freight network; a passenger-access variant is planned.
- Waterways: DH Components 0 (navigable rivers), 1 (canals) and 4 (sea/lake routes), time-invariant, at 0.49¢ per ton-mile; towns within 3 km of a waterway get a 50¢ transshipment link. Canals abandoned before 1900 are still included (DH defines the network as of 1890), which overstates water access in a few canal corridors.

## Extension: local prices (2026-12-08, branch `claude/rail-price-regs`)
`output/rail_price_regs/README.md` regresses market_local prices on the town's own rail arrival (Atack bracket, 2 km).
Only 4–7 of 113 price towns have prices before and after arrival, so the own-depot design is badly underpowered. Market
access fixes that: every town's MA (and its least-cost freight cost to Chicago, c_o,Chicago,t) changes when any nearby
line opens, so the 100+ towns already on a line in 1870 also contribute within-town variation. Natural regressions:
log(p_local/p_Chicago) on log c_o,Chicago,t for export goods (wheat, corn, oats, hogs, cattle); log p on lnMA for
local goods (butter, eggs, hay); |Δ log p_ij| on the bilateral least cost c_ij,t for town pairs. Requires extending this
MA back to the Atack 1868–1893 benchmarks with 1870–1890 county populations, since most price observations are 1870s–80s.

## Done: MA 1870–1920 and price regressions (2026-12-08, branch `claude/rail-price-regs`)
County MA by decade 1870–1920 is built from the DH county-to-county cost matrices for every decade
(`NSFtranspCost.dta`), with Haines county populations moved to 1890 borders
(`scripts/market_access/build_county_ma.py`, output `data/market_access/`). It covers θ = 8.22 and 3.05, an
iceberg τ = 1 + c/38.7 (HR 2024), a 1870-population network-only version, and freight to Chicago and New York.
Price regressions and the write-up are in `output/market_access/README.md`. In short: positive but insignificant
elasticities (0.13, SE 0.10); the arbitrage slope on freight to Chicago is about −1 across towns but imprecise within
towns; hay is the one robust product (0.64, SE 0.13). The pooled sign does not survive product × state × year FE.
