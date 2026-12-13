# Yearbook faces → life outcomes (sub-project)

Student portraits from US high school yearbooks (~1910–1945), each face matched to the student's name, to be
linked to the 1940/1950 full-count censuses and CenSoc mortality links. This repo builds the data only; no
outcome models.

- Phase 1, inventory (metadata only): `scripts/yearbooks/inventory/` → `data/yearbooks/inventory/`
  - one script per source writes `raw/<source>.csv` (common schema); `build_inventory.py` merges, dedupes
    cross-source mirrors, and writes `yearbooks_inventory.csv`, `summary_state_decade*.csv`, `summary.md`
  - parsing rules and hit rates: `docs/yearbooks/inventory_parsing.md`
- Phase 2, pilot extraction (~20 books, 1920–1940): not started; waits for the owner's approval
- Phase 3, linkage plan: `docs/yearbooks/linkage_plan.md` (to be written)

Storage note: the repo's Hugging Face dataset (`captgouda24/newspaper-ads-data`) is **public**. Name-linked face
crops and anything joined to census outcomes should go to a private dataset; ask the owner before uploading.
