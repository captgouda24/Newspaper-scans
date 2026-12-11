# Sanborn maps: manifest and image staging (2026-12-10)

Preparation for reading Library of Congress Sanborn fire insurance maps.

**Where the data lives (since 2026-12-11): the public HF dataset
[`captgouda24/sanborn-maps`](https://huggingface.co/datasets/captgouda24/sanborn-maps)**, moved there from
`captgouda24/newspaper-ads-data` (`sanborn/`, now removed; every file checked by size and sha256 before removal).
Layout and dataset card source: `data/sanborn/hf_dataset_card.md` (READMEs of the reserved output folders:
`data/sanborn/hf_folders/`); the move: `scripts/sanborn/migrate_to_sanborn_maps.py`.

| path in sanborn-maps | what |
|---|---|
| `manifest/manifest_<state>.csv.gz`, `SUMMARY.csv`, `sheets.parquet` | sheet manifest, 59 states (sheets.parquet: all in one typed table) |
| `images/<state>/<item>.tar` | one tar per atlas, `<item>/index.jsonl` + `<item>/<sheet:04d>.jpg`; markers `.failed.json`, `.rights.json` |
| `index/staged/<state>.parquet` | sheet-level offset index: per staged sheet the tar path, byte `offset` and `size` of the JPEG inside it, sha256, plus the index.jsonl fields; one HTTP Range request on `resolve/main/<tar>` fetches a sheet |
| `georef/`, `footprints/`, `labels/`, `gold/` | reserved for outputs (planned schemas in their READMEs) |

The old per-atlas sidecars `<item>.index.jsonl` are folded into `index/staged/` (each tar still carries its
`index.jsonl`). The offset index is rewritten per state in the same commit as the tars it describes (read from HF,
rows of the new atlases replace any older ones, written back); only one staging job runs at a time. The extraction schema and gold set come later;
this note covers the sheet manifest and the image staging. Earlier work (sources, prior research, the Avoca pilot) is
on branch `claude/sanborn` (`notes/sanborn_plan.md` there).

## Rights

LoC's statement, served in every item record (`item.rights`) and on
https://www.loc.gov/collections/sanborn-maps/about-this-collection/rights-and-access/ (read through the loc.gov JSON API
from a GitHub runner, 2026-12-10): "The content of the Library of Congress online Sanborn Maps Collection is in the
public domain and is free to use and reuse. Credit Line: Library of Congress, Geography and Map Division, Sanborn Maps
Collection." The LoC Labs data package README says the same. LoC put online the atlases published before 1923 and later
ones whose copyright was not renewed; so the whole online collection (35,119 atlases in the bulk package) is public
domain and redistributable, including the post-1930 editions online.

Safeguards in `stage_images.py` all the same:
- an item is staged only if its own record says "public domain" and is not access-restricted; otherwise it gets
  `sanborn/images/<state>/<item>.rights.json` and is never staged;
- an edition after 1930 is staged only with its item record in hand (if www.loc.gov refuses, it waits for a later run);
  editions of 1930 or earlier are public domain by term in any case;
- editions of 1930 or earlier are staged first in each state.

## Manifest

`scripts/sanborn/build_manifest.py` builds one row per online sheet from LoC's bulk "Sanborn Maps data package"
(https://data.labs.loc.gov/sanborn/, public S3 bucket `loc-sanborn-maps`): per state `metadata.json` (one record per
atlas) and `manifest.txt` (one line per sheet). Not the JSON API: www.loc.gov answers this environment with a
Cloudflare challenge, and the API allows 20 requests a minute (35,000 item records would take more than a day); S3 is
LoC's bulk route and costs nothing against the loc.gov limits. The package dates from 2024 (35,119 digitized atlases;
loc.gov listed 35,167 online on 2026-12-10, so about 48 newer atlases are missing).

Columns: state, county, city, place_subjects (LoC location terms), date, year, title, item_id, item_url, sheet,
n_sheets, iiif_service, jp2_url, id_source, width, height, s3_jpg, s3_bytes, s3_md5, lat, lon, market_issues, order.
- Sheet ids are **derived**: sheet 1's IIIF id from the package plus the position (most atlases number 0001..N, some
  0000..N-1; both handled). 34,360 sheets (7.8%) have no IIIF preview in the package, so no derived id. The staging
  job replaces derived ids by the exact ones from each item record (`item.resources[].files`: jp2 URL, IIIF service,
  width, height) and writes those, with exact pixel sizes, into the staged index. Width/height are empty in the
  manifest (the bulk package has no per-sheet size).
- `market_issues`: issues in the market_local index of newspapers published in the town (`data/sanborn/market_towns.csv`,
  from `queue-state:tasks/sources/index_markets_local.tsv.gz` and `data/ads/issue_index/ca_titles.json`). Dun coverage is
  not joined: the Dun town index exists only for a few Iowa test pages.
- `order` (claim order): Kansas, Nebraska, Iowa, Ohio, Michigan, then the other states; within a state, editions of
  1930 or earlier first, then towns with market_local newspapers (most issues first), then the rest; editions oldest
  first within a town.
- Where: the five focus states in the repo (`data/sanborn/manifest/manifest_<state>.csv.gz`, 2.8 MB) and all 59
  states and regions on HF `captgouda24/sanborn-maps` (`manifest/`, 19 MB, plus `manifest/sheets.parquet`, 15.5 MB;
  `build_manifest.py --upload` refreshes them); `data/sanborn/manifest/SUMMARY.csv` per state.

| | atlases | towns | sheets | sheets 1870-1925 | years |
|---|---|---|---|---|---|
| Kansas | 964 | 219 | 6,938 | 5,620 | 1883-1957 |
| Nebraska | 525 | 116 | 3,292 | 2,854 | 1883-1962 |
| Iowa | 1,181 | 327 | 8,868 | 6,690 | 1883-1962 |
| Ohio | 1,754 | 369 | 30,818 | 18,979 | 1868-1961 |
| Michigan | 1,372 | 308 | 16,638 | 11,765 | 1883-1958 |
| **Five states** | **5,796** | **1,339** | **66,554** | **45,908** | |
| **National** (59 states/regions) | **35,119** | **8,879** | **440,152** | **296,231** | 1867-1963 |

Towns are (county, city) pairs. In the five states, 131 towns (19,202 sheets) have newspapers in the market_local
reading.

## Image size

Sheets are about 6450x7650 px (300 dpi). Tested on Salina KS 1905 sheet 9 (business district), Topeka 1913 sheet 10,
Avoca IA 1920 sheet 3: JPEG quality 85 from the jp2 master.

| stored size | bytes a sheet (3 sheets) | labels |
|---|---|---|
| full 6450 px | 3.7-4.9 MB | all legible |
| 75% (4838 px) | 2.4-3.1 MB | all legible |
| **50% (3225 px)** | **1.33-1.60 MB** | **all legible**: "Gro", "Tob&Cig", "Carptr.", "D", "(IR.CL)", "1 1/2", wall heights "16/12", "6 GAL TANK IN BUILDG", "Cobb" |
| 25% (LoC's S3 bulk JPEGs, 1613 px) | 0.37 MB | blurred: "Cobb", "GASOL ENG", wall heights unreadable |

Chosen: **50% of full linear size, quality 85** (about 1.5 MB a sheet on dense business sheets; residential sheets
are lighter). Totals at 1.5 MB: five states 66,554 sheets = about **100 GB**; national 440,152 = about **660 GB**
(full size would be about 290 GB and 1.9 TB). A reader that needs more can fetch a full-resolution region from the
sheet's IIIF service (recorded per sheet). Crops used for the check: not committed (scratch).

## Staging

`scripts/sanborn/stage_images.py`, run by `.github/workflows/sanborn_images.yml` (paused by the owner on 2026-12-10;
**resumed on 2026-12-11 at the owner's request**, writing to `captgouda24/sanborn-maps`; since 2026-12-11 the pace
follows the budget modes below: 120 jp2 requests a minute while the newspaper prep is stopped, else 15);
pattern of `bulk_images.py` / `loc_prep.yml`: one tar per atlas, `images/<state>/<item>.tar` on `captgouda24/sanborn-maps`
holding `<item>/<sheet:04d>.jpg` and `<item>/index.jsonl` (item, sheet, file, width, height, bytes, src_width,
src_height, src_bytes, jp2_url, iiif_service, id_source, state, county, city, date, title, note), and in the same commit
the state's offset index `index/staged/<state>.parquet` (those fields plus tar, offset, size, sha256, read back from
the finished tar). Per-file uploads would be 440,000 files; one tar per atlas is 35,000 (largest folder: New York,
2,522). Shards are committed together every 15 minutes. Resumable and idempotent: shards on HF are skipped and never
overwritten (checked again before each commit; at most every 15 minutes, or at 4 GB of pending tars, which at 120 a
minute still leaves the 15-minute clock in charge, so a faster run does not grow the HF history faster per commit); nothing partial is uploaded; a failing atlas gets a `.failed.json`
count and is given up after 3. Staged on 2026-12-11: 134 Kansas atlases, 1,928 sheets, 2.7 GB.

### LoC budget: two modes (owner's decision, 2026-12-11)

LoC publishes 150 storage requests a minute. The owner is stopping the newspaper prep (loc_prep, whose images job
takes up to 120 a minute) and moved that budget to Sanborn:

| mode | when | Sanborn jp2 / min | total with the others |
|---|---|---|---|
| **high** | repository variable `LOC_PREP_CHAIN` = `0` **and** no loc_prep run queued or in progress (GitHub API) | **120** | 120 + ilin_images 15 = 135 |
| **low** | otherwise, and whenever this cannot be checked (API error, not on Actions) | 15 | loc_prep 120 + ilin 15 + 15 = 150 |

- `stage_images.py` (`budget_limit`, `effective_rate`, `Budget`) decides at start and re-checks on a background thread
  every minute in high mode, every 5 minutes in low mode. A loc_prep run that starts or queues, or the variable no
  longer being `0`, drops the pace to 15 at once (requests already waiting for a slot take a new, slower one). The
  variable is read through the API every 5 minutes where the job's token may read it, otherwise its value at job
  start (vars are fixed then); a restarted loc_prep is caught by the run check either way.
- The workflow input `per_min` (default 120, at most 120) can only lower the rate: rate = min(input, mode limit).
- Item records (www.loc.gov JSON API, published limit 20 a minute): **15 a minute in high mode** (owner's approval,
  2026-12-11; never more), 6 in low mode. They switch together with the image pace (a drop to low applies at once,
  also to requests waiting for a slot); `--json-per-min` can only lower it. Fetched one atlas ahead, so they overlap
  downloads. The 429/CAPTCHA back-off is unchanged.
- One job on one runner (concurrency group `sanborn-images`, no matrix), honest User-Agent, never other IPs, runners
  or sessions. `scripts/loc_rate.py` also caps storage at 120 a minute on the machine.
- ilin_images (15 a minute) runs alongside in both modes; the old "Yield to IL/IN staging" gate is gone.
- **Runner slots.** Every 5 minutes the job asks the GitHub API whether a loc_prep job is queued for a runner; if so it
  stops after the current atlas and does not dispatch its successor (its schedule, every 2 hours, starts it later).
- **Blocks.** It backs off while loc_prep's `block.json` (branch `loc-prep-claims`) is set and never writes that
  marker. A second 429/CAPTCHA within an hour stops it (exit 75) without dispatching a successor.

### Speed

Conversion decodes the JPEG 2000 at half resolution directly (OpenJPEG reduce=1 via Pillow's
`Jpeg2KImageFile.reduce`): the decoder stops at the 50% wavelet level instead of decoding the full 6450 px sheet and
resizing. Output size is unchanged (`target_size`: round(w/2); OpenJPEG gives ceil(w/2), so odd widths get a one-pixel
resize). Measured on a 6450x7650 lossy jp2 (5.9 MB, made from a staged Abilene 1884 sheet, 2026-12-11): **3.8 s -> 1.5
s of CPU a sheet (2.6x)**; same mean brightness, mean absolute difference 1.9 grey levels from the old path, labels
identical by eye (the reduced decode is if anything slightly crisper). 4 processes: 61 -> 151 sheets a minute. On a
4-vCPU runner the pool (one process per CPU, 2 x CPUs + 4 download threads) should keep up with 120 a minute; real LoC
masters may decode at a different speed (the run log prints sheets/min and the budget mode per atlas).

- Low mode: 15 sheets a minute = 900 an hour.
- High mode: up to 120 a minute = 7,200 an hour. Each atlas needs one item record, so at 15 records a minute the
  ceiling is min(120, 15 x sheets an atlas). Upper bounds (per-atlas overhead and real decode speed will take some
  off; the run log prints the achieved sheets/min):

  | state | sheets an atlas | high mode, sheets/min (ceiling) | limited by | low mode |
  |---|---|---|---|---|
  | Kansas | 7.2 | ~108 | item records | 15 |
  | Nebraska | 6.3 | ~94 | item records | 15 |
  | Iowa | 7.5 | ~113 | item records | 15 |
  | Ohio | 17.6 | 120 | image budget | 15 |
  | Michigan | 12.1 | 120 | image budget | 15 |

  Five states (66,554 sheets) would take roughly 10-14 hours of high-mode running (about a day with gaps between
  runs), instead of 3-4 days at 15 a minute.

### Run, watch, stop

- Run: Actions -> sanborn_images -> Run workflow (inputs: states, hours, max_items, per_min: a cap, at most 120, which can only lower the mode's rate).
- Watch: the job log, artifact `sanborn-log-<run id>`, and `sanborn images:` commits on `captgouda24/sanborn-maps`.
- Stop: repository variable `SANBORN_CHAIN=0` (stops dispatching and scheduled runs) or disable the workflow.
- Locally: `python3 -I scripts/sanborn/stage_images.py --dry-run` (plan), `--status FILE` (work left),
  `--no-item-records` where www.loc.gov refuses the machine.
- Tests: `python3 scripts/tests/test_sanborn.py`.
