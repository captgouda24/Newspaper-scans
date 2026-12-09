# GAEZ-style land-quality and weather dataset, 1870-1920 (branch `claude/gaez`)

Goal: agro-climatic crop potential and realised yields by place and year, 1870-1920, for KS NE IA OH MI (+MO),
so price regressions can control for / instrument with land quality and weather shocks. Towns are endogenous to
land quality (railroad-era settlement), so we want direct measures of productivity and weather, not population.

Plan: Phase 1 source inventory -> Phase 2 pilot (county yields, county-year weather, county soils, potential-yield
model) -> Phase 3 link papers -> town -> county onto `output/analysis_panel/rows.parquet` (branch `claude/analysis-panel`).

Rules followed: no Census of Manufactures data touched; public sources only (items needing logins are listed as
blocked); outputs on this branch, >100 MB only to HF if redistributable; datasets recorded in `data/MANIFEST.md`.

## Phase 1: inventory
(in progress, 2026-12-09)

## Link inputs (Phase 3)
- `data/dun_near/paper_towns.csv` (branch `claude/dun-near-papers`): 1,308 towns, columns town_key, name, state,
  county, lat, lon, gnis_id, lccns (space-separated), ... -> lccn -> town coordinates.
- `output/analysis_panel/rows.parquet` (branch `claude/analysis-panel`): 366,717 price rows, 86 cols; keys `lccn`,
  `date`/`year`, `paper_state`, `paper_city`. Merge key will be (lccn, year) -> county (as of that year) -> measures.
