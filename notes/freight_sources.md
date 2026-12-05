# Freight-rate sources, 1900–1925: what exists, where, how readable

Compiled Dec 2026. "HT rec N" = https://catalog.hathitrust.org/Record/N (full view for listed years unless noted; record numbers and rights from the HathiTrust hathifile of 2026-12-01, because catalog pages and babel page views returned 403 to our fetcher). "IA id" = https://archive.org/details/id (all listed have `_djvu.txt`). Unmarked = opened; "snippet" = search result or catalog only.

## Machine readability (pilot findings)
- archive.org `_djvu.txt` of ruled rate tables: one cell per line, often column by column; fractions lost; 3/8, 5/6, S/5 confusions. Rebuilding rows from `_djvu.xml` word boxes works on IA's own scans, poorly on Google scans.
- Off-the-shelf Tesseract 5.3 on the Georgia 1908 Google scan, cell by cell, upscaled and binarized: 46% integer-part match (`scripts/freight/tesseract_cellcheck.py`).
- Digital Library of Georgia (DLG) OCR of a different copy of the same report: one tab-separated field per class column; 96.3% integer-part agreement with our hand transcription, all disagreements 3/8-type confusions (`scripts/freight/dlg_crosscheck.py`). Usable as a machine second key, not as a sole source.
- Sideways-printed tables (NC 1907, much of VA 1911): OCR is garbage. Need rotation plus vision transcription.
- Conclusion: transcribe from page images (vision), use any good OCR (DLG, IA own scans) as an automatic second key.

## By state

| State | Body (name changes) | Full view | Digitized | OCR | Rate schedules for grain/livestock? |
|---|---|---|---|---|---|
| **Georgia** | Railroad Commission of Georgia (28th–49th Reports); Public Service Commission from 1922 | HT rec 008614215 (1899–1922), 008922910 (PSC 1922–24), 010418914 | **DLG full run 1901–1925 with OCR**, e.g. https://dlg.usg.edu/record/dlg_ggpd_y-ga-bp800-b-pa1-b1908-h09/fulltext.text (pattern dlg_ggpd_y-ga-bp800-b-pa1-b19xx…). IA: reportrailroadc02unkngoog (1899/1900), reportrailroadc01unkngoog (1903, 31st), reportrailroadc01georgoog (1908, 36th), reportrailroadc00georgoog (1898) | DLG good; IA Google scans poor | **Yes.** Standard Tariff (classes 1–6, A–H per 100 lb / per bbl; J–R per 100 lb, per ton, per car) by distance 5–460 mi; railroad freight-tariff classes A–D with percentage add-ons; classification; livestock rules. Reprinted each year. Identical 1903 and 1908 (our check). Later years not yet opened. |
| **North Carolina** | Corporation Commission (from 1899); biennial from c.1917 | HT rec 008923947 (1899–1908), 008923948 (1909–16), 008929335 (biennial 1899–1926), 010425020, 100163648 | IA: annualreportofno1899nort_0 … annualreportofno1909nort_0 (one per year), annualreportnor00commgoog, annualreportnor01commgoog; NC brief in ICC Southern class rate case (1923) IA corporationcommi00nort, beforeinterstate00nort, HT rec 102558245 | Normal pages good; tariffs sideways, OCR garbage | **Yes.** 1907 report: railroad freight tariffs (ACL, SAL, Southern, others) pp.82–135 (leaves ~95–148), commodity rates p.72, classification p.137 citing "Commissioners' Standard Tariff". |
| **Virginia** | Railroad Commissioner (to 1902); State Corporation Commission (1903–) | HT rec 008614206, 100559007 (1899–1902); 000519548 (SCC 1903–26 less 1924), 010307156, 100156597, 009808933 | IA: annualreportsta03commgoog (1905), **annualreportsta29commgoog (1911 rates volume)**, annualreportsta28commgoog (1921) | Mixed; sideways pages garbage | **Yes, 1911 volume:** Virginia Classification No. 1 and exceptions (pp.41–192); "Mileage Freight Rates on Railways in Virginia" (pp.193–280): each road's tariff revised to Dec 31, 1910, class and commodity rates incl. grain and livestock carloads (per car, by distance). Not found in 1905 or 1921 volumes. |
| South Carolina | Railroad Commission; PSC (1910s) | HT rec 008922915 (1899–1926), 101659281, 010418427, 003876458 | IA: 1879-era only | not tested | Probably a commission tariff like Georgia's; **not verified**. |
| Kentucky | Railroad Commission; PSC | HT rec 008922903, 100658494 | IA: annualreportrai02kentgoog (1905), …01kentgoog (1907), …00kentgoog (1909) | fair | No distance tariff found in 1909 text. |
| Tennessee | Railroad Commission; RR & Public Utilities Comm. | HT rec 008922916, 100187560, 100076214 | none on IA | — | Unknown. |
| West Virginia | PSC (1913) | HT rec 008921266, 100111893 | none | — | None found. |
| **Pennsylvania** | State Railroad Commission 1907–13; PSC 1913/15 | HT rec 008929588, 010308323, 012361571; PSC 008896460; Decisions 008921261 (1915–26); Bulletin 007522965 | IA: reportofpennsylv1908penn … 1912penn, reportofpennsylv00penn_20–_24, annualreportofpu00penn(_0,_1), tariffcircularpu00penn | good | **No statutory freight schedule.** |
| Maryland | PSC (1910) | HT rec 010424958, 010308311 | IA: reportpublicser00marygoog–04marygoog | — | None found. |
| New Jersey | Board of RR Comm. 1907–10; Board of PUC | HT rec 008929380, 010425032, 012370791, 008603361; decisions 100372677, 008603516 | IA: reports11unkngoog, reportsboardpub00commgoog | — | None found. |
| New York | Board of RR Comm.; PSC 1st/2nd Dist. | HT rec 100835727, 005060311, 010425199, 100371713, 003929121 | — | — | None found for grain. |
| Delaware | no commission found | — | — | — | — |
| Ohio | Comm. of RR & Telegraphs; RR Comm. 1906–11; PUCO | HT rec 008614198, 010314293, 008929583, 010314294, 008921260 | IA: reportofpublicse00ohiorich, reportpublicuti00ohiogoog | — | Not verified. |
| **Iowa** | Board of Railroad Commissioners | HT rec 008922904, 100143812 | IA: annualreportboa84commgoog (1904), annualreportboa73commgoog (1916) | good | **Iowa Distance Tariff in force** (1904 report cites it; 1916 prints Supplement No. 8 to Iowa Classification No. 15 and Schedule of Reasonable Maximum Rates, eff. Mar 1, 1916, leaf ~149). Full schedule a separate pamphlet, not found digitized (only a 1909 hearing notice, HT rec 102267888). |
| **Illinois** | RR & Warehouse Comm.; PUC 1914; Commerce Comm. 1921 | HT rec 008614214, 010307798, 010425051; 1906 special report HT rec 000969829, 100658357; hearings 100476049 | IA: annualreportofra1899illi, …1902illi, …21912illi, …21913illi; **specialreportofr00illirich**, specialreportra00commgoog (1906); decisionsopinion08illi | good, reading order | **Yes.** Schedule of reasonable maximum rates revised from Jan 1, 1906 (Class A roads −20%, others +10%). 1906 report also prints comparisons with Iowa, Indiana, Ohio and railroad distance tariffs (e.g. C&NW from Fulton, leaf 63). |
| **Minnesota** | RR & Warehouse Comm. | HT rec 008375591 | IA: inmatterofminnes00chic (1906 brief) | — | **Yes.** Laws 1907 ch.232 maximum carload commodity rates incl. grain and livestock, eff. June 1, 1907 (https://www.revisor.mn.gov/laws/1907/0/General+Laws/Chapter/232/ , image-only PDF); continued 1909 ch.136; upheld in Minnesota Rate Cases 230 U.S. 352 (1913). |
| Nebraska | Board of Transportation; State Railway Comm. 1907 | HT rec 008929577, 010236840, 010424956 | — | — | 1893 max-rate law (Smyth v. Ames 1898); 1907 Aldrich act and commodity-rate act (grain, livestock) (snippet; figures unverified). |
| Kansas | Board of RR Comm.; PUC 1911; PSC 1925 | HT rec 007911128, 010425182, 007911362 | — | — | Not verified. |
| South Dakota | Board of RR Comm. | HT rec 008893478 | IA: annualreportrai14commgoog (1899) | — | Not verified. |
| North Dakota | Board of RR Comm. | HT rec 011678767, 008929581 | — | — | Not verified. |
| Wisconsin | RR Commissioner; RR Comm. 1905– | HT rec 008377563, 005695349, 010418912; opinions 005710947 | IA: annualreportrai00wiscgoog–03wiscgoog | — | Not verified. |
| Indiana | RR Comm. 1905; PSC 1913 | HT rec 008922907, 010425053 | IA: annualreportrai00indigoog (1906) | — | Not verified. |
| Missouri | RR & Warehouse Comm.; PSC 1913 | HT rec 008929587, 010307842 | IA: annualreportofra1909miss | — | Not verified. |

## National
- ICC Annual Reports: HT rec 000503429, 005330389 (text; no rate tables).
- ICC Statistics of Railways: HT rec 003585308, 009034755 (1899–1926; revenue per ton-mile, not rates).
- ICC Reports (decisions) 1901–26: HT rec 007833681, 003916145, 007911857. v.58 (Ex Parte 74, 1920): mdp.39015026261092, hvd.hntj81; v.64 (1921): mdp.39015026261159 (IA interstatecommer64unit); v.68 (Reduced Rates 1922): mdp.39015026261191, hvd.hntj8b. Citations 58 ICC 220, 68 ICC 676, 64 ICC 85 from memory, not opened. Ex Parte 74 sets percentage increases by rate group, not tariffs. Commodity indexes: HT rec 000969823, 000969824, 008377289.
- US Railroad Administration general orders (GO 28): HT rec 002101245; Agricultural series 008606974.
- ICC, *Railways in the US in 1902 … forty-year review of changes in freight tariffs* (1903): HT rec 000969821, 011325074; IA cu31924092554231, railwaysinunite00bowmgoog–03bowmgoog.
- USDA Yearbook statistical appendix: HT rec 007412342, 002137878; IA yoa1905, yoa1906, yoa1908, yoa1912, yoa1913, yoa1915. 1912 Yearbook Tables 168–181: export rates KC/Omaha to ports 1905–12 (170); lake rates (171–172); Chicago–NY corn and wheat by lake-canal, lake-rail, all-rail 1876–1912 (173); live stock and dressed meat from Chicago (175). Clean digits in IA text. Also HT rec 100431956.
- Bureau of Statistics, *Trunk line traffic and differential rates* (1904): HT rec 100518040.
- Bureau of Railway Economics, *Commodity prices in their relation to transportation costs* (1924–29): HT rec 009124055, 002008570.
- Gabriel (1925) HT rec 009122610; Western Railways' Committee, *Freight rates on farm products* (1925) HT rec 006497024; Andrews (USDA 1914) HT rec 011400115.
- Statistical Abstract: HT rec 000533311 (grain freight table not confirmed).
- Railroad tariff books: very few digitized (HT rec 100770203 PRR 1894; IA localjointpropor00unse St. Louis/Cairo 1914; HT rec 011715495, 100508940, 100475876, 103577831, 012456011). For Southern Ry, N&W, C&O the only digitized tariffs found are those reprinted in the VA 1911 and NC 1907 commission reports.

## Searched, not found
Standalone Iowa Classification/Schedule or 1888 distance-tariff pamphlet; standalone GA/NC/SC tariff pamphlets; SC reports on a free-text site; VA digital-library copy of SCC reports; NC reports on DigitalNC; railroad-issued Southern/N&W/C&O/PRR tariffs 1900–25; Senate Doc. 257 by title; any Delaware commission; distance tariffs for PA, MD, NJ, NY, WV; confirmation of SC, TN, KS, Dakota schedules.

## Rates printed in newspapers (probe, Dec 2026)
Full-text search of American Stories (article-level OCR of Chronicling America) through the Hugging Face datasets-server search API, e.g. `https://datasets-server.huggingface.co/search?dataset=biglam/AmericanStories-parquet&config=1910&split=train&query=%22freight%20rate%22`. The search ranks by words and is not a strict phrase match, so hit counts (56,141 articles for "freight rate" in 1910) overstate relevant items. loc.gov search was rate-limited at the time.
- Town-specific rate notices occur but are sporadic. Example: Milford (Del.) Chronicle, 1910-11-25: Pennsylvania RR reduced tariff rates from Milford, effective Dec 10, listing old and new class rates to New York (first and second class).
- Trunk-line grain rates appear in city dailies' market news. Example: New-York Tribune, 1910-06-02: wheat Buffalo to tidewater would return to 11¢/100 lb, Minneapolis to the seaboard 23½¢.
- Commission rate orders reported as news (e.g., Oklahoma Corporation Commission proposed 19–50% cuts, San Francisco Call 1910-04-05).
- Railroad advertisements in the sample were for passenger and steamer schedules, not freight tariffs.
Verdict: useful to date local rate changes and to fill gaps for specific towns, not a systematic rate source. Not yet tested on the candidate states.
