# Origin shipments, terminal-market prices and freight rates: sources, holdings, plan

Branch `claude/shipments`, December 2026. Compiled by Claude. The model needs three things: (a) grain and livestock shipped from each origin (station, town, county) to the terminal markets, by year; (b) terminal-market prices, weekly or monthly; (c) freight rates.

Files:
- `data/shipments/sources_catalog.csv`: origin-shipment sources (years, geographic unit, commodities, archive.org ids, HathiTrust records, table titles, leaves and printed pages, what was opened).
- `data/terminal/sources_catalog.csv`: terminal price, receipt and freight sources.
- `data/terminal/cbot_table_pages.csv`: the leaves of the CBOT annual reports (microform run `5222970_N`) whose OCR matches each table type (daily prices, weekly ranges, receipts by railroad, freight).
- `data/shipments/hathitrust_series.csv`: every HathiTrust record (bib key, items, full-view items, enumeration) of the series below, from the hathifile.
- `data/terminal/nber_fred/`: 25 NBER Macrohistory chapter-4 monthly series downloaded from FRED, with `index.csv` (id, title, span, checksum) and the list of the 302 chapter-4 series FRED shows.
- `data/shipments/pilot.csv`: pilot transcription (below). Script `scripts/shipments/build_pilot_iowa1869.py`.
- `data/shipments/hf_scans_index.csv`: scans and OCR mirrored to Hugging Face (path, bytes, sha256).
- Scripts: `scripts/shipments/ia_tools.py` (archive.org metadata search, full-text search, per-leaf OCR search), `locate_cbot_tables.py`, `hathi_series.py`, `mirror_to_hf.py`.

Access notes. archive.org (metadata, full-text search, OCR, page images) and FRED work. HathiTrust: the catalog API (`catalog.hathitrust.org/api/volumes/...`) and the hathifiles work, but catalog search, page views and page text return 403 (bot challenge; not circumvented). So HathiTrust-only volumes are catalogued, not opened. `data.nber.org` did not answer; the NBER series were taken from FRED. Our User-Agent: `newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)`.

What the project already had (checked first, main and all branches, and HF): `data/ref/chicago_benchmarks.csv` (NBER monthly Chicago wheat, corn, oats, hogs, cattle, potatoes; NY butter, eggs), CBOT car-inspection-by-grade tables 1878-1922 (`claude/terminal-grades`), the list of CBOT annual-report ids (`claude/caps-downgrading`, `data/grain_grades/terminal_grade_sources.csv`), state freight-rate sources and a Georgia tariff (`claude/freight-rates`, `notes/freight_sources.md`), DH least-cost freight to markets (`claude/analysis-panel`, `claude/rail-price-regs`), rail distance to the terminal markets (`claude/rail-distance-regs`). No origin-shipment data anywhere. Nothing under `shipments/` or `terminal/` on HF before this branch.

## 1. Origin shipments

### The main finding
State railroad commission reports of the 1880s-1910s give tonnage **by railroad**, not by station. I opened (OCR) Iowa 1896, 1897, 1904; Kansas 1884-1896 (six reports); Illinois 1890; Ohio 1881; Michigan 1872: none prints station shipments. Station-level and county-level shipments survive in a handful of other places:

| Source | Unit | Years | Commodities | Where |
|---|---|---|---|---|
| **Minnesota Railroad Commissioner**, "Commodities Shipped from Stations" | station x railroad, eastward and westward | FY (to June 30) 1877, 1878, 1879, 1880, 1881-82, 1883, 1884 on archive.org; 1871-1876 on HathiTrust only (not verified) | wheat, other grain (bu); flour (bbl); other farm products (t); lumber; forest products; merchandise | 7 reports in Google scans (ids in catalog); Executive Documents of Minnesota 1879/80 and 1884. Not found after 1885 (Railroad and Warehouse Commission) |
| **Missouri Bureau of Labor Statistics**, "Surplus Products Shipped" | county (114) | shipments of 1894 to c.1922, annual | about 70 items: cattle, hogs, horses and mules, sheep (head); wheat, corn, oats (bu); hay; flour; poultry, eggs, butter, wool; lumber, ties, fruit | 1894, 1896, 1897 volumes on archive.org; the rest on HathiTrust (008923008, 008923007, 102716664, 009245870). Compiled from railroad and express agents. Clean print, OCR is usable |
| **Census of Iowa 1869** | station x railroad, monthly and annual | May 1868-Apr 1869 | horses, cattle, hogs, sheep; dressed hogs, lard and pork, wool, hides; wheat, corn, other grain; flour | `censusofiowaasre00iowa_0` leaves 104-158. One-off: the 1867, 1875, 1880, 1895, 1905 censuses have no such tables |
| **South Dakota Commissioner of Labor Statistics** | county; station | 1891 | car loads of grain, live stock, other | `biennialreportof1890sout` leaf 49 on (all roads except Great Northern) |
| **Colorado Railroad Commissioner** (first report) | station x railroad | FY 1885 (report covers to 1888) | agricultural, mine, forest products, live stock, merchandise (tons) | `cu31924024637468` leaves 163-312 |
| **Montana Bureau of Agriculture, Labor and Industry** | stations in Montana on NP and GN (the NP table seen is a state summary; whether the GN table lists stations is still to check) | FY 1893-1896 | wheat, other grain, flour, live stock, wool | `annualreportofbu2189mont`, `reportofbureauof1896montrich` and siblings |
| **Lake Shore & Michigan Southern** annual reports | station (NY-PA-OH-IN-MI-IL) | 1870-1888, 1892 (tons forwarded and received, revenue); 1878-1883 also by commodity | tons; commodity detail in the "Descriptive statement of freight forwarded from each station" | `0549714.YYYY.001.umich.edu`; `lakeshoremichigansouthernrailroadannualreports` |
| **Michigan Central** annual reports | station | 1869-1870 found by OCR search (survey of 1871-1885 ran past this write-up), probably earlier | tons forwarded | `0862910.YYYY.001.umich.edu` (1847-1885) |
| CH&D (Cincinnati) 1881-82; Pennsylvania RR 1850s | station | single years | tons | catalog |
| Illinois Central 1856-1870 | station | per Brownson (1909) | receipts and shipments | not found digitized (Newberry Library IC archives) |
| Iowa Year Book of Agriculture (c.1900-1910) | county | butter only | butter shipped | `iowayearbookofag04iowa` ... |

Where origin is only known as a **railroad corridor**: the CBOT annual reports give monthly receipts of each grain, hogs, cattle and sheep at Chicago **by railroad** (1858-1922); the Minneapolis, Milwaukee, St. Louis and New York exchange reports do the same for their markets; the Minnesota and Illinois grain-inspection departments count cars inspected by road. Combined with the Atack network (which counties each road served) this gives an origin-corridor-by-year panel for Chicago.

### Realistic granularity by state and year
| State | Station or county level | Otherwise |
|---|---|---|
| Minnesota | station, by road, 1877-1884 (likely 1871-1885) | after 1885: receipts at Minneapolis/Duluth by road |
| Missouri | county, 1894-c.1922, every year | |
| Iowa | station, 1868/69 only; county butter c.1900-1910 | road-level Iowa tonnage 1878-1910s; Chicago receipts by road |
| South Dakota | county and station, 1891 | |
| Colorado, Montana | station, mid-1880s / mid-1890s | |
| Ohio, Indiana, Michigan, northern Illinois along the LS&MS and MC | station tons 1869-1888 (commodity detail 1878-1883) | |
| Kansas | none found | road-level tonnage (commission reports 1883-1910); Kansas City receipts by road (KC Board of Trade 1877-80, 1906-) |
| Nebraska | not verified (Board of Transportation 1887-1899 and Railway Commission 1907- reports are HathiTrust-only) | Omaha receipts (Grain Exchange 1913-) |
| Illinois, Wisconsin, Michigan, Ohio | none found in commission reports | road-level tonnage; Chicago/Milwaukee/Toledo/Detroit receipts by road |
| National | none | ICC Statistics of Railways (1888-): road and region by commodity class; Monthly Summary of Commerce and Finance (1867-1914): monthly receipts by market; Nimmo/Switzler Internal Commerce reports (1876-1890) |

So a station panel across many states and years does not exist in print. The usable panels are: Minnesota stations 1870s-1884, Missouri counties 1894-1922, and Chicago receipts by railroad 1858-1922; plus single-year cross-sections (Iowa 1869, South Dakota 1891, Colorado 1885, Montana 1890s) and the LS&MS/MC station tonnage.

## 2. Terminal-market prices
- **Downloaded**: 25 NBER Macrohistory ch. 4 monthly series from FRED (verified ids; `data/terminal/nber_fred/index.csv`): Chicago wheat 1841-1944, corn 1860-1951, cattle and hogs 1858-1940, sheep 1874-1904, oats and potatoes 1890-; NY flour, butter, eggs, beef 1890-1916; Minneapolis flour 1913-; lard; Boston wool; farm-product indexes. Not found on FRED: separate Kansas City, Omaha, St. Louis, Milwaukee, Toledo, Detroit, Cincinnati grain or livestock series.
- **CBOT annual reports** (1858-1922, microform run `5222970_N` on archive.org, plus Google copies; HathiTrust 007527581 etc.): daily cash and futures prices for wheat, corn, oats, rye, barley, pork, lard, ribs and live hogs (OCR search finds the daily tables in 36 of the 55 volumes searched, 1877-1922; weekly ranges in 27 volumes 1870-1922, receipts by railroad/route in 32 volumes 1880-1922 by this regex, freight tables in 54 volumes 1858-1922; gaps are OCR misses or missing volumes, check by image); weekly ranges of cash prices for grains, cattle, hogs, sheep, butter, cheese, eggs, potatoes; monthly range of No. 2 corn for a series of years. Leaves by year in `data/terminal/cbot_table_pages.csv`.
- **Other exchanges** (catalogued, `data/terminal/sources_catalog.csv`): St. Louis Merchants' Exchange annual statements (1865-1922, about 15 volumes on archive.org, 4 HathiTrust runs, and the daily market reporter 1876-); Minneapolis Chamber of Commerce (1886-; one volume on archive.org); Kansas City Board of Trade (1877-80, 1906-17); Omaha Grain Exchange (1913-, mostly limited view); Milwaukee Chamber of Commerce (1858-); Cincinnati Chamber of Commerce (1855-); New York Produce Exchange (1872-); Toledo (1861, 1868, 1870 only); Detroit (scattered).
- **Aldrich Report** (1893), Cornell copies `cu31924066506274`, `cu31924066506282`, `cu31924007975216`, `cu31924066506290`: price tables (mostly quarterly) for farm products in `cu31924007975216` (leaves about 381-600); freight rates in `cu31924066506290` (leaves 640-689, printed pp. 1908 on).
- **BLS Wholesale Prices bulletins** 1890-1922 (HathiTrust 000908466, 102604225): monthly prices by grade and market (Chicago, Minneapolis, NY). Not on archive.org by title; catalogued only.

## 3. Freight rates
- CBOT annual reports print: average freight charges for wheat and corn Chicago-New York by lake and canal, lake and rail, all rail (1858 on, cumulative table each year); lake (steam) and rail freights eastward; all-rail freights; ocean freights. In 1890: pp. 120-125.
- USDA Yearbook 1912, Table 173 (Chicago-NY wheat and corn by route 1876-1912) and Tables 168-181; Aldrich vol. 4 (transportation); Nimmo's Internal Commerce reports (1876-1890; `firstannualrepo00jrgoog`, `reportoninterna00jrgoog`, HathiTrust 001295777 with 46 full-view items).
- Local-to-Chicago schedules (Iowa distance tariff, Illinois 1906 schedule, Minnesota 1907 commodity rates) and the newspaper rate statements are already catalogued on `claude/freight-rates` (`notes/freight_sources.md`); not repeated here.

## 4. Downloaded and where
- Git (this branch): the catalogues, the CBOT page index, the HathiTrust series table, the NBER/FRED series, the pilot.
- Hugging Face, public dataset `captgouda24/newspaper-ads-data`, folder `shipments/scans/<archive_id>/` (PDF + `_djvu.txt` OCR, public-domain US government and state documents, from archive.org): see `data/shipments/hf_scans_index.csv` for the list with sha256. Covers (11 items, 22 files) the Iowa 1869 census, the Minnesota Railroad Commissioner reports 1877-1884 (7 volumes), Colorado 1885-88, South Dakota 1891-92, Montana 1895-96. **Not uploaded** (HF answered 429, commit rate limit, wait about 50 minutes): Montana 1893-94 `annualreportofbu2189mont` and Missouri BLS `annualreport07servgoog`, `annualreport06missgoog`, `annualreport04servgoog`. To finish: `python3 scripts/shipments/mirror_to_hf.py shipments data/shipments/hf_scans_index.csv annualreportofbu2189mont annualreport07servgoog annualreport06missgoog annualreport04servgoog`.
- Not downloaded: the CBOT run (archive.org holds it; OCR is read on demand by `ia_tools.py`), LS&MS and MC reports, exchange reports, HathiTrust-only volumes.

## 5. Pilot transcription
`data/shipments/pilot.csv`: Census of Iowa 1869, printed p. 153 (leaf `n150`, page printed sideways), consolidated "Statement of Agricultural Products carried eastward from the several stations on the Iowa Division of the Illinois Central Railroad for the year ending April 30th, 1869": two roads (Cedar Falls & Minnesota, 5 stations; Dubuque & Sioux City, 19 stations) x 12 commodities, plus printed road totals. 312 rows, long format. I read the page image (rotated, at 2400 px), not the OCR (the OCR of the sideways page is useless). Check: every column sums to the printed road total except Dubuque & Sioux City wool, where the printed total (161,800) is 1,000 more than the station rows (160,800); I re-read the column at full resolution and the rows are as printed, so it is a printing error and is flagged in `note`. Blank cells (printed dots) are kept as `printed_blank=1`.

## 6. Volunteer queue task: `shipments_table`
One task = one printed table page (or a two-page spread), identified by archive.org id + leaf.

Output schema (CSV, long; same as the pilot): `source, archive_id, leaf, printed_page, url, period_start, period_end, state, railroad, subdivision, station (or county), is_total, direction, commodity, unit, value, printed_blank, note`. Commodity and unit are copied from the column heads as printed, then mapped to a controlled list by script (wheat, corn, oats, other_grain, flour, cattle, hogs, sheep, horses, dressed_hogs, lard_pork, wool, hides, other_farm, lumber, forest, merchandise).

Instructions for the reader:
1. Fetch `https://archive.org/download/<id>/page/n<leaf>_w2400.jpg`; rotate if the page is sideways. Read the image, not the OCR.
2. Crop into column bands (station names plus 3-6 value columns) so every digit is legible; at most two or three crops per page.
3. One row per station x column; keep totals rows with `is_total=1`; dots and dashes are blanks, not zeros; keep commas out of numbers.
4. Check every column against the printed total ("Total, each class", "Total"). Re-read a mismatching column at full resolution; if it still differs, keep the printed values and write the difference in `note`.
5. For "Continued" tables, use the railroad name from the first page of the table.

Task counts (table pages, from the OCR searches; Missouri is the large part):
| Source | Pages | Mode |
|---|---|---|
| Minnesota RR Commissioner 1877-1884 (7 reports on archive.org) | about 120 | vision |
| Minnesota 1871-1876 | about 60 | needs HathiTrust access first |
| Iowa 1869 consolidated tables | 9 (one done) | vision; the 46 monthly station pages are optional |
| Colorado 1885, South Dakota 1891, Montana 1893-96 | about 40 | vision |
| LS&MS 1870-1892 station tables | about 90 | vision (dense small type) |
| Michigan Central 1869-1876 | about 15 | vision |
| CBOT receipts by railroad, 1858-1922 (grains, hogs, cattle, sheep) | about 65 x 6 = 400 | vision; also gives terminal receipts |
| Missouri BLS 1894-1922 | about 27 x 45 = 1,200 | **script on OCR** (clean print, one block per county); vision only for the rows that fail the parser; HathiTrust years need access first |

Vision total about 650-750 pages on archive.org now. Cost: the pilot page took two image crops of about 1,800 x 2,000 px (about 5,000 image tokens each) plus about 3,000 output tokens, so about 13,000-15,000 tokens per page including the check, or about 10 million tokens for the whole vision queue. Convert with the current price of the model used; with a second key on 20% of pages, add 20%. The Missouri parser is a script and costs nothing per page.

## 7. Next steps
1. Survey Minnesota 1871-1876 and 1885-1890 on HathiTrust (from a browser) to fix the first and last year of the station tables.
2. Write the Missouri OCR parser (county x product x year) and check it against two counties read from images.
3. Queue the Minnesota and Iowa pages; then CBOT receipts by railroad.
4. Open the St. Louis, Minneapolis and Kansas City volumes on archive.org and add their price and receipt tables to `cbot_table_pages.csv`-style indexes.
