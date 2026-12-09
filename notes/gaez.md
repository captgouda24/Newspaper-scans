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
