import pickle, json, pandas as pd
W = '/tmp/claude-0/s/621309755768/scratchpad/nebraska'
o = pickle.load(open(f'{W}/code/out.pkl', 'rb')); s = json.load(open(f'{W}/summary.json'))
ov, gh, ph = s['overview'], s['gap_head'], s['prerail_head']
top = pd.read_csv(f'{W}/top25_additions.csv')
top['titles'] = top.titles.fillna('').str.slice(0, 120)
topmd = top[['county', 'town', 'lon', 'rail_bracket', 'first_noncA_year', 'noncA_pre_rail_years', 'thin_pre_years', 'noncA_in_bracket_years',
             'noncA_post10_years', 'town_has_ca', 'newly_gives_prerail', 'hosts', 'titles']].to_markdown(index=False)
R = f"""# Nebraska newspapers digitized outside Chronicling America: gap analysis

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
- **Label/URL mismatch in the PDF**: {ov['mismatch']} Fillmore County (and 1 Clay) entries are labelled
  "Falls City - Richardson County" but link to `fillmorecountyne.historyarchives.online`. The URL is used.
- The last page swaps town and county (Omaha/Douglas, Bancroft/Cuming, Valparaiso/Saunders). Fixed.
- The same microfilm reel is often listed under several hosts (e.g. "Hall County", "Cass County", "Adams - Gage County",
  "Garfield County" host strays from other towns). {ov['thin']} entries are "thin": under 100 pages or under 50 pages/yr,
  usually 1-4 stray issues on a reel. The "run" columns below exclude them. A page count of `n/a` (UNL, Wayne, Ord,
  Google) counts as a run.
- The years are a first-last range. The finding aid does not record gaps inside a range.

Overall: {ov['entries']} entries, {ov['counties']} counties, {ov['towns']} towns, {ov['hosts']} host sites; {ov['overlap']} entries
overlap 1870-1922. **Every platform in this list is free to view (no login, no subscription).** NebraskAccess lists only
free resources, so subscription services (NewspaperArchive, Newspapers.com, GenealogyBank) **do not appear and cannot be
assessed from this source**.

{o['platforms']}

(*Community History Archive* is Advantage Archives' newer platform; both are run by Advantage Preservation for local
libraries and historical societies.)

## Matching to Chronicling America

CA titles: `data/raw/ca_titles.csv` (82 Nebraska titles; the live loc.gov facet also shows 82). Issue dates:
`data/ads/issue_index/all_ca_1850_1922.tsv.gz` (origin/main), 60,428 Nebraska issues on 75 lccns. A CA title that lists
several cities counts toward each of them. Towns were matched on normalised names, with aliases such as Plum Creek→Lexington,
Saint→St, O'Neill City→O'Neill. Titles were matched by token overlap within the town (threshold 0.5). {ov['matched_ca']} PDF
entries are CA titles. Most are the "Nebraska Newspapers" (UNL) entries, because UNL is Nebraska's NDNP partner. Only
{ov['towns_with_ca']} PDF towns have any CA paper.

UNL-hosted titles **not** in CA: Plattsmouth (Nebraska Herald 1865-82, Weekly/Daily Herald 1882-93, Weekly Journal 1890-1901,
Semi-weekly News-Herald 1894-1909, Journal 1901-63), Hemingford Herald 1895-98, Clarkson *Ozvěna západu* 1914-17, Wilber
*Wilberské listy* 1905-14, Wahoo *Přítel lidu* 1895-1904, and Lincoln student papers (Hesperian, Nebraskan, Daily Nebraskan).

Prices: Nebraska rows in `output/analysis_panel/rows.parquet` come from 22 paper places, about 25 towns once multi-city CA places are split (`price_issues_town` in the CSV, the issues with prices per town).

## Gap: town-years 1870-1922 with a digitized paper but no CA issue

- **{gh['ty_any']:,} town-years in {gh['towns_any']} towns** (any entry). Of these, **{gh['ty_run']:,} town-years in {gh['towns_run']} towns** come from substantive runs.
- **New towns (no CA paper at all): {gh['new_towns_run']} with runs** ({gh['new_towns_any']} counting thin entries), {gh['new_ty_run']:,} run town-years.
- The rest ({gh['ty_run'] - gh['new_ty_run']} run town-years) are years that CA lacks in towns that do have a CA paper (Valentine, Grand Island, North Platte, Norfolk, St. Paul, Lincoln, ...).

By decade (town-years; the last two columns count distinct towns):

{o['decade']}

By platform (a town-year can come from more than one platform):

{o['by_platform']}

By region (run town-years; longitude from `town_rail_arrival.csv.gz`; central = 97.5-100°W, west = west of 100°W):

{o['region']}

## Pre-railroad value (rail brackets from `data/national/town_rail_arrival.csv.gz`)

Bracket = (lower, upper) of the first-railroad year. Pre = year < lower, in = lower..upper, post10 = upper+1..upper+10. The
counts are non-CA run years in which CA has **no** issue for the town (every year, including before 1870). `thin_pre_years` =
extra pre-rail years covered only by thin entries.

- Towns where a non-CA run covers pre-rail or in-bracket years CA lacks: {ph['towns_any']}. Of these, **{ph['towns_new_prerail']} gain a
  pre-rail period that CA does not have at all** (no CA issue before the bracket); {ph['cw_new_prerail']} of those are central/western.
- Four Nebraska towns in `output/analysis_panel/prerail/towns_prerail.csv` (towns with CA papers) gain pre-rail or in-bracket
  years: Nebraska City, Omaha, Valentine and Lincoln. None has CA pre-rail issues (`r1_pre` = 0). The non-CA papers give **Nebraska City** (11 pre-rail years from 1857, Otoe County archive) its
  first pre-rail period, and give **Valentine** 7 in-bracket years (1883-89) before its CA run starts in 1892.
- Most central/western papers began with or just after the railroad (Atack brackets are wide, often 1881-1889). True pre-rail
  runs are rare. **Niobrara** (Pioneer 1874-1904; rail 1903-11) is the standout: 29 pre-rail years.

### Top 25 central/western additions (lon < 97.5°W, rail bracket ends 1870-1915)

Ranked by 3×pre + 2×in + 0.5×post10 + thin_pre.

{topmd}

### Eastern towns that gain a pre-rail period (not in the top 25)

{o['east_new']}

### Largest early (1870-1889) central/western additions, any rail timing

Towns on the Union Pacific (rail 1866-67) are included. They add post-rail 1870s-80s observations, not pre-rail ones.

{o['early']}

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
"""
open(f'{W}/README.md', 'w').write(R)
