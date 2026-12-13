# County-year weather shocks, 1800–1922 (branch `claude/weather`, 2026-12-13)

These are exogenous supply shifters for the local grain market model. The panel is on **historical county boundaries**
(Newberry AHCB, county version alive on 1 June of each year) for the whole US. A twin panel on modern (2000) counties
is keyed by FIPS. Scripts are in `scripts/weather/01–11`. Each source, with its URL, licence and location, is
listed in `data/MANIFEST.md` under "Weather".

## What was reused from earlier branches
- **`claude/gaez`** (2026-12-09) already has the same kind of panel for **6 states only** (KS NE IA OH MI MO, 1870–1920):
  PRISM after 1895, a station splice (GHCN-D, GHCN-M, MRCC FORTS) before that, LBDA v3 and nClimDiv. Its source
  inventory (`notes/gaez/inventory_weather.md`) was reused for every URL, size and licence check.
  - The national build follows the same design: AHCB versions on 1 June, PRISM AN 4 km netCDF, LBDA v3, nClimDiv
    county/division files, GHCN-M v4 fill, and the degree-day definitions gdd10_29 and edd29.
  - None of its raw files were archived on HF (only 6-state derived CSVs in git), so all national raw data had to be
    downloaded fresh.
  - Its 6-state derived files were not reused. They cover a subset and use 6-state AHCB files.
- **`claude/model-data`** (`scripts/model_data/weather_persistence.py`) ran the same persistence test for the 6
  states. Our persistence table uses the same statistic (pooled within-county lag-1 autocorrelation), extended
  nationally, by state, with an AR(2) term.
- Earlier HF uploads have no weather data, and no `data/MANIFEST.md` on any branch has weather rows apart from the
  gaez ones above.

## Files (all in git unless noted)
| File | Rows | What |
|---|---|---|
| `data/weather/county_year.parquet` | 242,258 | **Main panel.** One row per AHCB county version × year, 1800–1922 |
| `data/weather/county_year_modern.parquet` | 386,343 | Same columns on 3,141 modern (2000) counties (`fips`), 1800–1922 |
| `data/weather/geo/ahcb_versions.parquet` | 13,853 | GeoParquet of county versions (EPSG:5070, simplified 250 m). `vid = ID|VERSION` |
| `data/weather/geo/ahcb_county_year.parquet` | 242,258 | Version alive on 1 June of each year |
| `data/weather/prism/prism_county_month.parquet` | 1.3 M | PRISM ppt/tmax/tmin/tmean, sine-method DD and input-station counts, county-month 1895–1922 |
| `data/weather/ghcnd/station_{month,year}.parquet`, `stations_pre1923.csv` | 1.14 M / 91 k | GHCN-D US station-month and station-year (daily degree days) |
| `data/weather/ghcnm/station_{month,year}_ghcnm.parquet` | | GHCN-M v4 PRCP and TAVG station-month and station-year (fill) |
| `data/weather/ghcnd/county_year_ghcnd_idw.parquet` | 293 k | Station inverse-distance interpolation to counties, 1850–1922, with quality flags |
| `data/weather/paleo/county_year_pdsi.parquet` | 488 k | LBDA v3, LBDA v1, NADA v2a per county-year, 1800–1922 |
| `data/weather/climdiv/*` | | nClimDiv division-month 1895–1922; county-year growing-season, winter and JJA drought indices |
| `data/weather/r20c/*` | | 20CRv3 CONUS monthly subset 1836–1922 (netCDF, 18 MB) and county-year |
| `data/weather/coverage_by_decade.csv`, `coverage_by_state_decade.csv` | | Coverage tables |
| `data/weather/persistence_state.csv`, `persistence_us.csv` | | Persistence (AR(1)/AR(2)) by state |
| HF `weather/ghcnd/ghcnd_us_daily_1830_1922.parquet` | 189 MB | All US GHCN-D PRCP/TMAX/TMIN daily values 1830–1922 (QC-flagged values dropped) |
| HF `weather/raw/...` | | Raw downloads (see MANIFEST) |

## Main panel columns
- **Keys:** `vid, id, version, state_terr, fips, cnty_type, year`. AHCB `id` is stable across boundary versions. A
  new `version` means the boundary changed.
- **`gs_ppt`** (mm, Apr–Sep) and **`gs_tmean`** (°C, Apr–Sep):
  - 1895–1922: PRISM (`src_*='prism'`).
  - Before 1895: station inverse-distance interpolation, bias-adjusted to PRISM by the county's 1895–1922 overlap
    (`ghcnd_adj`; ratio for precipitation clipped to 0.5–2, difference for temperature; needs ≥10 overlap years).
    Otherwise unadjusted (`ghcnd_raw`). The station pool is GHCN-D plus GHCN-M v4, whose PRCP/TAVG fill station-years
    that GHCN-D lacks; the source label stays `ghcnd`.
- **`win_ppt`, `win_tmean`:** Oct (y−1) to Mar (y), for winter wheat. Same sourcing.
- **`gdd10_29`** (degree-days 10–29 °C) and **`edd29`** (>29 °C), Apr–Sep:
  - Computed from GHCN-D *daily* TMAX/TMIN for all years (single-sine daily cycle), then interpolated by inverse
    distance. They need daily max/min, so before ~1890 they exist only near a few stations (see coverage).
  - `p_gdd10_29` / `p_edd29` are the PRISM alternatives (monthly means with a sine curve, no day-to-day variance).
    They understate EDD (mean 49 vs 79 for the daily version, within-county correlation 0.87).
- **`pdsi`:** LBDA v3 June–August PMDI.
  - It is a tree-ring reconstruction up to 1899 and instrumental (nClimGrid) from 1900 (`src_pdsi`).
  - `pdsi_tr` is LBDA v1, tree-ring only for every year, so it has no break at 1900. Use it for persistence or
    anything that crosses 1900.
  - `nada_pdsi` is NADA v2a PDSI (2.5° grid, inverse distance of the 4 nearest points).
- **Quality flags:**
  - `g_n_*` = stations used (≤8 within 200 km); `g_n50_*` = stations within 50 km; `g_dist_*` = km to the nearest
    station.
  - Suffixes: `p` gs ppt, `t` gs mean temperature, `d` daily-temperature measures, `j` JJA ppt, `w` winter ppt,
    `wt` winter temperature.
  - `p_nstn_ppt` / `p_nstn_tmax` = PRISM input stations inside the county (monthly mean).
- **Cross-checks:**
  - `g_*` = raw station inverse-distance values; `p_*` = PRISM.
  - `cd_*` = nClimDiv division values area-weighted to the county (gs, winter, JJA PDSI/PMDI/PHDI/Z).
  - `r20_*` = 20CRv3 (1836+).
  - `lbda3_pmdi`, `lbda1_pmdi`.

## Coverage by decade (US, historical counties)
| Decade | GHCN-D stations with gs ppt | All stations (+GHCN-M) gs ppt | Mean stations/yr | Share of county-years with gs ppt | Share with a ppt station ≤50 km | Share with a daily-temperature station ≤50 km | Median km to nearest ppt station |
|---|---|---|---|---|---|---|---|
| 1830s | 0 | 29 | 15 | 0 (interpolation starts 1850) | – | – | – |
| 1840s | 5 | 45 | 29 | 0 | – | – | – |
| 1850s | 12 | 90 | 46 | 0.52 | 0.09 | 0.01 | 192 |
| 1860s | 23 | 120 | 54 | 0.62 | 0.11 | 0.01 | 163 |
| 1870s | 73 | 278 | 156 | 0.86 | 0.20 | 0.03 | 103 |
| 1880s | 154 | 581 | 280 | 0.93 | 0.31 | 0.06 | 74 |
| 1890s | 2,471 | 2,693 | 1,139 | 0.99 | 0.69 | 0.55 | 35 |
| 1900s | 3,891 | 4,019 | 2,185 | 1.00 | 0.90 | 0.87 | 22 |
| 1910s | 4,800 | 4,917 | 3,075 | 1.00 | 0.96 | 0.93 | 19 |

PDSI (LBDA v3/v1, NADA) covers 99% of county-years in every decade from 1800. Per-state detail before 1900 is in
`coverage_by_state_decade.csv`.

**Reading the table:**
- The station network jumps in 1891–93, when the state weather services began.
- Before 1890, a county's "station value" is usually a regional value from a station 75–200 km away.
- Daily max/min (so GDD/EDD) is almost absent before 1890: 4–7 stations in the 1850s–60s and 121 in the 1880s.
- For pre-1890 shocks, the tree-ring PDSI is the only county-level measure that does not depend on how close a
  station is.

## Validation, 1895–1922 (within-county correlations, county means removed)
- **Station interpolation vs PRISM.** These overlap periods share stations, so they are an upper bound for the
  pre-1895 network.

  | Measure | All counties | No station within 50 km | Nearest station >100 km |
  |---|---|---|---|
  | gs ppt | 0.92 | 0.89 | 0.77 |
  | gs tmean | 0.89 | 0.75 | 0.70 |
  | EDD | 0.87 | 0.77 | 0.68 |
  | GDD | 0.89 | 0.73 | 0.57 |

- **PRISM vs nClimDiv division values:** gs ppt 0.94.
- **PRISM vs 20CRv3:** ppt 0.58, temperature 0.73. Before 1895, 20CRv3 vs the station values gives only 0.24 (ppt)
  and 0.31 (temperature). The 1° reanalysis captures regional anomalies only and should not be used as a county shock.
- **Tree-ring vs instrumental PDSI, 1900–1922:** LBDA v1 tree-ring vs LBDA v3 instrumental 0.67; NADA vs instrumental
  0.66; LBDA v1 vs nClimDiv JJA PMDI 0.69. Tree-ring PDSI is a noisy but unbiased proxy of the summer moisture shock.

## Persistence: can farmers treat weather as Markov? (`persistence_state.csv`)
**Method:**
- Pooled within-county AR(1) on county-demeaned values (`rho1`), and AR(2) (`b1`, `b2`).
- t-statistics are clustered by year: all counties share a year's weather, so clustering by county overstates
  precision by an order of magnitude or more (t on b2 for ppt: −14.7 by county, −0.7 by year).
- Nickell bias with T≈28 is about −0.04.

| Variable (sample) | US rho1 | AR(2) b1 (t) | AR(2) b2 (t) | Median state rho1 [p10, p90] |
|---|---|---|---|---|
| gs ppt (PRISM 1895–1922) | −0.06 | −0.05 (−0.7) | −0.04 (−0.7) | −0.01 [−0.24, 0.19] |
| gs ppt (stations 1850–94, station ≤50 km) | −0.05 | −0.03 (−0.6) | −0.07 (−1.4) | −0.03 |
| gs tmean (PRISM 1895–1922) | 0.03 | 0.02 (0.2) | −0.01 (−0.1) | −0.01 [−0.11, 0.15] |
| gs tmean (stations 1850–94) | 0.18 | 0.20 (2.5) | −0.01 (−0.2) | 0.15 |
| EDD >29 °C (GHCN-D 1895–1922) | 0.12 | 0.13 (1.8) | 0.04 (0.4) | 0.10 |
| Summer PDSI, LBDA v3 tree-ring 1800–99 | 0.16 | 0.19 (3.9) | −0.11 (−2.3) | 0.05 [−0.28, 0.35] |
| Summer PDSI, LBDA v3 instrumental 1900–22 | 0.15 | 0.19 (2.8) | −0.14 (−1.7) | 0.15 |
| Summer PDSI, LBDA v1 tree-ring 1800–1922 | 0.18 | 0.22 (4.2) | −0.12 (−2.4) | 0.12 [−0.19, 0.37] |
| nClimDiv JJA PDSI 1895–1922 | 0.15 | 0.18 (2.8) | −0.10 (−1.4) | 0.13 |

**Reading:**
1. **Growing-season precipitation is serially uncorrelated** (iid is a good approximation) everywhere and in both
   eras.
2. **Growing-season temperature is close to iid** in PRISM. The 0.18 for the station era is probably partly an
   artefact: station networks change composition, and the adjustment uses mean offsets.
3. **Summer PDSI is mildly persistent, about 0.15–0.2 nationally.** This is mechanical, since PDSI carries soil
   moisture over from the previous year.
   - It is stronger in the Plains and Midwest: LBDA v3 1800–1922 gives Nebraska 0.48, Iowa 0.41, Kansas 0.25,
     Illinois, Ohio and Michigan about 0.23, and Missouri 0.21. These match `claude/model-data`'s 6-state figures.
   - The lag-2 coefficient is negative and borderline significant, so it is not a clean first-order Markov process.
     Second-order effects are small, though.
4. **Practical reading:** weather draws (precipitation, temperature) can be treated as iid. Moisture state (PDSI)
   is a low-persistence AR(1) (ρ≈0.2, up to ≈0.45 in the western Corn Belt and Plains). A one-state Markov chain on
   PDSI terciles is a reasonable approximation for expectations. Persistence in *prices* will not come from weather
   persistence.

## Gaps and caveats
- **Before 1850 there is no instrumental county panel.** About 29–45 stations per decade exist in the 1830s–40s
  (`station_year*` files have them), but the interpolation starts in 1850 because coverage is too thin. For 1800–1849,
  use PDSI only.
- **GDD/EDD before 1890 exist for only 5–48% of county-years**, and those are mostly far from a station. No
  monthly→DD imputation was done for pre-1890 years.
  - The gaez branch calibrated a monthly→DD mapping for 6 states. Extending it nationally (with GHCN-M TAVG, which
    has no max/min) is a possible next step.
- **MRCC CDMP "FORTS"** daily data (Army forts, Smithsonian, Signal Service, 1820–1892) were *not* added.
  - It would add many pre-1890 daily stations, but its terms are "research and informational purposes" with no
    formal licence, so the raw data cannot go on the public HF dataset.
  - gaez used it for 6 states (`scripts/gaez/station_prep.py` has a parser). It is the main remaining lever for
    pre-1890 temperature and degree days.
- **No elevation adjustment** in the station interpolation. The PRISM-overlap bias adjustment absorbs a county's
  mean elevation offset, but not changes in which stations are used from year to year.
- **PRISM AN** is not homogenised for long-term trends (PRISM's own warning). Its 1895–1910 grids rest on about
  1,300 tmax stations nationally. `p_nstn_*` records the in-county input stations.
- **The source changes at 1895** (PRISM replaces stations) and **at 1900 for `pdsi`** (tree-ring to instrumental).
  Use year fixed effects, or the uniform-source columns (`g_*`, `pdsi_tr`), when a regression spans a source break.
- **The AHCB generalised file** (Gen001, about 100 m) is used. Tiny independent cities and some territories have
  no 4 km PRISM cell centre and use the nearest cell (60 versions). About 80 versions outside CONUS (AK, HI, etc.)
  have no gridded values.
- **"0.5° NADA" does not exist.** NADA v2a is on a 2.5° grid (286 points). The 0.5° product is the LBDA, which is
  included as v1 and v3.
- **20CRv3:** monthly files are about 355–490 MB per variable (global, 1806–2015). We downloaded air.2m, tmax.2m,
  tmin.2m and prate, archived them raw on HF, and keep a CONUS 1836–1922 subset in git. Daily 20CR is at the same
  PSL path (`Dailies/`, about 50 MB/yr/variable) if ever needed.
- The scratch directory is shared with other sessions. A first copy of the raw PRISM zips was deleted mid-run by
  another process, so they were re-downloaded once for archiving.
