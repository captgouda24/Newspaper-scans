# The newspaper universe vs. what is digitized: ten Midwest states, 1850-1922

Question: Chronicling America (CA) is a sample. How many papers existed per county-year, how many of those are in CA,
how many are digitized anywhere we know of, and where do the rest live?

Built 2026-12-09 in `/tmp/claude-0/s/621309755768/scratchpad/universe/` (not committed). Code in `code/`.

## Headline

- **Universe.** The Library of Congress US Newspaper Directory lists **30,641 daily/semi-weekly/weekly title records
  alive at some point in 1850-1922** in KS NE IA OH MI MO IL IN WI MN (53,954 records in all). That is
  **~320,000 title-years**. These are records, not papers: a title change starts a new record (49-71% of in-scope records link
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

| state | records | print_records | in_scope_1850_1922 | weekly | semi_tri | daily | non_english | end_missing | dates_uncertain | linked_title_change | microfilm_held | in_CA | no_county |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| KS | 7,028 | 6,795 | 5,638 | 4,872 | 77 | 689 | 1% | 0% | 8% | 67% | 98% | 1% | 16 |
| NE | 4,112 | 593 | 433 | 343 | 23 | 67 | 10% | 2% | 31% | 49% | 26% | 16% | 8 |
| IA | 3,992 | 3,827 | 2,906 | 2,328 | 185 | 393 | 3% | 0% | 15% | 71% | 87% | 3% | 6 |
| OH | 7,770 | 7,358 | 4,026 | 2,855 | 219 | 952 | 6% | 0% | 29% | 60% | 23% | 4% | 40 |
| MI | 4,168 | 3,993 | 2,242 | 1,707 | 103 | 432 | 6% | 3% | 57% | 57% | 67% | 2% | 19 |
| MO | 4,712 | 4,510 | 3,112 | 2,525 | 76 | 511 | 4% | 1% | 24% | 57% | 89% | 3% | 26 |
| IL | 9,268 | 8,765 | 4,805 | 3,648 | 190 | 967 | 8% | 2% | 60% | 55% | 82% | 2% | 72 |
| IN | 4,743 | 4,561 | 2,942 | 2,191 | 85 | 666 | 2% | 1% | 31% | 67% | 83% | 2% | 4 |
| WI | 3,936 | 3,703 | 2,421 | 1,986 | 65 | 370 | 11% | 0% | 12% | 64% | 93% | 3% | 122 |
| MN | 4,225 | 4,011 | 2,116 | 1,883 | 35 | 198 | 8% | 1% | 14% | 67% | 92% | 5% | 35 |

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

| state | title_years | ca_title_years | share_in_CA |
|---|---|---|---|
| KS | 35,185 | 711 | 2% |
| NE | 5,157 | 701 | 14% |
| IA | 36,340 | 786 | 2% |
| OH | 43,775 | 1,189 | 3% |
| MI | 28,424 | 459 | 2% |
| MO | 34,147 | 974 | 3% |
| IL | 54,973 | 521 | 1% |
| IN | 31,344 | 415 | 1% |
| WI | 26,492 | 965 | 4% |
| MN | 24,300 | 1,207 | 5% |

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
| KS | 253 | 426 | 372 | 531 | 197 | 82% |
| NE | 143 | 81 | 61 | 124 | 49 | 36% |
| IA | 449 | 514 | 418 | 644 | 322 | 75% |
| OH | 524 | 650 | 500 | 1301 | 361 | 74% |
| MI | 340 | 461 | 214 | 1045 | 250 | 77% |
| MO | 366 | 421 | 320 | 699 | 219 | 64% |
| IL | 678 | 865 | 313 | 2186 | 476 | 74% |
| IN | 356 | 412 | 270 | 604 | 247 | 72% |
| WI | 268 | 351 | 308 | 439 | 176 | 72% |
| MN | 177 | 229 | 195 | 303 | 137 | 79% |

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

| state | county_years | share_ge1_paper | mean_papers | share_ge1_CA | share_ge1_digitized_known | CA_given_paper | digitized_given_paper | free_digitized_given_paper | incl_KS_newspapers_com_given_paper |
|---|---|---|---|---|---|---|---|---|---|
| KS | 7,665 | 74% | 4.6 | 9% | 9% | 12% | 12% | 12% | 99% |
| NE | 6,789 | 51% | 0.8 | 9% | 32% | 18% | 62% | 62% | 62% |
| IA | 7,227 | 91% | 5.0 | 10% | 10% | 11% | 11% | 11% | 11% |
| OH | 6,424 | 99% | 6.8 | 18% | 18% | 18% | 18% | 18% | 18% |
| MI | 6,059 | 91% | 4.7 | 8% | 51% | 9% | 56% | 52% | 56% |
| MO | 8,395 | 84% | 4.1 | 11% | 11% | 14% | 14% | 14% | 14% |
| IL | 7,446 | 98% | 7.4 | 5% | 5% | 5% | 5% | 5% | 5% |
| IN | 6,716 | 97% | 4.7 | 5% | 5% | 5% | 5% | 5% | 5% |
| WI | 5,256 | 86% | 5.0 | 16% | 16% | 18% | 18% | 18% | 18% |
| MN | 6,351 | 75% | 3.8 | 15% | 15% | 20% | 20% | 20% | 20% |

**All 10 states by decade:**

| decade | county_years | share_ge1_paper | mean_papers | share_ge1_CA | share_ge1_digitized_known | CA_given_paper | digitized_given_paper | free_digitized_given_paper | incl_KS_newspapers_com_given_paper |
|---|---|---|---|---|---|---|---|---|---|
| 1850 | 9,360 | 57% | 2.2 | 5% | 7% | 9% | 11% | 11% | 15% |
| 1860 | 9,360 | 67% | 2.5 | 8% | 10% | 11% | 15% | 14% | 20% |
| 1870 | 9,360 | 83% | 3.9 | 8% | 13% | 9% | 15% | 14% | 23% |
| 1880 | 9,360 | 91% | 5.4 | 9% | 16% | 10% | 17% | 17% | 27% |
| 1890 | 9,360 | 96% | 6.6 | 12% | 20% | 12% | 21% | 21% | 31% |
| 1900 | 9,360 | 96% | 6.3 | 15% | 24% | 16% | 25% | 24% | 34% |
| 1910 | 9,360 | 97% | 5.8 | 15% | 24% | 16% | 25% | 24% | 35% |
| 1920 | 2,808 | 97% | 5.2 | 13% | 22% | 13% | 22% | 22% | 33% |

**County-years with a paper that have a CA paper, by decade:**

| state | 1850 | 1860 | 1870 | 1880 | 1890 | 1900 | 1910 | 1920 |
|---|---|---|---|---|---|---|---|---|
| KS | 7% | 11% | 9% | 11% | 17% | 15% | 9% | 5% |
| NE | 7% | 10% | 7% | 15% | 21% | 27% | 22% | 15% |
| IA | 13% | 17% | 9% | 5% | 7% | 13% | 15% | 7% |
| OH | 21% | 30% | 23% | 16% | 14% | 11% | 14% | 13% |
| MI | 4% | 6% | 7% | 10% | 11% | 11% | 15% | 12% |
| MO | 3% | 4% | 7% | 10% | 13% | 22% | 24% | 17% |
| IL | 4% | 5% | 5% | 4% | 4% | 4% | 7% | 6% |
| IN | 6% | 7% | 4% | 3% | 4% | 6% | 6% | 5% |
| WI | 9% | 12% | 14% | 12% | 15% | 26% | 29% | 27% |
| MN | 12% | 7% | 11% | 17% | 22% | 27% | 25% | 28% |

**... with a paper digitized anywhere we can list (CA + NE list + MI portal):**

| state | 1850 | 1860 | 1870 | 1880 | 1890 | 1900 | 1910 | 1920 |
|---|---|---|---|---|---|---|---|---|
| KS | 7% | 11% | 9% | 11% | 17% | 15% | 9% | 5% |
| NE | 7% | 10% | 41% | 62% | 73% | 76% | 72% | 70% |
| IA | 13% | 17% | 9% | 5% | 7% | 13% | 15% | 7% |
| OH | 21% | 30% | 23% | 16% | 14% | 11% | 14% | 13% |
| MI | 24% | 39% | 49% | 63% | 69% | 70% | 67% | 71% |
| MO | 3% | 4% | 7% | 10% | 13% | 22% | 24% | 17% |
| IL | 4% | 5% | 5% | 4% | 4% | 4% | 7% | 6% |
| IN | 6% | 7% | 4% | 3% | 4% | 6% | 6% | 5% |
| WI | 9% | 12% | 14% | 12% | 15% | 26% | 29% | 27% |
| MN | 12% | 7% | 11% | 17% | 22% | 27% | 25% | 28% |

(The full state x decade table, with county-year counts, is in `tables.md`.)

**Agricultural counties with papers but nothing digitized.** Here "rural" means 1920 population under 40,000 (no
large city; `data/raw/census/cencounts.csv`), with a paper in at least 20 of the years 1870-1922. Per-county detail
is in `county_gaps_1870_1922.csv`.

| state | rural_counties_with_papers | never_any_digitized | never_any_CA | share_paper_years_with_digitized |
|---|---|---|---|---|
| KS | 98 | 70 | 70 | 11% |
| NE | 69 | 14 | 47 | 68% |
| IA | 91 | 74 | 74 | 8% |
| OH | 55 | 25 | 25 | 12% |
| MI | 64 | 13 | 50 | 56% |
| MO | 107 | 70 | 70 | 15% |
| IL | 76 | 71 | 71 | 1% |
| IN | 77 | 70 | 70 | 3% |
| WI | 55 | 40 | 40 | 16% |
| MN | 80 | 56 | 56 | 17% |

Largest rural never-digitized counties per state (title-years 1870-1922):

| state | county_name | pop1920 | paper_years | title_years |
|---|---|---|---|---|
| KS | Cowley County | 35,155 | 53 | 668 |
| KS | Marshall County | 22,730 | 53 | 572 |
| KS | McPherson County | 21,845 | 53 | 534 |
| KS | Cloud County | 17,714 | 53 | 532 |
| KS | Osage County | 18,621 | 53 | 531 |
| NE | Adams County | 22,621 | 51 | 107 |
| NE | Pawnee County | 9,578 | 51 | 103 |
| NE | Thurston County | 9,589 | 53 | 103 |
| NE | Jefferson County | 16,140 | 42 | 73 |
| NE | Thayer County | 13,976 | 52 | 67 |
| IA | Johnson County | 26,462 | 53 | 524 |
| IA | Fayette County | 29,251 | 53 | 512 |
| IA | Des Moines County | 35,520 | 53 | 486 |
| IA | Story County | 26,185 | 53 | 447 |
| IA | Webster County | 37,611 | 53 | 437 |
| OH | Huron County | 32,424 | 53 | 656 |
| OH | Hardin County | 29,167 | 53 | 499 |
| OH | Erie County | 39,789 | 53 | 487 |
| OH | Putnam County | 27,751 | 53 | 428 |
| OH | Williams County | 24,627 | 53 | 380 |
| MI | Branch County | 23,997 | 53 | 277 |
| MI | Newaygo County | 17,378 | 53 | 197 |
| MI | Iosco County | 8,199 | 53 | 147 |
| MI | Midland County | 17,237 | 53 | 128 |
| MI | Presque Isle County | 12,131 | 53 | 115 |
| MO | Nodaway County | 27,744 | 53 | 581 |
| MO | Vernon County | 26,069 | 53 | 480 |
| MO | Johnson County | 24,899 | 53 | 426 |
| MO | Cooper County | 19,308 | 53 | 423 |
| MO | Henry County | 25,116 | 53 | 421 |
| IL | Hancock County | 28,523 | 53 | 677 |
| IL | Livingston County | 39,070 | 53 | 638 |
| IL | Iroquois County | 34,841 | 53 | 631 |
| IL | Tazewell County | 38,540 | 53 | 617 |
| IL | DeKalb County | 31,339 | 53 | 597 |
| IN | Montgomery County | 28,490 | 53 | 471 |
| IN | Huntington County | 31,671 | 53 | 447 |
| IN | Henry County | 34,682 | 53 | 424 |
| IN | Fountain County | 18,823 | 53 | 418 |
| IN | Wabash County | 27,231 | 53 | 396 |
| WI | Columbia County | 30,468 | 53 | 699 |
| WI | Walworth County | 29,327 | 53 | 473 |
| WI | Green County | 21,568 | 53 | 461 |
| WI | Trempealeau County | 24,506 | 53 | 420 |
| WI | Clark County | 35,120 | 53 | 412 |
| MN | Fillmore County | 25,330 | 53 | 494 |
| MN | Faribault County | 20,998 | 53 | 427 |
| MN | Wright County | 28,685 | 53 | 402 |
| MN | Renville County | 23,634 | 52 | 389 |
| MN | Wabasha County | 17,919 | 53 | 369 |

What the extra lists add in NE and MI, 1870-1922 county-years with a paper:

| state | paper_county_years_1870_1922 | with_CA | with_CA_or_list | list_only |
|---|---|---|---|---|
| NE | 3,166 | 19% | 67% | 48% |
| MI | 4,137 | 11% | 64% | 53% |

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
| `county_gaps_1870_1922.csv` | 936 | paper-years, CA-years, digitized-years, 1920 pop, rural flag |
| `platforms.csv` | 33 | platforms, access, bulk/licence, microfilm, URL, verification status |
| `tables.md` | | all summary tables incl. full state x decade |
| `mi/mi_portal.csv` | 1,116 | parsed CMU Clarke Michigan Digital Newspaper Portal (county, title, years, Free/Pay/Hybrid, host) |
| `ia/rowell1880_*.csv`, `rowell1880_check.txt` | | Rowell 1880 county lists (10 states) and the match against the directory |
| `holdings_by_oclc.csv` | 173,266 | USNP holdings per OCLC bib (all states): count, microfilm, original, institution symbols |
| `work_title_years.csv.gz` | | title x year expansion used for the county-year table |
| `code/` | | `parse_marc.py`, `holdings.py`, `get_marc.sh`, `coverage.py`, `summarize.py`, `parse_rowell.py`, `rowell_compare.py`, `parse_mi.py`, `fetch_dir.py` (the abandoned API harvester) |

Rebuild: `bash code/get_marc.sh; python3 -I code/holdings.py; python3 -I code/parse_marc.py; python3 -I code/coverage.py; python3 -I code/summarize.py`
(the MARC download in `marc/` is ~215 MB; it is re-downloadable and can be deleted).
