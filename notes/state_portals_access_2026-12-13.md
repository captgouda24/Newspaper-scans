# State newspaper portals beyond Chronicling America: access check (2026-12-13)

Question: for the 17 states whose archives we emailed (ND, SD, TX, CO, AR, PA, MT, WY, MD, NC, MS, GA, FL, NJ, MA, CT, SC),
is there a digitized newspaper collection with 1870-1922 issues **beyond Chronicling America (CA)** that we can read
automatically?

## How this was checked

- Requests from this cloud session with `curl`, one at a time, at least 1.2 s apart (2 s for the Advantage server),
  User-Agent `newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)`. robots.txt and the
  terms/reuse page were read first where the host served them.
- At most one sample page (image and/or OCR) per site, only to prove access. Nothing else downloaded.
- Stopped at any bot challenge (Cloudflare page, Turnstile redirect) or robots.txt disallow; no attempt to get round it.
- "Not in CA" = LCCN not in `data/raw/ca_titles.csv` (4,784 CA titles). Florida has no LCCNs, so its CA match is by
  normalized title (rough). Advantage titles have no LCCNs and were **not** matched against CA (they are mostly
  small-town papers that CA lacks, but this is unverified).
- Issues/pages "in 1870-1922" assume the listed issues or pages are spread evenly over each title's listed years (this
  overstates the window for long runs that grow thicker after 1922). Pages per issue, where only issues are known: 4-6.
- Hosts that reset the TLS connection from this session's network (Penn State, DigitalNC, the Advantage site
  directory) were tried 3 times; the PA archive was then read once with the WebFetch tool (a different fetcher, not our
  User-Agent) only to read its title list.
- Two slips, for the record: one Digital Commonwealth search used a facet parameter (`f[genre_basic_ssim]`) that its
  robots.txt disallows (one request, not repeated); one request for a Maryland State Archives JavaScript file went out
  with a placeholder User-Agent.

## Results

| State | Collection | URL | Access method tested | Result | Cloudflare / bot check? | Terms | Approx. 1870-1922 beyond CA | Verdict |
|---|---|---|---|---|---|---|---|---|
| TX | Portal to Texas History (UNT, TDNP) | texashistory.unt.edu | OAI-PMH, IIIF manifest + image, word OCR annotation list | Already in production on GitHub Actions since 2026-12-09 (`scrape_portals.yml`, site `tx`; see `notes/portal_unt.md` on branch `claude/nebraska-sources`). Not re-tested today | No | Research/teaching use; issues NoC-US; robots Crawl-delay 3 | TDNP 1.16 M issues (all years); monthly sample 1850-1922 = 42,715 issues / 1,271 papers, 36,761 issues in papers not on CA | **easy (running)** |
| GA | Georgia Historic Newspapers (Digital Library of Georgia, Open ONI) | gahistoricnewspapers.galileo.usg.edu | Title list, `/lccn/<id>/<date>/ed-1/seq-1.json`, IIIF image (`iiif-ha.galib.uga.edu`), `/ocr/` page, `/ocr.json`, `/batches.json` | Title list, page JSON, batches feed: 200. Full-size IIIF image (3080x4607 gray JPEG, Abbeville Chronicle 1898-01-06 p1): 200. **OCR text page redirected to `/turnstile-challenge/`** (stopped). Bulk OCR feed `ocr.json` is empty; batch files are under `/data/`, which robots.txt disallows, as it does `*.txt` / `*.xml` | Turnstile (site's own) on OCR pages; API JSON and IIIF images open | "Freely available for personal and educational use"; public domain or by permission | 1,175 titles; 667 overlap 1870-1922; **617 not in CA, ~187,000 issues (~0.75-1.1 M pages)** | **possible**: images open; OCR would be ours, or ask DLG for bulk OCR / allow-listing |
| FL | Florida Digital Newspaper Library (UF Digital Collections) | newspapers.uflib.ufl.edu; API api.patron.uflib.ufl.edu; files ufdcimages.uflib.ufl.edu | Public JSON API (`/fdnl_titles_list`, `/<bibid>/<vid>/downloads`, `/<bibid>/<vid>/citation`, `/pagetext?bibid=&vid=&term=` search), static files | All 200. Sample Alachua Booster 1912-02-29: per-page OCR `.txt` (20 KB), page JPEG 1000x1455; JP2 and PDF also listed per issue | No | Item rights: "presumed to be in the public domain", UF claims no copyright. robots.txt disallows `*.jp2` on the ufdc host only | 546 titles; 163 overlap 1870-1922 (~106,000 issues); **~120 titles / ~70,000 issues not matched to a CA title** (title match, upper bound) | **easy** |
| SC | Historic Newspapers of South Carolina (USC, chronam) | historicnewspapers.sc.edu | Title list, `/ocr/` page, `seq-1.jp2` | All 200. Sample sn92065673 1877-10-11 p1: OCR page and 4.4 MB JP2 | No | No reuse statement (only USC copyright notice). robots: Crawl-delay 3; disallows `.txt/.xml/.pdf`, `/search/`, `/data/` | 167 titles; 110 in window; **27 not in CA, ~10,700 issues (~45,000 pages)** | **easy** (small) |
| SC | Advantage hosts | none found in the summaries read | - | - | - | - | - | - |
| PA | Pennsylvania Newspaper Archive (Penn State, Open ONI) | panewsarchive.psu.edu | robots, home, title list (curl); title list via WebFetch | **TLS connection reset on every curl try from this network** (also its internal host). Via WebFetch: site up, Open ONI, 226 titles | Unknown (connection refused before HTTP) | No terms stated on home page | 94 titles in window; **39 not in CA, ~11,000 issues (~50,000 pages)** | **possible**: retry from another network (e.g. one test on GitHub Actions), else ask |
| PA | State Library of PA newspapers (AM Digital) / POWER Library | digitalcollections.statelibrary.pa.gov; digitalarchives.powerlibrary.org | Collection page; robots | 403 on both (AWS WAF "Page not available"; nginx 403) | WAF block | - | Unknown | **blocked** |
| PA | Advantage, older platform (4 hosts: Oakmont, Spoke, Alexander Hamilton (Chambersburg), James V. Brown (Williamsport)) | *.advantage-preservation.com | Home-page title inventory | All 4 served; 73 titles, 48 in window | No | Advantage terms silent; same platform the owner cleared for Nebraska (2026-12-09) | ~440,000 listed pages in window (mostly Williamsport) | **easy** |
| CO | Colorado Historic Newspapers Collection (Veridian) | coloradohistoricnewspapers.org | robots.txt | robots: `User-agent: * Disallow: /`; only named search engines allowed, and even they may not fetch IIIF or the image server. WebFetch got 403 | Yes (Cloudflare) | - | 945 titles, 7.5 M pages 1859-2025 (State Library 2025 Fast Facts); 1870-1922 share unknown | **blocked** (needs permission) |
| WY | Wyoming Newspapers (State Library + UW) | wyomingnewspapers.org | robots.txt | Same robots template as Colorado: `Disallow: /` for all but named search engines | Yes (Cloudflare) | Pre-1923 only online | ~400 titles, ~3.18 M pages, mostly 1849-1922 (State Library) | **blocked** (needs permission) |
| MT | MHS Public Access Portal (on Newspapers.com) | mthspublic.newspapers.com | robots, home | Home: 403 "Attention Required! / Cloudflare". robots Content-Signal `ai-train=no, use=reference`. montananewspapers.org is retired (no DNS) | Yes | Newspapers.com terms | ~4 M pages, ~600 titles 1860-2024 (MHS) | **blocked** |
| MT | Advantage (Havre-Hill, Billings) | *.advantage-preservation.com | Home inventory | Served; 8 titles, 2 in window | No | as above | ~10,000 pages | easy (tiny) |
| NC | DigitalNC newspapers | newspapers.digitalnc.org; www.digitalnc.org | robots, home | **TLS reset on every curl try**; WebFetch got 503 | Unknown | Terms forbid interfering with the site or circumventing its security | Not counted | **blocked from here**; ask |
| ND | Advantage Archives North Dakota hub (SHSND partnership) | ndarchives.historyarchives.online | Home | Redirects to the new React platform (Community History Archive), whose search/viewer sit behind a Cloudflare Turnstile check (see `notes/nebraska_sources.md`); also Minot and Sargent County moved there | Turnstile | Advantage terms | ~294 titles (list) | **blocked** (ask) |
| ND | Advantage, older platform (11 hosts: Dickey Co., DCL, Carrington, Leach, Bottineau, Tioga, Hillsboro, Rugby, Flasher, Ellendale, NTCL) | *.advantage-preservation.com | Home inventory + one page: browse month -> viewer -> `GetPdfFile` | All served. Sample Carrington Record 1910-10-06 p1: 197 KB PDF with OCR text layer (10,486 words) | No | Advantage terms silent; owner OK'd this platform for Nebraska | 186 titles, 147 in window, **~280,000 listed pages** | **easy** |
| SD | SD State Historical Society | history.sd.gov | Newspapers-online page | Its digitized papers are the NDNP titles on CA only | No challenge on page | - | 0 beyond CA | none |
| SD | Advantage, older platform (5 hosts: Vermillion, Grant Co., Madison, Beresford, Yankton; Parkston gone) | *.advantage-preservation.com | Home inventory | Served | No | as above | 35 titles, 29 in window, **~220,000 listed pages** | **easy** |
| AR | Arkansas Digital Newspaper Project | (CA) | - | Its pages are on CA; no separate portal found | - | - | 0 beyond CA | none |
| AR | Advantage (Fort Smith moved to new platform; QQA Chronicle) | - | Home inventory | Fort Smith -> historyarchives.online (Turnstile); QQA: 2 post-1922 titles | Turnstile on Fort Smith | - | ~0 | blocked / none |
| MS | MDAH | mdah.ms.gov | News page | MDAH's digitization is the NDNP titles on CA | No | - | 0 beyond CA | none |
| MS | Advantage (Carnegie PL Clarksdale; Waynesboro failed) | *.advantage-preservation.com | Home inventory | Clarksdale served | No | as above | 3 titles in window, ~29,000 pages | easy (small) |
| MD | Maryland State Archives digitized newspapers | speccol.msa.maryland.gov/pages/newspaper/digitized.aspx | Title list, title page | 88 titles; 31 with digitized years in 1870-1922 (585 title-years; e.g. Denton Journal 1870-1916, Centreville Observer 1871-1918, Chestertown Transcript, Easton Gazette, American Sentinel). Issue browsing is an ASP.NET postback tree; image-only viewer, no OCR seen | No | "Presented for reference purposes under the doctrine of fair use"; cite MSA | ~585 title-years (~30,000 weekly issues, ~120,000 pages, upper bound; CA overlap not checked) | **possible (hard)**: no OCR, postback navigation; ask MSA for files |
| MD | Advantage (Montgomery Co., St. Mary's, Worcester Co.; Queen Anne's failed) | *.advantage-preservation.com | Home inventory | Served | No | as above | 5 titles in window, ~22,000 pages | easy (small) |
| NJ | Advantage, older platform (12 hosts incl. Jersey City, Burlington, Lambertville, Haddonfield, Boonton, Ramsey) | *.advantage-preservation.com | Home inventory | Served (Maywood failed) | No | as above | 96 titles, 19 in window, **~109,000 listed pages** | **easy** |
| NJ | DigiFind-It (19 NJ town libraries + Watertown CT) | www.digifind-it.com/<town>/ | Year listing -> static issue PDF | Plainfield Courier 1892-01-02: 4-page PDF (3 MB) with OCR text layer, 200. No robots.txt (404) | No | Only "Copyright Digifind-IT 2024"; no reuse terms | ~86 title entries; in-window count not taken (Plainfield alone: 6 titles 1868-1918) | **easy technically; ask** (vendor terms unclear) |
| NJ | NJ town Advantage on new platform (Hackensack, Moorestown, Sussex, Middlesex, Newark) | *.historyarchives.online | not tested (Turnstile platform) | - | Turnstile | - | - | blocked |
| MA | **BPL + Harvard IDI "Institutional Newspapers" dataset** | huggingface.co/datasets/institutional/institutional-newspapers-bpl | HF API (metadata) | 6,079 parquet files listed; **gated, auto-approved once an HF account accepts the terms** (not accepted; nothing downloaded) | No | **Noncommercial only; no redistribution of the data, in whole or part; derivatives may be shared only if "significantly transformed"** (e.g. statistics); attribution required; early-access, terms may change | 1.47 M BPL newspaper pages 1795-1930, segmented into 83 M articles with new OCR; titles across MA (Worcester, Springfield, Salem, New Bedford, Boston neighborhoods) | **easy (bulk)**, but keep raw text off our public HF dataset |
| MA | Digital Commonwealth (BPL newspapers) | digitalcommonwealth.org | `search.json`, IIIF manifest, IIIF Image API, IIIF search-within (OCR) | All 200. Sample Barre Gazette 1894-08-31: 4-page manifest, 2000 px image, OCR search for "price" returned hits with page coordinates | No | Items "No known copyright restrictions". robots: Crawl-delay 5; facet URLs disallowed | BPL: ~3 M newspaper pages digitized there; "Barre Gazette" alone 1,251 hits; per-year count not taken (needs facets, which robots disallows) | **easy** (slow: 5 s/request) |
| MA | Advantage, older platform (63 town hosts, e.g. Newburyport, Sandwich, Hudson, Amesbury, Brookline, Danvers, Westfield, Lynn) | *.advantage-preservation.com | Home inventory | 63 served (Newburyport PL, Reading failed) | No | as above | 520 titles, 203 in window, **~1.9 M listed pages** | **easy** |
| CT | Connecticut Digital Archive ("Newspapers of Connecticut 1821-1947") | collections.ctdigitalarchive.org | robots, home | **403 "blocked"** on every path, robots.txt included | Origin blocks this client | - | ~130 titles listed (third-party count) | **blocked** (ask) |
| CT | Advantage, older platform (14 hosts: Branford, Stonington, Scoville, Glastonbury, Killingly, Thomaston, Weston, North Haven, ...; Ansonia gone) | *.advantage-preservation.com | Home inventory | Served | No | as above | 431 titles, 189 in window, **~161,000 listed pages** | **easy** |

Advantage host lists came from theancestorhunt.com's state summaries (read with WebFetch; not exhaustive); hosts
were then each checked with one home-page request. Colorado, Wyoming, Georgia, North Carolina and Florida summaries
listed no Advantage hosts in the part read. All older-platform hosts sit on one IIS server, so they share one
politeness budget (the Nebraska scraper uses one client and >= 1-3 s between requests).

## Best next targets

1. **Massachusetts**: the BPL/Harvard IDI dataset on Hugging Face is a bulk download of 1.47 M OCR'd pages to 1930 (accept
   the gated terms; keep raw text private, publish only extracted prices), plus Digital Commonwealth's IIIF + OCR search
   and 63 Advantage town hosts (~1.9 M pages in window).
2. **Georgia**: 617 titles not on CA (~187,000 issues). Metadata and full-res IIIF images are open; OCR pages are behind
   Turnstile, so ask DLG for bulk OCR or run our own OCR on the images.
3. **Florida (UFDC)**: an open JSON API with per-page OCR text and images; ~120 titles / ~70,000 issues not matched to CA.
4. **Advantage older-platform hosts outside Nebraska**: ND (11), SD (5), CT (14), NJ (12), PA (4); ~1.2 M listed pages in
   window. Reuse `adv_scrape.py` (same server, one client).
5. **Blocked, so the archive emails matter**: Colorado and Wyoming (robots Disallow + Cloudflare), Montana (Newspapers.com
   / Cloudflare), North Carolina and Penn State (connections reset from here), CT Digital Archive, PA State Library/POWER.
   SC is small but open. AR, MS, SD have nothing beyond CA except a few Advantage hosts.
