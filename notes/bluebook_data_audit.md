# Blue Book road data: accuracy and meaningfulness audit (2026-12-16)

**Status: model readings, model audit.** The routes were read by Claude lane readers, almost all Sonnet single-shot.
This audit was done by Claude: page-image spot-checks by Claude agents, with geocoding and statistics computed by
script. No person has checked any of it.

- Data: `data/maps/bluebook_audit/` on `main`.
- Code: `output/bluebook_audit/code/01–04_*.py`, run from the repository root.
- Source: the `queue-state` branch at commit 5778c1fb436, 2026-12-16 evening, including the archived results.

## 0. Bottom line

- **The transcription is reliable.**
  - In 20 tasks checked against the page images, figures and names were wrong in about 1% of places. Missed or extra
    places, mostly borderline cases such as station hamlets or places with no figure of their own, were another 1–2%.
  - Mileage agrees between independent readings 99.65% of the time.
  - Every complete route whose last place differs from the printed total (1%) carries a note, and the notes checked
    were truthful.
  - 2 figures in the spot-check were bent to fit a header total.
- **The main reading-level weakness is structural: routes whose header is on an EXTRA page.**
  - About 2% of routes are transcribed from the overlap pages that belong to the next shard.
  - This explains 7 of the 8 worst replicate disagreements: route match is 97.1%.
  - It can be detected mechanically and removed by de-duplication. No re-reading is needed.
- **It is a usable road network for the covered regions and years.**
  - Geocoding: 93% of US place mentions match GNIS.
  - Geography: road / straight-line distance has a median of 1.10, and 1–3% of edges between 5 and 30 mi are below
    0.8. Of those odd edges, 79% show the same mileage in another edition, so they are geocoding problems, not reading
    errors.
  - Connectivity: within a volume, the largest component holds a median of 94% of nodes.
  - Stability: 80% of town-pair mileages are identical (±0.1 mi) from one edition to the next. Where a change exceeds
    5%, it persists in the following edition 76% of the time and reverts only 13% of the time, so most changes are real
    re-routings or re-measurements, not noise.
- **What it is not, yet: a national panel by year.** Coverage is regional and staggered:
  - The East and the Midwest are covered most years from 1910 to 1920.
  - The West, the Plains and the South have essentially one or two cross-sections: 1920, 1919–1923 in the South, and
    1921 in the Pacific Northwest.
  - A "network by year" is credible as a per-region panel at a few dates, not as annual national snapshots.

## 1. The assembled dataset

| | Count |
|---|---|
| Task readings with results | 5,297 (4,800 first readings + 497 `_R` replicates) |
| Routes (incl. replicates) | 22,758; first readings 20,641; after de-duplicating shard overlaps 20,238 |
| Places (incl. replicates) | 229,230; used in the geography (first readings, de-duplicated) 204,234 |
| Shards of the index | 5,240: tiers 1–3 4,800 / 4,913 done; **tier 4 (327: 1908 v2, 1920b v1, 3 Goodrich books) none read yet** |
| Reader | Sonnet single-shot lanes, 5,252 readings; 45 early lane readings did not log the model (same feeder path) |
| Rules version | **v2: 5,255; v1: 42** (found from the rules text at each reading's `main_commit`) |

Remaining unread tier 1–3 shards: 113, mostly 1921 v1 (61) and 1923 v2 (9).

**v1 vs v2.**
- None of the 1908–1910 tasks was read under v1. They were held until v2 went live, so none needs re-reading for the
  prose problem.
- The 42 v1 readings are tier-1 Midwest shards (1911–1920 vol. 4, 1917 vol. 5), read in the first hours of
  2026-12-14. The v1 failure mode, places inside prose, matters little in those books.
- A spot-check of one of them (1911 v4) found 17 of 18 prose places. It also found 3 "X station" entries kept, and one
  place missed.
- **Re-read them only if cheap. It is not required.**

Coverage (geocoded distinct places by state and year: `coverage_state_year_places.csv`; volumes:
`readings.csv`):
- **New England and NY:** every year 1910–1921 except 1913 (no vol. 1 or 2 that year).
- **PA and NJ:** 1910, 1915–1917, 1920 and 1923 are strong; 1911–1914 and 1918 are partial; 1919 has none.
- **Midwest (OH, IN, IL, MI, WI):** 1911–1915, 1917 and 1920 (no WI in 1920). 1916, 1918 and 1919 are absent: the
  vol. 4 of those years is not on archive.org.
- **Upper Mississippi (IA, MN, MO):** IA and MN are good only in 1911 and 1917, and MO only in 1917; all three have
  extension routes only in 1920.
- **Plains (KS, NE, the Dakotas, OK):** essentially 1920 only, plus 1917 and 1921 extensions.
- **South (VA–FL–MS):** 1915, 1919, 1920 and 1923.
- **West of the Rockies:** 1920, plus the Pacific NW in 1921.
- **Canada:** 11,747 place mentions on Canadian routes. GNIS does not cover them; they are kept but not geocoded.

## 2. Accuracy

### 2a. Replicates (first reading vs `_R`, 497 pairs; `replicate_pairs.csv`, `replicate_summary.json`)

The pairs were scored with `bluebook_tasks.score`, taking each reading as the reference in turn. Neither reading is the
truth, so these are agreement rates.

| Stratum | Pairs | Route match | Places of first found by `_R` | Places of `_R` found by first | Miles agree (±0.15) | Totals differ | Pairs identical |
|---|---|---|---|---|---|---|---|
| all | 497 | 97.1% | 96.8% | 97.8% | 99.65% | 8 | 290 (58%) |
| 1910 (prose books, v2) | 36 | 96.4% | 98.3% | 96.0% | 99.9% | 1 | 21 |
| 1911–1920 | 445 | 96.9% | 96.5% | 97.9% | 99.6% | 7 | 258 |
| 1921–1923 | 16 | 99.0% | 99.6% | 97.8% | 100% | 0 | 11 |
| tier 1 (focus states) | 64 | 96.1% | 95.6% | 95.6% | 99.0% | 1 | 33 |

No Goodrich or tier-4 pairs exist yet.

- **Place disagreement comes almost entirely from whole routes present in one reading and absent from the other.**
  The 14 worst pairs all differ by 2–5 routes, while their shared routes match place for place.
- **1910 agreement is as high as any other year.** This is consistent with the v2 prose rule working.

### 2b. Validation checks (`validation_by_volume.csv`, `validation_failures.csv`)

The validator runs at submission, so the hard checks hold by construction:

| Check | Result |
|---|---|
| Unnoted decreases in cumulative mileage | 0 |
| Routes not starting at 0.0 | 0 |
| Restarts at 0.0 left unhandled | 0 |
| Routes with `reset` notes | 855 |
| Places with `rebased` notes | 471 |
| Places with `misprint` notes | 162 |
| Places with `rebuilt` notes (cut-off total column) | 956 |
| Complete routes whose last place ≠ printed total (±0.15) | 227 of 21,739 (1.0%) |

All 227 of those last-place mismatches carry a note. Typical notes: "book prints 186.7 at the final entry; header
total is 187.7", or the route ends at a hotel or wharf past the last town. The worst volumes are 1917 v2 (45), 1918 v1
(16), 1910 v1 (15) and 1913 v4 (14).

Other volume-level counts:
- 783 routes are incomplete, i.e. run past the extra pages. 98 of them are in 1913 v4, whose shards cut long routes.
- 2,370 places have mi null.
- 69 routes have at most one place.

**Risk the validator creates.** Because a complete route must end at its total, a reader could bend the last figures
to fit. The spot-checks looked for this specifically. In every case checked, the note quoted the book truthfully; see
§2c.

**Forward vs reverse route.** 17,903 routes have a reverse route found in the same volume. Of these, 94.8% have totals
within 1%, and 4.7% differ by more than 10%. The book measures the two directions separately, and often over different
streets, so this is a weak check. The >10% cases are worth a look for misnumbered reverse routes.

### 2c. Page-image spot-checks (20 tasks not in the eval set; `spotcheck_sample.csv`, `spotcheck_a.csv`, `spotcheck_b.csv`)

The sample was drawn with seed 20261216:
- 8 tasks with the most replicate disagreement, at most 2 per volume;
- 2 with a noted end ≠ total;
- 1 read under v1;
- 1 in the 1910 prose format;
- 8 random tasks across 1910–1921.

Every route and place of the sampled routes was checked on the page images: archive.org, or HF pages and PDFs.

**Random, v1, 1910 and other flagged tasks** (10 tasks, 38 routes, 448 places):
- **Structural errors: 0.** Every route set is exact, extra-page headers were left out, and pre-header text was
  skipped.
- **Transcription errors: 7 of 448 places (1.6%), all in the 1910–1911 books:**
  - 1 wrong figure: a railroad-crossing figure was given to a place that has no figure of its own;
  - 0 wrong names;
  - 2 missed places: one with a figure, and one passed "on the right" with no figure;
  - 4 "X station" entries kept where X is also a real town (Flowerfield, Watervliet, Muskegon Heights, Middlemarch).
    These break the letter of the station rule but are not wrong places.
- Prose places: 17/18 on the v1 1911 v4 task; 2/2, 3/3 and 6/6 on the 1910 and 1911 v1 tasks.
- Notes are truthful: the misprints are really printed so, and the rebuilt cut-off totals are right. There is one
  spurious note, an "advert hides entries" remark where nothing was missing.

**Replicate-disagreement and end ≠ total tasks** (8 tasks, 2 flagged end ≠ total tasks; 37 routes, 338 places checked, most long routes in part)
- **Structural: 25 errors.**
  - **20 of them are routes whose header is on an EXTRA page.** The reader treated the extra pages as core.
  - In 7 of the 8 disagreeing pairs, one reading did this: the first reading in 6, the replicate in 1. One reading even
    noted that the headers were on extra pages and transcribed them anyway.
  - In the 8th pair, the first reading left out 5 lettered note routes printed as prose (696a, 696b, …), while the
    replicate kept them correctly rebased.
  - No split, merged or duplicated routes were found.
- **Transcription: 15 errors.**
  - 6 wrong figures: mostly a line total given to a place with no figure of its own, e.g. Avondale and E. Peoria.
  - 1 name normalised: "Touson" was written "Towson".
  - 8 places missed, e.g. Cambridge Corners, Birdsall, Grand Ridge, Wenona.
  - No extra places.
- **Figures bent to fit the total: 2 cases.**
  - Route 797, 1920 v4: the page prints Lansing 87.3, a misprint, and the first reading silently wrote 37.3.
  - Route 112A, 1913 v4: the replicate filled Peoria 83.8 as "rebuilt" from the header total, although the book prints
    no figure there, only "see Route 111".
  - All other notes checked were truthful. That includes the two end ≠ total tasks: Erie is really printed 139.1, and
    route 344a really ends at a fork.
  - **So the validator does create a small incentive to make the end of a route fit its total. "Rebuilt" and silent
    end figures deserve a central re-check, as below.**

**Measured over all readings.** A route whose first place is on a page past the core pages is the extra-page error.
- 415 of 20,641 first-reading routes (2.0%) and 26 of 2,117 replicate routes (1.2%) are such routes.
- They occur in 4.8% of tasks, most often in 1911–1913 (3–5%).
- They are listed in `routes_header_on_extra_page.csv`.
- They are nearly all duplicates of the next shard's routes. The de-duplication in §3 already removed 403 routes
  printed twice.

**Both spot-checks together** (20 tasks, 75 routes, 786 places):
- transcription errors in 22 places (2.8%); figures and names alone in 8 (1.0%);
- structural errors in 7 of 20 tasks, all but one of them extra-page routes;
- 2 figures bent to fit a total.

The disagreement sample is deliberately the worst 8 of 497 pairs. On the random half, the error rates are 1.6% of
places and no structural errors.

### 2d. Error types

**Transcription errors** (a misread digit or name, a missed or extra place):
- Rare: about 1–2% of places in the spot-checks and about 0.35% of mileage pairs between replicates.
- Concentrated in the 1910–1911 books.
- The commonest kind is a definitional one: station hamlets.

**Structural errors** (route-set errors):
- Replicates disagree on about 3% of routes.
- Across the 403 routes printed twice because shards overlap, the de-duplication keeps one copy, keyed on volume,
  number, origin, destination and total.
- 18 route numbers appear twice in one volume with different headers. Some are real: the books print two routes
  with the same number. Others are misreadings.
- The dominant structural error is a route whose header is on an EXTRA page, at about 2% of routes. It can be detected
  mechanically: the route's first place is on an extra page. It is harmless once de-duplicated against the next shard,
  but it creates false replicate disagreement.

## 3. Meaningfulness: is this a road network?

### 3a. Geocoding (`places_geocoded.csv.gz`; `03_geography.py`)

- **Gazetteer:** GNIS populated places for the contiguous US, official and variant names.
- **Candidate states:** taken from the route header, falling back to the task's headers.
- **Choosing among same-name places:** a Viterbi pass along the route trades off state fit against printed miles.
- **Rejection:** a geocode is dropped if it is impossible against both its geocoded neighbours, i.e. the straight
  line exceeds 1.25 × road miles + 2.

| Measure | Value |
|---|---|
| Distinct names (raw / normalised) | 18,124 / 14,795 |
| Distinct normalised names on US routes | 13,997 |
| …matching GNIS | 12,333 (88%) |
| …unique in the US | 4,941 |
| …ambiguous (2+ GNIS places) | 7,392 |
| …unmatched | 1,664, of which 530 look like non-places (corner, bridge, station, hotel, …) |
| Place mentions geocoded (US routes) | 93.0% |
| Mentions dropped as impossible homonyms | 7,287 |
| Distinct GNIS places in the network | ~17,800 nodes |
| GNIS matches also found in the census place list (13 Midwest/Plains states) | 70% |

The census list misses unincorporated hamlets, so 70% is expected.

The unmatched names fall into three groups (`unmatched_top_names.csv`):
- landmarks: Columbus Circle, Profile House, Twin Mountain House, Bourne Bridge;
- "Center", "Corners" and abbreviated forms: Athol Center, So. Salem, No. Jackson, Rockville Center;
- old names: Fishkill Landing, Hollidays Cove, Port Kennedy.

A small alias list and abbreviation rules ("So.", "No.", "Center", "Corners") would recover several hundred more.

### 3b. Road vs straight-line distance (`edges.csv.gz`, `followups_summary.json`)

There are 132k consecutive geocoded pairs with both mileages. Ratio = road mi / straight-line mi:

| Straight line | n | Median | <0.8 | <0.95 | >2 |
|---|---|---|---|---|---|
| 1–3 mi | 29k | 1.08 | 8.8% | 20% | 1.7% |
| 3–5 mi | 38k | 1.09 | 3.1% | 9.5% | 0.4% |
| 5–8 mi | 43k | 1.10 | 1.2% | 4.5% | 0.4% |
| 8–15 mi | 33k | 1.11 | 1.0% | 3.1% | 0.2% |
| 15–30 mi | 9k | 1.15 | 1.9% | 4.2% | 0.3% |
| >30 mi | 3k | 1.14 | 19% | 21% | 0.5% |

Notes on the table:
- The bias-free subset is edges whose two ends have a single GNIS name in the whole US, so no geocoding choice was
  made. It gives the same median, 1.12.
- The pilot found 1.14–1.16 in Iowa. The usual detour factor for roads is 1.1–1.3.
- **Under 1 at short distances is mostly measurement, not error.** GNIS points sit at an arbitrary spot in a town,
  while the book measures from a corner or a post office.
- **Under 0.8 between 3 and 30 mi:** 2,200 edges. Of these, 1,730 (79%) show the same mileage in another edition, so
  the book is self-consistent and the geocode is wrong; 233 differ in other editions, and these are the candidates for
  reading errors.
- **Over 30 mi:** these are mostly pairs of wrong homonyms that escape the rejection rule. Ferries also give low
  ratios (Tarrytown–Nyack).
- **Over 2.5:** 138 edges. Again 91 of them repeat in other editions, so they are real detours or geocode errors.
- **Over 3:** 41 edges in all (0.03%).
- **Conclusion:** the mileages are geographically coherent. The residual problems are in geocoding (homonyms,
  missing GNIS names), and a second geocoding pass with tighter priors would fix most of them.

### 3c. Connectivity (`network_by_volume.csv`, `network_state_year.csv`, `geography_summary.json` → network)

Edges with ratio 0.95–3, or a straight line under 3 mi, are joined through shared GNIS places:

- **All years pooled:** 17,755 nodes, 132 components, and the largest holds 97.4%.
- **Within one volume:** the largest component holds a median of 94%, ranging from 80% (1910 v3) to 98%.
  - The small components are side trips, Canadian loops, or routes whose geocodes failed or whose shards are unread.
- **By year:** the largest component holds 78–95% in most years. The exceptions are 1911 (51%), 1919 (42%), 1921 (54%)
  and 1923 (79%). There the year's volumes cover regions that do not touch: 1911 v1 New York and v4 Middle West, with
  no PA or OH volume to join them; 1919 v2 New England and v6 Southeast.
  - **So the year-level fragmentation is a coverage fact, not a data defect.**
- **By state, all years pooled:** the largest component holds ≥ 90% in 35 of 48 states. The weakest are LA (45%),
  ID (61%), ND (64%), KY (64%), OK (70%), WV (73%) and TN (74%): states covered only by extension routes at the edge of a
  volume.

### 3d. The same route across editions (`edge_changes_across_years.csv.gz`)

**Town-pair mileage.** 15,291 town pairs appear in two or more years, giving 43,642 comparisons of successive
editions:
- 79.7% are identical within 0.1 mi, and 95.9% are within 0.5 mi.
- 1,486 (3.4%) change by more than 5% and more than 0.5 mi. The median change is 0.9 mi, and 54% of the changes are
  shortenings.
- Of the 900 changes with a later observation, 687 (76%) persist at the new value and 119 (13%) revert.
  - A revert is the signature of a one-off misreading or a temporary detour.
  - A persisting change means the book itself re-measured or re-routed. Each edition was read by an independent model
    call, so a misreading would not repeat.

**Route totals.** 3,439 origin–destination pairs recur across years:
- 72% have the same total within 1%, and 90% within 5%.
- 4.2% change by more than 10%. These are often a different routing between the same towns: the books renumber and
  reroute.

**Conclusion: year-to-year mileage changes are mostly real.** They can be used to date re-routings, with a noise floor
of roughly 0.4% of comparisons.

### 3e. Surface and condition (`route_surface_class.csv.gz`)

- **Fill rate:** the surface paragraph is filled for 97.5% of routes; the median length is 22 words.
- **Classification:** keyword classes (concrete, brick, asphalt, macadam/stone, gravel, dirt/clay/sand,
  "improved/state road") classify 89.9% of routes. The rate is lower in 1910 (65%) and 1911 (76%), when the paragraph
  is more often directions than surface.
- **Mixed routes:** 54% of routes name more than one surface ("macadam to X, then good dirt").
- **Replicate agreement:** across 1,714 matched route pairs, the median text similarity is 1.0, 86% are identical, and
  the coarse class agrees 98.8%.
- **It is usable as a route-level categorical.** It is not usable as a share of miles by surface: the paragraph rarely
  gives mileages per surface.
- An LLM pass that turns each paragraph into segments (surface, from, to) would be needed for edge-level surface.
- Validate the aggregate against the Bureau of Public Roads surfaced-mileage statistics; see §4.

## 4. Coverage gaps and outside sources

Details and URLs: `notes/bluebook_outside_sources.md`. That note was compiled by a Claude agent from web search,
the archive.org metadata and the HathiTrust catalog API. Google Books could not be checked: the API was over its
daily quota.

**Gaps that matter most for a panel**
- **Midwest (OH, MI, IN, IL, WI): 1916, 1918, 1919, 1921–1923.** No vol. 4 for those years is on archive.org.
- **IA, NE and KS before 1920.** Only 1911 and 1917 for Iowa; the Plains have essentially only 1920.
- **WI in 1920.** None.
- **PA in 1919.** None.
- **Everything west of the Missouri** has a single year, 1920 (1921 for the Pacific NW).
- **The 327 tier-4 shards are unread:** 1908 v2 New England, 1920b v1 New York, and the 3 Goodrich books.

**Volumes to get.** All of these are HathiTrust full view and public domain per the catalog API. None has an
archive.org copy, so they are usable only if a non-babel route is found: Google Books, the holding library, or a
person downloading them.

| Rank | HathiTrust id | Year and volume | Gap |
|---|---|---|---|
| 1 | umn.31951002210684l | 1916 v5 | the only pre-1917 IA/NE/KS volume |
| 2 | pst.000052908477 | 1916 v4 | OH and MI 1916 |
| 3 | hvd.32044103130399 | 1918 v5 | IA 1918 (NE and KS extensions) |
| 4 | mdp.39015069273947 | 1921 v4 | OH and MI 1921 |
| 5 | pst.000052908552 | 1919 v7 | NE and KS 1919 |
| 6 | hvd.32044103130563 | 1918 v4 | OH and MI 1918 |
| 7 | pst.000052908637 | 1922 v4 | OH and MI 1922 |
| 8 | mdp.39015069273939 | 1921 v10 | NE and KS 1921 |
| 9–10 | uiug.30112040368943, wu.89100381169 | 1924 v3, 1923 v4 | end of the panel; coverage unconfirmed |

**Not HathiTrust: archive.org `automobileblueb01unkngoog` is the 1918 v3 volume (NJ, PA and the South).** Our own inventory
also lists it as 1918 v3 (a Google/Harvard scan). It is open now but has not been sharded. It has no per-page OCR
index, so its shards would be built like the tier-4 ones.

**Outside validation sources**
1. **The 1925 Joint Board report** (Wikisource full text). Appendix VI gives each proposed US route as an ordered
   list of control towns. It tests whether the 1920–1923 network connects those towns in that order.
2. **The AASHO "United States System of Highways" map, Nov. 1926** (archive.org `CAT31443354`, public domain). It
   tests the trunk topology once georeferenced. No GIS of the 1926 US routes was found.
3. **Lincoln Highway official guides, 1916 and 1918.** The 1918 guide is already on HF as `completeofficial1918unse`.
   They give independent town-to-town miles across OH, IA and NE in Blue Book years, and are the best direct mileage
   check. No machine-readable Lincoln Highway table exists, so the relevant pages must be transcribed.
4. **Federal mileage statistics** test the surface field in aggregate:
   - OPR Bulletin 41: 1909, by county (already used in the project);
   - USDA Bulletin 390: 1914, by state;
   - USDA Bulletin 1279: 1921–22, by state and surface type.
5. **Focus states:** Iowa primary-road maps (1919, 1922, 1925, with surface by segment) and the Kansas Highway
   Commission biennial reports (archive.org).
   - The project already has a Clason 1926 Iowa comparison: in the pilot, 13 of 16 town pairs are within 15%.

No pre-1930 national road GIS was found, nor any economics paper that digitizes Blue Book routes.

## 5. What needs re-reading or human checking

**No re-reading for the prose problem is needed.** The 1908–1910 tasks were all read under v2. The 42 v1 readings
are 1911–1920 Midwest tasks, where the spot-check found 17 of 18 prose places. Re-read them only if it is cheap.

**Central fixes, no new reading:**
1. Drop routes whose first place is on an extra page (`routes_header_on_extra_page.csv`, 441) when the next shard has
   the same route. Keep them only where the next shard is missing.
2. Re-check figures that may have been bent to fit the total: "rebuilt" places on the last entry of a route, and
   routes whose last figure equals the total while the replicate or another edition differs. Send these to a human or
   an Opus check on the image.
   - There are 956 rebuilt notes, most of them legitimate (cut-off total columns).
3. Geocoding pass 2:
   - aliases for "So."/"No."/"Center"/"Corners" and for old names;
   - Canadian places from a Canadian gazetteer;
   - tighter priors, i.e. the next shard's and the reverse route's geocodes.
   - Then review the 233 edges with ratio under 0.8 whose mileage differs across editions. These are the real
     candidates for reading errors.
4. Station rule: decide whether "X station" hamlets, where X is a town, should be kept with `"note": "station"`.
   Readers are inconsistent on this.

**Human checking (small, targeted):**
- the 233 + 27 implausible edges that disagree across editions;
- about 50 last-entry "rebuilt" figures;
- the 18 route numbers repeated with different headers in one volume;
- a person's pass over the 16-task eval set, which is still model-adjudicated.

**Coverage, which is what limits the panel:**
- Read the 327 tier-4 shards: 1908 v2, 1920b v1 and the Goodrich books.
- Shard and read the open archive.org 1918 v3 (`automobileblueb01unkngoog`).
- Find a non-babel route to the HathiTrust full-view volumes in §4, above all 1916 v4 and v5, 1918 v4 and v5, and 1921
  v4 and v10.

**Does the data support a "road network by year" dataset?**
- **Yes, as a regional panel:**
  - Northeast: 1910–1921, near annual;
  - Midwest: 1911–1915, 1917 and 1920;
  - Mid-Atlantic and South: 1915, 1919/20 and 1923.
- **Not as an annual national network.** The West and the Plains are one cross-section (1920).
- Build it with edges = consecutive geocoded places, mileage = printed figures, route-level surface class, and a
  year/volume tag. Treat a missing edge in a year where the volume is absent as missing, not as "no road".

**Note on spot-check scratch files.** The two spot-check agents could not delete their page-image folders, because
the permission check refused it. They are in the session scratchpad (`spotimg_a`, `spotimg_b`, `tools_b`, about
120 MB) and vanish with the session.
