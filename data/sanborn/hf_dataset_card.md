---
pretty_name: Sanborn fire insurance maps (Library of Congress), sheet images and derived data
license: other
license_name: public-domain-scans-and-cc-by-4.0-derived
license_link: https://www.loc.gov/collections/sanborn-maps/about-this-collection/rights-and-access/
language:
- en
tags:
- maps
- historical-maps
- sanborn
- gis
- building-footprints
- library-of-congress
size_categories:
- 100K<n<1M
configs:
- config_name: staged_sheets
  default: true
  data_files: "index/staged/*.parquet"
- config_name: manifest
  data_files: "manifest/sheets.parquet"
---

# Sanborn fire insurance maps (Library of Congress)

Sheet images and derived data for the Library of Congress online
[Sanborn Maps Collection](https://www.loc.gov/collections/sanborn-maps/): 35,119 atlases, 440,152 sheets, 59 states
and regions, 1867-1963. The aim is a national GIS of every building on every sheet: georeferenced sheets, building
footprints with their construction class, and the text labels (uses, stories, addresses).

Built by the [Newspaper-scans](https://github.com/captgouda24/Newspaper-scans) project (`scripts/sanborn/`,
`notes/sanborn_staging.md` there). Moved here from `captgouda24/newspaper-ads-data` (`sanborn/`) on 2026-12-11.

## Rights

- **Sheet images (scans) and LoC metadata: public domain.** Library of Congress: "The content of the Library of
  Congress online Sanborn Maps Collection is in the public domain and is free to use and reuse." Credit line:
  **Library of Congress, Geography and Map Division, Sanborn Maps Collection.** The staging script only stages an
  item whose own LoC record says public domain and is not access-restricted (otherwise it leaves a `.rights.json`
  marker and never stages it).
- **Our derived data** (the staged offset index, georeferencing, footprints, labels, gold sets): **CC-BY-4.0**
  (https://creativecommons.org/licenses/by/4.0/). Please credit this dataset and the Library of Congress.

Hence `license: other` above: public domain for the scans, CC-BY-4.0 for what we add.

## Layout

| path | what |
|---|---|
| `manifest/manifest_<state>.csv.gz` | one row per online sheet (all 59 states and regions), from LoC's bulk "Sanborn Maps data package" (s3://loc-sanborn-maps, 2024): state, county, city, LoC place terms, date, title, item_id, sheet, n_sheets, IIIF service and jp2 URL (derived), S3 bulk JPEG name/size/md5, lat/lon, claim order |
| `manifest/SUMMARY.csv` | per state: atlases, towns, sheets, years |
| `manifest/sheets.parquet` | all states' manifests in one typed table (viewer config `manifest`) |
| `images/<state>/<item>.tar` | one uncompressed tar per atlas (LoC item, e.g. `sanborn02881_004`): `<item>/index.jsonl` first, then `<item>/<sheet:04d>.jpg`, each sheet a JPEG at **50% of the master's linear size** (about 3225x3825 px), quality 85, about 1.5 MB |
| `images/<state>/<item>.failed.json`, `.rights.json` | staging markers (failed attempts; not public domain per its record, never staged) |
| `index/staged/<state>.parquet` | **sheet-level offset index** of the staged images (viewer config `staged_sheets`, the default) |
| `georef/`, `footprints/`, `labels/`, `gold/` | reserved for outputs; planned schemas in each folder's README |

One tar per atlas keeps the repository at about 35,000 image files (the Hub advises under 100k files a repository and
10k a folder; the largest state, New York, has 2,522 atlases). Image staging is under way state by state (Kansas
first, then Nebraska, Iowa, Ohio, Michigan, then the rest); the index lists what is staged.

### `index/staged/<state>.parquet`

One row per sheet of each staged atlas:

| column | meaning |
|---|---|
| `tar` | the tar's path in this repository (null for a sheet that failed to download) |
| `offset`, `size` | byte offset of the JPEG's first data byte inside the tar, and its length |
| `sha256` | sha256 of the JPEG |
| `item`, `sheet`, `file` | LoC item id, sheet position in LoC's sequence (1-based), member name `<item>/<sheet:04d>.jpg` |
| `width`, `height`, `bytes` | the staged JPEG |
| `src_width`, `src_height`, `src_bytes` | the LoC JPEG 2000 master |
| `jp2_url`, `iiif_service`, `id_source` | the master and its IIIF Image API service (full resolution regions: `<iiif_service>/<x>,<y>,<w>,<h>/full/0/default.jpg`); `item_json` = exact ids from LoC's item record, `derived` = from the bulk package |
| `state`, `county`, `city`, `date`, `title`, `note` | atlas metadata; `note` says why a sheet is missing |

## Fetch one sheet (one HTTP Range request)

```python
import io, pandas as pd, requests
from PIL import Image

base = "https://huggingface.co/datasets/captgouda24/sanborn-maps/resolve/main/"
idx = pd.read_parquet(base + "index/staged/kansas.parquet")
r = idx[(idx.item == "sanborn02881_004") & (idx.sheet == 3)].iloc[0]
resp = requests.get(base + r["tar"], headers={"Range": f"bytes={r['offset']}-{r['offset'] + r['size'] - 1}"})
assert resp.status_code == 206
img = Image.open(io.BytesIO(resp.content))     # 3225 x 3825 JPEG
```

The `resolve` URL redirects to a CDN that honours Range requests, so a GPU worker can stream single sheets without
downloading whole atlases. For bulk work download the tars (`huggingface_hub.snapshot_download(...,
allow_patterns="images/kansas/*")`) and read members with `tarfile`, or seek to `offset` directly.

## Provenance

- Manifest: `scripts/sanborn/build_manifest.py` from the LoC Labs bulk package (https://data.labs.loc.gov/sanborn/).
  Sheet ids there are derived from sheet 1's IIIF id plus the position; 7.8% of sheets have no IIIF preview in the
  package. The package is from 2024 (loc.gov listed about 48 more atlases online on 2026-12-10).
- Images: `scripts/sanborn/stage_images.py` from LoC's JPEG 2000 masters (tile.loc.gov), paced well under LoC's
  published limits, with exact sheet ids, sizes and rights read from each item's loc.gov record where available.
