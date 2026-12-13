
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
