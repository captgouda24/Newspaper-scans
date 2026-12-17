# Automobile Blue Book: national coverage, 1901–1929 (2026-12-17)

The goal is every volume of every year. This note says what was published, what we hold, what is downloadable, and
what only a person can get.

**Files.** All of these were built by Claude agents and by `output/bluebook_audit/code/06_coverage.py`. A person has
not checked them.
- `data/maps/bluebook_volumes_census.csv`: every volume published, as far as the evidence goes.
  - It holds 135 Blue Book rows and 112 rows for other series.
  - Its main evidence is the volume lists printed in the books themselves, read from the archive.org OCR of 49
    volumes. Catalogue enumerations and Wikipedia (citing Bauer 2009) fill in the rest.
- `data/maps/bluebook_copies.csv`: every digitized copy found.
  - It lists 252 copies: archive.org, HathiTrust (from the 2026-12-01 hathifile), the Library of Congress and Google
    Books identifiers.
  - Google Books could not be checked: it returned HTTP 429 on the first request.
- `data/maps/bluebook_coverage.csv`: one row per published Blue Book volume, with its status and best copy (for a
  volume staged on HF, the HF path; `note` says when a staged copy is not to be queued, and why).
- `data/maps/bluebook_other_coverage.csv`: the same status for every other route book we hold (Goodrich, Scarborough,
  Photo-Auto, White, Red Book, King's and the regional guides).
- `data/maps/bluebook_exclude.csv`: staged volumes that are not to be queued, with the reason (read by
  `scripts/maps/32_bluebook_shards.py --append`).
- `data/maps/bluebook_by_hand.csv`: the volumes reachable only page by page, ranked by the gaps they fill.

## Volumes published

Source: the census.

| Years | Volumes a year | Change |
|---|---|---|
| 1901–1906 | 1 | 1902–1905 are unconfirmed as separate editions: no copy found |
| 1907–1908 | 3 | |
| 1909–1911 | 4 | vol. 4, Middle West, first appears in 1909 |
| 1912–1914 | 5 | vol. 5, Mississippi River to the Pacific |
| 1915 | 6 | |
| 1916 | 8 | |
| 1917 | 10 | Middle West split into vol. 4 (OH, MI, IN, KY) and vol. 5 (IL, WI, MN, IA, MO); lettered vols. A and C |
| 1918–1919 | 11 | |
| 1920 | 13 | |
| 1921 | 12 | |
| 1922–1923 | 4 | consolidated |
| 1924–1929 | ? | known only from catalogue entries; from 1927 maps replace running directions |

## Status of the 136 published volumes

Updated 2026-12-17 from the queue branch's done tasks at queue-state commit 1260041c (the push that appended the
1,211 tier-4 bluebook_routes tasks; n_tasks 5,240 → 6,451; 5,705 done/ and claims/ BB_ names) as well as
`data/maps/bluebook_audit/readings.csv`, which lags the queue:
`python3 output/bluebook_audit/code/06_coverage.py --queue-done <done/ and claims/ names of queue-state>` (it now
reads `bluebook_shards_append.csv` as queued too).

| Status | Volumes | Meaning |
|---|---|---|
| read | 37 | in the queue and at least 90% of tasks done (1908 v2 and 1920b v1 are now read) |
| queued | 2 | 1921 v1 (`case_gv1024_a92_1921_vol_1`): 90 of 107 tasks done; 1918 v3 (`automobileblueb01unkngoog`, 145 tier-4 tasks appended 2026-12-17, pages at `maps/bluebook/pages/automobileblueb01unkngoog/`) |
| staged on HF | 1 | PDF on the HF dataset, not queued: 1918 v8 (`maps/bluebook/case_gv1024_a92_1918_vol_8.pdf`, a 136-leaf fragment, not to be queued) |
| open download, not staged | 1 | 1908 v1, Library of Congress `gdc.00340766271` |
| **by hand** | **40** | HathiTrust full view only (Google Books unchecked) |
| not found | 55 | no digitized copy anywhere we could search |

The 1921 v1 copy staged on HF (`maps/bluebook/OfficialAutomobileBlueBook_1921-01.pdf`) is a second copy of the
queued 1921 v1, so it is not queued.

## Other route books

`data/maps/bluebook_other_coverage.csv` lists 51 other-series books: the three Goodrich books (read) and the 48
staged on HF on 2026-12-17 (`bluebook_new_volumes.csv`, each at `maps/bluebook/<file>.pdf`). Of the 48, these are
not to be queued (`bluebook_exclude.csv`):
- **Not route text:** Red Road Book 1914 (a road-map atlas); the Fireman's Fund California tour book 1914, the
  Western North Carolina tour book 1916 and the Yellowstone Highway route book 1916 (strip maps with mileage notes).
- **Duplicate Photo-Auto copies.** The Photo-Auto books print one running header per page ("PHOTO-AUTO MAPS—TOLEDO TO
  SOUTH BEND. No. 582"). Read from the archive.org OCR, every section of the eleven Library of Congress 1909 items
  (`photoautomapspho01unse`–`pho11unse`) is also in the Newberry 1909 guide `case_gv1024_n49_1909`; `pho01` is the
  same book. The LoC 1907 Chicago-South Bend book (`photoautomapssou00unse`) and the Newberry 1907 New York-Chicago
  guide (`case_gv1024_n49_1907`, no OCR; the same photo numbers, checked on page images) are parts of the 1907 guide
  `case_gv1024_n49_1907b`; the 1909 Chicago-Cleveland guide (`case_gv1024_c375_1909`, the same plates and photo
  series, checked on page images) is part of `case_gv1024_n49_1909`.
  The Photo-Auto books queued are `case_gv1024_n49_1907b` (1907), `case_gv1024_n49_1909` (1909) and
  `case_gv1024_c4425_1909` (Chicago-Milwaukee, a route no other copy has).

The rest are cut into bluebook_routes shards by `scripts/maps/32_bluebook_shards.py --append`, all in tier 4, and
added to the live queue by `scripts/maps/bluebook_seed_queue.py --append`, which keeps every existing task unchanged.
**Seeded 2026-12-17** (queue-state commit 1260041c): 1,211 tier-4 tasks from 31 volumes (30 other-series books and
the 1918 Blue Book vol. 3), every one with `hf_dir`; their page images (7,338 pages, 3.8 GB) are on HF at
`maps/bluebook/pages/<archive_id>/` (`data/maps/bluebook_hf_pages.csv`). The other-series file now lists 30 books as
queued, 3 read and 18 staged but not to be queued (the exclusions above).

By year: read or queued volumes are concentrated in 1910–1921. The years before 1910 and from 1922 on are almost
entirely by-hand or not found. Of the 55 volumes not found, about half are the lettered and Metropolitan volumes and
the uncertain years 1902–1905 and 1924–1929.

## By-hand list (ranked)

Each volume is ranked by how many state-year cells it adds that no read, queued or open volume covers. A state also
missing in the neighbouring years counts extra. Volumes whose territory has no state list score 0: 1924 v3, 1926 v1,
1927–28, and the lettered volumes. Rank those by hand.

The top 12:

| # | Year | Vol. | Territory | HathiTrust id |
|---|---|---|---|---|
| 1 | 1923 | 4 | Western and Transcontinental | wu.89100381169 |
| 2 | 1916 | 5 | Mississippi River to the Pacific | umn.31951002210684l |
| 3 | 1922 | 4 | Western and Transcontinental | pst.000052908637 |
| 4 | 1906 | 1 | Eastern, Northern and Middle States | pst.000052908491 |
| 5 | 1912 | 3 | PA, NJ and South Atlantic | uva.x004286827 |
| 6 | 1923 | 1 | New York and New England | wu.89091842419 |
| 7 | 1922 | 1 | New York and New England | hvd.32044103130662 |
| 8 | 1922 | 2 | Middle Atlantic and Southeast | uiug.30112118413647 |
| 9 | 1901 | 1 | Northeast (first edition) | hvd.32044056217144 |
| 10 | 1909 | 4 | Middle West (first vol. 4) | wu.89065713174 |
| 11 | 1922 | 3 | Middle West | pst.000052908620 |
| 12 | 1910 | 4 | Middle West | wu.89065712978 |

The full list of 40 is in `bluebook_by_hand.csv`, with catalogue URLs.

**Getting a by-hand volume.**
1. Search Google Books for the HathiTrust id's Google scan. If there is a "Download PDF" button, use it.
2. Otherwise, a person with HathiTrust member login can download the full PDF.
3. Put the PDF on HF under `maps/bluebook/<htid>.pdf`. Sharding then needs a per-page OCR index, or the plain tier-4
   six-page chunks.

## Caveats

- **The census is model-made.** Its weakest years are 1902–1905, 1907–1909 (vol. 3), 1913 (vol. 6?), 1917 vol. A,
  1919 vol. C, 1920 vols. 5 and 11, and 1922–1929. Ads in contemporary periodicals were not searched.
- **Some sites could not be reached.** Detroit Public Library, Minnesota Reflections and the Biodiversity Heritage
  Library refused access. WorldCat and DPLA put up bot challenges, and the Smithsonian failed to connect. A person
  could check them.
- **The two archive.org Scarborough books** (`scarboroughsoff00assogoog`, `scarboroughsoff01assogoog`) are New York
  and the East, 1916 and 1918. The inventory lists them wrongly as Midwest.
- **The 1927–1928 volumes replace running directions with maps,** so they need a different task type from
  `bluebook_routes`.
