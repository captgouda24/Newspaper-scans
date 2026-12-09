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
