# Nebraska county-year gap-fill (branch `claude/ne-gapfill`, 2026-12-14)

Goal: a local price report (L4) for every Nebraska county-year 1855-1922. Starting point: `notes/nebraska_county_year.md`
(branch `claude/ne-county-year`): 1,006 of 4,749 county-years at L4 (21.2%), 1,200 digitized but unread, of which 772
rest on NebraskAccess runs on platforms outside our reading index. This note breaks those 772 down, says which can be
fetched, and adds the cheapest fix: a gap-fill block in the Advantage sample that is fetched first.

Inputs: the coverage script of `claude/ne-county-year` re-run with its record table kept (each NebraskAccess entry ->
historical county-years); `data/portal/adv/{titles_all.tsv,hosts.csv,sample.tsv.gz}`; the Advantage done lists on HF
(`portal/adv/done/`, 22,193 units, 2026-12-14 00:00 UTC); queue-state's portal index; three UNL title lists (open
IIIF, 3 requests); robots.txt of UNL and one Advantage host. Nothing on `*.historyarchives.online` was fetched.

## 1. The 772 county-years by platform

A county-year can be served by several NebraskAccess entries. "Issues" = pages of the entries' title-years in those
county-years / 6 (pages per issue assumed), i.e. everything there is, not what a sample needs.

| platform (NebraskAccess) | county-years | titles | hosts | issues (approx.) | fetch? |
|---|---|---|---|---|---|
| Community History Archive, `*.historyarchives.online` | 676 | 243 | 31 | ~111,000 | no: Cloudflare Turnstile. But 25 of its 31 libraries still serve the older `*.advantage-preservation.com` site (hosts.csv: live, 200), which the owner allowed on 2026-12-09 |
| Advantage older platform, `*.advantage-preservation.com` | 164 | 79 | 22 | ~8,100 | yes (owner, 2026-12-09); robots.txt names only Twitterbot |
| UNL Nebraska Newspapers | 21 | 10 | 1 | 0 | open, but the years are not there (below) |
| Local PDFs (City of Wayne, Ord library) | 7 | 6 | 2 | 0 new | already fetched and OCRed |
| Google News Archive (Omaha) | 5 | 1 | 1 | - | no (Google terms; Omaha is an excluded market city) |

Best route for each of the 772 county-years:

| route | county-years | action |
|---|---|---|
| title on a live older Advantage host, year never sampled | **551** (536 listed under the Community History Archive) | gap-fill block (section 3) |
| Advantage title sampled, issues fetched, no local market region found | 25 | none now (more issues of the year would be the weekly fill) |
| Advantage title sampled, all twelve months empty | 23 | none: the year is not on the site (NebraskAccess y0..y1 overstates) |
| Advantage, other (sampled under a duplicate title id, or not on the host's home-page list: North Platte, Sidney) | 31 | browse metadata for those hosts (see "Not done") |
| Community History Archive only | 120 | owner decision (permission from Advantage Archives) |
| UNL | 13 | none: UNL's issue lists have the same holes as Chronicling America (checked: North Platte Semi-Weekly Tribune 1903-07, Gordon Journal 1893-95; the "Dakota County Herald" entry is a different 1859-60 title) |
| Wayne / Ord PDFs | 7 | none: every page was OCRed and searched; no market column (Wayne 1876, 1885, 1888, 1890, 1892-93; Ord Quiz 1913 is not in the archive) |
| Omaha (Google News) | 3 | none |

Community History Archive-only county-years by library (all on hosts whose older site has moved, is gone, or lists
fewer titles): centralcityne 194 record-years / 17 titles (Merrick; moved to the newer platform), valentine 64 / 12
(gone), keenene 22 / 2 (gone), perkinscounty 15 / 5, seward 10 / 3, norfolkne 9 / 2 (moved), niobrara 5 / 1 (gone),
ainsworthbrowncounty 4 / 2, otoecountyne 3 / 3.

## 2. Why the Advantage titles were missing from the sample

1. **No browse facets, so no rows.** `adv_scrape.py sample` adds a title only through its title-year page counts
   (`title_years.tsv.gz`, browse facets). The all-states inventory read facets for 26 Nebraska titles; 599 Nebraska
   window titles are known only from their host's home page (`meta` = `home`) and got no rows. Nebraska's rows are the
   2026-12-09 sample (29 hosts, titles with >= 100 pages and >= 50 pages a year), almost all done (21,304 of 21,336).
2. **Libraries listed under the newer platform.** NebraskAccess links 25 libraries to `*.historyarchives.online`, but
   their `*.advantage-preservation.com` site is still live and was inventoried on 2026-12-13 (hallcountyne 161 titles,
   fillmorecountyne 53, garfieldcountylibrary 52, johnastahlne 36...). They never entered the sample (reason 1).
3. **The thinness rule.** Titles under 100 pages or 50 pages a year were left out on 2026-12-09: the stray issues
   (Cass County's host holds 2-40-page runs of papers from Valentine to Nebraska City; the Adams-Gage host likewise).
4. **The newspaper filter.** `adv_places.NON_NEWS` matched `plat` and `index` anywhere in a word and `biograph`: North
   Platte Telegraph / Tribune, Plattsmouth and Platte Valley papers, the Mitchell, Carroll and Doniphan Index and the
   Brownville Biograph were flagged as not newspapers (27 Nebraska, 17 Iowa and Kansas titles). Fixed.
5. **Places.** 692 of 731 Nebraska titles were placed by the host's name (`place_src` = host), wrong for libraries
   holding other towns' papers; the reading stage then placed their issues in the host's town.
6. Not a cause: no Nebraska title is on another state's host, and the hosts are not on a newer platform except
   centralcityne and norfolkne (moved) and blair, dwight, fallscity, keenene, niobrara, valentine, wisnerheritagemuseum
   (gone).

## 3. What this branch changes

- `scripts/portal/adv_gapfill.py plan --county-year output/coverage/nebraska_county_year.csv --merge --fix-titles`:
  - targets: county-years in the denominator without L4; priority 1 = county with no L4 year, 2 = nothing read,
    3 = read without a local price;
  - titles: Nebraska newspapers on live older hosts (not Omaha), placed by the NebraskAccess list where it names the
    title (659 titles); a host-placed title on a multi-county host is left out (70); the title-year must not be in
    the sample already;
  - per target the 2 titles with the most pages a year; October (layer 1) plus January, April, July (layer 2); thin
    titles (< 50 pages a year or one year) all twelve months. An empty month costs one browse request, and fetch-block
    marks the rest of an empty title-year empty after one `year_count` request;
  - writes `data/portal/adv/gapfill_targets.csv` (1,362 target x title rows) and adds the units to `sample.tsv.gz`
    (new column `gapfill` = priority; unit ids as the sample's, so done lists and shards are unchanged).
- `adv_scrape.weekly_plan`: unfetched gap-fill units come first (tier G, by priority, layer, year), before the
  town-decade screen's tiers; `adv_fetch` estimates 12 requests per G unit. `adv_scrape.py sample` keeps the rows
  (Nebraska group 0).
- `--fix-titles`: `titles_all.tsv` gets the NebraskAccess town, county and coordinates for 609 host-placed Nebraska
  titles (`place_src` = nebraskaccess; the reading stage reads them), and the newspaper flag recomputed with the fixed
  filter (44 titles flip to newspaper, none the other way).
- `adv_places.NON_NEWS`: whole-word `plat`, `index` only as "index of/to", "<obituary|cemetery|...> index" or a title
  starting "Index"; `biography`, not `Biograph`.
- Tests: `scripts/tests/test_ne_gapfill.py`.

**The gap-fill block:** 9,376 units on 257 titles, 905 target county-years (487 in counties with no L4 at all, 353
with nothing read, 65 read without a price). 839 of them are among the 1,200 digitized-unread county-years. Expected
issues ~3,450, ~45,000 requests: ~7.5 h at the 5-client cap (1.7 requests/s), ~13 h at 1 request/s.

**Expected gain:** of Nebraska title-years sampled so far, 79% have an issue in October, January, April or July, and
45% of those yield a local report from those four issues (23% per issue). With two titles per county-year that gives
**~240-365 more L4 county-years** (the low end assumes issues in only half the new title-years), from 21.2% to about
26-29%, and a first L4 year in ~21-24 of the 49 counties that have none.

## 4. The 49 counties alive in 1922 with no L4 year

"Gap-fill" = county-years in this branch's block. "Film only" = on History Nebraska film, not digitized.

| county | years | digitized, unread: route (county-years) | film only | no film |
|---|---|---|---|---|
| Adams | 52 | none | 50 | 2 |
| Arthur | 26 | none | 12 | 14 |
| Banner | 34 | gap-fill 30; stray-issue entries 1 | 0 | 3 |
| Blaine | 38 | gap-fill 1 | 37 | 0 |
| Boyd | 31 | stray-issue entries 1 | 30 | 0 |
| Butler | 66 | gap-fill 43 | 1 | 22 |
| Chase | 42 | none | 38 | 4 |
| Clay | 52 | gap-fill 2 | 44 | 6 |
| Cuming | 67 | gap-fill 53 | 0 | 14 |
| Dawes | 38 | none | 38 | 0 |
| Dawson | 52 | gap-fill 49 | 0 | 3 |
| Deuel | 34 | gap-fill 1; Chronicling America 16 (in the reading queue) | 17 | 0 |
| Douglas | 68 | gap-fill 2; Chronicling America 54 (Omaha, excluded) | 7 | 0 |
| Dundy | 42 | gap-fill 1 | 37 | 4 |
| Fillmore | 55 | gap-fill 49 | 2 | 4 |
| Franklin | 52 | gap-fill 1 | 45 | 6 |
| Frontier | 51 | none | 36 | 15 |
| Garden | 13 | none | 13 | 0 |
| Garfield | 38 | gap-fill 29; stray-issue entries 3 | 2 | 4 |
| Gosper | 49 | none | 32 | 17 |
| Grant | 36 | gap-fill 33 | 0 | 3 |
| Hamilton | 52 | gap-fill 1 | 45 | 6 |
| Harlan | 51 | gap-fill 5 | 39 | 7 |
| Hayes | 42 | none | 38 | 4 |
| Hitchcock | 50 | gap-fill 1 | 43 | 6 |
| Hooker | 34 | gap-fill 5 | 23 | 6 |
| Jefferson | 66 | none | 54 | 12 |
| Johnson | 66 | gap-fill 1 | 49 | 16 |
| Kearney | 53 | gap-fill 33; stray-issue entries 1 | 18 | 1 |
| Keith | 42 | gap-fill 1 | 37 | 4 |
| Keya Paha | 38 | none | 32 | 6 |
| Logan | 38 | gap-fill 1 | 36 | 1 |
| Loup | 40 | gap-fill 2 | 38 | 0 |
| McPherson | 36 | none | 31 | 5 |
| Merrick | 63 | gap-fill 1; Community History Archive only 47 (centralcityne) | 3 | 12 |
| Morrill | 14 | gap-fill 14 | 0 | 0 |
| Nance | 44 | gap-fill 2 | 35 | 7 |
| Pawnee | 68 | gap-fill 2 | 49 | 17 |
| Perkins | 35 | gap-fill 21; Community History Archive only 12 (perkinscounty) | 1 | 1 |
| Phelps | 50 | gap-fill 3 | 37 | 10 |
| Rock | 34 | gap-fill 1 | 33 | 0 |
| Sarpy | 66 | gap-fill 8; Chronicling America 2 | 46 | 10 |
| Scotts Bluff | 34 | gap-fill 27 | 7 | 0 |
| Seward | 67 | gap-fill 44; Community History Archive only 9 (seward) | 0 | 14 |
| Thayer | 52 | gap-fill 2 | 50 | 0 |
| Thomas | 36 | gap-fill 12 | 21 | 3 |
| Thurston | 34 | none | 28 | 6 |
| Wheeler | 46 | gap-fill 1 | 36 | 9 |
| York | 63 | gap-fill 5; stray-issue entries 1 | 44 | 13 |

Seventeen counties (Adams, Arthur, Chase, Dawes, Frontier, Garden, Gosper, Hayes, Jefferson, Keya Paha, McPherson,
Thurston, and nearly all years of Boyd, Blaine, Johnson, Pawnee, Thayer) can only be filled from film: 1,314
county-years of the 49 counties are on History Nebraska film and nowhere online.

## Local PDF archives

| site | terms | files | status |
|---|---|---|---|
| Ord Township Library, `ordlibrary.org/ord-quiz-archives-2/` (Ord Quiz) | none stated; robots.txt disallows only `/wp-admin/` | 697 monthly PDFs listed; 123 in 1870-1922 (2.84 GB, 5,128 pages; 1911 links 404) | fetched with the owner's approval (2026-12-13), private HF dataset |
| City of Wayne, `newspapers.cityofwayne.org:8443` | "available for personal research" | 3,352 issue PDFs, 32,810 pages, 8 titles, 1876-1922 | fetched; private HF dataset only (`notes/wayne.md`) |

NebraskAccess lists no other local PDF site, and no new site with "personal research" terms turned up.

## Follow-up, 2026-12-14 (later): browse metadata, read order, places

**Browse metadata.** `adv_inventory.py browse --states NE` (one client, 3 s pace, project User-Agent, robots.txt
read per host, adv_fetch's stop rules; reads queue-state `adv_fetch/pause.json` and slots before each host and every
5 minutes, stops on a pause and waits while 5 other clients are open) read, per Nebraska host, the site's full title
list (the advanced-search form's own state -> town -> title lists, and `GetDateByPublicationId` for a title the home
page does not list) and the browse metadata (first browse page + year facets) of every window title known only from
its home page. Run 00:22-02:47 UTC: stopped once by a pause another client signalled (00:47-01:17) and by the
session's 2-hour limit at host 39 of 58.
- Done: 38 hosts complete (northplatte included), 573 titles read: 522 home-page titles and **51 titles missing from
  their home page** (45 in the window; North Platte 23 of them: Lincoln County Tribune 1885-90, Western Nebraskian
  1874-84, Independent Era 1891-1904, North Platte Tribune, Republican, Daily Telegraph...); 4,669 title-year page
  counts (2,369 in 1855-1922).
- **Not done: 20 hosts** (oaklandne in part, omahajewishpress, otoecountyne, perkinscounty, plainviewne, polkcountyne,
  ponca, saintpaulne, sargentleaderne, scotiapublic, scribner, seward, **sidneypl**, stanton, tekamah, thereader,
  tildennewspapersne, verdigrepublic, wakefieldrepublicanne, weepingwaterne): 74 home-only window titles and their
  full title lists. Resume with the same command and `--out` folder (it skips what is done), then `update`.
- `adv_inventory.py update --runs DIR` merged the run into `titles_all.tsv` (522 rows replaced, 51 added; Nebraska:
  592 `browse`, 219 `home` (mostly outside the window), 6 `list`), `title_years.tsv.gz` (20,421 title-years) and
  `hosts.csv` (title counts). Places: 566 Nebraska titles now placed by their own page files (`gnis`), 200 by
  NebraskAccess.
- `adv_scrape.py sample`: Nebraska 42,360 units (was 30,712): the newly read titles get their monthly sample (group 0,
  after the gap-fill tier); 960 Iowa and Kansas units from the 2026-12-14 newspaper-filter fix, which had not been
  sampled yet. A title with only gap-fill rows now gets its regular rows too.
- `adv_gapfill.py plan --merge --done done.json` (HF done lists, 22,235 units): title-years tried = those with a fetched
  regular unit; the earlier picks rank first for their targets; a planned unit that is already a regular row is marked
  (column `gapfill`), not added. **New gap-fill: 941 target county-years (499 / 364 / 78 by priority 1 / 2 / 3), 292
  titles, 9,820 units (1,429 layer 1)**, was 905 / 257 / 9,376. 48 county-years are new (Lincoln 18: North Platte's
  list-only titles; Brown 8, Dixon 5, Garfield 3...); 12 dropped (Box Butte 1891-1901, Dakota 1866: their title's
  own page files place it elsewhere). None of the earlier 9,376 units had been fetched, so the 192 units no longer in
  the plan were dropped from the sample.

**Completed 2026-12-14 02:50-05:31 UTC** (same command, in chunks of 4-7 hosts with `--hosts`; two more pauses that
other clients signalled, 03:16-04:16 and 04:18-05:22, were waited out): all 58 Nebraska hosts listed. In all 717 titles
read, **122 not on their home page (97 in the window)**, 8,001 title-year page counts (3,705 in 1855-1922). Sidney's
list adds Plaindealer Telegraph 1881-85, Peoples Poniard 1892-99, Sidney Telegraph and the Peoples Poniard 1899 and
Sidney Republican 1901-02. Nebraska in `titles_all.tsv`: 888 titles (717 `browse`, 146 `home`, 4 of them in the
window, 25 `list`). Sample: 206,636 units, Nebraska 49,796. HF done lists re-read (22,613 units).

**Gap-fill now: 968 target county-years (511 / 371 / 86 by priority 1 / 2 / 3), 305 titles, 10,048 units (1,478
layer 1).** 31 county-years are new against the 941 above:
- Cheyenne 1881-84, 1892-94 (Plaindealer Telegraph, Peoples Poniard: Sidney);
- Perkins 1889-90, 1893-94, 1903-10 (Madrid News, Perkins County News / Sentinel / Tribune, Venango Argus: priority 1);
- Howard 1908-11, 1913, 1916 (Phonograph Press, Republican: St. Paul);
- Polk 1873-75, 1884, 1887 (Homesteader, Osceola Record);
- Otoe 1857 (Nebraska News, Wyoming Telescope).

Dropped: Custer 1893-96 (the title's own page files now place it elsewhere). None of the gap-fill units had been
fetched yet, so the 60 units no longer planned were dropped from the sample.

**Read order.** `reading_stage.py`: the portal index has a column `gapfill` (the unit's priority: the scrape
manifest's new `gapfill` field, else the unit's row in `sample.tsv.gz`), and `queue_rows` sorts gap-fill issues first
within their state, by priority, layer and date, ahead of every other Nebraska issue (layer 1 included). The queue
reads the index in order, so they are read first once staged and `queue-files` is re-run.

**Places kept.** `adv_inventory.py build` (and `update`) apply the NebraskAccess places (`adv_gapfill.fix_rows`) to
Nebraska titles not placed by their own page files (place_src host, title, title_county, county, none), and mark the
titles the list names as newspapers; `--nebraskaccess` names the list (default
`output/analysis_panel/nebraska/nebraska_digitized_newspapers.csv`; without it, as before).

Tests: `scripts/tests/test_ne_browse.py`.

## Not done (needs the owner, or a free adv_fetch slot)

- Community History Archive: 120 county-years (Merrick 47) only there. Needs Advantage Archives' permission.
