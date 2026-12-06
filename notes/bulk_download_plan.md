# Bulk download plan: Chronicling America page images and OCR (2026-12-06)

Research and small tests only. Nothing has been bulk-downloaded.

## Update 2026-12-06: the Hugging Face dataset is now public

The owner made `captgouda24/newspaper-ads-data` public. That changes the storage limit, and with it point 5 of the
recommendation:
- **Public storage on a free account is best-effort, usually up to about 5 TB for useful work** (HF
  [storage limits](https://huggingface.co/docs/hub/storage-limits)); larger grants are by email to
  datasets@huggingface.co. Private storage stays at 100 GB.
- **So a public mirror of reduced-size page images is now possible without paying:** the Wilmington ring at
  quarter size (IIIF `pct:25`) is about 1.4 TB, both rings about 1.7 TB. Half size for the Wilmington ring alone is
  roughly 3–4 TB (estimate: about 4x quarter size by pixels, less after JPEG compression), at the edge of the
  usual allowance. Full-size archival images (14.5 TB for Wilmington, 96 TB for all of CA) still don't fit; all of CA
  at quarter size (9.4 TB) would need a grant.
- **Revised recommendation:** keep steps 1–4 below (stream for detection; full-resolution crops only for
  transcription; extracted OCR text). Add a public mirror of the **Wilmington ring at quarter size**, uploaded as
  WebDataset shards with `scripts/bulk/fetch_batch.py --fmt jpg:pct:25 --hf-repo captgouda24/newspaper-ads-data`.
  It saves re-fetching pages from LoC, makes detection reruns cheap, and is useful to others. About 15 days at
  120 requests/min. Not started: the owner decides when.
- Everything uploaded must be redistributable. LoC scans and our outputs are; third-party files already in the
  dataset are listed with their licences in the dataset card.

## Bottom line

- **Route.** Get files straight from the NDNP batch store on `tile.loc.gov`. Batch manifests list every file. Page images come from `storage-services` (archival JP2) or `image-services/iiif` (JPEG at any size, or a crop). OCR comes from the bulk OCR tarballs, one per batch. The documented limit for each of these services is 150 requests/min. That is far more than the 20/min loc.gov JSON API, and the JSON API is not needed at all.
- **Do not mirror page images.** Archival JP2 averages 5.6 MB per page. That comes to:
  - about 14.5 TB for the Wilmington ring, 1870–1922 (2.60 M pages);
  - 8.5 TB for the Richmond ring (1.52 M pages);
  - 17 TB for both rings together (3.09 M pages);
  - 96 TB for all of CA, 1870–1922 (17.15 M pages).
  
  Even quarter-resolution JPEG is 1.4 TB for Wilmington and about 9.4 TB for all of CA.
- **Hugging Face cannot hold full-size images.** The account is free: 100 GB private, and (now that the dataset is public) best-effort public storage of usually up to about 5 TB. See the update above.
- **Recommended plan:**
  1. Stream page images at reduced size (IIIF `pct:25`, about 0.5 MB) through ad detection and discard them. Skip detection where Newspaper Navigator already has ad boxes.
  2. Fetch full-resolution IIIF **crops** only for the ads we transcribe.
  3. Take OCR text from LoC's ALTO tarballs for the chosen batches. Keep only text and ad-box words, not the raw tarballs.
  4. Store detections, crops of the sample, and extracted text on HF.
- **Time at 120 requests/min** (one request per page image, about 173k pages/day):
  - Wilmington ring: about 15 days;
  - both rings: about 18 days;
  - all of CA, 1870–1922: about 99 days.
  
  Image-services and storage-services have separate limits, so the two can run in parallel.
- **OCR for both rings:** 697 batch tarballs, 675 GB compressed (whole batches, so other titles come along). At the measured 6.4 MB/s per stream this takes about 29 hours on one stream, or about 10 hours on three.

## What exists and where

### Chronicling America itself (after the 2025 move into loc.gov)
- **The site moved.** Since 4 Aug 2025, chroniclingamerica.loc.gov redirects to the new site on loc.gov ([LoC press release](https://www.loc.gov/item/prn-25-045)). The legacy JSON API is retired. `https://chroniclingamerica.loc.gov/lccn/{lccn}/issues.json` and `/batches.json` now redirect to `www.loc.gov/chroniclingamerica/...` and return 404. The [LoC API page](https://www.loc.gov/apis/additional-apis/chronicling-america-api/) says the collection is now reachable only through the loc.gov API.
- **loc.gov JSON API limits.** It is limited to 20 requests/min with a 1-hour block ([limits page](https://www.loc.gov/apis/json-and-yaml/working-within-limits/)). From this container, plain clients got Cloudflare "Just a moment" 429 pages even at low rates. The new Datasets page (https://www.loc.gov/collections/chronicling-america/datasets/) also returned 403 to our client.
- **Batches still exist.** https://chroniclingamerica.loc.gov/data/batches/ lists 3,111 batch folders (3,017 after keeping the newest version). Each folder is a BagIt bag:
  - `manifest-md5.txt` (or `-sha1`/`-sha256`) and `bag-info.txt` (with total bytes);
  - `data/{lccn}/{reel}/{YYYYMMDDEE}/{seq}.jp2|.xml|.pdf`.
  
  Every file URL redirects (308) to `https://tile.loc.gov/storage-services/service/ndnp/{awardee}/batch_{batch}/...`. That host has a documented limit of 150 requests/min. JP2 and ALTO XML download fine; PDFs returned 403. We used this route to inventory all of CA in about 80 minutes (`scripts/02b_fetch_batch_manifests.py`).
- **Bulk OCR tarballs.** https://chroniclingamerica.loc.gov/data/ocr/ holds 3,064 per-batch `.tar.bz2` files, 2.51 TB in total. They contain per-page ALTO XML and plain text. The index `ocr.json` (saved as `data/raw/ca_ocr_batches.json`) gives each tarball's size, sha256, lccns, issue_count and page_count.
  - Its totals (3.21 M issues, 23.9 M pages) match our manifest count.
  - The old `/ocr/` page now redirects to the Datasets page.
  - `bulktext-derivative-dev/` holds reprocessed OCR for a few batches (an LoC presentation says about 245k pages in 52 batches as of April 2026).
- **IIIF images.** Each page has an IIIF Image API 2 service at `https://tile.loc.gov/image-services/iiif/service:ndnp:{awardee}:batch_{batch}:data:{lccn}:{reel}:{issue}:{seq}`. It serves `/full/{full|pct:50|pct:25}/0/default.jpg` and region crops `/{x},{y},{w},{h}/full/0/default.jpg`. Pages are about 6,000 × 8,000 px. Limit: 150 requests/min.
- **No S3 bucket.** No public S3 / AWS Open Data bucket for CA batches was found. LoC's [ndnp-open-ocr](https://github.com/LibraryOfCongress/ndnp-open-ocr) is a pipeline that runs on a bucket you own, not a dataset.

### Derived copies on Hugging Face
- **[dell-research-harvard/AmericanStories](https://huggingface.co/datasets/dell-research-harvard/AmericanStories)** (CC-BY-4.0): `faro_{year}.tar.gz` for 1770–1964.
  - Size: 261 GB for 1870–1922, 296 GB for 1850–1922. Every year 1850–1922 is present.
  - Content: OCR text with box coordinates for `article`, `headline` and `author` regions only. It has **no ad boxes** and **no images**. Each record carries the jp2 URL (see `notes/american_stories.md`).
  - Use: article text such as market reports. We do not need to copy it; it streams from HF.
- **[davanstrien/newspaper_navigator](https://huggingface.co/datasets/davanstrien/newspaper_navigator)**: per-year JSONL of Newspaper Navigator visual-content boxes (ads, photos, illustrations, maps, cartoons) for 1850–1950.
  - Size: 24.6 GB for 1870–1922.
  - Content: boxes plus the OCR inside them. No images.
  - We already filtered the 1900–1922 ad boxes for the candidate regions (`ads/nn_candidates/` on our HF dataset). Extending that to 1870–1899 is cheap.
- **[biglam/newspaper-navigator](https://huggingface.co/datasets/biglam/newspaper-navigator)** (2.8 GB parquet) is a small subset. RevolutionCrossroads/loc_chronicling_america_1770-1810 is outside our period.
- **No page images.** None of these copies holds CA page images.

## Measurements

**Page size: random sample.** `output/bulk/size_sample.csv`: 66 pages from 40 random batches, using HEAD requests.
- JP2: mean 5.6 MB, median 4.8 MB, range 0.17–17 MB.
- Whole bags (JP2 + PDF + XML) average 8.7 MB per page (from `Payload-Oxum`).

**Test of `scripts/bulk/fetch_batch.py`.** Five pages of the Wilmington *Evening Journal*, 21 May 1888, batch `deu_arden_ver01`:

| Route | Bytes/page | Time for 5 pages | Notes |
|---|---|---|---|
| JP2 (storage-services) + ALTO XML | 4.7 MB + 1.1 MB | 8.4–9.8 s (10 requests, throttled at 60/min) | md5 checked against the manifest |
| IIIF JPEG `full` | 5.2 MB | 10.1 s | server renders about 2 s/page |
| IIIF JPEG `pct:50` | 1.5 MB (2.0 MB on a 1914 Alaska page) | 5.7 s | |
| IIIF JPEG `pct:25` | 0.48 MB (0.69 MB) | 5.0 s | enough for layout detection |
| OCR tarball (batch) | 0.11 MB/page compressed (2.51 TB / 23.9 M pages) | 6.4 MB/s on one stream (100 MB range test) | one request per batch |
| Batch manifest | about 2.5 MB per batch | about 0.5 s | |

The test also packed the five pages into a tar shard and uploaded it to `captgouda24/newspaper-ads-data/bulk_test/deu_arden_ver01/` (29 MB, with `pages.csv`). Upload works.

### Totals

Pages are from `data/raw/ca_title_year_issues_1850_1922.csv`, counting all titles within 150 mi including the center. Sizes use 5.6 MB per JP2 page, 1.8 MB for `pct:50`, 0.55 MB for `pct:25` and 0.105 MB for compressed OCR.

| Scope, 1870–1922 | Pages | JP2 | JPEG 50% | JPEG 25% | OCR (bz2) | Days at 120 req/min |
|---|---|---|---|---|---|---|
| Wilmington ring | 2.60 M | 14.5 TB | 4.7 TB | 1.4 TB | 0.27 TB | 15 |
| Richmond ring | 1.52 M | 8.5 TB | 2.7 TB | 0.84 TB | 0.16 TB | 9 |
| Both rings (union) | 3.09 M | 17.3 TB | 5.6 TB | 1.7 TB | 0.32 TB | 18 |
| Both rings, excluding DC/NYC/Philadelphia/Baltimore dailies | 1.41 M | 7.9 TB | 2.5 TB | 0.78 TB | 0.15 TB | 8 |
| All CA | 17.15 M | 96 TB | 31 TB | 9.4 TB | 1.8 TB | 99 |

Notes on the table:
- **OCR in practice is larger.** OCR tarballs come per batch, and batches mix titles. Getting all OCR for both rings means 697 tarballs (675 GB). Wilmington alone is 580 tarballs (590 GB) and Richmond alone 440 (395 GB).
- **Bandwidth.** At 120 JP2 requests/min the stream is about 11 MB/s, or about 1 TB/day. The request limit, not bandwidth, sets the pace.

## Storage options
- **Hugging Face, free account (current):** 100 GB private ([storage limits](https://huggingface.co/docs/hub/storage-limits)). Our dataset already uses about 1.3 GB (NN ad candidates, layout model) plus the 85 MB git bundle. It fits detections, transcriptions, extracted OCR text for the rings (plain text is about 10 KB/page, roughly 30 GB) and a few hundred thousand ad crops. It does not fit page images or raw ALTO.
- **PRO ($9/month):** 1 TB private plus $18/TB/month. It also includes up to 10 TB of *public* storage. CA scans are public-domain LoC material, so a public mirror of the region pages at `pct:25` (about 1.7 TB) would be allowed. HF asks that large public datasets be useful to others, which this one would be.
- **Repo structure:** keep under 100k files and 10k per folder. Use tar or WebDataset shards of 1–5 GB. `fetch_batch.py` already writes tar shards plus a `pages.csv` index.

## Recommendation
1. **Inventory (done).** Use `data/raw/_ckpt/batch_manifests/*.tsv.gz` for the lccn, reel, issue and page count of every page in CA. Map pages to batches so each download task knows its batch and URL.
2. **Find ads without storing pages.**
   - Where NN has ad boxes, use them (davanstrien/newspaper_navigator, now for 1870–1922).
   - Elsewhere, stream IIIF `pct:25` pages (0.5 MB, 1 request each) through the AmericanStories layout model and keep only the boxes.
   - Cost: both rings in full is about 3.1 M requests, or 18 days at 120/min. It is cheaper if we sample issues (for example 1 issue per paper per week) rather than every issue.
3. **Transcription.** Request a full-resolution IIIF region crop per ad (`/{x},{y},{w},{h}/full/0/default.jpg`, typically 0.1–0.5 MB). Store crops on HF only for the transcribed sample.
4. **OCR.** Stream the OCR tarballs for the chosen batches (about 0.6–0.7 TB of download). Filter to the region's titles and keep plain text plus word boxes inside ad boxes as parquet, which comes to tens of GB. Use AmericanStories for article text.
5. **If we decide we want page images on HF:** upgrade to PRO and push `pct:25` (or `pct:50` for the Wilmington ring only) as public WebDataset shards using `scripts/bulk/fetch_batch.py --fmt jpg:pct:25 --hf-repo ...`. Run one batch per job at about 100–120 requests/min, back off on 429 and resume from existing files.

## Script
`scripts/bulk/fetch_batch.py BATCH OUTDIR [--lccn ...] [--years 1870-1922] [--fmt jp2|jpg:pct:50|jpg:pct:25] [--no-ocr] [--max-pages N] [--hf-repo REPO --hf-prefix bulk --shard-gb 2]`
- Reads the batch manifest and filters pages by title and year.
- Downloads JP2 (md5-checked) or an IIIF JPEG, plus ALTO XML, using a global request throttle (`--rpm`, default 100) and 4 workers. Skips files already present, so a restart resumes.
- Records bytes per page and pages per hour in `_timing.json`.
- With `--hf-repo`, packs tar shards, uploads each one, deletes it locally and uploads a `pages.csv` index.

Tested on 5 pages only. Run it with `python -P`, because `scripts/queue.py` shadows the standard-library `queue` module.
