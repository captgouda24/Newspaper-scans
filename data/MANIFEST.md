# Data Manifest

Every dataset in this project, where it permanently lives, and how to rebuild it. See `../DATA_STORAGE.md`.
GitHub: https://github.com/captgouda24/newspaper-scans (private). Large files: https://huggingface.co/datasets/captgouda24/newspaper-ads-data (private).

## Stored in this Git repo
| File | Size | SHA-256 (prefix) | Source / how produced | Branch |
|---|---|---|---|---|
| `data/raw/ca_titles.csv` | 716K | `47feb9a4c3d3740c` | loc.gov Chronicling America titles API (https://www.loc.gov/collections/chronicling-america/titles/?fo=json), 4,784 titles, retrieved 2026-12-05; `scripts/01_fetch_titles.py` | main |

| `data/dun/loc_refbook_items.csv` | 69K | `25d55f321c5103e0` | loc.gov JSON API, collection dun-and-bradstreet-reference-book (284 items), retrieved 2026-12-05; `scripts/dun/01_loc_inventory.py` | claude/dun |
| `data/dun/ia_refbook_items.csv` | 111K | `67dd0edfbf66c814` | archive.org advancedsearch (186 items, mostly Canadian editions, U. Toronto), retrieved 2026-12-05; `scripts/dun/02_ia_inventory.py` | claude/dun |
| `data/dun/key_ratings_1910.csv` | 1K | `b31e0f2ada2bcb47` | Hand transcription of "Key to Ratings", Mercantile Agency Reference Book Jan 1910 (Canada ed.), https://archive.org/details/mercantileagency1910dunr leaf n1 | claude/dun |
| `data/dun/state_ranges_jan1910v167p1.csv` | 5K | `bb5060baa8bc6f07` | Running heads from LoC ALTO OCR, every 10th image, Jan 1910 vol 167 pt 1; `scripts/dun/04_state_ranges.py` | claude/dun |
| `data/dun/state_ranges_jan1910v167p2.csv` | 5K | `a54cc0357fe2aece` | Same, Jan 1910 vol 167 pt 2 | claude/dun |
| `data/dun/loc_ocr_jan1910v167p1_0300.json` | 45K | `0f17fe163356a775` | LoC ALTO full text, image jan1910v167p1:0300 (word-coordinates-service), retrieved 2026-12-05 | claude/dun |
| `output/dun/handcheck/jan1910_iowa_p16_rows.csv` | 119K | `d81061dc3588e1ad` | Claude vision transcription of Jan 1910 Iowa p.16 (695 rows), hand-check sample; `scripts/dun/03_build_handcheck.py`; crops in output/dun/handcheck/crops/ | claude/dun |

| `data/dun/tasks_dun_refbook_pages.csv` | 6011K | `aeabfaef8a7a1c3e` | Queue task list (16,503 tasks incl. 498 replicates), annual editions 1900-1924, US pages; `scripts/dun/07_make_tasks.py`; published to queue-state:tasks/tasks.csv by `08_publish_tasks.py` | claude/dun |
| `data/dun/state_map/*.csv` (53 files) | 217K | per file | State of every 3rd image from LoC OCR running heads; `scripts/dun/06_edition_state_map.py` | claude/dun |
| `data/dun/keys_ratings.csv` | 3K | `c5a5cfd1e96087a7` | Rating keys 1900/1905/1910 from IA Canadian editions (mercantileagency1900dunr, 1905dunr, 1910dunr leaf n1) | claude/dun |
| `work/gold/dun_refbook_pages/answers/gold_rows.csv` | 20K | `a6129f2cefe1ed4a` | Calibration gold: Jan 1910 Iowa p.16 cols 1-2, 280 rows (two-pass hand check) | claude/dun, main |
| `queue-state:results/dun_refbook_pages/Djan1910v167p1_0309R/` | ~400K | — | First completed task: 3,035 rows, Jan 1910 Iowa images 309-310 | queue-state |

## Stored on Hugging Face
| File | Size | Source | Date |
|---|---|---|---|
