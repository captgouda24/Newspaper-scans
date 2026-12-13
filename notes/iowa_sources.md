# Iowa on Advantage Archives: what is there, what it adds to Chronicling America, and how to collect it

Branch `claude/iowa-sources`, 2026-12-13. Purpose: have Iowa ready as the next state after Nebraska for the
county-archive ("portal") reading, so collection can start as soon as Advantage Archives says yes (a call with the
State Historical Society of Iowa and Advantage is being arranged). **Nothing was downloaded except metadata**: home
pages, one browse page and one browse-facet answer per title. No page images or PDFs. One request at a time, at most
one a second, User-Agent `newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)`.
All numbers below are in `notes/iowa_sources_numbers.json` (written by `scripts/portal/iowa_plan.py`).

## The short version

- **Older platform (`*.advantage-preservation.com`, no Cloudflare, the one our Nebraska scraper uses): 180 Iowa
  archives are live** (155 from the earlier list, 25 new). The earlier list had 176 site names, of which 158 answer
  on the older platform (3 of them, johnston, scottcounty and northwestern, have no 1870-1922 title) and 18 moved.
- **Moved to the newer platform (`*.historyarchives.online`, Cloudflare Turnstile): 22 hosts** (18 from the earlier
  list, 4 found by name guessing; 3 of those 4 may not be in Iowa).
- **Closed on the older platform: 11 hosts** (401 login or 403 forbidden): belmond, iowacounty, hardincounty,
  warren, dyersville, greenville, manchester, sheldon, shenandoah, williamsburg, tioga.
- **Newspapers on the live Iowa archives, 1870-1922: 897 titles in 284 towns (87 counties), 4.5 million pages,
  10,843 paper-years.** 727 titles are thick enough for the sample (>= 100 pages and >= 50 pages a year, as in
  Nebraska). 14 more are college/student papers; 128 titles are not newspapers (yearbooks, photographs, vital
  records, directories, atlases).
- **Gap against Chronicling America: 7,589 town-years in 284 towns have an Advantage paper and no CA issue**
  (10,579 paper-years). Only 154 town-years overlap CA. 268 of the 284 towns never appear in CA at all. CA has
  Iowa papers in only 29 towns in 1870-1922 (576 town-years).
- **Size (same layers as Nebraska):** monthly sample ~117,000 issues in gap town-years (layer 1, one issue per
  paper-year: ~10,400; layer 2, quarterly: ~30,600 more; layer 3, the other months: ~79,400 more); weekly fill
  (one paper per open town every week) ~204,000 more. In all ~321,000 issues.
- **Time to fetch at 1 request/s** (the owner's limit for this one server; ~9.4 requests an issue for monthly
  issues, ~8.1 for page-targeted weekly ones): layer 1 ~1.4 days, layers 1-2 ~5.6 days, the whole monthly sample
  ~16 days, plus ~24 days for the weekly fill: **~40 days for everything**, on the same single server Nebraska is
  using (Nebraska and Iowa can't run at the same time without slowing each other).
- **Reading cost** (Nebraska portal done records: 4,760 Advantage issues read for $59.4, $0.0125 per staged
  issue; 46% of fetched Nebraska issues had a local market region and were staged): **~$60 for layer 1, ~$675 for the
  monthly sample, ~$1,850 with the weekly fill**. Staged pages ~197,000 (1-bit PNG, ~1.06 MB a page: ~210 GB on HF;
  ~80 GB if the native page PDFs were kept instead).
- **Newer-platform-only archives needing Advantage's permission past Cloudflare: 46 entries** (22 moved hosts, 2
  directory links with no older host, 22 directory institutions with no older host found), list below.

## What was done

1. **Candidate names (6,154)** for `<name>.advantage-preservation.com` (`scripts/portal/iowa_inventory.py names`,
   list in `data/sources/iowa_advantage_candidates.tsv.gz`), in this order:
   - the earlier list (`data/sources/advantage_archives_iowa.csv`, from branch `claude/state-archives`, 176 names);
   - the owner's browser copy of the Advantage Iowa directory (communityhistoryarchives.com refuses our client): the
     24 archive links of its first page (`data/sources/iowa_directory_hosts.txt`; all point to
     `*.historyarchives.online`, even for archives that also answer on the older platform), the 127 map-marker
     institution names (`data/sources/iowa_directory_markers.txt`; the directory says 272 archives, the map exposed
     127), and the one place-page town slug in the saved page (belmond). From each marker: the full name, and its town
     part as `<t>`, `<t>ia`, `<t>publiclibrary`, `<t>library`, `<t>historicalsociety`;
   - Iowa's 99 counties: `<c>county`, `<c>countyia`, `<c>countyiowa`, `<c>`, `<c>co`;
   - the 942 incorporated cities (Census 2020 place gazetteer for Iowa, `data/raw/census/2020_gaz_place_19.txt`):
     `<t>`, then `<t>ia` and `<t>iowa`;
   - every other GNIS populated place in Iowa (2,505 places, `data/national/gazetteer_gnis_us.csv.gz`): `<t>`;
   - last, `<t>publiclibrary` for the incorporated cities.
   Names are lower-case letters and digits ("Le Mars" -> lemars; "St." also as "saint").
2. **Probe** (`probe`, 2026-12-13 03:34-06:00 UTC): one GET of each home page, redirects not followed. 200 = live
   older-platform archive; 302 to `/Error/WebsiteNotFound` = no such archive; 301 to `<name>.historyarchives.online` =
   moved; 401/403 = an archive that exists but is closed. Result: 292 live, 22 moved, 11 closed, 5,829 not found
   (`data/sources/iowa_advantage_probe.tsv.gz`; every non-"not found" host with its archive name in
   `data/sources/iowa_advantage_hosts.csv`). Yield by source: earlier list 158 live + 18 moved; directory 21 live;
   counties 20 live (2 moved, 2 closed); incorporated names 47 live (1 moved, 6 closed); `<t>ia`/`<t>iowa` 1
   (maynardiowa); other GNIS places 45 live (mostly other states' towns of the same name). Many live hosts are not in
   Iowa (Massachusetts, Kansas, Illinois, Texas, New York...): the state is read from the page file names, below.
   The first 403 (warren: IIS "403 - Forbidden", a disabled site; other hosts answered 200 right after) stopped the
   run as designed; it was resumed with 403 on a home page recorded per host (3 in a row would still stop it).
3. **Titles** (`titles`, 06:00-07:19 UTC): each live home page lists its titles with years and page counts (the
   regexes of `adv_scrape.py inventory`). For the 1,376 titles overlapping 1870-1922, two requests each:
   - `GET /search?t=<pub_id>&i=t&bcn=1` (browse, first page): the page file names
     `<title>_usa_<state>_<town>_<yyyymmdd>_<language>_<page>` give state, town and language;
   - `POST /SearchResults/BrowseLeftSection` with the browse page's `IsBrowse/Qstr/Rurl` (what the site's own
     `SearchPageScript.js` sends to draw the left panel): the "Browse By Year" facet, i.e. **pages per year**
     (`data/sources/iowa_advantage_title_years.csv.gz`).
   44 newspapers (Atlantic's papers on `casscounty`, Elkader, Newell/Fonda, Centerville's semi-weeklies, Mapleton,
   Seymour, Mount Vernon, Morning Sun, State Center, Denison's German papers...) name their page files like
   `scan_19180103_19191225_0047a`: no state, town or issue date. Their state comes from the host's other titles (or
   the earlier list), their town from the title or host name. **`adv_scrape.py`'s month browse can't read these
   file names** (it needs `_<yyyymmdd>_<lang>_<page>`): before collecting them, the scraper needs another way to tell
   issues apart (e.g. the viewer page's date) — column `page_names` = "scan names" in the titles table.
4. **Gap and plan** (`scripts/portal/iowa_plan.py`, no network): CA from the reading queue's own files, read only
   (`tasks/sources/titles/ca_titles.json`, `index_all_ca_1850_1922.tsv.gz` on queue-state): 87 Iowa titles,
   576 town-years in 1870-1922 (a title listing two cities counts for both). A town-year is a gap when an Advantage
   newspaper has pages that year and CA has no issue from that town. Titles in market cities the CA reading leaves out
   (`data/market_cities.csv`, exclude=1: Sioux City; 3 titles) are left out here too.

## Archives on each platform

| | hosts | of which in the earlier list | notes |
|---|---|---|---|
| older platform, live, Iowa (state from page names, archive name or earlier list) | 180 | 155 | 174 with a 1870-1922 newspaper |
| older platform, live, other states | 83 | 0 | same town name elsewhere (adams = Adams MA, auburn = Seymour NY, nashua = Nashua NH...) |
| older platform, live, no 1870-1922 title (state unknown) | 29 | 3 | e.g. audubon (yearbooks only), johnston, scottcounty, minburn, pomeroy |
| older platform, closed (401/403) | 11 | 0 | belmond (Belmond Museum), iowacounty, hardincounty, warren, dyersville, greenville, manchester, sheldon, shenandoah, williamsburg (Williamsburg Historical Commission), tioga |
| moved to the newer platform (301) | 22 | 18 | list below |

New Iowa archives on the older platform (not in the earlier list): allison, alta, bellevueia, boone (Ericson
Public Library), brooklyn, cedarcounty (Cedar County Historical Society), centerpoint, colfax, dewitt, dike,
estherville, fairfield, hawarden, lamoni, lehigh, madrid, maynardiowa, ringsted, rockwellcity, roland, slater,
solon, stratford, whatcheer, wilton. Also live but with no state readable: audubon (Audubon Free Public Library:
yearbooks only), minburn, dallascenter, coralville, buchanancounty, unioncounty, and pomeroy (Pomeroy Herald
1870s-1920s, but scan-named pages and no "Iowa" in the archive name; probably Pomeroy, Iowa: check by hand);
all in `iowa_advantage_hosts.csv`.

**Owner's directory markers (127):** 93 matched to a live older-platform host, 9 to a moved host, 3 to a closed host,
**22 unmatched**: Auburn Historical Society & Museum (the directory links `auburnia.historyarchives.online`), Eldora
Public Library, **Exira Public Library** (older platform: WebsiteNotFound; newer-only), Gutekunst Public Library
(State Center?), Hamann Memorial Library (Anita?), Hawkins Memorial Library (La Porte City?), Historic Central School,
Hudson Public Library (hudson = Hudson MA), Humboldt County Town Histories Bode, Iowa Jewish Historical Society,
Jefferson Public Library, Keokuk County Historical Society, Logan Public Library, Merrill Public Library, Mount
Pleasant Public Library (Mount Pleasant papers are on `seiowa`), Nashua Public Library (nashua = Nashua NH), Newell
Public Library ("Does Not Resolve" in the directory itself; Newell papers are on `newellfonda`), Schaller Public
Library, Urbandale Historical Society, Washington County Library Association, Waterloo Public Library, William Penn
University Library. Some of these are probably older-platform sites under names we did not guess (the library's own
abbreviation); saving more directory pages (the archive links, not only the map) would settle them.
`data/sources/iowa_directory_matches.csv` has every marker with the host matched and how.

## Newer-platform-only archives (need Advantage's permission past Cloudflare)

These were not inventoried (the newer platform serves the same 1,457-byte app shell on every host, and search and
viewer are behind Cloudflare Turnstile; we did not try to get past it). `data/sources/iowa_newer_platform_archives.csv`.

- **Moved (older host answers 301), from the earlier list (18):** ackley, adel, bvu (Buena Vista University),
  chariton, clarinda, drakelib (Drake Community Library, Grinnell), forestcity, guttenberg, harlan, manchesteria,
  millscounty, nevada, oelwein, ottumwa, pocahontas, primghar, winneshiekcounty, winterset.
- **Moved, found by name guessing (4):** independence, marshall, waynecounty, york (state not verifiable; york and
  waynecounty may be other states).
- **Directory links with no older host (2):** auburnia, audubonpubliclibrary.
- **Directory institutions with no older host found (22):** listed above; Exira is the one the owner saw.

The earlier list's notes (branch `claude/state-archives`, `notes/state_newspaper_archives.md`) put the newer
platform's Iowa holdings at many of the same towns (Ottumwa, Oelwein, Clarinda, Harlan, Winterset, Chariton,
Independence are substantial county-seat papers), so the permission matters for coverage of the larger towns.

## Papers, towns and years (older platform, Iowa, 1870-1922)

`data/sources/iowa_advantage_titles.csv` (all 2,488 titles on the 292 live hosts, with kind, state, town, county,
coordinates, pages and years in 1870-1922, CA overlap and gap years) and `iowa_advantage_title_years.csv.gz`.

| | count |
|---|---|
| newspaper titles with pages in 1870-1922 | 897 (843 English; German, Czech and Dutch papers in Charles City, Iowa City, Pella, Orange City, Sioux Center, Denison; 44 with no language in the file names) |
| thick enough for the sample (>= 100 pages, >= 50 a year) | 727 |
| towns / counties | 284 / 87 |
| pages 1870-1922 | 4,523,501 |
| paper-years / town-years | 10,843 / 7,743 |
| gap town-years (no CA issue in the town that year) | 7,589 in 284 towns |
| gap by decade | 1870s 498, 1880s 1,014, 1890s 1,510, 1900s 1,843, 1910s 2,075, 1920-22 649 |
| town-years also in CA | 154 (Cedar Rapids, Charles City, Cresco, Denison, Des Moines, Dubuque, Independence, Iowa City, Knoxville, Marshalltown, McGregor, Missouri Valley, Tipton, Toledo, Webster City, Davenport) |

Towns with a full 1870-1922 run and no CA issue: Algona, Clarion, Clinton, Mount Pleasant, Onawa, Spirit Lake,
Waverly, Fairfield, Lansing, Newton, Panora, Villisca, Anamosa and others (`data/portal/adv_ia/gap_town_years.csv`).
93 towns have gap years in the 1870s.

## Expected issues, cost and time

Method, as for Nebraska (`notes/nebraska_sources.md` and `notes/weekly_portals_size.tsv` on `claude/nebraska-sources`):
one issue per title per month for the thick titles, claim order layer 1 (October, else Jan/Apr/Jul) then 2
(quarterly) then 3 (other months), gap town-years first; then the weekly fill: once a town-decade is "open" (a market
region found), every week of its best paper. Issues per title-year = pages that year / 8 (Iowa weeklies are mostly
8 pages); a month counts when the title has an issue in it (min(12, issues)). Weekly fill = one paper per gap
town-year, every week beyond the monthly issue, times 0.9 (share of town-decades that open: CA Iowa 0.90, Nebraska
Advantage 0.99). Requests per issue 9.44 (monthly) and 8.09 (weekly, page-targeted), 1.25 s a request at the 1/s
pace. Staged share 0.46 and 1.34 pages per staged issue (Nebraska Advantage staging, 2026-12-12). Reading cost
$0.0125 per staged issue (mean of the 4,760 `ML_adv*` done records on queue-state, reader + Haiku screen).

| scope (gap town-years) | issues | fetch days at 1 req/s | staged issues | staged pages | reading cost |
|---|---|---|---|---|---|
| layer 1: one issue per paper-year | ~10,400 | ~1.4 | ~4,800 | ~6,400 | ~$60 |
| + layer 2: quarterly | ~41,000 | ~5.6 | ~19,000 | ~25,000 | ~$235 |
| + layer 3: monthly sample | ~117,400 | ~16 | ~54,000 | ~72,000 | ~$675 |
| + weekly fill | ~321,000 | ~40 | ~148,000 | ~197,000 | ~$1,850 |

(Layer counts cover all eligible title-years; the gap share is 97% of them.) For comparison, Nebraska's Advantage
sample was 29 hosts, 323 titles, 19,284 title-months; Iowa's is ~6x larger. The sample file
(`data/portal/adv_ia/sample.tsv.gz`) has 125,988 title-months (122,868 in gap town-years); unlike Nebraska it leaves
out title-years the browse facets show as empty.

## Prepared for collection (not run)

Same formats as Nebraska's `data/portal/adv/` (branch `claude/nebraska-sources`):

- `data/portal/adv_ia/titles.tsv` — `adv_scrape.py inventory` format (host, pub_id, title, y0, y1, pages): the 911
  Iowa newspaper and student titles with 1870-1922 pages (market city left out).
- `data/portal/adv_ia/iowa_digitized_newspapers.csv` — (host, title, town, county, kind), the role
  `nebraska_digitized_newspapers.csv` plays in `adv_scrape.py sample()`.
- `data/portal/adv_ia/gap_town_years.csv` — (town, year, papers), the role of Nebraska's `gap_town_years.csv`.
- `data/portal/adv_ia/sample.tsv.gz` — `adv_scrape.py sample` output format (unit, host, pub_id, title, town, year,
  month, layer, gap, title_pages; claim order), unit ids `Padv_<host>_<pub_id>_<YYYYMM>` (pub ids are global, so no
  clash with Nebraska's).
- `data/portal/adv_ia/reading_titles.csv` — rows for `data/portal/reading_titles.csv` (lccn `adv<pub_id>`, state
  Iowa, town, county, GNIS coordinates, language); first/last issue and issue count are filled by
  `reading_stage.py queue-files` from what is staged.

Code changes the collection needs (describe only; nothing merged):
1. `scripts/portal/adv_scrape.py`: take the state as an option: `D = data/portal/adv_ia`, the titles/towns file and
   gap file above instead of `output/analysis_panel/nebraska/...`, `"state": "Iowa"` in the manifest (line 262 now
   hard-codes "Nebraska"), HF folder `portal/adv_ia/` (or keep `portal/adv/`: unit and title ids don't clash). Same
   server as Nebraska (all hosts resolve to one IIS machine), so **run it in the same concurrency group as the
   Nebraska `adv` job, after it** — two jobs would each take 1 req/s. The 44 "scan names" titles need the issue date
   from the viewer page instead of the file name (or leave them out at first: 0.5% of pages).
2. `scripts/portal/reading_stage.py`: `gazetteer()` reads only `state == "NE"`: make it read the paper's state (IA);
   `HOST_NOISE` strips `ne$`: also `ia$|iowa$`; a SITES entry if a separate HF folder is used.
3. `.github/workflows/scrape_portals.yml`: an `adv_ia` matrix entry (or a phase of `adv`) with `SCRAPE_ADV_IA=0` to
   stop it.

**Queue order: Iowa portal issues right after Nebraska's.** Today `tasks/sources/markets_portal.json` has
`"after": {"source": "markets_local", "states": ["Nebraska"]}` and `queue.merge_after` puts the whole portal source
right after CA's Nebraska rows; within the portal index, rows are sorted by (layer, date) (`reading_stage.queue_rows`).
Adding Iowa rows to the same index as is would interleave them with Nebraska's by layer. The change: in
`reading_stage.queue_rows`, sort by `(state rank, layer, date, lccn)` with `Nebraska = 0, Iowa = 1` (others after),
and keep `"after"` as it is. Claim order then becomes: CA Nebraska -> portal Nebraska (all layers) -> portal Iowa
(layer 1, 2, 3, weekly) -> CA's other focus states (Iowa, Kansas, Michigan, Ohio) -> the rest. If the owner would
rather read CA's Iowa rows before the Iowa portal rows, that needs a per-state "after" (a second portal source
`markets_portal_ia` with `"after": {"source": "markets_local", "states": ["Iowa"]}`; `merge_after` handles one
after-source per target as written, so it needs a small change for two). Recommendation: the first (one line, no
queue code change), since CA's Iowa coverage is only 29 towns while the portal adds 284. Nothing on queue-state was
changed.

## Not done / caveats

- No request to `api.historyarchives.online` (the newer platform's home-page API): the session's permission check
  refused it, so newer-only archives are known only by name, not by titles or years.
- The probe can only find hosts whose name we guess. Archives named by an abbreviation (`cfiowa`, `mvalley`,
  `seiowa`, `stansgar`...) are found only through lists. The directory says 272 Iowa archives; we have 180 live +
  22 moved + 11 closed + 24 newer-only names = ~237, so ~35 remain unknown.
- Pages per issue assumed 8 for the issue estimates; dailies are capped at 12 months a year and 52 weeks.
- The 46% staged share and $0.0125 per staged issue are Nebraska's; Iowa papers of the same era should be similar.
