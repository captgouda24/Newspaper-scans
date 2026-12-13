# State newspaper-and-markets map (Kansas, Nebraska)

One interactive page per state: a pin per Chronicling America (CA) paper town, a year slider (1868-1922, arrow keys
step it), railroads that draw in by Atack map year plus inferred stops, papers the LoC US Newspaper Directory lists
but CA lacks (grey rings), and a town panel with year-by-year coverage strips and home-town price charts with a
commodity checklist. Generalized from `tools/kansas_map/` on `claude/print-run-gaps`; `--state KS` rebuilds the
Kansas page (checked against the published Kansas build: identical except that "Soldier's Letter (Kansas City, Mo.)",
a Missouri title filed under Kansas, is now left out, which also moves three non-CA Fort Riley titles from the
Missouri line to Fort Riley).

Settings per state are in `states.py`. Run, from any folder, with `<work>` = a scratch folder:

```
python3 geo.py     --state NE --work <work>   # county/state outlines -> data/geo.json   (needs <work>/dl/counties-10m.json)
python3 extract.py --state NE --work <work>   # market_local rows + issue facts       (needs <work>/q, data/done_ml.txt)
python3 build.py   --state NE --work <work>   # site/data.json                        (needs data/rows.parquet)
python3 rail.py    --state NE --work <work>   # railroads, stops, town arrival        (needs <work>/rr)
python3 nonca.py   --state NE --work <work>   # papers not in CA, lineage gaps
python3 layers.py  --state NE --work <work>   # Nebraska only: source layers (CA, Advantage, UNL, not obtained, reports)
python3 page.py    --state NE --work <work>   # site/index.html from the index.html template
NODE_PATH=$(npm root -g) node shot.js <work>/site <work>/shots    # Playwright check
```

Inputs (all in git or on HF; copy into `<work>`):
- `q`: a sparse clone of `queue-state` (`git clone --shared --no-checkout <main checkout> q`, fetch
  `refs/remotes/origin/queue-state`, `git sparse-checkout set --cone` with `queue.SPARSE_CONE`); `data/done_ml.txt`
  = `git ls-tree --name-only queue-state done/` (ML_ ids).
- `data/rows.parquet`: the analysis panel (`output/analysis_panel/rows.parquet`, claude/analysis-panel), for repairs.
- `dl/counties-10m.json`: us-atlas 3.0 (Census 2017 cartographic boundaries).
- `rr/atack/RR1826-1911Modified103123.shp`: Atack railroad GIS (`data/raw/maps/atack/`, claude/maps);
  `rr/tra.csv.gz`: `data/national/town_rail_arrival.csv.gz` (claude/rail-arrival).
- `NS_GAPS`: `output/print_run_gaps/` (claude/print-run-gaps); `NS_UNIVERSE`: `titles_universe.csv` from
  `output/analysis_panel/universe/code/coverage.py` (claude/analysis-panel); for Nebraska also `ne_digitized.csv`
  beside it (= `output/analysis_panel/nebraska/nebraska_digitized_newspapers.csv`, the NebraskAccess list).

Nebraska differences: most Nebraska directory records are catalogued from History Nebraska microfilm (format
"microfilm"), which the print-run-gap universe leaves out, so `nonca.py` adds those film records (same date rule),
skipping any that repeat a print or CA title in the same town. A non-CA title's source line names the NebraskAccess
platform when the title is on that list (same town, similar title, overlapping years), else History Nebraska film if
the directory lists an NHT holding. CA titles filed under the state whose place qualifier names another state, or
whose coordinates fall off the page, are left out (`build.py` prints them).

Nebraska source layers (`layers.py`, page title "Nebraska newspapers: where they are and what we've read"): the page
opens on the year slider; "where the papers are (all years)" gives an all-years map with one layer per source and a filter by source: Chronicling America titles (the titles file
named in queue-state `tasks/sources/markets_local.json`), Advantage county-archive titles (`u/adv_titles.tsv` =
`data/portal/adv/titles.tsv` on claude/nebraska-sources, 1870-1922 overlap; places from `data/portal/reading_titles.csv`
on main, else the NebraskAccess entry with the most similar title on the same archive host), UNL titles
(`data/portal/unl_titles.tsv`), archives not yet obtained (NebraskAccess Community History Archive, Ord, Wayne entries),
and red rings for towns with issues whose reading found a local market report (non-distant report with rows, as
`scripts/dataset/build.py`), sized by those issues. Issues downloaded = rows of the portal index
(`tasks/sources/index_markets_portal.tsv.gz`); read = ML_ done files (re-reads count once). `extract.py` also pulls
the facts of the portal titles (ids `adv<pub_id>`, `unl<lccn>`). `<work>/q` may be a symlink to an up-to-date
queue-state checkout (read only). "Year by year" switches to the original map.

Papers from other newspaper sites in the year-by-year view (Nebraska): `build.py` adds every portal paper in
`data/portal/reading_titles.csv` (main) as a held paper with `src` "adv" (and `h`, the Advantage host) or "unl", placed
at its town there (joined to a CA town of the same name within ~25 km, else a new town). Its "held" issues are the
issues downloaded and queued from the site (the portal index, `tasks/sources/index_markets_portal.tsv.gz`), its reads,
home-town reports and prices come from the same queue extraction as CA papers. The town panel names the site, and
`nonca.py` counts a directory title in the same town with a similar title (ratio >= 0.8) and overlapping years as that
held paper (its years go to the paper's `pub`) rather than as a grey "not in CA" ring. A CA title's own published years
that CA lacks are print-run gaps of that paper (pale-gold `m` years and `pub`), not entries in the non-CA list.
`rail.py` drops duplicate stops (same GNIS name at the same point); `shot.js` checks the all-years view and a portal
town's panel, then switches to the year-by-year view. The canonical dataset (`market_local/dataset/latest` on HF) is
not used: up to the 2026-12-12 build its portal rows have no paper town/state and its coverage has no portal issues.

