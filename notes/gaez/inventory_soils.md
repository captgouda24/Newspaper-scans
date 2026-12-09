# Source inventory: land quality / crop suitability and historical county boundaries
States: KS, NE, IA, OH, MI, MO. Period: 1870-1920. Checked 2026-12-09. Every item below was checked by a live request (HTTP request, small download or API query) unless it is marked "not verified".

## Coverage table

| # | Source | Coverage | Resolution | Key variables | Access | Licence | Size (total / our 6 states) | Format |
|---|---|---|---|---|---|---|---|---|
| 1a | NRCS gSSURGO state geodatabases | All US states; SSURGO survey areas | 10 m raster (MURASTER_10m) + MUPOLYGON vector | Valu1: nccpi3all/corn/soy/sg/cot, rootznaws, rootznemc, aws0_100/0_150/..., soc*, droughty; full SSURGO tables (muaggatt with LCC `niccdcd`, slope, etc.; cointerp; cocropyld) | Direct public download from NRCS Box, **no login** (tested) | US Government work (public domain) | State folder 24.1 GB; KS 505 MB, NE 641 MB, IA 1,176 MB, OH 710 MB, MO 700 MB, MI 674 MB (7z) = **4.4 GB** | ESRI File GDB in .7z |
| 1b | gSSURGO CONUS | CONUS | 10 m | as above | Box, no login | public domain | 17.7 GB (.7z) | FGDB |
| 1c | SQLite SSURGO (GeoPackage) by state | US | vector + muraster GeoTIFF | full SSURGO | Box, no login | public domain | KS 833 MB, NE 1,199, IA 2,159, OH 1,330, MO 1,262, MI 1,173 MB (=7.96 GB) | GeoPackage .7z |
| 1d | gNATSGO | US (SSURGO + STATSGO2 + RSS gap fill) | 30 m raster | same tables (GeoPackage) | Box, no login | public domain | CONUS GeoPackage 7.75 GB (`gNATSGO_10_01_2026.7z`); CONUS 30 m rasters 3.6 GB + CSV tables 1.9 GB; per-state only for 23 states (none of our 6 except MI 453 MB) | GeoPackage / GeoTIFF / CSV |
| 1e | STATSGO2 (US General Soil Map) | US | 1:250,000 vector | generalized map units + tables | Box, no login | public domain | CONUS 446 MB; KS 10.1, NE 10.2, IA 10.6, OH 8.0, MI 10.1, MO 26.5 MB (2016 vintage) | shapefile + Access mdb/txt |
| 1f | **Soil Data Access (SDA)** | All SSURGO | map unit / component | Any SSURGO table incl. cointerp NCCPI 3.0 (+ corn/soy/small-grain/cotton submodels), muaggatt (LCC, slope, AWS), cocropyld; server-side spatial clip | **REST POST, no login, no key** (tested) | public domain | n/a (query) | JSON / XML |
| 2 | FAO GAEZ v4 | Global | 5 arc-min (~9 km); some land-resource layers 30 arc-sec | Theme 2 (res02) agro-climatic potential yield; Theme 4 (res05) suitability index (sx*), suitability class (si*), attainable yield; for **maize, wheat, oat** (all present), rainfed/irrigated, low/high input, historical 1961-1990, 1971-2000, 1981-2010 (CRU TS 3.2) | Direct public download (S3 `data.gaezdev.aws.fao.org`, Google bucket `gaez-v4-data`), **no login** | CC BY-NC-SA 3.0 IGO (stated in GAEZ v4 Model Documentation) | 0.5-3 MB per global layer GeoTIFF | GeoTIFF (EPSG:4326) |
| 3 | HWSD v2.0 (v2.01) / v2.2 | Global | 30 arc-sec (~1 km) | soil mapping units + WISE30sec attributes, 7 depth layers | Direct S3 download, no login | CC BY-NC-SA (IIASA repository) | raster 22 MB zip; database 97 MB mdb (9 MB zip) | GeoTIFF/BIL + Access mdb |
| 4a | GMTED2010 | Global (56S-84N) | 7.5" (~225 m), 15", 30" | mean/median/min/max/stdev/breakline elevation | Direct HTTPS (USGS EROS edcintl), no login | USGS public domain | 7.5" tiles 277 MB each, 2 tiles cover the 6 states (30N120W, 30N090W); 30" tiles 17 MB each; global 30" mean zip 277 MB | GeoTIFF / ESRI grid |
| 4b | USGS 3DEP 1 arc-sec | US | ~30 m | elevation | TNM API / S3, no login | public domain | ~50-58 MB per 1x1 deg tile; ~100-130 tiles for the 6 states (~6 GB) | GeoTIFF |
| 4c | NOAA ETOPO 2022 | Global | 15"/30"/60" | elevation | NOAA THREDDS, no login | public domain | not verified | NetCDF/GeoTIFF |
| 5a | Newberry AHCB | All states, 1634-2000 | Vector; daily boundary versions | NAME, ID, FIPS, VERSION, START_DATE, END_DATE, CHANGE, CITATION, AREA_SQMI, CNTY_TYPE | Direct download, **no login** (tested for all 6) | "reused for any lawful purpose, commercial or non-commercial, without licensing or permission fees" (old CC BY-NC-SA in zip "can be ignored") | KS 2.1, NE 4.4, IA 3.2, OH 9.3, MI 32.1, MO 13.4 MB (zips) | Shapefile (NAD83, EPSG:4269) + chronology text |
| 5b | NHGIS county shapefiles | US decennial 1790-2020 | Vector | GISJOIN, decennial county boundaries (2000 TIGER/Line+ basis) | **Free IPUMS account required**; API needs key (401 without) | No redistribution without permission; citation required | not checked | Shapefile |
| 5c | Eckert-Gvirtz-Liang-Peters (EGLP) crosswalk | US counties 1790-2000 to 2010 counties (and 1990 counties / 1990 CZ) | County-pair area shares | weight (area), weight_livable, weight_population, area | Direct public CSV on GitHub raw, no login | No LICENSE file in repo (raw/LICENSE returns 404) -> cite; ask authors before redistributing | 53 MB CSV (2010 version) | CSV / Stata |
| 6a | Hornbeck (2012 AER) Dust Bowl erosion | 779 Plains counties (1910 boundaries), incl. KS, NE, IA | County | SCS 1930s cumulative erosion shares | Harvard Dataverse, no login (openICPSR copy needs login) | CC0 (Dataverse) | 79 MB .rar | Stata + GIS |
| 6b | SSURGO land capability class | US | map unit | `niccdcd` (non-irrigated LCC, dominant condition), `niccdcdpct`, `nirrcapcl` etc. | via SDA or gSSURGO | public domain | in 1a/1f | |

---

## 1. NRCS gSSURGO / gNATSGO / STATSGO2 / SDA

### Download location (verified)
- Main NRCS Box share: https://nrcs.app.box.com/v/soils (public shared folder; `allowFolderDownload: true`, `itemDownload: true`). The NRCS web pages (www.nrcs.usda.gov/resources/data-and-reports/...gssurgo...) returned HTTP 403 to our client, but the Data Catalog and the Geospatial Data Gateway (https://gdg.sc.egov.usda.gov/) point to Box (`https://nrcs.app.box.com/v/gateway`).
- Folder layout as of 2026-12-09:
  - `SSURGO/gSSURGO (File Geodatabases)/State/` -> `gSSURGO_KS.7z` (504.7 MB), `gSSURGO_NE.7z` (640.5 MB), `gSSURGO_IA.7z` (1,175.6 MB), `gSSURGO_OH.7z` (710.4 MB), `gSSURGO_MO.7z` (700.1 MB), `gSSURGO_MI.7z` (674.1 MB). Total for the 6 states: about 4.4 GB compressed.
  - `SSURGO/gSSURGO (File Geodatabases)/US/gSSURGO_CONUS.7z` (17.7 GB).
  - `SSURGO/SQLite SSURGO (Geopackages)/States/SQLite_SSURGO_<ST>.7z` (0.8-2.2 GB each; readme says published 2026-10-01).
  - `gNATSGO/Geopackages/US/gNATSGO_10_01_2026.7z` (7.75 GB); `gNATSGO/Open Formatted Files/US/gnatsgo_rasters_30m_US_2027.7z` (3.6 GB) and `gnatsgo_tabular_US_2027.7z` (1.9 GB, CSV); the gNATSGO per-state folder currently holds only 23 states (MI 453 MB is the only one of ours).
  - `STATSGO/U.S. General Soil Map (STATSGO2) by State/wss_gsmsoil_<ST>_[2016-10-13].zip` (8-27 MB).
- Direct file download URL pattern, **no login** (tested: 206 range response and the full 10 MB STATSGO KS zip; the 2.6 MB gSSURGO_DC.7z was downloaded and opened):
  `https://nrcs.app.box.com/index.php?rm=box_download_shared_file&vanity_name=soils&file_id=f_<FILE_ID>`
  File IDs: gSSURGO_KS 2550649187674, NE 2495831862960, IA 2550637909501, OH 2495835707698, MO 2495825970875, MI 2495820374154. (A Box folder listing can be read from the `Box.postStreamData` JSON in `https://nrcs.app.box.com/v/soils/folder/<id>`.)
- Contents check (gSSURGO_DC.gdb, read with GDAL/pyogrio): all SSURGO tables plus `MUPOLYGON`, `SAPOLYGON`, raster `MURASTER_10m`, `Valu1`, `DominantComponent`. Valu1 columns include `nccpi3corn, nccpi3soy, nccpi3cot, nccpi3sg, nccpi3all, rootznaws, rootznemc, droughty, pctearthmc, aws0_5 ... aws0_999, soc0_5 ... soc0_999, tk*`, `mukey`. Rasters in a File GDB need GDAL >= 3.7 (OpenFileGDB raster read). If that is a problem, use the SQLite/GeoPackage set, which ships GeoTIFF `muraster` files.
- Licence: USDA-NRCS data, US federal government work (public domain); redistribution is fine, with citation.

### Soil Data Access (SDA): tested, no login
- Endpoint: `POST https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest`, body `{"query": "<T-SQL>", "format": "JSON+COLUMNNAME"}`. No key or account is needed.
- **`valu1` is NOT exposed in SDA** ("Invalid object name 'valu1'"), and `INFORMATION_SCHEMA` is blocked. NCCPI is available from `cointerp`:
  - `mrulename = 'NCCPI - National Commodity Crop Productivity Index (Ver 3.0)'`, `ruledepth = 0` gives the overall NCCPI (`interphr`, range 0-1) per component.
  - Submodel rows (same mrulename): `NCCPI - NCCPI Corn Submodel (I)`, `... Soybeans Submodel (I)`, `... Small Grains Submodel (II)`, `... Cotton Submodel (II)`.
- Other useful SDA fields tested: `legend.areasymbol/areaname`, `mapunit.mukey/muname/muacres`, `muaggatt.niccdcd` (non-irrigated land capability class), `aws0150wta`, `slopegraddcp`; `cocropyld.nonirryield_r` (Corn, Oats, Winter wheat, Soybeans), though coverage is uneven: Iowa reports corn yields in only 53 of 99 areas, and Kansas has oats in only 19 of 105.
- Survey areas vs counties: survey areas KS 105, NE 93, IA 99, OH 88, MI 82, MO 114 (saverest Aug-Sep 2026). They are almost all single counties. The exceptions are MO189 (St. Louis County + City), MI600 (Lake + Wexford), MI614 (Benzie + Manistee), MI606 (Isle Royale NP), and NE033 (Cheyenne).
- **County-level NCCPI query (tested, 2.8 s for all 6 states, 581 areas x 5 rules):**
  ```sql
  SELECT l.areasymbol, l.areaname, ci.rulename,
         SUM(m.muacres*c.comppct_r/100.0*ci.interphr)/NULLIF(SUM(m.muacres*c.comppct_r/100.0),0) AS wmean,
         SUM(m.muacres*c.comppct_r/100.0) AS acres_rated
  FROM legend l JOIN mapunit m ON m.lkey=l.lkey JOIN component c ON c.mukey=m.mukey
       JOIN cointerp ci ON ci.cokey=c.cokey
  WHERE LEFT(l.areasymbol,2) IN ('KS','NE','IA','OH','MI','MO')
    AND ci.mrulename='NCCPI - National Commodity Crop Productivity Index (Ver 3.0)'
    AND (ci.ruledepth=0 OR ci.rulename LIKE '%Submodel%') AND ci.interphr IS NOT NULL
  GROUP BY l.areasymbol, l.areaname, ci.rulename
  ```
  Example output: Douglas Co. KS (KS045) NCCPI 0.543, corn 0.514, small grains 0.498. Story Co. IA (IA169) NCCPI 0.784. Result saved as `/tmp/claude-0/s/788535856846/scratchpad/county_nccpi_sda_modern.csv` (modern survey-area = modern-county means, 2,905 rows).
- Map-unit-level NCCPI for a whole state works too: MI gives 10,258 mukeys in 1.6 s. It can be joined to any mukey raster.
- Server-side spatial clip works: macros `~DeclareGeometry(@aoi)~`, `~DeclareIdGeomTable(@k)~`, `~GetClippedMapunits(@aoi,polygon,geo,@k)~` with a WKT polygon return mukey plus clipped geometry. A test on a 9x9 km box gave mukey areas in under 1 s. In principle this can intersect AHCB historical-county polygons directly on the server, but large complex polygons will probably hit SDA size/time limits (not tested at county scale). Treat it as a fallback.
- Caveat: Valu1's `nccpi3all` is NRCS's own component-weighted aggregation. Its handling of non-rated or miscellaneous components may differ slightly from the SDA query above, so validate on a few counties if both are used.
- Land capability class shares (area with LCC 1-2, all SSURGO): IA 55%, OH 48%, KS 39%, NE 25%, MI 24%, MO 18%.

### Pre-aggregated county NCCPI
No official county-level NCCPI table was found. The NRCS NCCPI User Guide (https://www.nrcs.usda.gov/sites/default/files/2023-01/NCCPI-User-Guide.pdf) describes the index, and WVU (https://geospatial.wvu.edu/detailed-soil-atlas/nccpi) has state maps. The SDA query above is the de facto county table, but only for modern counties.

## 2. FAO GAEZ v4
- Portal: https://gaez.fao.org/ (ArcGIS Hub). The bulk repository page https://gaez-v4-data.fao.org/data/ is backed by the public Google bucket `gaez-v4-data` (listing: `https://storage.googleapis.com/storage/v1/b/gaez-v4-data/o?prefix=data/&delimiter=/` with prefixes LR, res01, res02, res05, res06, res07, summary-tables, documentation). The image-service catalogue `https://gaez-services.fao.org/server/rest/services/res05/ImageServer/query?...` returns a `download_url` per layer (S3 `https://s3.eu-west-1.amazonaws.com/data.gaezdev.aws.fao.org/...`). The S3 bucket cannot be listed (AccessDenied), but individual files download without login (tested).
- **Oat is in v4.** Crop codes in res05 are `mze`, `whe`, `oat`; in res02 they are `maiz`, `whea`, `oats`.
- Historical baseline: model `CRUTS32`, periods 1961-1990 (`6190`), 1971-2000 (`7100`), 1981-2010 (`8110`); input level H/L. Examples:
  - Suitability index, rainfed low input, all land: `.../res05/CRUTS32/Hist/8110L/sxLr_mze.tif` (and `_whe`, `_oat`). Rainfed = `r`. `a/g/s` are other water-supply variants (irrigated, gravity, sprinkler).
  - Suitability class: `siLr_oat.tif`. Attainable yield: `yl*`/`yx*` layers in the same folders. 646 tifs in `res05/CRUTS32/Hist/8110L/`.
  - Agro-climatic potential yield (res02): `.../res02/CRUTS32/Hist/8110H/maiz200b_yld.tif` (rain-fed), `whea200b_yld.tif`, `oats200b_yld.tif` (kg DW/ha). The 1981-2010 high-input set was checked; 6190/7100 and L also exist.
- Tested files: `sxLr_mze.tif` is 4320x2160, 0.08333 deg (5 arc-min), int16, EPSG:4326, 3.1 MB. Over 39-40N, 95-96W, values range 5,033-9,715 (0-10000 scale).
- Licence: the GAEZ v4 Model Documentation (https://www.fao.org/3/cb4744en/cb4744en.pdf) states CC BY-NC-SA 3.0 IGO. The data portal itself shows no separate data licence (only FAO "Terms and Conditions"). The ArcGIS items have an empty `licenseInfo`.
- Note: GAEZ uses modern (1961-2010) climate and HWSD soils; at 5' it gives about 10-25 cells per county. It is suitable as a crop-specific agro-climatic control, and is coarser than SSURGO.

## 3. HWSD v2.0 / v2.01 / v2.2
- Files (HEAD checked, public, no login): `https://s3.eu-west-1.amazonaws.com/data.gaezdev.aws.fao.org/HWSD/HWSD2_RASTER.zip` (22.4 MB, 2023-09), `HWSD2.mdb` (97.3 MB), `HWSD2_DB.zip` (9.3 MB). (`HWSD2_SQLITE.zip` returns 403.)
- Resolution 30 arc-sec (~1 km); 7 depth layers (0-20 ... 150-200 cm).
- Licence: IIASA repository (https://pure.iiasa.ac.at/18595/) says "Available under License Creative Commons Attribution Non-commercial Share Alike". FAO catalogue entries of HWSD-derived layers say CC BY-NC-SA 4.0.
- An HWSD v2.2 was announced 03/11/2026 (https://www.fao.org/agroinformatics/training-and-resources/data-sets/data-set-detail/new-version-of-the-harmonized-world-soil-database/en; built for GAEZ v5). Its download link and licence were not verified.
- For the US, HWSD soil units come from STATSGO-level data, so they add little beyond gSSURGO. Use HWSD only for comparability with GAEZ or international work.

## 4. Elevation / slope
- **Recommended lightweight option: GMTED2010 7.5" mean, 2 tiles** (public, no login):
  `https://edcintl.cr.usgs.gov/downloads/sciweb1/shared/topo/downloads/GMTED/Global_tiles_GMTED/075darcsec/mea/W120/30N120W_20101117_gmted_mea075.tif` (276.7 MB) and `.../W090/30N090W_20101117_gmted_mea075.tif` (276.7 MB). Together they cover 30-50N, 120-60W, which includes all 6 states. The 30" versions (`300darcsec/mea/...mea300.tif`) are 17.3 MB per tile. The global zips are `Grid_ZipFiles/mn30_grd.zip` (277 MB) and `mn75_grd.zip` (2.9 GB). For county slope, compute slope from the 7.5" (~225 m) DEM in an equal-area/UTM projection; it underestimates local slope but works for ranking counties.
- Alternative that needs no DEM: SSURGO slope (`muaggatt.slopegraddcp` dominant-component slope %, `slopegradwta` weighted average), available in SDA and gSSURGO. This is the most practical county-mean slope measure.
- USGS 3DEP 1 arc-sec: TNM API (`https://tnmaccess.nationalmap.gov/api/v1/products?datasets=National%20Elevation%20Dataset%20(NED)%201%20arc-second&bbox=-102.1,36.9,-80.5,48.3`) lists 1,141 products for the 6-state bbox, including historical duplicates. Current tiles are about 50-58 MB each (e.g. `https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1/TIFF/current/n40w096/USGS_1_n40w096.tif`, 54 MB), for roughly 6 GB total. This is overkill for county means.
- ETOPO 2022 (NOAA THREDDS) responds (HTTP 200); its size was not verified.

## 5. Historical county boundaries
### Newberry AHCB
- Site: https://publications.newberry.org/ahcb/ (digital.newberry.org redirects there). Downloads page: https://publications.newberry.org/ahcb/download.
- State zips, all downloaded **without login** (HTTP 200): `https://publications.newberry.org/ahcb/downloads/gis/{KS,NE,IA,OH,MI,MO}_AtlasHCB.zip`, sized 2.1 / 4.4 / 3.2 / 9.3 / 32.1 / 13.4 MB (total about 64 MB). There is also a US-wide `US_AtlasHCB_StateTerr.zip` (100 MB full detail; generalized versions 53/14/2/0.6 MB).
- Contents: `<ST>_Historical_Counties.shp` (NAD83, EPSG:4269), with fields NAME, ID, STATE, FIPS, VERSION, START_DATE, END_DATE, CHANGE, CITATION, START_N, END_N, AREA_SQMI, DATASET, CNTY_TYPE, FULL_NAME. The zips also hold the comprehensive database txt, chronologies and metadata. The shapefiles include polygons of predecessor or neighbouring jurisdictions (for example, the KS file contains Missouri Territory-era units), so filter on STATE.
- Counties in existence on 1 June of each census year (filtered on own STATE):

  | | 1870 | 1880 | 1890 | 1900 | 1910 | 1920 | versions starting 1870-1920 |
  |---|---|---|---|---|---|---|---|
  | IA | 100 | 99 | 99 | 99 | 99 | 99 | 6 |
  | KS | 80 | 104 | 106 | 105 | 105 | 105 | 119 |
  | MI | 77 | 80 | 84 | 83 | 84 | 84 | 55 |
  | MO | 114 | 115 | 115 | 115 | 115 | 115 | 31 |
  | NE | 51 | 71 | 91 | 91 | 94 | 93 | 125 |
  | OH | 88 | 88 | 88 | 88 | 88 | 88 | 6 |

  KS and NE change heavily. IA and OH are essentially stable after 1870.
- Licence (downloads page): "readily available to download to be consulted, reviewed, and reused for any lawful purpose, commercial or non-commercial, without licensing or permission fees to the library. ... some files may contain the original, out-of-date copyright license; these can be ignored." Cite the Newberry Library AHCB.

### NHGIS
- Decennial county shapefiles 1790-2020 at https://www.nhgis.org. These need a **free IPUMS account**. The IPUMS API (`https://api.ipums.org/...`) returns 401 "Authorization field missing" without a key. Terms: "You will not redistribute the data without permission". Citation is required. Not downloaded here.

### Crosswalks
- **EGLP (Eckert, Gvirtz, Liang, Peters)**, NBER WP 26770 (2020; README cites a Nov 2026 revision). Landing page https://www.fpeckert.me/eglp/; repository https://github.com/liang-jack-a/EGLP_Crosswalk.
  - Public CSV, no login: `https://raw.githubusercontent.com/liang-jack-a/EGLP_Crosswalk/master/Crosswalks/county_crosswalk_endyr_2010.csv` (53.4 MB, 341,110 rows) and `.../cz_crosswalk.csv`. There is also a version to 1990 counties.
  - Columns: Year, NHGISST, NHGISCTY, GISJOIN, STATENAM, NHGISNAM, ICPSRST, ICPSRCTY, area_base, NHGISST_2010, NHGISCTY_2010, ..., GISJOIN_2010, FIPS_2010, area, weight, weight_livable, weight_population.
  - Built on NHGIS 2000-TIGER-basis decennial county maps (NHGIS release DOI 10.18128/D050.V14.0), not on AHCB. Number of historical counties for our states (Year x state): KS 80/104/106/105/105/105, NE 54/70/91/90/92/93, MI 77/78/84/83/83/83, IA 99, OH 88, MO 114-115 (1870-1920).
  - Direction: historical to 2010. The `area` column (m² of overlap) lets you invert it: a historical county's area-weighted mean of a modern-county variable = Σ area·x_modern / Σ area.
  - No LICENSE file (404); cite the paper.
- **Ferrara, Testa, Zhou (NBER w32206)**: area- and population-based crosswalks 1790-2020, replication files at https://doi.org/10.3886/E150101 (openICPSR, login required). Not checked further.
- **Hornbeck (2010) method**: overlay each later county map onto a base-year map (Hornbeck uses 1910) and reweight data by area shares. This can be implemented with AHCB snapshots (see route below).

## 6. Historical productivity measures
- Hornbeck 2012 AER "The Enduring Impact of the American Dust Bowl" replication: Harvard Dataverse doi:10.7910/DVN/CLRPAV, **CC0**, public. Files are `AER_2009_1347_Data_Code.rar` (79 MB) and the paper PDF. Also on openICPSR 112528 (download needs login). The paper says erosion comes from the SCS cumulative erosion map ("based on the 1934 Reconnaissance Erosion Survey"), traced and merged with county borders. The sample is 779 Plains counties at 1910 boundaries and includes IA (paper: "robust to excluding Iowa and Minnesota"), KS and NE. Not OH or MI.
- Marbut 1935 *Atlas of American Agriculture, Part III: Soils of the United States*: only scans were found (Internet Archive, David Rumsey/UNL, Old Maps Online). No GIS version was found.
- Land capability class from SSURGO: `muaggatt.niccdcd` / `niccdcdpct` (non-irrigated LCC dominant condition) via SDA or gSSURGO. Tested above.
- Iowa CSR2 is also in `cointerp` (Iowa only, not checked in detail).

---

## Recommended processing route

### A. County NCCPI on historical boundaries (preferred, exact)
1. Download the 6 gSSURGO state 7z files from Box (4.4 GB). Alternatively use the CONUS gNATSGO 30 m raster (3.6 GB) plus SDA mukey-level NCCPI; this is lighter if 30 m is acceptable.
2. Read `MURASTER_10m` (GDAL >= 3.7) and `Valu1`. Build the value rasters `nccpi3all`, `nccpi3corn`, `nccpi3sg`, `nccpi3soy`, `rootznaws` by mukey lookup. Optionally aggregate to 30-90 m first; mode or mean resampling of values, not mukeys, is negligible for county means.
3. Build census-year snapshots from AHCB (counties with START_DATE <= 1 June Y <= END_DATE, filtered on own STATE) for 1870, 1880, ..., 1920. Reproject to EPSG:5070 (the gSSURGO CRS).
4. Run zonal statistics (exactextract or rasterstats) for each county-year: mean NCCPI, share of NCCPI > 0.6, LCC 1-2 share, slope (SSURGO `slopegraddcp`, or GMTED-derived), mean elevation (GMTED 7.5"), and GAEZ maize/wheat/oat suitability (5', area-weighted using exactextract coverage fractions).
5. Keep AHCB ID + census year as the key. Link to census data via names/FIPS. To link to NHGIS-based data, match on GISJOIN through the EGLP crosswalk (NHGIS name plus state).

### B. Fast approximation without GIS downloads
1. Use the SDA query (above, no login) to get modern-county NCCPI for all 6 states in seconds (done: `/tmp/claude-0/s/788535856846/scratchpad/county_nccpi_sda_modern.csv`).
2. Map to historical counties with the EGLP 2010 crosswalk: x_hist = Σ_j area_ij · x_j / Σ_j area_ij, with modern j matched via `FIPS_2010` = state FIPS + areasymbol digits. Combined survey areas (MO189, MI600, MI614) need splitting or a shared value.
3. Caveat: this assumes soils are uniform within the modern county, which matters most where historical counties split modern ones. That is mainly KS/NE frontier counties pre-1890 and MI; IA, OH and MO are nearly unaffected.

### C. Boundary handling for a panel
- For a fixed-geography panel 1870-1920, either (i) use time-varying AHCB polygons and compute soil measures per county-year (soil is time-invariant, so this is just zonal stats on each snapshot), or (ii) follow Hornbeck (2010): choose base year 1920 (or 1910), compute area-overlap shares between each census-year AHCB snapshot and the base map, and reaggregate census counts. Use `weight_livable` from EGLP if mapping to modern counties.
