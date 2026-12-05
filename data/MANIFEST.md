# Data Manifest

Every dataset in this project, where it permanently lives, and how to rebuild it. See `../DATA_STORAGE.md`.
GitHub: https://github.com/captgouda24/Newspaper-scans (public since 2026-12-05). Large files: https://huggingface.co/datasets/captgouda24/newspaper-ads-data (private).

## Stored in this Git repo
| File | Size | SHA-256 (prefix) | Source / how produced | Branch |
|---|---|---|---|---|
| `data/raw/ca_titles.csv` | 716K | `47feb9a4c3d3740c` | loc.gov Chronicling America titles API (https://www.loc.gov/collections/chronicling-america/titles/?fo=json), 4,784 titles, retrieved 2026-12-05; `scripts/01_fetch_titles.py` | main |

| `data/ads/pilot/pilot_sample.csv` + `params/ADP001–020.json` | 548K (+1 MB) | `2b37d4d85a25a47d` | 500-ad pilot sample drawn by `scripts/ads/02_sample_pilot.py` (seed 20261205) from the Newspaper Navigator candidates below | main |

## Stored on Hugging Face
| File | Size | Source | Date |
|---|---|---|---|
| `ads/nn_candidates/{1900,1905,1910,1915,1920,1922}_candidates.jsonl.gz` | 1.15 GB total (145–233 MB each; SHA256SUMS in folder) | Newspaper Navigator ad boxes (LoC, Lee et al. 2020) via https://huggingface.co/datasets/davanstrien/newspaper_navigator, filtered to the 340 candidate-region papers by `scripts/ads/01_filter_nn.py`; 2.26M ads | 2026-12-05 |
