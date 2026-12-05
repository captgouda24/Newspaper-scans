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

| `work/maps/` (extraction JSON, georef GCPs/transform, intermediate edge CSVs) | <1M | n/a | pilot shard outputs; see `work/map_shards.csv` | claude/maps |
| `output/maps/handcheck/clason1926_r1c1/` | 5.5M | n/a | 65 edge crops (derived from Rumsey scan, CC BY-NC-SA) + review sheet; `scripts/maps/09_handcheck.py` | claude/maps |

| `data/raw/maps/opr/opr_bulletin41_1909_layout.txt` | 832K | `9591895d09272fc3` | pdftotext -layout of OPR Bulletin 41 (1912), https://archive.org/download/mileagecostofpub41penn/mileagecostofpub41penn.pdf (PDF sha `d7e9058e016e4c0b`), retrieved 2026-12-05 | claude/maps |
| `data/maps/opr1909_pa_county.csv` | 8K | `5440a781c1eca434` | PA county total and improved road miles 1909 (Table 69), parsed by `scripts/maps/13_opr_b41_pa.py` with documented OCR fixes; sums 87,386.79 total / 3,364.16 improved vs printed 87,386.79 / 3,364.76 | claude/maps |

| `data/maps/edges_observed.csv` | 500K | `35ea2fe7020424c6` | Every town-pair observation by source: Clason 1926 (9 tiles), Blue Book 1910 & 1920 vol. 3 Harrisburg sections, RM 1912 rail crop, Atack benchmarks 1898/1903/1911; `scripts/maps/12_assemble.py` (supersedes edges_pilot.csv) | claude/maps |
| `data/maps/panel_edges.csv.gz` | 0.5M (gz) | see git | Yearly 1900-1925 town-pair panel with fill flags (`basis`); `scripts/maps/15_panel.py` | claude/maps |
| `data/maps/towns.csv` | 40K | `0fe69ac494f9a079` | Town gazetteer (GNIS ids, coordinates, printed names) for all edges (supersedes towns_pilot.csv) | claude/maps |
| `output/maps/handcheck/clason1926_all/` | 5.3M | n/a | Random 60-edge hand-check sample across all 9 tiles (Rumsey-derived crops, CC BY-NC-SA, attribution in README) | claude/maps |

| `data/national/gazetteer_gnis_us.csv.gz` | 3.9M | `b7d0d87c06aeed89` | USGS GNIS populated places, contiguous US + DC (188,561), archive 2021-08-25 AllStates.zip (https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/Archive/MainDomestic/AllStates.zip); `scripts/maps/21_national_gazetteer.py` | claude/maps |
| `data/raw/census/cencounts.csv` | 0.28M | `691f199d3454e7ad` | US county population 1900-1990 (Census, R. Forstall), NBER https://data.nber.org/census/population/cencounts/cencounts.csv | claude/maps |
| `data/raw/census/1900-90.txt` | 0.53M | `15c8c9da7abb518c` | Original Census county population text file 1900-90 (Forstall), NBER mirror | claude/maps |
| `data/raw/census/2020_Gaz_counties_national.txt` | 0.65M | `0f309672a9aa8b1b` | Census 2020 county gazetteer (internal points), https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2020_Gazetteer/ | claude/maps |
| `data/national/dh1920_new_vs_1911.gpkg` | 0.41M | `79ac33e146d95e01` | Rail line pieces in Donaldson-Hornbeck/Hornbeck-Rotemberg 1920 layer >1.5 km from any DH-1911 or Atack<=1911 line (7,837 mi); `scripts/maps/23_dh1920_additions.py` | claude/maps |
| `data/maps/gazetteer_gnis_midatlantic.csv.gz` | 1.13M | `8ce708847d219336` | GNIS populated places PA NJ MD DE NY VA WV OH DC with miles from Harrisburg; from national gazetteer | claude/maps |
| `data/national/rail_atack_1898_edges.csv.gz` | 0.9M | `2a638afd3190beca` | Atack railroad GIS (InOpBy<=1898) snapped to GNIS towns (1.2 km), station-to-station adjacency by Dijkstra on the line network; `scripts/maps/22_national_atack_edges.py` | claude/maps |
| `data/national/rail_atack_1898_nodes.csv.gz` | 1.2M | `7660e1ce4fd4c37e` | Atack railroad GIS (InOpBy<=1898) snapped to GNIS towns (1.2 km), station-to-station adjacency by Dijkstra on the line network; `scripts/maps/22_national_atack_edges.py` | claude/maps |
| `data/national/rail_atack_1903_edges.csv.gz` | 0.9M | `da02196ea1711d67` | Atack railroad GIS (InOpBy<=1903) snapped to GNIS towns (1.2 km), station-to-station adjacency by Dijkstra on the line network; `scripts/maps/22_national_atack_edges.py` | claude/maps |
| `data/national/rail_atack_1903_nodes.csv.gz` | 1.3M | `d3b4362ee12b0850` | Atack railroad GIS (InOpBy<=1903) snapped to GNIS towns (1.2 km), station-to-station adjacency by Dijkstra on the line network; `scripts/maps/22_national_atack_edges.py` | claude/maps |
| `data/national/rail_atack_1911_edges.csv.gz` | 1.0M | `93af49e0aba75927` | Atack railroad GIS (InOpBy<=1911) snapped to GNIS towns (1.2 km), station-to-station adjacency by Dijkstra on the line network; `scripts/maps/22_national_atack_edges.py` | claude/maps |
| `data/national/rail_atack_1911_nodes.csv.gz` | 1.4M | `be700596af849613` | Atack railroad GIS (InOpBy<=1911) snapped to GNIS towns (1.2 km), station-to-station adjacency by Dijkstra on the line network; `scripts/maps/22_national_atack_edges.py` | claude/maps |
| `data/national/rail_atack_1920_edges.csv.gz` | 1.1M | `169571e2970a88d2` | Atack InOpBy<=1911 lines + Donaldson-Hornbeck 1920 additions (`dh1920_new_vs_1911.gpkg`), snapped to GNIS towns; `scripts/maps/22_national_atack_edges.py ... 1920` | claude/maps |
| `data/national/rail_atack_1920_nodes.csv.gz` | 1.4M | `82daf08e58686ee9` | Atack InOpBy<=1911 lines + Donaldson-Hornbeck 1920 additions (`dh1920_new_vs_1911.gpkg`), snapped to GNIS towns; `scripts/maps/22_national_atack_edges.py ... 1920` | claude/maps |
| `data/maps/edges_consensus.csv` | 0.4M | `ed113dd2838a31ca` | One row per town pair and mode with support grade across sources; `scripts/maps/20_consensus.py` | claude/maps |

### Maps workstream files on Hugging Face (https://huggingface.co/datasets/captgouda24/newspaper-ads-data, private)
| Path | Size | SHA-256 (prefix) | Source | Date |
|---|---|---|---|---|
| `maps/scans/rumsey_2790061_rm1912_pa_east.jpg` | 26M | `acc5c27175eaeab5` | Rand McNally, "Pennsylvania (Eastern Section)", Library Atlas of the World 1912, David Rumsey List No. 2790.061, https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~308343~90078505 ; 8141x12276 stitched from IIIF tiles by `scripts/maps/03_fetch_iiif.py` | 2026-12-05 |
| `maps/scans/rumsey_13359019_clason1926_pa.jpg` | 17M | `4ce4b0a2a5b44677` | Clason, "Mileage map of the best roads of Pennsylvania", Clason's Touring Atlas 1926, David Rumsey List No. 13359.019, https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~368041~90135300 ; 8672x6398 stitched from IIIF tiles | 2026-12-05 |
| `maps/scans/loc_73693017_aaa_pa_1916_cs000001r.jpg` | 20M | `eb1e0be4f4ee40b7` | AAA, Main traveled routes through Pennsylvania (1916), LoC https://www.loc.gov/item/73693017/ sheet cs000001r, 11337x7153 stitched from tile.loc.gov IIIF; public domain | 2026-12-05 |
| `maps/scans/loc_73693017_aaa_pa_1924_cs000004r.jpg` | 19M | `7cf1ca8bafa274d2` | AAA / Official road map of Pennsylvania (c.1924, legend: improved vs authorized state roads, minor roads), LoC 73693017 sheet cs000004r | 2026-12-05 |
| `maps/scans/rumsey_5028036_rm1924_pa_east.jpg` | 23M | `894646f51029c85f` | Rand McNally Commercial Atlas of America 1924, Standard Map of Pennsylvania, Eastern Section, David Rumsey List No. 5028.036, https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~201559~3000595 (CC BY-NC-SA) | 2026-12-05 |
| `maps/nber/DH2015.rar` | 1.08G | `a3da71cddfbdce30` | Donaldson & Hornbeck, Railroad Network Data 1830-1920 (Oct 2015), NBER/QJE replication; decadal GIS network components (Component_6 rail = modified Atack, 1920 hand-traced separately) + county cost matrices. Cite Donaldson & Hornbeck (2016, QJE) | 2026-12-05 |
| `maps/nber/HR2024.rar` | 90M | `b29d62859ba78557` | Hornbeck & Rotemberg, NetworkDatabase_HR_2021 (decadal 1830-1920 network components; Component_6 rail identical in length to DH 1911/1920, adds `railroad` field). Cite Hornbeck & Rotemberg (2024, JPE) | 2026-12-05 |
| `maps/scans/clason1926/` (44 JPGs) | 448M total | per file in `work/maps/clason1926_sheets.csv` | Clason's Touring Atlas of the United States (1926), every state sheet + Ontario/Quebec, David Rumsey Map Collection pub list 13359.000 (CC BY-NC-SA), stitched from Rumsey IIIF by `scripts/maps/24_fetch_clason_national.py` | 2026-12-05 |
