# Georgia, Massachusetts and New Jersey newspaper sites beyond Chronicling America (2026-12-13)

Owner's rule (2026-12-13): "Anything which we can scrape not behind something preventing us, we scrape." Three more
state sites, added the way Texas and Oklahoma were (`notes/portal_unt.md` on `claude/nebraska-sources`): inventory ->
claim-ordered monthly sample -> fetch shards (OCR -> the project's region finder, `scripts/markets/prelocate.py`)
-> Hugging Face `portal/<site>/` -> the reading queue. Period now **1830-1922** (railroad "before" periods wanted).
Code: `scripts/portal/open_scrape.py` (on main once merged; the scrape jobs check out main for these three sites),
`scripts/portal/reading_stage.py` (site `ga` added), `.github/workflows/scrape_portals.yml` (sites `ga`, `ma`, `nj`),
tests `scripts/tests/test_portal_open.py`. Branch `claude/open-portals-2`. Florida / South Carolina (`state_scrape.py`) and the Advantage
hosts of all states were added by other branches (now on main) and are not touched here; this branch is merged with
main (2026-12-13) so ga sits next to fl/sc in `reading_stage.py`, the workflow and `.github/scripts/portal_queue.sh`
(whose staging step now also stages ga).

## Access rules kept

- User-Agent `newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)`; one client per host
  (one process per site; Digital Commonwealth's `ark.` and apex hosts share `www`'s clock, since they redirect there).
- robots.txt read on every host and coded in `open_scrape.ROBOTS`; `get()` checks every URL against it **before** the
  request, and follows redirects itself, so a redirect into a disallowed path or a challenge is never requested. A
  host not in the table is never contacted. Any 403/429 or challenge page (Cloudflare, Turnstile, altcha, "just a
  moment") stops the job (exit 75; the workflow waits 55 minutes before the next try).
- Paces: GA site JSON 2 s, GA IIIF image server 1 s (no robots.txt, no crawl delay on either); Digital Commonwealth 5.2 s
  (robots `Crawl-Delay: 5`); DigiFind-It 3 s (no robots.txt).

| site | host | robots.txt / gate | what we fetch | what we never fetch |
|---|---|---|---|---|
| ga | gahistoricnewspapers.galileo.usg.edu | Disallow `/data/`, `*.pdf`, `*.txt`, `*.xml`; OCR pages redirect to `/turnstile-challenge/` | `/newspapers.json`, `/lccn/<lccn>.json` (title: place + every issue date), `/lccn/<lccn>/<date>/ed-<n>.json` (IIIF manifest) | the OCR (`/ocr/`, `ocr.txt`, `ocr.xml`), batches under `/data/`, PDFs: refused by `allowed()` even if linked |
| ga | iiif-ha.galib.uga.edu | none (404) | page images `<service>/full/2600,/0/default.jpg` (originals ~4,500-5,000 px wide; any size is served) | - |
| ma | www.digitalcommonwealth.org | Crawl-Delay 5; Disallow facet URLs (`f[...]`, `/search/facet/`, range_limit), `/downloads/`, `/start_download/`, users, bookmarks... | `search.json?q="Newspapers from the Boston Public Library"&per_page=100&sort=title,date` (no facets), `/search/commonwealth:<id>/manifest`, `/search/commonwealth:<id>/iiif_search?q=...` | facets; downloads |
| ma | iiif.digitalcommonwealth.org | **`Disallow: /`** | nothing | every page image: so Massachusetts has no page images (below) |
| nj | www.digifind-it.com | none (404) | `<lib>/` home, `<lib>/views/view.php?id=N` (title, years), `...&yr=YYYY` (issue PDF paths; only years 1830-1922 are asked), the issue PDF `<lib>/data2/newspapers/<title>/<year>/<date>.pdf` | the keyword search (not needed) |

Earlier slip, for the record: the 2026-12-13 access check (`notes/state_portals_access_2026-12-13.md`, branch
`claude/state-portals`) fetched one 2000-px image of the Barre Gazette from `iiif.digitalcommonwealth.org`, whose
robots.txt disallows everything; it was not repeated, and the scraper refuses that host.

## Inventories (1830-1922, papers not on Chronicling America)

"Not on CA" = LCCN not in `data/raw/ca_titles.csv` (GA, MA); DigiFind-It has no LCCNs, so a rough title-and-town match
against CA's New Jersey titles (none matched). Excluded market cities (`data/market_cities.csv` exclude=1) left out,
as for CA: Savannah (GA), Boston (MA), Hoboken (NJ).

**Georgia** (`data/portal/ga/inventory.tsv.gz`: every issue of the 1,111 titles not on CA, any year; 1,175 titles on
the site, 64 on CA, whose issue lists were not fetched; `data/portal/ga/titles_all.tsv`): 446,957 issues listed,
255,772 dated 1830-1922, of which 19,014 are Savannah's (excluded market city). **Beyond CA, 1830-1922: 236,758 issues,
837 papers** (1870-1922: 186,537, which matches the access check's ~187,000; before 1870: 50,221).

| decade | 1830s | 1840s | 1850s | 1860s | 1870s | 1880s | 1890s | 1900s | 1910s | 1920-22 | all |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| issues | 7,674 | 10,291 | 15,446 | 16,810 | 28,814 | 29,302 | 37,551 | 36,191 | 42,263 | 12,416 | 236,758 |
| papers | 57 | 53 | 95 | 164 | 203 | 202 | 202 | 171 | 122 | 84 | 837 |

**Massachusetts, Digital Commonwealth** (`data/portal/ma/inventory.tsv.gz`: every item of the collection "Newspapers
from the Boston Public Library", 199,933 issues; 2,000 search pages, 2026-12-13 07:16-10:24 with a pause): 145,307 dated
1830-1922; 17,830 of papers on CA (BPL contributed most of its titles to CA) and 75,955 of Boston papers (excluded
market city). **Beyond CA: 51,522 issues, 27 papers**: New Bedford Evening Standard 1866-1920 (12,484), Clinton Daily
Item 1893-1922 (8,968), Salem Register 1841-1903 (5,965), Holyoke Daily Transcript 1882-1905 (7,127 in two LCCNs),
Salem Gazette 1830-1873, Ashland Advertiser, Lynn Bee, Hingham Journal, Barre Gazette, Essex Register, Cape Ann Breeze,
Taunton Evening News, Newton Town Crier, Cape Cod Bee, ... (and three small Albany, N.Y. papers held by BPL). Only
newspapers in BPL's newspaper collection; other institutions' items with genre "Newspapers" on Digital Commonwealth are
mostly single clippings and were not inventoried (that would need the robots-disallowed genre facet).

| decade | 1830s | 1840s | 1850s | 1860s | 1870s | 1880s | 1890s | 1900s | 1910s | 1920-22 | all |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| issues | 2,247 | 1,927 | 1,796 | 2,744 | 2,673 | 9,682 | 10,851 | 10,504 | 7,629 | 1,469 | 51,522 |
| papers | 3 | 7 | 3 | 4 | 5 | 10 | 15 | 11 | 6 | 4 | 27 |

**New Jersey, DigiFind-It** (`data/portal/nj/inventory.tsv.gz`; 29 library sites, 119 newspaper views, of which 44
have issues in 1830-1922; only those years' pages were read): 38,827 issues 1830-1922, 267 of them Hoboken's (excluded
market city: the Hoboken Advertiser). **Beyond CA: 38,395 issues, 42 papers** (Red Bank's "Echo Express" is scanned
twice, Light and Dark, and counted once; no DigiFind-It title matched a CA title of the same town). Biggest runs: the
Plainfield Daily Press 1887-1917 (8,932), Plainfield Evening News, Matawan Journal, Ocean Grove Times, Cranbury Press,
Constitutionalist (Plainfield), East Orange Gazette.

| decade | 1830s | 1840s | 1850s | 1860s | 1870s | 1880s | 1890s | 1900s | 1910s | 1920-22 | all |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| issues | 146 | 248 | 146 | 415 | 2,578 | 5,559 | 10,428 | 9,293 | 7,893 | 1,689 | 38,395 |
| papers | 1 | 3 | 2 | 4 | 10 | 15 | 20 | 18 | 21 | 16 | 42 |

## Samples

As tx/ok: one issue per paper per month, claim order layer 1 (one issue per paper-year: October, else April, July,
January), 2 (quarterly), 3 (other months); papers on CA and in excluded market cities left out at sample time (they
are never fetched). `data/portal/<site>/sample.tsv.gz`.

| site | sample issues | papers | layer 1 / 2 / 3 | before 1870 | time at the measured pace |
|---|---:|---:|---|---:|---|
| ga | 44,318 | 837 | 4,957 / 10,314 / 29,047 | 8,218 | ~4 weeks on Actions since the fetch / OCR split (fetch-bound, ~52 s an issue; was ~5-6 weeks) |
| ma | 4,507 | 27 | 401 / 1,111 / 2,995 | 1,048 | ~26 hours (20.6 s an issue) |
| nj | 5,934 | 42 | 548 / 1,441 / 3,945 | 238 | ~12 hours (7.2 s an issue) |

## Fetch, per site

- **ga**: the issue's IIIF manifest, then every page image at 2,600 px wide, and **our own OCR** (tesseract 5, `eng`,
  `--psm 3`, word boxes from its TSV) -> minimal ALTO -> `prelocate.page_regions`. Images of pages with a candidate
  region are kept (2,600 px grey JPEG, ~3-4 MB); the others are deleted. OCR is the bottleneck, not the site: a dense
  1830s-1890s page takes ~60-250 s of one CPU at 2,600 px (1,800 px saved only ~25% and loses small type), so
  GA runs at about 1,000-1,400 issues a day on a 4-CPU Actions runner (measured here: 80 s an issue on 4 shared
  CPUs, 6.4 requests an issue). Pages are OCR'd in a thread pool (one per CPU) while the next issues' images download.
  **Since 2026-12-13 (later) the fetch and the OCR are split** (see "Georgia: image-only fetch + parallel OCR" below).
- **ma**: the manifest plus three IIIF search-within requests (`wheat corn`, `butter eggs`, `oats potatoes`) per issue.
  The search matches pages with a minimum share of the query's words (a six-word query found nothing on a page holding
  three of them; `OR` did not help), but a two-word query matches either word, hence three small queries (tested on
  the Barre Gazette 1894-08-31). A page whose hit lines name >= 3 commodity words is a candidate; its region is the
  densest band of hit lines; the hint is the hit lines (the site's OCR). **No page images** (robots), so ma is a
  screen only and is not stageable for the reading queue. 4 requests an issue at 5.2 s: ~20 s an issue, ~4,000 a day.
- **nj**: the issue PDF (one request, 1-15 MB) -> each page's text layer (`pdftotext -bbox`, scaled to 200 dpi; pages
  with < 50 words get tesseract on the rendering) -> regions; pages with a region rendered to grey JPEG at 200 dpi
  (`pdftoppm`). ~6-7 s an issue.

Shards on HF in unt_scrape.py's layout (`page_images/<shard>.tar` + `.manifest.jsonl`, `ocr/`, `regions/`, `done/`),
100 issues a shard on Actions; `done/` is the resume list.

## Georgia: image-only fetch + parallel OCR (2026-12-13)

The OCR, not the site, limited GA (one 4-CPU runner: ~1,000-1,400 issues a day). Now:

- **Fetch** (`scrape_portals.yml` site `ga`: `open_scrape.py fetch --site ga --images-only`): still ONE client, same
  paces (site JSON 2 s, IIIF images 1 s), same robots rules (never `/ocr`, `.txt`, `.xml`, `.pdf`, `/data/`). It only
  downloads the manifest and the page images and ships each 100 issues as an image-only shard:
  HF `portal/ga/raw/<shard>.tar` (`index.jsonl` first, then every page image as served, 2,600 px) +
  `portal/ga/raw/<shard>.jsonl` (the index: issue, sample row, n_pages, `[page_seq, W, H, file, src_url]`). Resume:
  issues in `done/` or in a `raw/*.jsonl` are skipped. A raw shard is ~1.4 GB (~2.6 MB a page).
- **OCR** (`.github/workflows/ga_ocr.yml`, never contacts the site): `plan` lists raw shards without
  `done/<shard>.txt` (`open_scrape.py ocr-plan`) and builds a matrix of at most 20 jobs x 2 shards (sized to the
  backlog); each job runs `open_scrape.py ocr --shards ...`: tesseract (one process per CPU) + `prelocate` + the same
  `finish()` as before, so `ocr/`, `regions/`, `page_images/` (region pages only), `done/` come out in the existing
  layout under the raw shard's name, in ONE commit per shard that also deletes `raw/<shard>.*` (HF: 128 commits / hour
  / repo; this is ~10 an hour at full speed). `plan` also runs `ocr-purge`: the LFS blobs of raw tars whose shard is
  done are permanently deleted (only `portal/ga/raw/*.tar`), so the ~600 GB of raw images over the sample are never
  stored at once. Keepalive: one chain, like `portal_queue.yml` (the last job dispatches the next run; 30 min wait when
  nothing was pending; a 3-hourly cron is a backstop). Stop: repository variable `GA_OCR=0` (and `SCRAPE_GA=0`).
- **Staging** is unchanged: `reading_stage.py stage --sites ga` (portal_queue.yml every ~40 min, and the ga scrape
  job) stages shards with a `regions/` file and an image manifest, i.e. only shards the OCR has finished.
- **Throughput**: before, ~1,000-1,400 issues a day (80 s an issue; the sample in ~5-6 weeks). The OCR no longer
  limits: one ga_ocr job (4 CPUs, nothing else on it) did raw shard `20261213-150147_00003` (20 issues, 82 pages) in
  11.2 min, 8.2 s a page (run 49125489243), i.e. ~2,500 issues a day a job, so 20 jobs could do ~50,000. The fetch is now the limit, and on
  Actions it is slower than the site's pace suggests: the first image-only job (run 49098432877, 2026-12-13
  13:47-14:28 UTC) took **~52 s an issue at 5.0 requests an issue, ~10 s a request** (the 2.6 MB images arrive slowly
  from Azure; the SAME first 20 issues fetched from another network at 15:00 UTC: 7.0 s an issue, 1.4 s a request in
  transfer, shipped as raw shard `20261213-150147_00003`). At the site's pace
  alone (2 s JSON, 1 s images, ~6.4 requests) an issue would take ~8-13 s (~6,500-10,000 a day). So on Actions GA now
  runs at **~1,650 issues a day** (vs ~1,000-1,400), the sample in ~27 days instead of 32-44, and one OCR job is
  enough on average; from a faster network the same code would do ~10,000 a day (~4-5 days), so running the ga
  fetch (and only it: one client) on a non-Azure machine is the next lever. The progress line now
  logs the seconds a request spends in transfer, to tell server time from bandwidth. That job also hit a manifest
  canvas without an image (KeyError, the job ended after 45 issues); fixed in a673e535147 (such pages are recorded as
  "image not served", and any per-issue error now skips the issue instead of ending the job).
- Test (2026-12-13): 6 issues fetched image-only into two raw shards (`20261213-103418_00001`,
  `20261213-103451_00002`), OCR'd with `ocr` into the normal layout (raw files deleted in the same commit; their LFS blobs purged by `ocr-purge`), seen by
  `reading_stage.py`'s `source_shards`; `scripts/tests/test_portal_open.py` tests 8.

## Where the outputs go, and the DigiFind-It copyright notice

- ga, ma: `captgouda24/newspaper-ads-data` (public), `portal/ga/`, `portal/ma/`. GA: "freely available for personal and
  educational use", items public domain or used by permission (credit the Digital Library of Georgia; `src_url` and
  `item_url` per page/issue). MA: items "No known copyright restrictions" / CC0 / NoC-US.
- **nj: `captgouda24/newspaper-scans-data` (PRIVATE), `portal/nj/`**. Every DigiFind-It page says "Copyright
  Digifind-IT @ 2024" and gives no reuse terms, so its page images, text and regions stay out of the public dataset.
  **Volunteers cannot read the nj pages** (they have no access to the private dataset) and nj is not stageable
  (`reading_stage.NOT_STAGEABLE`) until the terms are resolved (ask Innovative Document Imaging or the libraries for
  permission; the newspapers themselves are pre-1923). The inventory and the screen (hit rates) are recorded here.
- Not on DigiFind-It now: the Red Bank Register (1878-1991) and the Elizabeth Daily Journal (1872-1991) year pages say
  "Site currently being updated" (0 issues listed); `maplewoodlibrarydigitalarchive`, `secaucus`, `maplewood`,
  `bernardsville/cdpl` list no newspaper issues in our period. Libraries on the same server outside New Jersey
  (Danville IL, Sanibel FL, Watertown CT) were left out.

## Local test shards (2026-12-13, this session; <= 30 issues each, spread over the decades, layer 1)

Issues picked at random from layer 1, three per decade (MA: from the part of the inventory read by then, 21 issues
of five papers), fetched with `open_scrape.py fetch --sample <subset> --no-upload`, then uploaded as each site's first
shard. "local" = an issue with a non-distant candidate region (what `reading_stage.py` stages), "strong" = a region
naming >= 2 commodities with >= 4 digits (`weekly.py` / `reading_stage.strong`).

| site | shard (HF) | issues | requests / issue | s / issue | local | strong | pages kept | notes |
|---|---|---:|---:|---:|---:|---:|---:|---|
| ga | `newspaper-ads-data` `portal/ga/*20261213-085841_00000*` | 30 | 6.43 | 80 (OCR-bound, 4 shared CPUs) | 7 (23%) | 0 | 7 (17 MB) | local hits 1840s-1920s, e.g. Oglethorpe Echo (Crawford) 1878 "CORRECTED BY WITCHER & ..." market report, Augusta 1908 "COUNTRY PRODUCE / COTTON"; our OCR quality 0.6-0.9 (`ocr_q`); the strong test fails on its short, column-jumbled hints |
| ma | `newspaper-ads-data` `portal/ma/*20261213-081753_00000*` | 21 | 4.00 | 20.6 | 6 (29%) | 2 (10%) | 0 (no images) | candidates from search hits are loose (seed ads, crop articles); the strong ones are price tables (Berkshire Agriculturist, Pittsfield, 1849 "BUTTER, CHEESE AND EGGS ... Lard 9 10"), probably Boston quotations |
| nj | `newspaper-scans-data` (private) `portal/nj/*20261213-080635_00000*` | 30 | 1.00 | 7.2 | 4 (13%) | 2 (7%) | 5 (47 MB) | PDF text layers of very mixed quality (`ocr_q` 0.04-0.9); Rahway Advocate 1844 "PRICE OF GRAIN -- CORRECTED WEEKLY", Cranbury Press 1908 "LIVE POULTRY ... Turkeys, per lb 14" (New York quotations) |

Local-market hit rates from 30 issues are rough (+-15 points); the tx/ok monthly samples had a non-distant candidate in
26-28% of issues.

## The reading queue

- **ga** is a state-portal site in `reading_stage.py` (with tx/ok: `UNT_SITES`): title ids `ga<lccn>`, issues
  `ML_ga<lccn>_<YYYYMMDD>e<ed>`, same selection (a kept page with a non-distant candidate region), same exclusions
  (paper on CA, excluded market city), the same queue source `markets_portal_unt` (after CA's focus states), but
  within the study's years (`scripts/markets/years.py`, shared by every portal site since 2026-12-13; the ga sample starts in 1830). Titles' language from `data/portal/open_titles.tsv`
  (`open_scrape.py titles`). The scrape jobs stage new ga shards with `reading_stage.py stage --sites ga --upload`
  from the main checkout; `.github/workflows/portal_queue.yml` (main) then puts them in the queue as for tx/ok.
- **ma** and **nj** are not stageable (`NOT_STAGEABLE`; `stage --sites ma` is refused).
- The test ga shard was uploaded to HF `portal/ga/` but NOT staged under `market_local/` (main's `portal_queue.yml`
  runs main's `reading_stage.py`, which does not know `ga` yet and would put ga issues in the Nebraska source); it is
  staged by the first ga job after the merge. Local staging dry run: `reading_stage.py stage --sites ga` (no upload) built `ga-20261213-085841_00000`: 7 issues, 7 pages, 16.8 MB;
`reading_stage.py plan --sites ga`: 7 tasks, 7 papers, all with coordinates, none left out.

## What merging claude/open-portals-2 to main does

- Adds `scripts/portal/open_scrape.py`, the `ga` site and `NOT_STAGEABLE` in `scripts/portal/reading_stage.py`, the
  inventories/samples under `data/portal/{ga,ma,nj}/`, `data/portal/open_titles.tsv`, this note, the test.
  `scripts/` changes restart volunteer machines (reading_stage.py is read by the queue tooling, not by volunteers'
  feeders; the tx/ok behaviour is unchanged: tests `test_portal_unt.py`, `test_portal_reading.py`,
  `test_portal_capability.py` pass).
- `.github/workflows/scrape_portals.yml`: three more matrix sites in the default list (`tx,ok,adv,unl,ga,ma,nj`). The
  next hourly fan-out (when no chain is active) or a manual dispatch starts a ~5 h job per new site, each keepalive-
  chaining itself: **ga** (Actions runners OCR with 4 CPUs; ~1,000-1,400 issues a day: layer 1 of the sample, 4,957 issues, in ~4-5 days; the whole sample, 44,318, in ~5-6 weeks), **ma** (~4,000 issues a day; the sample
  is done in about a day), **nj** (to the private dataset). Stop one with the repository variable `SCRAPE_GA=0` /
  `SCRAPE_MA=0` / `SCRAPE_NJ=0`. They take three more of the ~20 concurrent runner slots shared with loc_prep.
- New ga shards are staged at the end of each ga job; the 2-hourly `portal_queue.yml` then adds them to the
  `markets_portal_unt` source (Georgia after the focus states, from 1830).

## Blockers / to decide

- **Georgia OCR**: the site's own OCR exists but is behind Turnstile and robots; our tesseract made GA slow and
  CPU-bound (now parallel in ga_ocr.yml, so GA is fetch-bound). Asking the Digital Library of Georgia for bulk OCR (or allow-listing) would cut GA to ~2 requests an issue
  and no OCR.
- **Massachusetts images**: `iiif.digitalcommonwealth.org` disallows all robots, and the only other image route
  (`/large_image`) is 645 x 800 px, unreadable. So MA can be screened but not read. Options: ask BPL / Digital
  Commonwealth for permission to fetch IIIF images; or the BPL + Harvard "Institutional Newspapers" dataset on HF
  (gated, non-redistribution terms; see the access note). Most of BPL's digitized newspapers are CA titles anyway
  (BPL contributed them), so the MA gain beyond CA is small (table above).
- **DigiFind-It copyright notice**: nj stays private and unread until the terms are resolved (above).
