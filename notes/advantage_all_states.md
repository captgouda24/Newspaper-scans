# Advantage Archives, every state (2026-12-13, branch `claude/adv-all-states`)

The older Advantage platform (`<name>.advantage-preservation.com`, ASP.NET; every host is one server, 20.9.56.175)
was scraped for Nebraska only. This branch extends the inventory, the claim-ordered sample and the scrape to every
host of every state, and shares the fetch among volunteers' machines (`adv_fetch`, below). Rules kept: the newer
platform (`*.historyarchives.online`, Cloudflare Turnstile) is never fetched; a host that answers 301 to it is
"moved"; 302 to `/Error/WebsiteNotFound` is "not found"; 401/403 is "restricted". robots.txt names only Twitterbot.
User-Agent `newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)`; >= 3 s between
requests; nothing past a challenge. The Iowa inventory (branch `claude/iowa-sources`, commit `b4a4f9b461b`,
`notes/iowa_sources.md` there) is reused as it is, not redone.

## Files

| file | what |
|---|---|
| `scripts/portal/adv_inventory.py` | `candidates` (names to probe: known host lists, state hubs, `<county>county` for every state, bare incorporated places of the Census 2020 gazetteer), `run` (probe with one GET each, then title metadata of live hosts: home page, browse facets, page-file names; resumable), `iowa-run` (the Iowa branch's files as a run), `build` (merge runs into the three files below) |
| `scripts/portal/adv_places.py` | town / county / coordinates (GNIS gazetteer of the title's state; fallbacks: title words, a county the title names, host name, county mean), Chronicling America match (same state and town, title Jaccard >= 0.5 and a shared non-place word), newspaper filter |
| `data/portal/adv/hosts.csv` | 491 probed names that exist (live / moved / restricted / other), with state, town, county, coordinates, title counts, how found |
| `data/portal/adv/titles_all.tsv` | 4,506 titles: years, pages, state, town, county, lat/lon (`place_src`), language, newspaper flag, pages and years in the window, `page_names` (`town/date` or `scan`), `meta` (`browse`: metadata read; `home`: home-page list only), CA match (`ca_lccn`, `ca_title`, `ca_years`) |
| `data/portal/adv/title_years.tsv.gz` | 15,752 title-years with page counts (browse facets) |
| `data/portal/adv/sample.tsv.gz` | 177,216 title-months in claim order (below) |
| `scripts/portal/adv_scrape.py` | `sample` (all states), `fetch` (`--states`, `--hosts`, `--sample`), `fetch-block` (one `adv_fetch` task) |
| `scripts/portal/adv_fetch.py` | the cooperative fetch: `work`, `blocks`, `publish` |

## Hosts by state

Probed so far: the Iowa run (6,154 names: Iowa places, counties, the earlier list and the owner's directory markers)
and 321 names of this run (every known host name of earlier lists, 144 state hubs). Live = older platform, answers 200.
Moved = 301 to the newer platform. Gone = a name from a host list that now answers "website not found" (only names
known to have existed count; 5,973 guessed names that do not exist are not "gone").

| state | live | moved | restricted (401/403) | gone |
|---|---|---|---|---|
| Iowa | 187 | 18 | 0 (+11 closed in the Iowa note, state not in their page names: in "?" here) | 0 |
| Nebraska | 58 | 2 | 0 | 7 (blair, dwight, fallscity, keenene, niobrara, valentine, wisnerheritagemuseum) |
| Massachusetts | 62 | 0 | 1 | 0 |
| Connecticut | 16 | 0 | 0 | 1 (ansonia) |
| New York | 13 | 0 | 0 | 0 |
| New Jersey | 12 | 0 | 0 | 0 |
| North Dakota | 11 | 3 | 0 | 0 |
| Illinois, Kansas | 8 each | 0 | 0 | 0 |
| New Hampshire | 7 | 0 | 0 | 0 |
| Texas | 6 | 0 | 0 | 0 |
| South Dakota | 5 | 0 | 0 | 1 (parkstonsd) |
| Pennsylvania | 4 | 0 | 0 | 0 |
| Kentucky, Maryland, Ohio | 3 each | 0 | 0 | 0 |
| Georgia, Idaho, Louisiana, Maine, Montana, Rhode Island | 2 each | 0 | 0 | 0 |
| Alaska, Missouri, Nevada, Oklahoma, Oregon, Virginia, Wisconsin | 1 each | 0 | 0 | 0 |
| Arkansas | 1 | 1 | 0 | 0 |
| Mississippi | 1 | 0 | 1 | 0 |
| state unknown | 22 | 4 | 8 | 0 |
| **all** | **449** | **28** | **10** | **9** (+4 "other": no answer / 5xx) |

No live host was found in the other 19 states and DC, but only their hubs were probed: see "Not done".
State: the most frequent state of the host's page-file names; else the state the name was a candidate for; else a
guess from the name. "State unknown": Iowa-run names with no title in the window (e.g. avon = Avon Lake, bangor).

## Inventory beyond Chronicling America

Pages of newspaper title-years (browse facets) not left to CA (a title-year CA has with >= 12 issues is CA's), by
state and decade. Titles read so far have facets for 1870-1922 only (the Iowa run's window); see "Not done".

| state | all | 1870s | 1880s | 1890s | 1900s | 1910s | 1920-22 | title-years | pages on CA |
|---|---|---|---|---|---|---|---|---|---|
| Iowa | 4,461,939 | 157,886 | 393,625 | 802,965 | 1,285,459 | 1,394,441 | 427,563 | 10,916 | 53,723 |
| New York | 345,469 | 12,536 | 26,671 | 56,717 | 75,526 | 127,293 | 46,726 | 627 | 0 |
| Massachusetts | 255,514 | 17,994 | 28,141 | 41,135 | 69,408 | 78,912 | 19,924 | 615 | 0 |
| New Hampshire | 240,256 | 28,451 | 32,761 | 57,671 | 51,118 | 51,542 | 18,713 | 353 | 0 |
| Illinois | 238,162 | 7,310 | 21,374 | 47,259 | 83,596 | 63,403 | 15,220 | 520 | 0 |
| Kansas | 130,796 | 4,875 | 15,227 | 23,490 | 36,345 | 40,132 | 10,727 | 451 | 0 |
| Missouri | 89,411 | 0 | 5,598 | 11,724 | 23,740 | 37,823 | 10,526 | 77 | 0 |
| Nebraska (beyond the 2026-12-09 sample's titles) | 81,272 | 0 | 1,384 | 13,823 | 26,300 | 30,900 | 8,865 | 257 | 0 |
| Texas | 60,176 | 4,428 | 3,072 | 3,001 | 20,703 | 20,277 | 8,695 | 131 | 0 |
| Maine | 57,078 | 4,281 | 4,986 | 15,443 | 18,801 | 11,076 | 2,491 | 126 | 0 |
| Ohio | 55,456 | 1,472 | 6,382 | 8,956 | 18,847 | 13,945 | 5,854 | 117 | 0 |
| North Dakota | 27,649 | 0 | 2,404 | 4,369 | 6,339 | 11,191 | 3,346 | 78 | 0 |
| Wisconsin | 19,884 | 1,118 | 4,062 | 4,214 | 4,225 | 4,574 | 1,691 | 53 | 0 |
| Rhode Island | 18,453 | 2,090 | 2,157 | 3,407 | 4,330 | 4,904 | 1,565 | 54 | 2,943 |
| Idaho | 14,341 | 0 | 0 | 1,924 | 965 | 8,972 | 2,480 | 35 | 0 |
| New Jersey | 13,870 | 2,080 | 2,087 | 2,521 | 2,097 | 3,688 | 1,397 | 59 | 0 |
| Louisiana | 13,606 | 220 | 1,532 | 322 | 7,420 | 3,045 | 1,067 | 51 | 1,991 |
| Georgia | 13,145 | 0 | 912 | 2,507 | 3,783 | 4,491 | 1,452 | 41 | 4,605 |
| Nevada | 7,920 | 0 | 0 | 0 | 0 | 3,584 | 4,336 | 15 | 4,955 |
| Kentucky, Alaska, Oregon, Connecticut, DC, Pennsylvania | 7,101 | 238 | 197 | 481 | 467 | 3,809 | 1,909 | 63 | 16,147 |
| **all** | **6,151,498** | 244,979 | 552,572 | 1,101,929 | 1,739,469 | 1,918,002 | 594,547 | 14,639 | 92,799 |

Titles known only from their host's home page (metadata not read yet; `meta` = `home`), newspapers with years in
the window: 1,402 titles, 11.6 million pages over all their years (Massachusetts 225 titles / 4.17 M pages, Nebraska
570 / 3.30 M (323 of them the 2026-12-09 sample's titles), Pennsylvania 55 / 1.14 M, Iowa 106 / 0.87 M (86 start
before 1870), North Dakota 140 / 0.64 M, Connecticut 210 / 0.51 M, South Dakota 28 / 0.35 M, Montana 2 / 0.20 M, New
Jersey 32 / 0.20 M, others 0.3 M); 327 of them start before 1870. 62 of the 4,506 titles match a CA title.

## Sample (`adv_scrape.py sample`)

Nebraska's 2026-12-09 rows (19,284) are kept as they are. Every other newspaper title with read metadata adds one
title-month per month of each year with >= 40 pages in the facets, years from `scripts/markets/years.py` (no lower
bound), except title-years CA holds (>= 12 issues: 210 dropped), non-newspapers (261 titles) and titles whose page
files are named `scan_<dates>_<n>` (47: no town or date in the name; another dating method is needed). Columns add
`state`, `st`, `county`, `group` (0 Nebraska, 1 Iowa, then states by their layer-1 gap count) and `in_ca`. Claim
order: group, layer, gap, year, host, title, month. 177,216 title-months: Iowa 116,412, Nebraska 21,336, Massachusetts
7,176, New York 7,164, Illinois 5,676, Kansas 5,208, New Hampshire 4,176, Maine 1,500, Texas 1,476, Ohio 1,368,
Missouri 924, North Dakota 888, New Jersey 684, Rhode Island 648, Wisconsin 636, Louisiana 516, Georgia 468, Idaho
408, Nevada 180, Oregon 120, Alaska 96, Kentucky 96, Connecticut 60. Every sampled title has coordinates except
Petersburg Weekly Report (Alaska, 96 months) and a 12-month Iowa "Board of Education" title (reading_stage's own
gazetteer fallback places them by host).

`fetch` takes `--states` / `--hosts`; manifests carry state, county and `in_ca`; the town-decade screen keys on
(state, town, decade). `reading_stage.py`: Nebraska and Iowa issues go to `markets_portal` (Nebraska first), the
other states' to a new source `markets_portal_adv` placed after CA's focus states; titles get town, state, county
and coordinates from `titles_all.tsv` (else the state's gazetteer); `.github/scripts/portal_titles_fix.py` and
`portal_queue.sh` handle `portal_adv_titles.json`.

End-to-end test (local, 2026-12-13 07:42): host casey (Iowa), 25 units, 9 issues, 11.89 requests per issue at a
fixed 3 s pace, two shards written to a local folder (`ADV_SHIP_DIR`) in the HF layout; manifests carry Iowa /
Guthrie; `reading_stage` selects 5 of the 9 issues and places them at Casey, Guthrie County; pages render
(3614 x 5578, 1-bit).

## Cooperative fetch: `adv_fetch` (owner, 2026-12-13)

A queue task type claimed through `scripts/queue.py` like readings. A task is one host and a block of title-months
(consecutive units of that host in the fetch order, up to ~480 estimated requests, ~24 minutes at 3 s).

- `adv_fetch.py publish` (or `work --publish`, and any worker that finds no open block) plans as `adv_scrape.py
  fetch` does (HF done lists, town-decade screen, Nebraska, Iowa, then the rest) and puts the next 400 blocks on
  queue-state as `adv_fetch/blocks.jsonl.gz` (56 KB). Only `claim --type adv_fetch` reads it.
- `queue.py claim --type adv_fetch`: **at most `ADV_FETCH_CAP` = 5 open claims across all clients** (owner,
  2026-12-13: 5 clients at a fixed 3 s each, ~1.7 requests/s at the server; it was 3 = 1 request/s; env
  `QUEUE_ADV_FETCH_CAP` or the constant changes it); a claim takes one of the cap's slots
  (`adv_fetch/slots/<k>.json`) and its host's lock (`adv_fetch/hosts/<host>.json`), so two machines racing for the
  last slot or the same host conflict on push and only one wins (tested with real git). One open claim per host.
  A claim not heartbeated for 45 minutes expires and frees its slot. Cap refusals are counted like CLAIM CAP hits
  and recorded with the machine's next done record (`claim_cap`).
- `adv_scrape.py fetch-block`: fixed 3 s between requests, the honest User-Agent, redirects followed only within
  `*.advantage-preservation.com`; any 429, 503, answer slower than 10 s, no answer, 403, challenge page or redirect
  off the platform stops it at once (ships what it has, exit 75). Shards go to HF as the Actions job's
  (`portal/adv/{pages,ocr,regions,done}/`), names `<time>_<n>_<task hash>` so clients never collide.
- `queue.py adv-signal` (the worker calls it on exit 75): in one commit, releases the claim, pauses every adv_fetch
  claim for everyone (`adv_fetch/pause.json`: 15 minutes, doubling for each further signal within 6 hours, at most
  6 hours; Retry-After if longer; 403 / challenge / moved: 6 hours) and appends `adv_fetch/signals.csv`. Running
  workers see the pause at their next heartbeat (every 5 minutes) and stop (exit 76, claim released).
- `queue.py done` for an adv_fetch task records `shards` (and `host`) in the done record.
- `adv_fetch.py work --who "<name>" [--hours H]`: claim, fetch, heartbeat, done / signal / release, repeat; waits
  out a pause or a full cap. It needs the volunteer's OWN Hugging Face token with write access (a read token is
  refused) and stops before claiming if there is none; reading tasks never need a token.
- Uploads without the project's token (owner, 2026-12-13): a volunteer's shards go to their own public dataset
  `<their HF user>/newspaper-scans-shards` (`adv_scrape.ship_repo`, created on first use; `ADV_SHIP_REPO` picks
  another of theirs). The done record carries `uploads` (repo, path, sha256, bytes of every file) and `shard_repo`,
  and `done` also writes `adv_fetch/pending/<id>.json`. `.github/workflows/adv_mirror.yml` (every 30 min, the
  repository's `HF_TOKEN`) runs `scripts/portal/adv_mirror.py`: checks the record (only `portal/adv/` paths of
  that task's shards, never a captgouda24 repo as source), downloads each file without a token, checks size,
  sha256 and that the done list is the task's host, copies them in one commit to `captgouda24/newspaper-ads-data`
  `portal/adv/` (never overwriting a different file), moves the record to `adv_fetch/mirrored/<id>.json`
  (`mirrored` or `rejected` with the reason; files not there yet wait up to 12 runs) and stages the copied shards.
  New block lists (`adv_fetch.py publish`) count units in pending volunteer shards as done.
- GitHub Actions' adv job runs the same worker (`--who "GitHub Actions (adv_fetch)" --publish --parallel 3`): three
  capped clients (3 of the 5 slots; volunteers share the other 2, or more when the job is between runs), so with no
  volunteer at all the job keeps ~1 request/s on Nebraska's blocks, which come first (owner, 2026-12-13: Nebraska
  issues must never stop flowing). `scripts/portal/nebraska_guard.py` (portal_queue and every adv/unl scrape job)
  raises a loud `::error::` when markets_portal has < 500 unclaimed Nebraska issues while Nebraska work is unfetched
  or unstaged, and portal_queue writes it to queue-state `portal_guard.json` (status.json `portal_guard`);
  portal_queue also stages adv/unl (then tx/ok/fl/sc) shards itself before building the index. Each client runs at
  the same fixed 3 s (the old adaptive pace from 1 s is gone from Actions); it uploads
  straight to the project's dataset (`ADV_SHIP_REPO`) and pushes to queue-state with the job's token
  (`QUEUE_REPO_URL`).

Expected wall time (remaining sample 2026-12-13: 157,964 monthly units, plus 10,234 rest-of-month units the screen
has opened in Nebraska so far; ~3 s per request; 11.9 requests per issue, ~2 per empty month, ~36 per rest-of-month
unit; share of months with an issue 0.67 as in Nebraska, or 0.36 as in the casey test):

| clients | requests/s at the server | monthly sample | + Nebraska weekly fill so far |
|---|---|---|---|
| 1 | 0.33 | 31-47 days | 43-60 days |
| 3 | 1.0 | 10-16 days | 14-20 days |
| 5 (cap since 2026-12-13) | 1.67 | 6-9.5 days | 9-12 days |

Weekly fill for the other states is not in these figures (it is opened by the screen as it goes). The owner raised
the limit on 2026-12-13 from 1 request/s (3 clients) to ~1.7 requests/s: cap 5, a fixed 3 s per client; any sign of
strain (429, 503, slow, 403, challenge) still pauses every client.

## Not done / blockers

1. **One client at a time.** The Actions adv job (before 2026-12-13: adaptive pace >= 1 s; now a capped 3 s client) runs almost all the time (each run
   dispatches the next), so any other client is a second one. This run's inventory was stopped at 07:55 UTC once that was clear;
   from its start at 07:19 it had overlapped Actions adv jobs (at 3 s), as had the 25-unit casey test (~4 minutes).
   What is left needs a window with no other client, or to run as one of the capped `adv_fetch` clients:
   - title metadata (browse facets, page-file towns) for the 157 live hosts found in this run (their titles are in
     `titles_all.tsv` from the home pages only, `meta` = `home`): ~1.5 h of requests;
   - facets before 1870 for Iowa-run titles (`extra_titles`; 86 Iowa titles start before 1870);
   - 12,764 candidate names not probed (1,743 counties, 11,021 places, all states but Iowa): ~11 h at 3 s.
   The run folders were scratch and are gone; to go on: `adv_inventory.py iowa-run` (the Iowa branch's files as a
   run), `candidates --out DIR --skip-probe <iowa run>/probe.tsv`, `run --out DIR --hours H --iowa-runs <iowa run>`
   (re-probes this run's 321 names first, ~16 min), then `build --runs <iowa run> DIR` and `adv_scrape.py sample`.
2. 47 titles (44 in Iowa) have `scan_<dates>_<n>` page files with no town or date: excluded from the sample until
   they are dated another way.
3. Volunteers need their own Hugging Face write token (their own dataset; see above); without one `work` stops
   before claiming.
4. `adv_scrape.py fetch` (by hand only now) still paces adaptively from 1 s; every Actions and volunteer client uses
   fetch-block at a fixed 3 s.
