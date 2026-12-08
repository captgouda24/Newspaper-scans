# National road and rail network, 1900–1925: plan for a year-by-year US GIS for market access

Status: draft, 2026-12-05, branch `claude/maps`. It builds on the Harrisburg pilot (`output/maps/REPORT.md`).

**Goal.** A GIS of the contiguous US with the road and rail network for each year 1900–1925. For each year it should give, by mode:
- links: geometry, or at least town-to-town polylines;
- link attributes: length, mode, road surface;
- nodes: towns, which aggregate to counties.

That is enough to compute shortest-path transport costs between counties or towns, and from them market access in the Donaldson–Hornbeck sense, year by year.

## What the pilot established
- **Text sources (Blue Books).** Extraction from page images is accurate.
  - 97–100% of town pairs agree within 1 mile or 15% between independent readings of different editions.
  - Cost is roughly 0.5–2.6k tokens per edge.
- **Road maps with printed mileages or clear symbols** (Clason, AAA), read tile by tile:
  - The vision model rarely invents edges.
  - Recall is 65–75% for direct edges, 80–85% for connections along a path.
  - Improved/unimproved status agrees with Blue Books 82–88% of the time.
  - Cost is about 45–60k tokens per tile when an agent runs 4 tiles.
- **Rail maps against Atack.** Precision 0.90–0.93, recall 0.56–0.59.
- **Automatic georeferencing** (OCR labels matched to GNIS, then RANSAC, then snapping to town circles) works on every map tried. Median error is 0.65–1.0 km and no manual control points are needed.
- **Classical change detection of new rail lines on Rand McNally atlas sheets is unreliable.** Railroads, streams and lettering are all thin black lines on those maps, and Atack's geometry sits 20–40 px from the printed lines. Not recommended without a colour-separated source.

## Rail (steam), national
| Years | Source | Status / cost |
|---|---|---|
| 1826–1911 | Atack GIS (`InOpBy` benchmark years 1898, 1903, 1911) | Downloaded. Already a national line GIS, no cost. |
| 1920 | Donaldson–Hornbeck network database (2015) / Hornbeck–Rotemberg (2024); identical rail layers | **Done.** The 1920 layer was hand-traced separately. 7,837 miles lie more than 1.5 km from any 1911 line, mostly TX, FL, MT, CA, OK and OR (only 72 mi in PA). They were added to Atack 1911 to form `data/national/rail_atack_1920_*`. Archives are on HF under `maps/nber/`. |
| 1912–1919 timing | not in DH/HR (decadal) | Open. Time the 1920 additions with ICC state mileage by year, or RM 1912/1924 readings in the states concerned. |
| 1912–1925, if DH/HR lack it | Rand McNally state maps 1912 (Library Atlas) and 1924 (Commercial Atlas), all states on Rumsey | Vision reading at about 55k tokens per tile. A 1:540k state sheet is about 40 tiles, so roughly 100M tokens per edition nationally. |
| | Cheaper: read only tiles where ICC state mileage changed | ICC *Statistics of Railways* gives miles by state and year; reading would be restricted to states and areas with net change. |

**Recommendation.** Use Atack plus DH/HR 1920 if confirmed. Then target vision reading at states with large 1911–1925 mileage changes, using ICC state totals. Nationally, mileage peaked about 1916 at about 254k miles and declined slowly, so changes are concentrated, not everywhere.

## Electric interurbans, national
- No GIS exists.
- Sources:
  - the red electric lines on Rand McNally 1912 and 1924 state maps, read in the same pass as rail;
  - Hilton & Due (1960) route lists (print only);
  - McGraw *Electric Railway Manual* (archive.org) for opening and closing years.
- Interurbans were concentrated in about 15 states (OH, IN, IL, MI, PA, NY, NJ, CA, IA, WI, MA, CT, TX, UT, WA), so the cost can be limited to those.

## Roads, national
- **No pre-1930 road GIS with surface type exists** (see `notes/infrastructure_sources.md` on main).
- **Proposed design: a node-link road network.**
  - Nodes are GNIS towns.
  - A link exists between adjacent towns connected by a mapped road.
  - Attributes are road miles (printed, otherwise great-circle × detour factor) and surface class by year.
- **Sources, in order of national completeness:**
  1. **Clason's Touring Atlas, one map per state.** Rumsey holds complete 1926 and 1931 editions (49 maps each); Clason published annually 1923–31. The legend separates concrete, hard-surfaced, macadam & gravel and other roads, and miles are printed. At about 9–12 tiles per state, that is roughly 500 tiles per edition, or about 25M tokens per edition at 4 tiles per agent.
  2. **Rand McNally Auto Trails district maps**, 1917–1926 (20-odd districts covering the US). Main roads with mileages and no surface. On Rumsey for 1920 and 1924; holdings by year are being checked.
  3. **Automobile Blue Books**, 1901–1929, regional volumes (12 volumes in 1921). Text, accurate, about 100–130k tokens per 15-page shard. A full national edition is roughly 8–10k pages, or about 60M tokens. Use selectively for years before the maps (1906–1916).
  4. **State highway department official maps**, annual from about 1918 in many states (Indiana, Oregon, Minnesota, Wisconsin and others). They show state systems and surface.
  5. **OPR county road statistics** for 1904, 1909 and 1914: county miles of improved roads by type. These are aggregates, not a network. They give county-level surface shares to interpolate link surfaces before the map years. The PA 1909 table is already parsed (`data/maps/opr1909_pa_county.csv`).
- **Recommended path.**
  - Link geometry from Clason 1926 nationally, as the base road graph.
  - Surface in 1931 and 1926 from the two Clason editions.
  - Surface in 1923–25 from Clason editions found elsewhere (HathiTrust/MSU).
  - Before 1923, assign surface from Blue Book route summaries where read. Elsewhere use OPR 1914/1909/1904 county improved shares, applied to the county's links: a probability of improved, or a cost weight.

## Cost summary (rough, at measured rates)
| Item | Tokens |
|---|---|
| Clason 1926 national | about 25M |
| Clason 1931 national | about 25M |
| Rand McNally rail and interurban, targeted states only | about 20–40M |
| Blue Books, selected regions and years | about 10–30M |
| Atack, DH, HR, OPR tables | about 0 (compute only; OPR parsing needs a few vision passes for bad OCR) |

That is about 80–120M tokens for the first national version. Split as shards across co-authors, at 1–2M tokens per person per week, this needs a team effort spread over several weeks. Exact figures will be recalibrated from the manifest's measured usage.

## Status (round 5)
- **National rail benchmarks:** node-link networks for 1898, 1903, 1911 and 1920 (`data/national/`).
- **Clason 1926:** all 44 sheets fetched, with automatic georeferencing and tiling per sheet (`scripts/maps/24`, `25`, `27`). The first batch was refetched after a stitching bug (the server caps tiles at 1536 px).
- **OPR 1909 county road tables:** 16 shards queued for the whole US (`prompts/national/opr_county_v1.md`). They give county improved-road shares, used to set road costs before 1926.
- **Market access:** for all 1,220 newspaper places, 1900–1925 (`scripts/maps/26_market_access.py`, `notes/market_access.md`). It uses rail, the dirt-road fallback, DH waterways and regional roads.

## Immediate next steps (earlier list)
1. Inspect the DH 2015 and HR 2024 network databases: years, coverage and post-1911 lines.
2. Build a national GNIS gazetteer (all states) and national Atack node-link edges for 1898, 1903 and 1911. This is compute only.
3. Queue national Clason 1926 state shards in the manifest (all 49 maps), then run the pilot states first.
