# Literature and dataset search (checked 2026-12-05)

Scope: prior work relevant to (a) intranational trade costs from town-to-town price gaps, (b) store "shopping reach" from which towns' newspapers carry a store's ads, and (c) the link between the two, using Chronicling America (CA) 1900–1925.

Rules for this note:
- Every entry has a URL that was opened or appeared in search results.
- Where only an abstract or a search snippet was seen, the entry says so.
- "How close" is a one-line judgement relative to our project.

---

## Summary: closest prior work

**Bottom line:** we found no paper that extracts store-ad prices from US newspapers at scale. We also found none that measures trade costs from retail price gaps between towns, or that maps store catchments from where ads appear. Every piece needed exists separately (ad boxes, circulation geography, price-gap methods, catalog-price LLM extraction). The combination appears to be new.

1. **Newspaper Navigator ad boxes exist, are public, and are usable. This replaces our layout-detection step for CA pages through 1922. Coverage is thin for 1923–25.**
   - Per-year files `{year}_ads.jsonl.gz` (1850–1950) are mirrored on Hugging Face at https://huggingface.co/datasets/davanstrien/newspaper_navigator.
   - The original LoC host (`news-navigator.labs.loc.gov/prepackaged/{year}_ads.json`) now 307-redirects to the LoC Labs page, so the files can no longer be downloaded there.
   - Each row is one ad box with these fields: lccn, date, page, normalized box, score ≥ 0.9, OCR text inside the box, place of publication, and a page_url to the CA jp2.
   - 1900–1925 is about 17.3 GB compressed. Details are in item 5.
2. **(a) Trade costs from price gaps. Closest prior work:**
   - Federico & Sharp (2013), state-level farm-price dispersion and US railroads, pre-1920 and interwar.
   - Cater & Lew (2018), law-of-one-price deviations vs distance across about 100 US/Canadian cities in the 1920s.
   - Eckard (2004), store-level dispersion in the 1901 government retail price survey.
   - Slaughter (1995/2001), 1820–60 convergence across cities.
   - Coleman (2009), Chicago–NY corn arbitrage.
   - None of these uses many small towns, newspaper-ad retail prices, or road/truck variation. The methods template remains Atkin & Donaldson (w21439) and Donaldson (AER 2018) / Donaldson & Hornbeck (QJE 2016).
3. **(b) Shopping reach. Closest prior work:**
   - Contemporary rural-sociology and marketing studies that delineated trade areas by field survey: Galpin 1915 (Walworth Co., WI, 12 trade centers); Zimmerman on Minnesota trade centers 1905–29; Kolb & Day's 1950 Walworth restudy; Reilly 1929/1931.
   - Park (1929) and Park & Newcomb (1933), who used **newspaper circulation** to map metropolitan hinterlands.
   - We found no study that uses the location of store ads across newspapers to measure catchments.
   - On cars and retail, Eli, Hausman & Rhode ("The Model T", JEH 2025) give county car-ownership data but do not study retail geography.
4. **Circulation geography.** The best source is the town-level 1924 Audit Bureau of Circulations (ABC) data of Gentzkow, Shapiro & Sinkinson (AER 2014), deposited as openICPSR project 100007, "Circulation of US Daily Newspapers, 1924". It covers each daily's circulation in every town receiving at least 25 copies: 12,188 towns and 28,779 newspaper-town pairs in their full sample. For counts and locations of papers by year, use the US Newspaper Panel 1869–2004 (ICPSR 30261) and UNT's OCR of Ayer's 1910–1922.
5. **(c) Ad prices at scale with LLMs.** The closest analogue is in catalogs, not newspapers: Bäcker-Peral & Wittenbrink, "Cataloging Growth" (SSRN 2026), with 5.1M Sears listings extracted by LLM, 1900–1990.
6. **Ad corpora outside the US:** Basel Avisblatt (about 862k ads, 1729–1844), SIAMESET (426,777 Dutch ads, 1945–95), and Wevers's work on Delpher ads. None of these extracts retail prices for a price index.

---

## 1. Prices from historical newspaper ADVERTISEMENTS (and close substitutes)

| Work | What it is | How close to our project |
|---|---|---|
| Bäcker-Peral & Wittenbrink, "Cataloging Growth: A Re-Evaluation of 1900–1990", SSRN 2026. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7148959 (summary: https://www.edwardconard.com/macro-roundup/cataloging-growth-a-re-evaluation-of-1900-1990/) | 5.1M Sears catalog listings, LLM extraction of product attributes, hedonic quality-adjusted goods price index 1900–1990. | Closest on method (LLM price/attribute extraction at scale), but national catalog prices with no spatial variation. |
| Gordon, "Apparel Prices 1914–93 and the Hulten/Bruegel Paradox", NBER w11548. https://nber.org/papers/w11548 | More than 16,000 Sears catalog apparel observations, matched-model and hedonic indexes. | Catalog prices, hand-collected; no geography. |
| Gordon, "Specification Price Indexes from Sears Catalog Data", ch. in *The Measurement of Durable Goods Prices* (NBER 1990). https://www.nber.org/books-and-chapters/measurement-durable-goods-prices/specification-price-indexes-sears-catalog-data | 68 Sears catalog durable-goods indexes vs PPI (catalog indexes grow about 1.3%/yr slower). Notes Rees (1961) used Sears data for 1893–1914. | Catalog benchmark for national prices; useful as the "mail-order outside option" price. |
| Rees, *Real Wages in Manufacturing, 1890–1914* (NBER/Princeton 1961). https://www.nber.org/books-and-chapters/real-wages-manufacturing-1890-1914 | Cost-of-living index 1890–1914. Per later citations (Lyons et al. 2024, and a search snippet of NBER chapter c2286), it includes a rent index built from **newspaper advertisements** (six cities) and Sears catalog prices. | Earliest US use of newspaper ads for prices that we found; hand-collected, few cities. |
| Lyons, Shertzer, Gray & Agorastos, "The Price of Housing in the United States, 1890–2006", Philadelphia Fed WP 24-12 (rev. Oct 2025). https://www.philadelphiafed.org/-/media/FRBP/Assets/working-papers/2024/wp24-12.pdf | 2.7M newspaper real-estate listings, 30 cities, 1890–2006. | Largest US newspaper-ad price dataset found (housing, not goods); shows ad-based price series are accepted. |
| Kholodilin, Limonov & Waltl, St. Petersburg rents 1880–1917 (HSE WP 213/EC/2019). https://wp.hse.ru/data/2019/02/14/1192633280/213EC2019.pdf | More than 5,000 rental ads from one newspaper, hedonic rent index. | Ad-based prices, small and manual. |
| Engel, "Patterns of Everyday Exchange: Big Historical Data and the Case of the Basel Advertisement Paper, 1729–1844", *Jahrbuch für Wirtschaftsgeschichte* 64(1), 2023. https://econpapers.repec.org/RePEc:bpj:jbwige:v:64:y:2023:i:1:p:143-178:n:4 ; project/data: https://avisblatt.philhist.unibas.ch/ , https://zenodo.org/records/8278751 | About 862,000 ads digitized and classified, linked to food prices and discretionary income. | Large ad corpus with economics questions; Swiss, pre-1845, not a retail price panel. |
| Eckard, "The 'Law of One Price' in 1901", *Economic Inquiry* 42(1), 2004, 101–110. https://econpapers.repec.org/RePEc:oup:ecinqu:v:42:y:2004:i:1:p:101-110 | Uses the 1901 government survey of retail prices for 4 products at more than 1,500 stores; finds lower dispersion than today. Abstract only seen. | Store-level 1901 prices; the benchmark and validation target for our ad prices. |
| Kackmeister, "Yesterday's Bad Times Are Today's Good Old Times: Retail Price Changes Are More Frequent Today Than in the 1890s", *JMCB* 39(8), 2007 (FEDS 2005-18). https://www.federalreserve.gov/pubs/feds/2005/200518/200518abs.html | Retail price microdata 1889–91 vs 1997–99. The underlying 1889–91 source was not confirmed from what we saw. | Historical store-level micro prices; not from ads. |
| Levy & Young, "'The Real Thing': Nominal Price Rigidity of the Nickel Coke, 1886–1959", *JMCB* 36(4), 2004. https://econpapers.repec.org/RePEc:pra:mprapa:1046 (PDF https://mpra.ub.uni-muenchen.de/1046/1/MPRA_paper_1046.pdf) | Coke at 5¢ for 70 years; RPM in bottler contracts plus vending and coin technology. Uses Coca-Cola ads and records. | Branded-good price history from ads; one good. |
| Knotek, "Convenient Prices, Currency, and Nominal Rigidity", KC Fed RWP 05-11. https://www.kansascityfed.org/documents/5362/pdf-RWP05-11.pdf | Newspaper cover prices 1904–2004. | Tangential. |
| Hoover, "Retail Prices after 1850", in *Trends in the American Economy in the Nineteenth Century* (NBER 1960). https://www.nber.org/books-and-chapters/trends-american-economy-nineteenth-century/retail-prices-after-1850 ; Hoover (1958) JEH https://ideas.repec.org/a/cup/jechis/v18y1958i03p298-316_10.html | Retail CPI mainly 1851–1880, built chiefly from the Weeks Report. | National series. Covers 1851–80, not the 1890s; "Hoover's 1890s retail prices" was not found as such. |
| BLS Bulletin 140, "Retail Prices, 1890 to December 1913" (Feb 1914). https://fraser.stlouisfed.org/title/retail-prices-161/retail-prices-1890-december-1913-476838 ; series https://fraser.stlouisfed.org/title/retail-prices-161 ; later Bulletin 315 (1913–21) https://fraser.stlouisfed.org/title/retail-prices-161/retail-prices-1913-december-1921-5365/fulltext | BLS city-level retail food prices (about 40–51 cities from 1913). | Validation series for large cities only; no small towns. |
| 18th Annual Report of the Commissioner of Labor (1903), "Cost of Living and Retail Prices of Food" (1901 survey). https://fraser.stlouisfed.org/title/6306/item/608452 | 1901 family budgets plus retail food prices 1890–1901 by store and locality. ICPSR's Cost of Living series (https://www.icpsr.umich.edu/web/NACDA/series/171) did not visibly include a 1901 microdata file. | Best 1901 store-price benchmark; its digitization status was not confirmed. |
| Food Timeline, historic food prices. https://foodtimeline.org/foodfaq5.html ; Arizona Historical Society Ayres index of food-price ads 1877–1910. https://arizonahistoricalsociety.org/wp-content/uploads/2023/07/library_Ayres-Index_Food-Prices.pdf | Manual, anecdotal compilations of ad prices. | Not research datasets. |
| Atalay, Phongthiengtham, Sotelo & Tannenbaum, "The Evolution of Work in the United States", *AEJ: Applied* 12(2), 2020. https://www.aeaweb.org/doi/10.1257/app.20190070 | About 8.3M newspaper job-ad texts (NYT, WSJ, Boston Globe 1940–2000). | Ad text at scale in economics; job ads, post-1940. |

**Not found:**
- Any study extracting goods prices from US newspaper store ads at scale, with or without OCR/ML/LLM.
- A grocery-ad price index.
- A "billion prices"-style historical scraped-price panel; the catalog work above is the nearest analogue.
- Rockoff on newspaper-ad prices: searches returned nothing attributable to him.

## 2. Newspaper commodity price quotations, market integration and trade costs within the US

| Work | What it is | How close to our project |
|---|---|---|
| Federico & Sharp, "The Cost of Railroad Regulation: The Disintegration of American Agricultural Markets in the Interwar Period", *Economic History Review* 66(4), 2013, 1017–1038. https://econpapers.repec.org/RePEc:bla:ehsrev:v:66:y:2013:i:4:p:1017-1038 ; WP https://www.economics.ku.dk/research/publications/wp/dp_2011/1117.pdf | State-level farm prices; dispersion falls until WWI, then disintegration after the 1920 Transportation Act. Abstract seen. | Closest US time series of intranational integration in our period, but at state level and with no trucks or roads. |
| Cater & Lew, "The impact of climate on the law of one price: A test using North American food prices from the 1920s", *Canadian J. Econ.* 51(4), 2018. https://ideas.repec.org/a/wly/canjec/v51y2018i4p1191-1220.html | Grocery prices in more than 100 US/Canadian cities in the 1920s; LOP deviations vs distance and border. The data source was not stated on the page. | Closest cross-sectional distance-elasticity design for the 1920s; cities only. |
| Slaughter, "The Antebellum Transportation Revolution and Factor-Price Convergence", NBER w5303 (1995); JIE 2001 version. https://www.nber.org/papers/w5303 | Commodity prices converge across US cities 1820–60, wages much less. | Classic intranational price convergence; earlier period, few cities. |
| Coleman, "Storage, Slow Transport, and the Law of One Price: Theory with Evidence from Nineteenth-Century U.S. Corn Markets", *REStat* 91(2), 2009. https://ideas.repec.org/a/tpr/restat/v91y2009i2p332-350.html ; WP https://ideas.repec.org/p/mie/wpaper/502.html | Weekly Chicago/NY corn spot and futures prices, storage and transport costs. | Arbitrage and price-gap methods; two markets. |
| Jacks, "Intra- and international commodity market integration in the Atlantic economy, 1800–1913", *EEH* 42(3), 2005. https://ideas.repec.org/a/eee/exehis/v42y2005i3p381-413.html | Wheat, 10 countries, intra- and international convergence. | Method reference; little US town detail. |
| Uebele, "National and international market integration in the 19th century: Evidence from comovement", *EEH* 48(2), 2011. https://econpapers.repec.org/RePEc:eee:exehis:v:48:y:2011:i:2:p:226-242 | Dynamic factor model splits wheat prices into international, national and local parts; US integrates late. | Method reference (local vs national components). |
| Donaldson & Hornbeck, "Railroads and American Economic Growth: A 'Market Access' Approach", *QJE* 131(2), 2016. https://ideas.repec.org/a/oup/qjecon/v131y2016i2p799-858..html | County market access, 1890 railroads. | Supplies the transport-network side; no price data. |
| Atkin & Donaldson, "Who's Getting Globalized? Intra-National Trade Costs and World Price Pass-Through in South Asia and Sub-Saharan Africa", NBER w21439. https://www.nber.org/papers/w21439 (title seen in search; abstract not opened here) | Intra-national trade costs from spatial price gaps of goods (details not re-verified here). | Method template for (a). |
| Eckard (2004), above. | 1901 store-level LOP. | Cross-sectional dispersion benchmark. |
| CA market-report pages, e.g. https://chroniclingamerica.loc.gov/data/batches/ndhi_cardassian_ver01/data/sn85042224/00383346642/1906021501/0470.pdf | Example pages carrying local and terminal grain and hog quotes. | Raw material; OCR is noisy. |

**Not found:**
- Any paper that builds US local (town-level) grain, livestock or produce price panels from newspaper market reports to estimate trade costs vs distance.
- Anything estimating the effect of trucks or paved roads on price gaps in the 1910s–20s.

## 3. Historical retail trade areas, shopping catchments, cars and small towns

| Work | What it is | How close to our project |
|---|---|---|
| Galpin, *The Social Anatomy of an Agricultural Community*, Wisconsin AES Research Bulletin 34 (1915). Described in https://publications.iowa.gov/26307/1/Change%20and%20Community%20Adjustment%201967.pdf ; https://en.wikipedia.org/wiki/Charles_Josiah_Galpin | Field survey 1911–13, Walworth Co., WI. Maps trade, banking, **newspaper**, church and school zones around 12 trade centers (about 50 sq mi each). | Ground-truth catchment maps for one county pre-auto; can validate ad-based reach. |
| Kolb & Day, *Interdependence in Town and Country Relations in Rural Society* (Wisconsin Research Bulletin 172, 1950), Walworth restudy 1911–13 to 1947–48. https://openlibrary.org/books/OL6127955M | Before/after the automobile in the same county. | Direct "car era" change in trade areas; one county. Kolb & Polson Bulletin 117 (1933) not confirmed. |
| Zimmerman, *Farm Trade Centers in Minnesota, 1905–29* (Minnesota AES). Cited in a 1932 South Dakota AES bulletin, https://core.ac.uk/download/215574113.pdf (not opened; seen in search) | Counts of trade centers and their decline; links new centers to highways. Bulletin number not confirmed. | Contemporary evidence that cars reshaped trade centers. |
| Reilly, *Methods for the Study of Retail Relationships* (Austin: Bureau of Business Research, 1929); *The Law of Retail Gravitation* (1931). https://en.wikipedia.org/wiki/Reilly%27s_law_of_retail_gravitation ; https://transportgeography.org/contents/methods/market-area-analysis/reilly-law-retail/ | Texas trade areas from census data, consumer surveys and store data; gravity "breaking point". | Theory and benchmark for catchment vs city size and distance. |
| Park, "Urbanization as Measured by Newspaper Circulation", *AJS* 35(1), 1929, 60–79. https://www.journals.uchicago.edu/doi/10.1086/214918 ; Park & Newcomb, ch. VIII in McKenzie, *The Metropolitan Community* (1933), described in https://muse.jhu.edu/article/430513/pdf | Uses (ABC-type) daily circulation to delimit metropolitan hinterlands. | Closest conceptual precedent: newspaper reach as a measure of a city's commercial region (circulation, not store ads). |
| US Bureau of Foreign & Domestic Commerce, *Atlas of Wholesale Grocery Territories* (Millard, 1927; Domestic Commerce Series 7). https://mocat.library.unt.edu/catalog/387-ch157 ; 1938 *Atlas of Wholesale Grocery Trading Areas* (Moulton) https://libcat.library.tamu.edu/Record/in00003931735/Description | Official trading-area maps. Method not seen. | Possible 1920s benchmark map of trade areas. |
| NBER, *Recent Economic Changes* (1929) chapter on marketing. https://www.nber.org/system/files/chapters/c4959/c4959.pdf (snippet) | Contemporary statement that buying habits changed and "retail trading areas" widened, especially in rural sections, partly because of the automobile. | Qualitative motivation for (b). |
| Eli, Hausman & Rhode, "The Model T", *JEH* 85(1), 2025, 110–151. https://www.cambridge.org/core/services/aop-cambridge-core/content/view/A783993184F1741EDC6F6A76B9D6D98D/S0022050725000014a.pdf/model_t.pdf ; NBER w31454 https://www.nber.org/papers/w31454 ; data https://www.openicpsr.org/openicpsr/project/208251/view | County and state car adoption; the Model T opened rural markets. | Gives the car-diffusion treatment variable; no retail outcome. |
| Perlman & Schuster, "Delivering the Vote: The Political Effect of Free Mail Delivery in Early Twentieth Century America", *JEH* 76(3), 2016. https://www.cambridge.org/core/journals/journal-of-economic-history/article/abs/delivering-the-vote-the-political-effect-of-free-mail-delivery-in-early-twentieth-century-america/8FEA56D50F5093890D58AF7004B4ADA5 | Rural Free Delivery (RFD) rollout data. | Treatment data for the mail-order outside option; outcome is political. |
| Gutberlet, "Mechanization and the spatial distribution of industries in the German Empire, 1875 to 1907", *EHR* 67(2), 2014. https://ideas.repec.org/f/pgu505.html | German industry location. | Not about cars or retail. We found no Gutberlet paper on autos and small towns. |

**Not found:**
- Any study that measures store catchments from where a store's ads appear across newspapers, in any period.
- The J. Walter Thompson 1927 "Retail Shopping Areas" report.
- A quantitative economics paper on cars or paved roads and small-town retail decline in the 1910s–30s.
- The Feigenbaum & Rotemberg RFD manuscript beyond a citation.
- Holmes (Walmart) was not searched, since it is modern.

## 4. Historical newspaper circulation by paper and geography

| Source | What it is | How close to our project |
|---|---|---|
| Gentzkow, Shapiro & Sinkinson, "Competition and Ideological Diversity: Historical Evidence from US Newspapers", *AER* 104(10), 2014. https://web.stanford.edu/~gentzkow/research/competition.pdf ; data "Circulation of US Daily Newspapers, 1924, Audit Bureau of Circulations", openICPSR 100007: https://www.openicpsr.org/openicpsr/project/100007/version/V4/view | 1924 ABC audit reports (microfilm, transcribed). Each daily's circulation in every town receiving at least 25 copies/day. Full sample 12,188 towns and 28,779 newspaper-town pairs (AER Table 2). Towns matched to 1990 Census places and counties. ICPSR notes ABC holds the copyright. | **Best circulation geography source.** One year (1924) and dailies only, but exactly the rural reach of city dailies. |
| Alliance for Audited Media (ex-ABC) archive. https://dss.princeton.edu/catalog/resource365 (per search snippet: audit reports back to 1914 on microfilm) | Raw ABC reports for other years. | Route to a 1914–1925 panel; access unverified. |
| US Newspaper Panel, 1869–2004 (ICPSR 30261). https://www.icpsr.umich.edu/web/ICPSR/studies/30261 | Every daily in 1869 and each presidential year 1872–2004, from Rowell, Ayer and Editor & Publisher: location, politics, circulation. | Paper-level counts and locations. Not town-level reach. |
| US Newspapers in the American South, 1869–1896 (ICPSR 35513). https://www.icpsr.umich.edu/web/ICPSR/studies/35513/export | Non-dailies, former Confederacy. | Earlier, partial. |
| UNT, "N. W. Ayer & Son's American Newspaper Annual and Directory OCR Text Dataset" (2018). https://digital.library.unt.edu/ark:/67531/metadc1234371/ ; volume scans 1880–1922 e.g. https://digital.library.unt.edu/ark:/67531/metadc9290/ | OCR of 25 Ayer volumes, 1910–1922 (16,669 pages). | Raw text for every paper's town, frequency and stated circulation (weeklies too) in our window; needs parsing. |
| Park (1929); Park & Newcomb (1933). See item 3. | Circulation hinterland maps. | Historical precedent. |

**Not found:**
- County-level ABC circulation for any year other than 1924.
- A digitized Rowell run beyond what ICPSR 30261 used.

## 5. ML/LLM pipelines for ad detection/transcription; Newspaper Navigator in detail

### Newspaper Navigator (NN): ad bounding boxes are released

**Paper.** Lee, Mears, Jakeway, Ferriter, Adams, Yarasavage, Thomas, Zwaard & Weld, "The Newspaper Navigator Dataset: Extracting Headlines and Visual Content from 16 Million Historic Newspaper Pages in Chronicling America", CIKM 2020.
- https://dl.acm.org/doi/10.1145/3340531.3412767
- arXiv: https://arxiv.org/abs/2005.01583

**Model and processing.**
- Faster R-CNN (Detectron2) with 7 classes; advertisement is class 6.
- Advertisement validation AP is 78.7% (repo README).
- 16,368,041 CA pages were processed.
- Ad counts in the paper: 6.42e7 boxes at score ≥ 0.9 and 1.17e8 at ≥ 0.5.
- Repo (archived 2025-07-07): https://github.com/LibraryOfCongress/newspaper-navigator

**Original release.**
- One JSON per page, with fields `boxes` (normalized x1,y1,x2,y2), `scores`, `pred_classes` and `ocr`, plus cropped JPEGs.
- "Prepackaged" per-year, per-class files at `https://news-navigator.labs.loc.gov/prepackaged/{year}_{ads|photos|maps|illustrations|comics|cartoons|headlines}.json`. The URL pattern is confirmed in Living with Machines' `nnanno` code: https://github.com/Living-with-machines/nnanno (nnanno/sample.py).
- nnanno says 1910_ads.json was about 3.3 GB uncompressed.
- **Status today:** every news-navigator.labs.loc.gov URL, including /prepackaged/, /data/ crops and the root, returns 307 to https://labs.loc.gov/work/experiments/newspaper-navigator/. The original files are not downloadable there, and the Wayback Machine is blocked from this machine.

**Usable mirror.** https://huggingface.co/datasets/davanstrien/newspaper_navigator (last modified 2022-10-14) holds `{year}_{ads,photos,maps,illustrations,cartoons}.jsonl.gz` for 1850–1950, plus `urls.py`, which lists the original prepackaged URLs.
- Ads, compressed sizes:

  | Years | Size per year |
  |---|---|
  | 1900–1910 | 0.57 → 0.84 GB |
  | 1911–1922 | 0.70–0.91 GB |
  | 1923 | 0.13 GB |
  | 1924 | 0.10 GB |
  | 1925 | 0.09 GB |

  **Total 1900–1925: 17.3 GB.** The sharp drop after 1922 reflects what CA had digitized by 2020.
- Record fields, checked on the first 2 MB of 1910_ads: `filepath, pub_date, page_seq_num, edition_seq_num, batch, lccn, box [normalized x1,y1,x2,y2], score, ocr (CA ALTO text inside the box), place_of_publication, geographic_coverage, name, publisher, url (dead crop URL), page_url (CA jp2; redirects to tile.loc.gov and resolves)`.
- In that sample, all scores were ≥ 0.900. **The prepackaged files therefore keep only boxes with score ≥ 0.9.**
- The sample held 5,078 ad boxes on 1,035 pages, about 4.9 ads per page.
- Extrapolating from bytes (our estimate, not a published figure), 1910 holds roughly 2M ad boxes, and 1900–1925 roughly 40M+.
- Implications:
  - The boxes plus page_url let us crop directly from the jp2.
  - The `ocr` field gives CA's own OCR text inside each ad, so a first-pass price search needs no images.
  - Pages where NN found no ad at ≥ 0.9 are absent, so a page-level denominator must come from CA batch lists (NN `manifests.zip` in the repo lists the processed pages).
- `biglam/newspaper-navigator` (https://huggingface.co/datasets/biglam/newspaper-navigator, parquet with IIIF crop URLs) **lacks the ads and headlines configs**; its card says they are "missing".
- Model weights: https://news-navigator.labs.loc.gov/model_weights/model_final.pth (listed in the README; that host now redirects, so treat it as unavailable).
- Training data: Beyond Words, plus 13,581 ad annotations in COCO format, in the repo's `beyond_words_data/trainval.json`.
- Labeled ad sample: van Strien, "19th Century United States Newspaper Advert images with 'illustrated' or 'non illustrated' labels" (Zenodo 2021), https://zenodo.org/records/5838410 ; also `biglam/illustrated_ads` on HF.

### Other pipelines and corpora

| Work | What it is | How close to our project |
|---|---|---|
| Dell et al., American Stories (arXiv 2308.12477), https://arxiv.org/abs/2308.12477 | Layout plus OCR of CA. Their layout model has a `cartoon_or_advertisement` class, but the released HF data has no ad boxes (see `notes/american_stories.md`). | Article text only; NN is the ad source. |
| Cargnelutti et al., "Institutional Newspapers Pipeline" (arXiv 2608.18972, Aug 2026). https://arxiv.org/abs/2608.18972 | Boston Public Library scans 1795–1930: 83.1M crops, 1.47M scans, type classification. Abstract does not say whether ads are a released class. | Possible second ad source for New England; needs checking. |
| Wevers, "Mining Historical Advertisements in Digitised Newspapers", in *Digitised Newspapers – A New Eldorado for Historians?* (De Gruyter 2023). https://pure.uva.nl/ws/files/147215749/10.1515_9783110729214-011.pdf | Methods for Delpher ads: metadata, text extraction, cigarette case study. Delpher marks ads as a document type. | Methods precedent; Dutch; no prices. |
| Wevers, Gao & Nielbo, "Tracking the Consumption Junction" (arXiv 1903.11461, 2019). https://arxiv.org/abs/1903.11461 | Dutch article and ad word dynamics. | Tangential. |
| SIAMESET, KB Lab. https://lab.kb.nl/dataset/siameset ; described in "The visual digital turn" (DSH 2018) https://academic.oup.com/dsh/article-pdf/35/1/194/32976784/fqy085.pdf | 426,777 Dutch newspaper ads, 1945–95, CNN-filtered images. | Ad image corpus; no prices. |
| CHRONIC, KB Lab. https://lab.kb.nl/dataset/chronic | 313k classified images from Delpher 1860–1922. | Images, not ads. |
| Trove category dashboard. https://wragge.github.io/trove-newspaper-totals | Counts by category. | No ad price dataset found. |
| Multilingual Event Extraction from Historical Newspaper Adverts (ACL 2023). https://aclanthology.org/2023.acl-long.574/ | NLP on colonial runaway-slave ads. | Ad NLP; no prices. |

**Not found:**
- A public dataset of transcribed (structured item/price) historical US store ads.
- A LoC Chronicling America project that transcribes ads.
- Europeana ad-price work.

## 6. Resale price maintenance / fair trade and branded-good prices

| Work | What it is | How close to our project |
|---|---|---|
| Levy & Young (2004) on the nickel Coke, above. | RPM via bottler contracts. | Branded national good with a fixed price; a useful "zero trade cost pass-through" control. |
| Overstreet, *Resale Price Maintenance: Economic Theories and Empirical Evidence*, FTC Bureau of Economics Staff Report, Nov 1983. https://www.ftc.gov/sites/default/files/documents/reports/resale-price-maintenance-economic-theories-and-empirical-evidence/233105.pdf (archived copy https://webarchive.library.unt.edu/web/20080916135748/http://ftc.gov/be/econrpt/233105.pdf) | Text read: California first state act 1931 (nonsigner clause 1933); 42 states by 1937 (Miller-Tydings); only Missouri, Texas, Vermont and Alaska never legalized RPM; 1975 repeal (Consumer Goods Pricing Act); a Rhode Island repeal study. | **No state-by-state adoption-date table.** Cites Seligman & Love (1932) and an ABA monograph for the legal history. |
| Grether, *Price Control under Fair Trade Legislation* (Oxford UP, 1939). https://libcat.library.tamu.edu/Record/in00000069144/TOC | California experience; **Appendix A summarizes the state fair-trade acts** (per the catalog TOC and a Yale Law Journal citation). | Most likely contemporary source for adoption dates by state; not opened. |
| FTC, *Report of the Federal Trade Commission on Resale Price Maintenance* (Dec 1945). https://catalog.hathitrust.org/Record/001309592 (full view at HathiTrust per catalog) | Major FTC study. | Likely also lists state acts and dates; not opened. |
| Search snippet (law-review literature, source not opened) | California drug contract prices in 1934 were about 33% above early-1933 **newspaper-advertised** prices. | Shows ad prices were used to evaluate fair trade at the time. |

**Not found:**
- A verified machine-readable table of state fair-trade adoption dates. The candidate sources are Grether 1939 Appendix A and FTC 1945; both are post-1925 laws, outside our 1900–1925 pilot.
- An empirical economics paper on 1930s fair-trade price effects using ad prices.

---

## Search log (what was searched)

- **Price extraction:** newspaper-ad price extraction (OCR/ML/LLM); grocery-ad price index; Rockoff; Hoover retail prices; BLS 1901/1914 surveys; Sears/Wards catalog studies; Bäcker-Peral & Wittenbrink; rent indices from ads.
- **Market integration:** Slaughter; Jacks; Uebele; Coleman; local US grain-price integration; LOP across US cities; trucks/roads and market integration.
- **Trade areas:** Galpin; Reilly; Kolb; Zimmerman; JWT retail shopping areas; Census/BFDC trading-area atlases; Model T and retail; RFD; Gutberlet.
- **Circulation:** Gentzkow–Shapiro–Sinkinson panel; ABC circulation; Ayer digitization; Park and McKenzie.
- **Ad pipelines:** Newspaper Navigator (repo, arXiv, nnanno, HF mirrors, live URL checks); American Stories; Delpher/KB; Trove; Institutional Newspapers Pipeline.
- **Fair trade:** Levy & Young; Overstreet (full text read); Grether; FTC 1945.

## Follow-up: newspaper market-price quotations

Targeted follow-up (Dec 2026) on whether anyone has used the "local markets" / "corrected weekly" columns of US newspapers as price data. "Opened" means I read the text; "snippet" means I saw it only in search results or an abstract.

**Bottom line:** The closest precedent is Norton & Wilson (1930), Illinois Bulletin 351. They hand-built monthly local farm-price series from four Illinois country weeklies, two of which run into 1919 and 1924. Classic price-history work used newspapers and prices current for big cities only. Modern economics work on US market integration uses city prices or USDA state averages. Steinwender (2018) uses newspaper market reports, but for New York and Liverpool. I found no modern paper that extracts town-level quotations from Chronicling America or newspapers.com.

### A. Classic price-history compilations (city level only)

| Work | Sources, towns, years | How close to our use |
|---|---|---|
| Hanes, HSUS Millennial Ed. ch. Cc essay "Prices and Price Indexes", https://hsus.cambridge.org/HSUSWeb/essay/pdf/Cc.ESS.01.pdf (opened) | Says Warren & Pearson (1933) data "came from newspapers and government reports" and refer to New York City. The International Scientific Committee on Price History series for Charleston, Philadelphia, Cincinnati and New Orleans (plus Boston, which HSUS omits as "especially unreliable") were "taken from newspapers, merchants' price lists, and account books". San Francisco was dropped for lack of funds; Berry (1943) later built it. | Confirms that these series are newspaper/prices-current wholesale quotations, but only for big ports and commercial cities, mostly before 1861. |
| Cole, *Wholesale Commodity Prices in the United States 1700–1861* (Harvard UP 1938). Record: https://econbiz.de/Record/wholesale-commodity-prices-in-the-united-states-1700-1861-hauptbd-cole-arthur-harrison/10001721870 ; IA scan (lending only): https://archive.org/details/wholesalecommodi0000arth | Summary volume for the committee series: Boston, New York, Philadelphia, Charleston, New Orleans, Cincinnati (snippet; HSUS essay). | City wholesale. No towns. |
| Berry, *Western Prices before 1861: A Study of the Cincinnati Market* (Harvard Econ. Studies 74, 1943). IA (lending): https://archive.org/details/bwb_O6-BMJ-795 ; HSUS Cc170-175 (Cincinnati and Ohio River valley, 1788–1861): https://hsus.cambridge.org/HSUSWeb/toc/treeTablePathIdCc170-175.html | Cincinnati, plus an "Ohio River valley" index and San Francisco. I could not open the source list, so which papers he used is not verified. Background on the *Cincinnati Price Current* (from 1844) and earlier letter-sheet price currents: Scharlott, Ohio History 119, https://muse.jhu.edu/journals/ohio_history/v119/119.scharlott.pdf (snippet). | Interior city, not towns. |
| G.R. Taylor, "Wholesale commodity prices at Charleston, S.C., 1732–1791" and "...1796–1861", *J. Econ. & Bus. Hist.* 1932 (snippet). HSUS Cc138-154: https://hsus.cambridge.org/HSUSWeb/toc/treeTablePathIdCc138-154.html | Charleston only. The 1796–1861 article describes sources and methods (not opened). | City. |
| Bezanson et al., *Prices in Colonial Pennsylvania* (1935) and *Wholesale Prices in Philadelphia 1784–1861* (1936–37) (snippet). HSUS Philadelphia 1720–1861 table listed at https://hsus.cambridge.org/HSUSWeb/toc/treeTablePathIdCc155-169.html | Philadelphia. Sources not opened. | City. |
| Warren & Pearson, *Wholesale Prices for 213 Years, 1720–1932* (Cornell Memoir 142, 1932). HSUS Cc113-124: https://hsus.cambridge.org/HSUSWeb/toc/treeTablePathIdCc113-124.html | New York City; mostly newspapers and government reports (HSUS essay). | City. |
| New Orleans wholesale prices current. Princeton & Slavery source page: https://slavery.princeton.edu/sources/new-orleans-wholesale-prices-current | New Orleans (HSUS Cc176-187). | City. |

### B. Agricultural experiment station and USDA compilations of *local* prices from country newspapers (closest precedent)

| Work | Towns and years | How close to our use |
|---|---|---|
| **Norton & Wilson, *Prices of Illinois Farm Products from 1866 to 1929*, Univ. of Illinois Agr. Exp. Sta. Bulletin 351 (July 1930).** Full text: https://archive.org/details/pricesofillinois00nort (djvu text opened); also https://core.ac.uk/download/4813107.pdf | Monthly local farm prices from four country newspapers: **Henry Republican (Henry), 1865–1909; Bureau County Republican (Princeton), 1859–1909; Jonesboro Gazette (Jonesboro), 1866–1919; El Paso Journal (El Paso, IL), 1888–1924.** The last series was compiled by the paper itself and printed in Oct 1924. Also dealer books: Huegely Milling, Nashville (wheat 1862–1927); Peter Haupt, New Athens (1888–1911); Johnston & Karr, Seymour (hogs 1882–1904); A.L. Ward, Shelbyville (livestock 1902–11). Covers grain, hogs, cattle, butter, eggs and other products. The authors note stale quotes ("let quotations stand from week to week"), and that it is unclear whether the figures are buying or retail prices. They write that "less care seems to have been taken after 1900," and that the telephone and radio cut the news value of these columns. Only one of the three papers still carried quotes in 1930. They thank C.F. Sarle (BAE) for "replies to a questionnaire which he sent to country newspapers and dealers in farm products in Illinois". | **Very close.** This is exactly our source type, at town level, with two series overlapping 1900–1924. They check against USDA and dealer books (yearly averages "show the same trends"). It is a long-run price-history exercise, not a study of spreads or integration. |
| Strand, *Prices of Farm Products in Iowa, 1851–1940*, Iowa Agr. Exp. Sta. Research Bulletin 303 (1942). https://dr.lib.iastate.edu/researchbulletin/vol25/iss303/ (403 to fetcher); https://core.ac.uk/works/45054665 | Iowa "farm" price averages for local studies (snippet). Whether it used newspapers is **not verified**. | Probably the same genre; check. |
| Orr, *Prices Paid to Producers of South Dakota Farm Products: 1890–1930*, SD Agr. Exp. Sta. Bulletin 259 (1931). https://openprairie.sdstate.edu/agexperimentsta_bulletins/259 (landing page opened; PDF 403) | Monthly pre-1910 prices comparable to BAE series. Sources **not verified**. | Same genre; check. |
| Sarle, *Reliability and Adequacy of Farm-Price Data*, USDA Dept. Bulletin 1480 (Mar 1927). https://archive.org/details/reliabilityadequ1480sarl (text opened); also https://ageconsearch.umn.edu/record/330855/files/DeptBulletin1480.pdf | History of USDA farm prices. Monthly prices to farmers from crop reporters began in 1908. From Jan 1910, about 13,500 "country merchants, or dealers at country shipping points" reported on the 15th. Published only as **state averages**. Notes that USDA "is now cooperating with several States in building up an adequate series of farm prices for the period prior to 1908–10" from account books, sale slips, "newspaper files", court records. | Explains why the Illinois, Iowa and SD bulletins exist: a coordinated late-1920s USDA–state effort that used country newspapers. USDA monthly state averages from 1908–10 are the natural validation benchmark for our town quotes. Individual reporter returns (town-level) would be in NARA RG 83 if they survive (not checked). |
| USDA Statistical Bulletins 14–15 (1927), monthly farm prices by state: https://ageconsearch.umn.edu/record/152865/files/sb14.pdf , https://ageconsearch.umn.edu/record/152866/files/sb15.pdf (snippet) | State averages. | Benchmark, not town-level. |

### C. Contemporary local-vs-terminal spread studies (substitute or validation data)

| Work | Coverage | How close to our use |
|---|---|---|
| **FTC, *Report on the Grain Trade*, vol. 1 *Country Grain Marketing* (Sept 15, 1920).** IA (vols 1–3): https://archive.org/details/reportoffederalt13unit (text opened). Catalog: https://mocat.library.unt.edu/catalog/313-ch559 | Defines "buying margin" as the country–terminal spread net of freight. Country price data came from (a) line-company head-office books in Minneapolis, (b) books of individual elevators, and (c) a schedule sent to about 15,000 country elevators. The margin study covers **340 country elevators in ND, SD, MT and MN** (208 line, 132 individual), daily purchase prices by grade, 1912–June 1917. It notes that elevators "do not keep their price records for more than a very few years". It also says country elevators learned terminal prices from daily newspapers, price cards and wires. Later volumes: v.3 terminal (1921), v.4 margins (1923), v.6 prices of grain and futures (1924), v.7 futures (1926) (UNT catalog snippets). | Direct measure of town-terminal spreads, 1912–17, in the spring-wheat Northwest. Appears to be published as aggregates by elevator type and state, not station-by-station (station tables not seen). Good benchmark for the size of the spread (a few cents per bushel plus freight). |
| Green & Ballow, *Country Elevator Margins and Costs in Marketing Kansas Wheat*, Kansas Agr. Exp. Sta. Bulletin 246 (Sept 1928). https://extension.k-state.edu/historicpublications/pubs/SB246.pdf (opened) | "About one-third of the difference between the Kansas City price of wheat, and the price of wheat at local Kansas stations is the price paid for local elevator service". 60–85% of elevators targeted 4–6¢/bu margins. Uses elevator records from the early 1920s. Quotes FTC margins for No. 1 Northern: 4.64¢ (1912–13), 3.24¢, 5.99¢, 5.50¢, 11.55¢ (1916–17). | Kansas town–KC spread decomposition: freight about 2/3, elevator margin about 1/3. A useful prior for our local–terminal gaps. |

### D. Economic history papers on US market integration (none use town newspaper columns)

| Work | Price data | How close to our use |
|---|---|---|
| Slaughter, NBER WP 5303 (1995), https://www.nber.org/papers/w5303 ; *J. Int. Trade & Econ. Dev.* 10(3) 2001, https://ideas.repec.org/a/taf/jitecd/v10y2001i3p339-362.html | Regional commodity price convergence, 1820–60. Abstract does not state sources (likely the city series in A; not verified). | City level. |
| Coleman, "Storage, Slow Transport, and the Law of One Price", *REStat* 91(2) 2009, https://ideas.repec.org/a/tpr/restat/v91y2009i2p332-350.html | Weekly corn spot and futures prices, storage, and transport costs for **Chicago and New York**, 14 years in the late 19th century (abstract). | Two terminals only. |
| Federico & Sharp, "The Cost of Railroad Regulation", Copenhagen DP 11-17, https://www.economics.ku.dk/research/publications/wp/dp_2011/1117.pdf (opened) | ATICS (Cooley et al. 1977) **state** farm-gate prices, 1866–1970, 22 products. Dec 1 prices before 1909, season averages after. Compared with Jacks (2005) city wheat prices. | State-level; shows convergence to WWI and disintegration after 1920. |
| "The effects of railroad development on price convergence among the states of the USA from 1866 to 1906", *Applied Economics* 37(15), https://www.tandfonline.com/doi/full/10.1080/0003684052000344849 (snippet only) | 48-state panel of wheat and corn prices. | State-level. |
| Harley, "Western Settlement and the Price of Wheat, 1872–1913", *JEH* 38(4) 1978, https://ideas.repec.org/a/cup/jechis/v38y1978i04p865-878_08.html | "Prevailing local price" of wheat drives settlement (abstract). Sources not opened. | Likely state or USDA farm prices. |
| Higgs, "Railroad rates and the Populist uprising", *Agricultural History* 44 (1970); summary at https://web.mnstate.edu/stutes/Econ411/Readings/populism.htm | Rail rates relative to farm prices, 1865–1900. | Aggregate. |
| Kent/CEPR DP15076 on wheat prices, transport costs and the Populist vote, https://cepr.org/publications/DP15076 (snippet) | Local prices tied to NY and Chicago through transport costs, 1892. | Prices probably modeled, not observed in towns (not verified). |
| Atack, Bateman, Haines & Margo, "On the use of GIS in economic history", *JEH*, https://www.cambridge.org/core/journals/journal-of-economic-history/article/on-the-use-of-geographic-information-systems-in-economic-history-the-american-transportation-revolution-revisited/1DFAD15B11FDA67AD5D73B867778FB26 | NY/Chicago wheat ratio from Boyle (1922). A search snippet says Midwestern local prices appeared irregularly in Kentucky and Ohio papers (not opened). | Recognizes the source but does not use it systematically. |
| Atack & Margo, NBER WP 15520, https://nber.org/system/files/working_papers/w15520/w15520.pdf ; Craig, Palmquist & Weiss, *JREFE* 16(2) 1998, https://ideas.repec.org/a/kap/jrefec/v16y1998i2p173-89.html ; Donaldson & Hornbeck, NBER WP 19213 / QJE 2016, https://www.nber.org/papers/W19213 | Transport access measured through **land values or improved acreage**, not prices. | Use land values because town prices are unavailable. Our data could test the price channel directly. |
| Steinwender, "Real Effects of Information Frictions", *AER* 108(3) 2018, https://ideas.repec.org/a/aea/aecrev/v108y2018i3p657-96.html ; WTO WP https://www.wto.org/english/res_e/reser_e/ersd201412_e.pdf | Daily cotton prices, exports and freight **hand-collected from newspaper market reports** (New York and Liverpool), around the 1866 cable. She notes these data "have never been systematically digitized". | Best methodological precedent for newspaper market reports as LOP data, but two terminals only. |
| Feigenbaum et al. on RFD, https://jamesfeigenbaum.github.io/research/pdf/rfd.pdf ; Perlman & Schuster, *JEH* 76(3) 2016, https://econpapers.repec.org/RePEc:cup:jechis:v:76:y:2016:i:03:p:769-802_00 | RFD and manufacturing or voting. | **No US paper found on RFD, telephone or telegraph and local farm prices.** |
| Rothenberg (Massachusetts), Haites–Mak–Walton, Fogel, Metzer, Uselding | Not re-verified this round. From memory, Rothenberg used farm account books and probate records. | No evidence any used town newspaper columns. |

### E. Non-US analogues with town-level weekly prices

| Work | Coverage | How close to our use |
|---|---|---|
| Brunt & Cannon, English Corn Returns (London Gazette), CEPR DP 9515 https://repec.cepr.org/repec/cpr/ceprdp/DP9515.pdf ; *EEH* 2014 https://econpapers.repec.org/RePEc:eee:exehis:v:52:y:2014:i:c:p:111-130 ; *EEH* 2015 https://ideas.repec.org/a/eee/exehis/v58y2015icp74-92.html ; data https://www.openicpsr.org/openicpsr/project/177341/version/V1/view | Weekly wheat (and other grain) prices for about 140+ English market towns, 1770–1914. About 6 million data points computerised to 1864. Stresses quality issues: averaging, rounding, stale prices. | Closest structural analogue: weekly town prices used for integration. It is an official return, not newspaper columns. Their stale-price methods are directly relevant. |
| Ejrnæs, Persson & Rich, "Feeding the British", Copenhagen DP 04-28, https://www.economics.ku.dk/research/publications/wp/2004/0428.pdf (opened) | US wheat from Cole (1938) and NBER Macrohistory. Copenhagen broker's list. *The Times* for Mark Lane. | City and port. |
| Andersson & Ljungberg Baltic grain prices 1841–93, https://lusem.lu.se/node/306 | Baltic ports from consular reports, plus London from *The Economist*. | Ports. |

### F. Digital humanities and ML extraction of price tables

| Work | What | How close to our use |
|---|---|---|
| Trading Consequences white paper, https://homepages.inf.ed.ac.uk/grover/papers/DiggingintoDataWhitePaper-final.pdf ; Historical Methods 49(3), https://www.tandfonline.com/doi/full/10.1080/01615440.2015.1116419 | Text-mined about 2,000 commodities from 19th-century sources. Notes OCR still struggles with irregular 19th-century tables. | Commodity mentions, not price tables. |
| "Automating the Extraction of Structured Data from Large Newspaper Corpora Using Layout Analysis, OCR and Generative AI", ACM, https://dl.acm.org/doi/10.1145/3800678 (snippet) | Ship-arrival lists extracted from scans. | Closest pipeline analogue: structured lists from newspapers. Not prices. |
| Ferrara, "A Practitioner's Guide to Using LLMs and Generative AI in Economic History", NBER WP 35374 (June 2026), https://www.nber.org/system/files/working_papers/w35374/w35374.pdf (opened) | Examples: transcribing a 1930 article, lynching extraction, anti-Chinese sentiment. Cites Beach & Hanlon (2023) newspaper data guide. | No price-table example. |
| Dell et al., American Stories, https://arxiv.org/pdf/2308.12477 ; Newspaper Navigator, https://arxiv.org/pdf/2005.01583 | Layout and OCR of Chronicling America. | Infrastructure only. |
| Utah Digital Newspapers "Corrected Weekly" market tables, e.g. https://newspapers.lib.utah.edu/details?id=1399932 | Primary-source example (Provo City Market: wheat, oats, barley, butter, chickens). Noisy OCR. | Shows the columns exist in other state archives. |

**Not found (after targeted searches):**
- Any modern (2018–2026) economics or DH paper that extracts "local markets" / "corrected weekly" columns from Chronicling America, newspapers.com, or state archives to build town-level US price series, or to test town–terminal LOP.
- A Trove, Delpher or Papers Past project that extracts country-town market-price tables.
- Station-level tables in the FTC grain report (only aggregates seen). The FTC country-price schedules and USDA reporter returns may survive at NARA (RG 122 FTC; RG 83 BAE). Not checked.
- Verification of the original newspaper source lists in Cole, Berry, Taylor and Bezanson (books not openable). Also whether the Iowa (Strand 1942) and South Dakota (Orr 1931) bulletins used newspapers.
