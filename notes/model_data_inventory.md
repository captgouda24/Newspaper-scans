# Data inventory for a model of local grain demand, supply and buyer conduct (1850-1922)

Branch `claude/model-data`, written 2026-12-13. Focus states are KS, NE, IA, OH and MI, extended nationally where noted.

**The model.** Weather shocks shift local supply. They enter as predicted output versus actual output, and they also affect crop choice. The rest of the model covers:
- entry of local buyers (elevators and grain dealers);
- shipments to terminal markets;
- the split between local use and export;
- local buyers' market power and spatial competition, inferred from town prices that the newspapers report.

**Verification standard.** Unless an item is marked **unverified**, it was checked on a live page, a catalogue API or a small text download. The checks were made on 2026-12-13, or on 2026-12-09 by the `claude/gaez` work, which this note cites. Both sources used the honest User-Agent. Nothing large was downloaded.

**What was downloaded.** The largest items were:
- an 11 MB NOAA paleo text file;
- two 5 MB USHCN archives;
- a handful of Internet Archive (IA) OCR text files of 0.2-3 MB.

They were used for the persistence statistics in §1.4 and are not stored in this branch.

**Biggest finding.** Much of items 1-2 was already built on branch `claude/gaez`, which is not merged to `main`:
- a county-year weather panel for 1870-1920;
- the Kansas Board county crop pilot;
- a yield model.

Section 0 lists what exists in the project. The new findings in this note are:
- (a) the Kansas annual county panel **already exists as ICPSR 7594**;
- (b) state labour bureaus printed **county surplus-shipment tables**, which measure the home-vs-away margin directly;
- (c) the **Iowa Grain Dealers' Association "regular dealer" directory** and the *Grain Dealers' Journal* provide station-level buyer lists and entry/exit news;
- (d) weather persistence statistics, which answer the owner's Markov question.

---

## 0. What the project already has

| Item | Where | Coverage | Notes |
|---|---|---|---|
| Chicago monthly benchmark prices: wheat, corn, oats, hogs, cattle, potatoes (plus NY butter and eggs) | `data/ref/chicago_benchmarks.csv` (main) | wheat, corn, hogs and cattle 1865-01 to 1925-12; oats and potatoes 1890-1925; butter 1890-1916; eggs 1890-1913 | NBER Macrohistory ch. 4 via FRED (e.g. wheat `M04F1AUS16980M260NNBR`). Chicago only; no KC, Omaha, St Louis or Minneapolis series. |
| Chicago rail receipts inspected, by grade and month, 1878-1922 | `data/grain_grades/` (branch `claude/terminal-grades`) | 45 years, from CBOT annual reports on IA (`5222970_NN`) | The source volumes also carry receipts by railroad (see §3). |
| County-year weather 1870-1920 | `data/gaez/panel/county_year_weather_1870_1920.csv.gz` (branch `claude/gaez`) | 29,140 county-years on historical (AHCB) counties, KS NE IA OH MI MO | PRISM for 1895-1920 and an interpolated station splice for 1870-1894, plus LBDA PMDI. Method and validation are in `notes/gaez.md`. |
| Small-grain and fall/winter weather | `.../county_year_weather_smallgrain.csv.gz` (claude/gaez) | same | `fw_pcpn` = Oct-Mar precipitation before the harvest year; `sg_*` = Apr-Jun. |
| County yields | `data/gaez/panel/county_year_yields.csv`, `data/gaez/crops/ks_board_county_year.csv`, `nass_1866_1925.csv.gz` (claude/gaez) | Census 1909/1919 (IA KS NE, Hornbeck CC0); NASS county NE corn 1910-, OH 1918-, MO 1919-; Kansas Board for 1879, 1883-84, 1893-94, 1917-18 (pilot OCR) | |
| Weather-predicted potential yield | `potential_yield_county_year.csv.gz`, `lccn_year_measures.csv.gz` (claude/gaez) | county-year, merged on (lccn, year) to the price panel | Model v1: corn county-CV R2 0.73. Wheat misses aggregate year shocks. |
| Rail network and market access | `data/national/rail_atack_*`, `town_rail_arrival.csv.gz` (main); DH2015 and HR2024 on HF | 1830-1920 | Freight-cost matrices come from Donaldson-Hornbeck. |
| Dun Reference Books | LoC collection, 1859-1924. Gaps: 1861-63, 1891-98, and 1889/1890 are partial. Firm lines are transcribed by the queue (`claude/dun`, `queue-state`) | firm x town x quarter; includes line of business | Public domain (LoC). See §5. |
| Town-terminal spread benchmarks | `notes/literature.md` | FTC *Grain Trade* vol. 1 (1920): 340 country elevators in ND/SD/MT/MN, 1912-17; Green & Ballow (1928) Kansas margins | Published as aggregates only. |

---

## 1. Weather and climate, county level or finer, 1850-1922

Details and checks for 1870-1920 are in `notes/gaez/inventory_weather.md` (branch `claude/gaez`, checked 2026-12-09). This table summarises them and adds the 1850-1869 picture.

| Source | Years | Space / frequency | Variables | Access, licence | Verified |
|---|---|---|---|---|---|
| **PRISM AN** (`data.prism.oregonstate.edu/time_series/us/an/4km/...`) | monthly from **1895**; daily only from **1981** | 4 km / 800 m, monthly | ppt, tmax, tmin, tmean | no login; free to reproduce with citation, copyright OSU | yes (gaez) |
| **nClimDiv county** (`ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/`) | **1895**- | modern counties, monthly | tmax, tmin, tavg, pcp, **PDSI, PHDI, PMDI, Z** | public domain | yes (gaez) |
| nClimGrid-monthly | 1895- | 5 km, monthly | tmax, tmin, tavg, prcp | PD; 1.5-1.8 GB per variable | yes (gaez) |
| **GHCN-Daily** (`ncei.noaa.gov/pub/data/ghcn/daily/`) | from 1857 in our states, but thin before the **1891-93 jump**. Stations with both TMAX and TMIN in the 6 states: 2 by 1870, 7 by 1880, 26 by 1890, 656 by 1900 | station, daily | TMAX, TMIN, PRCP | PD | yes (gaez) |
| **GHCN-M v4** | TAVG stations in the 6 states: 40 (1870), 72 (1880), 149 (1890); PRCP 31, 64, 133 | station, monthly | TAVG and PRCP only (no tmax/tmin) | PD | yes (gaez) |
| **USHCN v2.5 raw** (`ncei.noaa.gov/pub/data/ushcn/v2.5/`) | stations with complete Apr-Sep precipitation in the 6 states: 4 (1850), 7 (1860), 17 (1870), 34 (1880), 71 (1890). Raw tavg is almost empty before 1892 | station, monthly | prcp, tavg, tmax, tmin (raw, TOB, adjusted) | PD; ~5 MB per element | yes (counted here 2026-12-13) |
| **MRCC CDMP "FORTS"**: Army forts, Smithsonian and Signal Service (`mrcc.purdue.edu/FORTS`) | **1820-1892**. In the 6 states, 25-46 station-years per year are usable in 1870-91. 71 keyed stations: KS 14, IA 14, MI 13, OH 13, NE 9, MO 8 | station, daily (fixed-hour temperatures; tmax from about 1879) | temperature, PRCP, snow | public, "research and informational purposes", cite MRCC | yes (gaez) |
| NCEI Pre-Weather Bureau networks (catalogue C01085) | Army 1820-71, Smithsonian 1848-75, Signal Service 1871-92 | images of observer forms | all observed elements | public; images only beyond FORTS keying | yes (gaez) |
| **20CR v3** (`downloads.psl.noaa.gov/Datasets/20thC_ReanV3/`) | **1806**-2015 | 1 deg; 3-hourly, daily, monthly | 2 m T, tmax, tmin, apcp, soil moisture | PD, acknowledge PSL | yes (gaez). Assimilates surface pressure only, so its precipitation is model output and is not usable at county level. |
| **LBDA v3** (`ncei.noaa.gov/pub/data/paleo/drought/LBDP-v3/`) | 0-2025: tree rings up to 1899, instrumental (NClimGrid) from 1900 | 0.5 deg, annual (JJA) | PMDI | NOAA paleo, cite | yes (gaez) |
| **LBDP climate-division PMDI** (`.../drought/CDiv-LBDP-PMDI-v1.0.txt`, 11 MB) | **210-1978**, tree-ring reconstruction throughout (no instrumental splice) | NOAA climate division, annual JJA | PMDI | cite | yes (downloaded and parsed 2026-12-13; 52 divisions in the 6 states) |
| NADA v2a (Cook et al. 2008) | 0-2006 | **2.5 deg** (286 points), JJA | PDSI | cite | yes (gaez); superseded by LBDA |
| NASPA (Stahle et al. 2020) | 0-2016 | 0.5 deg; Dec-Apr and **May-Jul** | precipitation reconstructions | cite | yes (gaez) |
| CRU TS 4.10 / Berkeley Earth / Livneh | 1901- / 1880- (daily 1 deg) / 1915- | 0.5 deg / 1 deg / 1/16 deg | | ODbL / CC BY-NC / PD | yes (gaez) |
| Schlenker-Roberts daily grid | 1950- | 2.5 mi | | | out of period (not re-verified) |
| **Weather Bureau state "Weather and Crop" bulletins** | from the early 1890s (e.g. *Monthly Review of the Iowa Weather and Crop Service*, 1892, IA `monthlyreviewio00servgoog`; *Iowa weekly weather and crop report*, IA `iowaweeklyweathe1973unse` and `...1974unse`) | station tables plus crop-condition text, weekly and monthly | temperature, precipitation, crop progress | public domain | titles verified on IA 2026-12-13; years covered by each state's run **unverified** |

**Existing county-year historical weather panels in economics papers.**
- None found for the period before 1895. The `claude/gaez` search covered Dataverse, Zenodo, GitHub and the web.
- Hornbeck (2012, Dust Bowl; Dataverse doi:10.7910/DVN/CLRPAV, CC0) carries county crops for 1910 onward. It is not a pre-1895 weather panel.
- Schlenker-Roberts starts in 1950.
- An Olmstead-Rhode county weather panel is **unverified/not found**.
- Libecap & Hansen, "Rain Follows the Plow and Dryfarming Doctrine" (JEH 62(1), 2002, pp. 86-120; https://econpapers.repec.org/RePEc:cup:jechis:v:62:y:2002:i:01:p:86-120_04) studies settlers' weather information in western Kansas 1893-94 and eastern Montana 1917-21 with a Bayesian learning model. Its station data are not deposited.
- **So the project's own `claude/gaez` panel is the best available 1870-1920 county-year growing-season panel.**

### 1.1 Recommended construction, 1850-1922

These steps extend what `claude/gaez` built.
1. **1895-1922.** Use PRISM 4 km monthly, area-weighted to historical counties (AHCB version alive on 1 June).
   - Variables: Apr-Sep precipitation; GDD 10-29C and EDD above 29C, from monthly tmin/tmax with the calibrated within-month variance term (already done).
   - Use crop-specific seasons: corn Apr-Sep; spring wheat and oats Apr-Jun; winter wheat Oct-Mar precipitation plus Apr-Jun.
   - Extend the existing file from 1920 to 1922: 2 more years of PRISM.
2. **1870-1894.** Interpolate station anomalies (GHCN-D, GHCN-M, USHCN raw, FORTS) relative to the PRISM 1895-1920 climatology, then add them back to that climatology (already done).
   - Keep the station-only series `st_*` for all years, so one estimator spans the 1895 seam.
3. **1850-1869.** A county-level panel is **not feasible** in the Plains: there are 4-17 complete-season USHCN precipitation stations in the 6 states, and Kansas and Nebraska were barely settled. Use instead:
   - climate-division or 0.5 deg **tree-ring PMDI (LBDP / LBDA)** as the drought shock;
   - for OH, MI and eastern IA only, station anomalies from FORTS and USHCN within 150 km, flagged by distance.
   - Do not use 20CR precipitation.
4. **Report** distance to the nearest station and the number of stations for each county-year. Use period fixed effects (before 1880, 1880-94, 1895 on) and instrument-style specifications that are robust to classical measurement error.

**Weaknesses.**
- (i) The network jumps in 1891-95, so pre-1895 county values are smoothed: interpolation lowers the variance and biases EDD downward when stations are sparse.
- (ii) Before about 1880, tmax and tmin rest on fixed-hour or tavg stations, so EDD and diurnal range are weak. Precipitation and mean temperature are fine.
- (iii) PRISM is itself built from the same stations, so the validation in `notes/gaez.md` is optimistic. Its sparse-network test (median county correlation 0.92-0.97 using only 1870s sites) is the honest number.
- (iv) Modern-county nClimDiv needs an area crosswalk to historical counties.
- (v) Hail, frost dates and chinch-bug and grasshopper outbreaks (e.g. Kansas 1874, 1893-94) are not in any gridded product. Newspapers and Board reports would have to supply them.
- (vi) Tree-ring PMDI has biological persistence built in; see §1.4.

### 1.2 Planting-time information set (what farmers knew when they sowed)

| Decision | Timing (verified source) | Weather data that date the information set | Other contemporaneous information |
|---|---|---|---|
| Winter wheat area sown | Sept-Oct, from *Seedtime and Harvest* (below) | monthly precipitation and temperature for **Jul-Oct of the sowing year** (PRISM or the station splice); `fw_pcpn` (Oct-Mar) is post-sowing | Kansas Board reports print **acres sown in the fall** separately from acres harvested (at least for 1917-18; `acres_sown` in `ks_board_county_year.csv`). USDA December crop reports give state winter-wheat area sown and condition. |
| Corn and spring wheat area | Apr-May (corn), Mar-Apr (spring wheat) | **previous fall and winter plus Mar-Apr** monthly weather; the previous year's harvest and prices | State weekly weather-crop bulletins (1890s on) report planting progress by week. |
| Expectations about the coming season | — | lagged own-county weather (§1.4) | |

- **Planting and harvest dates.** USDA Bureau of Statistics **Bulletin 85, *Seedtime and Harvest: Cereals, Flax, Cotton and Tobacco*** (Covert, 1912) gives planting and harvest dates east of meridians 102-104.
  - It is built from thousands of correspondents, grouped into one-degree latitude/longitude units (its Fig. 1 explains the units with a map of Kansas).
  - IA `seedtimeharvestc85cove` (verified 2026-12-13).
  - Later graphic summary: *Seedtime and Harvest: A Graphic Summary of Seasonal Work on Farm Crops* (1922; IA `seedtimeharvestg00bake`).
  - Use these to fix crop-specific "pre-planting" and "growing" windows by region.
- **Monthly weather is enough to date the information set.** Daily data matter only for frost and planting-date shocks, which are available only from stations (GHCN-D from the 1890s; FORTS before 1892).

### 1.3 Can we test year-to-year persistence before 1895?

| Series | Reaches before 1895? | Unit | Usable for persistence? |
|---|---|---|---|
| Station records: USHCN raw, GHCN-M, FORTS, GHCN-D | precipitation from the 1850s (4-17 stations in the 6 states 1850-70; 34-71 in 1880-90); tavg from GHCN-M, 40 stations by 1870 | station | **Yes for precipitation and mean temperature.** County panels before 1895 are interpolations, so test on station series or on the station-only `st_*` columns. |
| Tree-ring drought: LBDP climate-division PMDI, LBDA, NADA | centuries (LBDP 210-1978) | climate division / 0.5 deg | **Yes, with care**: tree-ring PMDI carries biological and soil-moisture memory, so it overstates the persistence of the weather itself. |
| 20CR v3 reanalysis | 1806- | 1 deg | Large-scale temperature only. Precipitation persistence in 20CR reflects the model, not observations. |

### 1.4 Persistence results

**Computed here, 2026-12-13.** Script: `scripts/model_data/weather_persistence.py`. Output: `output/model_data/weather_persistence.csv`.

The statistic is the pooled lag-1 autocorrelation of each unit's demeaned series. Pooled within-unit AR(1) with T of about 25 is biased down by roughly 1/T (about 0.04). Spatial correlation across counties means the effective number of independent observations is close to the number of years, so the standard error of each figure is about 0.1-0.15.

| Variable | Source | 1850/70-1894 | 1895-1920 | All years | With year FE removed (1870-1920) |
|---|---|---|---|---|---|
| Apr-Sep precipitation | USHCN raw stations, 6 states | **-0.02** (1850-94, 113 stations) | -0.04 | 0.01 (1850-1922) | — |
| Apr-Sep precipitation | gaez county panel | 0.10 (1870-94) | -0.09 | 0.04 | 0.10 |
| Apr-Sep precipitation | state-mean series (USHCN) | — | — | IA 0.07, KS -0.02, MI 0.01, MO -0.02, NE 0.09, OH -0.15 (1870-1922) | — |
| Apr-Sep mean temperature | gaez county panel | 0.11 | 0.08 | 0.14 | 0.21 |
| Apr-Sep mean temperature | USHCN raw stations | too few (85 pairs) | 0.11 | 0.12 | — |
| EDD above 29C | gaez county panel | -0.04 | -0.02 | 0.01 | 0.10 |
| JJA PMDI, tree-ring | LBDP climate divisions | **0.42** (1800-69), 0.35 (1870-94) | 0.35 (1895-1922) | 0.38 (1700-1978) | — |
| JJA PMDI | LBDA v3 in the county panel | 0.36 | 0.31 | 0.38 | 0.33 |
| JJA PDSI, instrumental | nClimDiv county | — | 0.23 | — | 0.23 |
| Oct-Mar precipitation | gaez county panel | 0.05 | 0.03 | 0.09 | 0.13 |

**Higher-lag checks, 1870-1920 county panel.**
- PMDI: lag-1 0.38, lag-2 -0.05, lag-3 -0.06. LBDP 1700-1922: 0.42, 0.08, 0.01.
- An AR(1) would imply a lag-2 autocorrelation of about 0.15-0.17, so PMDI memory dies faster than a Markov process. There is no sign of long memory.
- Mean temperature: 0.14, 0.06, 0.02. Precipitation: 0.04, 0.00, 0.01.

**By state (county panel, 1870-1920).**
- PMDI is most persistent in NE (0.51) and IA (0.46), and least in OH and MO (0.25-0.29).
- Precipitation is near zero everywhere (-0.10 OH to 0.13 MI).

**Published evidence (verified).**
- **Precipitation.** Iliopoulou, Papalexiou, Markonis & Koutsoyiannis, "Revisiting long-range dependence in annual precipitation". The preprint was read at https://www.itia.ntua.gr/en/getfile/1614/2/documents/2016HSJ_LRD_in_annual_precipitation_pp.pdf; the journal of the published version is **unverified**.
  - It covers more than 1,000 stations with records of 100+ years, worldwide and heavily North American.
  - Table 4 gives a mean lag-1 autocorrelation of **0.12** (SD 0.11; 2.5% quantile -0.10). The lag-2 and lag-3 means are 0.03 and 0.05.
  - The authors argue for weak long-range dependence rather than Markov behaviour. Our Midwest growing-season figures (about 0.0-0.1) sit at or below their global mean.
- **PDSI.** The index is persistent by construction. Its recursion is X_i = 0.897 X_{i-1} + Z_i/3 (Palmer 1965), and "the PDSI was designed to be strongly auto-correlated in order to account for the impact of land memory".
  - Source: NCAR Climate Data Guide, PDSI page (expert contributions by A. Dai, 2012, and Bui & Lenssen, 2025): https://climatedataguide.ucar.edu/Climate-Data/Palmer-Drought-Severity-Index-Pdsi
  - Alley (1984, *J. Climate Appl. Meteor.* 23:1100-1109, doi:10.1175/1520-0450(1984)023<1100:TPDSIL>2.0.CO;2) is the standard critique of PDSI. Its bibliographic record was verified; that it quantifies autocorrelation was **not**.
  - Woodhouse & Overpeck (1998, *BAMS* 79:2693-2714) document multi-year to multidecadal droughts in the central US from paleo records (bibliographic record verified).
- **Temperature.** No verified published estimate specific to the Plains or Midwest was found. Our own estimates are 0.1-0.15, or about 0.2 net of year effects, and they partly reflect low-frequency trends.

**Answer to the owner's question.**
- Growing-season **precipitation and heat (EDD)** are essentially serially independent from year to year in these states, both before and after 1895. Treating them as i.i.d., or as a Markov process with a coefficient near zero, is supported.
- **Mean temperature** has small positive persistence (about 0.1-0.2).
- **Soil-moisture and drought indices** (PDSI/PMDI) have lag-1 autocorrelation of about 0.3-0.45 that decays faster than AR(1). This persistence is real, through carry-over soil moisture, and farmers could observe it at planting.
- **The planting-time information set** should therefore include *observed* fall/winter/spring moisture: Jul-Oct for winter wheat, Oct-Apr for corn and spring wheat. That covers the predictable part.
- A Markov assumption on the *state* variable (soil moisture/PMDI), with i.i.d. growing-season precipitation and heat shocks, is consistent with the data.
- Caveat: tree-ring PMDI includes biological persistence, so the 0.4 figure for 1700-1894 is an upper bound.

---

## 2. Crop production

Details for KS NE IA OH MI MO are in `notes/gaez/inventory_crops.md` (branch `claude/gaez`, checked 2026-12-09). This section summarises them and adds ICPSR 7594, Illinois and Minnesota.

### 2.1 Decennial census, county, 1840-1920

**Haines, Fishback & Rhode, ICPSR 35206** (https://www.icpsr.umich.edu/web/ICPSR/studies/35206, V4 2018). Verified by `claude/gaez` from the public NHGIS codebook.
- Crop years: 1869 (bushels only, **no acreage in 1870**), then 1879, 1889, 1899, 1909 and 1919 with acres and bushels of wheat, corn and oats.
- **Needs an ICPSR login**, and the catalogue says member institutions. No redistribution.
- Same data via **NHGIS** (`1870_cAg`...`1920_cAg`): free IPUMS account plus API key; NHGIS forbids redistribution.
- No-login fallback: census volumes on census.gov (public domain, scanned).
- **Status: blocked on the owner's account.** Hornbeck's CC0 extract covers 1910 and 1920 for IA, KS and NE only.

### 2.2 Annual state estimates

**USDA/NASS Quick Stats, state level, from 1866.**
- Keyless bulk file `https://www.nass.usda.gov/sites/default/files/datasets/qs.crops_YYYYMMDD.txt.gz` (1.14 GB); public domain.
- The project already has the extract `nass_1866_1925.csv.gz` (claude/gaez).
- Earliest **county** estimates: NE corn 1910; OH corn and wheat 1918; MO 1919; IA 1926; KS wheat 1926.

### 2.3 Annual county statistics from state agencies

| State | Source | Years with annual county acres/production | Digitised | Already transcribed? |
|---|---|---|---|---|
| **Kansas** | State Board of Agriculture annual reports (1872-76) and biennial reports (1877/78-), each biennial covering both years: acres sown, bushels and value by crop; livestock | **1872/74-1920+** (one county history says no county product record exists for 1873) | HathiTrust record 009149269, 77 of 85 volumes full view (Cloudflare blocks scripts); IA has 1879Q, 1883-84, 1893-94, 1917-18 | **YES: ICPSR 7594, "Adjustments to Resource Depletion: The Case of American Agriculture -- Kansas, 1874-1936"** (Parker, DeCanio, Trojanowski; KANATICS v2, Yale). 105 counties, 1874-1936. "An exact representation of the data found in various quarterly, annual, and biennial reports of the Kansas State Board of Agriculture." Covers acreage sown, bushels and value of field crops, and number and value of livestock. Part 2 adds derived prices per bushel. Verified via DataCite metadata (api.datacite.org/dois/10.3886/ICPSR07594.v1); access is ICPSR (the catalogue snippet says member institutions; **login needed, unverified whether public**). The project's own OCR pilot covers 7 years (claude/gaez) and can validate it. |
| **Ohio** | Secretary of State, *Annual Report* (agricultural statistics from township assessors): wheat, corn and oats acres, bushels and yield | 1853-56, **1868-1922** nearly every year | HathiTrust record 011159784 (111 of 112 full view); IA about 36 volumes | none found |
| **Iowa** | *Iowa Year Book of Agriculture*: county acreage, yield and production (assessor returns and final estimates) | **1900-1922** annual | HathiTrust 000532944 (170 of 181 full view); IA 1902-1922 (1915 missing) | none found |
| Iowa | State census 1885, 1895, 1905, 1915 (crop of the previous year by county) | census years | IA (`censusofiowafory01iowa`, `cu31924011106931`, `cu31924013753599`); 1885 PDF at publications.iowa.gov/38117 | none found |
| Iowa | Weather and Crop Service annual reports (1890s) | possibly county crop estimates | IA (titles only) | **unverified** |
| **Michigan** | Secretary of State, *Annual report ... relating to farms and farm products* (township supervisors' returns) | **1878/79-1903/04** verified; later volumes unchecked | HathiTrust 003111198 (88 items, full view); *Michigan Crop Report* 1882-1921 (000554201) | none found |
| **Nebraska** | State Board of Agriculture: the 1904 report calls crop statistics "guesswork", with no systematic county tables. Bureau of Labor & Industrial Statistics biennials: county acreage and yield 1903-04 | patchy; NASS county corn from 1910 | HathiTrust 100111617; IA `biennialreportb11statgoog` (1903-04), `...b14statgoog` (1913-14) | none |
| Missouri | Board of Agriculture / *Year Book of Agriculture*: county acreage, yield and product | at least 1908 and 1912 verified; 1900s | HathiTrust 000532610, 011678849; IA 1903-13 | none |
| **Illinois** | State Board of Agriculture crop circulars / *Illinois crop and live stock statistics* | circulars for **1878-1919** (1878, 1879, 1880, 1882-85, 1887-1901, 1903-14, 1917-19 listed) | HathiTrust record 012358344, 42 items, 38 full view (catalogue API, 2026-12-13) | whether every circular has **county** tables: **unverified** (crop circulars of this board are commonly by county) |
| **Minnesota** | Commissioner of Statistics annual report, "Agricultural statistics by counties": e.g. oat, corn and rye crops of 1891 with 1892 acreage, by county | report for 1892 verified (IA `annualreportcom01statgoog`); the series runs from about 1869 into the 1890s (**unverified range**) | IA 1 volume; HathiTrust **unverified** | none found |
| Great Plains (12 states) | ICPSR 4254 (Gutmann) decennial; ICPSR 31681 = DayCent model output, not observed data | census years | ICPSR login | — |

---

## 3. Shipments to terminal markets and the home vs away margin

| Source | Granularity | Years / states | Access | Verified |
|---|---|---|---|---|
| **State labour-bureau county "surplus products shipped" tables** (railroad station agents' reports of bushels and head shipped out of each county, by commodity) | **county x year x commodity**: corn, wheat, oats, rye, barley, hay, cattle, hogs, sheep, flour, mill feed, potatoes, butter, eggs, poultry, lumber, etc. | **Missouri**: 26th annual report of the Bureau of Labor Statistics, shipments of 1903 by county (IA `annualreportbur00inspgoog`), also issued as a bulletin and map. The 1890 report has none, so the series starts between 1891 and 1903. **Nebraska**: "Surplus commodities 1903" by county (IA `biennialreportb11statgoog`) and "Surplus grain shipments 1913" by county (IA `biennialreportb14statgoog`). The 1913-14 report states the bureau's statutory duty to "publish bulletins giving statistical information upon all surplus shipments". | public domain; IA OCR | yes (OCR text read 2026-12-13). Other years and other states (Kansas, Iowa) are **unverified**. |
| **CBOT *Annual Report of the Trade and Commerce of Chicago*** | Chicago receipts **by railroad and month** (flour and each grain; e.g. "Received by the Chicago, Burlington & Quincy Railroad" tables in the 1890 report); daily receipts and shipments at other markets (Duluth, Milwaukee, Minneapolis, Toledo in 1890); inspection by grade | 1858-1945 | IA microfilm series `5222970_NN` (33rd = 1890 verified); public domain | yes. **Origin is the railroad, not the station.** Origin regions can be inferred from road territories. |
| Other exchanges' annual statements | receipts and shipments by route; daily or weekly prices | St Louis (IA `annualstatement00louigoog` 1891, `...03louigoog` 1884, `...05louigoog` 1911, `...06louigoog` 1914, `annualstatemento00merc` 1892); Kansas City (IA `annualreportoftr1187unse`, 1877); Omaha (IA `eleventhannualre00omahrich`, FY 1888); Milwaukee and Minneapolis per `notes/market_sources.md` | public domain | titles verified on IA; table contents **unverified** |
| **State railroad commissioners' reports** (Iowa, Kansas) | **by railroad company**: tonnage of commodity classes, earnings; complaints about station facilities and elevator sites. No station-level grain tonnage found | Iowa: annual reports 1878-1930 (publications.iowa.gov PDFs, 48-90 MB each; IA `annualreportboa63commgoog` etc.). Kansas: 1898 (IA `annualreportboa64commgoog`, state grain tonnage 6.57 M tons) | public domain | yes (text grep 2026-12-13): **no station tables** in Iowa 1897 or Kansas 1898 |
| **Minnesota Railroad & Warehouse Commission** | licensed **country elevators at stations** (licensing law 1893 ch. 28; 1895 ch. 148 defines "public country elevators"); grain inspection at Minneapolis and Duluth | 1871-1967 commission; MNHS holds reports 1887-1956 | HathiTrust or IA copies **not located** | the law was verified via revisor.mn.gov search results; whether the reports print station lists is **unverified** |
| **ICC *Statistics of Railways in the United States*** | tonnage by commodity (grain, flour, hay, ...) **originating on road and from connecting carriers**, by carrier and by territorial group | 1888- (commodity detail at least by 1908) | IA (`interstatecommer0000unse_a6p6`, 21st report, FY 1908); public domain | yes (table read). Carrier and region level only. |
| **Nimmo, *Report on the Internal Commerce of the United States*** (Treasury Bureau of Statistics) | narrative plus terminal-market receipts and shipments, rail and lake routes | annual from FY 1876 (1st report verified) through the 1880s (1879, 1884/85 catalogued) | IA `firstannualrepo00jrgoog` (1877), `reportoninterna00jrgoog` (1885) | titles verified; table contents and the end year (1891) **unverified** |
| FTC *Report on the Grain Trade* vol. 1 (1920) | country elevator margins, 340 elevators, 1912-17 | ND SD MT MN | IA `reportoffederalt13unit` | see `notes/literature.md` |
| Railroad company annual reports with station freight | station-level forwarded tonnage | — | — | **not verified for any road**. Archival records (e.g. Burlington at Newberry) are a lead only. |

**Realistic granularity.**
- County x year exports: only from the **Missouri and Nebraska surplus tables**, so far verified for 1903 and 1913. Missouri is not a focus state but borders KS, NE and IA.
- Kansas county shipments would have to come from KSBA reports if they exist (**unverified**).
- Iowa, Ohio and Michigan have no county shipment series found.
- Origin-to-terminal flows are available only at **railroad x terminal x month** (CBOT) or **carrier x region x year** (ICC).
- Home consumption can be built as production (§2) minus surplus shipments, adjusted for feed use and livestock (the hog and cattle shipments in the same tables convert corn exports into livestock exports).

---

## 4. Terminal prices

**What the project has.** `data/ref/chicago_benchmarks.csv` holds monthly Chicago wholesale prices from NBER Macrohistory ch. 4 via FRED.
- Wheat (07/1841-07/1944 in NBER; 1865-1925 in our file), corn (01/1860-), oats (01/1890-), hogs and cattle (01/1858-), potatoes (1890-).
- NBER ch. 4 has **no** Kansas City, Omaha, St Louis or Minneapolis grain series. The only farm-product series there are Chicago, BLS national indices, and NY butter and eggs (NBER chapter 4 page fetched 2026-12-13: https://www.nber.org/research/data/nber-macrohistory-iv-prices).
- The Chicago 1878-1922 grade data are on `claude/terminal-grades`.

**Sources for other terminals.** All need transcription.

| Market | Source | Frequency | Verified |
|---|---|---|---|
| Chicago (daily) | CBOT annual reports (IA 5222970 series): daily and monthly cash and futures ranges | daily | yes |
| St Louis | Merchants' Exchange annual statements (IA, several volumes 1884-1914) | daily/weekly ranges by grade | titles verified |
| Kansas City | Board of Trade annual reports (IA 1877 only); HathiTrust **unverified** | | partly |
| Omaha | Board of Trade report FY 1888 (IA); Omaha Grain Exchange from about 1904 (**unverified**) | | partly |
| Minneapolis / Duluth | Chamber of Commerce annual reports; Minnesota RR & Warehouse Commission (inspection) | | **unverified** location |
| Several markets | USDA *Yearbook* statistical tables, e.g. 1909 "Wholesale prices of wheat per bushel, 1896-1909": monthly low/high by market (OCR shows Baltimore, Chicago, Detroit and St Louis headings; the full market list is **unverified**) | monthly | yes (IA `yoa1909`) |
| Any | City daily newspapers' commercial pages (the project's own pipeline) | daily | — |

---

## 5. Buyer entry: elevators and grain dealers by town

| Source | Unit | Years | Access | Verified |
|---|---|---|---|---|
| **Dun Reference Books** (LoC) | every rated firm by town, with line of business (grain, elevator, grain & coal, etc.) and capital/credit rating | 1859-1924, quarterly from 1875. Gaps: 1861-63, 1891-98; 1889 and 1890 partial | public domain, IIIF; being transcribed by the queue (`claude/dun`) | yes (`notes/dun_plan.md`) |
| **Official Directory of Regular Grain Dealers of the State of Iowa** (Iowa Grain Dealers' Association, "compiled and published annually") | dealers by **station along each railroad** (CNW, CMStP, CRI&P, IC, CGW, Iowa Central, M&StL, GN, and others; the CB&Q is excluded in 1903) | June 1903 verified (IA `officialdirector1903unse`, 120 images, UIUC scan); other years **unverified** | public domain (1903) | yes. The "regular dealer" designation is itself evidence on **conduct**: the association policed who counted as a legitimate buyer at each station. |
| **Grain Dealers' Journal** (Chicago, semi-monthly) | "news by state" items: new elevators built, elevators bought or sold, burned, closed, by town | about 500 issues 1898-1920s on IA (`grain-feed-journals_YYYY-MM-DD_*`: 35 in the 1890s, 212 in the 1900s, 231 in the 1910s); later Grain & Feed Journals | IA collection `pub_grain-feed-journals` (UIC scans); no licence stated, pre-1929 US public domain | yes (1902-07-10 issue: sections IOWA, KANSAS, MICHIGAN, NEBRASKA, OHIO with entry and sale items) |
| Minnesota licensed country elevators | station x elevator x capacity | from 1893 law | **report copies not located** | partly |
| Railroad company elevator lists, state gazetteers (Polk etc.), *Price Current-Grain Reporter* elevator directories | town lists | — | — | **unverified** |
| Newspapers (the project's own pages) | local buyer ads and "our grain buyers" notes | — | — | — |

---

## 6. Assessment

### Which version of the model is feasible now (focus states)

The model needs, for each town and county, local prices (the project's newspaper panel), terminal prices, a supply shifter, quantities and the number of buyers. Today:
- **Supply shifter: ready for 1870-1920.** It is the county-year weather panel on `claude/gaez`. Precipitation and EDD are essentially i.i.d. year to year (§1.4), which supports treating realised weather as an unanticipated shock conditional on observed pre-planting moisture.
- **Terminal price: ready for Chicago only** (monthly 1865-1925, plus grades 1878-1922). That is adequate for IA, OH, MI and eastern NE and KS. For western KS and NE, the relevant terminal (Kansas City or Omaha) is missing.
- **Quantities: thin.** Decennial census production is blocked on a free IPUMS/ICPSR login. Annual county production exists only for Kansas, and only if ICPSR 7594 can be downloaded. The project's own Kansas OCR has 7 years.
- **Buyer counts: in progress.** Dun is being transcribed.

So the **feasible model now is a reduced-form pass-through and conduct test in the price domain**:
- Regress the local-Chicago spread on predicted local supply (from weather) and on market access or freight.
- Under competitive spatial arbitrage, a local supply shock should move the local price only when the town switches between exporting and not exporting. With buyer market power, the spread widens with local supply even while the town keeps exporting.
- Run it as a weather-IV regression of spreads on county yield shocks, for 1870-1920, over all newspaper towns in the six states.
- It needs no quantities beyond the weather-predicted yield.

**Feasible with one login (owner's decision).**
- An NHGIS/ICPSR account unlocks decennial county production for 1869-1919 and ICPSR 7594 (Kansas 1874-1936, annual).
- Kansas then supports the **full structural version**: annual county supply, local price, Chicago and Kansas City benchmarks and Dun buyer counts for 1874-1920. It adds crop choice (winter wheat versus corn acreage responding to fall moisture) and a test of buyer entry after good harvests.

### What needs new transcription (candidate volunteer queue tasks)

Each is a table-transcription task of the kind the queue already runs:
1. **Ohio Secretary of State county crop tables, 1868-1922.** About 2-4 pages per year on HathiTrust, with about 36 volumes on IA. This gives the only long annual county panel in the eastern focus states.
2. **Iowa Year Book county crop tables, 1900-1922.** About 2-4 pages per year on IA.
3. **Michigan farm statistics, 1879-1904.**
4. **Missouri and Nebraska county surplus-shipment tables**, and a search for the same series in Kansas and Iowa. Each year is a few pages, about 100 counties x 15 commodities.
5. **Terminal prices for Kansas City, Omaha, St Louis and Minneapolis**: weekly cash ranges from exchange annual reports.
6. **Iowa "regular grain dealer" directories** (any year beyond 1903) and **Grain Dealers' Journal entry/exit items**, coded to town and date.
7. Kansas Board county tables for years ICPSR 7594 lacks (1872-73), or the whole run if ICPSR 7594 cannot be obtained.

### Top 3 acquisitions by value

1. **ICPSR 7594 (Kansas 1874-1936 annual county crops and livestock) plus NHGIS decennial county agriculture.**
   - Cost: one free account (owner) and no transcription.
   - Value: annual quantities for the state with the most weather variation, the most newspaper towns and the best weather-yield fit. It turns the reduced-form test into a structural supply and demand model with crop choice.
   - Check the redistribution terms before committing any of it to the public repository.
2. **County surplus-shipment tables (Missouri and Nebraska, verified for 1903 and 1913; find other years and states).**
   - These are the only direct county measure of the home vs away margin. The model's central object, whether a town is an exporter in a given year, cannot otherwise be observed.
   - Moderate transcription, easy for volunteers: printed county x commodity grids.
3. **Elevator entry by station: the Iowa regular-dealer directories and Grain Dealers' Journal news, layered on Dun.**
   - Dun gives counts every quarter (with a 1891-98 gap). The directory gives station-level buyers *and* identifies the dealers' association's "regulars", which is direct evidence on coordinated conduct.
   - The Journal dates entry within the year, which an entry-after-good-harvest test needs.

**Runner-up: Kansas City weekly cash prices.**
- Without them, the spread for western Kansas and Nebraska towns is measured against the wrong terminal.
- The USDA Yearbook monthly tables cover 1896 on as a fallback; the exact market list is unverified.
