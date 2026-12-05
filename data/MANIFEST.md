# Data Manifest

Every dataset in this project, where it permanently lives, and how to rebuild it. See `../DATA_STORAGE.md`.
GitHub: https://github.com/captgouda24/Newspaper-scans (public since 2026-12-05). Large files: https://huggingface.co/datasets/captgouda24/newspaper-ads-data (private).

## Stored in this Git repo
| File | Size | SHA-256 (prefix) | Source / how produced | Branch |
|---|---|---|---|---|
| `data/raw/ca_titles.csv` | 716K | `47feb9a4c3d3740c` | loc.gov Chronicling America titles API (https://www.loc.gov/collections/chronicling-america/titles/?fo=json), 4,784 titles, retrieved 2026-12-05; `scripts/01_fetch_titles.py` | main |

## Stored on Hugging Face
| File | Size | Source | Date |
|---|---|---|---|

## Maps workstream (branch `claude/maps`)
| File | Size | SHA-256 (prefix) | Source / how produced | Branch |
|---|---|---|---|---|
| `data/raw/maps/atack/RR1826-1911Modified103123.zip` | 16M | `884c56054b798073` | Atack, US railroad GIS 1826–1911 (version modified 2023-10-31), https://my.vanderbilt.edu/jeremyatack/data-downloads/ , retrieved 2026-12-05 | claude/maps |
| `data/maps/atack_rr_harrisburg.gpkg` | 2.8M | `5d145e6724b207d5` | Atack segments within 150 mi of Harrisburg PA, WGS84; `scripts/maps/02_atack_region.py` | claude/maps |
| `data/maps/gazetteer_gnis_harrisburg.csv` | 1.5M | `cde29d3a3695327e` | USGS GNIS populated places (archive 2021-08-25, includes historical names), PA MD NJ DE NY WV VA DC, within 150 mi of Harrisburg; raw state files at https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/Archive/MainDomestic/{ST}_Features_20210825.txt (PA sha `655d40d6ff545ecb`, not committed, re-downloadable); `scripts/maps/01_gazetteer.py` | claude/maps |
| `data/raw/maps/bluebook/baskes_gv1024_a92_1910_vol_3_djvu.txt` | 2.0M | `64d25e2e5e86d61e` | Automobile Official Blue Book 1910 vol. 3 (PA, NJ, MD, DE, VA...), Internet Archive OCR text, https://archive.org/details/baskes_gv1024_a92_1910_vol_3 , retrieved 2026-12-05 | claude/maps |

| `data/maps/edges_pilot.csv` | 40K | `2c2fa4d6550f59ca` | Pilot town-to-town edges (Blue Book 1920 routes 481-485, Clason 1926 tile r1c1, RM 1912 rail crop); `scripts/maps/12_assemble.py` | claude/maps |
| `data/maps/towns_pilot.csv` | 8.0K | `20e39c26c8a79996` | GNIS towns used by the pilot edges | claude/maps |
| `work/maps/` (extraction JSON, georef GCPs/transform, intermediate edge CSVs) | <1M | n/a | pilot shard outputs; see `work/map_shards.csv` | claude/maps |
| `output/maps/handcheck/clason1926_r1c1/` | 5.5M | n/a | 65 edge crops (derived from Rumsey scan, CC BY-NC-SA) + review sheet; `scripts/maps/09_handcheck.py` | claude/maps |

| `data/raw/maps/opr/opr_bulletin41_1909_layout.txt` | 832K | `9591895d09272fc3` | pdftotext -layout of OPR Bulletin 41 (1912), https://archive.org/download/mileagecostofpub41penn/mileagecostofpub41penn.pdf (PDF sha `d7e9058e016e4c0b`), retrieved 2026-12-05 | claude/maps |
| `data/maps/opr1909_pa_county.csv` | 8K | `5440a781c1eca434` | PA county total and improved road miles 1909 (Table 69), parsed by `scripts/maps/13_opr_b41_pa.py` with documented OCR fixes; sums 87,386.79 total / 3,364.16 improved vs printed 87,386.79 / 3,364.76 | claude/maps |

### Maps workstream files on Hugging Face (https://huggingface.co/datasets/captgouda24/newspaper-ads-data, private)
| Path | Size | SHA-256 (prefix) | Source | Date |
|---|---|---|---|---|
| `maps/scans/rumsey_2790061_rm1912_pa_east.jpg` | 26M | `acc5c27175eaeab5` | Rand McNally, "Pennsylvania (Eastern Section)", Library Atlas of the World 1912, David Rumsey List No. 2790.061, https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~308343~90078505 ; 8141x12276 stitched from IIIF tiles by `scripts/maps/03_fetch_iiif.py` | 2026-12-05 |
| `maps/scans/rumsey_13359019_clason1926_pa.jpg` | 17M | `4ce4b0a2a5b44677` | Clason, "Mileage map of the best roads of Pennsylvania", Clason's Touring Atlas 1926, David Rumsey List No. 13359.019, https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~368041~90135300 ; 8672x6398 stitched from IIIF tiles | 2026-12-05 |
