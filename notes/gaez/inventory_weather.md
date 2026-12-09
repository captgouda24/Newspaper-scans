# Weather source inventory, 1870-1920 (KS, NE, IA, OH, MI, MO)

All checks below were made against the live servers on 2026-12-09, mostly with directory listings and small test downloads. Working files are in `/tmp/claude-0/s/788535856846/scratchpad/weather/`. Large test files were deleted afterwards. Station-count scripts are in `/tmp/claude-0/s/788535856846/scratchpad/scripts/`.

## 1. Coverage table

| Source | Years | Variables | Space | Time | Access | Licence | Size (total / our 6 states, 1870-1920) | Format |
|---|---|---|---|---|---|---|---|---|
| **NOAA nClimDiv county** | **1895**-2026 | tmax, tmin, tavg, pcp, CDD/HDD, **PDSI, PHDI, PMDI, Z-index** (county) | County, **modern** boundaries. Built as an area-weighted average of a 5 km grid (nClimGrid) | Monthly | Direct HTTPS, no login | US Gov public domain | ~39 MB per element file (CONUS). 6 states all years: 7.6 MB per element. 1895-1920: 1.5 MB per element | Fixed-width ASCII |
| nClimDiv climate division | 1895- | the above plus SPI 1-24 month | 344 divisions | Monthly | same | PD | 4.4 MB per element | ASCII |
| nClimGrid-monthly | 1895- | tmax, tmin, tavg, prcp | 5 km (1/24°) | Monthly | Direct HTTPS | PD | 1.5-1.8 GB per variable NetCDF (CONUS, all years) | NetCDF / .pnt |
| **PRISM AN** (all networks) | **1895**- monthly; **daily only 1981-** | ppt, tmin, tmax, tmean, tdmean, vpd | 4 km (`25m`) and 800 m (`30s`) | Monthly (daily 1981-) | Direct HTTPS/FTP, no login | Free to "reproduce and distribute" with attribution. Copyright stays with PRISM/OSU | 4 km: ~2.0-2.4 MB/month-zip, so ~2 GB for tmax+tmin+ppt 1895-1920 (CONUS, 12 months). 800 m: 37-55 MB/month, so ~40 GB | COG GeoTIFF zip (+ NetCDF tree) |
| PRISM LT (long-term consistent) | 1895- | same | 800 m | Monthly | same | same | similar | COG |
| **GHCN-Daily** | 1857- (in our states) | TMAX, TMIN, PRCP, SNOW... | Stations | Daily | Direct HTTPS, no login | PD (NOAA). Citation requested | by_year 1870-1920 = 914 MB gz (global). Per-station CSVs are 1-10 MB each | CSV / .dly |
| **GHCN-Monthly v4 TAVG** | 1700s- | TAVG only (unadj. qcu / adj. qcf) | Stations | Monthly | Direct HTTPS | PD | 46 MB tar.gz (global) | fixed-width |
| **GHCN-Monthly v4 PRCP** | 1697- | PRCP | Stations | Monthly | Direct HTTPS. Per-station CSV or one 238 MB tar.gz | PD | 569 early 6-state stations = 55 MB of CSVs | CSV |
| USHCN v2.5 | 1800s- | tmax, tmin, tavg, prcp (raw / TOB / FLs.52j adjusted) | 1,218 stations (176 in our 6 states) | Monthly | Direct HTTPS | PD | ~5 MB per element tar.gz | fixed-width |
| **MRCC CDMP "FORTS"** (Army forts, Smithsonian, Signal Service) | 1820-1892 | Daily at-hour temps (7/14/21h), TMAX/TMIN (later years), PRCP, snow | 71 keyed stations in our 6 states | Daily | Direct zip (31 MB). Site also shows an optional contact form | "research and informational purposes", cite MRCC. No formal licence | 31 MB zip / 263 MB unzipped (all US) | CSV |
| **NOAA-CIRES-DOE 20CR v3** | 1806-2015 (SI files) | 2 m air, tmax, tmin, apcp, soil moisture, ... | 1° output grid (181x360) | 3-hourly, daily, monthly | Direct HTTPS + OPeNDAP (THREDDS), no login | PD, PSL acknowledgement requested | Monthly: 339-436 MB per variable (global, 1806-2015). Daily: tmax/tmin ~51 MB/yr, apcp ~33 MB/yr (global). 6-state OPeNDAP subset is a few MB | NetCDF4 |
| **LBDA v3** (Gille et al. / Cook 2010) | 0-2025. Tree-ring ≤1899, instrumental ≥1900 | JJA PMDI | 0.5° | Annual (summer) | Direct HTTPS | NOAA paleo, cite | 89 MB nc | NetCDF |
| LBDA v1 (Cook 2010) | 0-2005 | JJA PDSI/PMDI recon + instrumental | 0.5° | Annual | Direct | cite | 183 MB txt recon; 859 MB nc | txt / nc |
| LBDP v2 (2017) | 0-2017 | JJA PMDI (KDDM-blended) | 0.5° | Annual | Direct | cite | 45 MB nc | nc / txt |
| Climate-division LBDP PMDI | 0-1978 (recon) | JJA PMDI | NOAA climate division | Annual | Direct | cite | 11 MB | ASCII (`SSDD08YYYY value`) |
| NADA v2a (Cook 2008) | 0-2006 | JJA PDSI | 2.5° (286 points) | Annual | Direct | cite | 4.6 MB txt / 5 MB nc | txt / nc |
| **NASPA** (Stahle et al. 2020) | 0-2016 (varies by grid cell) | Cool (Dec-Apr) and warm (**May-Jul**) total precip + SPI | 0.5° | Seasonal | Direct | cite | ~198 MB per nc (recon), 16 MB per GPCC instrumental nc | nc / txt |
| CRU TS 4.10 | **1901**-2025 | tmp, tmx, tmn, pre, pet, wet, frs... | 0.5° | Monthly | Direct from crudata.uea.ac.uk, **no login**. CEDA dap (4.09) also open | **ODbL 1.0 / DbCL** (attribution, share-alike) | tmx 1901-2025: 159 MB (.dat.gz) / 180 MB (nc.gz). Decadal files 12-16 MB | NetCDF / ASCII gz |
| Berkeley Earth gridded | TMAX/TMIN 1850-. **Daily 1° TAVG/TMAX/TMIN 1880-** | TAVG, TMAX, TMIN (anomalies + climatology) | 1° (and equal-area) | Monthly and daily | Direct (Google Cloud Storage), no login | **CC BY-NC 4.0** (non-commercial) | TMAX monthly 158 MB. Daily TMAX per decade ~199 MB (global) | NetCDF |
| Livneh (PSL copy) | **1915**-2011 (prec), tmax to 2018 | prec, tmax, tmin, wind | 1/16° | Daily | Direct, PSL | PD/cite | 80 MB/yr prec, 171-183 MB/yr tmax/tmin (CONUS) | NetCDF |
| Daymet v4 | **1980**- | tmax, tmin, prcp... | 1 km | Daily | NASA Earthdata (login for bulk) | open | n/a | n/a |
| nClimGrid-Daily | **1951**- | tmax, tmin, prcp | 5 km | Daily | Direct | PD | n/a | n/a |
| Schlenker-Roberts | **1950**- (not re-verified online) | daily tmin/tmax/prec on a PRISM 2.5-mile grid | 2.5 mi | Daily | author website | academic | **Does not cover our period** | n/a |

## 2. Source details

### 2.1 NOAA nClimDiv (county level CONFIRMED)
- The old URL `https://www.ncei.noaa.gov/pub/data/cirs/climdiv/` now returns a **301 redirect to** `https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/`.
- County files (version stamp 20261207) and sizes:
  - `climdiv-pcpncy-v1.0.0-20261207`: 39.0 MB
  - `climdiv-tmaxcy-...`: 39.0 MB
  - `climdiv-tmincy-...`: 39.0 MB
  - `climdiv-tmpccy-...`: 39.0 MB
  - `climdiv-cddccy` / `hddccy`: 38.7 MB each
  - **`climdiv-pdsicy`, `phdicy`, `pmdicy`, `zndxcy`**: 38.7 MB each. These are county-level drought indices. They are not in `county-readme.txt`, but the format is the same (element codes 05-08).
  - Docs: `county-readme.txt`, `drought-readme.txt`, `county-to-climdivs.txt`. Shapefile: `CONUS_CLIMATE_DIVISIONS.shp.zip` (33.9 MB).
- I downloaded and parsed pcpncy, tmaxcy and pdsicy:
  - Every county series starts in **1895**.
  - County counts: KS 105, NE 93, IA 99, OH 88, MI 83, MO 115 (114 counties plus St. Louis city).
  - No missing values occur before the current year (the -9.99 missing code appears only in 2026).
- The state code uses **NCDC alphabetical codes, not FIPS**: IA=13, KS=14, MI=20, MO=23, NE=25, OH=33. The county part is the 3-digit FIPS.
- Method (from the readme): a 5 km nClimGrid built by climatologically-aided interpolation of GHCN-D (COOP) stations, with TOBS and pairwise homogenisation. Only stations with ≥10 years of data since 1950 were used. Two consequences:
  - The 1895-1910 values lean heavily on the climatology and a sparse network.
  - The geography is modern counties, so a crosswalk to historical county boundaries is needed.

### 2.2 PRISM
- The web pages `/recent/` and `/historical/` now redirect to `https://prism.oregonstate.edu/data/`.
- Bulk download: `https://data.prism.oregonstate.edu/` (browsable) or `ftp://prism.oregonstate.edu`, with **no username or password**. Web-service docs are linked from https://prism.oregonstate.edu/downloads/.
- The new tree (from Feb 2025) is `time_series/us/an/{4km|800m}/{ppt|tmax|tmin|...}/{monthly|daily}/YYYY/`. Files are named like `prism_tmax_us_25m_189507.zip` (4 km) or `prism_tmax_us_30s_189507.zip` (800 m) and contain a COG `.tif` plus a station list (`.stn.csv`).
  - The old `monthly/` BIL tree was deprecated on 30 Sep 2025.
  - A NetCDF version also exists under `time_series/us/an/netcdf/`.
- **Daily data start in 1981** (the `daily/` directories begin at 1981), which confirms that there are no PRISM daily data before 1981.
- I tested one file, `prism_tmax_us_25m_189507.zip` (2.1 MB):
  - Metadata `PRISM_DATASET_TYPE: an81/r1812`. The grid was modelled at 800 m and upscaled to 4 km with a Gaussian filter.
  - The CONUS station list for July 1895 has 1,314 tmax stations.
- Sizes for tmax + tmin + ppt, 1895-1920, CONUS grids:
  - 4 km: ~2.0-2.4 MB/month, so **~2 GB** (about 1 GB for Apr-Sep only).
  - 800 m: 37/37/52 MB per month, so **~40 GB**.
  - The 6 states are about 13% of the CONUS area once clipped.
- Terms (https://prism.oregonstate.edu/terms/): "All data ... may be freely reproduced and distributed". You must cite "PRISM Group, Oregon State University, https://prism.oregonstate.edu, accessed <date>". Copyright stays with OSU. The page also notes that PRISM is not recommended for very long-term trends. Use the LT dataset if trend consistency matters.

### 2.3 GHCN-Daily
- Index: https://www.ncei.noaa.gov/pub/data/ghcn/daily/. Files there:
  - `ghcnd-stations.txt` (11.4 MB) and `ghcnd-inventory.txt` (36.4 MB). Version 3.35-upd-2026120718.
  - `ghcnd_all.tar.gz`: 3.83 GB
  - `ghcnd_hcn.tar.gz`: 317 MB
- by_year files for 1870-1920 total **914 MB** (gz, global).
- Per-station CSVs live at https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/ (e.g. `USC00144559.csv`, Lawrence KS, 9.9 MB, data from 1857-04-01).
- In these states, GHCN-D has almost nothing before the **1891-1893 jump**: 400 new PRCP stations appear in 1893 alone.
  - The pre-1890 records are a handful of long series: Lawrence 1857, Marquette 1857, Independence IA 1867, Cleveland and Toledo 1871, Escanaba 1871, Dubuque 1873, Central City NE 1878, Lincoln 1881-82, Concordia 1885, plus about 12 Michigan COOP sites from 1887-89.

### 2.4 Station-count tables
Method: US stations (ID prefix `US`) assigned to a state by the `ghcnd-stations.txt` state field.
- For TMAX&TMIN, a station needs both elements. Its first year is the later of the two first years, and its last year is the earlier of the two last years.
- Each cell is "number with first year ≤ T (number also with last year ≥ T, i.e. active at T)". The inventory span ignores gaps.

**GHCN-Daily (inventory first/last years)**

| State | Element | ≤1870 | ≤1880 | ≤1890 | ≤1900 | ≤1910 | ≤1920 |
|---|---|---|---|---|---|---|---|
| KS | TMAX&TMIN | 1 (1) | 1 (1) | 2 (2) | 117 (94) | 151 (118) | 165 (119) |
| KS | PRCP | 1 (1) | 1 (1) | 4 (4) | 136 (117) | 178 (149) | 201 (166) |
| NE | TMAX&TMIN | 0 (0) | 1 (1) | 5 (5) | 92 (80) | 144 (112) | 165 (120) |
| NE | PRCP | 0 (0) | 1 (1) | 7 (7) | 163 (154) | 203 (163) | 232 (173) |
| IA | TMAX&TMIN | 0 (0) | 1 (1) | 2 (2) | 115 (110) | 133 (123) | 141 (123) |
| IA | PRCP | 1 (1) | 2 (2) | 3 (3) | 132 (129) | 149 (144) | 158 (149) |
| OH | TMAX&TMIN | 0 (0) | 2 (2) | 2 (2) | 102 (91) | 115 (86) | 150 (98) |
| OH | PRCP | 0 (0) | 2 (2) | 3 (3) | 114 (108) | 131 (103) | 184 (137) |
| MI | TMAX&TMIN | 1 (1) | 2 (2) | 14 (14) | 145 (125) | 175 (132) | 193 (130) |
| MI | PRCP | 1 (1) | 2 (2) | 17 (17) | 148 (125) | 186 (141) | 222 (158) |
| MO | TMAX&TMIN | 0 (0) | 0 (0) | 1 (1) | 85 (74) | 117 (86) | 132 (89) |
| MO | PRCP | 0 (0) | 0 (0) | 1 (1) | 127 (114) | 154 (116) | 179 (128) |
| **All 6** | TMAX&TMIN | 2 (2) | 7 (7) | 26 (26) | 656 (574) | 835 (657) | 946 (679) |
| **All 6** | PRCP | 3 (3) | 8 (8) | 35 (35) | 820 (747) | 1001 (816) | 1176 (911) |

**GHCN-Monthly v4**

How the counts were made:
- TAVG: years with ≥1 valid month in `ghcnm.tavg.v4.0.1.20261208.qcu.dat`, with states mapped through GHCN-D IDs.
- PRCP: first and last years from `ghcn-m_v4_prcp_inventory.txt`, which has a state field.

| State | Element | ≤1870 | ≤1880 | ≤1890 | ≤1900 | ≤1910 | ≤1920 |
|---|---|---|---|---|---|---|---|
| KS | TAVG | 8 (8) | 10 (10) | 24 (24) | 84 (84) | 111 (110) | 119 (113) |
| NE | TAVG | 0 (0) | 6 (6) | 34 (34) | 74 (74) | 98 (98) | 108 (107) |
| IA | TAVG | 8 (8) | 14 (14) | 20 (20) | 108 (108) | 124 (123) | 131 (126) |
| OH | TAVG | 10 (10) | 18 (18) | 26 (26) | 84 (84) | 93 (88) | 117 (96) |
| MI | TAVG | 7 (7) | 13 (13) | 25 (25) | 115 (115) | 134 (129) | 143 (128) |
| MO | TAVG | 7 (7) | 11 (11) | 20 (20) | 73 (73) | 93 (92) | 100 (95) |
| **All 6** | TAVG | 40 | 72 | 149 | 538 | 653 (640) | 718 (665) |
| KS | PRCP | 9 (9) | 11 (11) | 25 (25) | 135 (117) | 175 (148) | 197 (164) |
| NE | PRCP | 0 (0) | 11 (11) | 33 (33) | 162 (153) | 202 (162) | 230 (170) |
| IA | PRCP | 8 (8) | 15 (15) | 18 (18) | 131 (129) | 148 (143) | 157 (148) |
| OH | PRCP | 9 (9) | 13 (13) | 24 (24) | 111 (107) | 128 (102) | 181 (135) |
| MI | PRCP | 4 (4) | 6 (6) | 22 (22) | 144 (122) | 181 (137) | 217 (156) |
| MO | PRCP | 1 (1) | 8 (8) | 11 (11) | 127 (113) | 154 (116) | 178 (127) |
| **All 6** | PRCP | 31 | 64 | 133 | 810 (741) | 988 (808) | 1160 (900) |

**Real usable coverage.** The counts below are stations with **complete April-September** data in the given year (no QC flag for PRCP).

| State | Element | 1870 | 1875 | 1880 | 1885 | 1890 | 1895 | 1900 | 1910 | 1920 |
|---|---|---|---|---|---|---|---|---|---|---|
| KS | GHCNm TAVG | 5 | 4 | 4 | 10 | 14 | 36 | 42 | 69 | 64 |
| NE | GHCNm TAVG | 0 | 3 | 3 | 7 | 18 | 20 | 55 | 73 | 70 |
| IA | GHCNm TAVG | 4 | 5 | 8 | 12 | 14 | 61 | 72 | 88 | 80 |
| OH | GHCNm TAVG | 6 | 9 | 10 | 14 | 17 | 58 | 68 | 70 | 73 |
| MI | GHCNm TAVG | 4 | 8 | 11 | 11 | 18 | 39 | 69 | 77 | 82 |
| MO | GHCNm TAVG | 4 | 2 | 4 | 5 | 13 | 42 | 61 | 64 | 64 |
| KS | GHCNm PRCP* | 7 | 5 | 4 | 8 | 15 | | | | |
| NE | GHCNm PRCP* | 0 | 1 | 8 | 8 | 19 | | | | |
| IA | GHCNm PRCP* | 2 | 2 | 9 | 10 | 10 | | | | |
| OH | GHCNm PRCP* | 5 | 8 | 6 | 11 | 17 | | | | |
| MI | GHCNm PRCP* | 1 | 2 | 4 | 5 | 10 | | | | |
| MO | GHCNm PRCP* | 1 | 2 | 6 | 6 | 7 | | | | |

\*PRCP counts were computed only for the 569 stations whose record starts by 1894, so 1895+ values are omitted. Before 1895 the PRCP values come from USHCN (`H`) and GHCN-D (`D`) sources.

So GHCN-M has 4-10 temperature stations per state in the 1870s. These are Signal Service and Smithsonian series that are missing from GHCN-D. However, they are TAVG only: no tmax/tmin, so no degree days except via approximations.

**USHCN v2.5** (https://www.ncei.noaa.gov/pub/data/ushcn/v2.5/): 176 network stations in our states (NE 46, KS 31, MO 26, OH 26, MI 24, IA 23). Counts are stations with complete Apr-Sep:

| | 1870 | 1875 | 1880 | 1885 | 1890 | 1895 | 1900 | 1910 | 1920 |
|---|---|---|---|---|---|---|---|---|---|
| raw tmax (6 states) | 0 | 0 | 0 | 0 | 10 | 71 | 130 | 154 | 151 |
| raw prcp (6 states) | 17 | 19 | 34 | 45 | 71 | 113 | 144 | 159 | 163 |

The adjusted/infilled FLs.52j tmax series is "complete" for all 176 stations from 1895. That completeness is mostly estimated values.

**MRCC CDMP FORTS** (https://mrcc.purdue.edu/FORTS/download; daily zip `https://mrcc.purdue.edu/files/FORTS/Data/Daily/daily.zip`, 30.9 MB):
- Keyed stations by state: KS 14, IA 14, MI 13, OH 13, NE 9, MO 8.
- Examples of stations: Forts Riley, Hays, Larned, Leavenworth, Scott; Lawrence, Topeka, Manhattan; Omaha, North Platte; Des Moines, Dubuque, Keokuk; Cincinnati, Columbus, Cleveland; Detroit, Grand Rapids, Lansing; St Louis, Kansas City, Columbia...
- Station-years with ≥150 of 183 Apr-Sep days observed (6 states):

| | 1870 | 1873 | 1876 | 1879 | 1882 | 1885 | 1888 | 1891 |
|---|---|---|---|---|---|---|---|---|
| any temperature (fixed-hour or max) | 26 | 31 | 31 | 37 | 31 | 30 | 33 | 42 |
| TMAX (daily max) | 2 | 3 | 5 | 20 | 20 | 30 | 33 | 42 |
| PRCP | 25 | 30 | 31 | 33 | 32 | 36 | 35 | 46 |

These are **daily** data. Fixed-hour (7-14-21h) temperatures can be turned into daily means and approximate degree days. The data end in 1892. Not all stations have been QC'd. MRCC asks users to fill in an optional contact form and to cite MRCC. The scanned images and the DSI-3297 versions are also linked from that page.

### 2.5 20th Century Reanalysis v3
- Download: https://downloads.psl.noaa.gov/Datasets/20thC_ReanV3/
  - Directories `Monthlies/2mSI-MO/`, `Monthlies/accumsSI-MO/`, `Dailies/2mSI/`, `Dailies/accumsSI/`, and 3-hourly `2mSI/`.
  - OPeNDAP: https://psl.noaa.gov/thredds/dodsC/Datasets/20thC_ReanV3/... (no login; the `.dds` request works).
- Monthly `air.2m.mon.mean.nc`: dimensions [2520 time][181 lat][360 lon], i.e. a **1° grid**, time running 1806-01 to 2015-12. File sizes:
  - air 339 MB
  - tmax 342 MB
  - tmin 343 MB
  - apcp 436 MB (`accumsSI-MO`)
- Daily files are per year: `tmax.2m.1880.nc` 51 MB, `tmin` 51 MB, `air.2m` 38 MB, `apcp.1880.nc` 33 MB. 3-hourly `air.2m.1880.nc` is 193 MB.
- It is an 80-member ensemble mean that assimilates **surface pressure only**. Its 2 m temperature and especially its precipitation over the 1870s Plains are model output, not observations. Useful for large-scale anomalies, not for county-level variation.
- PSL asks for acknowledgement. Data are public domain.

### 2.6 Paleo drought (NOAA NCEI paleo)
Base directory: https://www.ncei.noaa.gov/pub/data/paleo/drought/

- **LBDA v3** (2026-02-25), `LBDP-v3/LBDA-v3.nc` (89.5 MB). Landing page: https://www.ncei.noaa.gov/access/paleo-search/study/22454 (DOI 10.25921/7xm8-jn36).
  - JJA PMDI on a 0.5° grid, CONUS, years 0-2025.
  - **Tree-ring reconstruction up to 1899 and NClimGrid instrumental from 1900.** The blend point moved from 1979 (in v2) to 1900.
- **LBDA v1 (Cook et al. 2010)**, `LBDA2010/`: `LBDA_PMDI_JJA_Recons.txt` (183 MB), `LBDA_PMDI_Instrumental_data.txt` (176 MB), `nada_hd2.nc` (859 MB), `nada_hd2_cl.nc` (525 MB). Study 19119, years 0-2005.
- **LBDP v2 (2017)**: `lbda-v2_kddm_pmdi_2017.nc` (44.6 MB). There is also `nclimgrid_pmdi-2017.nc` at 4.9 GB.
- **Climate-division LBDP**: `CDiv-LBDP-PMDI-v1.0.txt` (11 MB) and `CDiv-LBDP-Recalib-JJA-PMDI-2015.txt` (11.5 MB). Record format is `SSDD08YYYY value`, using NCDC state and division codes. Kansas has values for years 0-1978. I found no readme for these files in the directory.
- **NADA v2a (Cook et al. 2008)**, `NAmericanDroughtAtlas.v2/`: `NADAv2a.txt` (4.6 MB), `NADAv2-2008.nc` (5.0 MB). JJA PDSI at 286 grid points (2.5° grid), years 0-2006, calibrated 1928-1978. Study 6319. This is **not** 0.5°; the 0.5° product is the LBDA.
- **NASPA (Stahle et al. 2020, J. Climate 33:3173)**: https://www.ncei.noaa.gov/pub/data/paleo/treering/reconstructions/northamerica/NASPA/ (study 29372, DOI 10.25921/phr4-1961).
  - 0.5° grid. Cool season = Dec-Apr precip (439 chronologies). Warm season = **May-Jul** precip (547 chronologies). Both as total precipitation and SPI.
  - Files: `NASPA_WARM_TOTALPRECIP.nc` (198 MB) and similar, txt versions 93-137 MB, and GPCC instrumental targets at 16 MB each.
  - Calibration 1928-1978, verification 1901-1927.
- Also present but not examined: `cook2020-erda/` (ERDA, 12 MB nc) and `pdsi2004/`.

### 2.7 CRU TS
- Current version **4.10** (1901-2025, 0.5°, monthly). Page: https://crudata.uea.ac.uk/cru/data/hrg/cru_ts_4.10/
- Direct download with **no login**, e.g. `.../cruts.2604091129.v4.10/tmx/cru_ts4.10.1901.1910.tmx.dat.nc.gz`. A HEAD request on the `.dat.gz` version returned 200 (13.3 MB). The page asks users to prefer CEDA.
- CEDA `https://dap.ceda.ac.uk/badc/cru/data/cru_ts/` holds up to 4.09 and was openly downloadable in my test (HTTP 200, no login).
- **Licence: Open Database License (ODbL) plus Database Contents License**, i.e. attribution and share-alike. It is not the OGL. Attribution: "Climatic Research Unit, University of East Anglia".
- Starts in 1901, so it covers only the second half of our period. It is coarse and uses few stations in early years.

### 2.8 Others
- **Berkeley Earth** (https://berkeleyearth.org/data/):
  - Monthly 1° gridded TMAX (158 MB), TMIN (159 MB) and TAVG (199 MB). The TMAX global series starts in 1850.
  - **Daily 1° gridded TAVG/TMAX/TMIN, one file per decade from 1880** (e.g. `Complete_TMAX_Daily_LatLong1_1880.nc`, 199 MB, HDF5/NetCDF4).
  - Licence **CC BY-NC 4.0** (non-commercial).
- **Livneh** (PSL copy, https://downloads.psl.noaa.gov/Datasets/livneh/metvars/): daily 1/16°, prec 1915-2011, tmax/tmin to 2018. Covers only 1915-1920 of our period.
- **Daymet**: 1980 onward (1 km daily). The ORNL page lists "Years Available: 1980". Not usable.
- **nClimGrid-Daily**: 1951 onward. Not usable.
- **nClimGrid-monthly** (the grid behind nClimDiv): 1895 onward, 5 km. https://www.ncei.noaa.gov/data/nclimgrid-monthly/access/ — `nclimgrid_tmax.nc` 1.53 GB, `tmin` 1.62 GB, `prcp` 1.80 GB, `tavg` 1.53 GB.
- **Schlenker-Roberts**: daily PRISM-interpolated 2.5-mile grid, 1950 onward (per their papers). I could not confirm a current download page in this check. In any case it **does not cover 1870-1920**.
- **NCEI "Pre-Weather Bureau Observation Networks"** (catalog C01085: Army forts c.1820-1871, Signal Service 1871-1892, Smithsonian 1848-1875; images digitised by CDMP). This is the same material as MRCC FORTS / DSI-3297.

## 3. Recommended construction

**1895-1920 (main sample)**
- Use the **nClimDiv county** files:
  - tmax/tmin/tavg/pcp
  - county **PDSI/PMDI/Z-index** directly
- Map them to historical county boundaries using the area weights in NHGIS boundary files.
- For degree days, take **PRISM 4 km monthly tmin/tmax** (or nClimGrid 5 km) and apply a Thom / Schlenker-Roberts-style monthly-to-degree-day approximation, with sinusoidal within-month variance calibrated on post-1981 PRISM daily data.
- Alternatively, compute degree days directly from **GHCN-D daily** stations (574-680 with tmax+tmin active in our states in 1900-1920), interpolated to counties (IDW or kriging of anomalies on PRISM climatology).
- Robustness options:
  - Berkeley Earth daily 1° (1880 onward) as a check on the daily distribution.
  - CRU TS (1901 onward) and Livneh (1915 onward).

**1870-1894 (thin network)**
- No gridded county product exists. Build station-based estimates:
  1. **Daily**: MRCC FORTS (25-46 stations per year in the 6 states, to 1892) plus the few GHCN-D long series. From 1891-93 GHCN-D/COOP takes over (35 stations by 1890, ~650 by 1900).
  2. **Monthly**: GHCN-M v4 TAVG (40 stations in 1870, 149 in 1890, but TAVG only) and GHCNm v4 PRCP / USHCN raw PRCP (17 in 1870, 71 in 1890 with full seasons).
  3. Interpolate monthly **anomalies** relative to 1895-1920 PRISM/nClimGrid climatology, then convert to degree days with the same monthly-to-degree-day mapping used for 1895 onward. This keeps the two periods consistent; also run that method on 1895-1920 to check that the two series join smoothly.
- **Drought**: use **LBDA v3 0.5° JJA PMDI** (tree-ring up to 1899, so it is a consistent proxy across the 1895 seam if you use the reconstruction throughout) and **NASPA May-Jul precipitation** (0.5°) as an independent proxy check of station-based precipitation in the 1870s-80s. Expect county identification at only 0.5° level and higher noise for MI/OH.
- **20CRv3** (1° daily, 1806 onward) is a large-scale consistency check only. Its precipitation is not reliable at county level.
- **Breaks to watch**: the station network jumps in 1891-1895; the nClimDiv/PRISM interpolation regime starts in 1895; fixed-hour versus max/min observations differ before 1880. Include period-specific fixed effects and report measurement-error-robust specifications.

Sources: [MRCC FORTS](https://mrcc.purdue.edu/FORTS), [NCEI Pre-Weather Bureau Networks](https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/gov.noaa.ncdc:C01085/html), [Livneh/PSL daily table](https://psl.noaa.gov/data/gridded/tables/daily.html), [nClimGrid-Daily metadata](https://www.ncei.noaa.gov/metadata/geoportal/rest/metadata/item/gov.noaa.ncdc:C01589/html), [Daymet guide](https://daac.ornl.gov/DAYMET/guides/Daymet_Daily_V4R1.html).
