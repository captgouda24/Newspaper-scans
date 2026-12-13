# Exact first-railroad dates for the rail-window towns (2026-12-13)

Branch `claude/rail-dates`, merged to main 2026-12-13 (section 6: what shipped). Follows `notes/rail_event_2026-12-13.md` and `notes/rail_window.md`: the
event study and the queue's rail window use Atack GIS brackets (4–8 years wide in the 1870s–80s; true year inside the
bracket ~70% of the time against Wikipedia). This note finds a source for exact opening dates (year, mostly month and
day), pilots it on 23 window towns, and designs the full extraction.

## Short version

- **Nothing in the project has Poor's Manual or any railroad-opening source yet.** Searched: `git log --all` and
  `data/MANIFEST.md` on all 141 remote branches, `notes/`, the HF datasets of `captgouda24` (11 datasets; only
  `rail_event` build files and Atack-based tables mention rail). What exists: Atack/Donaldson–Hornbeck brackets
  (`data/national/town_rail_arrival.csv.gz`, branch `claude/rail-arrival`), 110 hand-read Wikipedia years
  (`output/rail_arrival/`), and a 1908 Georgia freight tariff (`claude/freight-rates`). `notes/infrastructure_sources.md`
  mentioned Poor's 1901–1924 on HathiTrust but nothing was downloaded.
- **Best source: Poor's Manual of the Railroads, via the Internet Archive.** 26 editions 1869–1903 are on IA with OCR
  (`_djvu.txt`, hOCR search text + page index) and page images, served to scripts without any challenge (archive.org
  robots.txt only disallows `/control/` and `/report/`). HathiTrust has the full run 1868–1924 in full view (87 volumes,
  record 000636903), but **babel.hathitrust.org answers every scripted request, even `robots.txt`, with a Cloudflare
  challenge**, so it cannot be used in bulk without a HathiTrust dataset request. Editions missing on IA: 1868, 1870–72,
  1875, 1879, 1883, 1886, 1888, 1890, 1904–24 (`data/rail_dates/poors_editions.csv`).
- **Poor's gives opening dates by segment**, usually to the day: "Road opened to Jacobsburg in October, 1878, and to
  Woodsfield November 27, 1879"; "opened from Topeka to Emporia, 62 miles, August 1, 1870"; big systems print tables
  ("the additions made to the system ... 1878 to 1886": termini, miles, date of opening, CB&Q 1887 p. 392).
- **Pilot (23 window towns, 15 of them both-sided): 19 dated from Poor's (83%), 11 to the month or day.** Against
  Atack: 13 inside the bracket (68%, the same ~70% as the Wikipedia check), 3 exactly at the bracket's lower year
  (map lag), 2 before the bracket (Stillwater MN 1870 vs (1872,1877]; Paw Paw MI 1867 vs (1868,1872]) and 1 after
  (Woodsfield OH: opened Nov 27, 1879, Atack (1868,1872]). Against Wikipedia (8 towns with both): same year 6,
  1 year apart 2 (Knoxville IA, Emporia KS: Poor's search found a different road than Wikipedia's).
- **It matters for the event study**: under the main timing (years before `rail_lo` = before, after `rail_hi` = after),
  3 of the 15 both-sided pilot towns have misclassified years: Stillwater (1871 counted "before", had rail since Dec
  1870), Paw Paw (1868 counted "before", rail since 1867), Woodsfield (1873–79 counted "after", no rail until Nov 1879).
- **Recommended extraction**: a per-town queue task (`rail_town`, 679 tasks, ~$25 at queue rates) fed by an automatic
  OCR search of all IA editions, plus a small segment task (~300 pages) on the Railroad Gazette's annual "Record of New
  Railroad Construction" and Poor's construction tables for towns that are never named. A full LLM pass over Poor's
  is not needed (numbers below).

## 1. What the project already has

| item | where | what |
|---|---|---|
| Atack 1826–1911 + DH 1920 brackets per GNIS place | `data/national/town_rail_arrival.csv.gz` (branch `claude/rail-arrival`) | (lower, upper] map-year brackets, 2 km |
| Wikipedia years, 110 towns | `output/rail_arrival/pilot_wiki_years.csv`, `validation_handcoded.csv` | hand-read, 34 replace Atack in the event study |
| Rail window papers | `data/markets/rail_window_papers.csv` | 4,089 papers, `rail_lo/rail_hi` |
| Window towns (this branch) | `data/rail_dates/window_towns.csv` | the 679 towns with a window issue in the queue index (2,408,403 rows, `~/.newspaper-queue` 4cd9b491b6), `both_sided` = 221 |
| Poor's / Railroad Gazette / commission reports | none | — |

## 2. Sources and machine access

| source | coverage | access for scripts | format for dating towns |
|---|---|---|---|
| **Poor's Manual of the Railroads** (annual from 1868) | IA: 26 editions 1869–1903 (University of Toronto scans `poorsmanualofrai<vol>newyuoft`, plus 1869, 1873, 1889, 1900 Google/other); HathiTrust: all editions 1868–1924 full view | IA: OCR text (`_djvu.txt` 3–9 MB, `_hocr_searchtext.txt.gz` + `_hocr_pageindex.json.gz` for page lookup), page images `https://archive.org/download/<id>/page/n<leaf>.jpg` (2000×3300 px, legible), no challenge. HathiTrust: catalog API works; page/text server behind Cloudflare challenge (not used) | One entry per company: "Line of Road" (termini, miles), "History" with charter and opening dates by segment; tables of extensions with dates for big systems; 1884–85 editions also print the year's construction by state (company, from, to, miles: 1884 ed. pp. xc–xcvi) |
| **Poor, History of the Railroads and Canals of the US** (1860) | IA `historyrailroad00poorgoog` (+ `01`) | same as above | Opening dates of pre-1860 roads (the 1830s–50s window towns) |
| **Railroad Gazette** (weekly) | IA `sim_railway-age_YYYY-MM-DD_*`: 5,111 issues 1870–1976; January–February issues present for every year 1871–1925 (8–9 per year) | OCR + images, no challenge | **Annual "Record of New Railroad Construction"** (by state: company, from A to B, miles, gauge; e.g. 16 Jan 1880 for 1879), plus weekly "track laid" notes with dates |
| ICC *Statistics of Railways* (1888+) | IA (several Google scans) | open | Mileage by state and company; no stations or dates. Not useful for towns |
| State railroad commissioner reports | IA: scattered (MA, NH, WI 1882, Dakota 1886, MO, KY, MT, NC); Iowa/Kansas/Nebraska/Ohio/Michigan/Illinois runs not found in a title search | open where present | Some list stations and mileage opened during the year; too uneven to be the main source |
| USGS/Gannett gazetteers | IA: a few states (MD, DE, CO, UT, VA, TX) | open | No railroad dates |
| County histories | many on IA/HathiTrust | open (IA) | Good for single towns, no common format; a fallback for misses |

## 3. Pilot (`data/rail_dates/pilot_poors.csv`)

Method: OCR search of the 26 IA editions for the town name near an opening verb and a year
(`scripts/rail_dates/poors_search.py town`), then the road's entry read on the page image (18 pages read by eye;
images on HF `rail_sources/poors/`). Towns: 8 with Wikipedia years, 15 both-sided window towns, 1870s–80s (the IA
editions start in 1869).

| town | Atack (lower, upper] | Wikipedia | Poor's | vs Atack |
|---|---|---|---|---|
| Toledo IA | (1872, 1877] | | 1 Jan 1872 (Toledo & North-Western, Tama–Toledo) | at lower year |
| Tipton IA | (1868, 1872] | | 1872 (Stanwood & Tipton) | inside |
| Knoxville IA | (1872, 1877] | 1875 | 1876 (Rock Island, Oskaloosa branch) | inside |
| Audubon IA | (1877, 1881] | Dec 1878 | 1878 (Rock Island Audubon branch) | inside |
| Medicine Lodge KS | (1881, 1889] | | 11 Jan 1886 (Southern Kansas, Attica–Medicine Lodge) | inside |
| Emporia KS | (1868, 1872] | 1869 | 1 Aug 1870 (AT&SF Topeka–Emporia) | inside |
| Alpena MI | (1881, 1889] | 1886 | 1886 (Detroit, Bay City & Alpena) | inside |
| Paw Paw MI | (1868, 1872] | | Sept 1867 (Paw Paw RR, Lawton–Paw Paw) | before |
| Stillwater MN | (1872, 1877] | | 9 Dec 1870 (Stillwater & St. Paul) | before |
| Red Cloud NE | (1877, 1881] | | 1878 (Republican Valley, built 1877–78) | inside |
| Valentine NE | (1881, 1889] | Apr 1883 | 1882/83 (FE&MV: Long Pine in 1882 ed., Valentine in 1884 ed.) | inside |
| O'Neill NE | (1881, 1889] | | 1881/82 (on FE&MV Neligh–Long Pine extension) | at lower year |
| Gordon NE | (1881, 1889] | 1885 | FY Jun 1885–May 1886 (on FE&MV Valentine–Chadron) | inside |
| Dannebrog NE | (1881, 1889] | 1886 | 30 May 1886 (on UP Loup City branch) | inside |
| McCook NE | (1881, 1889] | 1882 | 30 Aug 1882 (on CB&Q Culbertson–Nebraska line) | inside |
| Woodsfield OH | (1868, 1872] | | 27 Nov 1879 (Bellaire & Southwestern, 3 ft) | after |
| St. Clairsville OH | (1877, 1881] | | Apr 1877 (Bellaire & St. Clairsville) | at lower year |
| Lancaster WI | (1877, 1881] | | close of 1878 (Woodman–Lancaster) | inside |
| Ellsworth ME | (1881, 1889] | | 23 Jun 1884 (Maine Shore Line; track laid 1883) | inside |
| Decorah IA, Dallas TX, Colby KS, Mountain Home ID | | | not found by the OCR search | — |

**Accuracy and what it shows**
- 19/23 dated; 8 to the day, 3 to the month, 8 to a year or fiscal year.
- 13/19 inside the Atack bracket, 16/19 allowing the lower year, 3 outside by 1–7+ years. Atack's errors go both
  ways: map lag (true year = lower year: Toledo, St. Clairsville, O'Neill; or 1–2 years before: Paw Paw, Stillwater)
  and early lines (Woodsfield: Atack shows a line by 1872, 738 m from the town; Poor's shows the company was only
  chartered in 1875).
- Wikipedia agreement where both exist: 6/8 same year. The two differences are a different road (Emporia: Poor's
  search surfaced the AT&SF of 1870; Wikipedia's 1869 is probably the Katy's Neosho branch) and 1875 vs 1876 at
  Knoxville. Lesson: the first date is the minimum over **all** roads through the town, so the task must list every road.
- 4 towns (Gordon, Dannebrog, McCook, O'Neill) are never named: they lie on a segment whose termini are named.
  Their dates come from segment matching, which is why the design has a segment step.
- Misses come from (i) OCR noise (1873 edition; "la." for "Ia."), (ii) editions not on IA (1883, 1886, 1888, 1890:
  exactly the 1880s Plains boom), (iii) towns inside long segments without a dated history.
- Small sample: 19 towns, picked where the IA editions cover the bracket. Expect lower recall for the 169 window towns
  whose bracket ends before 1869 (use Poor's 1860 *History* and the 1869 edition's histories) and for 1904–1922 (editions only on HathiTrust).

## 4. Extraction design

### (a) Queue task `rail_town` (recommended)

One task per window town (679; both-sided 221 first, then by bracket width). The feeder prepares each task
automatically: OCR search of all IA Poor's editions from (rail_lo − 3) to (rail_hi + 4) for the town name (and county
seat, and "<town>, <state abbrev>") near an opening verb and a year; plus every Railroad Gazette annual construction
record in the same years that names the town; keep the ≤ 8 best pages; crop each to the matching paragraph (hOCR word
boxes) and attach the crop image and its OCR text.

Reader instructions (short):
1. Read each crop. Record every statement that a railroad (or a segment of one) was opened, completed, built or
   "track laid" to, from or through this town.
2. One output row per road: `road` (as printed), `from`, `to` (segment termini as printed), `town_named` (yes/no),
   `event` (opened / completed / track laid / built / extended), `date` (YYYY, YYYY-MM or YYYY-MM-DD; a range
   "1877-78" as `1877/1878`), `quote` (exact words, ≤ 30), `edition`, `page_leaf`.
3. Prefer "opened" over "completed" over "built"; keep "track laid" (Railroad Gazette) separately: traffic can start
   months later (Ellsworth: track 1883, opened June 1884).
4. If no crop says when a railroad reached the town, answer `none_found` (do not guess from a bracket or memory).
5. Ignore street railways, projected or graded-only lines ("graded to Woodsfield"), directors' addresses.

Output schema (JSON per task): `{"town_key", "gnis_id", "rows": [{road, from, to, town_named, event, date, quote,
edition, ia_identifier, page_leaf}], "none_found": bool}`. The town's first date = the earliest `opened`/`completed`
date over rows; disagreements between editions (Paw Paw: Sept 1867, Oct 1867, 1868) are resolved by the earliest
edition after the event.

Cost: a task is 3–8 small crops, about a newspaper page of reading; at the queue's measured ~$0.02–0.05 per task,
**679 tasks ≈ $15–35**. Expected yield from the pilot: ~80% of towns dated, ~half to the day.

### (b) Segment task `rail_segment` (for towns never named; ~300 pages)

One task per page of the Railroad Gazette annual "Record of New Railroad Construction" (January issues, 1872–1916,
~4–8 pages a year ≈ 250 pages) and of Poor's construction/extension tables (1884–85 state lists; system tables like
CB&Q 1887 p. 392). Output one row per segment: `state, road, from, to, miles, gauge, date_or_year, event`. Cost
≈ 300 × $0.05 ≈ $15.

### (c) GPU/OCR + LLM over all of Poor's (not recommended now)

No OCR is needed for the 26 IA editions (IA's OCR is usable; the misses above are search misses, not unreadable
pages). The 26 editions have 38,938 pages (177 M characters ≈ 45 M tokens); 12,063 pages contain "opened /
completed / extended ... 18xx". An LLM pass over those pages extracting (road, segment, date) would be ~15 M input
tokens per pass, or ~12,000 queue tasks (~$240): ten times (a) for little gain over a targeted per-town search,
since most window towns are named in their road's history. Revisit only if (a)+(b) leave many towns undated.

### Matching: segment → towns → first date

1. Geocode segment termini by name + state in GNIS (`data/national/gazetteer_gnis_us.csv.gz`, variants file for old
   names; "Junction", "State line" resolved from the road's other termini).
2. Town T lies on segment (A, B, date d) if T is within 2 km of an Atack line whose first-appearance bracket contains
   d (or within 1 year of its lower end, for map lag), and d(A,T) + d(T,B) ≤ 1.15·d(A,B) + 3 km.
3. T's first date = min over direct statements (a) and matched segments (b). Keep the source of each.
4. Validate on the 110 Wikipedia towns (`output/rail_arrival/`) and this pilot: share within ±1 year, and how often it
   moves a town across the event-study's before/after split. Flag towns where Poor's and Atack disagree by > 2 years
   for a second read (Woodsfield-type errors).
5. Write `rail_first_date` (and precision) to `rail_window_papers.csv` / the build's `papers` table, replacing the
   Atack bracket where found; keep the bracket where not.

## 5. What is needed to run it

- A feeder script (~200 lines, from `poors_search.py`): fetch OCR for 26 Poor's editions (65 MB, done in 15 min
  here) and the Railroad Gazette January issues 1872–1916 (~400 items × ~0.3 MB text); build the 679 town tasks with
  crops (images at `archive.org/download/<id>/page/n<leaf>.jpg`, cropped with hOCR boxes, staged to HF
  `rail_sources/`).
- A queue task type and prompt (`work/types/rail_town.md`), the JSON schema above, a validator (dates parse, quote
  present on the page OCR), and the matching script. This changes `scripts/` (restarts volunteer machines) and needs
  the owner's go-ahead.
- For 1904–1922 towns (81 window towns with `rail_hi` > 1903) and the missing 1880s editions: a HathiTrust dataset
  request (public-domain volumes), or the Railroad Gazette records alone.
- In-session alternative without the queue: this pilot's pace (~20 towns in a few hours of OCR search + page reading)
  would take a few sessions for the 221 both-sided towns.

## 6. Shipped (2026-12-13)

**Tasks.** `scripts/rail_dates/build_tasks.py` builds them from the IA OCR (`rail_sources.py` fetches it, paced one
request start per second, the project's User-Agent; no HathiTrust):
- `rail_town` (`RT_<town_key>`, prompt `work/types/rail_town.md`): one per window town; the 221 both-sided towns
  first (tasks.csv priority 1, the rest 2). Each holds up to 8 crops (≤ 3 per page, ≤ 2 pages per edition) of Poor's
  paragraphs where the OCR search scored the town's name (and its St./Ft./Mt. forms and GNIS variants) near an
  opening verb, a year near the bracket and the state; names shared with other states need the state nearby;
  officers' addresses and "Toledo, Peoria and Western"-type company names score down. Editions searched: rail_lo − 3
  to rail_hi + 10, the 1860 History for brackets starting by 1860, the first three editions for brackets ending
  before 1870. Towns with no candidate page get no task.
- `rail_segment` (`RS_<ident>_n<leaf>`, `work/types/rail_segment.md`): pages of the Railroad Gazette's annual
  construction record (issues Dec 15 – Feb, 1871–1917, found by the record's heading and its "to ... N miles" rows)
  and Poor's construction tables, each cut into column strips ≤ 2,000 px high.
- Images: `rail_sources/rail_town/<town_key>/NN.jpg` and `rail_sources/rail_segment/<page_key>/NN.jpg` on HF
  `captgouda24/newspaper-ads-data` (public domain scans).
- Railroad Gazette hOCR is unusable for crops (overlapping columns, doubled words), so town crops come from Poor's
  only (`GAZETTE_IN_TOWNS = False`); the Gazette enters through `rail_segment`.
- Two IA traps, both handled in `rail_sources.py`: (1) `/page/n<leaf>.jpg` uses the viewer's page numbers, which skip
  hidden leaves, so for some items (the 1873 Poor's) it is the next page: page scans are taken from the item's
  `_jp2.zip` by leaf order instead. (2) For about a third of the Poor's items archive.org streams `_hocr.html` without a length
  and ignores Range: those files are fetched once (80–280 MB) and sliced.

**Reading.** Claude engine only. The feeder (`scripts/markets/feeder.py`) claims rail tasks in a separate small claim
in its claim rounds: at most `RAIL_BATCH` = 3 per claim, at most once per `RAIL_EVERY` = 600 s, only while the
machine holds fewer than `RAIL_HELD` = 4 unread ones, never in solo mode; a type with no open work is not asked for
again for an hour. Prepared rail tasks go to the front of the ready list, so they are read before the next market
issue. That is "ahead of market_local" with a cap: at most ~3 tasks per 10 minutes per machine (each 2–4 minutes of
reading), so market_local, and the Nebraska portal issues inside it, keep nearly all the reading time.
`single_reader.py` reads a task with one Sonnet call (all crops in one message), retries once on a failed check, and
`feeder.py finish` validates it (`rail_tasks.validate`) and submits it.

**Rules added after the validation readings.** `reaches_town` (true only if the date is when the line reached this
town): "Line of Road: Fremont to Valentine, 269 miles ... road opened in Aug., 1871" dated Valentine 1871 (it was
1883); matching skips rows with `reaches_town: false`. And `use` in `town_rail_dates.csv`: a date after the Atack
bracket is most often a later road whose first one is not in the crops (Alpena 1893 vs 1886, Oskaloosa 1876 vs 1864,
Youngstown 1873 vs 1856), sometimes an Atack error (Woodsfield 1879): such rows are kept with `use = 0`, and
`scripts/markets/rail_window.py` and `scripts/rail_event/prep.py` take only `use = 1` (exact date over the Wikipedia
year over the Atack bracket).

**Validation** (`data/rail_dates/validation.json`, readings in `validation_readings.jsonl.gz`): 121 towns with a
Wikipedia year or a pilot date (33 window towns, 88 others), built and read like queue tasks. Of the 121, 57 had a candidate page (23 of the 33 window towns)
(many validation towns got rail before 1869 or after 1903, outside the IA editions) and 25 got a date (12 to the
day, 5 to the month); 17 have `use = 1`. Window towns alone: 11 of the 33 dated (7 with `use = 1`), below the pilot's 19 of
23 by hand search: the automatic crops miss pages a person finds by following a road's name. Expect roughly a third
to a half of the window towns dated from `rail_town`; segments add some.
- Against the pilot (hand-read Poor's, 10 towns in common): 9 the same year; the miss is Alpena (the crops held only
  the 1893 Alpena and Northern, not the 1886 Detroit, Bay City and Alpena). With `use = 1`: 7 of 7.
- Against Wikipedia (17 towns): 4 the same year, 8 within one year, 10 later here. With `use = 1`: 10 towns, 3 the
  same year, 6 within one year. The later ones are mostly first roads before 1869 (Youngstown 1856, Oskaloosa and
  Lawrence 1864, Hearne 1868) that the post-1869 editions describe only as part of a later system; Emporia 1870 vs
  1869 is the pilot's known case (Wikipedia names a different road).
- So: inside Poor's coverage (first road 1869–1903) the dates match a hand reading; outside it the town's earliest
  date found is an upper bound, which `use = 0` keeps out of the event study when Atack says the line came earlier.

**What remains.**
- Queue results: `python3 scripts/rail_dates/match_segments.py --git-ref origin/queue-state --results
  data/rail_dates/validation_readings.jsonl.gz` rewrites `town_rail_dates.csv` and `validation.json` once the
  tasks are read.
- Built: 679 town tasks, 427 with crops (168 of the 221 both-sided towns, 259 of the other 458; 2,064 crops, 299 MB
  on HF) and 52 segment pages (160 strips). The 252 towns with no candidate page are not queued; 69 of them have
  `rail_hi` > 1903 (only 12 of the 81 such towns got crops).
- Towns with `rail_hi` > 1903 (81 window towns) and the missing editions (1868, 1870–72, 1875, 1879, 1883, 1886,
  1888, 1890, 1904–24) need HathiTrust (a dataset request: its site answers scripts with a Cloudflare challenge) or the
  Railroad Gazette records alone.
- Big-system towns (McCook, Billings, Cadiz, Charles Town) are not named in their road's history: only segments can
  date them.
- Railroad Gazette town crops stay off until a column-aware OCR of the Gazette exists.
- The Gazette's annual construction record was found (by its heading and its "X to Y ... N miles" rows) only for
  1872–1886 (46 pages) plus 6 Poor's table pages (1885, 1899, 1903 editions): 52 `rail_segment` tasks, not the ~300
  planned. The 1887–1916 issues are on IA (11–14 a year, Dec 15 – Feb) but no page carries the record's heading in
  their OCR; finding it there (another title, a supplement, or the Railway Age's yearly table) is open.

## Files

- `data/rail_dates/pilot_poors.csv`: the 23 pilot towns (dates, quotes, edition, IA identifier, page leaf, HF image).
- `data/rail_dates/window_towns.csv`: 679 window towns, `both_sided`, Atack bracket, line distance.
- `data/rail_dates/poors_editions.csv`: every Poor's edition on HathiTrust (87) and IA (26) with identifiers and access.
- `scripts/rail_dates/poors_search.py`: fetch IA OCR, search towns / regex, download page images.
- HF `captgouda24/newspaper-ads-data` `rail_sources/poors/`: 20 page images read for the pilot (public domain).
- `scripts/rail_dates/rail_sources.py`, `build_tasks.py`, `rail_tasks.py`, `match_segments.py`: fetch, task build,
  prompt + validator, matching. Tests: `scripts/tests/test_rail_tasks.py`.
- `data/rail_dates/town_rail_dates.csv`, `validation.json`, `validation_readings.jsonl.gz`: section 6.
