
## DigitalNC (North Carolina) — `raw/digitalnc.csv`

Script: `scripts/yearbooks/inventory/digitalnc_inventory.py` (`probe`, `harvest`, `build`; cache `/home/user/yb_cache/digitalnc/`).

**Access (tested 2026-12-13).** DigitalNC's own site cannot be read by a script, and we did not try to get around it:
`www.digitalnc.org` (incl. `/collections/yearbooks/`) resets the TLS connection; `lib.digitalnc.org` (search, records,
IIIF, OAI, `sitemap_index.xml.gz`) answers with an AWS WAF JavaScript challenge (HTTP 202 `x-amzn-waf-action:
challenge` to curl, 403 to Python urllib); its robots.txt (the one file served) disallows `/search` and asks for a 5 s
crawl delay. IA has no collection `digitalnc`. DigitalNC's yearbooks were scanned at the Internet Archive's Chapel Hill
centre and published on archive.org in collection **`ncdhc`** (sponsor "North Carolina Digital Heritage Center"),
with the DigitalNC partner in `ncdhc_partner`. So the inventory is IA `ncdhc`, read through the IA scrape API
(`/services/search/v1/scrape`, 1000 items/request, 19 requests, all 18,823 `ncdhc` items, raw JSON cached). Yearbooks
DigitalNC hosts only on its own site (not on IA; e.g. recent uploads) are missing and cannot be counted from here.
Overlap with IA is therefore 100% by construction; only 28 of these ids are in `raw/internet_archive.csv` (that
inventory's queries do not cover `ncdhc`), so the merge should dedupe on IA identifier.

**Filter.** An `ncdhc` item is kept if its subject matches `yearbooks` (LC "X--Students--Yearbooks.", "High school
yearbooks--North Carolina--Town."), its title has "year book", its description has "yearbook", or its subject is a
school's "--Students--Periodicals"/"annuals". 9,755 kept, 9,068 non-yearbook `ncdhc` items skipped. Hits: subject
96.6%, description only 1.1%, title only 0.5%. `doc_type`: yearbook 9,492; other_school_publication 138 (title says
catalog/bulletin/directory/handbook/commencement/program/magazine/literary...); possible_yearbook 115 (description or
"annual" only); collection_record 6 (IA collection pages); non_school_yearbook 4 ("North Carolina year book" directories).

**Fields.**
- school/town/state: LC corporate heading "School (Town, N.C.)--Students--Yearbooks." (`state_source=lc_heading`,
  62%), else creator + the genre heading "… yearbooks--North Carolina--Town." (`lc_genre_heading`, 27%), else creator
  only (state defaults to NC, `default_ncdhc`, 11%). Town found 89.0%. 13 rows are S.C./Va. schools (`non_nc_state`).
- county: GNIS (`data/national/gazetteer_gnis_us.csv.gz`) NC populated places by normalised name; unique → county;
  several counties → the one named in the partner/school name (529), else the majority county of the same school's
  other volumes (21) or of the partner's rows if ≥ 60% of them lie there (68) (`county_resolved_by_*` in notes); still
  ambiguous → blank with `county_ambiguous:A|B`. County found 81.5%.
- year: graduation year; title "[1923-1924]" → 1924 (`title_range_end`, 112), title "[1945]" (`title_bracket`, 5,421),
  IA `date` (4,065), a year in the IA identifier (`ia_identifier`, 150), none 7.
- page_count: IA `imagecount` (scanned leaves incl. covers/targets), 99.9% present. Total 1,371,359 images (non-college
  700,711).
- contributor: `ncdhc_partner` (243 partners); collection: the partner's IA sub-collection.
- level: college if the school name has college/university/seminary/institute/normal/nursing/theological/bible
  school/law/medicine (`college_kw:<word>`; note "institute" catches some prep schools); junior_high (junior high,
  middle school); high_school ("high school" in school/title or LC "High school yearbooks"; weak: "high", "H.S.",
  "city/public schools" → `high_school_weak_kw`); elementary (elementary, grammar/graded/primary school); else unknown
  (`school_or_academy_unclassified`: mostly private schools/academies — Asheville School, St. Mary's, farm-life
  schools — many of which are secondary; `lc_says_college_yearbook` flags LC disagreement).
- Counts (all rows): high_school 5,294, college 3,928, unknown 491, junior_high 37, elementary 5.
- Non-college rows by decade (doc_type=yearbook): 1890s 1, 1900s 9, 1910s 108, 1920s 275, 1930s 230, 1940s 795,
  1950s 2,074, 1960s 1,762, 1970s 400, later 137. Non-college yearbooks 1910–1945: 938 (826 high school, 111
  unknown), 91,392 page images.

## Internet Archive — `raw/internet_archive.csv`

Script: `scripts/yearbooks/inventory/ia_inventory.py` (harvest + parse; `--parse-only` re-parses the cache;
`--fetch-imagecount` fills page counts from `/metadata/<id>` only if fewer than 3,000 yearbook rows lack them).
Cache: `/home/user/yb_cache/ia/<query>/page_NNNN.json` (raw scrape-API pages, descriptions cut to 300 chars, with the
next cursor, so runs resume). Harvest run 2026-12-13: 38 queries, ~70 min at 1 request per ≥1.2 s, 221 MB cache.
Metadata only; no images.

**Queries** (IA scrape API `/services/search/v1/scrape`, cursor paging, 3,000 rows/request; every query is ANDed with
`mediatype:texts AND NOT year:[1961 TO 2100]`, i.e. undated items are kept). Items are deduplicated on identifier;
`query_hits` lists every query that returned the item.

| name | query | items returned |
|---|---|---|
| coll_yearbooks | `collection:yearbooks` (IA umbrella) | 26,243 |
| coll_yearbooks-miscellaneous | `collection:yearbooks-miscellaneous` | 17,004 |
| subj_yearbook | `subject:(yearbook OR yearbooks OR "school yearbooks" OR "college yearbooks" OR "high school yearbooks" OR "school annuals" OR "class books")` | 52,332 |
| subj_yearbook_wild | `subject:yearbook*` | 52,328 |
| title_yearbook | `title:(yearbook OR "year book" OR "year-book")` | 31,163 |
| title_hs_annual | `title:("high school annual" OR "senior annual" OR "school annual" OR "class annual")` | 63 |
| title_senior_class | `title:("senior class" OR "class book" OR "classbook" OR "class of")` | 3,040 |
| annual_highschool | `title:annual AND (title/subject/creator "high school")` | 796 |
| creator_highschool | `creator:("high school" OR "senior class")`, minus newspaper subjects | 33,596 |
| subj_hs_students | `subject:("high school students" OR "high schools")` AND annual/yearbook in title or subject | 5,981 |
| coll_<library> | `collection:X AND (subject:(yearbook* OR "school annuals" OR "high school" OR "high schools" OR "senior class") OR title:(yearbook OR "year book" OR annual OR "high school" OR "senior class" OR "class book"))` for allen_county (14,431), ncdhc (5,559), libraryofvirginia (2,697), bostonpubliclibrary (2,096), statelibrarynorthcarolina (648), libraryofvirginiayearbooks (621, whole collection), lyrasis (157), mugar (25) | |
| coll_<big>_strict | same but without the bare title word "annual" (it pulled 126k annual reports from americana): americana (40,952), medicalheritagelibrary (398), library_of_congress (382), cdl (207), university_pittsburgh (18) | |
| ybcolls_000–010 | the 260 IA collections whose identifier/title/subject mentions yearbooks (found with `mediatype:collection AND (identifier:*yearbook* OR title:yearbook* OR title:"year book" OR title:annuals OR subject:yearbook*)`, minus periodical `pub_*` and `fav-*` collections), 25 per query, whole collections | 49,453 (sum of per-query hits) |

Collections tried that do not exist on IA (0 items): `digitalnc` (DigitalNC is `ncdhc`), `digitalcommonwealth`,
`californialibraries`, `school-yearbooks`, `allencountypubliclibrary`.

Result: 96,751 unique identifiers, 89,454 after dropping items whose parsed year is > 1960.

**Year** (`year_source`): first a catalogue year: IA `year` field unless the title holds a season range whose
later year is `year`+1 ("1923-24" → 1924, graduation year; counted as `title`); else first 4 digits of `date`;
else title (a range "1923-24"/"1923-1924" → later year, otherwise the largest 18xx–20xx number); else the first
300 characters of the description.

*Identifier override (serially catalogued yearbooks).* Libraries, Allen County PL above all, catalogue a school's
run of yearbooks as one serial, so IA's `date`/`year` is the serial's FIRST year: `cruiser1947shel` has date 1927
("The Cruiser was first published in 1927 … Description based on: 1979"), `bellerophon1951tull` 1924,
`galleon1955newp` 1932. The identifier, which IA builds from title stem + volume year + creator, holds the volume.
The identifier year is the first 18xx/19xx/20xx not inside a longer digit run (upload stamps like
`_20210729_1332` ignored; `1904-05` → 1905). It replaces the catalogue year when (1) title and identifier give the
same year against the catalogue year (`title`, e.g. year field typo 1848 for "Blotter 1948"); or (2) the catalogue
year came only from the description or is missing (`identifier`); or (3) the identifier year is later and the item
looks serial: its description has "first published", "Description based on", "Vol. 1", "some vols", "volumes :",
"ceased", etc.; or other items with the same title stem, contributor and catalogue year carry two or more different
identifier years; or the identifier has IA's auto pattern `<stem><year><2-4 letters>` (`identifier`). The replaced
catalogue year is kept in `notes` as `catalog_year=YYYY` (7,096 rows). The `volume` field was not harvested, so it is
not used.
Before the fix, the identifier year disagreed with the parsed year for 10,284 of 58,474 rows that have one
(year_field 7,557 / 53,891; description 2,285 / 2,871; title 442 / 1,712); 7,554 had an identifier more than one
year later. The disagreements came mostly from allen_county (5,271), bplgovdocs (605), statelibrarynorthcarolina
(292), University of Illinois (184), NCDHC member collections (lca, ncdhc, meredithcollege, elonuniversity, uncg,
asua: 568) and Toronto (248). The fix changed 7,112 years (6,612 `identifier`, 500 `title`). It dropped 2,811
rows whose volume turns out to be after 1960 (e.g. `cruiser1979shel`, catalogued 1927) and added 568 that a
description year had pushed past 1960. 2,349 disagreements remain (1,255 by more than a year), mostly
`digitallibraryindia` reference yearbooks and alumni "class of 18xx" books, where the identifier year is the class
and not the volume.
Final shares: year_field 85.8%, identifier 8.0%, title 3.6%, description 1.0%, none 1.5%. Rows with a parsed year
> 1960 are dropped. Parsed year: 98.5% of all rows, 99.6% of `doc_type=yearbook`.

**State** (`state_source`, two-letter postal code). Sources in order: coverage, subject, title, description,
publisher, creator, contributor; first hit wins. Within a string, patterns in order: `Washington (State)`;
LC subdivisions `-- Indiana -- Nappanee` (also gives the town); parenthesised old abbreviations `(Nappanee, Ind.)`;
`Town, State-name`, `Town, Old-abbr.` (Mass., Penn., Conn., Calif., N.C., Va., W. Va., Nebr., …) and `Town, XX`
postal codes (also give the town); a bare full state name (Washington excluded; case-insensitive only in subject
tags such as "sanford florida"); subject/coverage tags that are exactly a state name or code ("NJ"); a trailing
postal code in title/creator ("… YEARBOOK CT"). Last resort `contributor_library`: holding library/collection →
state (Allen County PL → IN, Boston PL → MA, Library of Virginia → VA, NC Digital Heritage Center/UNC → NC,
Nappanee PL → IN, Jervis PL → NY, Fogler Library → ME, Indiana State Library → IN); such rows also carry
`notes=state_from_holding_library` (2,050 rows; Allen County holds out-of-state books too, so treat these as weak).
Hit rates: subject 43.6%, description 20.8% (almost all from the 14k `classmates-yearbook-*` items, whose description
reads "yearbook of X High School in Town, ST"), publisher 6.4%, title 2.5%, contributor_library 2.3%, creator 1.8%,
contributor 1.2%, coverage 1.2%, none 20.3%. Parsed state: 79.7% of all rows, 86.3% of yearbooks, 92.4% of
non-college yearbooks. Rows with no state that mention a Canadian province or a foreign country get
`notes=non_us?:<place>` (1,737 rows; e.g. Ontario/Alberta school yearbooks in `yearbooks`).

**Town**: from the state match (LC subdivision, "(Town, Abbr.)", "Town, State") or the part of `coverage` before
the comma. 53% of rows, 78% of non-college yearbooks. `county` is left blank.

**School**: first match in creator, title, publisher, subject of up to six capitalised words ending in High School /
Junior High / Academy / Seminary / College / University / Institute / Normal School / School etc. 75% of rows,
96% of non-college yearbooks. Noisy (e.g. "Irving Literary Society of Sanford High School").

**Level**: on title+creator+publisher+school, then also subjects, then collection names: junior high
(junior high, jr. high, intermediate, middle school) → `junior_high`; high school (high school, senior high, H.S.,
"XHS", "<Name> High", Academy (not military/naval), free academy, secondary school, class of 19xx, senior class)
→ `high_school`; elementary/grammar/grade/primary school → `elementary`; college, university, seminary, normal
school/college, institute, polytechnic, teachers college, nursing/medical/law school, conservatory,
military/naval academy, textile school, "College yearbooks" → `college`; else `unknown`. Rural NC/IN
"X Township School"/"X Training School" (grades 1–12) stay `unknown`.

**doc_type** (non-yearbooks are flagged, not dropped): title keywords → `commencement_program`, `catalog`
(catalogue, bulletin, register, annual announcement, course of study, handbook), `newspaper` (also from
newspaper subjects), `annual_report` (annual/biennial/town/school report, superintendent, school committee),
`proceedings` (minutes, annual meeting/session, proceedings, teachers' association), `directory`,
`literary_magazine` (monthly, quarterly, magazine, "devoted to", vol./no.), `military_unit_book`. Otherwise
`reference_yearbook` (statistical/church/society/club yearbooks, `pub_*` periodical collections, no school context);
`yearbook` when there is a yearbook signal (yearbook/annual in title or subject, or "class book"/"senior class"/
"class of" with a class year in the title, or membership of a yearbook collection) together with school context
(level known, or school/class/senior/students/graduate words) or a yearbook collection; `yearbook_uncertain` with
only one of those signals; else `other`.
Counts: yearbook 56,279; other 9,166; annual_report 5,733; yearbook_uncertain 5,043; newspaper 3,981; catalog 3,278;
reference_yearbook 2,509; proceedings 1,306; directory 1,121; commencement_program 490; literary_magazine 458;
military_unit_book 90.

**page_count**: `imagecount` from search (67.9% of rows; 59% of yearbooks, 48% of non-college yearbooks). It is
missing for PDF uploads, including all `classmates-yearbook-*` items, so 24k+ yearbook rows lack it (well over the
3,000 limit for per-item lookups); left blank. Median for yearbooks with a count: 106 pages.

**Caveats.** The `classmates-yearbook-*` items (14,457; collection `yearbook-archive`, uploaded 2025 by an
anonymous account as "catalogue all yearbooks scanned on classmates.com") are mostly 1940s–50s books scanned by a
commercial site; their status may change. The 1960 rows are kept (`year <= 1960`). `collection:yearbooks` also holds
some non-yearbooks (Lowell Textile School newspaper, scrapbooks, 1840s–1870s *Southern Planter* issues): these fall
to `newspaper`/`literary_magazine`/`yearbook_uncertain`.

## KCHistory.org (Kansas City Public Library, Missouri Valley Special Collections) — `kchistory.csv`

Script: `scripts/yearbooks/inventory/kchistory_inventory.py` (rerunnable; parses from cache).

**Platform.** KCHistory runs on AM Digital's **Quartex** platform (not CONTENTdm or Islandora; no
dmQuery or IIIF search API). The yearbook collection is collection 63 ("Yearbooks"; Item Type facet
"Yearbook" = 1,166 records on 2026-12-13), linked from `/yearbooks` with one filter link per school.
The list page is empty HTML filled in by JavaScript from `frontend-api.quartexcollections.com`, which
requires a bearer token the page embeds. **We did not use that API** (using the page's embedded token
from a script was judged out of bounds); everything below uses ordinary public pages.

**Route used.**
1. `robots.txt` (allows everything except /login and /cms) points to `/sitemap.xml`, a sitemap index
   of 18 `sitemap_urls?type=DOCUMENT&skip=N&take=10000` files listing all ~173.6k document URLs.
   The URL slug is the title, and every yearbook title has the form
   `<School> Yearbook - <Annual name>` (e.g. `central-high-school-yearbook-the-centralian/…`), so we
   keep the 1,170 URLs whose slug contains `yearbook`.
2. Fetch each public detail page `/Documents/Detail/<slug>/<id>` once (1.2 s apart, cached gzipped).
   The HTML embeds the record as JSON in `parentInfo.allMetadata` (Title, Description, Item Type,
   Local Subject = school name, Subject, Date, Identifier such as `BarstowHS-1917`, rights) and the
   page list `var viewerItems = [...]` (one entry per scanned page image, with pixel sizes).
   The header `tag-group collections` gives the collection ("Yearbooks").
3. Keep records with Item Type "Yearbook" or collection "Yearbooks"; the rest (e.g. an Eastern Star
   roster, "Current Biography Yearbook", a 1955 principals' yearbook article) are logged as excluded.
   Result: 1,170 candidates → **1,166 yearbooks**, exactly the site's Item Type "Yearbook" facet
   count, so the slug filter misses nothing.

**Parsing.**
- `id` = Quartex document id; `url` = canonical detail URL; `title` as given (does not include year).
- `year`: the Date field (`field_6`), which is the class year (descriptions read "Yearbook for the
  1917 class of …"); a range "1923-1924" → 1924 (`date_field_range_end`); fallbacks: "class of YYYY"
  in the description, then the Identifier.
- `school` = Local Subject (`field_9`). `town`/`county`/`state` come from a hand-made school lookup
  in the script (`state_source=school_lookup`): Kansas City MO schools → Jackson Co. (KC MO spans
  Jackson/Clay/Platte; Clay/Platte used for Northland schools), Kansas City KS schools (Wyandotte,
  Sumner, Washington, Rosedale, Schlagle, Harmon) → Wyandotte Co., KS; Johnson Co. KS (Shawnee
  Mission, Olathe, Miege); a few outside the metro (St. Joseph, Marshall, Lawrence, Manhattan,
  St. Louis CBC). "Kansas City High School" is Kansas City, KS (its Local Subject also lists
  "Kansas City, Kansas Public Schools"); "Saint Mary's High School" town not determined. The lookup
  tries every Local Subject value (some records list the district first).
- `level`: all schools are high schools (incl. private K-12 schools whose annual is senior-class);
  R. T. Coles flagged for checking.
- `page_count` = number of image entries in `viewerItems`; 2 records are a single PDF with no page
  images (Centralian 1924, Gleam 1904): page_count left blank and noted.
- IA mirror check: one IA advancedsearch per annual name (`title:("<annual>") AND mediatype:texts AND
  (Kansas OR Missouri OR "Kansas City")`); same-year hits are written to `notes` as
  "possible IA copy: <identifier>". These are leads for dedupe, not verified matches.

- Results (2026-12-13): 1,166 yearbooks, all high_school, 1,118 MO / 48 KS, class years 1898–2019,
  207,694 pages. Class years 1910–1945: 291 yearbooks (280 MO, 11 KS), 45,967 pages; mostly Kansas
  City MO public high schools (Central, Manual, Westport 36 each; Northeast 31; Lincoln 27; Southwest,
  East, Paseo, Southeast) and William Chrisman (Independence, 32). 70 rows (25 in 1910–1945) have a
  same-year IA lead, e.g. `centralian00cent`, `LHSAnnual1909`.

## Newark Public Library yearbooks — `newark_pl.csv`

Script: `scripts/yearbooks/inventory/newark_inventory.py` (rerunnable; parses from cache).

**Route.** `npl.org/yearbooks/` ("Newark High School Yearbooks": "over 1000 yearbooks including all the
public high school yearbooks owned by Newark Library, Essex County & the Newark Public Schools, as
well as a small number of elementary, middle, Catholic and private yearbooks") has no listing of its
own; its link goes to the **Internet Archive collection `newarkyearbooks`** ("Newark and Essex County
Yearbooks", uploader NPL staff, parent collections `newarkpubliclibrary`, `americana`). So the
NPL set is entirely IA-hosted: every row's `notes` says so, and these items will also appear in the IA
inventory (dedupe on IA identifier = our `id`).

1. IA scrape API `services/search/v1/scrape?q=collection:newarkyearbooks` (identifier, title, creator,
   subject, date, year, imagecount, …) — 1,230 items on 2026-12-13.
2. Most items are PDF uploads with no `imagecount` in search. For those we fetch
   `archive.org/metadata/<id>` and then the tiny OCR derivative `<name>_hocr_pageindex.json.gz`
   (one entry per page) to get `page_count` (noted "page_count from hocr_pageindex").
   Result: 194 page counts from `imagecount`, 1,036 from the page index; none missing.
   Rate limit ≥1 s; all responses cached. IA is slow (~3 s per request), so a cold run takes
   about 1.5 h.

**Parsing.**
- `school` = IA `creator` (school name, sometimes misspelled as uploaded, e.g. "Malcom X Shabazz",
  "Souih Side"); if absent, the first subject that looks like a school.
- `town`: an IA subject that is exactly a town name (subjects are `[<town>, <school>, "Yearbooks"]`),
  else a town name in creator/title; `county` Essex for Essex County towns; `state` NJ for all
  (`state_source` = collection scope).
- `year`: from the title (titles carry the class, e.g. "East Side High School Yearbook 1939-06",
  "Athenaeum - Barringer Jan 1945"; Newark schools graduated January and June classes, so a school can
  have two books per year: mid-year editions are noted); "1923-1924"-style ranges → end year; fallback
  IA `year`/`date`.
- `level`: regex on school/title (junior high/middle → junior_high; college/university/normal school →
  college; high/academy/prep/vocational/tech → high_school; other "… School" → elementary, which in
  Newark means K-8 grammar schools) plus a hand-checked override table in the script for misleading
  names (Newark State Normal School, Fawcett School of Industrial Arts, Newark Technical School, etc.).
- `doc_type`: `yearbook`; `school_magazine` for the 38 monthly Barringer *Acropolis* issues
  (1916–1922) that NPL put in the collection; `yearbook_compilation` for 3 bound multi-year
  "Newark High School Yearbook" volumes (1876–1900; year = first year, noted).
- Results (2026-12-13): 1,230 items (1,111 high_school, 51 elementary, 35 junior_high, 31 college,
  2 unknown); 154,091 pages. Graduation years 1910–1945: 278 items, of which 222 are high-school
  yearbooks (20,814 pages). All are in Newark except Bloomfield Tech (34), Irvington Tech (5) and
  Rutgers New Brunswick (3); 10 rows have no town in the metadata.

## Portal to Texas History — `raw/texas_portal.csv`

Script: `scripts/yearbooks/inventory/texas_portal_inventory.py` (`harvest`, `build`; cache
`/home/user/yb_cache/texas_portal/`).

**Access (tested 2026-12-13).** The Portal's search and browse pages (`/search/?…fq=dc_type:text_yearbook`,
`/explore/…`) redirect to `/dam/`, an ALTCHA proof-of-work bot challenge; not used, not circumvented. The OAI-PMH
endpoint `https://texashistory.unt.edu/oai/` is open, but its sets are only `partner:*`, `collection:*` and
`access_rights:*` (no set by resource type), so the script harvests the whole repository with
`ListRecords&metadataPrefix=oai_dc` (1000 records/page, 1.2 s between requests, gzipped raw pages + resumption-token
state cached, resumable): 2,465 pages, 2,464,384 records, ~2 h 50 min. Kept: records with `<dc:type>Yearbook</dc:type>`
(UNTL resourceType `text_yearbook`): **1,718**. Partner and collection come from the header setSpecs, named by
`ListSets`. A scan of the cache for "yearbook" in title/subject of other types found 839 photographs (mostly of
yearbook pages or class photos), ~60 texts/books (club/church/association year books, WASP and Avenger Field books,
West Texas Historical Association Year Book, one "[Norman High School Yearbook, 1936]"); these are not in the CSV.

**Fields.**
- town/county/state: `dc:coverage` "United States - Texas - X County - Town" (`state_source=coverage`); town 85.1%,
  county 89.2% (some coverage names a county only); fallback town from "(Town, Tex.)" in the creator (1 row); county
  from GNIS when coverage lacks it. One row is California coverage (`non_texas_coverage`).
- school: first `dc:creator`/`dc:publisher` that looks like an institution (school/college/academy/ISD/…); else
  "Yearbook of X" in the title; else the first creator (`school_from_creator_first`, 40) .
- year: graduation year = end of the `dc:coverage` date range ("2009/2010" → 2010; 1,599 rows), else a single coverage
  year (88), `dc:date` (19), none 12. The Portal's titles ("…, Yearbook of X High School, 1936") agree.
- page_count: "155 p." in `dc:format`/description; 72.5% present (1,246 rows, 245,900 pages, mean 197). Non-college:
  520 of 722 rows have it, 94,863 pages; for the rest use the mean of the same level/decade (or the IIIF manifest
  `…/ark:/67531/<id>/manifest/`, one request per book, not fetched).
- contributor: partner name (51 partners); collection: collection names.
- level: as DigitalNC (college keyword in the school name, incl. institute/normal; junior high/junior school/middle
  school; "high school"/"High schools" subject; elementary). Counts: college 996, high_school 655, unknown 48,
  junior_high 19. `doc_type`: yearbook 1,673; military_training_yearbook 39 (WWII army air fields, Avenger Field
  WASP classes, flying schools); organization_yearbook 6 (clubs, missionary society, fire department).
- Non-college rows by decade: 1900s 4, 1910s 21, 1920s 45, 1930s 28, 1940s 85, 1950s 112, 1960s 116, 1970s 74,
  1980s 75, 1990s 65, 2000s 48, 2010s+ 37, no year 12. Non-college `doc_type=yearbook` 1910–1945: 115 (113 high
  school), 67 with page counts (7,900 pages, mean 118). The Portal's yearbooks are mainly college runs (Abilene
  Christian, Hardin-Simmons, McMurry, Austin College, Daniel Baker) and a few public-library high-school runs
  (Denton, Port Arthur, Mineral Wells, Baytown, Abilene).
