# Data Manifest

Every dataset in this project, where it permanently lives, and how to rebuild it. See `../DATA_STORAGE.md`.
GitHub: https://github.com/captgouda24/newspaper-scans (private). Large files: https://huggingface.co/datasets/captgouda24/newspaper-ads-data (private).

## Stored in this Git repo
| File | Size | SHA-256 (prefix) | Source / how produced | Branch |
|---|---|---|---|---|
| `data/raw/ca_titles.csv` | 716K | `47feb9a4c3d3740c` | loc.gov Chronicling America titles API (https://www.loc.gov/collections/chronicling-america/titles/?fo=json), 4,784 titles, retrieved 2026-12-05; `scripts/01_fetch_titles.py` | main |

## Sanborn (branch `claude/sanborn`)
| File | Size | SHA-256 (prefix) | Source / how produced | Branch |
|---|---|---|---|---|
| `data/sanborn/loc_labs_metadata.csv.gz` | 3.2M (68M raw) | `e653bdac4c7a2c0a` (gz) | LoC Labs Sanborn Maps data package v1.1, https://loc-sanborn-maps.s3.amazonaws.com/metadata.csv (50,600 atlas records), retrieved 2026-12-05, gzipped | claude/sanborn |
| `data/sanborn/loc_labs_README.md` | 35K | `4febd9e029c9065a` | https://loc-sanborn-maps.s3.amazonaws.com/README.md | claude/sanborn |
| `data/sanborn/loc_labs_summary_*.csv` | 2K | see git | https://loc-sanborn-maps.s3.amazonaws.com/summary/ | claude/sanborn |
| `output/sanborn/coverage/*.csv` | <1M | see git | `scripts/sanborn/02_coverage.py` from the metadata above | claude/sanborn |

Sanborn page images are NOT stored. Re-fetch from tile.loc.gov IIIF (see `notes/sanborn_plan.md`).

## Stored on Hugging Face
| File | Size | Source | Date |
|---|---|---|---|
