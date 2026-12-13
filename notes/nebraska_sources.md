# Nebraska newspapers outside Chronicling America: what we may fetch, and how

Branch `claude/nebraska-sources`, 2026-12-09. Input: the NebraskAccess list parsed on `claude/analysis-panel`
(`output/analysis_panel/nebraska/`: 1,010 entries, 268 towns, 73 hosts; `gap_town_years.csv` = 3,784 town-years
1870-1922 with a digitized non-CA paper and no CA issue). Evidence from this session is in `output/nebraska_sources/`
(host probe, robots.txt files, Advantage terms text, Internet Archive search, Ord PDF sizes, UNL title list).

Rules followed: robots.txt and terms read first; one request at a time, 2-3 s apart, generic research User-Agent;
nothing behind a bot check, login, CAPTCHA or 403 was attempted; one test fetch per platform; bulk only where the host
serves an open API.

## Verdicts

Gap = `gap_town_years.csv` (1870-1922, town-years with no CA issue). A town-year served by two platforms counts
under both. Paper-years = titles in the gap town-year, split evenly across its platforms.

| platform (software) | hosts | entries | towns | gap town-years (with a run) | gap paper-years | access verdict |
|---|---|---|---|---|---|---|
| Community History Archive, `*.historyarchives.online` (Advantage Archives, React app + `api.historyarchives.online`, viewer streams page PDFs) | 38 | 525 | 184 | 2,393 (2,044) | ~3,370 | **blocked / ask permission**: search and viewer sit behind a Cloudflare Turnstile check "to protect search and the viewer from automated abuse" (the site's own cookie notice) |
| Advantage Archives, `*.advantage-preservation.com` (older ASP.NET platform, same company; viewer `/viewer/GetPdfFile?<id>` = one page as PDF) | 29 | 376 | 131 | 1,467 (1,193) | ~1,860 | **allowed (owner's decision, 2026-12-09)**: openly served, no bot check, robots.txt names only Twitterbot. Being scraped: `scripts/portal/adv_scrape.py` on GitHub Actions (`scrape_portals`), HF `portal/adv/` |
| UNL Nebraska Newspapers, `nebnewspapers.unl.edu` (Open ONI, IIIF Presentation + Image API, ALTO per page) | 1 | 93 | 34 | 115 (115) | ~160 | **open** (polite limits); courtesy note to UNL before anything big |
| Ord Township Library, `ordlibrary.org` (WordPress page linking monthly PDFs) | 1 | 1 | 1 | 28 (listed 1895-1922; files exist for 1895-1900, 1907-12, 1919-21) | ~15 | **ask permission** (terms silent; robots allows; small) |
| City of Wayne, `newspapers.cityofwayne.org:8443` | 1 | 9 | 1 | 38 (1876-1922) | ~90 | **unreachable from here** (port 8443 refused by this environment's proxy); ask the city or fetch from another machine |
| Google News Archive (Omaha Republican, Excelsior) | 1 | 4 | 1 | 1 | 1 | **no**: Google's terms forbid automated access; Omaha is a market city with published series anyway |
| Creighton Digital Repository (DSpace; *Creightonian* 1912-) | 1 | 1 | 1 | 0 | 0 | open DSpace, but a student paper: no market prices; skip |
| SmallTownPapers `spx.stparchive.com` (*Superior Express* 1970-2014) | 1 | 1 | 1 | 0 | 0 | out of period; home page 403; robots `ai-train=no, use=reference`; skip |

Other open hosts: **Internet Archive** advanced search for all 274 distinct pre-1923 titles (1850-1922, texts): no
Nebraska town paper found (hits were Decatur IL's *Decatur Herald*, two 1863 issues of the *Omaha Daily Nebraskian* in
the Newberry's Graff collection, and unrelated books). **HathiTrust**: every host (www, babel, catalog) answers this
session with a Cloudflare challenge (403), so not checked; small-town weeklies are rarely there. **UNL vs CA**: of
UNL's 93 titles, 14 are not on loc.gov: the Plattsmouth papers (8 lccns, 1865-1922), *Hemingford Herald* 1895-98,
*Přítel lidu* (Wahoo, Czech) 1895-1904, *Wilberské listy* (Wilber, Czech) 1905-14, *Ozvěna západu* (Clarkson, Czech)
1914-17, and three UNL student papers.

Note on the earlier tests (analysis-panel README): UNL and the Advantage hosts all answered **403** on the morning of
2026-12-09; a few hours later the same paths answered 200 to the same polite client. The earlier refusals look
temporary (rate or IP based), not a policy; we did nothing to get around them.

## Per platform

### Community History Archive (`*.historyarchives.online`)
- Software: React single-page app (`/assets/index-*.js`), data from `https://api.historyarchives.online/Api/...`,
  page viewer streams PDFs from `/Api/ViewerV2/GetPdfFile?...` (PDF.js). No IIIF, no OCR text endpoint, no sitemap
  (every path, `/robots.txt` and `/sitemap.xml` included, returns the app shell), no bulk download.
- robots.txt: none (all 38 hosts). Terms & Conditions (text in the app bundle; copy in `output/nebraska_sources/`):
  generic, Iowa law, nothing on automated access. Copyright policy: content is public domain or used by permission of
  the rights holder; each archive is owned by the sponsoring library ("no-cost" public archives).
- **Bot check**: the cookie notice lists `__cf_bm, cf_clearance` — "Turnstile bot protection on search and the viewer.
  Set by Cloudflare when the challenge runs; required to reach those pages." That is an explicit block on automated
  clients, so no test fetch of a page was made. Verdict: ask Advantage (and the owning libraries) for permission.
- Contact: Advantage Archives, 1025 33rd Ave SW, Cedar Rapids, IA 52404; info@advantagearchives.com; (855) 303-2727.

### Advantage Archives, older platform (`*.advantage-preservation.com`)
- Software: ASP.NET MVC (IIS). Browse = form POST to `/search` -> 302 to
  `/search?t=<pubID>&i=t&by=<year>&bdd=<year>&bcn=1&m=browse`; a result opens
  `/viewer/?t=..&fn=<title>_usa_nebraska_<town>_<yyyymmdd>_english_<page>&...`, whose iframe loads
  `/viewer/GetPdfFile?<PublicationDateID>`: **one newspaper page as a PDF with a text layer**. No IIIF, no API, no
  bulk. `sitemap.xml` lists only the static pages (of a 2019 "beta" host).
- robots.txt (all 29 hosts): `User-agent: Twitterbot / Allow: *` — no rules for anyone else. Terms: the same Advantage
  text as above. No bot check on this platform today.
- One test fetch (Cass County host, *Elmwood Leader Echo*, 1900-07-20, page 4): 3 requests, HTTP 200. The page PDF is
  385 KB, one **bilevel (1-bit) JBIG2 image, 4,435 x 6,315 at 300 ppi**, plus an OCR text layer (`pdftotext` works;
  quality similar to CA's). Note: bilevel images are harsher on small price figures than CA's grayscale JPEG 2000.
- Verdict: technically fetchable, but terms are silent and the same company protects its newer platform against
  automated access, so **ask before any bulk fetch**.

### UNL Nebraska Newspapers (`nebnewspapers.unl.edu`)
- Software: Open ONI (the community fork of LoC's chronam). IIIF Presentation 2 API: `/newspapers.json` (all titles),
  `/lccn/<lccn>.json` (issue list), `/lccn/<lccn>/<date>/ed-<n>.json` (pages); per page `ocr.xml` (ALTO), `ocr.txt`,
  `seq-N.jp2`, `seq-N.pdf`; IIIF Image API level 2 at `/images/iiif/<batch path>` (any size, e.g. `pct:75`).
- robots.txt: `User-Agent: * / Disallow: /data/` (only the batch dumps). No terms of use on the site; About page:
  UNL + History Nebraska, NEH-funded (NDNP and private/state funding for the non-NDNP titles).
- Test fetch: Plattsmouth Weekly Herald 1882-11-09 p.3: ocr.txt 28 KB, ALTO 1.1 MB, jp2 7.8 MB, IIIF JPEG 2000 px
  0.9 MB — all 200.
- Verdict: open, served for programmatic use. Pilot run below. A short courtesy note to UNL (draft 3) before anything
  beyond the pilot.

### Ord Township Library (`ordlibrary.org/ord-quiz-archives-2/`)
- A page of 697 direct links `ordquiz/<year>/<year> <mm>.pdf`; each PDF is a whole month (e.g. 1899-06: 30 pages,
  18.8 MB, Acrobat 7 Paper Capture OCR, 1-bit CCITT 300 ppi, 5,400 x 6,900). In our period: 1895-1900, 1907-1912,
  1919-1921; HEAD of all 135 in-period links (2 s apart): **123 files, 2.84 GB**.
- robots.txt: WordPress default (only `/wp-admin/` disallowed). No terms or reuse statement on the page.
- One test fetch (1899-06). Verdict: terms silent, so **ask** (draft 2). It is small: the monthly sample needs every
  in-period file anyway (one file = one month), ~2.8 GB transfer, keep ~1 issue's market page per month.

### City of Wayne
- `www.cityofwayne.org/629/Newspapers` (200; robots allows) links to `https://newspapers.cityofwayne.org:8443`.
  This environment's proxy does not allow port 8443, so not tested. Wayne is a gap town (1876-; rail 1881-89). Either
  run the check from a machine with plain internet access or ask the city (draft 4).

## UNL pilot (Plattsmouth + Hemingford, monthly sample)

`scripts/nebraska/unl_pilot.py` (new; reads `scripts/markets/prelocate.py` without changing it). Sample: first issue of
every calendar month per title, years <= 1922. For each issue: issue manifest, every page's ALTO -> market-like
regions with the project's own finder (`prelocate.page_regions`, same as `bulk_prelocate.py`), page text; then the
pages with a region (else the pages without OCR) as JPEG via IIIF at 75% linear size, as for CA market pages.
Outputs use the CA formats: `<lccn>.regions.jsonl.gz` = `market_local/bulk_regions` schema (+ `iiif_base`),
`<lccn>.tar` + `<lccn>.manifest.jsonl` = `market_local/page_images` schema (+ `"source"`), and `<lccn>.text.jsonl.gz`
(page text from ALTO). Issue ids `ML_<lccn>_<YYYYMMDD>e<ed>` as in the queue.

Titles and sample sizes (issues in the monthly sample):

| lccn | title | years on UNL | sample issues |
|---|---|---|---|
| sn84022825 | Nebraska Herald (Plattsmouth) | 1865-1882 | 204 |
| 2016270200 | Plattsmouth Weekly Herald | 1882-1892 | 56 |
| 2016270201 | Plattsmouth Daily Herald | 1883-1892 | 59 |
| 2016270202 | Plattsmouth Herald | 1892-1893 | 9 |
| 2016270207 | Plattsmouth Weekly Journal | 1890-1901 | 45 |
| 2016270204 | Semi-weekly News-Herald | 1894-1909 | 62 |
| 2016270205 | The News-Herald | 1909-1910 | 19 |
| 2016270206 | The Plattsmouth Journal | 1901-1922 | 248 |
| sn94055309 | Hemingford Herald | 1895-1898 | 26 |
| | **total** | | **728** |

Why these: Niobrara, Neligh, Bayard, Osceola and Valentine (the brief's first choices) are all on Advantage
platforms (permission needed, drafts below). Plattsmouth is the best open alternative: in `prerail_town_highlights`
(rail 1868-72, papers from 1865), no CA paper at all, 53 gap town-years. Hemingford: western frontier, 1895-98.

First issues (test): Hemingford 1895-07-26, -08-02, -09-06, -10-04 each had a market column found on p.2/3
("Wheat No. 2 red winter...", "Quotations from New York, Chicago, St. Louis, Omaha..."), 1 page (3.2 MB) each.
Note many such columns are *distant* (Omaha/Chicago) quotations; the `distant_hint` flag is set on those regions.

### Pilot results (finished 2026-12-09, on GitHub Actions)
| title | lccn | years | sample issues | pages | issues with a candidate region | of which only distant (Omaha/Chicago...) | market-page images | MB |
|---|---|---|---|---|---|---|---|---|
| Nebraska Herald (Plattsmouth) | sn84022825 | 1865-1882 | 204 | 831 | 162 (79%) | 26 | 233 | 1072 |
| Plattsmouth Weekly Herald | 2016270200 | 1882-1892 | 53 | 414 | 17 (32%) | 4 | 20 | 66 |
| Plattsmouth Daily Herald | 2016270201 | 1883-1892 | 57 | 229 | 4 (7%) | 0 | 4 | 13 |
| Plattsmouth Herald | 2016270202 | 1892-1893 | 9 | 74 | 4 (44%) | 1 | 4 | 9 |
| Plattsmouth Weekly Journal | 2016270207 | 1890-1901 | 45 | 310 | 27 (60%) | 11 | 31 | 123 |
| Semi-weekly News-Herald | 2016270204 | 1894-1909 | 62 | 254 | 10 (16%) | 2 | 10 | 38 |
| The News-Herald | 2016270205 | 1909-1910 | 19 | 152 | 4 (21%) | 0 | 6 | 15 |
| The Plattsmouth Journal | 2016270206 | 1901-1922 | 245 | 1714 | 113 (46%) | 10 | 139 | 450 |
| Hemingford Herald | sn94055309 | 1895-1898 | 26 | 198 | 18 (69%) | 3 | 28 | 84 |
| **total** | | 1865-1922 | **720** | 4176 | **359** (50%) | 57 | 475 | 1870 |

- 720 of 728 sample issues fetched (a few months had no issue or a manifest UNL could not serve; they are logged and
  skipped). 50% of issues have a candidate market region; 57 of those 359 have only distant (Omaha/Chicago/...)
  quotations, so ~300 issues carry a likely local market report. The early Nebraska Herald (1865-1882, pre-rail
  Plattsmouth) is the richest: 79% of issues.
- Storage: 475 market-page JPEGs, 1.87 GB on HF `nebraska/unl/page_images/<lccn>.tar` (+ text and regions there);
  the regions and image manifests are in git, `data/nebraska/unl/`.
- Czech UNL titles (owner approved 2026-12-10): Přítel lidu (Wahoo 1895-1904, 92 issues), Wilberské listy (Wilber
  1905-14, 108), Ozvěna západu (Clarkson 1914-17, 19). The project's finder knows only English commodity words, so
  these also get a Czech screen (`czech_market_page` in `unl_pilot.py`): commodity words (pšenice, kukuřice, oves,
  máslo, vejce, prasata, dobytek ...) followed by a number, price units (libra, lb, bu), and a market heading (trh,
  ceny); a flagged page is kept whole (region box = full page, `czech_screen: true`). Tested on 3 Přítel lidu issues
  of 1895: 2 market pages found, e.g. "Slepice libra 4 / Prasata 100 lb 3.75-4.00".
  Done 2026-12-10: Přítel lidu 92 issues, 43 with a flagged page; Wilberské listy 108, 58; Ozvěna západu 19, 12
  (139 page images, 0.35 GB). The English finder found nothing in them, as expected. The Czech flags are a loose
  screen: expect some false positives when these pages are read.

## Size estimates (monthly sample, all gap town-years)

Gap: 3,784 town-years, ~5,500 paper-years -> **~66,000 sample issues** (12 per paper-year).

| platform | sample issues | transfer (to locate market pages) | kept (market pages only) | requests |
|---|---|---|---|---|
| Community History Archive | ~40,000 | ~95 GB (all pages as 1-bit PDFs, ~0.4 MB/page x ~6) | ~20 GB (1.3 pages/issue x 0.4 MB) | ~280,000 |
| Advantage (older) | ~22,000 | ~55 GB | ~12 GB | ~150,000 |
| UNL | ~1,900 (728 in the pilot) | ALTO ~1 MB/page, ~12 GB | ~8 GB (JPEG 75%, ~3.3 MB/page) | ~17,000 |
| Ord | ~300 (in 123 monthly PDFs) | 2.8 GB | ~1 GB (or the PDFs as is) | 123 |
| Wayne | ~900 | unknown | ~3-5 GB | unknown |
| **total** | ~66,000 | ~165 GB | **~45 GB** | ~450,000 |

At one request every 2 s, the Advantage share is ~10 days of fetching from one machine; that is why the permission
emails ask about a bulk route (an export of page PDFs + OCR for named titles and years) as well as a crawl rate.
If we keep Advantage pages as their native 1-bit PDFs, the store is ~5x smaller per page than CA JPEGs.

## Advantage older platform: scrape (2026-12-09)
The owner decided the older Advantage sites may be scraped. `scripts/portal/adv_scrape.py`: titles from each of the 29
hosts' home pages (323 titles; `data/portal/adv/titles.tsv`), sample = one issue per title per month 1850-1922 for
titles with >= 100 pages and >= 50 pages a year (19,284 title-months; `data/portal/adv/sample.tsv.gz`), gap town-years
first, yearly then quarterly then monthly. Per issue: month browse (1-3 requests), first/last page viewer (2), every
page's PDF; text layer via `pdftotext -bbox-layout` (letter-spaced fragments merged) -> the project's region finder;
PDFs of market pages kept. ~25 s per title-month at 3 s a request: ~5-6 days in all. Runs on GitHub Actions (see
`notes/portal_unt.md`). Draft 1 below now concerns only the Community History Archive (bot-checked).

## Speed-up, 2026-12-12 (Advantage pacing, UNL full job)

**Advantage, measured.** All 29 `*.advantage-preservation.com` hosts resolve to one address (20.9.56.175, IIS 10,
ASP.NET MVC 4), so the server's total load is what counts; the scraper already used one global pace for all hosts.
Progress at 2026-12-12 02:45 UTC: 12,604 of the 19,284 sample title-months done (65%; 7,060 issues), 132 shards on HF.
Rate over the last 24 h: ~3,100-3,500 title-months (~2,600 issues) a day; ~28 s a title-month, ~33 s an issue
(~10.5-12 requests an issue: 1-2 month browses, 2 viewer pages, one PDF a page). Where the time went: the fixed 3 s
request delay ~95%; server answers 0.36-1.1 s (mean ~0.5 s; browse ~1.1 s, PDF ~0.6 s, viewer ~0.4 s) fall inside the
3 s; pdftotext 0.06 s a page and the region finder are hidden in the delay; synchronous HF upload ~1 min per
100-unit shard (~2.5%); gaps between the chained Actions runs ~3 s plus ~40 s setup per 5.3-h run (<0.5%); queueing
nil. No 403/429/5xx in the logs. Old ETA for the monthly sample: ~2.1 days (6,680 left).
**Changed** (`unt_scrape.AdaptivePace`, opt-in; tx/ok keep the fixed robots pace): >= 1.0 s between request starts
(at most 1 request/s to the server), and after every answer idle at least as long as the server took (so we occupy
it at most half the time: ~1.0-1.2 s per request at today's answer times); an answer slower than 3 s raises the pace
x1.5, a 5xx/429 doubles it, Retry-After (seconds or date, up to 15 min) is honored, else 30 s x 2^k after a 429/503;
fast answers let it decay 3% a request back to the floor; 403, or 429/503 on 4 tries in a row, stop the job (exit 75,
the workflow waits 55 min). Shard upload now in a background thread. `--min-pace 0` restores the old fixed 3 s.
Expected: ~2.5x (~12-14 s an issue), the monthly sample's rest in ~0.9 days of runs, then the weekly fill (5,756
rest-of-month units). **First Actions run with it (05:04 UTC) was slower, not faster**: shard 136 = 647 pages in 72 min
(6.7 s a page) against 4.6-4.7 s a page for the last fixed-pace shards. Likely causes, both fixed the same morning
(commit after 3a04897): the slow-answer back-off ratcheted (x1.5 up, only 3% down a fast answer, slow = 3 s), and the
rest rule doubled any answer of 1.5-3 s into a cycle longer than the old 3 s. Now x1.25 up / 10% down, slow = 5 s, and
the rest never pushes a cycle past the old pace (adv 3 s, unl 2.5 s). The run log (artifact log-adv, `server:` lines)
shows which it was. Each run logs `server: pace ... answers mean/median/p95 ... totals` every 50 units.

**UNL full job** (`scripts/nebraska/unl_scrape.py`, run by `scripts/nebraska/unl_gha.sh` in the workflow's `unl`
slot = concurrency group `scrape-unl`, the same adaptive pacing, >= 1 s). Overlap with CA: of UNL's 93 titles, 76 are
on CA (data/raw/ca_titles.csv) with the same issue counts (largest differences: McCook Tribune +179, Red Cloud Chief
+47 mostly 1923, Nebraska Advertiser +8); per month against the CA market index only 3 title-months are not on CA
(Nebraska Advertiser 1882-10 and -11, Valentine Democrat 1905-08), so those are the only CA-title months taken.
Scope: 9,757 issues in 1,501 title-months, 18 titles (`data/nebraska/unl/{inventory,sample}.tsv.gz`); the pilot's
results count as done. Plan at the start (2026-12-12): town-decades 13 open, 8 pending; to fetch A 3, B 8 (the pilot's
missing manifests, retried), W 2,449 weekly-fill issues 1870-1922 (2,432 with usual pages), S 551 monthly issues of
the three UNL student papers (screened last; Lincoln is a CA town with market papers, so low value). Local test
(14 issues): ~5 requests a weekly issue, answers mean 0.77 s (ALTO ~0.4-0.5 s, IIIF JPEG renders ~5 s), ~13 s a
weekly issue -> ~9 h weekly fill + ~2.5 h student papers, i.e. ~2-3 Actions runs. HF paths: `nebraska/unl/{regions,
text,page_images,done}/s<YYYYmmdd-HHMMSS>_<n>.*` next to the pilot's LCCN-named files. The courtesy note to UNL
(draft 3) still says 2.5 s a request; update it to "at most one request a second" if sent.

## Staging new shards for the reading queue (2026-12-12)

The reader reads portal issues from `market_local/{bulk_regions,page_images}/portal/` on HF, built from the scrape
shards by `scripts/portal/reading_stage.py` (on main / claude/portal-reading; everything on HF up to 2026-12-12 was
staged by hand, see data/MANIFEST.md there). New shards are staged automatically by `scripts/portal/stage_new.sh
BUDGET SITE...`: it fetches reading_stage.py from main (else claude/portal-reading), runs `stage --sites ... --upload`
without `--force` (only source shards not yet staged; each staged shard is one atomic HF commit and shipped source
shards never change, so a run cut off by its budget is resumed by the next), under `timeout BUDGET` and `nice`, and
always exits 0. `STAGE_PORTAL=0` turns it off. Test: `scripts/tests/test_portal_stage_new.py`.

Where it runs: `scripts/nebraska/unl_gha.sh` calls it after the UNL fetch for **both** `unl adv`, in the time left
before the workflow's `timeout 19800` (5 min margin, at most 25 min); the exit code of the fetch (75 = refused) is
kept. This branch can only hook the UNL job: main's workflow runs `adv_scrape.py` directly. Once UNL is ALL_DONE its
job stops dispatching and Advantage shards would no longer be staged, so the durable fix is a step in main's
`.github/workflows/scrape_portals.yml` `scrape` job, after `work`, for adv and unl (and then drop the call from
unl_gha.sh, or keep it: staging is idempotent):

```yaml
      - name: stage new shards for the reading queue
        if: always() && steps.go.outputs.run == '1' && (matrix.site == 'adv' || matrix.site == 'unl')
        timeout-minutes: 25
        run: scripts/portal/stage_new.sh 1400 "$SITE"
```
(with the adv fetch budget lowered by ~0.4 h, `H=min(4.9, ...)` for adv, so the job's 345 min leave room.)

## Permission-request drafts (not sent)

### Draft 1 — Advantage Archives (covers both platforms)

To: info@advantagearchives.com
Subject: Research request: bulk access to Nebraska newspaper pages, 1870-1922 (public domain)

Dear Advantage Archives team,

I am an economist building a public, town-level dataset of farm-gate market prices (grain, livestock, butter, eggs)
in the United States from local newspapers, 1850-1922. The weekly "home markets" column of small-town papers is the
only source of these prices. Library of Congress' Chronicling America covers only some Nebraska towns; the archives you
host for Nebraska libraries fill many gaps.

We would like to read a **monthly sample** (one issue per paper per month) of the papers below, locate the market
column from the OCR text, and keep only that page. All pages requested were published before 1923 and are in the
public domain; our extracted price tables and code are published openly (GitHub and Hugging Face), with your archive
and the owning library credited as the source.

Your Community History Archive viewer is protected by a bot check, which we respect, and your terms do not address
automated access, so we are asking first. Would either of these be possible?
1. An export (e.g. page PDFs with their OCR text, or a list of page IDs per issue) for the titles and years below; or
2. Permission to fetch those pages automatically at a rate you set (we would suggest one request every few seconds,
   off-peak, identified by a User-Agent naming the project), through an endpoint you prefer.

Highest priority (town, title, years, archive):
- Niobrara: Niobrara Pioneer 1874-1904; Niobrara Democrat and Tribune 1885-1897 (niobrara.historyarchives.online)
- Neligh: Neligh Republican 1879-1887; Antelope Tribune 1887-1898; Neligh Leader 1896-1922
  (neligh.advantage-preservation.com)
- Osceola: Osceola Record 1876-1922; Polk County Democrat 1895-1922; Polk County Farmers Advocate 1882;
  Polk County Republican 1900-1902 (polkcountyne.advantage-preservation.com)
- Valentine: Valentine Reporter 1883-1884; Democratic Blade 1885-1888; Valentine Republican 1888-1922;
  Searchlight 1913-1918 (valentine.historyarchives.online)
- Bayard: Bayard Transcript 1895-1922 (bayardne.historyarchives.online)

Full list: every title on your Nebraska sites with issues from 1870-1922 in towns that Chronicling America does not
cover (about 5,200 paper-years across 67 sites); we can send it as a spreadsheet. In total this is roughly 60,000
issues, of which we would keep about one page each.

We are glad to follow any conditions you or the owning libraries set (rate, attribution, notice to each library), and
to share the resulting price series with them.

Thank you for considering this,
[name, affiliation, project URL: https://github.com/captgouda24/Newspaper-scans]

### Draft 2 — Ord Township Library

To: Ord Township Library (contact via ordlibrary.org)
Subject: Permission to download Ord Quiz PDFs 1895-1921 for a price study

Dear librarians,

Thank you for putting the Ord Quiz online. I am an economist assembling local farm prices (wheat, corn, hogs, cattle,
butter, eggs) from Nebraska newspapers, 1850-1922, into a free public dataset. Ord is one of the towns the Library of
Congress' Chronicling America does not cover.

May I download the monthly PDFs your page links for 1895-1900, 1907-1912 and 1919-1921 (123 files, about 2.8 GB)?
I would fetch them one at a time with pauses, once, and keep only the page with the local market report from one issue
per month. The Ord Quiz would be credited, with a link to your archive, in the dataset and any publication, and I
would be happy to send you the Ord price series.

With thanks,
[name, affiliation, project URL]

### Draft 3 — UNL Nebraska Newspapers (courtesy note)

To: Center for Digital Research in the Humanities, University of Nebraska-Lincoln (Nebraska Newspapers team, via
the site's Contact page)
Subject: Using the Nebraska Newspapers IIIF API for a price study — rate check

Dear Nebraska Newspapers team,

I am building a public dataset of local farm-gate prices from historical newspapers (1850-1922). Your site holds
titles that are not on Chronicling America — above all the Plattsmouth papers (Nebraska Herald 1865-1882 through the
Plattsmouth Journal), the Hemingford Herald (1895-1898), Přítel lidu, Wilberské listy and Ozvěna západu.

We are reading one issue per month of these titles through your IIIF and ALTO endpoints: about 1,900 issues, one
request at a time every 2.5 seconds, with a User-Agent identifying a research client; we keep the OCR and the image of
the market page only. Is that rate acceptable, and is there a preferred route (for example the `/data/` batch files)
we should use instead? Results are published openly with credit to UNL and History Nebraska.

Many thanks,
[name, affiliation, project URL]

### Draft 4 — City of Wayne

To: City of Wayne, Nebraska (Wayne Public Library / city clerk)
Subject: Access to the Wayne newspaper archive (1876-1922) for a research dataset

Dear Wayne staff,

I am an economist building a free public dataset of local farm prices from Nebraska newspapers, 1850-1922. Your
newspaper archive (newspapers.cityofwayne.org) holds the Wayne papers we lack from the Library of Congress. Could we
download, slowly and once, one issue per month of the Wayne Herald and its predecessors (Logan Valley Herald etc.) for
1876-1922 — keeping only the page with the local market report — or could you send us those issues' files? The city
and library would be credited in the dataset.

With thanks,
[name, affiliation, project URL]

## Decisions for the owner

1. Send drafts 1-4 (edit name/affiliation). Draft 1 is the one that matters: Advantage holds ~95% of the gap.
2. Ord: fetch after the library answers (2.8 GB), or treat robots.txt + public links as enough? (Recommendation: ask.)
3. UNL beyond the pilot (Czech titles Wahoo/Wilber/Clarkson, ~220 more issues, ~1 GB): open; go ahead after the pilot
   review?
