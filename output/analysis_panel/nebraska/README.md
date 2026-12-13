# Nebraska newspapers digitized outside Chronicling America: gap analysis

Source: Nebraska Library Commission, *Historical Nebraska Newspapers, Including Newspaper Names* (finding aid,
https://nebraskaccess.nebraska.gov/newspapers.pdf). The host refuses connections from this session (TLS reset), so the
owner uploaded the file. Copy: `pdf/newspapers.pdf`, 863,736 bytes, 33 pages,
sha256 `82dba2dae66e52311496a9bbc5ccd5bcced66449e2a7351ea4018976dbceb32b`, PDF metadata dated 2026-06-08/09 (ABBYY
FineReader), copied 2026-12-09.

## Files

| file | what |
|---|---|
| `nebraska_digitized_newspapers.csv` | parsed PDF, one row per entry (1,010): county, town, title, years, pages, archive label + link URL, platform, CA match, rail bracket, region |
| `gap_town_years.csv` | town-years 1870-1922 with a digitized non-CA paper and **zero** CA issues for that town-year |
| `town_year_titles.csv.gz` | every (entry, year) 1870-1922 with the town's CA issue count |
| `prerail_town_highlights.csv` | per town with a rail bracket: non-CA years before / within / 10 yrs after the bracket that CA lacks |
| `top25_additions.csv` | ranked central/western additions (below) |
| `early_central_west_additions.csv` | central/west towns, non-CA run years 1870-1889 that CA lacks (any rail timing) |
| `code/` | `parse.py` (pdfplumber words + hyperlink boxes → rows), `build.py` (cleaning, CA match, gap), `summarize.py`, `readme.py` |

## How it was parsed and checked

pdfplumber word positions: indent x≈53 = county, x≈71 = town, x≈90 = title; columns Years (x 250-320), Pages digitized
(320-400), Archive link (≥400). The Archive-link cell is a hyperlink, and the URL is taken from the PDF link annotation
on that row. Wrapped titles (e.g. "Orchard News And Antelope County / News") are joined to the nearest data row. I checked
the parse by eye against `pdftotext -layout` on pp. 2-3, 16-17 and 31-33. The PDF has these quirks:
- **Label/URL mismatch in the PDF**: 42 Fillmore County (and 1 Clay) entries are labelled
  "Falls City - Richardson County" but link to `fillmorecountyne.historyarchives.online`. The URL is used.
- The last page swaps town and county (Omaha/Douglas, Bancroft/Cuming, Valparaiso/Saunders). Fixed.
- The same microfilm reel is often listed under several hosts (e.g. "Hall County", "Cass County", "Adams - Gage County",
  "Garfield County" host strays from other towns). 456 entries are "thin": under 100 pages or under 50 pages/yr,
  usually 1-4 stray issues on a reel. The "run" columns below exclude them. A page count of `n/a` (UNL, Wayne, Ord,
  Google) counts as a run.
- The years are a first-last range. The finding aid does not record gaps inside a range.

Overall: 1010 entries, 84 counties, 268 towns, 73 host sites; 812 entries
overlap 1870-1922. **Every platform in this list is free to view (no login, no subscription).** NebraskAccess lists only
free resources, so subscription services (NewspaperArchive, Newspapers.com, GenealogyBank) **do not appear and cannot be
assessed from this source**.

| platform                                                      |   entries |   hosts |   towns |   entries_overlap_1870_1922 |   pages_known |
|:--------------------------------------------------------------|----------:|--------:|--------:|----------------------------:|--------------:|
| Community History Archive (historyarchives.online, Advantage) |       525 |      38 |     184 |                         421 |       4057229 |
| Advantage Archives (advantage-preservation.com)               |       376 |      29 |     146 |                         295 |       2098949 |
| UNL Nebraska Newspapers                                       |        93 |       1 |      34 |                          82 |             0 |
| Local website (PDFs)                                          |        10 |       2 |       2 |                           9 |             0 |
| Google News Archive                                           |         4 |       1 |       1 |                           4 |             0 |
| Creighton Digital Repository                                  |         1 |       1 |       1 |                           1 |             0 |
| SmallTownPapers (stparchive.com)                              |         1 |       1 |       1 |                           0 |             0 |

(*Community History Archive* is Advantage Archives' newer platform; both are run by Advantage Preservation for local
libraries and historical societies.)

## Matching to Chronicling America

CA titles: `data/raw/ca_titles.csv` (82 Nebraska titles; the live loc.gov facet also shows 82). Issue dates:
`data/ads/issue_index/all_ca_1850_1922.tsv.gz` (origin/main), 60,428 Nebraska issues on 75 lccns. A CA title that lists
several cities counts toward each of them. Towns were matched on normalised names, with aliases such as Plum Creek→Lexington,
Saint→St, O'Neill City→O'Neill. Titles were matched by token overlap within the town (threshold 0.5). 97 PDF
entries are CA titles. Most are the "Nebraska Newspapers" (UNL) entries, because UNL is Nebraska's NDNP partner. Only
32 PDF towns have any CA paper.

UNL-hosted titles **not** in CA: Plattsmouth (Nebraska Herald 1865-82, Weekly/Daily Herald 1882-93, Weekly Journal 1890-1901,
Semi-weekly News-Herald 1894-1909, Journal 1901-63), Hemingford Herald 1895-98, Clarkson *Ozvěna západu* 1914-17, Wilber
*Wilberské listy* 1905-14, Wahoo *Přítel lidu* 1895-1904, and Lincoln student papers (Hesperian, Nebraskan, Daily Nebraskan).

Prices: Nebraska rows in `output/analysis_panel/rows.parquet` come from 22 paper places, about 25 towns once multi-city CA places are split (`price_issues_town` in the CSV, the issues with prices per town).

## Gap: town-years 1870-1922 with a digitized paper but no CA issue

- **3,770 town-years in 234 towns** (any entry). Of these, **3,247 town-years in 131 towns** come from substantive runs.
- **New towns (no CA paper at all): 115 with runs** (211 counting thin entries), 2,995 run town-years.
- The rest (252 run town-years) are years that CA lacks in towns that do have a CA paper (Valentine, Grand Island, North Platte, Norfolk, St. Paul, Lincoln, ...).

By decade (town-years; the last two columns count distinct towns):

| decade                               |   town has a CA paper (years CA lacks) / run |   town has a CA paper (years CA lacks) / thin only |   town with no CA paper / run |   town with no CA paper / thin only |   new towns (no CA paper, run) |   towns (run) |
|:-------------------------------------|---------------------------------------------:|---------------------------------------------------:|------------------------------:|------------------------------------:|-------------------------------:|--------------:|
| 1870                                 |                                           39 |                                                  4 |                           106 |                                  19 |                             21 |            27 |
| 1880                                 |                                           52 |                                                  3 |                           271 |                                 104 |                             43 |            52 |
| 1890                                 |                                           43 |                                                 15 |                           661 |                                 139 |                             88 |            97 |
| 1900                                 |                                           45 |                                                  8 |                           789 |                                 100 |                             94 |           101 |
| 1910                                 |                                           52 |                                                  1 |                           897 |                                 101 |                             96 |           103 |
| 1920                                 |                                           21 |                                                  0 |                           271 |                                  29 |                             92 |            99 |
| total (town-years; towns = distinct) |                                          252 |                                                 31 |                          2995 |                                 492 |                            115 |           131 |

By platform (a town-year can come from more than one platform):

| platform                                                      |   town_years_any |   town_years_run |   towns_run |   new_towns_run (no CA paper) |
|:--------------------------------------------------------------|-----------------:|-----------------:|------------:|------------------------------:|
| Community History Archive (historyarchives.online, Advantage) |             2385 |             1989 |          75 |                            70 |
| Advantage Archives (advantage-preservation.com)               |             1464 |             1162 |          44 |                            41 |
| UNL Nebraska Newspapers                                       |              115 |              115 |          14 |                             5 |
| Local website (PDFs)                                          |               66 |               66 |           2 |                             2 |
| Google News Archive                                           |                1 |                1 |           1 |                             0 |

By region (run town-years; longitude from `town_rail_arrival.csv.gz`; central = 97.5-100°W, west = west of 100°W):

| region              |   town_years |   towns |
|:--------------------|-------------:|--------:|
| central (97.5-100W) |         1200 |      46 |
| east (>97.5W)       |         1555 |      57 |
| west (<100W)        |          492 |      28 |

## Pre-railroad value (rail brackets from `data/national/town_rail_arrival.csv.gz`)

Bracket = (lower, upper) of the first-railroad year. Pre = year < lower, in = lower..upper, post10 = upper+1..upper+10. The
counts are non-CA run years in which CA has **no** issue for the town (every year, including before 1870). `thin_pre_years` =
extra pre-rail years covered only by thin entries.

- Towns where a non-CA run covers pre-rail or in-bracket years CA lacks: 36. Of these, **12 gain a
  pre-rail period that CA does not have at all** (no CA issue before the bracket); 4 of those are central/western.
- Four Nebraska towns in `output/analysis_panel/prerail/towns_prerail.csv` (towns with CA papers) gain pre-rail or in-bracket
  years: Nebraska City, Omaha, Valentine and Lincoln. None has CA pre-rail issues (`r1_pre` = 0). The non-CA papers give **Nebraska City** (11 pre-rail years from 1857, Otoe County archive) its
  first pre-rail period, and give **Valentine** 7 in-bracket years (1883-89) before its CA run starts in 1892.
- Most central/western papers began with or just after the railroad (Atack brackets are wide, often 1881-1889). True pre-rail
  runs are rare. **Niobrara** (Pioneer 1874-1904; rail 1903-11) is the standout: 29 pre-rail years.

### Top 25 central/western additions (lon < 97.5°W, rail bracket ends 1870-1915)

Ranked by 3×pre + 2×in + 0.5×post10 + thin_pre.

| county       | town       |     lon | rail_bracket   |   first_noncA_year |   noncA_pre_rail_years |   thin_pre_years |   noncA_in_bracket_years |   noncA_post10_years | town_has_ca   | newly_gives_prerail   | hosts                                                                        | titles                                                                                                                   |
|:-------------|:-----------|--------:|:---------------|-------------------:|-----------------------:|-----------------:|-------------------------:|---------------------:|:--------------|:----------------------|:-----------------------------------------------------------------------------|:-------------------------------------------------------------------------------------------------------------------------|
| Knox         | Niobrara   |  -98.03 | 1903-1911      |               1874 |                     29 |                0 |                        2 |                    0 | False         | True                  | niobrara.historyarchives.online                                              | Niobrara Democrat And Tribune 1885-1897; Niobrara Pioneer 1874-1904                                                      |
| Antelope     | Neligh     |  -98.03 | 1881-1889      |               1879 |                      2 |                0 |                        9 |                   10 | False         | True                  | neligh.advantage-preservation.com                                            | Antelope Tribune 1887-1898; Neligh Leader 1896-1928; Neligh Republican 1879-1887                                         |
| Fillmore     | Geneva     |  -97.6  | 1881-1889      |               1881 |                      0 |                5 |                        9 |                   10 | False         | False                 | fillmorecountyne.historyarchives.online; hallcountyne.historyarchives.online | Democrat 1890-1901; Fillmore County Republican 1889-1894; Friday Journal 1894-1896; Geneva Gazette 1895-1911; Geneva Rev |
| Morrill      | Bayard     | -103.32 | 1898-1903      |               1895 |                      3 |                0 |                        6 |                   10 | False         | True                  | bayardne.historyarchives.online                                              | Bayard Transcript 1895-2020                                                                                              |
| Polk         | Osceola    |  -97.55 | 1877-1881      |               1876 |                      1 |                3 |                        5 |                   10 | False         | True                  | polkcountyne.advantage-preservation.com                                      | Osceola Record 1876-1993; Osceola Record 1884-1892; Polk County Farmers Advocate 1882                                    |
| Holt         | Atkinson   |  -98.98 | 1881-1889      |               1882 |                      0 |                0 |                        8 |                   10 | False         | False                 | atkinsonne.historyarchives.online                                            | Atkinson Enterprise 1891-1892; Atkinson Graphic 1882-2016; Atkinson Plain Dealer 1895-1901; Holt County Republican 1899- |
| Brown        | Ainsworth  |  -99.86 | 1881-1889      |               1884 |                      0 |                0 |                        6 |                   10 | False         | False                 | ainsworthbrowncounty.historyarchives.online                                  | Ainsworth Home Rule 1897-1900; Ainsworth Journal 1884-1887; Ainsworth Star 1886-1891; Ainsworth Star Journal 1893-1928;  |
| Cherry       | Valentine  | -100.55 | 1881-1889      |               1883 |                      0 |                0 |                        7 |                    4 | True          | False                 | nebnewspapers.unl.edu; valentine.historyarchives.online                      | Cherry County Independent 1892-1896; Democratic Blade 1885-1888; Valentine Reporter 1883-1884; Valentine Republican 1888 |
| Pierce       | Pierce     |  -97.53 | 1877-1881      |               1877 |                      0 |                0 |                        5 |                   10 | False         | False                 | liedpiercelibraryne.advantage-preservation.com                               | Pierce County Call 1877-1948; Pierce Times - Call 1887                                                                   |
| Fillmore     | Fairmont   |  -97.59 | 1872-1877      |               1872 |                      0 |                0 |                        4 |                   10 | False         | False                 | fillmorecountyne.historyarchives.online                                      | Fairmont Bulletin 1876-1885; Fillmore County Bulletin 1872-1873; Fillmore Weekly Chronicle 1885-1915                     |
| Greeley      | Scotia     |  -98.7  | 1881-1889      |               1885 |                      0 |                0 |                        5 |                    6 | False         | False                 | scotiapublic.advantage-preservation.com                                      | Scotia Herald 1885-1890; Scotia Register 1895-2000                                                                       |
| Furnas       | Arapahoe   |  -99.9  | 1877-1881      |               1879 |                      0 |                0 |                        3 |                   10 | False         | False                 | arapahoene.historyarchives.online                                            | Arapahoe Pioneer 1879-1911; Arapahoe Weekly Pioneer 1879-1885; Public Mirror 1882-1974                                   |
| Polk         | Polk       |  -97.78 | 1903-1911      |               1909 |                      0 |                0 |                        3 |                   10 | False         | False                 | polkcountyne.advantage-preservation.com                                      | Polk Progress 1909-1989                                                                                                  |
| Scotts Bluff | Mitchell   | -103.81 | 1898-1903      |               1901 |                      0 |                0 |                        3 |                   10 | False         | False                 | mitchellpublic.historyarchives.online                                        | Mitchell Index 1901-1926                                                                                                 |
| Valley       | North Loup |  -98.77 | 1881-1889      |               1887 |                      0 |                0 |                        3 |                   10 | False         | False                 | northloup.advantage-preservation.com                                         | Loyalist 1887-1925; North Loup Loyalist 1893-1932; North Loup Loyalist 1894-1943                                         |
| Howard       | St. Paul   |  -98.46 | 1877-1881      |               1878 |                      0 |                0 |                        4 |                    3 | True          | False                 | saintpaulne.advantage-preservation.com                                       | Phonograph 1878-1971                                                                                                     |
| Grant        | Hyannis    | -101.76 | 1881-1889      |               1890 |                      0 |                0 |                        0 |                   10 | False         | False                 | grantcounty.historyarchives.online                                           | Grant County Tribune 1890-1969; Grant County Tribune And Live Stock Journal 1891-1897                                    |
| Kearney      | Minden     |  -98.95 | 1881-1889      |               1890 |                      0 |                0 |                        0 |                   10 | False         | False                 | jensenmemorialne.historyarchives.online                                      | Minden Courier 1893-2024; Workman 1890-1893                                                                              |
| Perkins      | Grant      | -101.73 | 1881-1889      |               1892 |                      0 |                0 |                        0 |                    8 | False         | False                 | perkinscounty.historyarchives.online                                         | Perkins County Herald Sentinel 1895-1897; Perkins County News 1897-1909; Perkins County Sentinel 1892-1902               |
| Polk         | Stromsburg |  -97.6  | 1877-1881      |               1885 |                      0 |                0 |                        0 |                    7 | False         | False                 | polkcountyne.advantage-preservation.com                                      | Headlight 1885-1993                                                                                                      |
| Fillmore     | Shickley   |  -97.72 | 1881-1889      |               1895 |                      0 |                0 |                        0 |                    5 | False         | False                 | fillmorecountyne.historyarchives.online                                      | Shickley Herald 1895-1922                                                                                                |
| Furnas       | Cambridge  | -100.17 | 1877-1881      |               1887 |                      0 |                0 |                        0 |                    5 | False         | False                 | butlermemorial.historyarchives.online                                        | Cambridge Kaleidoscope 1887-1897; Cambridge Kaleidoscope 1887-1899                                                       |
| Garfield     | Burwell    |  -99.13 | 1881-1889      |               1895 |                      0 |                0 |                        0 |                    5 | False         | False                 | garfieldcountylibrary.historyarchives.online                                 | Burwell Mascot 1897-1903; Burwell Progress 1895-1896; Burwell Tribune 1899-2011; Eye 1895-1898                           |
| Perkins      | Elsie      | -101.39 | 1881-1889      |               1895 |                      0 |                0 |                        0 |                    5 | False         | False                 | perkinscounty.historyarchives.online                                         | Elsie Leader 1895-1902                                                                                                   |
| Perkins      | Venango    | -102.04 | 1881-1889      |               1889 |                      0 |                0 |                        1 |                    1 | False         | False                 | perkinscounty.historyarchives.online                                         | Venango Argus 1889-1890                                                                                                  |

### Eastern towns that gain a pre-rail period (not in the top 25)

| county   | town          | rail_bracket   |   first_noncA_year |   noncA_pre_rail_years |   noncA_in_bracket_years | hosts                                                                              |
|:---------|:--------------|:---------------|-------------------:|-----------------------:|-------------------------:|:-----------------------------------------------------------------------------------|
| Otoe     | Nebraska City | 1868-1872      |               1857 |                     11 |                        5 | otoecountyne.historyarchives.online                                                |
| Seward   | Milford       | 1877-1881      |               1870 |                      4 |                        0 | seward.historyarchives.online                                                      |
| Cass     | Plattsmouth   | 1868-1872      |               1865 |                      3 |                        5 | nebnewspapers.unl.edu                                                              |
| Madison  | Madison       | 1877-1881      |               1874 |                      3 |                        5 | centralcityne.historyarchives.online                                               |
| Douglas  | Omaha         | 1865-1865      |               1859 |                      2 |                        0 | news.google.com; northplatte.advantage-preservation.com                            |
| Cuming   | West Point    | 1872-1877      |               1870 |                      2 |                        6 | johnastahlne.historyarchives.online                                                |
| Saline   | Crete         | 1872-1877      |               1871 |                      1 |                        6 | creteheritagesocietyne.advantage-preservation.com; doaneowl.historyarchives.online |
| Wayne    | Wayne         | 1881-1889      |               1876 |                      1 |                        4 | www.cityofwayne.org                                                                |

### Largest early (1870-1889) central/western additions, any rail timing

Towns on the Union Pacific (rail 1866-67) are included. They add post-rail 1870s-80s observations, not pre-rail ones.

| county   | town         |   years_1870_1889 |   first |   rail_lower |   rail_upper | town_has_ca   | hosts                                                                                                                 |
|:---------|:-------------|------------------:|--------:|-------------:|-------------:|:--------------|:----------------------------------------------------------------------------------------------------------------------|
| Hall     | Grand Island |                20 |    1870 |         1863 |         1866 | True          | bannercounty.historyarchives.online; hallcountyne.historyarchives.online                                              |
| Dawson   | Lexington    |                16 |    1874 |         1866 |         1866 | False         | casscountyne.advantage-preservation.com; lexingtonne.historyarchives.online                                           |
| Fillmore | Fairmont     |                16 |    1872 |         1872 |         1877 | False         | casscountyne.advantage-preservation.com; fillmorecountyne.historyarchives.online                                      |
| Knox     | Niobrara     |                16 |    1874 |         1903 |         1911 | False         | creightonne.historyarchives.online; niobrara.historyarchives.online                                                   |
| Cheyenne | Sidney       |                15 |    1875 |         1863 |         1867 | False         | sidneypl.advantage-preservation.com                                                                                   |
| Merrick  | Central City |                15 |    1875 |         1863 |         1866 | False         | centralcityne.historyarchives.online                                                                                  |
| Polk     | Osceola      |                14 |    1876 |         1877 |         1881 | False         | casscountyne.advantage-preservation.com; otoecountyne.historyarchives.online; polkcountyne.advantage-preservation.com |
| Pierce   | Pierce       |                13 |    1877 |         1877 |         1881 | False         | liedpiercelibraryne.advantage-preservation.com                                                                        |
| Lincoln  | North Platte |                12 |    1873 |         1867 |         1867 | True          | hallcountyne.historyarchives.online; northplatte.advantage-preservation.com                                           |
| Antelope | Neligh       |                11 |    1879 |         1881 |         1889 | False         | casscountyne.advantage-preservation.com; neligh.advantage-preservation.com                                            |
| Furnas   | Arapahoe     |                11 |    1879 |         1877 |         1881 | False         | arapahoene.historyarchives.online                                                                                     |
| Fillmore | Geneva       |                 9 |    1881 |         1881 |         1889 | False         | casscountyne.advantage-preservation.com; fillmorecountyne.historyarchives.online                                      |
| Holt     | Atkinson     |                 8 |    1882 |         1881 |         1889 | False         | atkinsonne.historyarchives.online                                                                                     |
| Howard   | St. Paul     |                 7 |    1878 |         1877 |         1881 | True          | saintpaulne.advantage-preservation.com                                                                                |
| Cherry   | Valentine    |                 7 |    1883 |         1881 |         1889 | True          | casscountyne.advantage-preservation.com; valentine.historyarchives.online                                             |
| Brown    | Ainsworth    |                 6 |    1884 |         1881 |         1889 | False         | ainsworthbrowncounty.historyarchives.online                                                                           |
| Hall     | Wood River   |                 6 |    1884 |         1866 |         1866 | True          | hallcountyne.historyarchives.online                                                                                   |
| Polk     | Stromsburg   |                 5 |    1885 |         1877 |         1881 | False         | polkcountyne.advantage-preservation.com                                                                               |
| Greeley  | Scotia       |                 5 |    1885 |         1881 |         1889 | False         | scotiapublic.advantage-preservation.com                                                                               |
| Kimball  | Kimball      |                 4 |    1886 |         1867 |         1867 | False         | kimballpublicne.advantage-preservation.com                                                                            |

## Access and licence by platform (tested 2026-12-09; no bulk downloads)

| platform | access | how pages are served | test result from this session | reuse |
|---|---|---|---|---|
| UNL Nebraska Newspapers (nebnewspapers.unl.edu) | free | page images + OCR per issue (UNL site; its CA titles are also on loc.gov) | **HTTP 403 from the UNL server for every path, robots.txt included** (server-side, not the session proxy); not worked around | the CA titles can be taken from loc.gov instead. UNL-only titles (Plattsmouth etc.): terms not seen |
| Advantage Archives (*.advantage-preservation.com, 29 hosts) | free, no login ("no-cost" public archives owned by local libraries) | web viewer, page PDFs with OCR hit-highlighting | **IIS "403 Forbidden" for every host and path tried** (neligh, casscountyne, northplatte robots.txt, www.advantage-preservation.com); not worked around | each library owns its archive; terms not readable here |
| Community History Archive (*.historyarchives.online, 38 hosts) | free, no login | React app; viewer streams page PDFs from `/Api/ViewerV2/GetPdfFile` | landing page 200, but the site's own cookie notice says **search and the viewer require a Cloudflare Turnstile bot check** (`cf_clearance`). No automated page fetch; I did not try (one metadata API call was refused by this session's permission rules and was not retried) | Terms & Conditions / Copyright Policy pages are client-rendered (`/terms-and-conditions`, `/copyright-policy`); not read |
| Google News Archive (Omaha Daily Republican, Omaha Excelsior) | free | image tiles in the Google viewer, no OCR text export | browse page 200 with an issue list (the Republican actually runs 1866-1886: 206 issues in 1873) | Google ToS forbid automated scraping/bulk download |
| Ord Township Library (ordlibrary.org, Ord Quiz) | free | **direct monthly PDFs** (697 links, `ordquiz/<yr>/<yr> <mm>.pdf`) | HTTPS 200; one file checked by HEAD + first 2 KB only (4.5 MB, PDF 1.6, has a font/text layer, so OCR) | no terms on the page. Bulk-fetchable in principle; ask the library |
| City of Wayne (Wayne Herald etc.) | free | archive app at `newspapers.cityofwayne.org:8443` | **unreachable: port 8443 is not supported by this session's proxy** | not checked |
| Creighton DSpace (Creightonian 1912+), SmallTownPapers (Superior Express 1970+) | free | DSpace / viewer | Creighton 200; stparchive Cloudflare 403 | outside scope (student paper / post-1922) |

Licence: papers published 1870-1922 are US public domain (published before 1931). In the US a faithful scan of a
public-domain page generally gains no new copyright. The hosts' terms of use, however, are a contract and may restrict bulk
download or redistribution, and the Advantage archives belong to the individual local libraries. **Do not redistribute or
bulk-harvest these scans without checking each host's terms or asking the owning library.** Nothing here was downloaded beyond
one landing page per host, the Ord PDF header, and the Google issue list.

## Blockers

1. nebraskaccess.nebraska.gov resets TLS from this session (the owner uploaded the PDF).
2. nebnewspapers.unl.edu and all *.advantage-preservation.com hosts return 403 from their own servers.
3. historyarchives.online needs a Cloudflare Turnstile browser check before search or the viewer.
4. The Wayne archive is on port 8443, which the proxy does not support.

Realistic routes: (a) the CA titles via loc.gov (already have); (b) Ord PDFs (direct); (c) ask Advantage / the owning libraries
(Niobrara, Neligh, Bayard, Osceola, Geneva, Atkinson, Ainsworth ...) for bulk/OCR access; (d) try from a residential/browser
connection for UNL.
