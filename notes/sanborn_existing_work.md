# Sanborn fire insurance maps: existing work (literature and data scan, 2026-12-10)

Purpose: before building a Sanborn extractor (per building: use or business type such as
"Gro", "Dry Gds", "Sal", "D"; construction material from the colour; stories; address; then
store counts by type and downtown layout per town-year), check what already exists. Focus states
are KS, NE, IA, OH and MI, 1870-1922. Every source below was opened unless marked
"(not opened)".

## What this means for us

- **Nobody has done building-use extraction at scale.** The largest automated building-use
  extraction I found is ArchiveLens (2026), with 445 Chicago sheets. Its zero-shot Qwen3-VL-8B
  read use labels at 85% exact match overall, but store recall was only 61% and saloon recall
  57%. Lin et al. (2023) covered 13 sheets of Columbus. The Chicago Urban Heritage Project
  extracts footprints only. All of this work is on big-city neighbourhoods. None of it covers
  small Midwestern towns or tabulates business composition such as "number of groceries in
  town X in 1900", and no released dataset gives one. I found no economics paper that extracts
  business type from Sanborn maps at scale. The economics uses I found work at plot level in
  one city, by hand: the Boston and San Francisco fire papers.
- **What we can reuse:**
  1. *Images and metadata:* the LoC public-domain scans. There is a bulk S3 bucket (no
     loc.gov rate limits) with a metadata CSV, IIIF manifest URLs and per-state zips. For
     1870-1922 the LoC has 5,028 digitized editions with about 44,000 image files across
     about 1,280 places in our five states (table below). That should be enough by itself.
  2. *Colour to material:* plain HSV/RGB thresholding works well. It gets 0.90 building-level
     accuracy (ArchiveLens) and about 0.9 F1 (Lin et al., SVM on RGB). We don't need a learned
     model for this field.
  3. *Footprints:* Otto and Lin's classical pipeline (open code,
     github.com/parkerotto/R20) gets F = 0.94, against 0.59 for the Lin et al. ML model on
     the same Chicago sheets. YOLOv11-seg gets about 0.93 mAP50 (ArchiveLens).
  4. *Georeferencing:* OldInsuranceMaps.net (469 places, 63k sheets, LoC scans, open source)
     may already have mosaics for some of our towns. Check per town before georeferencing
     anything ourselves.
  5. *Labelled examples:* the Lin et al. figshare (Mask R-CNN labels for "D", "F", "A" and
     stories) and ArchiveLens (figshare) could seed an evaluation set. They are mid-20th-century
     big-city sheets, though, and our small-town 1880-1920 sheets look different.
- **What's missing, and would be new:** the business-type vocabulary ("Gro", "Dry Gds",
  "Hdw", "Drugs", "Sal", "Millinery", "Bank", "Livery" and so on), read reliably for each
  storefront. We would also need to attach street addresses (house numbers printed along the
  frontage), repeat the work over many town-years, and aggregate to store counts and downtown
  layout per town-year. Even reading commercial labels is not solved: the minority commercial
  classes are where ArchiveLens fails. We should plan for a stronger VLM, or crops plus a
  closed vocabulary plus human review, and build our own gold set of small-town Main Street
  sheets.
- **Legal:** everything we need (1870-1922) is public domain and the LoC says it is "free to
  use and reuse". Do not use ProQuest Digital Sanborn (licensed via EDR/LightBox, black and
  white, so the colour field is lost) or the State Library of Iowa or University of Michigan
  portals (restricted to cardholders or affiliates) as a source for bulk extraction.

## 1. Datasets and projects that already extract data from Sanborn maps

Most relevant first.

| Project | Coverage | Fields | Format / availability | Link |
|---|---|---|---|---|
| **ArchiveLens** (Wu, Yang, Deng; arXiv, Oct 2026) | 445 georeferenced Chicago sheets from 1918, 1920, 1923 and 1950. Extraction table: about 37,900 buildings by material across the four years | Footprints (YOLOv11s-seg); material (HSV thresholds); building use (multi-label) and stories, read from per-building crops by **Qwen3-VL-8B-Instruct** with a controlled list of abbreviations; sheet metadata (city, year, volume, sheet) | Paper cites a figshare DOI (10.6084/m9.figshare.25127135); I did not confirm what it contains | https://arxiv.org/abs/2610.35606 |
| **Lin, Li, Porr, Logan, Xiao, Miller (PLOS ONE 2023)**, "Ghost neighborhoods" of Columbus OH | 13 LoC sheets from 1961 (Hanford Village, Driving Park), plus 20 sheets from 1921 for training tiles | Footprints and material (pixel SVM on RGB, then vectorized); use ("D", "F", "A") and stories (1, 1½, 2) by Mask R-CNN; **no addresses**; 3D models | Code and data on figshare: https://doi.org/10.6084/m9.figshare.22637848 (article CC BY) | https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0286340 |
| **Chicago Urban Heritage Project / "Roaring '20s"** (Otto and Lin, UChicago; ICA 2025 abstract; EPB 2026 paper, not opened) | First 33 Hyde Park sheets (1925-26). The project aims to cover the whole city; a secondary source says "about 40%" is mapped | Footprints (RGB thresholding plus morphology plus QGIS polygonize, then a manual split step); figures show use classes; no material, stories or address extraction described | Code: https://github.com/parkerotto/R20 ; viewer at chicagourbanheritage.com; abstract CC BY | https://ica-abs.copernicus.org/articles/10/220/2025/ica-abs-10-220-2025.pdf ; https://news.uchicago.edu/story/student-led-quest-map-hidden-history-chicagos-neighborhoods |
| **Tollefson, Frickel, Restrepo (PLOS ONE 2021)**: manufactured-gas-plant detection | 16,393 LoC sheets (278 volumes, 1884-1958) for Chicago, SF, Portland, New Orleans, NYC area, RI, plus WA | Only gasometers (circles): Hough-circle candidates, then a CNN+MLP ensemble | Code: https://github.com/TollefsonJ/Detect_MGP | https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0255507 |
| **OldInsuranceMaps.net** (Adam Cox; OSM-US charter project) | 469 places, 1,460 volumes, 63,088 sheets, 57,121 georeferenced layers (homepage counts, Dec 2026); hundreds of city mosaics. Detroit is being done with Wayne State (Atlascope Detroit); Ohio/Columbus georef-a-thons | Georeferencing and mosaics only (no attributes) | Open source (github.com/ohmg-dev/OldInsuranceMaps); WMS, XYZ and PMTiles; Allmaps export; uses LoC scans. Licence for the layers not stated on the pages I read | https://oldinsurancemaps.net/ ; https://zenodo.org/records/18925497 |
| **NYPL Building Inspector / Space/Time** | NYC atlases (mostly Perris/Robinson/Bromley, not Sanborn) | Footprints, addresses, building names (computer vision plus crowd checking); retired 2019 | CC0 on spacetime.nypl.org | https://www.nypl.org/spotlight/building-inspector (via search) |
| **Austin History Center**, 1894 Austin TX | One city-year | Hand-digitized footprints | GeoJSON on ArcGIS Hub | https://austin.hub.arcgis.com/datasets/9ab18a27234e405784bea8e0a8bc9da8 (via search) |
| **mapKurator** (Kim, Li, Lin, Namgung, Jang, Chiang 2023) | Text spotting on about 60k David Rumsey maps (about 100M labels). A secondary summary says it processed "thousands" of LoC Sanborn sheets with an open release planned; the arXiv abstract I opened does not mention Sanborn, and **I found no Sanborn release** | Map text (words), GeoJSON | Rumsey text data at Stanford PURL | https://arxiv.org/abs/2306.17059 |
| **Indiana Spatial Data Portal / IU** (with Historical Information Gatherers) | 10,109 public-domain plus 1,408 restricted Indiana sheets, 305 places, 1883-1930 (per secondary summary) | Colour scans; some GeoTIFF/county sets; not attributes | Login and email download; "no use restrictions" | https://gis.iu.edu/s/isdp/page/sanborn (via search) |

State and library scan collections for our states (images only, no extraction):
- **Kansas:** KU Spencer Library, 241 towns, 1883-1922 digitized (NHPRC-funded):
  https://lib.ku.edu/kansas-sanborn-fire-insurance-maps-1883-1922 ; viewer
  https://digital.lib.ku.edu/ku-sanborn/root
- **Ohio:** Kent State OAKS, about 1,840 items and about 23,950 sheets in colour, up to 1938;
  most now public domain: https://oaks.kent.edu/sanborn (via search)
- **Iowa:** U. Iowa has microfiche; the State Library of Iowa's online set is for
  cardholders only (via search).
- **Michigan:** UM's online collection is restricted to UM affiliates
  (https://guides.lib.umich.edu/sanborn, via search). Detroit mosaics are under way via
  Atlascope/OIM.
- **Nebraska:** I found no free university set. LoC is the main free source.

Commercial holders:
- **ProQuest Digital Sanborn Maps 1867-1970:** about 660,000 sheets for more than 12,000
  places. Scanned from **black-and-white microfilm** of the LoC holdings and "reproduced and
  distributed under exclusive license from Environmental Data Resources, Inc." Commercial
  use goes through EDR. Licensed per institution (https://about.proquest.com/en/products-services/sanborn,
  via search). BTAA lists a "Georeferenced Sanborn Maps [Selected Cities & States]"
  product: https://geo.btaa.org/catalog/999-0011-geo (no details visible).
- **EDR/LightBox:** "SANBORN® Library", over 1.3M sheets from 1866, held by Sanborn Map
  Library LLC. Sold as certified reports for environmental due diligence, licensed per
  report; LightBox describes them as "copyrighted Sanborn fire insurance maps"
  (https://www.lightboxre.com/product/edr-certified-SANBORN%C2%AE-map-report/, via search).
  This doesn't matter for our 1870-1922 window, which is public domain.

Crowdsourcing: the LoC **By the People** platform has **no Sanborn campaign**. Its first
Geography and Map project, announced Nov 2025, is the 18th-century *Atlantic Neptune*
(https://blogs.loc.gov/thesignal/2025/11/am-rev-transcription/).

## 2. Economics and economic-history uses

I found few economics papers, and all are single-city and hand-built. I found no automated
extraction in economics, and no study of business composition from Sanborn maps.

- **Hornbeck and Keniston, "Creative Destruction: Barriers to Urban Growth and the Great
  Boston Fire of 1872" (AER 2017; NBER w20467).** The main data are hand-entered Boston tax
  assessments for 1867-1894. Sanborn (1867, 1873, 1895) and Bromley (1883) maps were
  georeferenced and used to **place each assessed plot** by street address (the maps show
  addresses, square footage and owner names) and to measure distance to the burned area.
  The paper does not extract attributes from the maps. I read the data section in the IGC
  copy: http://theigc.org/sites/default/files/2015/04/HornbeckCreativeDestruction.pdf
- **Siodla, "Razing San Francisco" (JUE 2015) and "Clean slate: land-use changes in San
  Francisco after the 1906 disaster" (EEH 2017).** Block-level residential density
  (units per residential acre) and land use, 1900-2011, comparing burned and unburned
  areas. An NBER review (w33561, "New data and insights in regional and urban economics"; seen
  only as a search snippet because the NBER site was down) says Siodla "combined newly digitized
  plot-level records from Sanborn insurance maps with modern land use records". I could not open
  the data section to confirm the map years.
  https://ideas.repec.org/a/eee/juecon/v89y2015icp48-61.html ;
  https://ideas.repec.org/a/eee/exehis/v65y2017icp1-16.html
- **Ahlfeldt and Barr, "Viewing urban spatial history from tall buildings" (RSUE 2020).**
  Says fire insurance atlases "hold the potential to move the literature ... beyond the
  case-study context". It flags Sanborn as an untapped source but does not use them.
  https://researchonline.lse.ac.uk/id/eprint/107436/1/GA_JB_Tall_buildings_R1.pdf
- **Related, but not Sanborn:** Shertzer, Twinam and Walsh's Chicago zoning papers use the
  1922 Chicago Zoning Commission land-use survey at lot level
  (https://tatwinam.people.wm.edu/data.html), not Sanborn. Albright et al., "After the
  Burning" (Tulsa 1921), use insurance claims, Red Cross counts and census data, not
  Sanborn maps.
- **Non-economics reviews:** "Using Sanborn Fire Insurance Maps for Urban Historical Research
  and Reconstructions: A Review and Case Study", *J. Map & Geography Libraries* 2026
  (doi:10.1080/15420353.2026.2690910; T&F page blocked, so I saw only snippets). It mentions the
  Historical Urban Ecology (HUE) dataset, which used Sanborn-digitized street centrelines for
  ward boundaries in seven cities, and a 2021 Bridgeport CT study linking Sanborn to
  property-tax data. The OSU community 3D-modelling follow-up is
  https://link.springer.com/article/10.1007/s42803-026-00122-2 (not opened).

## 3. Methods and tools, with reported accuracy

| Task | Method | Reported accuracy | Source |
|---|---|---|---|
| Material from colour | HSV thresholds within a footprint (≥60% pixels match) | Building-level 0.905 (708/782); area-weighted 0.924; errors are mostly small outbuildings | ArchiveLens |
| Material plus footprint | Pixel SVM on RGB, then morphology and vectorizing | Weighted P/R/F above 0.9 (pixel); about 0.9 (object); weakest class P = 0.75 | Lin et al. 2023 |
| Footprint | RGB thresholding, dark-line stencils, polygonize, orthogonalize, manual split | F = 0.9385 (vs 0.5851 for Lin et al.'s method on the same Chicago data); about 3 min per sheet vs over 2 h | Otto and Lin 2025 |
| Footprint | YOLOv11s-seg | Box P 0.926, R 0.902, mAP50 0.936; mask P 0.930, R 0.905 | ArchiveLens |
| Use abbreviations | Mask R-CNN object detection of "D", "F", "A" and so on (6,776 labelled letters and words) | Weighted AP 0.92 (garages 0.80-0.84) | Lin et al. 2023 |
| Stories | Mask R-CNN on numerals 1, 1½, 2 | Weighted AP 0.72 (0.65-0.80) | Lin et al. 2023 |
| Use (multi-label) | **Zero-shot Qwen3-VL-8B** on per-building crops plus controlled vocabulary | Exact match 85.3% (535/627); micro-F1 0.853; macro-F1 0.739. Recall: Dwelling 93%, Auto 78%, Manufacturing 72%, Warehouse 67%, Flat 63%, **Store 61%, Saloon 57%**, Post Office 40% (n=5). Errors: rotated text, dense multi-label crops, dropped "Sal." | ArchiveLens |
| Sheet metadata (city, year, volume, sheet) | VLM plus filename prior | 100% on a 20-sheet audit | ArchiveLens |
| Specific symbols | Hough circles plus CNN+MLP | AUC 0.92-0.96; recall about 84% (about 90% after review); 20 times faster than visual coding | Tollefson et al. 2021 |
| Generic map text | mapKurator (patch text spotting, then merge, then lexical correction); ICDAR 2024/2025 MapText competitions (Rumsey, French cadastre, Taiwan; no Sanborn set) | Detection strong; recognition and linking "remain difficult" | arXiv 2306.17059; https://weinman.cs.grinnell.edu/pubs/li24icdar.pdf (via search) |
| Patch classification | MapReader (Alan Turing Institute, Ordnance Survey). No Sanborn application found | n/a | https://mapreader.readthedocs.io/ (via search) |

Lin et al. note that standard OCR does poorly on Sanborn labels, which look hand-lettered.
Neither paper extracts addresses or the full commercial vocabulary. Manual baseline from a
practitioner: about 3 hours to hand-digitize the footprints and centrelines of one Sanborn
sheet (https://www.bigwalls.net/GISWebsite/digitising/index.html, via search).

## 4. The LoC Sanborn Maps collection

- **Size:** about 50,000 editions and about 700,000 sheets, dated 1867-1981, for more than
  9,800 places in the US, Canada, Mexico and Cuba. "Approximately 69% of the atlases ... are
  digitized and freely available online". Digitizing started in 2014; "the last of these
  public domain map sheets were placed on the Library's webpage" in Aug 2020.
  (https://data.labs.loc.gov/sanborn/README.html ;
  https://blogs.loc.gov/maps/2021/05/new-fire-insurance-map-research-guide-available/)
- **Metadata I computed** from `metadata.csv` (S3 copy, last modified 2025-07-11):
  50,600 records, of which 35,119 are digitized with 440,152 image files. Digitized editions
  by decade: 1880s 3,689; 1890s 8,201; 1900s 8,755; 1910s 7,675; 1920s 3,311.

  | State | Records | Digitized | Digitized 1870-1922 | Places (1870-1922) | Image files (1870-1922) |
  |---|---|---|---|---|---|
  | Kansas | 1,402 | 964 | 901 | 217 | 5,363 |
  | Nebraska | 740 | 525 | 468 | 114 | 2,713 |
  | Iowa | 1,644 | 1,181 | 1,035 | 320 | 6,575 |
  | Ohio | 2,412 | 1,754 | 1,412 | 342 | 18,269 |
  | Michigan | 1,962 | 1,372 | 1,198 | 291 | 11,529 |
  | **Total** | 8,160 | 5,796 | 5,028 | 1,284 | 44,449 |

  Image files include title and index sheets. Places are counted by `City_text`.
- **Rights:** "The content of the Library of Congress online Sanborn Maps Collection is in
  the public domain and is free to use and reuse" (README; the loc.gov rights page itself
  returned 403 to my fetcher). The online set is sheets published before 1923, plus
  sheets from before 1963 whose copyright was not renewed. Sheets from 1923-1928 that
  became public domain from 2019 on are "mostly not digitized". The suggested credit is
  "Library of Congress, Geography and Map Division, Sanborn Maps Collection". Our 1870-1922
  window is fully covered.
- **Bulk access (preferred):** the LoC Labs "Sanborn Maps Data Package", created 2023-05-05,
  is in the public S3 bucket `s3://loc-sanborn-maps` (us-west-2; AWS Open Data Registry,
  https://registry.opendata.aws/loc-sanborn-maps/). It has metadata in CSV, JSON and JSONL,
  manifests (file id, item id, MD5, size, URL), JPG images, and **per-state zipped image
  folders** (`maps-by-state/`). The LoC advises downloading only the states you need because
  a full download "can take a very long time". The page gives no rate-limit guidance for S3.
  https://data.labs.loc.gov/sanborn/
- **IIIF and API:** each record has an IIIF manifest
  (`https://www.loc.gov/item/sanbornNNNNN_NNN/manifest.json`). Images are at
  `https://tile.loc.gov/image-services/iiif/service:gmd:...:<file>/full/pct:25/0/default.jpg`
  (full-resolution JP2 and GIF are also listed). JSON search API:
  `https://www.loc.gov/collections/sanborn-maps/?fo=json`.
- **Automated access rules** (https://www.loc.gov/apis/json-and-yaml/working-within-limits/):
  no API key is needed. Limits are **20 requests/min for the loc.gov JSON API** and
  **150/min for image services and /storage-services/**. Going over blocks you for 1 hour.
  "Rate limiting is strongly encouraged". Limits "may decrease and users may encounter 429
  status codes or HTML pages with CAPTCHAs even when operating below the rates listed", so
  pause on a 429 or a CAPTCHA. Keep page size at or below 1,000. Deep paging past 100,000 is
  unsupported. For large pulls, query facet by facet. From this cloud sandbox, www.loc.gov
  HTML and JSON returned a Cloudflare challenge (403), but the S3 bucket worked. That is
  another reason to use S3.
- Tutorials: the LoC "LC Maps for Robots" notebooks use the Sanborn collection as the
  bulk-download example (https://blogs.loc.gov/thesignal/2020/05/lc-maps-for-robots/).
  The Sanborn Maps Navigator (a Junior Fellow project) links about 32,000 atlases to
  Newspaper Navigator photos (https://blogs.loc.gov/thesignal/2021/01/sanborn-navigator/,
  via search).
