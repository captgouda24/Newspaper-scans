# Blue Book / Goodrich road network: novelty check (draft)

Draft written 2026-12-17 by a Claude literature-search subagent. It is a web search (WebSearch plus WebFetch), not a
full Google Scholar or JSTOR sweep. Several NBER, Wiley and ResearchGate PDFs returned HTTP 403, so for those items
the descriptions come from search-result abstracts and are marked as such. **Verify anything marked "unverified"
before citing it.**

What we built, for comparison: LLM transcription of about 20,000 Automobile Blue Book (1908–1923) and Goodrich
route-book routes, with about 200,000 cumulative town-by-town mileages plus road-surface text. These are geocoded to
GNIS and assembled into a **town-level road graph by edition year** (Ohio 1911–1920, the Northeast near-annually
1910–1921, the West and Plains in 1920), giving road mileage, topology and a surface class.

## Bottom line

I found **no economics, economic-history or digital-humanities work that transcribes Automobile Blue Books or
Goodrich route books as data**, and none that builds a US road network for any year before about 1930 with town
nodes, road mileages and surface. The nearest economics work starts in 1930 (Morin & Swisher, Rand McNally atlases)
or uses the 1920–1950 numbered highways (Rodriguez JMP). Pre-1925 quantitative road work uses aggregate road mileage
or spending by county or state (Lee 2012; Office of Public Roads bulletins), or modelled networks inferred from
building ages (Burghardt, Uhl et al. 2022). The Blue Book literature is cartographic history (Bauer 2009, 2018), which
uses the books qualitatively. Bauer explicitly lists comparing Blue Book route paths with booster trails and modern
highways as **open research**. The closest *methodological* analogue is the Michelin France/UK 1910/1930
digitisation (Litvine et al.), which is European and map-based rather than taken from route books.

## 1. Economics and economic history

| Work | URL opened / seen | Network covered | Closeness |
|---|---|---|---|
| **Morin, Miguel & Scott N. Swisher IV (2017). "The Effect of Infrastructure Investment in a Low-Growth Environment: Evidence from the Great Depression." Cambridge working paper (Keynes Fund).** | Opened full PDF: http://www.columbia.edu/~mm3509/docs/Morin_and_Swisher_Roads.pdf ; listing https://www.keynesfund.econ.cam.ac.uk/node/344 | Whole mainland US, **1930 and 1939**. State-level Rand McNally road-atlas scans from the Library of Congress were vectorised in ArcGIS, keeping paved vs unpaved roads (assumed speeds 60 vs 30 mph). Outputs are county-to-county travel times and market access, used to study manufacturing. Says the network "was digitized for the first time for this project." | **Closest economics analogue**: a full road network with surface classes and market access. It starts in 1930 (ours ends in 1923), is built from maps not route books, and works at county-centroid level with no annual panel. |
| **Rodriguez, R. Benjamin (2025–26 JMP, Univ. of Maryland). "Infrastructure Investment, Self-Employment, and Structural Change in the US Labor Market."** | Opened https://sites.google.com/umd.edu/rbenjaminrodriguez/ (abstract only) | The US Numbered Highway System, 1920–1950. Access is instrumented with the Army (Pershing-type) defense-route plan. Finds population growth and a shift from self-employment to wage work. Data sources and years digitised are **not stated on the page (unverified)**. | Close in era (1920s on). It covers trunk highways only (access yes/no), not every route, mileage or surface. |
| **Lee, Jason (2012). "An Economic Analysis of the Good Roads Movement." UC Davis ITS working paper / dissertation.** | Opened https://ideas.repec.org/p/cdl/itsdav/qt5ct198kp.html | US counties and states, 1904–1921. Uses Office of Public Roads road mileage and spending statistics (1904, 1909, 1914, 1921) with census data. Estimates output elasticities and effects on schooling. | Same period and question family (returns to Good Roads). Uses **aggregate county road mileage and expenditure, with no network or topology**. |
| **Bodenhorn, Howard (2021). "Bad Men, Good Roads, Jim Crow, and the Economics of Southern Chain Gangs." NBER WP 28405; published in *Essays in Economic & Business History* 41(2), 2023.** | Search result and abstract (NBER page returned 403); https://ebhsoc.org/journal/index.php/ebhs/article/view/553 | South Carolina state-highway-commission quality ratings of county road sections in the early 1920s. Topic is convict versus wage labour in road maintenance. | Uses early-1920s road *quality* data. It covers one state and is not a network. |
| **Dhar, Jay D. (2024). Dissertation, Univ. of Arizona (adviser Fishback): "The Diffusion of the Automobile and Motortruck…"** | https://repository.arizona.edu/handle/10150/672695 (search snippet) | Farm last-mile access to all-weather roads, 1929–1959, county panel with IV. Road data source **unverified** (probably Census of Agriculture "farms by kind of road" tables; that is my inference). | Road quality and automobile diffusion, but after 1929 and not a network. |
| **Eli, Shari, Joshua K. Hausman & Paul Rhode (2025). "The Model T." *Journal of Economic History*; NBER WP 31454.** | https://www.cambridge.org/core/journals/journal-of-economic-history/article/model-t/A783993184F1741EDC6F6A76B9D6D98D (search snippet) | State and county car registrations from 1909 onward. Mentions poor rural roads (e.g. Florida 1914: 16% surfaced) as context. | Automobile diffusion. Roads appear only as context. |
| **Jaworski, Taylor & Carl T. Kitchens (2019). "National Policy for Regional Development: Historical Evidence from Appalachian Highways." *REStat*; NBER WP 22073.** Also Jaworski, Kitchens & Nigai, "Highways and Globalization" (NBER WP 27938). | Search snippets: https://www.nber.org/papers/w22073 | Digitised Rand McNally atlases for **1959/1960, 1985 and 2010** (Appalachian, Interstate, US and state highways). Market-access design. | Same method (atlas digitisation plus market access), post-1959. A Jaworski–Kitchens "Highways in the Twentieth Century" WP (2022) is cited in a thesis, but I **could not find or verify** its content. |
| **Allen, Treb & Costas Arkolakis (2014 QJE "Trade and the Topography of the Spatial Economy"; 2022 REStud "The Welfare Effects of Transportation Infrastructure Improvements").** | NBER pages (PDFs returned 403); snippets only | Modern networks: Interstate and present-day highways, rail and water; FHWA traffic data in the 2022 paper. **No evidence that either digitises 1920s maps.** The Interstate counterfactual removes the Interstate from the modern network. | Not close (modern data). |
| Donaldson & Hornbeck (2016 QJE); Baum-Snow (2007); Michaels (2008); Duranton, Morrow & Turner (2014); Frye and others on Interstates with the Pershing map as IV | https://dave-donaldson.com/wp-content/uploads/2016/10/Donaldson_Hornbeck_Railroads_paper.pdf and others, via snippets | Railroads and waterways 1870–1890 (with wagon-cost assumptions); Interstates after 1947, using the 1922 Pershing map or the 1947 plan as instruments. | Methodological templates (market access). None covers pre-1930 roads as a measured network. |
| Galiani, Jaramillo & Uribe-Castro (2023). "Market Access and Migration: Evidence from the Panama Canal Opening…" NBER WP 31551 | Search snippet | 1920 county market access via rail and water; the road component is **unclear/unverified**. | Not a road network. |
| Perlman & Sprick Schuster (2016 JEH, "Delivering the Vote"); Feigenbaum and others on RFD | Search snippets | Rural Free Delivery rollout, for which passable roads were a precondition. | Adjacent only. |

Searched but **nothing found** linking these authors to pre-1930 US road *networks*: Kitchens (beyond the above),
Brooks, Lewis/Severnini (electrification), Fishback (New Deal spending; no 1910s road network found), Atack
(rail/water GIS), Hornbeck & Rotemberg (railroads and CMF), Hong, Zou, Monras, Swisher (railroads, apart from the
Morin–Swisher roads paper above), Weingroff (FHWA narrative histories that quote Blue Book road conditions as
anecdote). I also found no economics paper studying the Federal Aid Road Act of 1916 or the 1921 Act with a
county-level difference-in-differences design. No search turned one up; this does not prove none exists.

## 2. History, geography and digital humanities

| Work | URL | What it covers | Closeness |
|---|---|---|---|
| **Bauer, John T. (2009). "The Official Automobile Blue Book, 1901–1929: Precursor to the American Road Map." *Cartographic Perspectives* 62: 4–26.** | Opened full text (Semantic Scholar PDF): https://pdfs.semanticscholar.org/8292/4335abb193e0b19babeec9b52652c430c911.pdf | Cartographic and business history based on 12 volumes; route counts per volume (e.g. 62 routes in 1901; 500–800 per volume later). **Qualitative: no transcription, no GIS.** Its conclusion asks: "do state and federal highways today consist of old Automobile Blue Book routes? … Research that compares the actual paths of Blue Book routes with the paths of 'booster' highways and modern highways is necessary." | The main Blue Book scholarship. It shows the network question was open as of 2009. |
| **Bauer, John T. (2018). "Navigating Without Road Maps: The Early Business of Automobile Route Guide Publishing in the United States."** | https://www.researchgate.net/publication/325189388 (snippet; 403 on open) | Business history. Counts Nebraska routes (48 in the 1921 vol. 7, 20 by 1924). | Small counts used descriptively. Not data on the network. |
| Akerman, James R. "American Promotional Road Mapping in the Twentieth Century" (*Cartography and GIS*, 2002) | https://geography.wisc.edu/histcart/wp-content/uploads/sites/12/2017/04/06akerman.pdf (snippet) | History of road maps and guides; Blue Books as the genre standard. | Qualitative. |
| Hugill, Peter J. (1982). "Good Roads and the Automobile in the United States 1880–1929." *Geographical Review* 72(3): 327–349 | https://humangeography.commons.gc.cuny.edu/wp-content/blogs.dir/3585/files/2018/01/roads-1.pdf (snippet) | Narrative history with a 1926 Rand McNally network map; RFD and market-access motives. | Qualitative. |
| Lincoln Highway Association Official Map (1913, 1920s and 1928 alignments) | https://www.lincolnhighwayassoc.org/map/ (snippet) | One trail's alignments as an interactive web map. The LHA **does not share** the GIS files. An OpenHistoricalMap Lincoln Highway project also exists. | A single trunk route. |
| Morrison, Sean & Christina M. Hupy (2014). "Mapping the Yellowstone Trail with GIS." UW–Eau Claire poster | Opened https://minds.wisc.edu/handle/1793/72008 | GIS of one auto trail, historic and modern alignments. Sources not stated. | A single trail. |
| Auto-trail catalogues: Michigan Highways auto-trail tables; Dave Schul's North American auto-trail catalogue; AARoads | https://www.michiganhighways.org/indepth/auto_trails2.html and others | Lists of named trails with termini. **No GIS dataset found** for the Dixie Highway, National Old Trails or the auto-trail system as a whole. | Trunk-route lists only. |
| Digitised 1910s–1920s maps (raster scans, not vector data): Rand McNally Auto Trails maps 1920–25 (Yale, Wisconsin Historical Society, Newberry); 1918+ state highway maps (MO, OR, WI, MN, PA); BPR 1925 traffic charts (LOC); Goodrich Route Book of Ohio 1916 (LOC) | e.g. https://www.wisconsinhistory.org/record/image/W014295 ; https://www.loc.gov/resource/gdc.00538956181/ | Scanned images. | Potential validation sources, not competing datasets. |
| UMN "Twin Cities State Highway Network (1920–1995)" | https://geodata.lib.berkeley.edu/catalog/c95016ec-811f-41d1-a72f-cf6603e86f50 | Vector state highways for one metro area, with year built. | Local, trunk only. |

## 3. Datasets of US road distances or networks before 1925

| Dataset | URL | Nature | Closeness |
|---|---|---|---|
| **Burghardt, Uhl, Lerman & Leyk (2022). "Road network evolution in the urban and rural United States since 1900." *Computers, Environment and Urban Systems* 95:101803**; county statistics on figshare; CHRONEX-US (Uhl, Burghardt & Leyk 2025, arXiv 2506.16625) | https://repository.library.noaa.gov/view/noaa/51873 ; https://figshare.com/articles/dataset/Historical_county-level_road_network_statistics_for_the_conterminous_United_States_1900_-_2015_/19593460 | **Modelled, not observed.** Today's road segments are dated by the construction year of nearby buildings (ZTRAX/HISDAC-US), assuming roads only grow and are never removed. County statistics come in time slices (1880–1920, 1900–1940, …). | Covers the period but cannot show inter-town rural trunk roads, mileages along historical routes, surface, or roads that were later dropped. |
| **Litvine, Thévenin, Starzec, Mille et al. "Historical Road Networks of France and Great Britain (1910–1930)," Zenodo v1.3 (2026); and Litvine et al. (2026), "A Model for Road Transport in France and the UK, 1910–1930," *Transactions in GIS*.** | Opened https://zenodo.org/records/23155976 ; Wiley page (403) | Michelin map sheets vectorised for France c.1910 and c.1930 and GB c.1930. Roads classed by quality (good, average, poor) and width; used for travel-time models. | **Closest analogue anywhere for the same years** (road quality plus travel time, 1910–1930). It is Europe only and built from maps. |
| Office of Public Roads / BPR statistics (USDA Bulletin 1279, rural highway mileage 1904/1909/1914/1921) | https://ia803201.us.archive.org/17/items/ruralhighwaymile1279ande/ruralhighwaymile1279ande.pdf (snippet) | State and county totals by surface type. | Aggregates, not a network. |

No ready-made dataset of **town-to-town road distances before 1925** turned up in any search.

## What looks new in our project

1. **The source.** I found no prior use of Automobile Blue Books or Goodrich route books *as transcribed data*. Every
   use I found is qualitative (Bauer, Akerman, Hugill, FHWA/Weingroff anecdotes, genealogy blogs).
2. **The period and frequency.** Measured US road networks in economics begin in 1930 (Morin–Swisher) or with
   the 1920s–50s numbered highways (Rodriguez). Ours is **1910–1921, near-annual in Ohio and the Northeast**, which
   covers the Good Roads, 1916-Act and early-1921-Act period, where economics has had only aggregate county mileage
   and spending (Lee 2012).
3. **The level of detail.** Town nodes, with distances that are *observed road mileages* rather than map-traced or
   modelled, plus surface text. Links added and dropped can be followed year by year. Neither the modelled
   (Burghardt/Uhl) nor the atlas-based (Morin–Swisher, Jaworski–Kitchens) datasets can show a road being dropped
   or re-routed within a year or two.
4. **The method.** LLM transcription of route-book prose into a graph. I found no precedent for historical road
   guides; there are LLM-on-historical-tables papers in general (e.g. arXiv 2505.11599).

Caveats to state honestly: coverage is uneven (the West and Plains only in 1920), and Blue Books record touring routes
chosen by clubs and pathfinders, not every public road. Morin–Swisher's 1930 Rand McNally network and the Census
of Agriculture road-type tables (if they exist as I believe; unverified) are natural external validation targets.

## Searches run (for reproducibility)

Queries combined: "Automobile Blue Book" with economics, GIS, data or working paper; Goodrich route book; Good Roads
movement with economic history; Federal Aid Road Act 1916 with county effects; 1920s paving or state highway
maps digitised; Numbered Highway System 1926 with GIS and economics; Rand McNally Auto Trails with digitised and
economics; Pershing map with economics; Lincoln, Dixie, Yellowstone and National Old Trails GIS; Allen–Arkolakis
data; Jaworski–Kitchens pre-Interstate; Bureau of Public Roads county mileage; historical road distances
dataset; route guides with LLM or digital humanities; Bauer follow-ups.

## Follow-up check (main session, 2026-12-17)
- Web searches ("Automobile Blue Book" + road network/data/economics; route guides transcribed + market access) found
  only the cartographic-history work (Bauer 2009, 2018; Akerman) and scanned copies. No dataset, no economics use.
- NBER w31551 (Galiani, Jaramillo, Uribe-Castro 2023, Panama Canal and the Great Migration) uses "the transportation
  network available in 1920". Its PDF could not be read here (NBER 403; the IZA copy is too large to fetch), so
  whether it contains roads is still **unverified**. Its subject (a canal shock) suggests rail and water.
- Not swept: Google Scholar, JSTOR, EconLit. Read this as "no prior work found by a broad web search", not as proof.
