# Data Manifest

Every dataset in this project, where it permanently lives, and how to rebuild it. See `../DATA_STORAGE.md`.
GitHub: https://github.com/captgouda24/newspaper-scans (private). Large files: https://huggingface.co/datasets/captgouda24/newspaper-ads-data (private).

## Stored in this Git repo
| File | Size | SHA-256 (prefix) | Source / how produced | Branch |
|---|---|---|---|---|
| `data/raw/ca_titles.csv` | 716K | `47feb9a4c3d3740c` | loc.gov Chronicling America titles API (https://www.loc.gov/collections/chronicling-america/titles/?fo=json), 4,784 titles, retrieved 2026-12-05; `scripts/01_fetch_titles.py` | main |
| `data/freight/ga_1908_standard_tariff_wide.txt` | 4K | `000d603d952acab0` | Hand (vision) transcription of Georgia Railroad Commission Standard Tariff, classes 1-6 and A-H, 36th Report (1908) p.324, https://archive.org/details/reportrailroadc01georgoog/page/n332 ; 56 distance rows x 14 classes | claude/freight-rates |
| `data/freight/ga_1903_standard_tariff_wide.txt` | 4K | `4ca98a417f67e147` | Second key of the same table from the 31st Report (1903) p.40, https://archive.org/details/reportrailroadc01unkngoog/page/n46 | claude/freight-rates |
| `data/freight/ga_standard_tariff_1908_long.csv` | 464K | `d7238fc20e778f21` | Long format per `prompts/freight/freight_schema.csv`, 784 rows; `scripts/freight/build_ga_standard_tariff.py` | claude/freight-rates |
| `data/freight/ga_class_map_1908.csv` | 4K | `d404fed652f4082a` | Commodity-to-class map (grain, flour, hay, livestock) from the 1908 classification, pp.341-350 | claude/freight-rates |

## Stored on Hugging Face
| File | Size | Source | Date |
|---|---|---|---|
