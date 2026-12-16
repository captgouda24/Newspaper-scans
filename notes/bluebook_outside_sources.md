# Blue Book road network: outside validation sources and HathiTrust gap list (DRAFT, 2026-12-16)

Scope: a year-by-year US road network for 1908–1923, built from transcribed Automobile Blue Book (ABB) and Goodrich
route books. Part A lists outside sources that could check the network's mileages, topology and surface. Part B
ranks the HathiTrust-only ABB volumes by the coverage gaps they would fill.

How this was gathered:
- Web search; archive.org advancedsearch and metadata API.
- HathiTrust **catalog** Bibliographic API (`catalog.hathitrust.org/api/volumes/brief/...`). babel.hathitrust.org
  was not touched. The catalog *search* page returned "Blocked from HathiTrust" (403 challenge) and was not retried.
- The Google Books API returned 429 (daily quota), so no Google Books ID for an ABB volume could be confirmed.
- This note builds on `notes/infrastructure_sources.md`, `notes/national_network_plan.md` and
  `notes/bluebook_focus_plan.md`. It does not repeat their railroad material.

**Copyright.** Anything published in the US before 1 Jan 1931 is now public domain (works from 1930 entered the
public domain on 1 Jan 2026). That covers every guide, map and report below, including the 1924 Lincoln Highway
guide and the 1926 AASHO map. US federal publications (BPR/OPR, USGS, the Joint Board) are public domain anyway.
The reuse limits that remain are on modern derived products: OpenHistoricalMap (CC BY-SA/ODbL), Wikipedia (CC
BY-SA), and LHA web maps (all rights reserved).

---

## Part A — outside validation sources

### A1. Lincoln Highway (a single trunk route through OH, IN, IL, IA, NE; checks town-to-town mileage and alignment)

| Source | Year | Where | Format | Validates | Effort / notes |
|---|---|---|---|---|---|
| *Complete Official Road Guide of the Lincoln Highway*, 1st ed. | 1915 | No online scan found. LHA lists it ([resources](https://lincolnhighwayassoc.org/resources)); reprint (Pleiades 1984) sold by the LHA. | print | town list + cumulative miles, NY–SF | Only obtainable in print. |
| same, 2nd ed. | 1916 | HathiTrust **njp.32101078167374** (record [009037288](https://catalog.hathitrust.org/Record/009037288); API: `pd`, Full view). Google Books **UkJOAAAAYAAJ** ([link](https://books.google.com/books?id=UkJOAAAAYAAJ&pg=PP1); ID cited by the LHA, not checked, because of the API quota). | scan | town-by-town miles per state; matches the ABB 1916 panel year | The Google Books copy avoids babel. |
| same, 3rd ed. | 1918 | archive.org [`completeofficial1918unse`](https://archive.org/details/completeofficial1918unse) (already on our HF dataset) | scan + OCR | as above, 1918 | Easy. Already on HF. |
| same, 4th ed. | 1921 | No online copy found | — | — | — |
| same, 5th ed. | 1924 | No free scan. The Henry Ford holds a copy ([THF](https://www.thehenryford.org/collections/explore/artifact/365732)); Patrice Press reprint 1993. archive.org `completeofficial0000linc` (Andesite 2017 reprint) is lending-only and its edition is not stated. | print | 1924 alignment (post-realignments) | Public domain now, but only in print or lending copies. |
| Iowa "Mileage at a Glance" (LHA sheet, c.1913–15), transcribed | c.1915 | State Historical Society of Iowa primary-source set ([transcription PDF](https://history.iowa.gov/sites/default/files/history-education-pss-highway-road-transcription.pdf), [item page](https://history.iowa.gov/history/education/educator-resources/primary-source-sets/history-iowas-highways/complete-official)) | text (OCR-ish; garbled) | IA cumulative miles, Clinton–Council Bluffs | Small. Check it against the scan. |
| State mileage totals in Wikipedia [Lincoln Highway](https://en.wikipedia.org/wiki/Lincoln_Highway) | various | web | text | state-level route length only | Coarse. |
| Gladding, *Across the Continent by the Lincoln Highway* | 1915 | archive.org [`acrosscontinentb00glad`](https://archive.org/details/acrosscontinentb00glad) | scan | narrative with some distances | Low value. |
| LHA, *The Lincoln Highway: the story of a crusade* | 1935 | archive.org [`lincolnhighwayst00lincrich`](https://archive.org/details/lincolnhighwayst00lincrich) | scan | history of realignments and length changes 1913–1928 | Context only. |
| National Highways Ass'n, *Fifty thousand miles of national highways … with the alignment of the Lincoln Highway* (Westgard/Mulford map) | 1915 | archive.org [`fiftythousandmil00mulf`](https://archive.org/details/fiftythousandmil00mulf) | map scan | topology of 1915 proposed national trunk routes | Needs georeferencing. Topology check only. |

**No machine-readable town-by-town Lincoln Highway mileage table was found.** That includes lincolnhighwayassoc.org,
whose site is "all rights reserved" with no data download; its interactive map is not reusable (see
`notes/infrastructure_sources.md`). The OpenHistoricalMap
[Lincoln Highway project](https://wiki.openstreetmap.org/wiki/Open_Historical_Map/Projects/Lincoln_Highway) has no
stated completion status. The practical route is to transcribe the 1916 and 1918 guides with our own lane. Their
format is close to the ABB's: running miles between named towns. Comparing them with ABB 1916–1918 OH, IA and NE
routes gives a clean, independent mileage test along one long corridor.

### A2. The 1925–26 US numbered system (checks topology and coverage at the end of the panel)

| Source | Where | Format | Validates | Effort / licence |
|---|---|---|---|---|
| **AASHO, *United States System of Highways adopted for uniform marking*, 11 Nov 1926** (USGS-printed map, 43×71 cm) | archive.org [`CAT31443354`](https://archive.org/details/CAT31443354) (USDA NAL; "not in copyright"); also [Wikimedia Commons scan](https://commons.wikimedia.org/wiki/File:United_States_System_of_Highways_Adopted_for_Uniform_Marking_by_the_American_Association_of_State_Highway_Officials.jpg) | map scan | which town pairs were on a US route in 1926: an edge-existence check for 1923 links | Moderate. Georeference it, then match control towns. PD (US Gov). |
| **Report of the Joint Board on Interstate Highways, 30 Oct 1925** | Wikisource full transcription ([page](https://en.wikisource.org/wiki/Report_of_Joint_Board_on_Interstate_Highways_October_30,_1925)); scan on Commons (`Report_of_Joint_Board_on_Interstate_Highways.pdf`, plus a separate Appendix VI PDF) | text + scan | **Appendix VI** lists every proposed US route as an ordered list of control towns (e.g. "No. 23: Mackinac, Alpena, Bay City, Flint, Ypsilanti, Toledo, Marion, Columbus, Chillicothe, Portsmouth"). Tables I–III give **certified state-highway and federal-aid mileage by state** (total 2,862,197 certified rural miles; 200,347 federal-aid; 81,096 selected). | **Easy, and the best topology check.** The text is already machine-readable. Parse the town sequences into edges and test that each consecutive pair is connected in the 1923 graph. No per-route mileage. PD. |
| FHWA history pages on the numbering ([part E](https://highways.dot.gov/highway-history/general-highway-history/part-4-named-trails-us-numbered-highways/part-e), [names & numbers](https://highways.dot.gov/highway-history/general-highway-history/names-numbers-origins-us-numbered-highway-system)) | web | text | context; ~75,800 mi final system | — |
| Wikipedia [List of US Numbered Highways](https://en.wikipedia.org/wiki/List_of_United_States_Numbered_Highways) and per-route articles (many give "1926 routing" and termini); [1926 Iowa highway renumbering](https://en.wikipedia.org/wiki/1926_Iowa_highway_renumbering) | web | text | 1926 termini; Iowa primary-road ↔ US mapping | Easy, but secondary; CC BY-SA. |
| OpenHistoricalMap [US Highways project](https://wiki.openstreetmap.org/wiki/OpenHistoricalMap/Projects/United_States/Highways) | OHM | vector (partial) | 1926 alignments where someone has entered them | Coverage undocumented and probably patchy; ODbL. |
| **GIS of the 1926 US routes** | — | — | — | **Not found.** No academic or Wikipedia/OSM shapefile of the 1926 system turned up. The closest is building one from the 1926 map plus Appendix VI. |

### A3. State highway departments and BPR/OPR mileage statistics (aggregate surface and length checks)

**National and state statistics (federal; PD):**

| Source | Year of data | Where | Unit | Validates |
|---|---|---|---|---|
| OPR Bulletin 41, *Mileage and cost of public roads in the US in 1909* | 1909 | archive.org [`mileagecostofpub41penn`](https://archive.org/details/mileagecostofpub41penn); [AgEcon PDF](https://ageconsearch.umn.edu/record/342231/files/OPR-Bulletin41.pdf); HathiTrust [010558219](https://catalog.hathitrust.org/Record/010558219) | **county**: total, stone, gravel, improved-earth miles | Share of ABB route-miles marked macadam/gravel vs. the county improved share, around 1909–11. Already queued nationally (`prompts/national/opr_county_v1.md`). |
| USDA Bulletin 390, *Public road mileage and revenues in the US, 1914* (state summary) | 1914 | archive.org [`publicroadmileag390unit`](https://archive.org/details/publicroadmileag390unit) (20 pp.) | **state**: total and surfaced miles by type | State surfaced share in 1914. Small; easy to transcribe. |
| USDA Bulletins 386–389 (regional 1914 volumes) | 1914 | e.g. [No. 388 New England](https://archive.org/details/publicroadmileag388unit); [No. 387 South](https://catalog.hathitrust.org/Record/011398163) | county/town | County detail for 1914. The Middle West volume should be checked on archive.org (`publicroadmileag38*`). |
| **USDA Dept. Bulletin 1279, Andersen, *Rural highway mileage, income and expenditures, 1921 and 1922*** (1925) | 1921, 1922 | archive.org [`ruralhighwaymile1279ande`](https://archive.org/details/ruralhighwaymile1279ande) ([PDF](https://ia803201.us.archive.org/17/items/ruralhighwaymile1279ande/ruralhighwaymile1279ande.pdf)); 96 pp., "chiefly tables" | **state**: rural mileage by surface type (earth, sand-clay, gravel, macadam, bituminous, concrete, brick) and by system (state vs. local) | **Best aggregate surface check for the end of the panel.** Compare ABB/Goodrich surface-field shares in 1920–23 with each state's state-system surface mix. |
| BPR compilation, "Mileage of State highway systems, by States, 1923–55" | 1923– | ROSA P [dot_72968](https://rosap.ntl.bts.gov/view/dot/72968/dot_72968_DS1.pdf); 1923–45 summary in [dot_66326](https://rosap.ntl.bts.gov/view/dot/66326/dot_66326_DS1.pdf) | state | Length of each state system (the route-guide network should be of the same order or larger). |
| FHWA *Highway Statistics Summary to 1995*, HM-210 (1921–1995 national, by jurisdiction) | 1921– | [FHWA section V](https://www.fhwa.dot.gov/ohim/summary95/section5.html), [hm210.pdf](https://www.fhwa.dot.gov/ohim/summary95/hm210.pdf) | national | National totals only. |
| *Historical Statistics of the US*, Millennial ed., Df187–192 (rural roads by jurisdiction 1921–) and Df213–217 | 1904– | [HSUS Df187](https://hsus.cambridge.org/HSUSWeb/toc/treeTablePathIdDf187-192.html), [Df213](https://hsus.cambridge.org/HSUSWeb/toc/treeTablePathIdDf213-217.html) | national | Paywalled; national only. |

**Focus-state sources** (maps and reports; all pre-1931, so PD; most are scans):

| State | Source | Where | Validates |
|---|---|---|---|
| IA | Iowa DOT *Historical Iowa transportation maps*: official state maps from 1919 on, and the 1914–1925 registered-routes map | [Iowa DOT historical maps](https://iowadot.gov/maps/Digital-maps/Other-maps/Historical-Iowa-Transportation-Maps); [1919 map PDF (publications.iowa.gov 43039)](https://publications.iowa.gov/43039); archive.org [`19141925IowaHistoricHighwayMap`](https://archive.org/details/19141925IowaHistoricHighwayMap) | The registered named routes (River-to-River, Lincoln, etc.) as the IA auto-trail topology, 1914–25. The 1919 map shows the primary road system. |
| IA | *Map of Iowa primary road system: work completed or under contract, 1 Dec 1922* (UMN); *Official map primary road system* 1925 and 1926 (UNI Rod Library) | [UMN via MIT GeoData](https://geodata.libraries.mit.edu/record/gisogm:edu.umn:481d2be172df); [UNI 770](https://scholarworks.uni.edu/rodmaps/770), [UNI 769](https://scholarworks.uni.edu/rodmaps/769) | **Surface (paved/graveled) by segment, 1922 and 1925**: a direct check on the ABB 1920–23 surface field for IA. |
| IA | Huebinger, *Pocket automobile guide for Iowa* (every road) | HathiTrust mdp.39015064566030 (`pd`, Full view; babel only) | Independent 1915 IA route book with mileages. |
| OH | Ohio auditor, *Report on economic highway survey of Ohio* | archive.org [`reportoneconomic0000ohio`](https://archive.org/details/reportoneconomic0000ohio) (1920, 122 pp., open) | Ohio state and inter-county highway mileage and condition around 1919–20. Not yet inspected. |
| OH | *Report of a survey of transportation on the State highway system of Ohio* (BPR/Ohio, 1927) | archive.org [`CAT10503979`](https://archive.org/details/CAT10503979) (180 pp.) | Traffic and surface of the OH state system just after the panel. Mostly 1925–26 traffic counts. |
| OH | Ohio State Highway Dept. inter-county highway maps (1912 *Map of Ohio showing inter-county highways*; Cowen 1919 state highway map, OSU) | [OSU via BTAA](https://geo.btaa.org/catalog/osu-5425kk90z) / [Berkeley](https://geodata.lib.berkeley.edu/catalog/osu-4t64h041s); Wikipedia [Numbered highways in Ohio](https://en.wikipedia.org/wiki/Numbered_highways_in_Ohio) cites the 1912 map | The inter-county / main-market system as an OH topology check. |
| OH | Mendenhall's guide and road map of Ohio, 1915; Goodrich *Ohio* route book 1916 (HathiTrust hvd.32044122070808, `pd`) | archive.org [`mendenhallsguide00unse`](https://archive.org/details/mendenhallsguide00unse) (on HF) | Independent 1915–16 OH mileages. |
| MI | State Highway Dept. trunk-line maps (1 Jul 1919, lower and upper peninsula; Jan 1920 official trunk-line map); biennial-report maps | MSU [1919 map page](https://img.lib.msu.edu/exhibits/map/MIRoadMaps/1919_up.htm), [MSU Michigan road maps exhibit](https://lib.msu.edu/exhibits/miroadmaps/part5); Archives of Michigan ([folder](https://michigan.access.preservica.com/uncategorized/SO_5f9c3004-8539-41d1-b406-781d95307bca)) | MI trunk-line topology in 1919–20, around when M-numbers were posted. Wikipedia's [Michigan trunkline list](https://en.wikipedia.org/wiki/List_of_state_trunkline_highways_in_Michigan) gives designation dates. [michiganhighways.org auto-trails table](https://www.michiganhighways.org/indepth/auto_trails2.html) lists named MI auto trails, 1920–23 (text; a hobby site). |
| KS | *Biennial report of the Kansas Highway Commission* (1st, 1917–18, and later) | archive.org [`biennialreportk00kansgoog`](https://archive.org/details/biennialreportk00kansgoog) (313 pp., open) | KS state-road and federal-aid mileage, 1917–19. KS is the weakest-covered focus state, so this matters. |
| KS | Rand McNally *Official 1922 Auto Trails Map, District 12* (PDF) | Wichita State SOAR ([item](https://soar.wichita.edu/items/1ba0e523-c834-4501-8f7d-25ea817f39ea)) | Named-trail topology plus printed mileages, KS 1922. |
| NE | Mid-West Map Co., *Highway map and guide of Nebraska* (c.1920) | Rumsey [24094.920009](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~24094~920009); archive.org `dr_highway-map-and-guide-of-nebraska-…-00924009` | NE trail topology around 1920, with mileages. |
| NE/KS | Rand McNally Auto Trails, southern NE / KS / eastern CO, 1924 | [UNL MediaCommons / Rumsey 201708.3000668](https://mediacommons.unl.edu/luna/servlet/detail/RUMSEY~8~1~201708~3000668:AutoTrails-Map,-Southern-Nebraska,-) | NE and KS topology and mileage, 1924. |

### A4. Existing academic historical road GIS, pre-1930 (findings: very little)

- **No national pre-1930 US road GIS exists**, whether auto trails, ABB/Goodrich-derived or 1926 US routes. The
  earlier search (`notes/infrastructure_sources.md`) and this one agree.
- **Twin Cities State Highway Network 1920–1995**, a vector layer for the MSP region only
  ([Berkeley](https://geodata.lib.berkeley.edu/catalog/c95016ec-811f-41d1-a72f-cf6603e86f50)). It is the only true
  1920s road vector found.
- **Rand McNally Auto Trails district maps, 1917–26**, are scans only: Rumsey; UMN and Berkeley
  ([MN 1919](https://geodata.lib.berkeley.edu/catalog/p16022coll247:215),
  [district 9, 1923](https://geodata.lib.berkeley.edu/catalog/p16022coll247:186)); Wichita State for KS. Allmaps
  georeferencing exists for some Rumsey sheets (`notes/maps_sources_inventory.md`).
- **Clason 1926 state maps** are being georeferenced in this project (`notes/national_network_plan.md`). They are
  already used as a check (IA 13/16 town pairs within 15%).
- **Morin & Swisher, "The effect of infrastructure investment…"**
  ([PDF](http://www.columbia.edu/~mm3509/docs/Morin_and_Swisher_Roads.pdf)) digitize US road maps for **1930–1940**
  to build county market access. It is the nearest economics precedent. It starts after our panel ends, but it
  could serve as a 1930 benchmark if their data are released.
- **Lee (2012), *An Economic Analysis of the Good Roads Movement*** (UC Davis;
  [eScholarship](https://escholarship.org/content/qt5ct198kp/qt5ct198kp.pdf)): a county panel built from OPR
  mileage, with no network.
- **History and cartography of the Blue Books:** Bauer, "The Official Automobile Blue Book, 1901–1929: Precursor
  to the American Road Map", *Cartographic Perspectives* 62 (2009)
  ([article](https://cartographicperspectives.org/index.php/journal/article/view/cp62-bauer)). Akerman,
  "Twentieth-century American road maps and the making of a national motorized space" (2006;
  [UW draft](https://geography.wisc.edu/histcart/wp-content/uploads/sites/12/2017/04/06akerman.pdf)). These are
  useful for citing how ABB routes were compiled (AAA clubs) and for the volume and territory history. Neither
  builds a dataset.
- **No published economics paper was found that digitizes ABB or Goodrich routes.** This project would appear to be
  the first.

### A-summary: the best validation sources, ranked

1. **Joint Board 1925 report, Appendix VI** (Wikisource text): ordered control-town lists for every proposed US
   route. Tests **topology/connectivity** of the 1923 graph (each consecutive pair should be reachable along short
   paths). Tables I–III add state-system mileage. Easy, machine-readable, PD.
2. **AASHO US System of Highways map, Nov 1926** (archive.org `CAT31443354`): **edge existence** of trunk links
   at the panel end. Needs georeferencing. PD.
3. **Lincoln Highway official guides, 1916 (Google Books UkJOAAAAYAAJ / Hathi njp) and 1918 (archive.org, on
   HF)**: independent **town-to-town mileage** along OH–IA–NE, in the same years as the ABB volumes. Needs
   transcription with our existing lane. PD.
4. **USDA Bulletin 1279 (1921–22) + Bulletin 390 (1914) + OPR Bulletin 41 (1909)**: **surface mix and total
   mileage** by state (1909 by county), to validate the surface field in aggregate at three dates. Tables; PD.
5. **Iowa primary-road maps 1919/1922/1925 and the KS Highway Commission biennial reports**: state-level
   **surface by segment** (IA) and **mileage** (KS), for the focus states.

---

## Part B — HathiTrust gap filling

### B1. What is transcribed now (41 archive.org volumes in `data/maps/bluebook_shards.csv`)

ABB volumes by year (region per the shards' `region` column; † = focus state is only in extension routes):

| Year | v1 NY | v2 New Eng. | v3 Mid-Atl./South | v4 Middle West (OH, MI …) | v5 Upper Miss. (IA …) | v6 SE | v7 SW plains (NE, KS …) | v8 CA/NV/UT/AZ | v9 Pac. NW | v10 N. plains (KS, NE …) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1908 | | ✔ | | | | | | | | |
| 1910 | ✔ | ✔ | ✔ | | | | | | | |
| 1911 | ✔ | | | ✔ (OH MI IA NE KS) | | | | | | |
| 1912 | ✔ | | | ✔ (OH MI; no IA) | | | | | | |
| 1913 | | | | ✔ (OH MI, IA†) | | | | | | |
| 1914 | ✔ | ✔ | | ✔ (OH MI, IA†) | | | | | | |
| 1915 | | ✔ | ✔ (incl. South) | ✔ (OH MI, IA†) | | | | | | |
| 1916 | ✔ | ✔ | ✔ | | | | | | | |
| 1917 | | ✔ | ✔ | ✔ (OH MI) | ✔ (IA, NE† KS†) | | | | | |
| 1918 | ✔ | ✔ | | | | | | | | |
| 1919 | | ✔ | | | | ✔ | | | | |
| 1920 | ✔ | ✔ | ✔ | ✔ (OH MI) | | ✔ | ✔ (NE KS) | ✔ | ✔ | ✔ (NE KS) |
| 1921 | ✔ | | | | | | | | ✔ (incl. NE) | |
| 1923 | | ✔ "Eastern & Southern" (incl. OH, IN, IL, KY) | | | | | | | | |

Goodrich: Northern California 1915 (2 books) and New York 1916.

Focus-state coverage implied by the table:
- OH: 1911–15, 1917, 1920, 1923.
- MI: 1911–15, 1917, 1920 (none after 1920).
- IA: 1911 and 1917 properly; 1913–15 only as extensions; 1920 only as extensions in v7/v10.
- NE: 1911, 1917†, 1920, 1921.
- KS: 1911†, 1917†, 1920.

**Biggest holes:**
- (i) **Everything west of the Mississippi before 1917**, except 1911 v4. There is no 1912–1916 IA/NE/KS volume.
- (ii) **1916, 1918, 1919, 1921, 1922 for OH and MI.**
- (iii) **1918–19 for IA, NE and KS.**
- (iv) **The West Coast before 1920.**
- (v) **The South 1911–14 and 1921–22.**
- (vi) **Any 1922–24 volume for MI, IA, NE or KS.**

**Free win (no HathiTrust needed).** archive.org [`automobileblueb01unkngoog`](https://archive.org/details/automobileblueb01unkngoog)
is **1918 v3** (NJ/PA/South; a Google/Harvard scan) and is in the inventory but **not sharded**. Sharding it closes
the 1918 v3 cell. Also open but unsharded: `baskes_gv1024_a92_1915b_v_4`, `automobilebluebo1917unse` (1917 v5) and
`automobileblueb00unkngoog` (1917 v2). These duplicate transcribed volumes and are useful only for double-reading.
`case_gv1024_a92_1918_vol_8` is a 136-leaf fragment.

### B2. Ranked HathiTrust volumes to obtain

Rights for all 27 candidates below were checked on 2026-12-16 with the catalog API
(`api/volumes/brief/htid/<id>.json`): every one is **`pd` / Full view**. The inventory is complete against the
holdings of the six ABB catalog records (000048992, 100340834, 007561451, 008904411, 008904412, 102665681); no
extra volumes were found.

**Other hosts.** No second open copy of any candidate was found on archive.org, after searching by title,
identifier and Google-scan items. The Harvard copies (`hvd.*`) were scanned by Google, so Google Books full-view
copies very likely exist. Two Harvard ABB volumes already reached archive.org that way (`…unkngoog`). The IDs could
not be confirmed because the Google Books API returned 429; a later session should query it once the quota resets.
Penn State (`pst.*`) and Wisconsin (`wu.*`) copies may also be Google-scanned.

| Rank | HathiTrust ID | Year | Vol | Territory (inventory; [inf.] = inferred) | Gap filled |
|---|---|---|---|---|---|
| 1 | **umn.31951002210684l** | 1916 | 5 | Mississippi River to Pacific Coast: IA, NE, KS … [inf.] | The only pre-1917 trans-Mississippi ABB. Gives IA, NE and KS in panel year 1916 and completes the 1916 national cross-section with v1–v3. |
| 2 | **pst.000052908477** | 1916 | 4 | Middle West: IL, IN, OH, WI, MI, KY [inf.] | OH and MI 1916 (the panel-year hole between 1915 and 1917). With rank 1, 1916 becomes a complete eastern-plus-Midwest year. |
| 3 | **hvd.32044103130399** | 1918 | 5 | IL, WI, MN, IA, MO; ext. into NE, KS [inf.] | IA (and NE/KS extensions) 1918. Only 1917 and 1920 exist now. Google copy likely. |
| 4 | **mdp.39015069273947** | 1921 | 4 | OH, MI, IN, KY [inf.] | OH and MI 1921. MI has nothing after 1920. |
| 5 | **pst.000052908552** | 1919 | 7 | CO, NE, KS, TX, NM, AZ, OK, AR, LA [inf.] | NE and KS 1919, the year before 1920 v7, giving a two-year change. The southern plains before 1920 are otherwise empty. |
| 6 | **uiug.30112040368943** | 1924 | 3 | probably Middle West, 4-volume series [unverified] | The only post-1921 volume likely to hold MI, IA, NE and KS, closing the panel around 1923–24. Check territory from front matter first. |
| 7 | **wu.89100381169** | 1923 | 4 | West, 4-volume series [unverified] | 1923 endpoint for the plains and West (NE/KS likely). There is no 1923 v3 anywhere, so this and rank 6 are the only 1923–24 sources for the trans-Mississippi. |
| 8 | **hvd.32044103130563** | 1918 | 4 | OH, MI, IN, KY [inf.] | OH and MI 1918, bridging 1917 and 1920. Google copy likely. |
| 9 | **pst.000052908637** | 1922 | 4 | OH, MI, IN, KY [inf.] | OH and MI 1922. With rank 4, this makes OH/MI annual 1920–23. |
| 10 | **mdp.39015069273939** (dup. wu.89065713158) | 1921 | 10 | ND, SD, KS, MT, WY, CO, … (+NE) [by analogy with 1920 v10] | KS and NE 1921, continuing 1920 v10. |
| 11 | wu.89065712978 / wu.89065713174 | 1910 / 1909 | 4 | Middle West incl. IA (+ext.) | Earliest Midwest (OH, MI, IA) for the 1908–10 start of the panel. Only 1911 v4 exists now. |
| 12 | pst.000052908569 (dup. hvd.32044103130670), pst.000052908576 (dup. hvd.32044103130514), hvd.32044103130357 | 1919 / 1919 / 1918 | 8 / 9 / 8 | CA/NV/UT/AZ; Pacific NW | The West Coast before 1920 (no full volume now; 1918 v8 on archive.org is a fragment). |
| 13 | uva.x004286827, pst.000052908446 | 1912, 1914 | 3 | NJ, PA and the South | The South and Mid-Atlantic between 1910 and 1915. |
| 14 | pst.000052908590, umn.31951002210689b | 1921 | 3, 6 | Mid-Atlantic; Southeast | The East and South in 1921 (only v1 and v9 exist for 1921). |
| 15 | wu.89091842419 | 1923 | 1 | NY and adjacent [inf.] | Completes 1923 in the East. |
| — | mdp.39015069273921 (1923 "v.c"), hvd.32044103130555 (1917 "v.c") | | c | unknown ("c" = central? or combined index?) | Identify the territory before ranking. If "c" means Central, these could be high-value 1917/1923 Midwest volumes. |

**Non-ABB HathiTrust route books for the focus states** (all `pd`, Full view):
- Huebinger *Iowa* 1915, mdp.39015064566030: IA 1915, the strongest fill for the 1912–16 Iowa hole.
- Goodrich *Ohio* 1916, hvd.32044122070808: an independent OH source, and also a Goodrich-series match.
- Lincoln Highway guide 1916, njp.32101078167374: Google Books copy UkJOAAAAYAAJ.
- King's MI 1913, 1919 and 1920: mdp.39015067967029, mdp.39015071131745, mdp.39015071131752.
- Huebinger Omaha–Denver 1911: loc.ark:/13960/t57d3nj71.

**Practical note.** All of these are only usable through babel, which is off-limits. The realistic routes are:
1. Google Books full-view copies of the `hvd`/`pst`/`wu` scans (retry the Books API once the quota resets).
2. A HathiTrust research dataset request (HTRC) made by the owner.
3. Inter-library or physical scans of the rank 1–6 volumes.
