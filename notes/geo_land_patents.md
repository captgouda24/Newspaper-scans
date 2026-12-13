# Land patents and PLSS geolocation (branch `claude/land-patents`, 2026-12-11)

Goal: place 19th-century people and farms in KS, NE, IA, OH, MI to the survey section (about 1 sq mile), for
linking to the census and to R.G. Dun firms and for distance to railroad stations.

## What is stored (HF dataset `captgouda24/newspaper-ads-data`, public)

| HF path | What | Script |
|---|---|---|
| `geo/plss/plss_townships_<ST>.parquet` | BLM CadNSDI PLSS townships: attributes, WKB polygon, centroid | `scripts/geo/plss_fetch.py` |
| `geo/plss/plss_sections_<ST>.parquet` | CadNSDI first divisions (sections; Ohio also fractional sections, lots, quarter townships) | same |
| `geo/plss/plss_qq_<ST>.parquet` | CadNSDI second divisions (quarter-quarters, government lots): centroid + acres | same (`--layers qq`) |
| `geo/plss/section_centroids_5states.csv.gz`, `qq_centroids_5states.csv.gz` | flat lookups (meridian, twp, rng, sec [, aliquot/lot] -> lat/lon) | `scripts/geo/plss_locate.py DIR build-lookups OUT` |
| `geo/mcd/tiger2020_cousub_<ST>.parquet` | Census TIGER 2020 county subdivisions (modern civil townships), reference only | `scripts/geo/tiger_cousub.py` |

Row counts, checksums, validation results: `data/MANIFEST.md` and each folder's `README.md` on HF.

Locating a description: `scripts/geo/plss_locate.py` (`Locator(dir).locate(state, mer, twp, tdir, rng, rdir, sec,
aliquot, lots)` -> lat, lon, quality). Quality flags: `aliquot` (all named quarter-quarters / lots found; acre-weighted
centroid), `aliquot_partial`, `section`, `township`, `none`. Aliquot strings like `E½NE¼`, `E2NE`, `NESW`, `N½SE¼NE¼`
are read right to left on a 4x4 quarter-quarter grid.

## GLO land patents: NOT fetched (blocked by a login)

BLM rebuilt glorecords.blm.gov (Salesforce site, 2026). The former bulk-data page
`https://glorecords.blm.gov/BulkData/default.aspx` and the per-state zips
`https://glorecords.blm.gov/BulkData/Patent/<ST>_Patent.zip` now answer HTTP 401 and redirect to a login page
(checked 2026-12-11). Surveyors report the bulk downloads were removed around 2022 (rpls.com forum, Dec 2024), and the
new site has no public API. Per the task rules (no sources needing a login) and the "use bulk files, not page-by-page
scraping" rule, nothing was fetched. No public mirror was found (Hugging Face, GitHub, archive.org item search);
the Wayback Machine (web.archive.org) is not reachable from this session (connection reset by the proxy), so old
captured zips could not be checked.

Technical note: glorecords.blm.gov serves an incomplete TLS chain (missing "DigiCert G5 TLS RSA4096 SHA384 2021 CA1");
curl needs that intermediate (from cacerts.digicert.com) appended to the CA bundle.

Ready for when the files are obtained: `scripts/geo/glo_geocode.py PLSS_DIR GLO_DIR OUT.csv.gz` reads the old bulk layout
(`<ST>_Patent.csv`, `<ST>_Patentee.csv`, `<ST>_Land_Description.csv`; columns as documented in UCANR-IGIS/morrill-map)
and writes one row per land description with patentee names, date, authority, lat/lon and quality flag. GLO and CadNSDI
use the same BLM meridian codes.

Options for the owner:
1. Ask BLM whether a (free) GLO account gives access to the bulk files, then drop the zips into the session; or ask BLM
   (GLO Records contact / FOIA) for the patent tables directly.
2. Wayback Machine copies of `glorecords.blm.gov/BulkData/Patent/*_Patent.zip`, if any, from a session where
   web.archive.org is allowed.
3. Commercial/registration indexes (Ancestry "U.S., General Land Office Records, 1776-2015"; FamilySearch tract books)
   need accounts: not used.

## Caveats for linking

- Patents record the federal first title only: buyers of railroad-grant land (Union Pacific, Burlington & Missouri,
  Kansas Pacific, Santa Fe, Illinois Central-style grants in IA), state school/university/swamp/internal-improvement
  land, Indian-reserve sales, and all later resales are not in them. Railroad grants appear as one patent to the railroad.
- Patent date = final certificate, often years after settlement (homestead: 5+ years; cash/warrant: sometimes
  speculators; military bounty warrants were traded, so the patentee may be an assignee who never lived there).
- Names: patentee last/first/middle as indexed by BLM volunteers; spelling varies; women and heirs appear; for census
  linking use county + township + name, and expect many patentees to have left before the next census.
- Ohio: about 30% of the state's land is outside the PLSS (Virginia Military District, Connecticut Western Reserve and
  Firelands, parts of the US Military and Symmes tracts), and those descriptions (survey numbers, tract/lot) cannot be
  placed with these files. Ohio's older federal surveys (Seven Ranges, Between the Miamis, US Military District) number
  sections differently from the standard pattern; CadNSDI carries the real numbers. Michigan's French private claims
  (Detroit/Monroe/Mackinac) are not in the PLSS either (~0.5% of the land).
- Kansas and Nebraska have few second divisions in CadNSDI (KS 98,883 and NE 114,839 features, against ~1.3M and ~1.25M quarter-quarters),
  so aliquots there mostly fall back to the section centroid (about 0.5 mile error at worst).

## Historical minor civil divisions (1870-1920): follow-ups

Nothing free and redistributable with historical MCD boundaries was found for these states; stored the 2020 TIGER county
subdivisions as a modern reference. Follow-ups for the owner:
- NHGIS (IPUMS; login): MCD-level census tables (1870-1920 populations exist for some years) — not used (needs login).
- Census volumes (free PDFs, census.gov / HathiTrust): the 1880-1920 population volumes each have a table of
  population by minor civil division (1870 and 1880 figures appear in the 1880 volume, 1900/1910 in 1910, 1910/1920 in
  1920) — would need OCR / table extraction; table numbers not checked here.
- Newberry Library Atlas of Historical County Boundaries (free download, publications.newberry.org/ahcb): dated county
  boundaries, not MCDs; licence terms to check before redistributing; site was flaky from this session.
- State-level: Kansas State Census 1875-1925 township tables (Kansas Historical Society), Iowa State Census 1885/1895/1905
  (township populations, printed reports), Michigan State Census 1884/1894/1904.
