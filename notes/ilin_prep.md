# Preparing Illinois and Indiana (2026-12-10)

Owner, 2026-12-10: "Start work on preparing Illinois and Indiana. Like scraping images, because our readers greatly
outrun scraping." Goal later: a thick (twice-monthly, then weekly) local-market price panel for Illinois and Indiana,
mainly for Chicago's price gravity. Two parts: stage Chronicling America (CA) page images ahead of reading, and see what
the two state newspaper archives outside CA add.

**The queue's reading order is not changed.** Illinois and Indiana keep their place after the five focus states; the
queue-state index gets no layers 4/5 for them. Moving them forward, or adding them to `scope_order.py --weekly`, is a
separate owner decision (an ND/MN/IL priority change was declined before). Only staging is done early.

## Part A: Chronicling America staging

### What is staged

`scripts/markets/ilin_stage.py` computes, from a queue-state checkout, for every CA batch with Illinois/Indiana papers in
the market_local index (59 batches, 52 papers in 21 towns):

- `<batch>`: the monthly sample shard (month_rank 0 and screen issues), the same shard loc_prep's images job makes when
  it reaches the batch (claims on `loc-prep-claims` keep the two jobs from doing it twice);
- `<batch>.fill4` / `<batch>.fill5`: the weekly fill, computed with `scope_order.week_fill` on the two states' rows,
  i.e. exactly what `scope_order.py --weekly` would put in layers 4 (twice a month) and 5 (other weeks) if they were
  focus states (tested against scope_order itself), written into a **separate list** (`data/markets/ilin_staging/`), not
  the queue index. Unread issues only, and none in paper-decades the screen has closed. Decades still being screened
  are included: in Illinois and Indiana nearly all are (Indiana has no issue read yet), so some fill will turn out to be
  in decades the screen later closes. That is the price of staging ahead.
- Batches not yet pre-located are pre-located first (bulk OCR, `bulk_prelocate.process`, committed to main like
  loc_prep). 30 of 59 were pre-located on 2026-12-10.
- Multi-state batches whose rows carry focus-state fill get no fill shard from here (name clash with loc_prep's shards).

If the owner later adds the states to `--weekly`, loc_prep finds these `.fill4/.fill5` shards on HF and does not stage
them again; `staged_images.py` serves all of them to readers whenever the queue gets there.

### Counts (plan of 2026-12-10 11:23 UTC; `data/markets/ilin_staging/summary.json`, `shards.tsv`, `issues.tsv.gz`)

| | Illinois | Indiana | to stage |
|---|---:|---:|---:|
| monthly sample (rank 0) issues | 2,275 | 1,962 | 58 shards (1 already on HF), 3,872 issues, ~3,600 pages |
| twice-monthly fill (layer 4) | 2,056 | 1,779 | 54 shards, 3,703 issues, ~3,540 pages |
| weekly fill (layer 5) | 4,640 | 3,972 | 54 shards, 8,333 issues, ~7,930 pages |
| **total** | | | **166 shards, 15,908 issues, ~15,080 market pages** |

Pages are measured from bulk_regions where the batch is pre-located (11,970 issues: 0.91 market pages an issue) and
1.06 an issue elsewhere. At 4.5 MB a staged JPEG: **~68 GB on Hugging Face**; ~84 GB of jp2 downloaded from
tile.loc.gov (5.6 MB a page), ~15,100 jp2 requests plus up to one METS request an issue.

### Pace, sharing, ETA

- One job at a time on GitHub Actions: `.github/workflows/ilin_images.yml` (concurrency group `ilin-images`), one
  runner, honest User-Agent (bulk_images'), no other IPs.
- **15 storage/image requests a minute** (`--per-min`, capped at 15 in the workflow): the slot the Sanborn job had.
  With loc_prep's images job (120) the storage service stays at 135 of LoC's published 150 a minute even counted as one
  client. JSON stays at loc_rate's 15 a minute (only a few manifest/METS fall-backs use it).
- **Sanborn staging is paused while this runs**: the ilin job cancels a running `sanborn_images` run at start, and
  `sanborn_images.yml` skips its runs (no staging, no dispatch) while an `ilin_images` run is queued or in progress.
  Sanborn was idle anyway (last run ended 2026-12-10 07:44 UTC; its schedule is unreliable). When IL/IN is done, start
  Sanborn again by hand (Actions -> sanborn_images -> Run workflow) if its schedule does not.
- Obeys loc_prep's `block.json` and writes it on a LoC block (exit 75 from bulk_images), like loc_prep.
- Measured (first run, 2026-12-10, rank-0 shard in_bashir_ver02): 349 pages in 40 minutes, **~520 pages an hour** at
  15 requests a minute (2.75 MB a staged page there; the per-issue METS requests and transfer time take the rest of the
  budget). ETA: ~15,100 pages is **~29 hours of downloading**; the 29 batches still to pre-locate add ~20 minutes of CPU
  each (~10 hours, same job); so **~40 hours of job time, about 2-2.5 days** with 5.3-hour runs chained by the keepalive
  step. Order: rank-0 shards first (largest batches first), then twice-monthly, then weekly. With Sanborn paused the
  budget could go to 25 a minute (120 + 25 = 145 of 150), about 1.6x faster: an owner call (input per_min and the
  workflow's cap of 15).

### Run, watch, stop

- Run: Actions -> ilin_images -> Run workflow (inputs states, hours, per_min, max_shards). Chains itself while shards
  are left; schedule `53 */3 * * *` as backup.
- Watch: job log and artifact `ilin-logs-<run id>`; claims `images/<shard>` with owner `gha:<run>:ilin` on
  `loc-prep-claims`; `page_images: <shard>` commits on the HF dataset; `bulk_regions:` commits on main.
- Stop: repository variable `ILIN_CHAIN=0` (or disable the workflow), then cancel the running run (its claim goes
  stale after 6 h; partial pages are kept under `market_local/page_images/_partial/` and resumed).
- Locally: `python3 -I scripts/markets/ilin_stage.py plan --wt <queue-state worktree>` (counts, writes
  `data/markets/ilin_staging/`); `... status FILE` (read-only). Tests: `python3 scripts/tests/test_ilin_stage.py`.

## Part B: state archives outside CA

Neither archive had been looked at by the project before (no scraper, note or manifest entry).

### Illinois Digital Newspaper Collections (IDNC, idnc.library.illinois.edu)

- Veridian site (University of Illinois Library, Illinois Newspaper Project). About 118 titles / 1.49 M pages by one
  undated count (1.2 M pages in an older announcement). NDNP-funded Illinois titles are also on CA (`iune_*` batches).
- **Access for programs: every request, `robots.txt` included, gets a Cloudflare managed challenge** ("Just a moment...",
  JavaScript required), from this session's address on 2026-12-10. WebFetch got 403. `digital.library.illinois.edu`
  (the Library's digital collections, which lists an IDNC collection) answered 403 too. So robots.txt, rate limits and any
  OAI/IIIF/bulk endpoint could not be read. We did not try to get round the challenge (no browser automation, no other
  addresses).
- Terms: the IDNC site says its collections are "free to search, free to browse, and free to download". The Library's
  policy "Free and Open Use of Online Public Domain Reproductions, Metadata" (library.illinois.edu/geninfo/?p=5122):
  "Researchers may make free and open use of Library-digitized public domain materials and accompanying metadata", no
  fee, attribution requested; it does not cover non-public-domain items, and the Library's IDNC policy page says
  "coming soon". Pre-1928 issues are public domain; later ones are there by publisher permission. So **redistributing
  pre-1923 page images looks allowed by the Library's policy**, but bulk downloading is blocked by the site's bot
  protection, which we respect.
- Titles (`data/portal/idnc/titles.tsv`, from the IDNC title list as published in theancestorhunt.com's Illinois
  summary, read 2026-12-10, unverified, date ranges only, no issue counts): 412 titles, 235 with years in 1870-1922 in 84
  towns. **120 titles in 70 towns with no CA paper at all** (CA has Illinois titles in 28 towns, 11 in the market
  index); 9 of these towns within 75 miles of Chicago (Naperville, Sandwich, Sycamore, De Kalb, St. Anne, Rochelle,
  Forest Park, Berwyn, North Chicago/Great Lakes) and 38 within 150 miles (e.g. Princeton, Sterling, Rock Falls, Lacon,
  Henry, Toluca, Tampico, Kewanee, Bloomington, Urbana, Galena, Gibson City). Long weekly runs in market towns:
  True Republican (Sycamore 1865-1968), Naperville Clarion (1870-1969), Sandwich Argus (1878-1918), Franklin Reporter
  (Franklin Grove 1878-1922), Tolono Herald (1878-1927), Stockton Herald (1888-1919), Warren Sentinel (1866-1935),
  Monmouth Daily Atlas, Macomb Journal (1861-1909), Weekly Pantagraph (Bloomington 1883-1916), Mount Carmel Register
  and Republican, Canton Weekly Register (Canton is a CA town). Plus Chicago farm and livestock papers (Prairie Farmer,
  Farmers' Review, Western Rural, Chicago Live Stock World) that print Chicago, not local, prices.

### Hoosier State Chronicles (HSC, newspapers.library.in.gov)

- Veridian site of the Indiana State Library (also Indiana's NDNP awardee: the `in_*` batches on CA). 186,601 issues /
  1,589,638 pages 1804-2018 by the Library's own count.
- **Same Cloudflare managed challenge on every request, robots.txt included**; the HSC blog
  (blog.newspapers.library.in.gov) reset the connection. No terms-of-use page found; the Library's blog only gives
  general fair-use / public-domain guidance and advises consulting it before republishing. **Redistribution terms are
  unclear.**
- Titles (`data/portal/hsc/titles.tsv`, from theancestorhunt.com's Indiana summary, same caveats): 321 titles, 137 with
  years in 1870-1922 in 43 towns. **96 titles in 33 towns with no CA paper** (CA: 17 Indiana towns, 10 in the market
  index); 3 within 75 miles of Chicago (Plainfield's Hendricks County Union is mis-geocoded to a northern Plainfield;
  Walkerton, Rensselaer) and 13 within 150 miles (Rensselaer with 13 titles 1868-1920, Nappanee, Syracuse, Ligonier,
  Lafayette, Orland, Waynetown, Crawfordsville, New Richmond, Lebanon). Long runs: Greencastle (13 titles 1853-1968),
  Decatur (9 titles 1857-1964), Crawfordsville Weekly Journal (1853-1902), Columbus, Franklin Evening Star (1885-1914),
  Plymouth (many titles 1851-1919), Liberty Herald.
- The listing probably misses titles added recently, and towns were geocoded to the first GNIS place of the name in the
  state, so a few distances are wrong.

### What is staged or running for Part B

Nothing is downloaded from either site: their bot protection refuses automated clients, and HSC's terms are unclear.
Only the two title manifests are committed. **Owner decision:** ask the libraries for bulk access (e.g. a Veridian
bulk OCR/image export, an allow-listed User-Agent or IIIF endpoint) and confirm redistribution on our public HF dataset:
IDNC idnc@library.illinois.edu (Illinois Newspaper Project); HSC via the Indiana State Library's digital newspaper
program. With permission, a scraper in the pattern of `scripts/portal/unt_scrape.py` (claim-ordered monthly sample,
resumable shards to `portal/<site>/` on HF, one job per site in `scrape_portals.yml`) would be the next step.
