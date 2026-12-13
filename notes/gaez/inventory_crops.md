# Source inventory: county crop data, KS / NE / IA / OH / MI / MO, 1870-1920

Compiled 2026-12-09. Everything below was checked against live pages, catalog APIs or small test downloads, unless it is marked **unverified**. All test downloads have been deleted.

How access was checked:
- **HathiTrust** holdings come from the catalog API (`catalog.hathitrust.org/api/volumes/brief/recordnumber/<id>.json`), which works without a login.
- **HathiTrust page viewer and search**: `babel.hathitrust.org` and the catalog search pages return a Cloudflare challenge (HTTP 403) to scripted access, so they can only be read in a browser.
- **ICPSR and openICPSR** pages also returned 403 to automated fetches. Their access terms below come from library catalog records and ICPSR help pages.
- **Internet Archive (IA)** works with scripts: the `advancedsearch` and `metadata` APIs and the `_djvu.txt` OCR files all download without a key.

---

## 1. Coverage table (summary)

| # | Source | Years | Geography | Crops / variables | Resolution | Access | Licence | Format / size | Extraction effort |
|---|---|---|---|---|---|---|---|---|---|
| A | Haines, Fishback & Rhode, ICPSR 35206 (US Agriculture Data 1840-2012) | Census years. Crops refer to the prior harvest: 1869, 1879, 1889, 1899, 1909, 1919 | All US counties | Bushels of wheat, corn and oats in every year. Acres too from 1879 on; the 1870 census has **no crop acreage** (spring and winter wheat are separate) | County, decennial | **ICPSR login required.** Catalog records say "freely available to ICPSR member institutions" | ICPSR terms, no redistribution | Stata `ag???co.dta`, plus delimited, SAS, SPSS and R. The delimited zip is about 1.1 GB | Very easy (already a panel) |
| B | NHGIS `1870_cAg`...`1920_cAg` | 1870-1920 censuses | US, states, counties | 11 / 18 / 62 / 66 / 128 / 139 tables. Source is ICPSR 2896 for 1840-1910 and Haines et al. for 1920 | County, decennial | **IPUMS account required.** The API also needs a key | "You will not redistribute the data without permission" | CSV extracts plus GIS boundaries | Easy |
| C | ICPSR 2896 (Haines, Historical Demographic, Economic & Social Data) | 1790-2002. Agriculture parts cover 1840-1900, 1910 and 1920 | US counties | As in A (A is built from it) | County | ICPSR login (free Researcher Passport). Public or member status **unverified** | ICPSR terms | ASCII, Stata etc. | Easy |
| D | ICPSR 4254 (Gutmann, Great Plains Agricultural Data 1870-1997) | Census years 1870-1997 | 12 Plains states incl. **KS, NE, IA** (not OH, MI, MO) | Selected census agriculture variables. Crop list **unverified** | County, decennial | ICPSR/DSDR login | ICPSR terms | One file per census year | Easy |
| E | Crossley et al., openICPSR 115795 (County-level crop area 1840-2017) | About every 10 years | US, on 2012 county boundaries | Proportional area for 18 crops. For 1840-1880, area is **imputed from production** using NASS yields | County, decennial | openICPSR needs a free login to download | CC BY 4.0 (per Google Dataset Search) | GIS / tabular | Easy, but derived data and no production |
| F | Census volumes (census.gov PDFs; NASS AgCensus archive) | 1870, 1880, 1890, 1900, 1910, 1920 | All counties | Acres and bushels by county (1870: bushels only) | County, decennial | **No login** | US government work, public domain | Scanned PDFs. 1920 vol. VI is 7 chapter PDFs of 17-28 MB; the full zip is 155 MB | Hard: OCR of tables. Only needed if A/B cannot be used |
| G | USDA NASS Quick Stats, state level (SURVEY) | **1866-**, annual | States | Corn and wheat acres and yield from 1866 confirmed for all six states. Oats very likely but not checked | State, annual | API key needed. The bulk file needs **no key** | Public domain | `qs.crops_YYYYMMDD.txt.gz`, about 1.14 GB | Very easy |
| H | USDA NASS Quick Stats, county level | Earliest county yields: **NE corn 1910**, **OH corn & wheat 1918** (gap 1925-26), **MO corn & wheat 1919**, **IA corn 1926**, **KS wheat 1926**, KS corn 1958, MI 1942 | Counties | Yield (plus acres and production) | County, annual | As G | Public domain | In the same bulk file | Very easy, but mostly after 1920 |
| I | Kansas State Board of Agriculture biennial / annual reports | 1872-1920+ (annual reports 1872-76, biennial from 1877-78) | KS counties (some township tables) | Acres, production and value for winter/spring wheat, corn, oats and others, **for each year** | County, **annual** | HathiTrust full view (77 of 85 items) and IA (3 volumes) | Public domain (pre-1929 state documents) | Scans. IA gives OCR text, hOCR and PDF | Medium-hard: the tables need layout-aware OCR |
| J | Ohio Secretary of State, Annual Report (agricultural statistics from township assessors) | 1853-1922+ almost every year; Hathi has 111 full-view items | OH counties (township detail in some years) | Wheat, corn and oats: acres, bushels and yield per acre, per year | County, **annual** | Hathi full view (record 011159784) and about 36 IA Google scans | Public domain | Scans + OCR | Medium-hard |
| K | Iowa: Year Book of Agriculture (1900-1929); state census 1885, 1895, 1905, 1915 | Yearbook 1900-1920 annual; census years | IA counties | Yearbook: county acreage, yield/acre and production for corn, oats, wheat and barley (assessor returns, e.g. 1910). Census: acres, bushels and value by county (e.g. 1914 in the 1915 census) | County, annual from 1900 | Hathi full view and IA (yearbook 1902-1922 on IA; census 1867-1915 on IA) | Public domain | Scans + OCR | Medium-hard |
| L | Michigan Secretary of State, "Annual report ... relating to farms and farm products" | 1878/79 to at least 1903/04 on Hathi; later volumes not checked | MI counties and townships (supervisors' returns) | Acres and yield of wheat, corn and oats | County/township, **annual** | Hathi full view (record 003111198, 88 items); Michigan Crop Report 1882-1921 (record 000554201) | Public domain | Scans + OCR | Medium-hard |
| M | Nebraska: Bureau of Labor & Industrial Statistics biennial reports; State Board of Agriculture | Bureau reports of about the 1890s-1900s (1903-04 verified); NASS county series from 1910 | NE counties | 1903-04 report: county acreage and average yield (production computable) for corn etc. The Board reports call crop statistics "guesswork" and have no systematic county tables (1904 checked) | County, annual (patchy) | IA has 2 Bureau volumes and some Board volumes; Hathi has Board reports 1886-1929 (record 100111617, 38 full view) | Public domain | Scans + OCR | Hard: gaps and patchy coverage |
| N | Missouri State Board of Agriculture annual reports / Missouri Year Book of Agriculture | 1865-1929 on Hathi. County tables **verified for 1908 and 1912**; earlier years not verified | MO counties | Acreage, average yield/acre and total product of corn, wheat and oats by county | County, annual (at least the 1900s) | Hathi full view (records 000532610, 011678849, 011678850) and IA (1903-1913, NYBG/BHL scans) | Public domain | Scans; the IA OCR of county names is poor | Medium-hard |

---

## 2. Decennial census county data (items 1-2)

### 2.1 Haines, Fishback & Rhode, ICPSR 35206
- **Study page:** https://www.icpsr.umich.edu/web/ICPSR/studies/35206 (V4, 2018-08-20, DOI 10.3886/ICPSR35206.v4).
- **Access:** library catalog records (Stanford SearchWorks https://searchworks.stanford.edu/view/13649531 and Yale https://search.library.yale.edu/catalog/14436287) say "freely available to ICPSR member institutions" and that individual login is needed to download. Downloads need an ICPSR Researcher Passport login. ICPSR policy pages: https://www.icpsr.umich.edu/sites/icpsr/posts/shared/what-is-researcher-passport and https://www.icpsr.umich.edu/sites/ICPSR/about/policies/non-member-data-access-policy. **This source needs credentials; I did not try to get around that.**
- **Documentation is public on NHGIS:** https://assets.nhgis.org/original-data/agriculture-census/NHGIS_Haines&al_AgCensusData_v3.pdf (1.6 MB). I downloaded it, read it and then deleted it. It shows:
  - **Format:** Stata county files `ag840co.dta` ... `ag920co.dta`, with FIPS codes and a `level` variable.
  - **1870 (DS01):** `swheat`, `wwheat`, `corn` and `oats` in bushels for the 1869 crop. **No crop acreage.**
  - **1880:** `wheatac`/`wheat`, `cornac`/`corn` and `oatsac`/`oats` (acres and bushels, 1879).
  - **1890:** the same variables for 1889.
  - **1900:** the same for 1899, plus Kafir corn.
  - **1910:** `cornac`, `corn`, `oatsac`, `oats`, `wheatac` and `wheat` for 1909, plus value variables.
  - **1920 DS01:** var147-152 give corn, oats and wheat acreage and bushels for 1919.
  - **Note:** crop output refers to the harvest year before the census.
- **Size:** about 1.1 GB for the delimited zip, according to https://github.com/rdinter/historical-ag-census. That repository contains parsing code only. It expects you to download the ICPSR zip, has no licence file and holds no 1870-1920 data.
- **Mirror search:** I found **no** openly downloadable mirror of the 1870-1920 county crop files. Places checked:
  - **Harvard Dataverse search API:** searches for "census of agriculture" 1880 and county/agricultur*/1870 turned up only ICPSR metadata records (ICPSR 2896, ICPSR 4254), which are not files.
  - **Zenodo API:** nothing relevant.
  - **GitHub web search:** `ag880co`/`ag900co` gave no hits. Search for "historical county agricultural census csv" found only `rdinter/historical-ag-census` (code only) and `taoprajjwal/historical_panel` (no agriculture, no data committed).
  - **openICPSR:** every openICPSR download needs a free login (FAQ https://www.openicpsr.org/openicpsr/faqs: a user is "required to log-on ... in order to download files"). Replication packages there do not count as "no login".
- **Leads I could not verify** (Harvard Dataverse, no login, but each over 50 MB so not downloaded):
  - Hornbeck, *Enduring Impact of the American Dust Bowl*: doi:10.7910/DVN/CLRPAV, one 79 MB `.rar`. The paper uses Plains counties and census years 1910-1997, so at most 1910 and 1920 for KS and NE.
  - Replication for *First Wave of Globalization and Electoral Populism*: doi:10.7910/DVN/RDQWTY, a 300 MB zip with county data 1870-1900 and a "county crop portfolio" index. It may contain county crop production.
  - *Trains, Trade, and Transformation*: doi:10.7910/DVN/PLKWUL. I listed its files. It redistributes NHGIS county extracts for 1860-1906, but the codebooks I fetched (1880 ds23, 1890 ds27, 1900 ds31) are population tables with **no crop tables**.

### 2.2 NHGIS
- **Datasets:** from https://www.nhgis.org/overview-nhgis-datasets:

  | Dataset | Tables |
  |---|---|
  | `1870_cAg` | 11 |
  | `1880_cAg` | 18 |
  | `1890_cAg` | 62 |
  | `1900_cAg` | 66 |
  | `1910_cAg` | 128 |
  | `1920_cAg` | 139 |

  Each is "Agriculture Data [US, States & Counties]".
- **Sources:** per https://www.nhgis.org/tabular-data-sources, ICPSR 2896 "is also the source of all NHGIS agricultural census data for years 1840-1910", and Haines et al. is the source of the `cAg` datasets for 1920 and later.
- **API:** https://developer.ipums.org/docs/v2/get-started/ requires "An IPUMS user account" plus an API key: "The API key will need to be included with every request". The metadata API also needs the key, so I could not list the table names.
- **Terms:** https://www.nhgis.org/ipums-nhgis-terms-use says "You will not redistribute the data without permission".
- **Recommendation:** this is the most practical route if an IPUMS account is acceptable. It is free, takes self-registration only (no institutional membership) and also gives historical county boundaries.

### 2.3 No-login primary source for the census years
- **Census Bureau volume pages, all returning HTTP 200:**
  - 1870: https://www.census.gov/library/publications/1872/dec/1870c.html
  - 1880: https://www.census.gov/library/publications/1883/dec/vol-03-agriculture.html
  - 1890: https://www.census.gov/library/publications/1895/dec/volume-5.html
  - 1900: https://www.census.gov/library/publications/1902/dec/vol-06-agriculture.html
  - 1910: https://www.census.gov/library/publications/1913/dec/vol-6-agriculture.html and .../vol-7-agriculture.html
  - 1920: https://www.census.gov/library/publications/1922/dec/vol-06-agriculture.html. Ch. 3 covers OH (28.5 MB), ch. 4 MI, ch. 5 IA, ch. 6 MO, ch. 7 NE+KS (18.2 MB); the full zip is 154.8 MB.
- **NASS AgCensus archive:** has pages for 1870-1920 at `https://www.nass.usda.gov/publications/agcensus/archive/census-year/{YEAR}-census` (linked from https://www.nass.usda.gov/AgCensus/archive/census_year/1969-census/index.html).
- **Effort:** public domain, but scanned tables would need OCR. Worth it only to fill gaps or to check the Haines/NHGIS data.

---

## 3. USDA NASS Quick Stats (item 3)

- **API:** https://quickstats.nass.usda.gov/api says you "must first agree to the NASS Terms of Service and obtain an API key", and each request is capped at 50,000 records. **A key is needed.**
- **Bulk files need no key:**
  - The listing page is https://www.nass.usda.gov/datasets. Without the trailing slash it returns HTTP 200; `/datasets/` redirects to a www-origin 404.
  - The files sit at `https://www.nass.usda.gov/sites/default/files/datasets/qs.crops_20261208.txt.gz`. A HEAD request returned 200, 1,137,128,883 bytes, last modified 2026-12-08. I did not download it.
  - The same folder also has `qs.animals_products`, `qs.demographics`, `qs.economics` and `qs.environmental`, as tab-delimited text.
- **Earliest county yields:** taken from the no-key mirror https://github.com/ProductOfAmerica/usda-county-yields (MIT code; data from the NASS bulk `qs.crops` file of 2026-10-17; corn, wheat and soybeans only). I downloaded the per-state JSON (under 3 MB each) and then deleted it.

  | State | Corn grain yield (bu/acre) | Wheat yield |
  |---|---|---|
  | NE | **1910**-on, continuous | 1956 |
  | OH | **1918**-1924, 1927-on | Same as corn (1918) |
  | MO | **1919**-on | 1919 |
  | IA | 1926 | 1972 (the mirror shows the canonical series only) |
  | KS | 1958 | Winter wheat 1926 |
  | MI | 1942 | 1942 (winter wheat 1946) |

  Oats are not in the mirror. Confirm oats and the full series against the bulk file.
- **State level, 1866 on:** the `agridat` R package (CRAN 1.24, data taken from Quick Stats) has `nass.corn` and `nass.wheat` with acres and yield **from 1866 for IA, KS, NE, OH, MI and MO**. I read this directly from `agridat/data/nass.corn.txt` and then deleted the file. The national series 1866-on is in the NASS Crop Production Historical Track Records.
- **Kansas wheat history:** the NASS Kansas publications that used to hold it (`whthist.pdf`, `KS-wheat-history-25.pdf`) now return 404.

---

## 4. State annual county crop statistics (item 4)

These are all public-domain state documents. On HathiTrust, anyone can view them page by page. Whole-volume PDF download needs a member-institution login (library guides, e.g. https://guides.lib.unc.edu/go23609502), and scripted access to babel is behind Cloudflare. **IA copies are the easiest to work with programmatically:** `_djvu.txt` OCR, `_hocr.html` with word coordinates, and PDFs, all without a key. In every IA OCR text I checked, the table cells were broken up into one cell per line in column order. Rows therefore have to be rebuilt from hOCR coordinates, or the pages re-OCRed with a table-aware tool.

### 4.1 Kansas: State Board of Agriculture
- **HathiTrust record 009149269**, https://catalog.hathitrust.org/Record/009149269: 85 items, 77 full view.
  - **Cornell set:** v.1 1872, v.2 1873, v.3 1874, v.4 1874-75, v.5 1875-76, then biennial v.2 1879-80 ... v.22 1919-20 (e.g. `coo.31924089847960` for 1872, `coo.31924094269374` for 1919-20).
  - **UC set:** 1875-1920 complete apart from a few gaps.
  - Only 1939-40, 1935-36 and several post-1940 items are limited view.
- **HathiTrust record 008387409** (Penn State): a second set, 1872-1920 with gaps.
- **IA:** `kansasagricultur9418kans` (1883-84), `kansasagricultur1491kans` (1893-94), `kansasagricultur2621kans` (1917-18). There are also quarterly reports, e.g. `quarterlyreporto00unse`.
- **OCR test** on the 1917-18 report (2 MB `_djvu.txt`, deleted afterwards): the county tables are there (e.g. "Allen 171,073 $4,330,335.95 176,449 ..."), with acres and value for 1917 and 1918 in one table. The OCR reads the numbers well, but the rows come out as one value per line.
- **Content:** each biennial report gives county tables for **both** years (acres, product and value by crop), and some township tables too. Together with the 1872-76 annual reports, that is an **annual county panel from 1872** (Kansas Memory, https://www.kshs.org/km/facets/view/facets:4520,3117, describes county acreages and production). KSGenWeb has transcribed the 1878 county pages (e.g. http://www.ksgenweb.org/archives/1878/franklin.html, crop acreage for 1872-1878 by county), but only as HTML for single counties.
- **No complete digitised Kansas county panel for 1872-1920 was found.**
- **Data quality:** James Malin (Kansas Historical Quarterly 1942, http://www.kancoll.org/khq/1942/42_4_malin.htm) warns about how the Board's estimates were made.

### 4.2 Ohio: Secretary of State Annual Report (agricultural statistics)
- **HathiTrust (OCLC 11522890, record 011159784):** "Annual report of the Secretary of State, to the Governor of the State of Ohio for the year ...". 112 items, 111 full view: 1853, 1854-56, then 1868-69 to 1922 for almost every year (Ohio State Univ., e.g. `osu.32437010542583` for 1882). This series continues into "Ohio general statistics" (record 101659191: 1917, 1918/19, 1922).
- **IA:** `annualreportofse1869ohio`, `...1872ohio`, `...1874ohio`, `...1875ohio`, `...1882ohio` (Pittsburgh), plus about 31 Google scans `annualreportsecNNstatgoog` whose years need resolving.
- **OCR test** on 1882 (1.45 MB `_djvu.txt`, deleted afterwards): there are "AGRICULTURAL STATISTICS" tables by county for WHEAT (acres, bushels, average yield per acre, e.g. 7.4, 16.4 ...) and for OATS AND CORN (acres and bushels), plus a table of wheat and corn produced annually 1850-1881. The data come from township assessors, so they are an annual enumeration.
- **Ohio State Board of Agriculture annual reports:** HathiTrust record 008607226, 41 full view, patchy for 1860-1911 (https://onlinebooks.library.upenn.edu/webbin/serial?id=annrepohbdag). These reprint the crop statistics; use them as a secondary copy.

### 4.3 Iowa
- **Iowa Year Book of Agriculture:**
  - **HathiTrust record 000532944:** 181 items, 170 full view, v.1 1900 - v.30 1929 (UIUC, Michigan, Cornell).
  - **Other HathiTrust records:** 100592912 (NYPL) and 009990739 (UC, 1900-1929).
  - **IA:** `iowayearbookofag02iowa` ... `iowayearbookofag1922iowa` (1902-1922, NYBG/BHL; 1915 missing).
  - **OCR test** on 1910 (3.3 MB, deleted): Part I has "final estimate on acreage and production of the principal farm crops by counties". Part III has assessor returns, where Table 2 gives "the acreage, yield per acre and total yield of corn, oats, barley, winter wheat and spring wheat, by counties". Part II has state crop series for 1880, 1885, 1890 and 1896-1910.
- **Iowa Weather and Crop Service annual reports (1890s):** these probably carry county crop estimates for the 1890s, but this is **unverified**.
- **Iowa state census:**
  - **HathiTrust record 100640860** (UIUC): 1859, 1867, 1869, 1895, 1905, 1915, 1925.
  - **Other HathiTrust records:** 001306861 (1905) and 001886018 (1915).
  - **IA:** `cu31924011106022` (1875), `censusofiowafor100iowa` (1880), `censusofiowafory01iowa`/`...02iowa` (1895), `cu31924011106931` (1905), `cu31924013753599` (1915).
  - **1885:** a PDF at https://publications.iowa.gov/38117.
  - **OCR test:** the 1915 census lists "24 - Corn and wheat; acres, bushels and value, 1914, by counties" and "25 - Oats and barley ...". The 1905 census has crop tables by county.
- **Note:** ICPSR 28501 (the 1915 Iowa census project) is individual-level population data and has no crops.

### 4.4 Nebraska
- **State Board of Agriculture annual reports:** HathiTrust record 100111617 (Ohio State), 1886-1929, 38 full view. IA: `annualreport02agrigoog` (1889), `annualreport14agrigoog` (1904), `annualreport15agrigoog` (1907), `transactionsofst00nebr` (1876-79). In the 1904 report (OCR checked) the secretary writes that "all crop statistics ... are but guesswork" and gives only state estimates. **There are no systematic county tables.**
- **Bureau of Labor & Industrial Statistics biennial reports:** IA has `biennialreportb11statgoog` (9th, 1903-04) and `biennialreportb14statgoog` (14th, 1913-14).
  - **1903-04:** has state tables of "Acreage and Production for Ten Years" and **county tables of acreage and average yield**.
  - **1913-14:** only has county *surplus shipments* in bushels.
  - **Unverified:** Rutgers holds a microfiche series for 1887/88-1899/1900, and I did not find a HathiTrust record for the Bureau series.
- **"Nebraska agricultural statistics":** HathiTrust records 009824210 and 009065527, from 1923 on. Record 009824210 includes the historical volume "1867-1972" (`uiug.30112018949351`). That volume is a likely source of state, and possibly county, back-series.
- **NASS county corn yields from 1910** (section 3) cover 1910-1920.
- **Gap:** the 1885 Nebraska state census has no published county crop tables that I could find (**unverified**). The Nebraska State Historical Society holds the Board's archival "county acreage reports" (RG022, https://history.nebraska.gov/wp-content/uploads/2022/10/Agriculture-State-Board-of-RG0022.pdf); these are not digitised.

### 4.5 Michigan
- **Secretary of State "Annual report ... relating to farms and farm products"** (titled "Farm statistics of Michigan" in some years): HathiTrust record 003111198, 88 items, all full view.
  - **Coverage:** 1st (1878-79) to at least the 26th (1903-04), from Harvard (`hvd.hxhk5y` ...), Michigan State, Cornell and NYPL. Volumes after 1904 were not checked.
  - **Content:** an IA copy (`annualreportsec45statgoog`) lists "Acres and yield of wheat, corn and oats in 1902; acres of wheat in May 1903". The data come from township supervisors' returns and give county (and township) detail.
- **Michigan Crop Report (monthly):** HathiTrust record 000554201, 1882-1921 (22 items, full view). It has county condition and yield estimates.
- **Michigan state census 1884, 1894, 1904:** HathiTrust records 003102883, 008616338, 008616348 and 008616347. The NYPL copies of v.2 1894 and v.2 1904 are the agriculture volumes.

### 4.6 Missouri
- **State Board of Agriculture annual reports, later the Missouri Year Book of Agriculture:**
  - **HathiTrust record 000532610:** 72 items, full view, v.1 1865 - 1920s.
  - **HathiTrust record 011678849:** 86 items, full view, 1863-1912.
  - **HathiTrust record 011678850:** 43 items, 1872-1890.
  - **Monthly Bulletin:** HathiTrust record 100113263, 1901-1929.
  - **IA:** `annualreportmi35miss` ... `annualreportmi46miss` (1903-1913).
- **OCR test:** the 1908 report has "Table giving acreage, average yield per acre, and total product of corn ... by counties, for the year 1908" and a matching table for wheat and oats. A 1912 volume has the same tables. The IA OCR mangles county names, so re-OCR would be needed.
- **Unverified:** whether the 1870s-1890s volumes have similar county tables.
- **Not production data:** the Missouri Bureau of Labor Statistics "surplus products" tables are county shipments.

---

## 5. Existing open digitised county-year panels before 1920 (item 5)

- **None found** for these states before 1920. Searched: Harvard Dataverse API, Zenodo API, GitHub web search, and general web search.
- **What does exist:**
  - Hornbeck replication packages on Dataverse and openICPSR (Dust Bowl 1910+, Ogallala, Levee).
  - Crossley's derived decennial crop area (openICPSR 115795, login).
  - KBS LTER dataset KBS040 (https://lter.kbs.msu.edu/datasets/43). Its 1866-2014 county/state/region yields are scraped from NASS, so they add nothing beyond Quick Stats.
- **Annual county panels before NASS coverage** (KS 1872-1925, OH 1868-1917, MI 1879-1904+, IA 1900-1925, MO ~1900-1918) would have to be built from the state reports in section 4.

---

## 6. Ranked recommendation

1. **Decennial county acres and production 1880-1920 (bushels only for 1870):**
   - Use **NHGIS** if a free IPUMS account is acceptable (register, then extract via the web UI or the API with a key).
   - Otherwise use **ICPSR 35206**, which needs an ICPSR login and a member institution.
   - There is **no verified no-login mirror**. The no-login fallback is OCR of the census.gov / NASS archive PDFs, which is hard but public domain.
2. **State-level annual yields 1866-1920** for detrending and benchmarks: the keyless NASS bulk file `qs.crops_*.txt.gz` (1.1 GB). For corn and wheat only, the `agridat` CRAN data is a lighter extract.
3. **Annual county yields 1910/1918/1919-1920 for NE/OH/MO:** the same keyless bulk file.
4. **Annual county-year panels before 1920**, built from the state reports (in order of value and ease):
   - **Kansas** KSBA reports, 1872-1920 complete on HathiTrust (IA patchy).
   - **Ohio** Secretary of State reports, 1868-1922 almost complete on HathiTrust (~36 on IA).
   - **Iowa** Year Book, 1900-1922 on IA and HathiTrust.
   - **Michigan** farm statistics, 1879-1904+ on HathiTrust.
   - **Missouri** Board reports, at least 1900s-1913 on IA and HathiTrust.
   - **Nebraska**, which is weakest: patchy Bureau reports before 1910.

   Use the IA hOCR files where they exist. Otherwise get page images (HathiTrust page-by-page in a browser, or a member login for full PDFs) and re-OCR with a table-structure model. Expect roughly 1-4 pages per crop table per state-year.
