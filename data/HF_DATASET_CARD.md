---
pretty_name: Newspaper-scans project data
tags:
- history
- economics
- newspapers
- chronicling-america
---

# Newspaper-scans project data

Large files for [captgouda24/Newspaper-scans](https://github.com/captgouda24/Newspaper-scans): prices, store ads
and market reports transcribed from US newspapers in the Library of Congress's
[Chronicling America](https://chroniclingamerica.loc.gov/), 1850–1922, together with the transport and business
sources used with them. Work in progress: transcriptions are added as collaborators finish them. The full record of
every file (source, date, size, checksum, script) is
[`data/MANIFEST.md`](https://github.com/captgouda24/Newspaper-scans/blob/main/data/MANIFEST.md) in the repository.

## Contents, sources and licences

Each folder keeps the licence of its source. If you reuse a file, follow its source's terms and cite it.

| Folder | What it is | Source | Licence / terms |
|---|---|---|---|
| `market_local/dataset/` | **The canonical local market price dataset, 1870–1922**: `latest/` and dated `v<YYYY-MM-DD>/` builds of three tables (`prices`: one row per transcribed local price quote; `coverage`: one row per Chronicling America issue 1870–1922 with what was read; `papers`), Parquet + CSV, rebuilt nightly; columns, sample design and caveats in [`docs/DATASET.md`](https://github.com/captgouda24/Newspaper-scans/blob/main/docs/DATASET.md) | Transcribed by this project from Chronicling America (LoC) newspapers | Newspapers public domain (LoC); transcriptions: see note below |
| `ads/nn_candidates/` | Newspaper Navigator ad boxes (with OCR) for the project's candidate-region papers, 1900–1922 | Library of Congress Newspaper Navigator (Lee et al. 2020), via [davanstrien/newspaper_navigator](https://huggingface.co/datasets/davanstrien/newspaper_navigator) | Public domain (LoC) |
| `bulk_test/` | A 5-page test shard of Chronicling America page images and OCR | Library of Congress, Chronicling America | Public domain (LoC) |
| `models/american_stories/` | American Stories layout model (YOLOv8, ONNX) | Dell et al., [American Stories](https://huggingface.co/datasets/dell-research-harvard/AmericanStories) project | As released by its authors (the American Stories dataset is CC BY 4.0); cite Dell et al. (2023) |
| `maps/scans/loc_*` | State road maps, 1916–1924 | Library of Congress | Public domain (LoC) |
| `maps/scans/clason1926/` | Clason's Touring Atlas (1926), state mileage maps | David Rumsey Map Collection | Published 1926, public domain in the US; scans by the [David Rumsey Map Collection](https://www.davidrumsey.com/), credit "David Rumsey Map Collection, David Rumsey Map Center, Stanford Libraries" |
| `maps/scans/rumsey_*` | Rand McNally and Clason maps, 1912–1926 | [David Rumsey Map Collection](https://www.davidrumsey.com/) | Images CC BY-NC-SA 3.0 (David Rumsey Map Collection): non-commercial use, attribution, share-alike |
| `maps/nber/DH2015.rar` | Railroad network data 1830–1920 | Donaldson & Hornbeck (2016, QJE) replication data | Redistributed from the authors' public release; cite Donaldson and Hornbeck (2016). Check the original release's terms before reuse |
| `maps/nber/HR2024.rar` | Transport network database, 1830–1920 | Hornbeck & Rotemberg (2024, JPE) | Redistributed from the authors' public release; cite Hornbeck and Rotemberg (2024). Check the original release's terms before reuse |
| `census_manufactures/` | Historical Census of Manufactures microdata, 1850–1880, and a sample with documentation | Hornbeck, Hsu, Humlum and Rotemberg, [cmfdata.org](https://cmfdata.org/) | Made public by its authors; redistributed here from their public release. Cite Hornbeck, Hsu, Humlum and Rotemberg. **Permanent: these files are never to be deleted from this dataset.** |
| `dun/rating_reader/` | Line crops of Dun Reference Book scans (rating column) with the project's transcribed rating codes, for training a rating reader | Library of Congress scans; labels by this project | Scans public domain (LoC); labels: see note below |
| `bluebook/ocr/` | OCR of the Automobile Blue Book (US road guides) 1905–1921, 54 archive.org items: ABBYY `_djvu.xml.gz` (word coordinates) and `_hocr.html.gz` + `_hocr_pageindex.json.gz`, with `SHA256SUMS` per item | [Internet Archive](https://archive.org/) (Newberry Library, Univ. of Illinois, Univ. of Michigan, Harvard, BYU scans); see `data/bluebook/inventory.csv` in the repository | Pre-1929 US publications, public domain; OCR derived by the Internet Archive |
| `git_backups/` | `git bundle` backups of the public GitHub repository (and of branches not yet pushed, e.g. `newspaper-scans-claude-bluebook-20261208.bundle` = `main..claude/bluebook`) | This project | Same as the repository |
| `sanborn/` (moved) | Sanborn fire insurance maps (Library of Congress) **moved on 2026-12-11 to their own dataset [captgouda24/sanborn-maps](https://huggingface.co/datasets/captgouda24/sanborn-maps)** (sheet manifest, staged sheet images, sheet-level offset index); nothing Sanborn is kept here | Library of Congress, Geography and Map Division, Sanborn Maps Collection | See the sanborn-maps dataset card (scans public domain per LoC) |

The licence for the project's own transcriptions (ads, market reports, credit ratings) has not been chosen yet.
The underlying newspaper and Dun scans are public domain (Library of Congress).

## `dun_near/loc_ocr_compact/` (added 2026-12-08)
Compact copies of the Library of Congress OCR (ALTO XML: page size, each text line's box and words) of seven R.G. Dun
Mercantile Agency Reference Book volumes: Jan 1870 (`00099410346`), Jan 1880 (`00221930344`), Jul 1890
(`00078734103`), Mar 1900 (`mar1900v128p1`, `mar1900v128p2`), Jan 1910 (`jan1910v167p1`, `jan1910v167p2`). One tar per
volume of `<vol>/<image>.json.gz`; checksums in `SHA256SUMS`. Source: https://www.loc.gov/collections/dun-and-bradstreet-reference-books/
(tile.loc.gov storage-services), fetched 2026-12-08. **Licence: public domain** ("The contents of the Library of
Congress Dun & Bradstreet Reference Book Collection are in the public domain and are free to use and reuse").
Made by `scripts/dun_near/fetch_alto_lines.py` in github.com/captgouda24/Newspaper-scans (branch claude/dun-near-papers).

## `market_local/dataset/` (added 2026-12-11)
The project's local agricultural market prices from Chronicling America newspapers, 1870–1922, as one versioned
dataset: `market_local/dataset/latest/` is the newest nightly build, `market_local/dataset/v<YYYY-MM-DD>/` each build
(kept). Tables: `prices.parquet` (one row per quote: paper, town, county, coordinates, date, normalized commodity,
grade text, price as printed and in dollars, printed and standard unit, buy/sell side, market place and tier, quality
flags, reader model), `coverage.parquet` (one row per CA issue 1870–1922: held pages, sample layer, decade screen
state, read or not, local report found, number of quotes), `papers.parquet`; the same as `.csv.gz`. Every row carries
`dataset_version` (build date + the GitHub `main` and `queue-state` commits it was built from). Built by
`scripts/dataset/build.py`; documentation: `docs/DATASET.md` in the repository.

```python
import pandas as pd
prices = pd.read_parquet("hf://datasets/captgouda24/newspaper-ads-data/market_local/dataset/latest/prices.parquet")
```
