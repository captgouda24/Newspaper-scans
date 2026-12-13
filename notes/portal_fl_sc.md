# Florida (UFDC / FDNL) and South Carolina (Historic Newspapers of SC): scrape to Hugging Face

Branch `claude/fl-sc-portals` (2026-12-13). Code `scripts/portal/state_scrape.py` (sites `fl`, `sc`; self-contained,
the same shard format and sampling as `unt_scrape.py` for tx/ok), reading queue `scripts/portal/reading_stage.py`
(fl/sc join the `markets_portal_unt` source), schedule `.github/workflows/scrape_portals.yml`, tests
`scripts/tests/test_portal_flsc.py`. Background: `notes/state_portals_access_2026-12-13.md` (branch
`claude/state-portals`).

## Access basis (checked 2026-12-13, from a cloud session, one request at a time, >= 3 s apart)
User-Agent `newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)`. No bot check,
Cloudflare page, 403 or 429 was met on either site. The scraper stops (exit 75) on any of them.

**Florida** (UF Digital Collections, Florida Digital Newspaper Library)
- Hosts: `api.patron.uflib.ufl.edu` (JSON API; robots.txt answers 502, i.e. none), `ufdcimages.uflib.ufl.edu`
  (static files; robots.txt 404, none), `ufdc.ufl.edu` / `newspapers.uflib.ufl.edu` (front ends, not scraped; their
  robots.txt disallows only `*.jp2`, `*.dzi`, `/info/`, a few exhibits and two items). No crawl delay is published;
  we use 3.2 s, one request at a time across both hosts.
- Terms: each item's citation reads "This item is presumed to be in the public domain. The University of Florida
  George A. Smathers Libraries respect the intellectual property rights of others and do not claim any copyright
  interest in this item." Credit: UF Smathers Libraries / Florida Digital Newspaper Library (manifest `partner`).
- Endpoints used: `/fdnl_titles_list` (546 titles, with coordinates, county, first/last date),
  `/all_vids_in_bibid?bibid=&size=1&start=0` (place of publication), `/serialhierarchy?bibid=` (every issue: vid
  and date, one request a title), `/<bibid>/<vid>/downloads` (only when the issue PDF has another name or is
  missing), and the issue PDF `ufdcimages.uflib.ufl.edu/<bb>/<bb>/<bb>/<bb>/<bb>/<vid>/<bibid>_<vid>.pdf`.
- The issue PDF holds every page image (JPEG 2000, ~310 ppi) **and a word-level text layer** (`pdftotext -bbox`), so
  an issue costs ONE request (~6-25 MB, ~1-2 s). The per-page `.txt` files have no coordinates and are not used.

**South Carolina** (University of South Carolina Libraries, chronam / Open ONI)
- `historicnewspapers.sc.edu/robots.txt`: `Crawl-delay: 3`; disallows `/data/`, `/images/tiles/`, `/search/`,
  `*.pdf`, `*.txt`, `*.xml`, `*print`, `*thumbnail.jpg` (and blocks some named crawlers entirely; not us).
- Used (all allowed): `/newspapers.json`, `/lccn/<lccn>.json` (issue list), `/lccn/<lccn>/<date>/ed-<n>.json`
  (pages), `.../seq-<n>/coordinates/` (word -> boxes JSON, ~0.3-1 MB, slow to answer: ~5-10 s), `.../seq-<n>.jp2`
  (full scan ~8,000 px, ~4-5 MB). The OCR XML/TXT and the image tiles are disallowed, so not used; there is no IIIF.
- Terms: none beyond a USC copyright notice for the site; the papers are pre-1923 (public domain in the US). Credit
  USC Libraries (manifest `partner`).

## Inventory 1830-1922 (owner 2026-12-13: pre-1870 years kept as a before-period)
`state_scrape.py inventory` -> `data/portal/<site>/inventory.tsv.gz` (one row per issue) and
`data/portal/<site>_titles.tsv` (one row per title). `in_ca`: SC by LCCN in `data/raw/ca_titles.csv`; Florida's
API has no LCCNs, so by normalized title + town against CA's 73 Florida titles (the CA LCCN is kept in `lccn`), a
title-level match as for tx/ok (a title that CA holds for some years counts as on CA for all).

| | titles | issues 1830-1922 | titles not on CA (with 1870-1922 issues) | issues not on CA 1870-1922 | est. pages (x4.2) |
|---|---:|---:|---:|---:|---:|
| Florida | 137 (of 546 FDNL: 333 outside the years, 45 not Florida -- Caribbean, Boston --, 31 without a dated issue) | 74,136 | 99 (91) | 37,076 | ~156,000 |
| South Carolina | 154 (of 167) | 66,116 | 32 (27) | 9,909 | ~42,000 |

Issues not on CA by decade (pages ~4.2 an issue, the mean of the 100 fetched test issues):

| decade | FL issues | FL est. pages | SC issues | SC est. pages |
|---|---:|---:|---:|---:|
| 1830s | 531 | 2,200 | 63 | 260 |
| 1840s | 1,214 | 5,100 | 0 | 0 |
| 1850s | 1,589 | 6,700 | 39 | 160 |
| 1860s | 852 | 3,600 | 64 | 270 |
| 1870s | 1,285 | 5,400 | 595 | 2,500 |
| 1880s | 1,705 | 7,200 | 1,009 | 4,200 |
| 1890s | 4,513 | 19,000 | 2,264 | 9,500 |
| 1900s | 8,140 | 34,200 | 2,789 | 11,700 |
| 1910s | 14,220 | 59,700 | 2,622 | 11,000 |
| 1920-22 | 7,213 | 30,300 | 630 | 2,600 |

Left out: 356 Florida vids without a full date in the hierarchy ("March 1890"), 4 Florida titles without a town in
their place of publication (kept, town empty). The FL figures are below the earlier 70,000 upper bound because the
earlier count spread each title's issues evenly over its listed years and matched CA by title only.

Monthly samples (`state_scrape.py sample`, one issue per paper-month, layers 1 yearly / 2 quarterly / 3 monthly, not-CA
first in each layer): **Florida 9,053 issues** (not on CA: 4,929 in 1870-1922, 820 before 1870); **South Carolina 13,295**
(not on CA: 2,343 in 1870-1922, 62 before). Like tx/ok, CA papers are in the sample (after the others in each layer);
reading_stage never queues them.

## Fetch
Per issue: fl one request (the PDF; the pages with a candidate region, or without a text layer, rendered to a grey JPEG
~2,700 px wide with `pdftoppm`), sc the issue JSON + one coordinates request a page + the JP2 of each page with a
candidate region (converted to a grey JPEG ~2,700 px wide). Region finder: `prelocate.page_regions` on a minimal ALTO
built from the word boxes (as tx/ok). Shards of 200 issues to HF `portal/<site>/{page_images,ocr,regions,done}/`.
Weekly fill: not yet (`--weekly` uses `weekly.py`, which is only on `claude/nebraska-sources`); the monthly sample
first, as tx/ok began.

Test 2026-12-13 (cloud session, shards written locally with `--local-ship`, not uploaded; 50 issues a site: the
first 40 of the claim order, which are 1830s-1870s, plus 10 not-on-CA issues from 1870 on):

| | issues | requests / issue | s / issue | with a local candidate | strong | images kept | MB / image |
|---|---:|---:|---:|---:|---:|---:|---:|
| FL before 1870 | 40 | 1.0 | 4.7 | 3 (8%) | 0 | 3 | 4.4 |
| FL 1870-1922 | 10 | 1.2 | 8.7 | 4 (40%) | 2 | 5 | 2.3 |
| SC before 1870 | 13 | 5.2 | ~30 | 2 (15%) | 0 | 2 | 2.4 |
| SC 1870-1922 | 27 | 6.1 | 30-62 | 12 (44%) | 2 | 17 | 2.4 |

Examples: Aiken courier-journal 1877-10-11 "Corrected weekly by C K ... Peas / Meal / Butter / Chickens";
Darlington News 1878-11-28; Daily Florida Union 1877-04-01 "LOWEST MARKET QUOTATIONS"; Florida Sentinel 1846-04-07
"Wholesale Prices Current. CORRECTED WEEKLY". `reading_stage.py` stage + plan on these shards (local, no upload):
fl 4 tasks / 5 pages / 3 papers, sc 13 tasks / 18 pages / 7 papers, all with coordinates; 3 fl and 2 sc pre-1870 issues
were left out by the then 1870 bound. Since the batch merge to main (2026-12-13) `UNT_YEAR_MIN` is main's shared
`scripts/markets/years.py` MARKET_YEAR_MIN (no lower bound in practice), so pre-1870 fl/sc issues (inventory and
sample from 1830) are queued as the before period.

Speed on Actions (estimate): FL ~5-9 s an issue (bandwidth-bound, ~10,000+ issues a day; the whole sample in ~1
day); SC ~30-60 s an issue (the coordinates JSON answers slowly), ~1,500-2,800 a day: its not-CA monthly issues
(~2,400) in about a day, the whole sample (CA papers last) in ~5-9 days.

## Reading queue
`reading_stage.py`: `fl`, `sc` added to `SITES` and to `UNT_SITES` (so to the `markets_portal_unt` source, after CA's
focus states) with the tx/ok rules: years via the shared `UNT_YEAR_MIN`/`UNT_YEAR_MAX` (`scripts/markets/years.py`: no lower
bound, 1922 upper; so every sampled issue from 1830 is kept), CA papers left out (LCCN or the scrape's `in_ca`), excluded market cities (Charleston),
weekly rows only in open paper-decades, towns and coordinates from the GNIS gazetteer of the paper's state (county
first). Title and language from `data/portal/fl_titles.tsv` / `sc_titles.tsv`.

## Workflow
`scrape_portals.yml`: sites `fl`, `sc` in the matrix and the defaults (on by default; off switches `SCRAPE_FL=0`,
`SCRAPE_SC=0`); each run serves one site (concurrency group `scrape-fl` / `scrape-sc`). fl/sc jobs check out **main**
(code and samples live there once merged), install Pillow, run `state_scrape.py fetch`, then stage with main's
`reading_stage.py stage --sites <site> --upload` (`STAGE_PORTAL=0` skips it).
