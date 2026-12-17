# Blue Book road network: novelty check against existing data and digitization projects (draft)

Date: 2026-12-17. Scope: does any dataset, GIS layer or digitization project already cover the
Automobile Blue Book / Goodrich route-book network (about 20,000 routes and 200,000 town-to-town cumulative
mileages, 1908–1923, geocoded to GNIS, built into a town-level road network for each edition year)?

Method: WebSearch (about 25 queries), WebFetch of the sources listed below, and GitHub repository search
through `gh api search/repositories`. "Opened" means I fetched the page and read it. "Snippet only" means
I saw it only in a search result: the fetch was blocked (403 or 503) or I did not try.

## Verdict

No existing dataset covers the Blue Book or Goodrich route books as structured data. The nearest things are:

1. a hand-digitized *national* road network from Rand McNally atlases, for **1930 and 1939 only** (Morin & Swisher);
2. about 60–90 OpenStreetMap auto-trail route relations that *cite* Blue Book route logs but are drawn on
   present-day roads, now being disputed or deleted;
3. single-highway enthusiast maps (Lincoln Highway Association), with no data released;
4. modeled road-age datasets (Uhl et al.), which infer historical roads from 2019 roads and settlement extents
   rather than observing them.

None of these has edition-by-edition town-to-town mileages, route topology for every Blue Book route, or
road-surface text before 1930. I found no transcription of the Blue Book in Wikisource, GitHub, Kaggle, Zenodo
or Dataverse. Two things here look new: the data (a pre-1925 US road network observed year by year), and
applying LLM extraction to route books. An LLM pipeline for historical tables does exist, but it was used on
vehicle registrations.

## Items checked

| # | Item | URL opened | Coverage | Format / licence | How close |
|---|------|-----------|----------|------------------|-----------|
| 1 | Morin & Swisher, "The Effect of Infrastructure Investment in a Low-Growth Environment: Evidence from the Great Depression" (Cambridge) | http://www.columbia.edu/~mm3509/docs/Morin_and_Swisher_Roads.pdf (opened, text read) | Whole US mainland, **1930 and 1939**. Rand McNally state road atlas scans from the LoC, vectorized in ArcGIS with manual fixes. **Paved vs unpaved** roads, county-to-county travel times. | Paper says "the original raw maps and the bilateral distance matrix are available online at the website of the corresponding author". Licence not stated; I did not verify that the GIS itself is released. | **Closest national road GIS.** Map-based (vector lines plus a 2-class surface), not route-book mileages, and it starts 7+ years after the end of our panel. Complementary: our 1908–1923 network could link to their 1930 network. |
| 2 | OpenStreetMap `network=US:auto_trail` relations citing Blue Book route logs; OHM forum thread "Automobile Blue Book" | https://forum.openhistoricalmap.org/t/automobile-blue-book/477 (opened) | About 60 OSM relations cite Blue Book route logs, mainly AL/FL/GA plus some Ohio (e.g. Dixie Highway Hamilton–Cincinnati 1918, Blue Book routes 708/775). Main mapper inactive since 2013; about 30% of the citations since removed. The OSM forum counts 90 auto-trail relations in all, some called "pseudohistoric". | OSM data (ODbL). Geometry follows **present-day** roads. No mileages and no years per edition. | **Closest use of the Blue Book as a source.** A handful of trunk trails, hand-traced, contested. Not a dataset in any research sense. |
| 3 | OpenHistoricalMap US Highways project and coordination thread | https://wiki.openstreetmap.org/wiki/OpenHistoricalMap/Projects/United_States/Highways ; https://forum.openhistoricalmap.org/t/organizing-coordinating-reconstructing-old-us-national-road-maps/219 (both opened) | Topic guide (military roads, postal routes, auto trails, Pershing Map, 1926 US routes). Thread: the priority is Interstates; some US 66 in OK; Lincoln Highway and Route 66 project pages are rough drafts. Blue Book named only as a possible source. | CC BY-SA wiki; OHM data CC0. | Not close. Planning, and trunk routes only. |
| 4 | OSM wiki "Other relations for nationally significant highways in the US" | https://wiki.openstreetmap.org/wiki/Other_relations_for_nationally_significant_highways_in_the_United_States (opened) | Dixie Highway, Historic US 20, Lincoln Highway (OH/PA), National Road, Route 66 relations. No historical sources cited. | ODbL | Not close. |
| 5 | Lincoln Highway Association official map | https://www.lincolnhighwayassoc.org/map/ (opened) | One highway. 1913 route plus 2nd and 3rd generation realignments up to 1928, from about 20 years of member research. | Interactive only. LHA "does not share electronic files or computer code". | Detailed for one trunk route. No data, no mileages, no network. |
| 6 | Digital-Desert "Automobile Blue Book, 1921" | https://digital-desert.com/notr/blue-book.html (opened) | Hand-typed excerpts of 5 Blue Book routes (625–629, Flagstaff to LA, about 560 mi), National Old Trails Road. | Web page, no licence. | Hobbyist transcription of about 5 routes; ours has about 20,000. |
| 7 | Uhl, Burghardt et al.: county-level historical road statistics 1900–2015 (figshare); CHRONEX-US (arXiv 2506.16625) | https://export.arxiv.org/abs/2506.16625 (opened). Figshare 19593460: snippet only (403). | Whole US. Road ages **inferred** by clipping 2019 USGS roads to HISDAC-US built-up extents (time slices such as 1900–1940). Urban/peri-urban local roads for CHRONEX. | Figshare / Harvard Dataverse, open. | Different: modeled presence of local roads, not observed intercity routes, mileages or surface. |
| 8 | Uhl et al., "Road Network Evolution in the Urban and Rural US Since 1900" | snippet only (ResearchGate) | 3 study areas, 42 USGS topo sheets 1890–1950, image processing. | — | Small-area, from topo maps. Not close. |
| 9 | Twin Cities State Highway Network 1920–1995 (Univ. of Minnesota) | Berkeley GeoData page returned 403; NYU redirected. **Snippet only.** | Minneapolis–St Paul metro state highways, 1920–1995, shapefile, "not previously digitized". | Public shapefile | One metro area, state trunk highways only. |
| 10 | Rand McNally Auto Trails maps 1917–1926 (David Rumsey, UNL, Newberry, Yale, Indiana State Library, Berkeley) | Search results only; record pages not fetched | Many regional sheets 1919–1927, scanned (JPEG/MrSID). | Mostly public-domain scans | **Raster only.** I found no vectorized auto-trails layer. Whether Rumsey's Georeferencer has georeferenced these sheets is unverified, and that would be raster anyway. |
| 11 | 1926 AASHO US numbered highway map | Search results only | Scans on Wikimedia Commons, Yale, NYU. NTAD modern US routes shapefile. | PD scans | I found no vector GIS of the 1926 system (unverified absence). |
| 12 | Blue Book scans: Wikipedia list (HathiTrust, USC 1910–17, UT Perry-Castañeda city maps), archive.org djvu OCR text, Newberry | https://en.wikipedia.org/wiki/Automobile_Blue_Book (opened) | Page images plus raw OCR (archive.org `_djvu.txt`). | PD | Raw OCR only. No structured routes or mileages. No Wikisource transcription found. |
| 13 | Goodrich Route Books (NYPL, HathiTrust, Bangor PL, Yale, LoC) | Search results only | Scans of some editions 1914–1918 (NY, New England, NJ, Texas, N. California, Ohio). | PD scans | No structured data found. |
| 14 | Bauer (2009) *Cartographic Perspectives* 62; "Navigating Without Road Maps" (business history) | Search results only | Histories of the Blue Book. | — | Scholarship, no data. |
| 15 | FHWA Weingroff, "National Old Trails Road" part 4 | fhwa.dot.gov/infrastructure/not4.cfm returned 503; snippet only | Quotes 1921 Blue Book segment mileages for the NOTR. | — | Narrative use of a few routes. |
| 16 | ICPSR 36353 (Atack et al.), historical transport GIS | 403; snippet only | Canals, rivers, railroads to about 1911. **No roads.** | ICPSR | Analogous railroad layer; not roads. |
| 17 | Eli, Hausman & Rhode, "The Model T" (JEH 2025) and "Transportation Revolution: The Car in the 1920s" (AEA P&P 2022), openICPSR 208251 / 168981 | Search results only | County and state vehicle registrations. | openICPSR | Demand side (cars), no road network. |
| 18 | NBER w31551 "Market Access and Migration" (Panama Canal) | 403; snippet only | Says it uses "GIS data on the transportation network available in 1920". Which roads are in it is **unverified**. | — | Possibly a coarse 1920 network. Worth checking its data appendix. |

## Method precedents (LLM or ML extraction of historical guides)

- **Bäcker-Peral, Meursault & Severen, "Can LLMs Credibly Transform the Creation of Panel Data from Diverse
  Historical Tables?"** (Philadelphia Fed WP 25-28, June 2026 version). Opened:
  https://cseveren.github.io/files/Hist_LLM.pdf. Multimodal LLM pipeline on county vehicle-registration tables
  from early-20th-century state reports. 95.4% exact cell match against a human gold standard, about 1/50 the
  cost of outsourcing. **The closest precedent in method** (same period, same LLM approach, related subject),
  but its source is tables, not route books.
- **World Historical Gazetteer: 1856 RGS *Gazetteer of the World* to linked data** (Zenodo 21693497, WHG GitHub
  pages). Snippet only. OCR, then LLM-typed extraction (Llama 3.3 with gpt-oss checks), then reconciliation to a
  gazetteer. Close in shape (LLM extraction plus place linking), but a gazetteer, not routes.
- **Negro Motorist Green Book digitizations** (NYPL "Navigating the Green Book", GitHub repos
  `nypl-publicdomain/greenbook-map`, `cengel/GreenBook`, `benda18/mapping_greenbook`, `hadro/green-books`).
  These geocode business **listings** (points) from a travel guide. There are no routes or mileages, and the
  extraction is manual or OCR, not LLM.
- German city directories with multimodal LLMs, and German patents 1877–1918 (arXiv 2512.19675): snippets only.
  Different sources.

## GitHub search (gh api search/repositories)

Queries: "blue book automobile", "automobile blue book", "auto trails", "historical roads 1920",
"lincoln highway", "historic highways gis", "green book negro motorist". Every Blue Book hit is a Kelley Blue
Book car-price clone, and "auto trails" returns unrelated repos. "historical roads 1920" and
"historic highways gis" return nothing. Green Book geocoding repos exist (see above). **No repository holds
Blue Book route data.**

## Not checked or unverified

- NHGIS (no road layers, as far as I know; not opened this session). Harvard Dataverse and Zenodo were searched
  only through web search, not their own search pages.
- Rumsey Georeferencer status of the Auto Trails sheets. Kaggle (no hits came up in web search; the site was not
  searched directly).
- State DOT history GIS beyond Minnesota (MnDOT, Indiana and Mississippi have scanned 1920s maps only).
- Data release and licence for Morin & Swisher. Contents of the NBER w31551 1920 network.

## What is new here

1. **Period:** an *observed* intercity road network for 1908–1923. The earliest national digitized road network
   I found is 1930 (Morin & Swisher).
2. **Panel by edition:** a network rebuilt year by year (e.g. Ohio 1911–1920), so route openings and
   realignments can be seen. No other source has year-by-year topology before 1926.
3. **Detail:** about 20,000 routes and about 200,000 cumulative town-to-town mileages, against a few hundred
   trunk trails anywhere else, plus route-level **surface text**. The nearest surface data is a two-class
   paved/unpaved split in 1930/39.
4. **Source class:** first structured extraction of the Blue Book and Goodrich route books at all. Earlier use
   is about 5 routes typed by hobbyists, and about 60 OSM relations that cite route numbers.
5. **Method:** an LLM reading of a whole series of route books, plus GNIS geocoding. The nearest precedent is
   the Philadelphia Fed LLM table pipeline (vehicle registrations).
