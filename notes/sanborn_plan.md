# Sanborn fire insurance maps: sources, prior work, method, pilot, shard design (2026-12-05)

Branch `claude/sanborn`. Every number here comes from a linked source or from a file in this repo.

- Labels marked "[agent]" come from a web-search subagent run in this session. I re-checked some of them myself; those are marked "checked".
- Nothing has been bulk-downloaded or put on the queue.

## 0. The user's figures

| Claim | Verdict | Source |
|---|---|---|
| Maps from 1867 | Correct. LoC calls its 1867 Boston atlas "the earliest published Sanborn fire insurance map". Wikipedia and EDR/LightBox date the company's map work to 1866. | https://www.loc.gov/item/2010593241/ ; https://en.wikipedia.org/wiki/Sanborn_Maps [agent] |
| About 12,000 cities and towns | Correct for Sanborn's whole output ("some twelve thousand cities"). LoC's own holdings are organized into "over 9,800 cities". The LoC Labs metadata has 8,776 distinct geocoded places. | https://data.labs.loc.gov/sanborn/README.html (checked); `data/sanborn/loc_labs_metadata.csv.gz` |
| About 50,000 editions | Correct for LoC ("over fifty thousand editions"). The data package has 50,600 atlas records. | README above (checked) |
| About 700,000 sheets | Correct for LoC ("almost seven hundred thousand"). Summing the catalog's "N sheet(s)" notes gives 680,049. | README; `output/sanborn/coverage/national_by_period.csv` |
| 69% digitized and free online | Correct, and the 69% is LoC's own figure. 35,119 of 50,600 records are digitized (69.4%), with 440,152 image files online. | README; metadata |
| Public domain | True for the online part only. LoC's rights statement is quoted in section 1.3. Maps from 1926 on are online only where LoC judged copyright was not renewed. | loc.gov item JSON `rights` field (checked) |

Two discrepancies to note:

- **"69%" counts atlases, not sheets.** By sheets, 439,111 of 680,049 (64.6%) are in digitized atlases.
- **Coverage depends on the period.**

| Period | Atlases digitized | Sheets in digitized atlases |
|---|---|---|
| 1867–1899 | 99.6% | 80,176 |
| 1900–1925 | 83.8% | 215,969 |
| 1926–1930 | 13.8% | 10,841 |
| 1931–1963 | 34.1% | 128,868 |

LoC says most maps that entered the public domain from 2019 on (published 1923–28) "have not been digitized" (README).

## 1. Sources and access

### 1.1 Library of Congress (the main source)
- **Collection.** https://www.loc.gov/collections/sanborn-maps/
- **API.** The JSON API uses `?fo=json` on any collection, item or resource URL.
  - `https://www.loc.gov/collections/sanborn-maps/?fo=json&fa=online-format:image&c=150&sp=N` pages through 35,167 online items. 51,365 items in total.
  - Facets cover state, county, city and date.
  - loc.gov's front end returns a Cloudflare challenge to curl's default user agent. python-urllib works (`scripts/sanborn/locget.py`).
  - Responses took about 10 s each. A full harvest at 150 records a page would take hours, so I used the bulk metadata below instead.
- **Bulk metadata.** LoC Labs "Sanborn Maps data package" v1.1 (2024): one row per atlas, with date, place, geocode, sheet-count note, IIIF manifest and preview URLs.
  - Page: https://data.labs.loc.gov/sanborn/
  - File: https://loc-sanborn-maps.s3.amazonaws.com/metadata.csv (68 MB). Saved here as `data/sanborn/loc_labs_metadata.csv.gz`.
  - AWS Open Data mirror: https://registry.opendata.aws/loc-sanborn-maps/ [agent].
  - The package README says it includes a 440,048-JPG image set [agent]. I did not download it.
- **IIIF images.** Image API 2, level 2. Pattern:
  ```
  https://tile.loc.gov/image-services/iiif/service:gmd:gmd415m:g4154m:g4154am:g025721909:02572_1909-0003/{region}/{size}/0/default.jpg
  ```
  - The last four digits are the sheet number. The sheet-1 ID is in the metadata `Preview_url`.
  - `info.json` gives the size. Avoca's sheets are 6450×7650 px, about 300 dpi on a roughly 21×25 in sheet.
  - Region requests work, so business-district crops can be fetched without the whole sheet.
  - The JP2 master is about 9.7 MB per sheet (`.../00001_1907-0001.jp2`, HEAD request).
  - The `manifest.json` endpoint on www.loc.gov timed out for me. tile.loc.gov was fast.
- **Sheet scale.** Avoca's bar measured 291 px per 50 ft (5.82 px/ft; `scripts/sanborn/11_scalebar.py`).
- **LoC Labs bulk JPGs (checked 2026-12-05).** `https://loc-sanborn-maps.s3.amazonaws.com/maps-by-state/<State>/data/<item>_<sheet>.jpg`. The bucket's `manifest.txt` lists 607,807 JPGs totalling 205 GB. The sample is 1613×1913 px, a quarter of the IIIF full size: good enough to find business-district sheets and blocks, too coarse to read small labels.
- **Bulk downloads.** There is no zip of full-resolution images. The options are the S3 data package, IIIF, or the JP2 storage URLs.
  - At about 10 MB per JP2, all 216k digitized 1900–1925 sheets would be about 2 TB.
  - Following the project rule, we store extracted text only and re-fetch images from LoC.

### 1.2 State and university collections [agent unless noted]
| Collection | Coverage | Access | Rights / terms |
|---|---|---|---|
| Penn State, Pennsylvania Sanborn | more than 30,000 sheets; 1884–1925 online, including about 2,700 sheets from 1924–25 added as they entered the public domain | CONTENTdm (IIIF); about 40 maps georeferenced in Allmaps | public domain sheets. https://libraries.psu.edu/about/collections/sanborn-fire-insurance-maps ; https://www.psu.edu/news/academics/story/sanborn-fire-insurance-maps-newly-available-online-through-university-libraries |
| University of Florida | more than 130 Florida cities, 1884–1923 | https://ufdc.ufl.edu/sanborn | UF says copyright in most post-1923 maps is held by EDR. https://maps.uflib.ufl.edu/collections/sanborns |
| UT Austin PCL (Texas) | 10,442 colour scans, 1877–1922; Portal to Texas History has 11,480 Briscoe items, 1870s–1950s | https://maps.lib.utexas.edu/maps/sanborn/ ; https://www.texashistory.unt.edu/explore/collections/SANBORN/ ; about 2,500 georeferenced in Allmaps | public domain pre-1923 |
| Indiana University | more than 300 Indiana places, 1883–1969 | IU Datacore downloads; Indiana Spatial Data Portal | public-domain maps downloadable; no licence stated. https://libraries.indiana.edu/sanborn-maps |
| University of Michigan | no free UM-run collection found | links to the subscription FIMo | https://guides.lib.umich.edu/sanborn |
| Ohio Web Library | "over 40,000" maps, 1882–1962, black and white from microfilm | Ohio residents only | https://sanborn.ohioweblibrary.org/ |
| Kent State (OAKS) | 1,847 items | some georeferenced in Allmaps | public domain. https://oaks.kent.edu/sanborn |
| University of Missouri | 1,283 maps (10,351 sheets), 390 cities, 1883–1951 | online | some under copyright. https://library.missouri.edu/specialcollections/collections/show/43 |
| Digital Library of Georgia | 4,445 maps, 133 places, 1884–1941 | online | public domain. https://dlg.usg.edu/collections/dlg_sanb |
| Iowa | State Library of Iowa access for card holders only; University of Iowa microfiche | | https://www.lib.uiowa.edu/maps/sanbornmaps/ |
| Berkeley union list | which library holds which maps, all states | | https://digitalassets.lib.berkeley.edu/sanborn/sanborn_union_list.html |
| ProQuest Digital Sanborn Maps 1867–1970 | "more than 660,000" maps, more than 12,000 towns; black and white, scanned from microfilm of the LoC set | subscription, not free | https://proquest.libguides.com/dsm ; https://www.lib.ncsu.edu/node/58292 |
| FIMo (Historical Information Gatherers) | national, colour | subscription | https://www.sco.wisc.edu/maps/historic-sanborn-fire-insurance-maps |

Not found or not verified [agent]:
- the University of Illinois collection's size and terms (page returned 403)
- ProQuest's product page and its "Georeferenced Sanborn" edition
- Historic Map Works
- image resolution for most non-LoC collections

For 1900–1925 the free state collections largely duplicate LoC. The black-and-white scans (ProQuest, Ohio Web Library) are useless for colour-coded material.

### 1.3 Rights
- **LoC statement** (item JSON `rights` field and https://www.loc.gov/collections/sanborn-maps/about-this-collection/rights-and-access/, checked): "The content of the Library of Congress online Sanborn Maps Collection is in the public domain and is free to use and reuse. Credit Line: Library of Congress, Geography and Map Division, Sanborn Maps Collection."
- **US copyright term.** Works published in 1930 or earlier are public domain as of 2026 (https://web.law.duke.edu/cspd/publicdomainday/2026/ [agent]). 1931–1963 maps are public domain only if not renewed.
- **EDR/LightBox.** It sells "certified" Sanborn reports and uses "SANBORN MAP®" as a trademark (https://lightboxre.com/product/edr-certified-sanborn-map-report/ [agent]).
  - In 1997 LoC wrote that EDR Sanborn held copyright to "the preponderance" of the maps (https://www.loc.gov/loc/lcib/9712/map.html [agent]). That predates the later public-domain rollovers.
  - Our 1900–1925 window is public domain whichever way this is read.

### 1.4 Georeferencing already done
- **OldInsuranceMaps.net** (Adam Cox; an OpenStreetMap US charter project). Crowd georeferencing of LoC Sanborn atlases.
  - Homepage counts on 2026-12-05: 1,460 maps (atlases), 469 cities, 309,579 ground control points, 466 contributors (checked). The agent also read 63,088 sheets and 57,118 georeferenced layers there [agent].
  - States include Louisiana, Illinois, Ohio, Wisconsin, Arizona, Georgia, Virginia and New Jersey [agent].
  - Outputs: COGs, XYZ/WMS tiles and IIIF Georeference Annotations, under CC0 (https://docs.oldinsurancemaps.net/guides/services/ ; https://oldinsurancemaps.net/data-agreement [agent]).
  - This is the first place to look for control points for a pilot town.
- **Allmaps.** A daily CC0 dump (https://files.allmaps.org/maps.ndjson). The 2026-12-04 dump has 80,761 maps: about 819 LoC Sanborn, about 2,500 UT Austin Sanborn, plus Penn State and Kent State. These are label-matched and approximate [agent].
- **NYPL Map Warper.** About 2,400 NYC atlas sheets rectified by around 2012; frozen since 2021 (https://github.com/nypl-spacetime/nypl-warper [agent]). These are mostly not Sanborn.
- **LoC.** No georeferenced mosaics; each atlas is geocoded to one point.

### 1.5 Coverage indexes for matching to the newspaper pilot
- `output/sanborn/coverage/state_1900_1925.csv`: by state, towns, editions, sheets, and towns with 2 or more digitized editions.
- `output/sanborn/coverage/index_iowa_1900_1925.csv` and `output/sanborn/coverage/index_pennsylvania_1900_1925.csv`: one row per edition, with town, county, date, sheets, digitized flag, LoC item ID, IIIF manifest and lat/lon.
  - Pennsylvania matches the Harrisburg candidate region on `claude/maps`. Iowa is the Midwest pilot.

| State | Editions 1900–25 | Digitized editions | Sheets in digitized editions | Towns |
|---|---|---|---|---|
| Iowa | 693 | 611 | 4,611 | 320 |
| Pennsylvania | 1,445 | 1,180 | 16,026 | 539 |

- Nationally, 1900–1925: 22,778 editions, 19,082 digitized, about 216k sheets. 5,422 towns have 2 or more digitized editions in the window.

## 2. Prior work [agent; abstracts vs full text as marked by the agent]

### Economics and history
- **Hornbeck & Keniston (AER 2017), Boston fire.** Uses city tax assessments, about 31k plot-years. Sanborn and Bromley atlases were used only to geolocate the assessments, not to code building attributes. https://www.nber.org/papers/w20467
- **Siodla.**
  - "Razing San Francisco" (JUE 2015): block-level residential density from plot-level Sanborn records, per the survey of Abramitzky, Boustan & Storeygard. https://ideas.repec.org/a/eee/juecon/v89y2015icp48-61.html ; https://www.nber.org/papers/w33561
  - "Clean slate" (EEH 2017): land-use change. https://ideas.repec.org/a/eee/exehis/v65y2017icp1-16.html
  - "Making the Move": directory addresses matched to Sanborn block numbers. https://aeaweb.org/conference/2014/retrieve.php?pdfid=1077
- **Shertzer, Twinam & Walsh (zoning, Chicago).** Uses the 1922 Chicago land-use survey, not Sanborn. https://www.nber.org/papers/w22658 ; data at https://tatetwinam.github.io/data.html
- **Brooks & Lutz.** Not Sanborn.
- **Andrews, Hill, Price & Wilson (NBER w35810, 2026).** Use Sanborn to validate census neighbour order, 91% correct. https://www.nber.org/papers/w35810
- **Stores, garages and filling stations.** No academic paper found that counts these from Sanborn maps for 1900–1930.

### Machine learning and computer vision
- **Lin et al. (PLoS ONE 2023), Columbus OH.** SVM colour footprints (object F1 0.90) plus Mask R-CNN for use labels (AP 0.92) and stories (AP 0.72), on 13 sheets from 1961 and 20 from 1921. Code and data released. https://pmc.ncbi.nlm.nih.gov/articles/PMC10306198/ ; https://doi.org/10.6084/m9.figshare.22637848
- **Otto & Lin, "Roaring '20s", Chicago Hyde Park.** 33 sheets, 1925–26. Rule-based RGB thresholds and morphology give footprint F1 0.94, at about 3 minutes per sheet. https://ica-abs.copernicus.org/articles/10/220/2025/ica-abs-10-220-2025.pdf ; paper https://doi.org/10.1177/23998083261466497 (paywalled to us)
- **ArchiveLens (Wu, Yang & Deng, arXiv 2610.35606, Oct 2026).** 445 Chicago sheets, 1918–1950. https://arxiv.org/abs/2610.35606 (title and abstract checked)

  | Component | Method | Result |
  |---|---|---|
  | Footprints | YOLOv11-seg | mask mAP50 0.93 |
  | Material | HSV colour thresholds | accuracy 0.905 |
  | Use labels | Qwen3-VL-8B vision-language model | exact match 85.3% on 627 buildings |
  | Use labels, recall by class | (same) | Store 61%, Auto 78%, Post Office 40% |

  No code release found.
- **Tollefson, Frickel & Restrepo (PLoS ONE 2021).** Finds gasholders across many cities' sheets. https://pmc.ncbi.nlm.nih.gov/articles/PMC8336811/
- **mapKurator** (text spotting): says it processed thousands of LoC Sanborn sheets, but no Sanborn release or accuracy was found. https://arxiv.org/abs/2306.17059
- **NYPL Building Inspector.** Crowd-checked vectorization of NYC atlases. https://github.com/NYPL/map-vectorizer
- **LoC Labs.** Sanborn Navigator prototype, no machine learning on map content. https://blogs.loc.gov/thesignal/2021/01/sanborn-navigator/
- **Not found:** any GPT-4V, Claude or Gemini work on Sanborn maps.

### Multi-town panels
- None found, national or multi-town. The closest frame is the LoC metadata (town × edition).
- MapReader (UK Ordnance Survey patch classification) is a design analogue. https://arxiv.org/abs/2111.15592

## 3. Method

### Division of labour
- **Classic CV for geometry** (`scripts/sanborn/10_segment.py`).
  - Classify pixels into the key's colour classes relative to the paper colour: yellow frame, pink/red brick, blue stone, grey iron, brown adobe or fireproof, green specials.
  - Remove black linework. Cut along straight walls that span most of a shape (party walls). Fill text holes. Trace contours.
  - Area = pixels ÷ (px/ft)², plus half a wall all round.
- **The session's vision model reads, never traces.**
  - It reads the numbered tiles for use label, stories, street number, material qualifiers (iron clad, tile), merges of fragments, unit counts, and non-buildings.
  - It reads the key, title, sheet index and scale on sheet 1.
  - It re-reads small labels at 3× zoom.
- **Key varies by edition.** In Avoca, the 1909 key has brown = adobe and green = specials; the 1920 key has brown = fireproof and no green. The colour-to-material map must be read per edition.
- **Georeferencing** (not done in the pilot).
  1. Use OldInsuranceMaps or Allmaps control points where the atlas is already done.
  2. Otherwise match street names and corner street numbers read from the sheet to the town's modern street grid (OSM) and fit an affine or thin-plate transform per sheet. The model reads the names; code fits the transform.
  3. For panel linking within a town, sheet-to-sheet registration across editions is enough.
     - Avoca 1909 vs 1920 sheet 3: a phase-correlation offset of (48, 70) px.
     - Residual misalignment of 30–80 px over the sheet, so linking also uses printed addresses.

### Output tables
- **(a) Sheet metadata** (`sheet_meta.json`, per edition): town, date, population, sheet count, key colours, street-numbering note, paste-in flag, business-district sheets, px/ft.
- **(b) Buildings** (`output/sanborn/avoca/buildings.csv`): edition, sheet, building_id, member fids, CV colour class, material read, stories, use_raw, use_class, n_units, ground-floor uses, address, footprint sqft, floor-area sqft (footprint × stories), polygon WKT in sheet pixels, notes.
- **Links** (`links.csv`): footprint IoU after registration, then address fallback. Status is same, rebuilt_or_altered, extended_or_resegmented, address_match, gone, or new.
- **(c) Town-edition summary** (`town_edition_summary.csv`):
  - counts of ground-floor businesses by class (retail, services, amusement, auto, vacant) and by type (grocery, meat, dry goods, drugs, hardware, clothing and shoes, general store, public garages, other auto, filling stations)
  - commercial footprint and floor area
  - brick share
- **Use classes.** The regex dictionary is in `20_build_tables.py`. Classes must be keyed on `use_raw` so they can be revised without re-reading.

## 4. Worked example: Avoca, Pottawattamie County, Iowa

- **Editions.** June 1909 and September 1920, 3 sheets each.
  - https://www.loc.gov/resource/g4154am.g025721909/?sp=3
  - https://www.loc.gov/resource/g4154am.g025721920/?sp=3
- **Scope.** The business district is on sheet 3: blocks 4, 5, 30 and 31 along Elm St.
  - Crop region (2240, 1440, 3900×2400 px) of sheet 3, fetched by IIIF region request. It is about 19% of the sheet area.
  - It covers all four blocks plus a margin. Buildings across the outer streets were deliberately not read; the validator lists them.

### What came out
- **Footprints.** 133 (1909) and 138 (1920). Readings after merging fragments: 116 and 94 buildings.
- **Links.** Of 1909 buildings, 46 same, 8 rebuilt or altered, 7 extended or resegmented, 6 address matches. 49 were unmatched (mostly sheds that were demolished) and 27 are new in 1920.
- **Summary** (`town_edition_summary.csv`):

| | 1909 | 1920 |
|---|---|---|
| ground-floor businesses (commercial classes) | 46 | 52 |
| retail / services / amusement / auto | 23 / 16 / 7 / 0 | 22 / 20 / 4 / 5 |
| public garages | 0 | 3 (capacities 25, 12, 8 cars) |
| other auto (auto house, battery charging) | 0 | 2 |
| filling stations | 0 | 0 (a buried gasoline tank is noted at the general store, 1920) |
| commercial footprint / floor area, sqft | 57,631 / 101,524 | 64,300 / 112,440 |
| brick share of commercial footprint | 0.63 | 0.81 |

- **Changes the panel captures:**
  - The 1909 frame bowling alley at No. 102 is a 12-car garage in 1920.
  - Vacant lots 103–106 hold a 25-car brick garage with car painting upstairs.
  - Two frame restaurants (119–120) were replaced by a brick post office and grocery.
  - The 1909 "Vacant" 3-story corner block is the Patrick Hotel.
  - A frame dry-goods store marked "to be removed", with "2 sty Br. to be put up in this lot", became two brick stores (bank; dry goods and shoes).
  - In 1909 there was already a "Moving Picture Show" at No. 145.

### Hand check
- **Pack.** 32 buildings in `output/sanborn/handcheck/`: crops with a 10-ft ruler, `handcheck_avoca.csv` for the user to fill in, and my check in `handcheck_avoca_claude.csv`.
- **Caveat.** The same model extracted and checked, so this is not independent. The user's check is the real one.

| Field | Result (32 buildings) |
|---|---|
| Use label | 32/32 match on re-read at zoom. During extraction I zoomed on 9 crops. Two tile-scale readings changed: "Auto S." became "Auto B." (auto storage in basement), and "B. Gro" became "1B. Gro." (1 story plus basement). Four other labels I could not read at tile scale at all. Small labels therefore always get a zoom pass. |
| Material (read) | 31 correct, 1 partial (a mixed frame/iron-clad building) |
| Material (CV colour class alone) | 30/32 |
| Stories | 29 correct, 1 wrong (1909 saloon at No. 148 is 1½, extracted as 1), 2 partial (buildings with a 2-story front and a 1-story rear recorded as one number, which overstates floor area; for the 25-car garage, by about 40%) |
| Footprint area, plain buildings (23) | median absolute error 3.2%, mean −1.7%, 19/23 within 10% |
| Footprint area, iron/tin-clad (9) | median absolute error 29%, mean −33%: the grey cladding border was left out |
| With `--absorb_gray` (now the default) | iron-clad median 12.6%, 3/9 within 10%. It overshoots one brick-and-iron-clad building (+54%) and one brick store (+15%) by absorbing neighbouring grey. The pilot tables use the earlier run; the fix is in the task's default settings and needs one more check. |

- **Segmentation errors that remain:**
  - Storefronts whose party wall is crossed by text sometimes stay merged (Grocery and Bank in the 1909 Exchange Block). The reader flags these with `units`.
  - Stables marked with an X are cut into triangles, which the reader merges.
  - Small iron sheds and the 1920 chemical-cleaning shed were missed or only partly traced.
  - A cistern symbol was traced as a building and flagged with `units=0`.
  - A blue concrete-block wall was traced as a stone building and flagged.

### Effort (session usage)
- **Images I viewed.** For both edition crops together:
  - 8 annotated tiles of about 2000×1250 px
  - 9 zoom crops
  - 4 hand-check montages
- **Rough token estimate.** Each tile is about 2k image tokens when downscaled; zooms are about 0.5–1.5k each.
  - Per business-district sheet: roughly 15–20k new tokens (about 4 tiles, 4–5 zooms, about 60 CSV rows).
  - A full sheet: about 35–45k.
- I cannot see plan-level usage from inside the session. The first collaborator task should report `/cost` or the usage meter before and after one sheet.

## 5. Shard design

- **Draft task type.** `work/types/sanborn_sheets.md` (held; not on the queue).
  - One task = one town-edition, or blocks of about 10 sheets for editions over 12 sheets.
  - Default scope is the business-district sheets only, chosen from the key map.
- **What the file contains:** the exact reading prompt, the output schema, the setup check, and these self-checks (`21_validate.py`):
  - every footprint of 150 sqft or more has a row
  - merge targets exist
  - stories and material are in vocabulary
  - colour-class disagreements are listed
  - printed frontage addresses are covered
  - a 5-row zoom re-read per sheet
- **Estimates** (`output/sanborn/coverage/task_estimates_1900_1925.csv`; digitized LoC editions 1900–1925):

| Scope | Editions | Sheets | Tasks (full) | Editions excl. cities >100 sheets | Sheets excl. big | BD sheets excl. big (assumed) |
|---|---|---|---|---|---|---|
| Iowa | 611 | 4,611 | 829 | 603 | 3,899 | 1,008 |
| Pennsylvania | 1,180 | 16,030 | 2,140 | 1,144 | 12,388 | 2,604 |
| IA+IL+IN+OH | 3,086 | 39,108 | 5,581 | 2,942 | 24,586 | 5,704 |
| National | 19,073 | 215,984 | 31,854 | 18,558 | 166,014 | 37,703 |

- **Business-district rule.** BD sheets per edition are assumed to be 1 for editions of 4 or fewer sheets, 2 for 5–10 sheets, and 15% above that. This is an assumption; check it on about 20 key maps.
- **Tokens at the rates above:**

| Scope | Sheets | Approx. tokens |
|---|---|---|
| Pilot Midwest states, BD only | 5.7k | about 100M |
| Same states, all sheets of non-big towns | 24.6k | about 1B |
| National, BD only | 37.7k | about 700M |

- **Recommendation.** Start with BD sheets of towns that have 2 or more digitized editions, inside the newspaper pilot's catchment rings. Do full towns only where the catchment analysis needs residential garages.

## 6. Risks
1. **Paste-in corrections make "edition year" ambiguous.**
   - The README says atlases with paste-in corrections carry a date range, but the 50,600-row CSV has none (0 rows with a range).
   - Census-transfer copies (1967) were "used in the field, often for decades" (README), so an LoC "1909" sheet may show later buildings pasted over.
   - Mitigation: the reader flags pasted slips (`paste_in_corrections`). Treat flagged sheets as having a date interval, and prefer copyright-deposit copies. Duplicate atlases exist, e.g. Avoca has two May 1932 records, one noted "502.", which may be a corrected copy.
2. **Inconsistent abbreviations and keys.**
   - Labels vary ("Gro."/"Groc.", "D.G."/"Dry Gds", "Hdw."/"Hardw.", "Off."/"Office", "Sal."/"Saloon").
   - Colour meanings change between editions (brown: adobe in 1909, fireproof in 1920).
   - Mitigation: keep `use_raw` verbatim and classify centrally with a dictionary we can revise. Read the key per edition.
3. **Label misreads at tile scale.** Of 9 zoomed crops, 2 tile readings changed and 4 labels were unreadable without zoom; the hand check also found 1 wrong story count. ArchiveLens's VLM had 61% recall on "Store", so rare classes are the weak point. Mitigation: mandatory zoom for small labels; 5-row re-reads; owner hand checks per batch.
4. **Footprint error.**
   - Iron-clad buildings are understated unless the grey border is absorbed, and absorbing it can overshoot.
   - Mixed-height buildings are recorded with one story count, so floor area is overstated.
   - Mitigation: a `notes` convention ("front 2 st / rear 1 st") and a later split field.
5. **Georeferencing error.** Not tested. Sheet-to-sheet registration within a town left 30–80 px (5–14 ft) residual drift; address fallback covers it for linking. For a regional map, OldInsuranceMaps control points cover only about 470 cities.
6. **Coverage selection.**
   - LoC is not a complete record, and Sanborn did not map every town (README).
   - 1923–1925 editions are mostly not digitized (83.8% of 1900–1925 atlases are digitized, versus 99.6% for 1867–1899).
   - The panel thins exactly when cars spread. Penn State's 1924–25 scans fill part of the gap for Pennsylvania.
7. **Session cost uncertainty.** The token figures are estimates from one pilot. Measure on the first collaborator task.

## Rights of material in this (public) repository
The repository is public. Everything committed for the Sanborn workstream comes from LoC, which is free to redistribute:

| Repo path | Origin | Rights |
|---|---|---|
| `data/sanborn/loc_labs_metadata.csv.gz`, `loc_labs_README.md`, `loc_labs_summary_*.csv` | LoC Labs data package (https://data.labs.loc.gov/sanborn/) | LoC metadata. The data package page links its README to http://www.loc.gov/text-us-government-work, i.e. a US government work. |
| `output/sanborn/handcheck/*.jpg` | crops of LoC Sanborn sheets: Avoca, Iowa, 1909 and 1920 | public domain per the LoC rights statement (section 1.3); credit line "Library of Congress, Geography and Map Division, Sanborn Maps Collection" |
| `output/sanborn/avoca/*`, `output/sanborn/coverage/*` | derived by our scripts from the two rows above | ours, derived from public-domain material |

**Nothing from licensed or restricted sources is in the repo.** Do not add any of the following:
- ProQuest Digital Sanborn Maps or FIMo images (subscription databases)
- Ohio Web Library (restricted to Ohio users)
- State Library of Iowa (library card holders only)
- Post-1930 sheets, unless LoC has put them online as public domain
- EDR/LightBox reports (which claim reproduction rights)

The free state and university scans in section 1.2 are stated or presumed public domain for pre-1923/1925 sheets. Check each institution's terms before committing any of their images; images are not committed in any case.

## Files
- **Data.**
  - `data/sanborn/loc_labs_metadata.csv.gz` and the README and summary files; recorded in `data/MANIFEST.md`.
  - No images stored; re-fetch them by IIIF.
- **Scripts** (`scripts/sanborn/`):
  - `00_fetch_sheet.py`, `01_loc_index.py` (API harvester; superseded by the bulk CSV)
  - `02_coverage.py`, `03_estimates.py`
  - `10_segment.py`, `11_scalebar.py`, `12_tiles.py`, `13_zoom.py`
  - `20_build_tables.py`, `21_validate.py`, `30_handcheck_pack.py`
- **Pilot outputs.** `output/sanborn/avoca/` and `output/sanborn/handcheck/`.
