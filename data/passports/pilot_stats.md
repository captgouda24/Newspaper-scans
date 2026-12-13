| roll | frames | applications | apps with ≥1 applicant face | multi-face apps | applicant faces | raw GB | pages MB | crops MB | VLM calls | VLM $ | $/app | mean dl s/frame | mean local proc s/frame |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1200 | 764 | 370 | 358 (97%) | 66 | 449 | 4.89 | 833 | 39.0 | 1676 | 1.06 | 0.0029 | 0.34 | 0.76 |
| 1975 | 715 | 334 | 326 (98%) | 76 | 436 | 5.15 | 838 | 49.2 | 1410 | 0.91 | 0.0027 | 0.42 | 1.16 |
| 2540 | 823 | 376 | 368 (98%) | 96 | 502 | 5.66 | 909 | 45.6 | 1620 | 1.04 | 0.0028 | 0.39 | 1.64 |
| 330 | 1087 | 491 | 476 (97%) | 43 | 537 | 7.12 | 1198 | 48.1 | 2017 | 1.23 | 0.0025 | 0.34 | 1.09 |
| 540 | 782 | 299 | 289 (97%) | 18 | 327 | 4.82 | 807 | 31.1 | 1542 | 0.97 | 0.0033 | 0.33 | 1.41 |

Totals: 4171 frames, 1870 applications, raw 27.6 GB, pages 4.58 GB, crops 213 MB, VLM 8265 calls $5.22 ($0.0028/application, $0.0013/frame)

Extrapolation to 2,100,000 frames (1915-Mar 1925):
- applications ≈ 941,501 (at 0.45 per frame)
- download time with 1 polite downloader(s) at 1.64 s/request: 40 days
- download time with 3 polite downloader(s) at 1.64 s/request: 13 days
- raw bytes passing through: 13.9 TB (not stored)
- HF storage: half-page images 2.31 TB, face crops 107 GB
- VLM cost (this model, every non-blank half-page): $2,629
- local CPU per frame 1.21 s -> 29 core-days
