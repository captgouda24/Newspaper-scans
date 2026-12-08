# Newspaper collections beyond Chronicling America (survey, 2026-12-08)

**Question (owner).** Do state archives and other collections hold more small-town papers, 1870–1920, than
Chronicling America (CA)? Kansas, Nebraska and Iowa come first, then the rest of the Midwest, plains and West.

**Method.** Four research agents and a few checks of my own, all on the web on 2026-12-08. Each site got at most a
few requests, slowly, with an honest non-browser user agent. CA coverage comes from
`data/raw/ca_title_year_issues_1850_1922.csv` joined to `data/raw/ca_titles.csv`, years 1870–1920. "(unverified)"
marks a claim I could not confirm from a primary page. Title counts are taken from each site's own title list where
one could be fetched; otherwise they are the site's published totals.

CA's own 1870–1920 coverage (titles / towns / issues):

| State | titles | towns | issues |
|---|---|---|---|
| Kansas | 75 | 39 | 43,265 |
| Nebraska | 67 | 28 | 54,940 |
| Iowa | 41 | 25 | 40,886 |
| Illinois | 71 | 19 | 63,493 |
| Indiana | 34 | 12 | 30,656 |
| Michigan | 31 | 21 | 29,530 |
| Ohio | 94 | 64 | 45,428 |
| Minnesota | 86 | 36 | 68,160 |
| North Dakota / South Dakota | 49 / 80 | 27 / 42 | 41,318 / 47,407 |
| Oklahoma | 30 | 18 | 36,418 |
| Texas | 73 | 29 | 72,841 |
| Colorado | 67 | 39 | 41,381 |
| Utah | 37 | 15 | 34,247 |

**Short answer.** Yes, by a wide margin. Every priority state has collections outside CA that are far larger in
small towns. For example, Kansas has about 12M pages on Newspapers.com against 43k CA issues, and Iowa has about
15M Advantage pages. But the biggest collections are the hardest to use:
- **Open, with an API, ready to add now:** Nebraska (UNL; small gain), Ohio Memory, the Portal to Texas History,
  the Gateway to Oklahoma History, Historic Oregon Newspapers, and an Internet Archive mirror of some
  NewspaperArchive titles (some caution needed, see below).
- **Free to read, but with no bulk route:** Advantage Archives library sites. These hold the Iowa and Nebraska small
  towns.
- **Blocked to scripts, or permission needed:** Kansas (Newspapers.com), Illinois, Indiana, Michigan, Minnesota,
  Colorado, Utah, Wyoming, California, Washington, Montana, North Dakota and New York. The way in is an email asking
  for bulk access or a data copy, not scraping.

---

## Ranked shortlist: Kansas, Nebraska, Iowa

| Rank | Collection | Adds | Access and terms | Technical | Effort |
|---|---|---|---|---|---|
| 1 | **Nebraska Newspapers, UNL** ([site](https://nebnewspapers.unl.edu/newspapers)) | Small. About 6 towns not in CA (Plattsmouth, with 7 titles 1865–1910 and the *Journal* 1901–63; Hemingford; Wahoo, Wilber and Clarkson, Czech-language). About 2.7k new issues in 1870–1920; one agent counted 16 titles and about 25k issues over the whole runs. | Open. [robots.txt](https://nebnewspapers.unl.edu/robots.txt) disallows only `/data/`. No terms or rights page found (unverified). Pre-1929, so public domain. | Open ONI, the same software family as CA: `lccn/{lccn}.json`, `/{date}/ed-1.json`, `seq-N.jp2` (about 5480×7748), `seq-N/ocr.txt` and `ocr.xml`, IIIF level 0. Fetch page by page, not from `/data/` batches. | **Low.** The CA fetcher with a new base URL, skipping LCCNs CA already has. |
| 2 | **Advantage Archives library sites, Iowa and Nebraska** (`*.advantage-preservation.com`, now `*.historyarchives.online`) | **The largest pool of small towns.** Iowa: the [Iowa Old Press list](https://iagenweb.org/iowaoldpress/newspaperIAlist.html) links about 176 sites in about 171 towns, about 160 of them with years in 1870–1920, almost none in CA (Postville, Lansing, Centerville, Casey, Algona, Charles City, Elkader, Mount Pleasant...). SHSI had its whole microfilm collection, about 12M pages, scanned by Advantage ([SHSI](https://history.iowa.gov/research/collections/newspapers)); about 15M Iowa pages in 140 collections by 2017 ([PRWeb](https://www.prweb.com/releases/2017/08/prweb14568109.htm)). Nebraska: History Nebraska's [list](https://history.nebraska.gov/wp-content/uploads/2025/10/Nebraska-Newspapers-Online.pdf) links 42 sites in about 212 towns; about 159 towns with titles in 1870–1920 are not in CA (Seward, Crete, North Bend, Scotia, Peru, Sutton...). [Seward](https://seward.advantage-preservation.com/) alone has about 18.6k pages for the 1900s. Kansas: few or none (unverified). | Free to read, no login. robots.txt disallows nothing. The [terms](https://seward.advantage-preservation.com/terms-and-conditions) are silent on scraping. The [copyright policy](https://seward.advantage-preservation.com/copyright-policy) says Advantage "agreed to not sell, grant sub-licenses to, or provide the digital content to a 3rd party without the prior written approval of Rights Holder", where the rights holder is the library or publisher. | One ASP.NET viewer per library. No API, no IIIF, no OCR download (unverified); pages come as PDF scans, searchable on the site. OCR is reachable only through site search. | **High** (about 200 separate sites, a scraper and probably our own OCR). **Ask first:** Advantage (info@AdvantageArchives.com) and SHSI, for bulk OCR text and images of the 1870–1920 runs. |
| 3 | **Kansas Historical Society on Newspapers.com** ([KSHS](https://www.kansashistory.gov/p/kansas-digital-newspaper-program/16126)) | **The most complete source for any one state:** "nearly 12 million pages … nearly every paper from every city and town in Kansas between 1854-1923". Probably more than 1,000 towns not in CA (unverified count). | An open portal (`kansashistoricalopencontent.newspapers.com`) with no login, plus a residents-only tier. Cloudflare returned 403 to our honest client. [robots.txt](https://kansashistoricalopencontent.newspapers.com/robots.txt): `Content-Signal: search=yes,ai-train=no,use=reference`. Ancestry's terms bar access "by any manual, automated, or programmatic method that exceeds the intended standard human use" (quoted [here](https://legalgenealogist.com/?p=15851)). | Proprietary viewer; no IIIF or OCR export (unverified). | **Blocked without an agreement.** Ask KSHS whether it holds copies of the digital images, or can arrange research access. Microfilm is impractical at this scale. **Do not scrape.** |
| 4 | **NewspaperArchive, free through SHSI** ([SHSI](https://history.iowa.gov/research/collections/newspapers)) | Many SHSI-microfilmed Iowa titles. | Free only through SHSI's link. Commercial terms (unverified, probably restrictive). | Proprietary. | High; low priority. |
| 5 | **Internet Archive `newspaperarchive` collection** (see "Cross-state sources" below) | Kansas, Nebraska and Iowa: mainly Lincoln (*Evening State Journal*, *Star*). | | | Low. |
| – | History Nebraska on Newspapers.com | Paywalled, except on site in Lincoln ([History Nebraska](https://history.nebraska.gov/collections/nebraska-newspapers-online)). | | | Skip. |
| – | Google News Archive, GenealogyBank, Elephind, SmallTownPapers, Kansas Memory | A few titles each, paywalled or search-only; [Google News terms](https://www.google.com/intl/en_us/terms_google_news.html) forbid robots. | | | Skip. |

**What to do for KS/NE/IA:** (a) add UNL Nebraska now, cheaply; (b) write to Advantage Archives and SHSI and to
History Nebraska about bulk access to the Advantage sites; (c) write to KSHS about the Kansas papers on
Newspapers.com. Steps (b) and (c) are the large gains, and both need permission. NDNP will add nothing soon for
Kansas or Iowa: Kansas's last award was 2013 and Iowa's 2018, while Nebraska has awards in 2024 and 2026
([NDNP awards](https://www.loc.gov/ndnp/awards/)).

---

## Ranked shortlist: other states

| Rank | Collection | Adds (beyond CA) | Access and terms | Technical | Effort |
|---|---|---|---|---|---|
| 1 | **Portal to Texas History, UNT** ([titles](https://texashistory.unt.edu/explore/titles/types/newspaper/)) | 989 titles overlapping 1870–1920, about 682k issues, in 368 towns (CA has 29). **720 titles, about 494k issues, are in towns CA lacks** (Denton, Brownwood, Gainesville, Abilene, Ennis, Lampasas, Sulphur Springs...). Full-text search finds 925 hits for "corrected weekly". | Open; "You do not need to apply for a special key" ([API](https://texashistory.unt.edu/api/)). [robots.txt](https://texashistory.unt.edu/robots.txt): `Crawl-delay: 3`, disallows `*/zoom/` and **`User-agent: ClaudeBot` `Disallow: /`**. [Terms](https://texashistory.unt.edu/about/portal/policies/#terms-of-use): "for use in research, teaching, and private study". | OAI-PMH, identifier lists per collection, a IIIF manifest per issue, IIIF Image API level 2, page OCR as an annotation list (`…/m1/N/annotations/ocr/`) or HTML (`…/m1/N/ocr/`). One 1874 page measured only 1500×2573 px (other pages unverified). | **Low** in code; slow at 1 request per 3 s, so read the monthly sample only. **Email UNT's API contact (Mark Phillips) first**, and say plainly that the work is LLM-assisted, given the ClaudeBot rule. |
| 2 | **Gateway to Oklahoma History, OHS** (UNT platform; [titles](https://gateway.okhistory.org/explore/titles/types/newspaper/)) | 1,457 titles overlapping 1870–1920, about 448k issues, in 444 towns (CA has 18). **1,255 titles, about 290k issues, in towns CA lacks** (Sapulpa, Lawton, Altus, El Reno, Enid, Stillwater, Ada, Edmond...). | Same as UNT, including the ClaudeBot block and `Crawl-delay: 3` ([robots](https://gateway.okhistory.org/robots.txt)). [Terms](https://gateway.okhistory.org/about/gateway/terms-of-use/) not read (unverified). | Same as UNT; a sample canvas measured 1500×2055 px. | **Low**: the same code as Texas. Ask OHS/UNT first. |
| 3 | **Ohio Memory, Ohio History Connection** (CONTENTdm) | "Over one million pages" of newspapers ([Ohio Memory](https://ohiomemory.ohiohistory.org/?p=6484)), about 40 newspaper collections. Towns with no CA title: Kenton, Van Wert, Circleville, Wooster, Sidney, Caldwell, Mount Gilead, Wilmington, Chillicothe, Norwalk, Athens, Lebanon (*Western Star* 1807–1922), and others; date overlap not checked title by title. | Open. [robots.txt](https://ohiomemory.org/robots.txt) disallows only search pages, with `Crawl-Delay: 1`. Item rights: "Online access is provided for research purposes only". | CONTENTdm API without a key; a IIIF v2 manifest per item; full-size JP2 through IIIF (one sample measured 7012×9198 px); page OCR in the `full` field of `dmGetItemInfo`. | **Low.** |
| 4 | **Historic Oregon Newspapers, UO** ([titles](https://oregonnews.uoregon.edu/newspapers/)) | 231 titles and about 178k issues not in CA, 183 of them in towns CA lacks (La Grande, Bend, Eugene, The Dalles, Hillsboro...). Far West, so lower priority. | Open; robots.txt disallows only `/data/`. Pre-1930 issues "can be reused in any way", with credit requested ([ODNP](https://odnp.uoregon.edu/category/copyright-and-reuse)). | Open ONI, the same as CA: ocr.txt, ALTO, jp2 (one sample measured 4728×6987 px). | **Very low.** |
| 5 | **Internet Archive `newspaperarchive`** (cross-state, below) | Mid-sized Midwest county-seat dailies. | | | Low. |
| 6 | **Illinois Digital Newspaper Collections** (Veridian) | 3M pages ([IDNC](https://www.library.illinois.edu/illinoisnewspaperproject/category/idnc/)), many small towns not in CA (for example Tolono, Toluca and Tremont, added 2026, [list](https://www.library.illinois.edu/illinoisnewspaperproject/march-2026-new-titles-added-to-the-idnc/)). | Cloudflare challenge (403) to scripts. Downloads need an account, with reCAPTCHA "helping to ensure that human users are prioritized over bots"; "Academic and personal research is allowed under fair use" ([post](https://www.library.illinois.edu/illinoisnewspaperproject/?p=2795)). Many new titles were scanned under a Newspapers.com deal. | Veridian (METS/ALTO; IIIF possible but not reachable). | **Permission needed**: idnc@library.illinois.edu. |
| 7 | **Minnesota Digital Newspaper Hub, MNHS** | 830 titles and 459k issues over all years ([browse](https://newspapers.mnhs.org/jsp/PsBrowse.jsp)), much more than CA's 68k issues for 1870–1920 (for example *Anoka Herald* 1879–1960). | [robots.txt](https://newspapers.mnhs.org/robots.txt): `User-agent: * Disallow: /`. | JSP viewer; ALTO OCR (unverified). | **Permission needed**: newspapers@mnhs.org. |
| 8 | **Hoosier State Chronicles, Indiana State Library** (Veridian) | 1.59M pages, 186k issues, 1804–2018 ([ISL](https://www.in.gov/library/services-for-libraries/hoosier-state-chronicles)); overlap with CA not checked. | Cloudflare challenge (403). | Veridian. | **Permission needed.** |
| 9 | **Digital Michigan Newspapers, CMU** (Veridian) | More than 1M pages ([CMU](https://www.cmich.edu/news/details/clarke-project-breathes-digital-life-into-newspapers)); Mount Clemens, Zeeland and Gratiot County are not in CA. | [robots.txt](https://digmichnews.cmich.edu/robots.txt): "Block all web crawlers", disallows `*/iiif/`. | Veridian. | **Permission needed**: DigMichNews@cmich.edu. |
| 10 | **Colorado Historic Newspapers** (Veridian) | 945+ titles, 7.5M pages ([LRS](https://www.lrs.org/fast-facts-reports/colorado-historic-newspaper-collection-2025-fast-facts/)); CA has 67 Colorado titles. | [robots.txt](https://www.coloradohistoricnewspapers.org/robots.txt): "Block all web crawlers". Content is "NOT available for copying, re-sale, re-use or incorporation into… databases … without express, written permission" (quoted from a search result, unverified). | Veridian. | **Written permission needed.** |
| 11 | **North Dakota, SHSND** ([SHSND](https://history.nd.gov/archives/whatnewspapers.html)) | 1.4M+ pages, 1883 to the 1930s, hosted by Advantage (`ndarchives.historyarchives.online`). CA has 49 North Dakota titles. | JavaScript app; terms unverified. | No API found. | Medium–high. Ask SHSND. |
| 12 | **Utah Digital Newspapers** | 8.7M pages, 392 papers ([guide](https://campusguides.lib.utah.edu/c.php?g=1388869)); market tables exist there (see `notes/literature.md`). | The home page answered with HTTP 418 and a JavaScript bot challenge. | No public API (unverified). | Permission needed. |
| 13 | Wyoming, California (CDNC), Washington | 3–4M, 16.9M and 450k+ pages | Veridian "Block all web crawlers" (WY, CA); Cloudflare (WA). | | Permission needed; far West, so low priority. |
| – | Montana | 4M+ pages, now on `mthspublic.newspapers.com` ([MTHS](https://mths.mt.gov/Research/collections/newspapers/mtnews)) | Newspapers.com platform. | | Skip, or ask MTHS. |
| – | Missouri (SHSMO) | Hosted on Newspapers.com; blocked to scripts ([SHSMO](https://shsmo.org/collections/newspapers/mdnp)). Missouri Digital Heritage has a few titles (not tested). | | | Skip. |
| – | Wisconsin; South Dakota, Idaho, New Mexico | Wisconsin: BadgerLink needs a Wisconsin library card. SD, ID and NM put their digitized papers into CA itself. | | | Nothing to add. |
| – | NYS Historic Newspapers | 14.4M pages, rural New York ([guide](https://libguides.colgate.edu/nyshistnews)). | [robots.txt](https://www.nyshistoricnewspapers.org/robots.txt) disallows all except `archive.org_bot`; permission needed beyond fair use ([NYSL](https://nysl.nysed.gov/scandocs/rights)). | Veridian. | Off-region; permission needed. Fultonhistory.com: no API or terms, off-region. |

## Advantage Archives in detail (added 2026-12-08)

**Who they are.** Advantage Archives (formerly Advantage Preservation, part of the Advantage Companies, Cedar Rapids,
Iowa) is a commercial microfilming and scanning firm. It scans a library's newspaper microfilm (or films the paper
first) and hosts the result free to read as a "Community History Archive" ([Wikipedia](https://en.wikipedia.org/wiki/Advantage_Archives)).
The cost is paid locally, mostly by library foundations, Friends groups and local businesses; users are not charged
([2017 interview with the COO](https://www.theancestorhunt.com/blog/a-revealing-interview-with-advantage-preservations-coo-jeff-kiley):
"engage local community businesses to assist with funding"; at that time about 1,300 libraries in 37 states).
Post-1929 pages are online "with help and permission from the rights holders" (publishers).

**State Historical Society of Iowa deal (2017).** SHSI lent its roughly 12M unfilmed pages to Advantage. "The state …
retains ownership of the physical papers, microfilm and digital images", and "Advantage bears the cost of scanning
and digitizing in exchange for potential profit" ([Infodocket](https://www.infodocket.com/2017/02/19/iowa-saving-12-million-pages-of-iowa-newspaper-history-is-hard-seeing-it-all-online-may-be-harder/),
[SHSI](https://history.iowa.gov/research/collections/newspapers)). By 2017 Advantage held about 15M Iowa pages in
140 collections, about 3.5M of them public domain. How much of the SHSI film is now online is unconfirmed. **The
images belong to SHSI**, so SHSI can share them with researchers, and asking it is the most promising route to Iowa.

**Who the libraries are.**
- **Iowa** (`data/sources/advantage_archives_iowa.csv`, from the Iowa Old Press list): 208 links to 176 sites.
  - 190 town runs touch 1870–1920; only 8 of those towns are in CA.
  - Most sites belong to a town's public library: Postville, Lansing, Centerville, Casey, Waverly, Algona,
    Charles City, Elkader, West Union, Le Mars, Sibley, Clarinda, Red Oak, Villisca, Winterset, Chariton and so on.
  - Some are county-wide sites run by a county library group or historical society: Benton, Calhoun, Carroll,
    Chickasaw, Clayton, Hamilton, Jones, Kossuth, Mills, Monona, Sac, Sioux, Tama, Warren, Winneshiek and others.
  - `seiowa` is a multi-town site for southeast Iowa (10 towns, including Mount Pleasant, Fairfield, Keota and
    Washington).
  - A few are colleges (Coe, Cornell, Central, Upper Iowa, Buena Vista, Morningside, Grinnell through `drakelib`)
    and the Cedar Rapids Gazette (`cedarrapids`, 1883 on).
- **Nebraska** (`data/sources/advantage_archives_nebraska.csv`, from History Nebraska's list): 279 entries in 212
  towns, from about 40 sites.
  - About 100 towns with at least 10 title-years in 1870–1920 are not in CA.
  - Most of the volume sits on three sites: Cass County (`casscountyne`), the Adams Community Archives
    (`hometownadamsgagecountyne`) and the Seward library (`seward`).
  - Many entries on the Cass County and Adams sites are a single year from a distant town, so those two sites look
    like catch-all collections of scattered film.
  - Then come Otoe County, Fillmore County, North Platte Genealogical Society, Central City, Polk County Historical
    Society, Nuckolls County, Dixon County, and about 25 town libraries: Ainsworth, Albion, Atkinson, Creighton,
    Crete Heritage Society, Humphrey, Neligh, North Bend, Oakland, Ponca, Saint Paul, Scotia, Scribner, Sidney,
    Tilden and others.
- **North Dakota:** the State Historical Society's whole newspaper collection (1.4M+ pages) is an Advantage site,
  `ndarchives.historyarchives.online` ([SHSND](https://history.nd.gov/archives/whatnewspapers.html)).
- **Kansas:** few or none found.

**Who to ask for what.** Advantage has agreed not to "provide the digital content to a 3rd party without the prior
written approval of Rights Holder" ([copyright policy](https://seward.advantage-preservation.com/copyright-policy)).
So the ask should go to the rights holders, with Advantage copied, since Advantage would have to deliver the files:
- for Iowa, one request to SHSI, which owns the images of its film;
- for North Dakota, SHSND;
- for Nebraska, the largest hosts: Cass County, the Adams Community Archives and Seward.

Ask for page images and any OCR text of public-domain issues (pre-1929), for research use. Scraping 200 separate
sites is the fallback, not the plan.

## Cross-state sources

- **Internet Archive, collection `newspaperarchive`.** I checked this myself.
  - The collection is **hidden** (uploaded 2022 by IA staff) and holds 188 title sub-collections. One agent counted
    about 600k issue items, 253k of them dated 1870–1920 and 114k with a Midwest or plains place in `coverage`.
  - The titles are mostly county-seat and small-city dailies, not village weeklies: Decatur, Jacksonville and
    Dixon (IL); Lima, Marion, Circleville, Coshocton, Xenia, Newark, Massillon and Mansfield (OH); Rushville,
    Seymour and Fort Wayne (IN); Benton Harbor and Escanaba (MI); Brainerd (MN); Bismarck (ND); Lincoln (NE);
    Sedalia and Maryville (MO); La Crosse, Appleton, Sheboygan, Waukesha and Stevens Point (WI); plus many Texas
    titles (Bryan, Mexia, Taylor, Corsicana, Comanche).
  - Sample item [`jacksonville-daily-journal-1904-05-31`](https://archive.org/metadata/jacksonville-daily-journal-1904-05-31)
    has a PDF (7 MB), a JP2 zip (77 MB for 8 pages), `_djvu.txt`, hOCR and a page index. The OCR comes from the PDF
    text layer (`ocr_degraded: pdf-text-convert`). The item has no rights statement.
  - **Caution:** the collection is hidden and its source is a commercial firm, so the status of this mirror is
    unclear. Ask IA (info@archive.org) before any bulk use, and keep use non-commercial research
    ([IA terms](https://archive.org/about/terms.php)). Technically it is low effort: `djvu.txt` gives OCR for cheap
    pre-location, and IIIF works through iiif.archive.org (not tested here).
- **American Stories (Dell/Harvard) and Newswire:** both are derived from CA, so they add no titles. American
  Stories may have cleaner article OCR for the same pages ([HF](https://huggingface.co/datasets/dell-research-harvard/AmericanStories)).
- **NDNP pipeline:** recent awards went to Nebraska (2024, 2026), Minnesota (2024, 2026), Illinois (2025) and Ohio
  (2025) ([awards](https://www.loc.gov/ndnp/awards/)). They will add perhaps 100–200k pages each to CA over
  2025–28 (unverified estimate). Nothing is planned for Kansas or Iowa.
- **Veridian sites** generally (NY, CO, WY, MI, IN, IL, CA...) block crawlers by robots.txt or Cloudflare. Each
  needs an email asking for access.

## Pipeline notes

- **Reuse:** the Open ONI sites (UNL Nebraska, Oregon) work with the CA fetcher by changing the base URL. UNT/OHS
  need one new adapter, which also serves both Texas and Oklahoma: OAI or identifier list → IIIF manifest → OCR
  annotations. Ohio Memory needs a CONTENTdm adapter. The IA mirror needs an IA adapter (`djvu.txt` plus IIIF).
- **Pre-location:** every "low effort" source above has page OCR text, so the existing OCR pre-location step carries
  over. Advantage, Newspapers.com and the Veridian sites do not expose OCR to us.
- **Politeness:** UNT and OHS ask for 1 request per 3 s, so about 700k issues is too much. Apply the monthly sample
  (one issue per paper per month) and the decade screen before fetching images, which cuts the work to roughly a
  tenth.
- **Robots.** The UNT and OHS robots.txt files block `ClaudeBot`. Our fetcher is a research script, not Anthropic's
  crawler, but because LLM agents drive the work, ask UNT/OHS in writing before running at scale.
- **Rights.** Everything here is pre-1929, so US public domain, but the sites' terms add conditions ("research,
  teaching, and private study"; "research purposes only"). Our outputs are price transcriptions, but before
  uploading **page images** from any non-LoC source to the public HF dataset, check that site's terms (see
  `DATA_STORAGE.md`).

## Emails to send (the owner's decision)

1. KSHS: copies of the digital images of the Kansas Newspapers.com papers, or research access to them, 1870–1920.
2. Advantage Archives (info@AdvantageArchives.com), SHSI and History Nebraska: bulk images and OCR of the Iowa and
   Nebraska library runs, 1870–1920.
3. UNT (Portal/Gateway API contact): notice of a sampled, rate-limited research crawl of Texas and Oklahoma papers.
4. IDNC, MNHS, Indiana State Library, CMU, Colorado State Library: bulk or whitelisted access.
5. Internet Archive: the status of the `newspaperarchive` collection for research use.
