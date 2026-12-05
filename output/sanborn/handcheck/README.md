# Sanborn pilot hand check: Avoca, Iowa, sheet 3, 1909 and 1920

32 buildings sampled (all 5 auto-related buildings, 20 random commercial, 7 random other) with seed 7.
Script: `scripts/sanborn/30_handcheck_pack.py`.

- `*.jpg`: crop of each building. Blue outline = the CV footprint. Red ticks along the top and left edges are every
  10 ft (long tick every 50 ft) at the sheet's scale of 5.82 px/ft. Source images: LoC IIIF, public domain.
- `handcheck_avoca.csv`: **for you to fill in**. Columns `ok_use`, `ok_material`, `ok_stories` (1/0), `hand_sqft`, `reviewer_notes`.
- `handcheck_avoca_claude.csv`: my own check of the same rows: the labels re-read at 2-4x zoom, and footprints measured against the ruler ticks.
  The same model did both the extraction and this check, so it is not independent. Your check is the real one.
- `area_v1_v2.csv`: CV footprint area with and without the grey-border fix (`--absorb_gray`), against the hand measure.

LoC item pages: 1909 https://www.loc.gov/resource/g4154am.g025721909/?sp=3 ; 1920 https://www.loc.gov/resource/g4154am.g025721920/?sp=3
