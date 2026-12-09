# GAEZ-style land-quality and weather dataset, 1870-1920 (branch `claude/gaez`)

Goal: agro-climatic crop potential and realised yields by place and year, 1870-1920, for KS NE IA OH MI (+MO),
so price regressions can control for / instrument with land quality and weather shocks. Towns are endogenous to
land quality (railroad-era settlement), so we want direct measures of productivity and weather, not population.

Plan: Phase 1 source inventory -> Phase 2 pilot (county yields, county-year weather, county soils, potential-yield
model) -> Phase 3 link papers -> town -> county onto `output/analysis_panel/rows.parquet` (branch `claude/analysis-panel`).

Rules followed: no Census of Manufactures data touched; public sources only (items needing logins are listed as
blocked); outputs on this branch, >100 MB only to HF if redistributable; datasets recorded in `data/MANIFEST.md`.

## Phase 1: inventory (2026-12-09; details, URLs and checks in `notes/gaez/inventory_*.md`)

| Source | Coverage | Resolution | Access | Licence | Size | Status |
|---|---|---|---|---|---|---|
| Census of Agriculture county crops (NHGIS ag tables; Haines-Fishback-Rhode ICPSR 35206) | 1870 bushels only; 1880-1920 acres + bushels, wheat/corn/oats | county, decennial | **login needed** (IPUMS account + API key; ICPSR login). NHGIS forbids redistribution | restricted | ~1 GB | **BLOCKED: needs owner's account** |
| Hornbeck (2012) Dust Bowl data, Dataverse CLRPAV | 1910, 1920 (1909/1919 harvests) corn/wheat/oats acres + bushels, farm values; IA KS NE | county (1910 bounds) | public | CC0 | 79 MB | **done**: `data/gaez/crops/hornbeck_census_1910_1920.csv` |
| USDA NASS Quick Stats bulk file | state yields 1866-; county yields from 1910 (NE corn), 1918 (OH), 1919 (MO) | state / county | keyless bulk file (API needs key) | public domain | 1.1 GB | extracting |
| Kansas State Board of Agriculture biennial reports | annual county acres, production, value, 1872-1920 | county-year | HathiTrust full view (rec. 009149269, 77/85 vols) | public domain | scans + OCR | best annual source; needs table OCR |
| Ohio Secretary of State annual reports | annual county (township) wheat/corn/oats acres, bushels, yield, 1868-1922 | county-year | HathiTrust 011159784 (111 vols), IA ~36 | public domain | scans + OCR | second-best annual source |
| Iowa Year Book of Agriculture; Iowa state censuses 1885/1895/1905/1915 | county acres, yield, production, 1900-1922 annual + census years | county-year | HathiTrust 000532944, IA 1902-22 | public domain | scans + OCR | good |
| Michigan Sec. of State farm statistics; Michigan Crop Report | county/township acres, yields 1878/9-1904+; crop report 1882-1921 | county-year | HathiTrust 003111198 | public domain | scans + OCR | good to 1904 |
| Missouri Board of Agriculture | county tables (1908, 1912 confirmed) | county-year | HathiTrust | public domain | scans + OCR | partial |
| Nebraska Board of Agriculture / Bureau of Labor | patchy, board itself called its stats "guesswork" | county-year | HathiTrust | public domain | | weakest |
| NOAA nClimDiv county | 1895-, monthly tmax/tmin/tavg/pcp/PDSI/PHDI/PMDI/Z | modern county | public, no login | public domain | 39 MB/var US | **done** (1895-1920) |
| PRISM monthly | 1895-, monthly tmax/tmin/ppt (daily only 1981-) | 4 km / 800 m | public, no login | free with citation | ~2 GB (4 km, 1895-1920) | not yet downloaded |
| GHCN-Daily | running stations, 6 states: 2 (1870), 7 (1880), 26 (1890) with tmax/tmin; ~600-680 from 1900; precip jumps 1891-93 | station, daily | public | public domain | per-station csv | pre-1890 too thin alone |
| GHCN-Monthly v4 | stations started by year: tavg 40/72/149/538 (1870/80/90/1900); precip 31/64/133/810 | station, monthly | public | public domain | small | usable for 1870-94 anomalies |
| MRCC FORTS (Signal Service, Smithsonian, Army forts) | 1820-1892, 25-46 usable stations/yr in 1870-91, daily precip + fixed-hour temps | station, daily | public zip | public | 31 MB | fills 1870-1892 |
| 20th Century Reanalysis v3 | 1806-2015 | 1 deg, daily | public | open | 340-440 MB/var monthly | sanity check only |
| Living Blended Drought Atlas v3 (2026) | summer PDSI, tree rings to 1899, instruments 1900- | 0.5 deg, annual | public | public | 89 MB | use for 1870-1920 drought |
| NASPA (Stahle et al. 2020) | May-Jul and Dec-Apr precipitation reconstructions | 0.5 deg, seasonal | public | public | ~198 MB/file | independent check |
| NADA v2a | JJA PDSI | **2.5 deg** (not 0.5) | public | public | small | superseded by LBDA |
| CRU TS 4.10 | 1901- | 0.5 deg, monthly | public, no login | ODbL/DbCL | | 1901- check |
| Berkeley Earth | daily tmax/tmin 1880- | 1 deg | public | CC BY-NC | | check |
| Livneh / Daymet / nClimGrid-Daily / Schlenker-Roberts | start 1915 / 1980 / 1951 / 1950 | | | | | out of period |
| NRCS gSSURGO state GDBs (Valu1 NCCPI, AWS, LCC) | all counties | 10 m | public NRCS Box, no login | public domain | 4.4 GB (6 states) | not needed yet (SDA route used) |
| NRCS Soil Data Access (SDA) | NCCPI 3.0 + corn/soy/small-grain submodels via cointerp; LCC, slope, AWS | map unit / survey area | REST, no login | public domain | query | **done**: county NCCPI |
| FAO GAEZ v4 | suitability, attainable and agro-climatic potential yield, maize/wheat/**oat**, rainfed low/high input, 1961-90/1971-2000/1981-2010 | 5 arc-min | public bucket, no login | CC BY-NC-SA 3.0 IGO | MBs per layer | to do (validation) |
| HWSD v2.0 | soils (STATSGO-level in US) | 30 arc-sec | public | CC BY-NC-SA | 120 MB | adds little |
| GMTED2010 / 3DEP | elevation, slope | 7.5"-30" / 1" | public | public domain | 17-277 MB/tile | to do (or SSURGO slope) |
| Newberry AHCB | dated county boundary versions | polygon | public, no login | free reuse, cite | 65 MB (6 states) | **done** 1870-1922 |
| NHGIS county shapefiles | census-year boundaries | polygon | **IPUMS account** | no redistribution | | not needed (AHCB) |
| Eckert-Gvirtz-Liang-Peters crosswalk | historical -> 2010 counties | | public GitHub CSV | no licence file | 53 MB | alternative to own crosswalk |


### Pre-railroad land quality and value (asked by the owner; details `notes/gaez/inventory_landvalue.md`)
Ranked by coverage x extraction cost:
1. Census county farm value per acre, 1850-1920: USDA Stat. Bull. 751 (Barnard & Jones 1987), land+buildings $/acre by
   county every census 1850-1982, public-domain PDF (noisy OCR) https://ageconsearch.umn.edu/record/154628/files/sb751.pdf .
   1870 census Vol. III Table V: farm value by township (townships >= $100k; IA KS MI OH, not NE), image PDFs.
   Only after settlement (KS 1870: 55 counties, western ones empty). ICPSR/NHGIS versions need logins.
2. State assessment tables (annual county acres and assessed land value): NE Auditor 1879-80; OH Auditor Grand
   Duplicate (annual; 1871/72, 1892, 1907-08 seen); IA Auditor 1849-50; KS Board of Agriculture 1876/1878 county land
   price ranges; MI Board of Equalization 1871 (listed, not found online). Printed tables, OCR needed.
3. GLO-survey vegetation maps (IA statewide CC BY, MI circa-1800 MNFI, OH Gordon 1966, PalEON): vegetation only;
   nothing statewide for KS/NE; no dataset codes the surveyors' soil grades.
4. Railroad land appraisals/sales: Burlington & Missouri River RR Iowa examiners' reports (Newberry, 40-acre parcels,
   1859-73) and price lists 1869-78; Nebraska sales ledgers 1870-1903 (History Nebraska RG3508 microfilm); Andreas (1882)
   county average prices of unsold UP/Burlington land. Archive-only, grant strips only.
5. Kansas Indian-land appraisals (Commissioner of Indian Affairs reports; Kaw schedule 1877-78 at NARA): eastern/SE KS only.
6. GLO field-note soil grades: handwritten, scattered across state archives (IA Sec. of State, OH History Connection,
   Archives of Michigan, KS Historical Society microfilm, NE State Surveyor); only feasible for a sample of townships.
GLO cash-entry prices are statutory ($1.25; $2.50 inside railroad grants; Graduation Act 1854 down to 12.5 cents), not market values.
Also on main: `data/national/town_rail_arrival.csv.gz` (rail arrival year by GNIS town) to date "pre-rail".

Notes: NHGIS/ICPSR need the owner's login; nothing was worked around. Decennial county crops for 1870-1900 (and 1910-20
for OH MI MO) are therefore missing until the owner gets an IPUMS key (free) or we OCR the census volumes.

## Link inputs (Phase 3)
- `data/dun_near/paper_towns.csv` (branch `claude/dun-near-papers`): 1,308 towns, columns town_key, name, state,
  county, lat, lon, gnis_id, lccns (space-separated), ... -> lccn -> town coordinates.
- `output/analysis_panel/rows.parquet` (branch `claude/analysis-panel`): 366,717 price rows, 86 cols; keys `lccn`,
  `date`/`year`, `paper_state`, `paper_city`. Merge key will be (lccn, year) -> county (as of that year) -> measures.

## Phase 2: built so far (2026-12-09)
- **Counties.** AHCB versions alive on 1 June of each year 1870-1925 (`data/gaez/counties/`). Modern-to-historical area
  crosswalk (`xwalk_modern_hist.csv`), used to move modern-county measures (SSURGO survey areas, nClimDiv) onto
  historical counties. Assumes within-modern-county uniformity; this is weakest for large pre-1890 KS/NE frontier counties.
- **Soil.** NCCPI 3.0 from SDA (`county_soil.csv`). State means: IA 0.77, OH 0.57, KS 0.55, MO 0.53, NE 0.47, MI 0.43.
- **GAEZ v4.** Rain-fed suitability and attainable yield for maize, wheat and oats, low and high input, 1961-90
  (`county_gaez_v4.csv`). Correlates 0.7 with NCCPI.
- **Yields.** `county_year_yields.csv`: census 1909/1919 for IA KS NE (Hornbeck, CC0) and NASS county estimates
  (NE corn 1910-25, OH 1918-24, MO 1919-25). Michigan has none, so its predictions use the mean state effect
  (`in_est_states` = False).
- **Model v0** (`scripts/gaez/yield_model.py`, output in `output/gaez/yield_model_*.txt`).
  - Specification: log yield on NCCPI crop submodel, overall NCCPI, GAEZ suitability, quadratic nClimDiv growing-season
    weather (gdd_approx, mean tmax, precipitation), JJA PDSI, and state and year FE, weighted by acres, SEs clustered by county.
  - Fit:

    | Crop | N | R2 | Leave-one-year-out R2 |
    |---|---|---|---|
    | Corn | 3,482 | 0.64 | 0.43 |
    | Wheat | 1,995 | 0.45 | 0.15 |
    | Oats | 1,995 | 0.73 | 0.43 |

  - Corr(log actual, log predicted): corn 0.73, wheat 0.59, oats 0.74.
  - Corr(county mean yield, suitability): corn 0.92, wheat 0.67, oats 0.84.
  - Wheat is weak because April-September weather misses the winter-wheat season (fall to June). To do: a crop-specific season.
  - Predictions: `potential_yield_county_year.csv.gz` gives potential yield for every county-year with weather; year FE are
    set to their mean, so there is no aggregate shock. `suitability_county.csv` gives the expected yield at the county's own
    weather distribution, which is time-invariant.
  - v0 covers 1895-1925 only. The model switches to `county_year_weather_1870_1920.csv.gz` (PRISM + stations + LBDA)
    automatically once that file exists.

## Phase 3: link to the price panel
- `data/gaez/link/lccn_county_year.csv.gz` maps lccn to town (paper_towns) to the AHCB county version alive each year.
  It covers all 192 towns and 341 lccns of the six states.
- Every lccn-year of `rows.parquet` (claude/analysis-panel) in the six states links for 1870-1922.
- `data/gaez/link/lccn_year_measures.csv.gz` is merge-ready on (lccn, year). It carries soil, GAEZ, suitability,
  weather, potential yields and town rail arrival year (95% of rows).
  - Multi-town lccns have one row per town.
  - Pre-railroad land quality: combine `rail_year_*` with the time-invariant soil, GAEZ and suitability measures. These are
    exogenous to settlement by construction: modern soils and 1961-90 climate.

## Phase 2: Kansas annual crops (pilot, 2026-12-09)

**Goal.** Annual county acres and bushels of winter wheat, spring wheat, corn and oats from the Kansas State Board of
Agriculture reports (1872-1920). Output `data/gaez/crops/ks_board_county_year.csv` (year, county as printed,
`county_std` = AHCB name, crop, acres, bushels, value, `acres_sown` (WW 1917-18), IA id, `seq` = IA leaf, printed
`page`, `flag`), validation `ks_board_validation.csv`, script `scripts/gaez/ks_board_crops.py`.

**Access.** HathiTrust (record 009149269, 77 full-view volumes, the complete run) refuses scripted access: `pt`,
`imgsrv/image`, `imgsrv/text` and `htd` all return 403 (Cloudflare); not pursued further. Internet Archive has only
these Board volumes with county crop tables (searched by creator, title, identifier patterns):

| IA id | Report | Crop years | Table pages (IA leaf `seq`; printed page) | Layout |
|---|---|---|---|---|
| `quarterlyreporto00unse` | Quarterly report, quarter ending Dec 1879 | 1879 | 11-13 (p. 11-13): WW+rye, SW+corn, barley+oats | A: crop tables, counties in rows |
| `cu31924089430007` | Centennial ed., 4th annual report | 1875 | one table per county chapter, seq 54-297 | C: county tables (crop rows; acres, yield, product, price, value) — **not used** (see below) |
| `kansasagricultur9418kans` | 4th biennial 1883-84 | 1883, 1884 | one table per county chapter, seq 22-455; state summary seq 515 (p. 505) | B: county tables (crop rows) |
| `kansasagricultur1491kans` | 9th biennial 1893-94 | 1893, 1894 | WW 252-253, SW 254-255, corn 255-256, oats 257-258 (p. 240-246) | A |
| `kansasagricultur2621kans` | 21st biennial 1917-18 | 1917, 1918 | WW 1917 620-621, WW 1918 622-623 (sown and harvested), SW 624-625, corn 626-627, oats 628-629 (p. 598-607) | A |
| `worldsfairreport00unse` | World's Fair report 1893 | state series only | — | — |

So 7 crop years were extractable: 1879, 1883, 1884, 1893, 1894, 1917, 1918. No IA volume covers 1889, 1899 or 1909,
so the planned comparison with the 1909 census (`hornbeck_census_1910_1920.csv`) could not be made.

**Method.** IA `_djvu.xml` gives every OCR word with its box. Words are grouped into lines by y; numbers the OCR split
(`355, 140`, `2 054`, `43; 441`, `7/294`, `44^151`) are re-joined; column right edges are the medians over the
page's complete rows, and each number goes to the nearest column (cents columns skipped). Layout A: the row label is
fuzzy-matched to the Kansas county names of the AHCB county-year table; where the OCR lost the name (common on
sparse spring-wheat pages) the county is inferred from the row's y between the nearest named rows in the
alphabetical county list (flag `county_inferred_from_row_position`, 77 rows). Layout B: the county comes from the
chapter title / map caption (running heads only if they match strictly); crop rows are recognised by fuzzy labels
(`Cora`, `Com`, `Cats`) below the table header. Flags: `acres_missing`, `bushels_missing` (often a real blank:
crop failures in western Kansas 1893-94), `yield_out_of_range` (>80 bu/acre), `value_check_failed` (value/bushels
far from the table's median price, i.e. an OCR digit error somewhere in the row). 2,379 county-crop-year rows,
2,040 without any flag.

**Validation 1: county sums vs the state totals printed in the same table** (relative difference, acres / bushels):

| Year | Winter wheat | Spring wheat | Corn | Oats |
|---|---|---|---|---|
| 1879 | 0.0% / -0.3% | 0.0% / 0.0% | -0.3% / +0.1% | 0.0% / 0.0% |
| 1883 | -1.2% / -0.9% | -0.4% / +4.5% | -2.5% / +0.7% | -2.2% / -0.9% |
| 1884 | -0.6% / -1.8% | -0.1% / -0.1% | -0.3% / -2.9% | -1.0% / -0.4% |
| 1893 | -1.3% / 0.0% | -1.7% / -0.6% | 0.0% / 0.0% | -0.1% / 0.0% |
| 1894 | -0.9% / -0.3% | -0.4% / 0.0% | 0.0% / 0.0% | -1.0% / 0.0% |
| 1917 | 0.0% / 0.0% | -2.2% / -7.4% | -0.9% / 0.0% | -0.3% / 0.0% |
| 1918 | -3.4% / 0.0% | -2.6% / -1.8% | 0.0% / 0.0% | -0.6% / -0.1% |

(1883-84 totals are from the State Summary, p. 505, which may include counties without a chapter.) Remaining gaps
are single rows the OCR garbled or dropped (e.g. 1918 Reno WW acres read `2.9,326`; 1917 oats Hamilton, Lane,
Stanton not found; 1917-18 spring-wheat acres often missing because the IA OCR dropped lone small numbers).

**Validation 2: Board state totals / NASS state estimates** (`board_vs_nass_*` in the validation file; NASS has all
wheat, so WW+SW): 1917-18 agree within 1-10% (corn acres 1.00 and 1.01; wheat acres 0.95 and 0.94). Earlier years
differ much more (1879 corn acres 0.88, oats 1.32; 1893-94 wheat acres 1.46 and 1.25, 1894 corn acres 1.79), which
reflects the later NASS revisions of 19th-century state estimates rather than extraction error (the Board's own
totals are matched above). For 1879, NASS equals the 1880 census (1,861k wheat acres, 105.6M bu corn): the Board has
+4% wheat acres, -12% corn acres and +3% corn bushels. Malin (1942) warns that the Board's early figures were
assessor returns with estimated yields.

**1875 not used.** The Cornell scan of the centennial report has disturbed page order (county chapters interleaved)
and old OCR that loses the table headers; county attribution was unreliable (32 of ~70 counties), so the config is
disabled in the script.

**Re-OCR test.** Tesseract 5 (`apt-get install tesseract-ocr`) on IA page images
(`https://archive.org/download/<id>/page/n<seq-1>.jpg`) recovers some numbers the IA OCR dropped, but the dot
leaders produce noise; worth it only as a fallback for pages that fail the total check (needs leader removal).

**Cost of the full run (1872-1920).** The extractor is cheap (seconds of CPU per volume); the blocker is access.
The Board printed county tables for every year: annual reports 1872-76 and 22 biennial reports 1877/78-1919/20,
each covering two years, so 49 crop years from ~27 volumes, all on HathiTrust (full view). Needed: (1) page images
or OCR for those volumes — e.g. the owner downloading the public-domain PDFs in a browser (or a HathiTrust research
dataset request), then tesseract with word boxes (hOCR/TSV) on the ~8-15 table pages per volume (~1 min CPU per
page); (2) per volume, the table pages and layout (A or B) — a page finder like the one used here (pages whose top
lines name a crop and many counties) does most of it; about 15-30 min of checking per volume; (3) the same
validation against printed totals. Estimate: ~1-2 days of agent time for all 27 volumes once images are available;
layout-B volumes (county chapters, roughly 1877-1890) take longer than layout-A ones.

## Phase 2: weather

Output: `data/gaez/panel/county_year_weather_1870_1920.csv.gz` (29,140 county-years; AHCB version alive on 1 June).
Monthly companions: `data/gaez/weather/prism_county_month_1895_1920.csv.gz`, `station_county_month_1870_1920.csv.gz`.
Scripts: `scripts/gaez/prism_fetch.py`, `ghcnd_monthly.py`, `station_prep.py`, `gaez_dd.py`, `weather_panel.py`.

**Variables** (same definitions as the nClimDiv panel; gs = Apr-Sep): `gs_pcpn` (in, total), `gs_tmax/gs_tmin/gs_tmpc`
(F, mean of monthly values, tmpc = (tmax+tmin)/2), `gdd_approx` (sum days x max(0, tmpc - 50F)), plus `gdd10_29` and
`edd29` (C degree days, Apr-Sep), `jja_pcpn`, `ann_pcpn` (in). Main columns are PRISM for 1895-1920 (`source=prism`)
and the station method for 1870-1894 (`source=station`). `st_*` = station method for **all** years (use these for a
series built the same way throughout); `st_n_t`/`st_n_p` = mean (Apr-Sep) number of sites used (capped at 12),
`st_dist_t_km`/`st_dist_p_km` = mean distance to the nearest site, `st_n_dtr` = max/min sites for the diurnal range.
`lbda_pdsi` = LBDA v3 JJA **PMDI** (tree rings to 1899, NClimGrid instrumental from 1900). `nc_*` = nClimDiv panel
(1895-1920). `prism_cover` = share of the county on valid PRISM land cells (min 0.64, Great Lakes shore).

**PRISM (1895-1920).** AN 4 km monthly tmax/tmin/ppt, national zips clipped to lon -109..-75.5, lat 32.5..50 and
deleted. County means = cell values weighted by exact cell x polygon intersection area (cos-lat), nodata cells dropped.
Degree days are computed per cell, then averaged (county-mean tmin/tmax gives the same GDD and 0.3% less EDD).

**Degree days from monthly tmin/tmax.** Daily cycle = sine between tmin and tmax (single-sine, Schlenker-Roberts
style: GDD 10-29C, EDD >29C). Within-month variability: each day's tmin and tmax are shifted together by e ~ N(0, sd_m^2),
integrated by Gauss-Hermite quadrature. sd_m fitted by calendar month (separately for GDD and EDD) to minimise the
error against true daily-sine degree days from GHCN-Daily station-months 1895-1920 in the 6 states (~24k per month):
sd = 5.5/4.7/3.5/3.0/3.1/4.5 C (GDD, Apr-Sep), close to the observed SD of daily means. Station-season fit
(19,420 station-years): GDD R2 0.998, bias -3.6 (mean 1,614); EDD R2 0.955, corr 0.977, bias -0.7 (mean 52). Without
the variance term EDD is biased down by 6-7 per summer month. Table: `data/gaez/weather/dd_calibration.csv`.

**Station method (1870-1920).** Sources: GHCN-Daily (TMAX/TMIN/PRCP to monthly; >= 20 days temperature, <= 3 missing
days precipitation, QC-flagged values dropped), GHCN-M v4 TAVG (unadjusted qcu) and PRCP, MRCC FORTS daily
(Signal Service / Smithsonian / forts, to 1892; max/min-thermometer and fixed-hour means are separate series),
stations within lon -109..-75.5, lat 32.5..51.5 that have a PRISM cell (Canadian stations therefore dropped).
Anomalies: per series x calendar month, temperature x - (PRISM 1895-1920 climatology at the station's cell + offset),
precipitation x / (climatology x factor); offset/factor from the series' overlap with PRISM in 1895-1920 (>= 5 years).
Series without overlap (most FORTS and 1870s-80s series) are anchored to neighbouring anchored series in shared years
(median over >= 3 years of x - clim - interpolated neighbour anomaly; ratio of sums for precipitation), which also
absorbs fixed-hour vs max/min observing biases. Anomalies outside +/-10 C or ratios > 8 are dropped; series at the
same 0.02 deg site are averaged. Interpolation to county-version representative points: inverse distance squared,
<= 12 nearest sites within 300 km (temperature) / 150 km (precipitation). County value = PRISM 1895-1920 county
climatology + tavg anomaly (+/- half the interpolated diurnal-range anomaly from max/min stations, 0 if none) or
climatology x precipitation ratio. Degree days from these monthly values as above.

**Coverage.** Median distance to the nearest temperature site falls from ~79 km (1870) to 57 (1885), 45 (1890),
22 (1895), 14 (1920); precipitation 72 km (1870) -> 50 (1885) -> 20 (1895). Pre-1895 county-years missing
gs_pcpn: 7.3% (17-22% in 1870-74, western KS/NE and northern MI beyond 150 km); gs_tmpc: 0.1%.

**Splice validation (1895-1920, station method vs PRISM, 579 county versions with >= 15 years;
`data/gaez/weather/validation_station_vs_prism.csv`).** Median county time-series correlation (10th percentile):

| network | gs_tmpc | gs_tmax | gs_tmin | gs_pcpn | gdd10_29 | edd29 |
|---|---|---|---|---|---|---|
| full 1895-1920 network | 0.988 (0.959) | 0.985 | 0.972 | 0.961 (0.894) | 0.987 | 0.989 (0.960) |
| only sites reporting in the 1880s | 0.975 (0.949) | 0.942 | 0.904 | 0.935 (0.832) | 0.972 | 0.959 (0.860) |
| only sites reporting in the 1870s | 0.967 (0.928) | 0.917 | 0.901 | 0.923 (0.776) | 0.965 | 0.945 (0.874) |

Mean biases are negligible (gs_tmpc < 0.01 F, gs_pcpn < 0.03 in); EDD is slightly low with the sparse networks
(-0.9 / -1.5 of ~60) because interpolation smooths extremes. The thinned-network rows are the relevant check for
1870-1894 quality. Caveat: PRISM is itself built from (mostly) these stations, so the full-network numbers are
optimistic; the 1870s-sites test is less so. Within-county (demeaned) correlations are similar (0.96 / 0.91 / 0.94).

**Other checks.** PRISM vs nClimDiv (1895-1920, county-years): gs_tmpc corr 0.992 but PRISM 0.73 F warmer
(nClimDiv is homogenised/TOB-adjusted), so gdd_approx +116; gs_pcpn corr 0.973, diff -0.03 in. Do not mix the two
sources' levels. LBDA vs nClimDiv JJA PDSI: corr 0.955 for 1900-1920 (instrumental) but 0.78 including 1895-99
(tree rings); LBDA vs gs_pcpn: 0.39 (1870-94), 0.51 (1900-20). 10 lake-shore county versions with no valid LBDA cell
take the nearest cell.

**Caveats.** (1) A level break at 1895 is avoided by construction (same PRISM climatology), but the variance of the
station series is lower when stations are sparse; use `st_*` for all years, or period fixed effects, if this matters.
(2) tmax/tmin before ~1880 rest mostly on tavg stations (GHCN-M, fixed-hour FORTS): the diurnal-range anomaly is
often zero, so gs_tmax/gs_tmin/EDD are less reliable than gs_tmpc. (3) FORTS values are quality-controlled by MRCC
only in part; flags 2/3/ER/M are dropped. (4) PRISM AN is not recommended for long-term trends (station network
changes); fine for year-to-year shocks.

## Phase 2: model v1 (1870-1920 weather; supersedes v0 above)
- **Weather.** `county_year_weather_1870_1920.csv.gz` (PRISM 1895-, stations before, LBDA). Corn uses the Apr-Sep season:
  GDD 10-29C, EDD above 29C and precipitation. Wheat and oats use Apr-Jun GDD, EDD and precipitation; wheat also uses
  Oct-Mar precipitation (`county_year_weather_smallgrain.csv.gz`). All crops add LBDA summer PMDI, NCCPI and GAEZ
  suitability. State and year FE, acre weights.
- **Estimation sample.** IA KS NE census 1909 and 1919; NASS county estimates NE 1910-20, OH 1918-20, MO 1919-20;
  Kansas Board of Agriculture 1879, 1883-84, 1893-94, 1917-18.
- **Fit:**

  | Crop | N | R2 | County-grouped 5-fold CV R2 | Leave-one-year-out R2 | Corr(log actual, log pred.) | Corr(county mean yield, suitability) |
  |---|---|---|---|---|---|---|
  | Corn | 2,681 | 0.76 | 0.73 | 0.61 | 0.82 | 0.90 |
  | Wheat | 1,660 | 0.64 | 0.56 | -0.70 | 0.60 | 0.66 |
  | Oats | 1,617 | 0.62 | 0.62 | 0.27 | 0.63 | 0.76 |

- **Corn** follows the Schlenker-Roberts pattern: EDD lowers yield (-0.012 log points per degree-day above 29C), and
  precipitation and PMDI raise it.
- **Wheat and oats** are good cross-sectionally (county-CV), but the model misses aggregate year shocks. For example,
  Kansas wheat in 1893-94 is overpredicted by about 0.75 log points (the drought and chinch-bug failures). Treat
  `yhat_wheat` as a weather-driven potential, not a forecast of realised yields.
- **Use in the price panel.**
  - `suit_*`: time-invariant land quality, exogenous to settlement.
  - `yhat_*`: weather-driven potential yield for each county-year (a supply shock).
  - Raw weather (`edd29`, `gs_pcpn`, `lbda_pdsi`) is better as instruments, because it carries no model error.
- **Michigan** has no county yields before 1920 in our sources. Its `yhat`/`suit` use the mean state effect
  (`in_est_states` = False); treat them as extrapolations.

## Decision 2026-12-09 (owner): no GAEZ in the model
GAEZ v4 assumes modern cultivars, so the land-quality model is built only from historical (1870-1920) yields, NCCPI soils
and 1870-1920 weather. GAEZ stays in `county_gaez_v4.csv` as a modern comparison only. Dropping it barely changes fit:
county-CV R2 is corn 0.73, wheat 0.55, oats 0.61. Corr(county mean yield, suitability) is corn 0.89, wheat 0.65, oats 0.75.
Needs list for the owner: https://claude.ai/artifact/RJ7MTpm1VDhfJc9Wa8P6Wc
