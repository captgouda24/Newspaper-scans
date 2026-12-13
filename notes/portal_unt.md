# Portal to Texas History and Gateway to Oklahoma History: scrape to Hugging Face

Owner's request (2026-12-09): both portals allow web scraping; start now so the pages are on Hugging Face when needed.
Branch `claude/nebraska-sources`; script `scripts/portal/unt_scrape.py`, runner `scripts/portal/run_site.sh <tx|ok>`.

## Access basis (checked 2026-12-09)
- Both sites run UNT Libraries' platform (same software): OAI-PMH (`/oai/`, formats oai_dc, untl, untl_dpla,
  untl_raw, rdf), IIIF Presentation manifest per issue (`/ark:/67531/<id>/manifest/`), IIIF Image API level 2
  (`/iiif/ark:/67531/<id>/m1/<page>/...`, largest size served ~2000 px wide, e.g. 2000x2920), and word-level OCR as
  an IIIF annotation list (`/ark:/67531/<id>/m1/<page>/annotations/ocr/`, text + xywh per word, ~1.2 MB JSON a page).
- robots.txt (identical on both): `User-agent: *` disallows only `/stats/`, `/feedback/`, `*/zoom/`;
  `Crawl-delay: 3`, `Request-rate: 1/3`. Named crawlers are blocked entirely, among them **ClaudeBot** (Anthropic's
  training crawler), Bytespider, GoogleOther and Meta's. This scraper is not a training crawler: it runs for this
  project at the owner's request and identifies itself honestly
  (`newspaper-scans-research (historical farm-price study; github.com/captgouda24/Newspaper-scans)`), so it falls
  under the `*` rules. Owner: if you would rather we also respect the ClaudeBot block for this work, say so and we stop.
- Terms of use (texashistory.unt.edu/terms-of-use/): content offered "for use in research, teaching, and private
  study"; users are responsible for copyright; credit the collection-owning partner and the Portal. Newspaper records
  in our period carry `http://rightsstatements.org/vocab/NoC-US/1.0/` (no known copyright in the US) and access
  `public`. We keep the partner (`partner` column) and ark of every page, so credit lines can be built.
- Response times were short from here (0.2-0.6 s); the real limit is the 3-second crawl delay.

## What runs
1. **Inventory** (OAI-PMH ListRecords, `metadataPrefix=untl`, 1,000 records a request): Texas set
   `collection:TDNP` (Texas Digital Newspaper Program), Oklahoma `collection:ODNP` (Oklahoma Digital Newspaper
   Program). Newspapers outside these umbrella sets are not yet included. One row per issue in
   `data/portal/<site>/inventory.tsv.gz` (ark, date, serial title, LCCN, state, county, town, pages, language,
   rights, access, partner).
2. **Sample** (`data/portal/<site>/sample.tsv.gz`): issues 1850-1922, one per paper (LCCN, else title + town) per
   month, in claim order: layer 1 one issue per paper-year (October, else April, July, January), layer 2 quarterly,
   layer 3 remaining months; within a layer papers not in Chronicling America first.
3. **Fetch**: per issue: manifest, every page's word OCR (converted to a minimal ALTO and run through the project's
   region finder, `scripts/markets/prelocate.page_regions`), and the page image (largest served) of pages with a
   market-like region, or of every page without OCR. ~N+2 requests an issue at 3.2 s each: about 25-35 s an issue,
   ~2,500-3,500 issues a day per site.
4. **Storage** (HF `captgouda24/newspaper-ads-data`, public; licence NoC-US / public domain, credit UNT and the partner):
   `portal/<site>/page_images/<shard>.tar` (+ `.manifest.jsonl`, same schema as `market_local/page_images`),
   `portal/<site>/ocr/<shard>.jsonl.gz` (all pages' words with boxes), `portal/<site>/regions/<shard>.jsonl.gz`
   (bulk_regions schema), `portal/<site>/done/<shard>.txt` (resume list). Shards of 200 issues; local files are
   deleted after each upload. Restarting the runner resumes from the `done/` lists on HF.

## Where it runs: GitHub Actions (everything, since 2026-12-09 11:05 UTC)
The cloud session's container sleeps between turns (it restarted twice in the morning and local jobs froze), so the
OAI inventories and the UNL pilot also moved to Actions. Inventory progress is checkpointed on HF
(`portal/<site>/_inventory/state.json` + `partial.tsv.gz`, every 50 OAI pages); when it completes, the job builds the
sample and commits `data/portal/<site>/{inventory,sample}.tsv.gz` to the branch, then fetches. The UNL pilot runs one
title per run (`scripts/nebraska/unl_gha.sh`). Each run serves one site (run-level concurrency group
`scrape-<site>`), and dispatches that site's next run when it ends (keepalive; after a refusal it waits 55 min
first, so a refusing site is retried about hourly). The hourly schedule only restarts chains when no run is active.
Sites: `tx`, `ok`, `adv`, `unl`; stop one with the repository variable `SCRAPE_TX=0` etc.

Workflow `.github/workflows/scrape_portals.yml` on `main` (only that file is on main; it checks out
`claude/nebraska-sources` for the code and samples, so no pipeline path changes and no volunteer restarts). Hourly
schedule; a matrix job per site (`tx`, `ok`, `adv`), each in its own concurrency group, so one client per host at a
time; ~5.3 h per job, then the next queued run resumes from the HF `done/` lists. Stop all: repository variable
`SCRAPE_PORTALS=0`; one site: `SCRAPE_TX=0` / `SCRAPE_OK=0` / `SCRAPE_ADV=0`; or disable the workflow.
Caveats: runners share ~20 concurrent slots with `loc_prep` (which uses up to 16-19), so these may queue; GitHub's
runner IPs are datacenter addresses, and a site that refuses them makes the job stop politely (exit 75 -> warning).

## Status
- 2026-12-09 12:45 UTC: inventories complete on Actions: Texas TDNP 1,160,337 newspaper issues, Oklahoma ODNP
  694,609. Monthly samples 1850-1922 (committed): **Texas 42,715 issues, 1,271 papers** (36,761 in papers not on
  Chronicling America; layer 1 yearly 5,736); **Oklahoma 56,026 issues, 1,533 papers** (53,279 not on CA; layer 1
  6,420). At ~30 s an issue, about 15 days (TX) and 19 days (OK) of back-to-back Actions runs. TX fetch running since
  ~11:30, OK since 11:34. UNL run crashed on a manifest page without an image (fixed, re-dispatched).
- 2026-12-09 08:00 UTC: Texas and Oklahoma OAI inventories running locally (~390,000 issues each so far, not done);
  samples are built and committed automatically when each finishes, then the hourly Actions runs fetch them.
- Advantage (`adv`) on Actions since 07:19: runner IPs accepted. First Actions shard (100 title-months): 37 empty
  months, 63 issues, 20 with a candidate market region (e.g. Osceola 1877 "Wheat No. 2 ... 1 58", Crete 1883
  "THE MARKETS. / OMAHA."), 18 MB of page PDFs; ~18 s per title-month, so the 19,284 take ~4 days.

## Weekly panel: size, page targeting, idle time (2026-12-12)

Owner, 2026-12-12: move from Kansas (mostly Newspapers.com) to states we can scrape fully, and build at least a
**weekly** local-price panel; scraping must get much faster, without ever exceeding a site's published rate (one
client per site, honest User-Agent; speed only from fewer requests, no idle time, parallelism across sites).

### Size (scripts/portal/weekly_size.py -> notes/weekly_portals_size.tsv)
Panel = one issue per **town** per ISO week, only in town-decades where the monthly sample found a local report.
Portal issues are not read by the market reader yet, so "found" uses the fetch's region finder: a town-decade is
**open** with a strong region (non-distant, hint names >= 2 commodities with figures) or >= 2 issues with a non-distant
candidate; **strict** = strong only (lower bound). Pending town-decades count at the decided ones' open share.
Extra = panel minus weeks the monthly sample already covers. CA: open = the reader found a non-distant local report
with rows (131,606 results read, 55,894 with one). Days "now" = extra issues at the current pace (tx 2,800, ok 2,500
issues a day; adv/unl from their request counts); "after" = with this branch's changes (page targeting, no dead jobs,
background upload): extra x requests/issue x pace x 1.01.

| source | period | towns | town-decades open/empty/pending | town-weeks (all) | panel issues | extra beyond monthly | req/issue now -> after | days now -> after |
|---|---|---:|---|---:|---:|---:|---|---|
| UNT Texas (TDNP) | 1870-1922 | 386 | 326/308/312 | 126,581 | 97,437 (strict 55,188) | 71,123 (strict 40,195) | 7.90 -> 7.32 | 25.4 -> 19.5 (strict 14.4 -> 11.0) |
| UNT Texas | pre-1870 | 69 | 37/37/60 | 10,561 | 8,238 | 5,938 | | 2.1 -> 1.6 |
| UNT Oklahoma (ODNP) | 1870-1922 | 425 | 430/123/409 | 168,456 | 141,274 (strict 78,041) | 103,268 (strict 56,673) | 8.93 -> 8.54 | 41.3 -> 33.0 (strict 22.7 -> 18.1) |
| Advantage older platform, Nebraska | 1870-1922 | 46 | 155/6/13 | ~34,300 | 33,937 | 26,132 | 9.44 -> 8.09 | 9.0 -> 7.4 |
| UNL, titles not on CA | 1870-1922 (+ pre-1870) | 5 | 12/0/0 | ~3,500 (+250) | 3,509 (+248) | 2,702 (+191) | 7.65 -> 6.41 | 0.6 -> 0.5 |
| CA Nebraska | 1870-1922 | 28 | 72/11/11 | 27,462 | 24,787 | | | 0.5 reading-days |
| CA Ohio | 1870-1922 | 65 | 99/12/23 | 33,793 | 31,994 | | | 0.7 |
| CA Michigan | 1870-1922 | 21 | 44/17/7 | 19,867 | 15,293 | | | 0.3 |
| CA Iowa | 1870-1922 | 25 | 60/12/5 | 26,030 | 23,512 | | | 0.5 |
| CA Kansas | 1870-1922 | 39 | 68/23/7 | 29,643 | 24,998 | | | 0.5 |
| CA Texas | 1870-1922 | 29 | 18/23/41 | 16,586 | 8,814 | | | 0.2 |
| CA Oklahoma | 1870-1922 | 18 | 2/14/31 | 9,992 | 882 | | | 0.02 |
| CA all other states | 1870-1922 | 1,251 | 740/993/2,040 | 990,507 | 477,012 | | | 9.9 |

- Earlier years: CA's market reader starts in 1870, so CA pre-1870 is unscreened (town-weeks: OH 19,253, IA 9,039,
  MI 2,520, KS 2,142, TX 1,510, NE 772; other states 107,937). Advantage has no pre-1870 Nebraska titles in the
  sample; Oklahoma has 12 town-weeks.
- CA days are reading-days at the volunteers' 48,000 issues a day: CA is not scrape-limited (bulk OCR from the batch
  files, ~1.3 page-image requests an issue, loc.gov's image limit 150/min per address).
- UNT is the bottleneck: ~52 days for TX + OK weekly at the published rate even after the changes (~30 strict),
  plus the monthly samples still to fetch (tx ~35,500, ok ~49,600 issues; with the new order the empty-decade ones
  go last). Every request is still needed because the word OCR is only served one page per request; hence the
  email below (bulk OCR would cut a weekly issue to ~1-2 requests).
- UNT runs in parallel with Advantage and UNL (different sites), so the calendar time is the UNT time.

### Cutting requests per issue (UNT probes, 2026-12-12, 2 requests >= 65 s apart while the Actions client ran)
- Issue-level text: none. The manifest (`/ark:/67531/<id>/manifest/`, 10 KB) lists canvases (page count, sizes),
  two annotation lists per page (`annotations/` and `annotations/ocr/`) and `seeAlso` = the UNTL XML record; nothing
  about page content. The OAI `untl` record gives the page count only as words ("six pages : ill."; our inventory
  parser reads digits only, so `pages` is empty for 42,648 of 42,715 tx sample rows). The per-page HTML text view
  (`/m1/<n>/ocr/`) answers HTTP 200 with UNT's "DAM" **altcha bot-check page** ("Validating your request..."), so it
  is for people, not scripts; we stopped there and did not try the HTML item/site search (same front end).
  `get()` now treats that page as a refusal (stop, exit 75). The word-OCR annotation list (~1.2 MB JSON, one request
  a page) stays the only machine-readable text; savings must come from asking for fewer pages.
- Page targeting (`scripts/portal/weekly.py usual_pages`, used by `unt_scrape.fetch_issue` and
  `adv_scrape.fetch_issue` for weekly rows): the paper's two most frequent hit pages among its other hit issues within
  +-3 years (>= 2 needed). Manifest, then only those pages' OCR; if one shows a non-distant candidate, the other pages
  are skipped (listed in `page_filter.skipped` and `pages_skipped`, so a reader can ask for them); else every other
  page is read (fallback). Simulated on the fetched monthly issues of open town-decades (leave-one-out): a usual page
  catches the hit in 36% (tx), 18% (ok), 63% (adv), 68% (unl) of hit issues; requests per issue 7.90 -> 7.32 (tx),
  8.93 -> 8.54 (ok), 9.44 -> 8.09 (adv), 7.65 -> 6.41 (unl). UNT gains little because only 26-28% of its issues have
  any candidate at all (so ~3/4 of weekly fills fall back to all pages by rule), and the candidates are mostly
  "country produce bought" ads spread over the paper, not one market column.
- Real sample (12 weekly rows of open Texas town-decades with usual pages, fetched with the new code at 65 s
  between requests): **88 requests for 12 issues (7.33 an issue) against 102 (8.50) for
  the same issues read in full, -14%**. 3 of the 12 had a candidate on a usual page and took 4 requests each (manifest,
  2 usual pages' OCR, 1 image) instead of 6-10; the other 9 had no candidate anywhere and were read in full by the
  fallback rule. So the targeting works as designed, and the remaining cost is the fallback on issues without a market
  column: 9 of 12 weekly fills in "open" Texas town-decades had no candidate at all, a sign that the candidate-based
  open rule is loose for UNT; the strict rule (strong regions only) is the better guide until the portal issues are
  read by the market reader (then open = a confirmed local report, as for CA).

### Idle time (Actions API, 52 scrape jobs 2026-12-09 07:19 - 12-11 23:44; job logs from the run artifacts)
- **Queueing behind loc_prep is not the problem**: time from job creation to start, summed: tx 0.3 h over 11 jobs
  (median 0 min), ok 0.2 h, adv 2.0 h (one 93-min wait at the very start, 12-09), unl 3.6 h; each site's jobs ran
  99-100% of the chain's span. No workflow change needed, so `main` is untouched.
- **Dead jobs were**: four whole 5.3-h jobs got no manifest for any issue (12.7 min an issue in curl retries) and
  shipped nothing: tx 12-10 03:22-08:51 and 12-11 11:27-16:57, ok 12-10 19:39 - 12-11 06:18 (two in a row); each
  time the next runner worked at once (same issues). 21.6 job-hours, ~17% of tx's and ~18% of ok's time. Now: 3
  issues in a row without a manifest (HTTP other than 404) stop the job as refused (exit 75), so the workflow waits
  55 min and starts a new run: <= ~1.6 h lost per incident instead of 5.3-11 h. Failures now log the HTTP code.
- **Within jobs**: 3.33 s per request against the 3.2 s pace (4%), mostly the synchronous shard upload (2-4 min per
  200 issues). Uploads now run in a background thread while fetching goes on.
- Together: tx ran 2,745 issues a day over the last 63 h; the in-shard rate was 25.4 s an issue; with no dead jobs
  and overlapped uploads about 3,400-3,500 a day for monthly issues at the same requests per issue (+25%).
- Parallelism across sites is already full: one job per site (tx, ok, adv, unl), each in its own concurrency group.
  Advantage's chain would end when its monthly sample is done; it now continues with rest-of-month weekly units.

### Weekly layer in the claim order (scripts/portal/weekly.py; adv_scrape.weekly_plan)
Rebuilt at every job start from the results on HF: tier **A** monthly rows of pending town-decades (screening, in the
sample's claim order), **B** monthly rows of open town-decades, **W** weekly fill (tx/ok: one paper per town per ISO
week with no monthly issue, the town's paper with the best hit rate that has an issue that week; layer 4 = the week
nearest the 16th of each month, then layer 5 = the others; adv: one rest-of-month unit per open town-month for the
best title), **C** monthly rows of empty town-decades. So monthly screening keeps priority until a decade is decided,
and weekly work never displaces it. `--no-weekly` gives the old order. Counts at 2026-12-12 (tx): A 4,637, B 24,662,
W 64,436 (43,991 with usual pages), C 6,211; (ok): A 6,802, B 36,735, W 85,071, C 6,062; (adv) A 88, B 6,560,
W 5,672 rest-of-month units, C 32.

## Email draft to UNT Libraries (not sent)

To: UNT Libraries, Digital Libraries Division (the Portal to Texas History / Gateway to Oklahoma History contact page)
Subject: Research request: bulk OCR/page access for TDNP and ODNP newspapers, 1870-1922

Dear Portal to Texas History and Gateway to Oklahoma History team,

We are a small academic research project building an open, town-level dataset of local farm and produce prices
(wheat, corn, cotton, oats, hogs, butter, eggs and the like) in the United States, 1850-1922, from the "home markets"
columns of local newspapers. These columns are the only record of what farmers were paid in most towns. Texas and
Oklahoma matter a great deal for us, and the Texas Digital Newspaper Program and the Oklahoma Digital Newspaper
Program are by far the best sources for their small towns.

What we fetch now, through your public IIIF and OAI-PMH services and within your robots.txt (one request at a time,
at least 3 seconds apart, a User-Agent naming the project, and we stop at any refusal or challenge page):
- the OAI-PMH records of the TDNP and ODNP sets (done once);
- for a sample of issues (one issue per paper per month), the issue's IIIF manifest and each page's word-OCR
  annotation list; from the OCR we locate the market column, and download only that page's image.
Our aim is now a weekly panel: one issue per town per week, but only in towns and decades where the monthly sample
shows that the papers printed local prices. That is roughly 100,000-140,000 more issues per state. At your published
rate (one request every 3 seconds, about 7-9 requests an issue), that takes the better part of a year per state, and
most of those requests are for word-OCR of pages we then do not need.

Would either of these be possible?
1. Bulk access to the OCR text (with word coordinates if available) of the TDNP and ODNP newspaper issues of
   1850-1922, for example as a data export or a dump we could download once. With the text we would request only the
   one page image per issue that holds the market column, so our load on your servers would drop several-fold.
2. Or an agreed higher request rate (for example one request a second at times that suit you, from one client), or a
   window in which bulk requests are welcome.

Everything we produce is public: the price tables, the code and the page crops of the market columns (on GitHub and
Hugging Face), with the Portal or the Gateway and the contributing partner institution credited for every page, as
your terms of use ask. All the material is pre-1923 and marked "No Copyright - United States" in your records. We
keep to robots.txt in the meantime and will adjust to anything you prefer, including a lower rate or particular hours.

Thank you for making these newspapers available. We would be glad to share the dataset with you when it is ready.

With best regards,
[name, affiliation]
Project repository: github.com/captgouda24/Newspaper-scans
