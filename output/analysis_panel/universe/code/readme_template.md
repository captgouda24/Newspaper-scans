# The newspaper universe vs. what is digitized: ten Midwest states, 1850-1922

Question: Chronicling America (CA) is a sample. How many papers existed per county-year, how many of those are in CA,
how many are digitized anywhere we know of, and where do the rest live?

Built 2026-12-09 in `/tmp/claude-0/s/621309755768/scratchpad/universe/` (not committed). Code in `code/`.

## Headline

- **Universe.** The Library of Congress US Newspaper Directory lists **30,641 daily/semi-weekly/weekly title records
  alive at some point in 1850-1922** in KS NE IA OH MI MO IL IN WI MN (53,954 records in all). That is
  **~320,000 title-years**. These are records, not papers: a title change starts a new record (55-71% of records link
  to a predecessor or successor).
- **CA holds about 2.5% of title-years** (7,928 of 320,024; 1-5% by state, 14% in Nebraska, where the directory is thin).
- **County-years:** of the 57,728 modern-county-years 1850-1922 with at least one known paper, **12% have a CA paper
  with issues that year**. **19%** have a paper digitized somewhere we can list (CA + the NebraskAccess list for NE +
  the CMU portal for MI). Counting the Kansas Historical Society collection on Newspapers.com, which covers almost every
  Kansas paper from 1854 to 1923, the figure is **28%**.
- **Biggest gaps:** Illinois and Indiana (CA in **5%** of paper-county-years; 71 and 70 of 76-77 rural counties with
  papers have no digitized title we can list). Next come Iowa (11%), Kansas outside Newspapers.com (12%), Missouri (14%),
  Ohio (18%) and Wisconsin (18%). Michigan (56%) and Nebraska (62%) look better only because state finding aids list
  non-CA digitizations; for the other eight states no such list was harvested, so their "digitized anywhere" is CA only
  and **understates** what is online (state portals: Hoosier State Chronicles, IDNC, Ohio Memory, MN Hub, Advantage
  in Iowa, SHSMO on Newspapers.com).
- **Directory completeness (Rowell 1880 check):** 72-82% of the papers in Rowell's 1880 county lists match a directory
  record in the same town in KS IA OH MI IL IN WI MN (64% in MO). Spot checks show most misses are OCR or matching
  failures, or end dates off by a year. **Nebraska is the exception: 36%.** The directory holds only 433 Nebraska
  titles for 1850-1922, against roughly 3,500 titles on History Nebraska's microfilm. For Nebraska, use the NSHS
  inventory (or Rowell/Ayer) as the universe.

## 1. Universe of titles (`titles_universe.csv`)

**Source.** The old `chroniclingamerica.loc.gov/search/titles/results/?format=json` URL now redirects to
`www.loc.gov/collections/directory-of-us-newspapers-in-american-libraries/`, and its HTML page is behind a Cloudflare
challenge. The loc.gov JSON API for that collection works, but it was slow (~10-25 s a page) and returned deterministic
404s on some pages: at `c=250`, and at `c=100` for e.g. Kansas 1880-1899 page 25. Deep paging also stops around 5,500
results. So I took the same records from the **directory's bulk MARCXML on S3**:
`https://chronam-bib.s3.amazonaws.com/worldcat_titles/bulk7/ndnp_{State}_all-yrs_e_*.xml` (OCLC WorldCat pull of
Dec 2024, 50 records a file; per-state `numberOfRecords` KS 7,028 (the API reports 6,983), NE 4,117, IA 4,002, OH 7,774,
MI 4,179, MO 4,722, IL 9,309, IN 4,746, WI 3,937, MN 4,231). Holdings came from
`holdings/2025-09-02/metacoll.DLC.lhr.USNP.marcxml.*.xml` (USNP holdings, 452 MB). I streamed them, reduced them to
counts per OCLC number and deleted them. That is the `holding_data` that loc.gov shows. Nothing was taken from
loc.gov's rate-limited JSON service except ~60 test and partial-harvest pages (paced through `scripts/loc_rate.py`).

**Fields.** Place comes from MARC 752 (state/county/city), dates from 008/07-14 (raw values kept, `date1_raw`/`date2_raw`), frequency
from 008/18 (+ 310 text), language from 008/35-37 (+041), form of item from 008/23 (`o`/`s` online and `a` microfilm
reproduction records are excluded as format variants), preceding/succeeding LCCNs from 780/785, holdings counts
(microfilm = 007 `h`) and OCLC holding symbols from the USNP holdings. `in_ca` = LCCN appears in `data/raw/ca_titles.csv`.
`in_scope` = print record, frequency daily / semi- or tri-weekly / weekly, alive in 1850-1922 under the dates used.

**Dates used.** An uncertain start (`186u`) takes the decade midpoint (1865). An uncertain end (`188u`) takes the lower
bound (1880), never earlier than the start. Ongoing titles (`9999`/status c) run to 2026. A missing end counts the
start year only. With MARC's literal fill (`u` -> 9) Michigan, Ohio and Illinois would show 2-3x Rowell's 1880 counts,
because 57-60% of their records have uncertain dates (`18uu-19uu` -> 1800-1999).

%%universe%%

`non_english` = 008 language not `eng`. `microfilm_held` = at least one USNP microfilm holding. Kansas has 98%, mostly
KSHS's own film (OCLC symbol NPT, on 99% of Kansas paper-county-years). Ohio has 23% and Nebraska 26%: the holdings
record there is thin, not the film. `no_county` = no county could be matched (multi-state, or Wisconsin records that
give only a city).

**Known directory problems (seen here):**
- **Title changes are separate records.** 49-71% of in-scope records link to a predecessor/successor. Counting
  records overcounts papers. A daily and a weekly edition of the same paper are also separate records.
- **Uncertain or missing dates** (`dates_uncertain`): 8% (KS) to 60% (IL). End dates are often the last issue someone
  holds, not the true end. In the Kansas Rowell check, several misses were papers whose directory record ends a year
  before 1880.
- **Frequency** is the latest frequency, so a weekly that became a daily is coded daily for its whole run.
- **Place** is the place of publication in 1980s-90s cataloguing (modern county names); county moves are not tracked.
- **Coverage is uneven by state.** It depends on how complete each state's USNP cataloguing was. Kansas is
  near-complete. Nebraska is badly incomplete: 4,112 records, but only 593 print records and 433 in scope; most
  Nebraska records are post-1922 or online/microfilm variants.

Title-years in CA (CA issue in that title-year, from `data/raw/ca_title_year_issues_1850_1922.csv`):

%%title_years%%

## 2. Cross-check against a contemporary directory (Rowell 1880)

Rowell's *American Newspaper Directory* is on Internet Archive with full text for 1869, 1872-73, 1875-82, 1884-85
(`geoprowellcosame{year}newy`, `_djvu.txt`). The 1880 volume has a compact "newspapers by county" list
(`Town, Title, frequency.`) that a ~30-line parser reads (`code/parse_rowell.py`). The main by-town section adds
circulation, size, politics and year established. It parses too, but needs more care with the two-column OCR. Ayer's
*American Newspaper Annual* 1880-1922 is not on IA in bulk (only 1880 and a 1913 volume). UNT Digital Library hosts
many 1898-1922 volumes and lists an "Ayer OCR Text Dataset" (`ark:/67531/metadc1234371`). That page returned 503 when
I tried it, so it is unverified. HathiTrust should also have full-view pre-1927 volumes (not checked).

Comparison, 1880 (Rowell weeklies/dailies vs. directory records alive in 1880). Files are `ia/rowell1880_{st}.csv` and
`ia/rowell1880_{ST}_match.csv`:

| state | Rowell 1880 papers | directory records alive 1880 (dates used) | exact dates only | loosest | Rowell titles matched in same town | match rate (cleanly parsed) |
|---|---|---|---|---|---|---|
%%rowell%%

How to read this: the directory counts every record alive at any point in 1880, including short-lived papers and
title-change records, so it should exceed Rowell's single snapshot by about 1.2-1.7x. It does in every state except
Nebraska (81 vs 143). The town+fuzzy-title match is a lower bound: OCR damage (`lola`=Iola, `Lia>vreuce`=Lawrence), "Wyandott/Wyandotte",
and Rowell's own errors account for most misses in Kansas. **Feasibility:** Rowell's county lists for any state-year
parse with ~30 lines of code into county x title x frequency. Circulation needs the by-town section (harder OCR). This
is the right tool to (a) fix the Nebraska universe and (b) get a circulation-weighted universe for 1869-1885.

## 3. Coverage by county-year (`county_year_coverage.csv`)

**Geography: modern (2020) counties**, for all 10 states and all of 1850-1922 (ahcb historical counties on
`claude/gaez` exist only for 6 states and 1870-1925). Mapping: the directory's 752 county name -> 2020 Gazetteer FIPS
(name-normalized). Failing that, the city goes through the GNIS gazetteer (`data/national/gazetteer_gnis_us.csv.gz`).
The same applies to CA titles (`data/raw/ca_titles.csv` county/city), NebraskAccess entries and Michigan portal
entries. 348 in-scope records (1.1%) have no county. Using modern counties means early frontier county-years count as
"no paper" (e.g. western Kansas in the 1860s): read the 1850s-60s shares for KS, NE, MN and MO with that in mind.

**Columns:** `n_papers` (directory records alive), `n_weekly`, `n_daily`, `n_nonenglish`, `n_uncertain_dates`,
`n_ca_titles` / `ca_issues` (CA titles with issues that year), `n_nebraskaccess_any` / `n_nebraskaccess_run` (NE
finding aid, all entries / runs excluding thin stray-issue entries; from
`output/analysis_panel/nebraska/town_year_titles.csv.gz`), `n_miportal_any` / `n_miportal_free` (CMU Clarke Michigan
Digital Newspaper Portal entries, CA-hosted entries excluded), `n_ks_titles_held_by_kshs`, `pop1920`, and the flags
`any_paper` (directory), `any_paper_union` (directory or CA or NE list or MI portal: the denominator used below),
`any_ca`, `any_digitized_known` (CA or NE run or MI portal), `any_digitized_free_known`,
`any_digitized_incl_ks_newspapers_com`.

Caveats: the NE and MI lists give first-last year ranges without gaps, so they overstate. The MI portal is from 2023
and includes pay sites (NewsBank, NewspaperArchive, GenealogyBank). For the other states "digitized known" = CA only.

**By state, 1850-1922** (`share_ge1_paper` = county-years with >=1 paper; the `*_given_paper` columns are shares of
county-years that have a paper):

%%cov_state%%

**All 10 states by decade:**

%%all_states_by_decade%%

**County-years with a paper that have a CA paper, by decade:**

%%pivot_ca_given_paper%%

**... with a paper digitized anywhere we can list (CA + NE list + MI portal):**

%%pivot_dig_given_paper%%

(The full state x decade table, with county-year counts, is in `tables.md`.)

**Agricultural counties with papers but nothing digitized.** Here "rural" means 1920 population under 40,000 (no
large city; `data/raw/census/cencounts.csv`), with a paper in at least 20 of the years 1870-1922. Per-county detail
is in `county_gaps_1870_1922.csv`.

%%rural%%

Largest rural never-digitized counties per state (title-years 1870-1922):

%%rural_top%%

What the extra lists add in NE and MI, 1870-1922 county-years with a paper:

%%extra%%

## 4. Where the rest lives (`platforms.csv`)

`verified` says whether I fetched the page live on 2026-12-09 or have it only from search results. Several state
portals (Ohio Memory, IDNC, DigMichNews, UNL Nebraska Newspapers, nebnewspapers `/ocr`, newspapers.com/terms) return
**403 to automated fetches**. As instructed, I did not work around them; their rows rest on search results only.

| state | main non-CA route | access | bulk/data? | microfilm |
|---|---|---|---|---|
| KS | **KSHS collection on Newspapers.com: ~12m pages, "nearly every paper from every city and town 1854-1923"** | free Open Access portal (no login) + full free access for verified KS residents | none offered; viewing/clipping only | KSHS 50k+ reels; NPT holds 99% of KS paper-county-years |
| NE | UNL *Nebraska Newspapers* + Advantage/historyarchives.online local archives (NebraskAccess list) | free | UNL has an `/ocr` download page (403 here, unverified) | History Nebraska 3,500+ titles / ~40k reels, ILL $10/reel via a library |
| IA | Advantage Archives (SHSI statewide deal, 2017: 12m+ pages, 300+ titles from SHSI film) + NewspaperArchive | free to view (NA free only via SHSI link) | none; NA may license institutional XML | SHSI film, ILL |
| OH | Ohio Memory + CA (>1m pages, 250+ titles) | free | unknown (403) | OHC 50k+ rolls; ILL 28 days/10 rolls; purchase $100/reel, **no redigitizing without permission** |
| MI | DigMichNews (CMU Clarke, ~1-2m pages from Clarke film) + many local library sites; portal tags Free/Pay | mostly free; some NewsBank/NA/GenealogyBank | unknown (403) | Library of Michigan ILL, in-state libraries only |
| MO | SHSMO *Missouri Digital Newspapers* on Newspapers.com (9.5m+ pages claimed) + Missouri Digital Heritage | select titles free; rest at SHSMO or by subscription | none | SHSMO 56k+ reels; ILL; duplicate $175.50/reel, no reproduction |
| IL | IDNC (U. Illinois), incl. *Farm, Field and Fireside* farm papers | free | unknown (403) | Illinois Newspaper Project / ALPLM (not checked) |
| IN | Hoosier State Chronicles (Indiana State Library, ~1.6-1.7m pages) + INSPIRE (residents) | free / residents | none stated | ISL ILL (not checked) |
| WI | Archive of Wisconsin Newspapers on BadgerLink (~600k pages) | **Wisconsin residents only** | none | WHS ~1,600 WI titles; microfilm circulates |
| MN | Minnesota Digital Newspaper Hub (MNHS, mostly from MNHS film) | free (post-1922 partly on-site) | none stated; MNHS grants no rights | MNHS film |

Commercial: **Newspapers.com** (hosts the KS and MO state collections; no public text-mining programme found; terms
page 403), **NewspaperArchive** (Heritage Microfilm; LoC vendor directory says it offers institutions XML data;
strong in Iowa), **GenealogyBank / NewsBank-Readex** (NewsBank negotiates per-project TDM fees according to library
guides). None offers open bulk data. Research access would mean an institutional licence (ProQuest TDM Studio is the
model; it covers few Midwest small-town papers). Open datasets (American Stories, CC-BY) only re-OCR CA. Under the
**US Newspaper Program** (NEH 1982-2011) every state catalogued and filmed its papers; those holdings are what feeds
this directory. For any title not online, the state historical society's film (ILL, or a purchased duplicate) is the
fallback, subject to each society's redigitizing terms.

## Files

| file | rows | what |
|---|---|---|
| `titles_universe.csv` | 53,954 | every directory record for the 10 states, with parsed place/dates/frequency/language, holdings counts, CA flag, county FIPS, `in_scope` |
| `county_year_coverage.csv` | 68,328 | modern county x year 1850-1922, counts and flags above |
| `county_gaps_1870_1922.csv` | 1 per county | paper-years, CA-years, digitized-years, 1920 pop, rural flag |
| `platforms.csv` | 35 | platforms, access, bulk/licence, microfilm, URL, verification status |
| `tables.md` | | all summary tables incl. full state x decade |
| `mi/mi_portal.csv` | 1,116 | parsed CMU Clarke Michigan Digital Newspaper Portal (county, title, years, Free/Pay/Hybrid, host) |
| `ia/rowell1880_*.csv`, `rowell1880_check.txt` | | Rowell 1880 county lists (10 states) and the match against the directory |
| `holdings_by_oclc.csv` | 173,266 | USNP holdings per OCLC bib (all states): count, microfilm, original, institution symbols |
| `work_title_years.csv.gz` | | title x year expansion used for the county-year table |
| `code/` | | `parse_marc.py`, `holdings.py`, `get_marc.sh`, `coverage.py`, `summarize.py`, `parse_rowell.py`, `rowell_compare.py`, `parse_mi.py`, `fetch_dir.py` (the abandoned API harvester) |

Rebuild: `bash code/get_marc.sh; python3 -I code/holdings.py; python3 -I code/parse_marc.py; python3 -I code/coverage.py; python3 -I code/summarize.py`
(the MARC download is ~215 MB and was deleted after parsing).
