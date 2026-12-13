# County crop statistics: acquisition (2026-12-13, branch `claude/crop-stats`)

Goal: county crop production and acreage, decennial and especially **annual**, to build predicted (weather) vs actual
output for the price panel (focus NE, KS, IA, OH, MI; extending nationally).

Builds on, does not redo: `claude/gaez` (`notes/gaez/inventory_crops.md`, Kansas Board pilot 1879/1883-84/1893-94/
1917-18 in `data/gaez/crops/ks_board_county_year.csv`) and `claude/model-data` (`notes/model_data_inventory.md`).
Checked first: `data/MANIFEST.md` on every branch and every `captgouda24/*` HF dataset: no crop-statistics copy
existed (only `market_crops` newspaper crops and Haines *population* files read from the Hornbeck-Rotemberg package).

Access rules followed: honest User-Agent, ~1 request/s per worker (at most 6 workers on archive.org page images);
**HathiTrust** `babel.hathitrust.org` (page viewer, `imgsrv`, `htd`, `ssd`) answers every scripted request with a
Cloudflare challenge (HTTP 403 "Just a moment..."): not circumvented, not used. Only the HathiTrust *catalog* API
(`catalog.hathitrust.org/api/volumes/...`, no challenge) was used, to list volumes. ICPSR / openICPSR pages also
return 403 to scripts and need a login to download.

---

## 1. Decennial Census of Agriculture, county level, 1840-1920

### Finding: ICPSR 35206 is publicly redistributed (no login) on Harvard Dataverse

| Copy | What it holds | Licence shown |
|---|---|---|
| **doi:10.7910/DVN/TAQCKK** ("Replication Data for: Political Symbols and Social Order: Confederate Monuments ...", folder `census_crosswalk/ICPSR_35206/`) | the **complete** ICPSR 35206 download: DS0001-DS0047 data (Dataverse-ingested `.tab`, original Stata `.dta` via `?format=original`), all codebooks, manifest, readme, ICPSR `TermsOfUse.html` | package CC BY 4.0; ICPSR terms file included |
| doi:10.7910/DVN/IGYTES ("... America's First Environmental Agencies", `Haines Ag Data/ICPSR_35206/`) | DS0004-0010, 0013, 0015, 0016, 0020, 0021, 0027, 0030, 0033, 0036, 0039-0045 | package CC0; ICPSR terms included |
| doi:10.7910/DVN/RTFFRU (Hornbeck & Rotemberg, `generate_prestructural.zip`, 22 GB, read by HTTP range requests) | 35206 DS0002, 0004, 0005, 0009 + ICPSR 2896 county files 1830-1920 (DS 5, 7, 9, 11, 15, 18, 20, 22, 24) | package terms; ICPSR terms included |

ICPSR 35206 datasets used (manifest): DS0001 farm land values 1850-1959; **DS0002 1840, DS0003 1850, DS0004 1860,
DS0005 1870, DS0006 1880, DS0007 1890, DS0008 1900, DS0009 1910, DS0010/0011 1920**. Crop variables checked in
the files: wheat, corn, oats **bushels** every year (1870: spring + winter wheat separately); **acres** from the 1880
census on (`WHEATAC`, `CORNAC`, `OATSAC`; 1920: `VAR147`-`VAR152`). Crop year = census year - 1.

**Not re-hosted.** The ICPSR terms shipped inside these packages forbid redistribution without ICPSR's consent, so the
files are not in git and not on the public HF dataset. Instead:
- `scripts/crops/fetch_haines_ag.py` downloads DS0001-DS0011 + codebooks + docs from TAQCKK into `work/crops/icpsr35206/`
  (gitignored), checking SHA-256 against `scripts/crops/haines_ag_sha256.json` (27 files, ~70 MB with codebooks).
- `scripts/crops/build_haines_panel.py` turns them into `work/crops/haines_county_crops_1840_1920.csv` (long:
  census_year, crop_year, ICPSR state/county code, name, crop, acres, bushels; 65,148 rows; county counts per year
  1,267 (1840) ... 3,075 (1920)). Local working file only.
- **Owner decision needed:** either use these copies (cite Haines, Fishback & Rhode, ICPSR35206-v4, and the
  package) or download the same study from ICPSR with a free Researcher Passport login
  (https://www.icpsr.umich.edu/web/ICPSR/studies/35206, DS0002-DS0011, Stata). NHGIS (`1870_cAg`...`1920_cAg`,
  free IPUMS account) is the other licensed route.

## 2. Annual county crop statistics from state agencies, 1860-1922

### Method
1. Internet Archive advanced search (title / creator queries for each state's series; `scripts/` run in scratch,
   queries listed in `data/crops/ia_volumes.csv` by series) -> 295 candidate volumes.
2. `scripts/crops/ia_locate_tables.py`: per volume, the IA per-page OCR (`_hocr_searchtext` + `_hocr_pageindex`;
   `_djvu.xml` for older items) is scored page by page: **county_ocr** = >= 12 of the state's county names (list
   from the census files, `scripts/crops/state_counties.json`) plus a crop word; **rotated_near_heading** = OCR
   garble typical of a landscape table ("siaqsnq" = *bushels* read sideways) within 24 leaves after a "by counties"
   heading. 2,298 candidate pages; filtered (crop word required, land/tax/mortgage/school/... headers dropped) to
   **1,651 pages** in `data/crops/ia_table_pages.csv` (identifier, state, series, IA leaf `n`, kind, counties found,
   crop words, years printed on the page, first 160 OCR characters).
3. `scripts/crops/ia_fetch_pages.py`: page image (BookReader `page/n<leaf>.jpg`, downscaled to 2,200 px, JPEG q85;
   IIIF caps Google scans at ~930 px so it is not used) + that page's IA OCR text -> HF.
4. Precision check (20 random downloaded pages viewed): 14-15 are real county crop tables (incl. clover, grapes,
   flax); the rest are state series, a crop map, text pages, a list of justices. Expect ~70% true table pages.

Important layout facts:
- **Ohio SoS, Ohio/Indiana Boards, Michigan census, Illinois**: county rows, crop columns, portrait - IA OCR reads the
  numbers but one value per line (rows must be rebuilt from hOCR boxes, as `claude/gaez` did for Kansas).
- **Iowa Year Book (and part of Iowa census, Minnesota, Ohio 1890s)**: the big county tables are printed **sideways**;
  IA OCR of those pages is garbage. They need re-OCR after rotation, or reading from the image.
- **Kansas biennial reports 1883-84 and the 1875 centennial edition**: one table *per county chapter* (crop rows),
  so a county table is spread over ~100 pages; the 1879 quarterly report, 1893-94 and 1917-18 have state tables by
  county (see `claude/gaez`).

### Source list and coverage

`data/crops/ia_volumes.csv` = one row per IA volume (series, IA date/volume/year metadata, pages, selected table pages,
rotated pages, years printed on those pages). `data/crops/hathitrust_items.csv` = the full HathiTrust runs (734 items:
htid, enumcron, rights) for the main series, with an `ia_copy` column: none of the 121 Cornell (`coo.`) volumes has an IA copy under `cu<barcode>`
(checked 2026-12-13), so the Kansas 1872-1882 and other Cornell-only volumes are HathiTrust-only.

| Series | IA volumes found | with county crop pages | volume years with table pages (IA `year`/`volume`) | selected pages (rotated) | HathiTrust full run |
|---|---|---|---|---|---|
| Ohio Secretary of State, Annual report (agricultural statistics by county, assessors' returns) (`OH_SoS`) | 36 | 26 | 1866, 1869, 1872, 1874, 1875, 1876, 1879, 1880, 1881, 1882, 1884, 1885, 1887, 1889, 1891, 1892, 1893, 1895, 1900, 1901, 1903, 1905, 1918 | 277 (65) | 011159784 (111 full view, 1853-1922) |
| Iowa Year Book of Agriculture (assessor returns + final estimates by county) (`IA_yearbook`) | 20 | 20 | 1902, 1903, 1904, 1905, 1906, 1907, 1908, 1909, 1910, 1911, 1912, 1913, 1914, 1916, 1917, 1918, 1919, 1920, 1921, 1922 | 293 (179) | 000532944 (170 of 181, 1900-1929) |
| Michigan Secretary of State, farms and farm products (supervisors' returns) (`MI_SoS_farms`) | 1 | 1 | 1880 | 7 (0) | 003111198 (88) |
| Illinois Dept./Board of Agriculture, Transactions (crop statistics by county) (`IL_DeptAg`) | 27 | 12 | 1859, 1871, 1872, 1878, 1881, 1882, 1883, 1885, 1887, 1914 | 68 (11) | 012358344 (38 of 42 circulars 1878-1919) |
| Minnesota Commissioner of Statistics, Annual report (agricultural statistics by county) (`MN_stats`) | 9 | 6 | 1869, 1893, 1896, 1905, ? | 140 (24) | unverified |
| Kansas State Board of Agriculture (quarterly/annual/biennial) (`KS_BoA`) | 6 | 6 | 1876, 1880, 1883, 1893, 1917 | 109 (7) | 009149269 (77 of 85), 008387409 |
| Iowa state census (crops of the previous year by county) (`IA_census`) | 11 | 9 | 1869, 1875, 1883, 1896, 1905, 1916 | 82 (45) | 100640860 |
| Michigan state census 1874/1884/1894/1904 (and 1870 statistics) (`MI_census`) | 16 | 10 | 1873, 1875, 1886, 1896, 1905 | 49 (13) | - |
| Nebraska Bureau of Labor & Industrial Statistics biennials; NE Board (`NE`) | 5 | 2 | 1905, 1914 | 24 (0) | 100111617 (38) |
| Ohio State Board of Agriculture, Annual report (reprints county crop statistics) (`OH_BoA`) | 24 | 22 | 1852, 1857, 1865, 1880, 1885, 1896, 1897, 1898, 1899, 1903, 1904, 1905, 1907, 1913, ? | 287 (83) | 008607226 (41) |
| Indiana State Board of Agriculture, Annual report (reprints Dept. of Statistics county crops) (`IN_BoA`) | 50 | 36 | 1852, 1869, 1872, 1879, 1880, 1881, 1882, 1883, 1884, 1886, 1889, 1890, 1891, 1892, 1893, 1894, 1897, 1898, 1899, 1900, 1901, 1903, 1904, 1905, ? | 228 (74) | - |
| Missouri State Board of Agriculture, Annual report (`MO_BoA`) | 15 | 9 | 1875, 1877, 1893, 1904, 1908, 1909, 1910, 1912, 1913 | 27 (1) | 000532610 (72) |
| Missouri Bureau of Labor Statistics (surplus products) (`MO_labor`) | 1 | 0 |  | 0 (0) | - |
| Michigan State Board of Agriculture, Annual report (`MI_BoA`) | 35 | 15 | 1862 | 27 (2) | - |
| Wisconsin State Agricultural Society Transactions; WI Bureau of Labor (`WI`) | 33 | 6 | 1853, 1860, 1861, 1870, 1871, 1876 | 18 (0) | - |
| Dakota Territory / ND / SD (`DK`) | 6 | 2 | 1887, 1916 | 15 (11) | - |

Years "on IA" are from the table pages' printed years and IA metadata, and must be checked against each page's
heading (Google-scan volumes carry a series date, e.g. 1868, not the volume's year).

### What has to come from HathiTrust (owner, in a browser)

HathiTrust has the complete public-domain runs (full view) but blocks scripts. Volumes missing on IA that matter
most (htids in `data/crops/hathitrust_items.csv`):
- **Kansas 1872 and 1873** (first and second annual reports): `coo.31924089847960` (v.1 1872),
  `coo.31924089847952` (v.2 1873); also 1874 `coo.31924089847945`, 1874-75 `coo.31924089847937`.
- **Ohio Secretary of State** years not on IA (record 011159784, 111 full-view items 1853-1922).
- **Michigan "farms and farm products"** 1879/80-1903/04 (record 003111198, 88 items; IA has only one volume).
- **Illinois crop statistics circulars** 1878-1919 (record 012358344, 38 full view).
- **Iowa Year Book 1900, 1901, 1915** (record 000532944).
Page-by-page viewing is open to all; whole-volume PDF download of public-domain volumes needs a member login.

## 3. Published transcribed panels

| Panel | Coverage | Access | Status |
|---|---|---|---|
| **ICPSR 7594**, Parker, DeCanio & Trojanowski, "Adjustments to Resource Depletion ... Kansas, 1874-1936" | 105 KS counties, annual, acres/bushels/value of field crops, livestock; transcribed from the Board's quarterly, annual and biennial reports | ICPSR login (member institutions). Searched Harvard Dataverse (`07594`, `KANATICS`, title) and Zenodo: **no public copy** | owner to download: https://www.icpsr.umich.edu/web/ICPSR/studies/7594 (Part 1 raw series, Part 2 derived prices) |
| ICPSR 35206 | decennial, all counties | public copy (above) | fetch script |
| Hornbeck (2012) Dust Bowl, Dataverse doi:10.7910/DVN/CLRPAV (CC0) | census 1910-1997 | public | already extracted by `claude/gaez` (`hornbeck_census_1910_1920.csv`) |
| Crossley et al., openICPSR 115795 | crop *area* shares 1840-2017 on 2012 counties, 1840-80 imputed | openICPSR login | derived; not needed |
| Kansas Statistical Abstract (ksdata.ku.edu) | KS county crops only for 2022 | public | no historical county series |
| Olmstead & Rhode | state-level wheat series | - | no county panel found |

No other public county-annual panel (Dataverse search API, Zenodo API, web search) was found for these states.

## 4. Pilot: Kansas 1879, read from the page images

`data/crops/kansas_pilot.csv`: the Kansas State Board of Agriculture *Fourth Quarterly Report for 1879* ("Summary by
counties, showing number of acres, product, and value of crop, for 1879"), IA `quarterlyreporto00unse`, leaves n10
(p. 11, winter wheat) and n11 (p. 12, spring wheat and corn). 73 counties x 3 crops (acres, bushels, value) + the
printed totals, read from the 2,581 x 4,154 page images in three crops each.
- **Every column sums exactly to the printed state total** (9 columns, 0 difference).
- Against the `claude/gaez` automatic hOCR extraction of the same pages: 434 acre/bushel cells compared,
  **3 differ** (all OCR errors, the hand values are confirmed by the column sums): Lincoln corn bushels 683,680 vs
  583,680 (unflagged), Riley corn acres 18,121 vs 28,121 (unflagged), Norton winter-wheat bushels 306 vs 55,356
  (flagged). Two county-crops (Elk, Wilson spring wheat: blank in print) missing in the OCR output as expected.
  So word-box OCR is ~99.3% cell-accurate on clean portrait tables, but leaves silent errors that only a column-sum
  check (or a second read) catches.
- Board vs 1880 census (ICPSR 35206 DS0006, same 1879 crop), 69 matched counties: log county acres correlate 0.98
  (corn) and 0.98 (wheat, winter + spring); Board totals / census = 0.88 corn acres, 1.03 corn bushels, 1.06 wheat
  acres, 1.20 wheat bushels (the Board's assessor acreage and estimated yields; cf. Malin 1942).
- Kansas is otherwise covered by ICPSR 7594 if the owner can download it, so no Kansas volunteer tasks are proposed
  now (coordinator's instruction).

## 5. Queue task type `crop_table_transcribe` (proposed, not queued)

One task = one printed page (image on HF + IA OCR text). `scripts/crops/make_crop_tasks.py` writes the proposed rows
to `data/crops/crop_table_tasks.csv` (queue `tasks.csv` shape, status `held`; Kansas excluded); nothing was pushed to
`queue-state`.

**Instructions for the volunteer / model**
1. First decide: is this page a table with one row per county (or township grouped by county) and crop columns?
   If not, answer `not_a_county_crop_table` and stop (expect ~30% of pages). Rotate sideways pages before reading.
2. Copy the table title and every column heading exactly as printed (e.g. "WHEAT. Acres sown, 1889", "Bushels
   produced, 1890"); record the crop year(s) printed in the title/headings.
3. One output row per county per numeric column, values exactly as printed (digits only, drop commas, keep decimals
   for yields and cents). Leave blank where the page has dots or nothing; never compute or fill in.
4. Copy the printed **Total** row. The checker sums each column and compares with it; columns that do not match are
   returned for a second look.
5. Mark illegible cells `?` rather than guessing.

**Output files** (`results/crop_table_transcribe/<task_id>/`):
- `page.json`: `{is_table, table_title, crop_years, orientation, columns:[{col_id, heading_as_printed, crop, measure
  (acres|acres_sown|bushels|yield_per_acre|tons|pounds|value|other), year}], notes}`
- `cells.csv`: `county_as_printed, col_id, value_as_printed, value` (one row per county x column; `TOTAL` row too).
- Scorer: column sums vs printed totals; county names matched to the census county list; yield = bushels/acres
  check where both present.

**Gold set / calibration:** the two Kansas 1879 pages of the pilot (`data/crops/kansas_pilot.csv`, 9 columns x 73
counties, totals exact).

**Size**
- Pages selected: 1,651 (all states); minus Kansas (109) = 1,542 candidate tasks, of which ~70% (~1,080) should be
  real county crop tables. Priority 1 (Ohio SoS + Iowa Year Book): 570 pages; priority 2 (MI farm statistics, IL,
  MN): 215.
- Human time: a full page is ~80-100 counties x 3-9 columns (300-900 cells): ~45 min portrait, ~60 min sideways.
  ~1,080 real pages x ~50 min ~ **900 volunteer-hours** (the `est_minutes` of all 1,542 tasks sum to 1,284 h;
  the ~30% "not a table" pages take a minute each).
- Model cost (Claude API, prices from the claude-api reference 2026-11): a page sent as 3 horizontal strips
  (~1,600 image tokens each) + prompt ~ 6.5k input tokens; output ~4k tokens of cells + ~2-3k thinking ~ 6.5k.
  **Opus 5.5** ($4/$20 per M): ~$0.16 per page, ~$250 for all 1,542 pages, ~$125 via the Batch API (50% off);
  **Sonnet 5.5** ($2/$10): ~$0.08 per page, ~$120 (~$60 batch). Two independent reads plus adjudication of columns
  whose sums disagree roughly doubles it (Opus ~$500, Sonnet ~$250). The pilot suggests a single careful read gets
  exact column sums; the column-sum check makes a second read necessary only where sums fail.
- Extending to the HathiTrust-only volumes (Ohio 1876-1922 gaps, Michigan 1879-1904, Illinois circulars, Kansas full
  run if ICPSR 7594 fails) would add roughly 1,500-2,500 pages once the owner has the volumes.

## 6. Where everything is

| What | Where |
|---|---|
| Scripts | `scripts/crops/` (branch `claude/crop-stats`) |
| Volume list, page list, HathiTrust items, pilot, proposed tasks | `data/crops/*.csv` (same branch) |
| Page images + per-page IA OCR | HF `captgouda24/newspaper-ads-data` `crop_stats/ia_pages/<state>/<series>/<ia id>/n<leaf>.{jpg,txt}` (public; public-domain state documents, scans by Google/Cornell/UIUC/NYBG via Internet Archive) |
| ICPSR 35206 | not stored; `scripts/crops/fetch_haines_ag.py` (public Dataverse copy) |
