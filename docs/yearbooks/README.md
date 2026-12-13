# Yearbook faces → life outcomes (sub-project)

> **Owner's rule (2026-12-13): no paid model APIs.** The OpenRouter calls in this pilot were a test only. At scale, reading is done through the repo's queue (`scripts/queue.py`), with collaborators' sessions claiming chunks; the dollar estimates below do not apply.


Student portraits from US high school yearbooks (~1910–1945), each face matched to the student's name, to be
linked to the 1940/1950 full-count censuses and CenSoc mortality links. This repo builds the data only; no
outcome models.

- Phase 1, inventory (metadata only): `scripts/yearbooks/inventory/` → `data/yearbooks/inventory/`
  - one script per source writes `raw/<source>.csv` (common schema); `build_inventory.py` merges, dedupes
    cross-source mirrors, and writes `yearbooks_inventory.csv`, `summary_state_decade*.csv`, `summary.md`
  - parsing rules and hit rates: `docs/yearbooks/inventory_parsing.md`
- Phase 2, pilot extraction (20 books, 1920–1940): done 2026-12-13, see `docs/yearbooks/pilot_phase2.md`; scripts `scripts/yearbooks/pilot/`, tables `data/yearbooks/pilot/`
- Phase 3, linkage plan: `docs/yearbooks/linkage_plan.md` (to be written)

Storage: yearbook pages, face crops and name-linked tables go to the repo's public Hugging Face dataset
`captgouda24/newspaper-ads-data` under `yearbooks/` (owner's decision, 2026-12-13: the books are ~1920s and the
subjects are deceased). Files under 100 MB stay in git.

## Owner rule: don't delete (2026-12-13)

The owner prefers that nothing downloaded or built is deleted, because rebuilding has cost hours before.
Delete a local file only if it is already on Hugging Face and can be restored quickly; otherwise keep it.
Download caches are backed up to HF `captgouda24/newspaper-ads-data` under `yearbooks/cache/<name>.tar`
by `scripts/yearbooks/backup_caches.py` (local copies kept). Restore with
`hf download captgouda24/newspaper-ads-data yearbooks/cache/<name>.tar --repo-type dataset` and untar into
`/home/user/yb_cache/`.
