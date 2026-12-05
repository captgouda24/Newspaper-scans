# US transport network data, 1900–1925: existing data, scanned sources, methods

Compiled 2026-12-05. Every claim below has a link to a page that was opened or seen in search results. "Probed" means a small sample was downloaded and inspected (samples in `/tmp/claude-0/s/359286754046/scratchpad/infra`, not committed). "Not found" means the search did not find it, which does not prove it doesn't exist.

## Summary and recommendation

**What already exists, by mode**
- **Steam railroads.** Good coverage up to 1911, nothing digitized after that. Atack's shapefile covers 1826–1911. Its last two benchmark years are 1903 and 1911, so it is not annual. The Donaldson–Hornbeck network files on NBER are described as running "1830–1920" in decadal steps. I did not find any post-1911 GIS of US railroad lines or abandonments.
- **Electric interurbans.** No vector GIS found, national or state. There are only scanned thematic maps, such as Indiana's atlas page "Other proposed electric interurban railroads, 1890–1915". Hilton & Due (1960) is not full view online.
- **Roads.** No pre-1930 network GIS with surface type found. What exists:
  - one regional vector layer (Twin Cities state highways, 1920–);
  - county *tables* of road mileage by surface type in the Office of Public Roads (OPR) 1904/1909/1914 surveys. Bulletin 41 (1909) is full view and has county tables of stone, gravel and improved-earth mileage (probed);
  - an economics dissertation (Lee 2012) that built a county dataset from these surveys.
- **Motor vehicles.** State-year registrations 1900–1995 by vehicle type (FHWA MV-201). For counties there are only scattered sources: Eli–Hausman–Rhode use Tuttle (1923) for counties on 1 Jan 1923, plus California 1907/1921; Wisconsin has county licence counts for 1920.

**Recommended cheapest route to a yearly town-pair network for a 150-mile region, 1900–1925**

Edges carry: town pair, mode, surface, distance.

1. **Rail edges.** Download Atack's shapefile (16 MB zip). Snap towns to the lines and compute network distance between adjacent stations. Use `InOpBy` to date segments to 1903 or 1911. Then fill 1912–1925 additions and abandonments, and confirm station lists, from:
   - the *Official Guide of the Railways*, full view on HathiTrust for 1900, 1901, 1905–1912, 1915, 1919 and 1923;
   - *Poor's Manual*, full view on HathiTrust for every year 1901–1924 except 1918.

   Expect few changes in a settled region. That is an inference, not a measured fact.
2. **Interurban edges.** Digitize by hand from one or two dated maps per region: state railroad-commission maps, the 14 LoC "electric railway" maps, or Rumsey maps. Interurban mileage in a 150-mile region is a few hundred miles at most, so manual tracing is cheaper than building a model. Date opening and closing years from Hilton & Due (print copy) or Poor's/McGraw manuals.
3. **Road edges with surface and distance.** Parse the *Automobile Blue Book* OCR. Each route has a header with the end towns, total miles, the "via" towns and a surface summary. For example, from 1920 Vol. 4 (probed): "Route 1 — Chicago, Ill., to South Bend, Ind. — 102.0 m. … First 20 miles pavement; then macadam; last 14 miles brick and concrete". Each route also has running directions with cumulative and step mileage at each town.
   - Archive.org has ~40 Newberry volumes covering 1908–1921 for most regions (list in §8). The OCR is good enough for an LLM to turn it into (town A, town B, miles, surface) edges.
   - That gives roughly one observation of the intercity road network per region every 1–2 years. Add the Goodrich route books (1914–1918) where Blue Books are missing.
   - Cross-check surface shares against the OPR county tables (1904, 1909, 1914) and against state highway department maps (annual from about 1918 in many states, e.g. Indiana 1919–1929 PDFs). Many show paved/gravel/earth by line style.
4. **Geometry, only if needed.** The edges in steps 1–3 do not need road geometry. If you want it, all 10,603 USGS topo sheets dated 1900–1925 already come as georeferenced GeoTIFFs. Uhl et al.'s method (F1 up to 0.95, but 0.48 on a 1920 black-and-white sheet) shows which modern road segments existed on them. Coverage is patchy (~1,900 distinct 15′ cells), so check the index for your region first.

Do not try to extract the network with a vision-language model from the map images. Current benchmarks put route connectivity at 27–38% for the best models (CartoMapQA). Text and legend reading is much better: GPT-4o legend detection reaches 88% F1 on USGS maps. So use models for OCR and parsing, and use classical or segmentation methods (or manual work) for lines.

**What I could not find**
- Any post-1911 railroad GIS, or ICC abandonment data in machine-readable form.
- Any interurban GIS.
- Any national or state pre-1930 road GIS with surface type, other than the Twin Cities layer.
- A digitized (machine-readable) version of the OPR county tables. Lee (2012) built one but I found no data release. Not found on ICPSR.
- A full-view copy of OPR Bulletin 32 (1904).
- Blue Book volumes for 1922–1929 beyond 1922 Vol. 1 (HathiTrust) and a 1923 Vol. 2 item on IA.
- Full-view *Official Guide* issues for 1902–04, 1913–14, 1916–18, 1920–22 and 1924–25 on HathiTrust. A June 1921 PDF is at cprr.org.
- A reliable count of US-only 1900–1925 railroad and road maps at Rumsey (worldwide counts are given below).
- Exact legends of USGS 1900–1925 road symbols.
- Accuracy figures for Chiang et al. 2020 railroad extraction.

---

## Part A. Existing digitized network data

### 1. Steam railroads

| Dataset | Coverage | Format / access | License | How much of our need |
|---|---|---|---|---|
| **Atack, Historical GIS of U.S. Railroads, 1826–1911** | Lower 48 states. Not annual. Segments are dated by the pair of benchmark maps that brackets them (`InOpBy`). The 20th-century benchmarks are 1903 (Rand McNally Business Atlas) and 1911 (Century Atlas state maps). An `Exact` field holds Hallberg opening dates for early lines. **Ends in 1911.** | Zipped ESRI shapefile `RR1826-1911Modified103123.zip` (last edited Oct 31 2023). Also on the [NBER rail data page](https://www.nber.org/research/data/transportation-economics-21st-century-rail-data) as `RR1826-1911Modified0509161.zip` (15.8 MB, checked by HEAD request) and on ICPSR 36353. [Data page](https://my.vanderbilt.edu/jeremyatack/data-downloads/); [documentation PDF](https://cdn.vanderbilt.edu/t2-my/my-prd/wp-content/uploads/sites/133/2021/02/Creating-Historical-Transportation-Shapefiles-RevisedFeb2021.pdf); [ICPSR 36353](https://www.icpsr.umich.edu/web/ICPSR/studies/36353) (page returned 403 to me) | No license stated on the data page; it asks for a citation | Rail geometry for 1903 and 1911. Missing 1912–1925, stations and interurbans. |
| Atack documentation details | Footnote 32 lists the benchmark years: "1911, 1903, 1898, 1893, 1889, 1881, 1877, 1872, 1868, 1863, 1861, 1858, 1856, 1854, 1852 and 1850". Atack suggests stations and interurbans as extensions ("there are several good maps at both the Library of Congress and in the David Rumsey collection"). | same PDF (probed text) | | |
| **Donaldson & Hornbeck network database** | Described as "U.S. Railroad Network, 1830–1920, in decadal shapefiles", with rivers, canals, sea/lake routes and county-to-county transport costs (QJE 2016) | `RR_NetworkDatabase_DH_Oct2015 (1).rar` on the [NBER page](https://www.nber.org/research/data/transportation-economics-21st-century-rail-data). The archive is larger than 350 MB (see note at end). One internal path seen: `Data\Transportation_Costs_1870_1890_allScenarios\RRtranspCost.dta`. | None stated | I did not confirm that 1910/1920 layers differ from Atack's. Built on Atack (2013). |
| **Hornbeck & Rotemberg (2024) network database** | Years not stated | `NetworkDatabase_HR_2024.rar`, same NBER page | None stated | Not inspected |
| **UNL "Railroads and the Making of Modern America"** (W. G. Thomas) | US shapefiles for 1840–1870 | [Stanford PURL](https://purl.stanford.edu/tp955sp0123) | "Free for academic and other non-commercial use"; redistribution needs permission | Too early |
| Fishlow | Antebellum (Atack uses his work as a source for early years) | — | — | Too early. No GIS found. |
| **ICC valuation maps** (Record Group 134) | Right-of-way and track maps made 1915–1920 under ICC Valuation Order No. 1 (1914) | NARA: digitized "on an ad hoc basis" ([NARA railroad valuation](https://www.archives.gov/research/transportation/railroad-valuation), [NARA railroad maps](https://www.archives.gov/research/cartographic/railroad-maps)). The B&O Railroad Museum holds 5,166 maps, partly digitized ([finding aid](https://www.borail.org/wp-content/uploads/2022/03/ICC-Val-Maps-Finding-Aid-final.pdf)). | Federal records | A precise 1915–20 snapshot, but only scattered images online. Not practical for a region. |
| Post-1911 abandonment data | — | Not found | — | Gap |

### 2. Electric interurbans
- **No vector GIS found** at national or state level.
- Indiana University: *Other proposed electric interurban railroads, 1890–1915* is a JPEG scan of an atlas page from *An atlas of Indiana* (1970). Non-commercial educational use allowed ([MIT GeoData record](https://geodata.libraries.mit.edu/record/gisogm:edu.indiana:5dbbb0f3b67c)). A Berkeley GeoData record "Electric interurban railroads" (VAC3073-M-00731) showed up in search but returned 403 ([link](https://geodata.lib.berkeley.edu/catalog/VAC3073-M-00731)). Its ID matches the same Indiana atlas series.
- **Line lists.** Hilton & Due, *The Electric Interurban Railways in America* (Stanford UP 1960; reissued 2000) is in print only ([SUP](https://sup.org/books/title/?id=681)); not full view online. Wikipedia keeps a [list of interurbans by state](https://en.wikipedia.com/wiki/List_of_interurbans).
- *McGraw Electric Railway Manual* (the "Red Book" of American street railway investments): catalog record only, [TAMU](https://libcat.library.tamu.edu/Record/in00000726804/Description); no full view found. *Electric Railway Journal* volumes are on IA, e.g. [1916](https://archive.org/stream/electricrailway471916newy/electricrailway471916newy_djvu.txt).
- **Coverage of need:** none as data. Must be digitized.

### 3. Roads before 1930
- **OPR road surveys.**
  - **1904:** OPR Bulletin 32, Eldridge, issued 1907. County tables exist: Bulletin 41 tells readers to compare county progress against "the State tables contained in Bulletin No. 32". I did not find a full-view copy ([catalog record](https://vufind-cu.folio-dev.indexdata.com/Record/b8855222/Description)). The New York 1904 state table is at [Columbia](https://dlc.library.columbia.edu/durst/cul:05qfttdz14).
  - **1909:** OPR Bulletin 41, *Mileage and cost of public roads in the United States in 1909* (1912). Full view: [HathiTrust 010558219](https://catalog.hathitrust.org/Record/010558219) and an [AgEcon PDF](https://ageconsearch.umn.edu/record/342231/files/OPR-Bulletin41.pdf). **Probed: the appendix has a table per state with one row per county**: total mileage, then improved mileage split into stone, gravel and improved earth, plus percent improved. Example: Maine Table 34, "Androscoggin 1,352 | 23.68 | 205 | 0.65 | 209.33 | 15.48". The OCR has column-alignment errors.
  - **1914:** USDA Bulletins 386–390, regional volumes. For example, [No. 388 New England](https://www.archive.org/download/publicroadmileag388unit/publicroadmileag388unit_bw.pdf) has town-level revenue tables (probed). [No. 387 Southern States](https://catalog.hathitrust.org/Record/011398163) is full view. No. 390 is a state summary ([BHL](https://biodiversitylibrary.org/bibliography/108268)).
  - **Machine-readable versions:** not found on ICPSR or elsewhere.
- **Lee (2012), *An Economic Analysis of the Good Roads Movement*** (UC Davis dissertation, ITS report UCD-ITS-RR-12-18). Builds "a cross-sectional county data set … using decennial census data and rural road data published by the Office of Public Roads", including county road expenditures ([eScholarship](https://escholarship.org/content/qt5ct198kp/qt5ct198kp.pdf)). I found no data release. These are county aggregates, not a network.
- **Twin Cities State Highway Network (1920–)**: a vector layer for the Minneapolis–St Paul region ([Berkeley GeoData](https://geodata.lib.berkeley.edu/catalog/c95016ec-811f-41d1-a72f-cf6603e86f50), [BTAA](https://geo.btaa.org/resources/c95016ec-811f-41d1-a72f-cf6603e86f50)). One region only.
- **Auto trails / Lincoln Highway:** no open GIS. The Lincoln Highway Association map does not allow reuse. OpenHistoricalMap has a project page ([OHM Lincoln Highway](https://wiki.openstreetmap.org/wiki/Open_Historical_Map/Projects/Lincoln_Highway)).
- **Pershing Map (1922)**: BPR map of defense-priority roads. The NBER highway page hosts it ([NBER highway data](https://www.nber.org/research/data/transportation-economics-21st-century-highway-data); [Wikipedia](https://en.wikipedia.org/wiki/Pershing_Map)). No vector version confirmed.
- **Federal aid (1916–):** FSU student posters digitized BPR aid by state and county ([poster 1](https://cre.fsu.edu/system/files/webform/research_symposium_webform/16101/Group_LinJ_MenoldA_MeadowsC_poster.pdf), [Cockriel 2025](https://internalfunding.research.fsu.edu/media/1815/william-cockriel_2025-fyap-poster.pdf)). These are spending data, not networks.
- **Eli, Hausman & Rhode, "The Model T"** ([NBER w31454](https://www.nber.org/system/files/working_papers/w31454/w31454.pdf); later published by Cambridge in the JEH). Uses registrations, not roads. Listed in §4.
- Jaworski, Kitchens & Nigai, "Highways and Globalization" ([NBER](https://www.nber.org/papers/w27938), [openICPSR](https://www.openicpsr.org/openicpsr/project/189261/view)) uses the modern network. It does not cover the 1920s.
- **Not found:** a published economics paper with a digitized pre-1930 road network that has surface type.

### 4. Motor vehicle registrations
- **State by year, 1900–1995, by vehicle type** (cars, buses, trucks, motorcycles): FHWA *Highway Statistics Summary to 1995*, Table MV-201 ([PDF](https://www.fhwa.dot.gov/ohim/Summary95/mv201.pdf); [download page with .xlw](https://www.fhwa.dot.gov/ohim/summary95/section2.html)). National totals are in MV-200. Public domain.
- OPR, *Automobile registrations, licenses, and revenues in the United States, 1915*: full view, [HathiTrust 011419095](https://catalog.hathitrust.org/Record/011419095).
- NBER Macrohistory national passenger-car registrations 1895–1940 ([FRED](https://fred.stlouisfed.org/data/A01108USA258NNBR)).
- **County level:**
  - Eli–Hausman–Rhode county registrations by make (Ford share), 1 Jan 1923, from Tuttle, *Automotive Statistics* (Motor List Co., 1921 and 1923). Also California counties 1907 (California Secretary of State) and 1921. Their replication package is the access route (paper, probed text).
  - Wisconsin Blue Book: 1920 licences by county ([UW digital](https://search.library.wisc.edu/digital/AQEHAMYTSP3ADT86/text/AQXOPQFXYWBQHN8G)).
  - Florida registrations 1905–1917, searchable by county ([Florida Memory](https://floridamemory.com/discover/historical_records/early-autos/using_s644.php)).
- **Coverage of need:** state-year series complete. County panel must be assembled from state blue books and reports.

---

## Part B. Scanned map and text sources to digitize

### 5. Library of Congress Geography & Map Division
- **API tested** (via WebFetch; direct curl to `www.loc.gov` got a Cloudflare 429 challenge, while `tile.loc.gov` IIIF answered curl normally):
  - `https://www.loc.gov/collections/railroad-maps-1828-to-1900/?fo=json` → **635 items**.
  - `https://www.loc.gov/maps/?q=railroad&dates=1900/1925&fa=online-format:image&fo=json` → **177**.
  - `q=road+map&dates=1900/1925` → **251**.
  - `q=highway&dates=1900/1925` → **81**. Many are National Highways Association maps 1913–1918, e.g. [item 2021668507](http://www.loc.gov/item/2021668507/).
  - `q=electric+railway` (all dates) → **14**, e.g. 1912 Los Angeles County electric and steam railway lines, and the 1899 Massachusetts railroad commissioners' electric railways map.
  - `q=interurban` → 0, which is odd. Use "electric railway".
- **IIIF pattern** (Image API 2, level 2, 512-px tiles, verified with info.json and a 35 KB JPEG): `https://tile.loc.gov/image-services/iiif/service:{gdc|gmd}:...:{id}/full/pct:{N}/0/default.jpg` and `.../info.json`. The service ID comes from the item JSON `image_url` field. Example: `https://tile.loc.gov/image-services/iiif/service:gdc:gdcwdl:wd:l_:11:53:8:wdl_11538:an069/info.json` (6018×4882 px).
- **Georeferenced:** I found no LoC georeferenced versions of these maps.
- 1920s BPR traffic-flow maps (not surface type), e.g. [North Central States 1924/25](https://www.loc.gov/item/90682086/) ([LoC blog](https://blogs.loc.gov/maps/2022/08/paving-the-way-traffic-flow-maps-from-the-1920s/)).

### 6. David Rumsey Map Collection
- About 152,500 maps and images online ([georeferenced maps page](https://www.davidrumsey.com/view/georeferenced-maps)).
- **Luna JSON API works without a key** (tested): `https://www.davidrumsey.com/luna/servlet/as/search?lc=RUMSEY~8~1&bs=50&fullData=true&q=...`. Field queries such as `pub_date=1910 AND subject="Railroad"` work. Each result carries an `iiifManifest`, e.g. `https://www.davidrumsey.com/luna/servlet/iiif/m/RUMSEY~8~1~384341~90150180/manifest` (Map of the Dixie Highway, 1915). That is a IIIF Presentation 2 manifest with image service `https://www.davidrumsey.com/luna/servlet/iiif/RUMSEY~8~1~384341~90150180`.
- **Counts, pub_date 1900–1925, all countries** (computed by summing per-year API totals):
  - subject "Railroad": 670
  - subject "Roads": 558
  - subject "Automobile": 333

  Most US items have no Country field, so I could not isolate US-only totals reliably. Examples include 1913–1915 Lincoln, Dixie and National Parks highway maps and Rand McNally Auto Trails maps (e.g. [1925 WA/OR](https://davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~2161~200067:Rand-McNally-Official-1925-Auto-Tra)).
- **Georeferenced:**
  - A CC0 metadata dump covers "~57k" georeferenced maps as of July 2022 ([Stanford PURL ss311gz1992](https://purl.stanford.edu/ss311gz1992)).
  - Georeferencing is crowdsourced through Old Maps Online / Georeferencer. 8,000+ maps were opened for georeferencing in July 2024 ([OMO news](https://help.oldmapsonline.org/en/news/2024/07/david-rumsey-maps-new-collection-ready-for-georeferencing)).
  - The site links Georeferencer v4, a KMZ and rumsey.geogarage.com tiles. No GeoTIFF bulk download is described.
- **License:** CC BY-NC-SA 3.0 per the [Stanford record](https://purl.stanford.edu/xh235dd9059) and the [about page](https://www.davidrumsey.com/about). Check per item.

### 7. State highway department official maps
- Indiana: official maps 1919 (two editions), 1920, 1921, 1923 and 1925–1929 as PDFs ([INDOT historic maps](https://www.in.gov/indot/resources/historic-maps/)).
- Oregon: annual official maps 1918–1991 at Oregon State University SCARC ([Archives West](https://archiveswest.orbiscascade.org/ark:80444/xv70486)); 1920 at [Oregon Digital](https://oregondigital.org/concern/images/df674x55r).
- Minnesota 1920 *State road map*, full view ([HathiTrust 011370856](https://catalog.hathitrust.org/Record/011370856)).
- Wisconsin 1918 trunk highway map ([Berkeley](https://geodata.lib.berkeley.edu/catalog/p16022coll230:1941)) and 1920 ([UW GeoData](https://geodata.wisc.edu/catalog/5e996fee-9d41-4eea-bad7-2347ba08c1fc/citation)).
- Kansas 1918 ([FHSU](https://archivesspace.fhsu.edu/repositories/3/archival_objects/5719)); California 1920 ([Yale](https://digital.library.yale.edu/catalog/15821493/citation)); Texas 1920 ([TAMU](https://libcat.library.tamu.edu/Record/in00001194649/Description)).
- **Surface type:**
  - A Minnesota history says early maps first noted paving in text, then used "solid lines for paved, dashed for gravel and earth". Minnesota also issued 1922 "Condition Report" maps ([streets.mn](https://streets.mn/2018/04/13/a-history-of-minnesotas-highways-part-three/)).
  - MSU's Clason dating guide reports commercial legends of "Highly Improved Roads" (1923), "Paved and [Hard] Surfaced Roads" (1924), and gravel categories from 1926 (search snippet; [guide](https://lib.msu.edu/exhibits/clason/datingguide), page did not render for me).
  - I did not inspect legends myself. Check them map by map.
- **Machine access:** mixed. PDFs (Indiana), CONTENTdm/IIIF portals (Berkeley/UMN/BTAA), HathiTrust page images. Not georeferenced as far as I found.

### 8. Automobile Blue Books and route guides
- **Publication history:** one volume a year through 1906, 3 volumes in 1907, 12 in 1921, consolidated to 4 in 1922, last edition 1929, full US coverage by 1915 ([Wikipedia](https://en.wikipedia.org/wiki/Automobile_Blue_Book)).
- **Regional schemes, from front-matter OCR (probed):**
  - 1910: Vol 1 New York & Canada; Vol 2 New England & eastern Canadian provinces; Vol 3 NJ, PA, DE, MD, DC & southeastern states; Vol 4 Middle Western states.
  - 1915: Vol 1 New York and Canada; 2 New England; 3 New Jersey, Pennsylvania and South; 4 Middle West; 5 Mississippi River to Pacific Coast.
  - 1920: Vol 3 NJ, PA, MD, DE, DC, VA, WV ([Newberry](https://collections.newberry.org/archive/-2KXJ8ZSVNUNUN.html)); Vol 4 IN, KY, MI, OH. Vols 6 (FL/GA/AL), 7–10 (West) by OCR state frequency.
- **Full view on Internet Archive** (Newberry Library scans unless noted). The list comes from the IA advancedsearch API. Region tags come from the front-matter OCR (most common state names; approximate where marked "~").
  - 1908 v2 (~New England/NY) `case_gv1024_a92_1908_vol_2`
  - 1910 v1 NY & Canada `case_gv_1024_a92_1910_vol_1`; v2 `case_gv1024_a92_1910_v_2`; v3 `baskes_gv1024_a92_1910_vol_3`
  - 1911 v1 `case_gv1024_a92_1911_v_1`; v4 (Midwest) `baskes_gv1024_a92_1911_v_4`
  - 1912 v1 `baskes_gv1024_a92_1912_vol_1`; 1912 v4 (UIUC) `automobilebluebo1912unse`
  - 1913 v4 (Midwest) `case_gv1024_a92_1913_v_4`
  - 1914 v1 `case_gv1024_a92_1914_v_1`; v2 `case_gb1024_a92_1914_v_2`; v4 `case_gv1024_a92_1914_v_4`
  - 1915 v2 `case_gv1024_a92_1915_v_2`; v3 `case_gv1024_a92_1915_v_3`; v4 `case_gv_1024_a92_1915_v_4` and `baskes_gv1024_a92_1915b_v_4`
  - 1916 v1 `case_gv1024_a92_1916_v_1`; v2 `baskes_gv1024_a92_1916_vol_2`; v3 `baskes_gv1024_a92_1916_v_3`
  - 1917 v2 `case_gv1024_a92_1917_v_2`; v3 (NJ, PA, MD, DE) `case_gv1024_a92_1917_v_3`; v4 (OH/IN/MI) `case_gv1024_a92_1917_vol_4`; v5 (~IA/WI/KS/IL) `case_gv1024_a92_1917_vol_5`; UIUC 1917 v5 `automobilebluebo1917unse`
  - 1918 v1 `case_gv1024_a92_1918_vol_1`; v2 `case_gv1024_a92_1918_v_2`; v8 (~UT/NV/CA/AZ) `case_gv1024_a92_1918_vol_8`
  - 1919 v2 `baskes_gv1024_a92_1919_v_2`; v6 (~FL/GA/AL) `case_gv1024_a92_1919_vol_6`
  - 1920 v1 `baskes_gv1024_a92_1920b_vol_1`; v2 `case_gv1024_a92_1920_vol_2`; v3 `case_gv1024_a92_1920_vol_3`; v4 `case_gv1024_a92_1920_v_4`; v6 (~FL/GA/AL/MS) `case_gv1024_a92_1920_v_6`; v7 (~CO/TX/KS/OK/NE) `case_gv1024_a92_1920_v_7`; v8 (~UT/ID/CA) `case_gv1024_a92_1920_vol_8` and BYU `officialautomobi00unse`; v9 (~WA/ID/OR) `case_gv1024_a92_1920_vol_9`; v10 (~UT/ID/CO/MT/WY) `case_gv1024_a92_1920_vol_10`
  - 1921 v1 `case_gv1024_a92_1921_vol_1`; v9 (BYU; West & western Canada) `officialautomobi00unse_0`
  - 1923 v2 (UIUC) `automobilebluebo1923unse`

  URL pattern: `https://archive.org/details/{id}`. OCR text: `https://archive.org/download/{id}/{id}_djvu.txt` (about 3.7 MB per volume; whole PDFs are about 78 MB, so do not bulk-download PDFs).
- **HathiTrust full view:** 1909 v4 and 1910 v4 (Wisconsin), 1911 v1 and v2 (Princeton) ([record 008904411](https://catalog.hathitrust.org/Record/008904411)); 1922 v1 New York & New England ([record 102665681](https://catalog.hathitrust.org/Record/102665681)).
- **OCR probe (1920 Vol 4):** route headers carry the total mileage, the via towns and surface text. Running directions use two mileage columns (total, between points) with town names. Example: "52.4 2.6 Valparaiso, Main & Franklin Sts., court house on right … 52.8 0.4 4-corners, at end of brick". Errors seen: "Ill." read as "111."; "48.8" read as "48 8".
- **Goodrich route books (1914–1918):** HathiTrust copies are listed on the [Online Books Page](https://onlinebooks.library.upenn.edu/webbin/who/B%2eF%2e%20Goodrich%20Company%2e%20National%20Touring%20Bureau), including New Jersey 1914, New England South 1915 and the 1916 tour book. Also NYPL New York 1915 ([NYPL](https://rp-digitalcollections.nypl.org/items/a0990560-5b87-0131-d7ac-58d385a7bbd0)), Yale Texas c1914 ([Yale](https://collections.library.yale.edu/catalog/17379968)) and [Northern California c1918](https://catalog.hathitrust.org/Record/102711892).
- AAA guides: not researched beyond the Blue Book, which carried AAA's endorsement.

### 9. Railway guides and manuals
- **Official Guide of the Railways**, full view on HathiTrust ([record 007328570](https://catalog.hathitrust.org/Record/007328570): 1900, 1901, 1905–1912, 1923; [record 000046063](https://catalog.hathitrust.org/Record/000046063): adds 1915 and 1919). Post-1930 issues are search-only. June 1921 issue PDF at [cprr.org](http://cprr.org/Museum/Books/I_ACCEPT_the_User_Agreement/Official_Rail_Guide_1921.pdf).
- **Poor's Manual of Railroads**, full view on HathiTrust for 1901–1917 and 1919–1924 ([record 000636903](https://catalog.hathitrust.org/Record/000636903)). Gives mileage by company with maps.
- ICC *Statistics of Railways in the United States* (annual; mileage by state): volumes exist (e.g. a reprint of the 12th report via [Forgotten Books](https://forgottenbooks.com/de/download/TwelfthAnnualReportontheStatisticsofRailwaysintheUnitedStates_11086808.pdf)). I did not verify HathiTrust full-view holdings.
- State railroad commission reports: not surveyed state by state. Example: Massachusetts 1899 electric railways map (LoC, above).

### 10. USGS historical topographic maps (topoView)
- **Bulk metadata** (17.5 MB zip, probed): `https://prd-tnm.s3.amazonaws.com/StagedProducts/Maps/Metadata/historicaltopo.zip` (186,059 sheets).
  - **10,603 sheets** have date_on_map (else imprint year) in 1900–1925, **all with a GeoTIFF URL** (georeferenced).
  - By scale: 1:62,500 = 7,500 sheets (1,895 distinct cells); 1:125,000 = 1,860 (458 cells); 1:31,680 = 558; 1:48,000 = 359; 1:24,000 = 175; 1:250,000 = 105.
  - Most sheets by state: NY 1,525, CA 1,396, PA 719, WV 513, OH 445, TX 435, IL 358, MD 327. Few in KS (27), NE (35), ND (21) and IA (77).
  - Format: GeoTIFF 300 dpi with embedded georeferencing ([topoView help](https://ngmdb.usgs.gov/topoview/help/); [USGS FS 2011-3009](https://pubs.usgs.gov/fs/2011/3009/pdf/fs2011-3009.pdf)).
- **Roads:** shown on these sheets, and Uhl et al. extracted roads from 1:62,500 sheets c.1900–1950. USGS says there is no single document of historical symbols ([USGS FAQ](https://www.usgs.gov/faqs/where-can-i-find-topographic-map-symbol-sheet)). I did not confirm whether 1900–1925 legends distinguish surface type.

### 11. Sanborn maps
Fire-insurance plans of town built-up areas. Not useful for intercity networks; I did not research them further.

---

## Part C. Methods precedents (2018–2026) and reported accuracy

| Work | Task / data | Reported accuracy |
|---|---|---|
| Uhl, Leyk, Chiang & Knoblock 2022, *CEUS* 94:101794 ([arXiv](https://arxiv.org/abs/2202.04883), [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC9030764)) | Infers which modern road segments existed on 42–53 georeferenced USGS 1:62,500 sheets (1890–1950) using color clustering. No deep learning. 300k segments, 50k km. Cannot tell roads from railroads. | F1 "up to 0.95" (NY 1950: P 0.97, R 0.93). Worst: AL 1920, P 0.69, R 0.36, F1 0.48 (coarse black-and-white style). |
| Chiang, Duan, Leyk, Uhl & Knoblock 2020; Duan et al. 2018 AutoCarto ([Springer chapter](https://link.springer.com/chapter/10.1007/978-3-319-66908-3_4)) | Deep-learning railroad and waterline extraction from USGS maps | Exact figures not found. Slides say extraction was "reliable" ([UCGIS slides](https://www.ucgis.org/assets/docs/Symposia/weiweiduan.pdf)). |
| Hosseini et al., MapReader ([arXiv 2111.15592](https://arxiv.org/abs/2111.15592)) | Patch classification of "railspace" and buildings on ~16k 19th-century Ordnance Survey sheets (30.5M patches) | Best model F1-macro 96.74% on validation. The model actually used had railspace F1 92.31% (probed PDF). |
| Xia, Jiao & Hurni 2023, GeoAI '23 ([ETH](https://www.research-collection.ethz.ch/items/532f22e8-e4e3-43d5-b4fb-29eb9bc661d9)) | Railway detection on Swiss Siegfried and Old National maps; contrastive pretraining | Comparable to fully supervised with only 2.5% of the labels |
| Mühlematter et al. 2024 ([arXiv 2410.02250](https://arxiv.org/abs/2410.02250)) | Road extraction and classification on Siegfried sheets from synthetic training data | Completeness >94%, correctness >92% for road class 2 |
| Few-shot segmentation with vision foundation models 2025 ([arXiv 2506.21826](https://arxiv.org/abs/2506.21826v1)) | Siegfried railway and vineyard segmentation | Reported in mIoU; numbers not extracted |
| Kim, Chiang et al. 2023, mapKurator ([arXiv 2306.17059](https://arxiv.org/abs/2306.17059v2), [GitHub](https://github.com/knowledge-computing/mapkurator-system)) | Text spotting and linking on 60k+ Rumsey maps (100M+ labels) | No accuracy numbers in the paper. The Rumsey text dataset says output "has not been verified … will contain significant errors" ([PURL](https://purl.stanford.edu/wc461hp2261)). |
| Kirsanova, Chiang & Duan 2025 ([arXiv 2510.08385](https://arxiv.org/abs/2510.08385)) | Legend-item detection on USGS/DARPA maps with LayoutLMv3 + GPT-4o in-context learning | 88% F1, 85% IoU |
| Uhl/Leyk settlement extraction (IEEE Access 2020) ([CU Scholar](https://scholar.colorado.edu/downloads/q524jq02g)) | Weakly supervised CNN for buildings on USGS maps 1893–1949 | "high degrees of completeness" (search snippet only) |
| **MapBench** (Xing et al. 2025, [arXiv 2503.14607](https://arxiv.org/html/2503.14607v1)) | Vision-language model route finding on 100 maps (1,600 queries) | Path length ratio to optimal ≈1.4–2.8 for GPT-4o (best). Chain-of-thought missing-path rates up to 48% (GPT-4o mini). |
| **MapEval** ([arXiv 2501.00316](https://arxiv.org/abs/2501.00316)) | 700 map questions, 30 models | No model above 67%; all more than 20 points below humans |
| **CartoMapQA** (KDDI/USC, SIGSPATIAL '25, [arXiv 2512.03558](https://arxiv.org/html/2512.03558v1)) | Cartographic map understanding | Best (o3): 33.8% shortest-route match, 37.8% connected routes. Gemini 18.4% / 27.3%. "Unconnected roads" was the top error (26%). Symbol recognition 65.2% (best). Line and area features worse than point symbols. |
| MAPWise ([arXiv 2409.00255](https://arxiv.org/pdf/2409.00255)) | Map question answering | GPT-4o generally best (qualitative) |
| Semap benchmark, Petitpierre 2026 ([arXiv 2603.05037](https://arxiv.org/abs/2603.05037)) | Multi-collection map segmentation, 1,439 patches | No numbers in the abstract |

**Takeaway.** Segmentation of linear features on a *single, consistent map series* reaches F1 or completeness around 0.9–0.95, but needs labels or synthetic data per series, and performance drops on coarse black-and-white sheets. General vision-language models are poor at line-following and connectivity, with roughly 30–40% connected routes at best. They are decent at reading text and legends (~88% F1). That is why the recommendation favours parsing route-guide text over extracting lines from maps.

---

### Note on probing
While probing the Donaldson–Hornbeck RAR on NBER, my byte-range request was ignored and about 350 MB downloaded before I stopped it. That is more than the 50 MB limit for this task. I deleted the partial file at once. The only thing taken from it is one internal file path.
