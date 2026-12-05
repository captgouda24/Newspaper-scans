# Maps workstream report (Harrisburg test region)

## Round 5: wider Blue Book coverage, AAA 1917/1919, RM 1924 west, and the start of the national build (2026-12-05)

**What ran (shards 92–198).** 107 shards, 3 or 4 per agent:
- Blue Book sections around Harrisburg for 1916 and 1920 (59 shards): Philadelphia, Lancaster, Reading, Easton, Williamsport, Bedford, Altoona, Gettysburg, Hagerstown and Baltimore.
- AAA main-traveled-routes maps, 1917 and 1919: 16 tiles each.
- Rand McNally 1924, PA Western Section: 16 rail tiles.

All 198 manifest rows are done except 3 deferred pilot rows (5, 12, 15).

**Totals.**
- `data/maps/edges_observed.csv`: 23,436 observations.
- `data/maps/towns.csv`: 3,062 towns.
- `data/maps/panel_edges.csv.gz`: 119,626 panel rows.
- `data/maps/edges_consensus.csv` (confirmed / probable / weak):

| Mode | Confirmed | Probable | Weak |
|---|---|---|---|
| Road | 2,185 | 898 | 496 |
| Steam rail | 849 | 1,954 | 164 |
| Electric | 70 | 100 | 172 |

**Geocoding fixes.**
- Geocoding now uses a mid-Atlantic GNIS gazetteer (PA, NJ, MD, DE, NY, VA, WV, OH, DC), so Blue Book routes into Baltimore, NJ and NY resolve.
- Each Blue Book route is geocoded from every same-name candidate for its first place. At each step the candidate whose crow-fly distance best fits the printed mileage wins, and a backward pass resolves places the forward pass missed.
- Continuations printed after an odometer reset are now shifted onto the route's running mileage. Route 772 Baltimore–Bedford had been interleaved.
- Both endpoints geocoded: 83–91% of Blue Book edges, depending on edition. Detour ratio median 1.06–1.08, with 5–9% outside [0.8, 1.6].

**Accuracy.**

| Check | Result |
|---|---|
| AAA 1917 vs Blue Book 1917 (166 pairs) | direct recall 66%; connected within 20% 82% |
| AAA 1919 vs Blue Book 1920 | direct recall 71%; connected 81% |
| AAA 1924 vs Blue Book 1920 / 1923 | direct 73% / 68%; connected 85% / 82%; improved-binary agreement 0.82 / 0.85 |
| Clason 1926 vs Blue Book 1920 / 1923 | direct 74% / 71%; improved-binary agreement 0.88 / 0.92 |
| AAA 1916–1919 line class vs Blue Book surface | 92% of "main artery" spans are macadam or better in the Blue Book. These maps have no surface legend, so the improved-binary metric does not apply to them. |
| RM 1924 West steam rail vs Atack 1911 (330 scorable edges) | precision 0.87, recall 0.58 |
| Roads, AAA 1916 vs AAA 1919 (1,022 common towns) | 1,101 pairs in both; 134 only in 1916; 116 only in 1919 |

**Measured usage (shards 92–198).**

| Source | Shards | Tokens | Edges | Tokens per edge |
|---|---|---|---|---|
| Blue Book 1916 | 23 | 1.57M | 1,698 | 925 |
| Blue Book 1920 | 36 | 2.41M | 3,218 | 748 |
| AAA 1917/1919 tiles | 32 | 1.46M | 3,050 | 479 |
| RM 1924 West rail | 16 | 0.61M | 799 | 765 |

The workstream total is now 12.5M tokens over 195 shards.

**National build (toward a year-by-year US network for market access).**
- National GNIS gazetteer: `data/national/gazetteer_gnis_us.csv.gz`, 188,561 places.
- National rail node-link edges from Atack for 1898, 1903 and 1911: 126k, 132k and 148k station pairs.
- The Donaldson–Hornbeck (2015) and Hornbeck–Rotemberg (2024) network databases are archived on HF. Their 1911 and 1920 rail layers are identical in the two releases.
  - The 1920 layer was hand-traced separately from 1911.
  - Of its line, 7,837 miles lies more than 1.5 km from any 1911 line. That length is concentrated in TX, FL, MT, CA, OK and OR, with only 72 miles in PA, consistent with a mature eastern network.
  - These pieces form the 1920 national rail benchmark (`data/national/rail_atack_1920_*`).
- Clason's Touring Atlas 1926: all 44 sheets (every state plus Ontario/Quebec) are on HF.
  - Automatic georeferencing works on them unchanged. Ohio: 78 control points, leave-one-out median 1.3 km. New York: 27 points, 0.85 km.
  - Each sheet is tiled only where it covers its own state(s), so borders are read once (about 25 tiles per sheet).
- **Market access for every newspaper place:** `scripts/maps/26_market_access.py`, method in `notes/market_access.md`.
  - Covers the 1,220 Chronicling America places active 1900–1925, for every year 1900–1925.
  - Uses Donaldson–Hornbeck freight costs on the multimodal network and county populations from the NBER/Forstall census file.
  - Roads vary by year only in the Harrisburg region until national road reading is done.

## Round 4: AAA 1916 roads and RM 1912 rail/interurbans on the same core grid (2026-12-05)

**What ran.** Fresh subagents ran 32 more shards, at 4 tiles per agent:
- AAA "Main traveled routes through Pennsylvania" 1916 (LoC 73693017, sheet 1): 16 tiles, 1,703 road edges, about 80% high confidence.
- Rand McNally Library Atlas 1912, PA Eastern Section: 16 tiles, 856 steam and 183 electric edges.

All 91 manifest rows are now done.

**Totals now.**
- `data/maps/edges_observed.csv`: 12,103 observations.
- `data/maps/towns.csv`: 1,993 towns.
- `data/maps/panel_edges.csv.gz`: the yearly panel.
- Road observations exist for 1910, 1915, 1916 (Blue Book and AAA map), 1917, 1920, 1923, 1924 and 1926.
- Steam-rail observations: Atack 1898, 1903 and 1911, plus maps for 1912 and 1924.
- Interurban observations: 1912 and 1924.

**Accuracy.**

| Check | Result |
|---|---|
| RM 1912 steam rail vs Atack 1911 (477 scorable edges) | precision 0.93, recall 0.59 |
| RM 1924 steam rail vs Atack 1911 | precision 0.90, recall 0.56 |
| AAA 1916 vs Blue Book 1916 (140 pairs) | direct recall 65%; connected within 20% 84% |
| Steam rail, RM 1912 vs RM 1924 (507 common towns) | 388 pairs in both; 45 only in 1912; 37 only in 1924 |
| Interurbans, 1912 vs 1924 (132 common towns) | 70 in both; 31 only in 1912; 19 only in 1924 |
| Roads, AAA 1916 vs AAA 1924 (774 common towns) | 637 in both; 212 only in 1916; 158 only in 1924 |

**Reading the comparison rows.**
- Pairs found on only one map combine real openings and closings with reading misses. Recall is about 60–75% per map, and adjacency changes when a newer map names an intermediate town.
- These pairs are listed in `output/maps/cmp_*.csv` as leads to check, not as findings.
- Repeat agreement between two independent readings of maps 8–12 years apart is about 85–90% for rail. That is an upper bound on how much true change these maps can detect.

**Measured usage.** 88 shards with harness token counts.
- At 4 tiles per agent, a map tile costs 44k–61k tokens, against 100k–153k for 1 tile per agent.
- Per edge: AAA 1916 about 470 tokens; RM 1912 rail about 950.

**Process issues.**
- Agents running in parallel overwrote each other's helper scripts in the shared scratchpad. No outputs were lost.
- The coordinating session's interim commits picked up some outputs before their agent had finished. Each agent confirmed that the committed content matched its final file.
- One agent's attempt to edit a neighbouring tile was blocked by the permission check. The runbook (`work/README_shards.md`) already says to keep temporary files in the shard's own folder and to edit only the shard's own output.

**Not done yet.**
- Owner hand checks (samples in `output/maps/handcheck/`).
- The RM western sheet (west of Harrisburg).
- AAA 1917/1919.
- A reconciliation step that uses map-to-map disagreement to build a "consensus" edge set.

---

## Round 3: more years, AAA 1924 surface map, 1924 rail and interurbans (2026-12-05)

**What ran.** Fresh subagents ran 40 more shards (all 59 manifest rows are now done):

- **Blue Book Harrisburg sections for 1915, 1916, 1917 and 1923** (8 shards of 13–15 leaves).
  - Leaf ranges were found with the archive.org search-inside API.
  - Road observations now exist for 1910, 1915, 1916, 1917, 1920 and 1923.
- **AAA "Official road map of Pennsylvania", c. 1924** (LoC 73693017, sheet 4; 16 tiles covering about 75 mi around Harrisburg).
  - Its legend separates improved roads (primary and secondary state system), authorized-but-unimproved roads, and minor fair-weather roads.
  - 1,454 edges, about 62% high confidence. No mileages are printed.
- **Rand McNally Commercial Atlas 1924, PA Eastern Section** (16 tiles from Harrisburg east): 820 steam-rail and 230 electric-railway edges.
- **AAA 1916 and RM 1912 sheets** are downloaded and georeferenced but not yet read.
- **Georeferencing** was automatic for all three new maps:

| Map | GCPs | Leave-one-out median error |
|---|---|---|
| AAA 1916 | 576 | 0.87 km |
| AAA 1924 | 274 | 0.65 km |
| RM 1924 | 513 | 0.67 km |
| RM 1912 | 556 | 0.65 km |

**Outputs.**
- `data/maps/edges_observed.csv`: 8,957 observations.
- `data/maps/towns.csv`: 1,733 towns.
- `data/maps/panel_edges.csv.gz`: the yearly 1900–1925 panel. It has 1,843 road pairs, 1,622 steam-rail pairs and 199 interurban pairs, stored gzipped.

**Accuracy.**

| Check | Result |
|---|---|
| Blue Book edition vs edition (15 pairs of editions, 1910–1923; 44–148 shared town pairs each) | 97–100% agree within 1 mi or 15%; median difference 0.0–0.2 mi |
| AAA 1924 vs Blue Book 1923 (254 pairs) | direct-edge recall 67%; connected within 20% 82%; improved/unimproved agreement 86% |
| AAA 1924 vs Blue Book 1920 (148 pairs) | recall 73% / 85%; improved agreement 82% |
| Clason 1926 vs Blue Book 1920 | improved agreement 88% |
| Clason 1926 vs Blue Book 1910 | improved agreement 33% (the gap is real paving between 1910 and 1926) |
| RM 1924 steam rail vs Atack 1911 (16 tiles, 477 scorable edges) | precision 0.90, recall 0.56 |

On the rail score:
- The 49 edges not in Atack are a mix of lines built after 1911, edges that skip a station Atack has, and reading errors. They are listed in `output/maps/val_rm1924_rail_vs_atack1911_pairs.csv` for review.
- Recall is lowest in the anthracite region and around Harrisburg, Reading and Lancaster, where agents left crowded lines out.

**Measured usage (harness token counts, 56 shards, 4.9M tokens in total).**

| Shard kind | Shards | Tokens per shard | Tokens per edge |
|---|---|---|---|
| Blue Book, 6 pages, 1 per agent | 8 | 86k–96k | about 2,600 |
| Blue Book, 13–15 leaves, 1 per agent | 8 | 121k–135k | about 530–1,900 (dense 1923 pages are cheapest) |
| Map tile, 1 per agent (Clason) | 8 | 100k–153k | about 2,050 |
| Map tile, 2 per agent (AAA 1924) | 16 | about 72k per tile | about 800 |
| Rail tile, 2 per agent (RM 1924) | 16 | about 63k per tile | about 960 |

Running two tiles per session halves the cost per tile. Co-authors should run 3–4 shards per session.

**Process notes.**
- Agents labelled routes "472R" and "460A" in three different ways. The edge builder now normalizes them.
- Two rail agents edited a neighbouring tile's output to make place names match across the tile edge. They said so; the edits are reasonable, but the runbook says one shard per runner. Cross-tile name matching should move into central post-processing.

**Not done.** Reading AAA 1916/1917/1919 (mid-1910s road connectivity) and RM 1912 interurbans for the whole region; the RM western sheet (west of Harrisburg); owner hand checks.
- Hand-check samples: `output/maps/handcheck/clason1926_all/` (60 edges) and `output/maps/handcheck/aaa1924_sample/` (40 edges).

---

## Round 2: scale-up (2026-12-05, after "press on")

**What ran.** Fresh subagents ran 16 more shards, each with only the repo runbook (`work/README_shards.md`) and no context from the coordinating session. All 19 rows of `work/map_shards.csv` are now done:
- all 9 tiles of the Clason 1926 map: 545 road edges, 136 of them high confidence;
- Blue Book 1920 vol. 3, Harrisburg section: routes 471–488 in 6 shards, 218 edges;
- Blue Book 1910 vol. 3, Harrisburg section: routes 351–373 in 4 shards, 128 edges.

**Outputs.**
- `data/maps/edges_observed.csv`: 2,967 source observations.
- `data/maps/towns.csv`: 572 towns.
- `data/maps/panel_edges.csv`: the yearly 1900–1925 panel, 36,478 rows. It covers 682 road pairs, 712 steam-rail pairs and 9 interurban pairs. Every filled cell is flagged in the `basis` column.

**Accuracy (all 9 tiles).**

| Check | Result |
|---|---|
| Map vs Blue Book 1920, 104 shared town pairs | direct-edge recall 74%; connected within 20% of BB miles 80%; printed mileage within 1 mi/15% on 51 of 57 (89.5%); 1926 surface ≥ 1920 surface on 96% |
| Map vs Blue Book 1910, 59 pairs | recall 73%; mileage agreement 92% |
| Blue Book 1910 vs 1920, 44 pairs read by different agents from different editions | all 44 within 1 mi/15%; median difference 0.13 mi |
| Detour ratio, 353 map edges with miles | 13% outside [0.8, 1.6]: 7% of high-confidence edges, 17% of low |
| County check, BB 1920 improved share vs OPR 1909 % improved (21 PA counties) | Spearman 0.02: uninformative |

The county check is uninformative for two reasons. By 1920 nearly all touring routes are macadam or stone in every county. And 1909 is too early for a 1920 source. A useful version needs OPR Bulletin 386 (1914) against the 1915 Blue Book. `data/maps/opr1909_pa_county.csv` is parsed and checked: its county sums equal the printed state totals.

**Measured usage (harness token counts for each subagent, so the figures include all session overhead).**

| Shard kind | Shards | Tokens per shard (min–max) | Mean | Tokens per edge |
|---|---|---|---|---|
| Map tile, Clason 1926 (4 quadrant crops plus self-made zooms) | 8 | 100k–153k | 122k | about 2,050 |
| Blue Book page range (5–6 pages) | 8 | 86k–96k | 92k | about 2,600 |

An empty Blue Book shard, with no routes on its pages, still cost 86k tokens. So **roughly 80k of every shard is fixed overhead** for a fresh session, and the marginal cost of a Blue Book page is about 2–4k tokens. Shards should therefore be larger: 15–20 pages per Blue Book shard, or 2–3 map tiles per session. A person running shards back to back in one session pays the overhead once.

**Sizing for one region.** Rough, from these numbers:
- One map edition is 9–12 tiles, about 1.1–1.5M tokens.
- One Blue Book edition section is 10–14 routes. At 15–20 pages per shard that is about 2 shards, roughly 0.2–0.3M tokens.
- A full region with about 6 Blue Book editions and 2–3 map editions comes to roughly **4–6M tokens**.

**Issues found and fixed during scale-up.**
- *Page boundaries:* routes spanning two shards were cut off. Prompt v2 adds continuation records, and the edge builder merges them.
- *Mileage resets* and "Note (a)" variants: handled by prompt v2.
- *A book misprint* (Route 487 "White Hall 53.6" after 55.9): the non-monotone place is dropped and flagged.
- *Renamed towns:* alias table in `scripts/maps/geo.py` (Mauch Chunk is now Jim Thorpe).
- *Place names geocoded far from the route start:* the first place is now searched region-wide.
- *Subagents sharing a scratch folder* collided once; the runbook now says to use the per-shard folder.

**Remaining weak points.**
- Map surface class. Agents reported, and the self-check confirmed, that hard-surfaced and macadam symbols are easy to confuse without the legend crop. Supplying the legend crop in `prepare` is the next fix.
- Crowded urban clusters (Philadelphia, Wilkes-Barre, the anthracite towns, inner Harrisburg). They are left out, or marked low. Smaller tiles there would help.
- Road coverage before 1920 rests on the 1910 Blue Book, Harrisburg section only (76 road pairs). The 1915–1917 Blue Books and other section cities are the next shards.

**Hand check.** A random sample of 60 edges across all tiles is in `output/maps/handcheck/clason1926_all/`; the first-round tile is in `output/maps/handcheck/clason1926_r1c1/`. Neither has had an owner review yet.

**Citations:** see `notes/maps_citations.md`. The Atack data is cited as its author asks (`data/raw/maps/atack/README.md`).

---

# Round 1: worked example

Branch `claude/maps`, 2026-12-05. The plan is in `notes/maps_plan.md`; sources are in `notes/maps_sources_inventory.md`.

## What was run
1. **State road map.** Clason, "Mileage map of the best roads of Pennsylvania", 1926 ([Rumsey 13359.019](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~368041~90135300)).
   - Georeferenced automatically.
   - One tile read end to end: `clason1926_r1c1`, about 70×50 miles centred on Harrisburg.
2. **Blue Book section.** Official Automobile Blue Book 1920 vol. 3, pp. 501–507 ([IA](https://archive.org/details/case_gv1024_a92_1920_vol_3)): routes 481–485, Harrisburg to Lancaster, Baltimore (×2), Gettysburg and Hagerstown.
3. **Rail check.** One crop of Rand McNally 1912 "Pennsylvania (Eastern Section)" around Harrisburg ([Rumsey 2790.061](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~308343~90078505)), scored against Atack 1911.
   - This was added because the brief asked for a rail score against Atack.
   - Following your note, road maps are the main target.

**Combined output** (`scripts/maps/12_assemble.py`):
- `data/maps/edges_pilot.csv`: 162 edges. Roads: 68 from the 1926 map and 62 from the 1920 Blue Book. Rail (1912): 23 steam and 9 electric.
- `data/maps/towns_pilot.csv`: 113 GNIS towns.
- Four names were not found in GNIS: Balfour, Centerville (Cumberland Co.), Clarks Ferry, and Pleasant Hill (York Co.).

## Accuracy

### Georeferencing (Clason 1926, no manual control points)
- OCR found 692 labels whose text matches a GNIS name. RANSAC kept 126 consistent ones.
- After snapping to town-circle symbols there are 125 control points.
- Leave-one-out error: median **1.5 km**, 90th percentile 2.8 km. That is about 0.8 mm on the paper map at 1:1.8M.
- Without snapping the median was 3.5 km.

### Blue Book 1920, routes 481–485 (62 edges)
- **Arithmetic.** Cumulative miles increase monotonically and every route ends at its printed total.
  - Route 483's printed surface summary disagrees with its own breakpoints by 1.0 mi. That is in the book, not in the extraction.
- **Geocoding.** 63 of 66 place mentions matched GNIS. The three misses are small places absent from GNIS.
- **Detour ratio** (road miles / straight-line miles). Median 1.03.
  - All 40 edges longer than 3 miles fall in [0.8, 1.6].
  - Shorter edges fail only because GNIS points are offset from the Blue Book's reference corners. Example: Harrisburg–Lemoyne, 1.1 road miles vs 2.3 straight-line.
- **Transcription accuracy against the page has not been independently measured.** I read the pages myself. A hand check of the 62 rows against the page images is the remaining step (page links are in the JSON).

### Clason 1926 tile r1c1 (68 edges: 28 high confidence, 40 low)
- **Against the Blue Book 1920** (19 town pairs that both sources name inside the tile):
  - The map has a direct edge for **14 of 19 (74%)**.
  - Of 12 direct edges with a printed number, the mileage agrees within 1 mi or 15% for **11 (92%)**; median absolute difference 0.35 mi.
  - Surface: the 1926 class is equal to or better than the 1920 Blue Book class on **16 of 16**. Expected, since roads only improved.
  - Misses:
    - Harrisburg–Lemoyne and Lemoyne–Camp Hill sit in the crowded area around the Harrisburg star.
    - Carlisle–Shippensburg is the main road west, missed entirely.
    - York Haven–Emigsville.
    - Camp Hill–New Kingstown was read as 12 mi; the Blue Book says 7.9.
- **Detour ratio.** 7 of 55 edges with printed miles fall outside [0.8, 1.6].
- **Self-check** (same model, separate narrow look at zoomed crops of 24 random edges; not independent ground truth):
  - edge exists: 22 yes, 2 unclear, 0 no;
  - printed miles: 18 of 20 correct;
  - surface class: 16 correct, 3 wrong, 5 unclear. Surface is the weakest field. Heavy solid (concrete) vs heavy dotted (hard surfaced) is the usual confusion.
- **Owner hand check: not yet done.**
  - `output/maps/handcheck/clason1926_r1c1/index.html` shows all 65 geocoded edges as crops with A and B circled.
  - Record verdicts in `handcheck.csv`. My self-check verdicts are in `model_selfcheck.csv` for comparison.

### Rail: RM 1912 Harrisburg crop vs Atack 1911
- 23 steam edges read; 19 could be scored (both stations within 1.2 km of an Atack line).
- **Precision 18 of 19 (95%). Recall 18 of 29 (62%).**
- Recall counts Atack links that are direct (network miles ≤ 1.3 × straight line + 1) between stations I named.
- Most misses are links I did not list (Lemoyne–Paxtang, Lemoyne–Steelton and Lemoyne–Marysville across the river) or artefacts of GNIS points for hamlets (Duncannon–Inglenook).
- Electric edges (9) are not scored: no ground truth exists.

### Reading of these numbers
- On a legible road map with printed mileages, the tile-level vision pass rarely invents edges in the cases checked: rail precision 95%, no invented road edge in the self-check sample.
- It does miss edges: recall is 60–75%, worst in dense urban areas.
- This is better than the general benchmark figures cited in `notes/infrastructure_sources.md` (CartoMapQA 27–38% route connectivity). Those test path-finding on arbitrary maps, which is a harder task than listing adjacent labelled towns with printed distances.
- Two fixes are cheap: smaller tiles in dense areas, and a second "what is missing" pass seeded with the Blue Book towns.

## Usage of this session (estimates, for sizing shards)
The session has no per-call token meter, so these are estimates.
- Image tokens are estimated as width × height / 750 of what was actually shown.
- Output tokens are my estimate of what was written.

| Unit | Image input | Output | Notes |
|---|---|---|---|
| 1 map tile (Clason, 4 quadrants of 1120×896) | ~5.4k | ~10k | 68 edges, so ~230 tokens per edge |
| 1 Blue Book page range (7 pages of ~1150×2000, plus one partial page) | ~24k | ~6k | 62 edges, so ~480 tokens per edge |
| Rail crop (1 image of 1400×1100) | ~2k | ~3k | 32 edges |
| Self-check of 24 edges (6 montages of 1400×1400) | ~16k | ~3k | ~800 tokens per checked edge |
| Source-inventory sub-agent (one-off) | — | — | 210k tokens total (measured by the harness) |

**Real per-shard cost.** In a fresh session it will be higher than the table, because of the prompt, file reads, tool calls and context re-reads. A reasonable planning figure is **40–80k tokens per map tile or Blue Book shard**. Shard runners should paste `/cost` (or the usage display) into the manifest's `usage_note` so this can be replaced by measured numbers.

**Sizing for one region.**
- A 150-mile radius on the Clason sheet is about 25–30 tiles per map edition.
- One Blue Book edition's routes in the region is roughly 20–30 page-range shards (Harrisburg, Gettysburg, Lancaster, York, Reading, Baltimore and Philadelphia sections). This count is a rough guess, not counted.

## Problems and caveats
- **The repo became public on `main` today.** This branch contains:
  - Atack's shapefile zip (the data page asks for citation; no licence stated);
  - hand-check crops derived from Rumsey scans (CC BY-NC-SA);
  - Blue Book OCR text (public domain).

  The full scans are only in the private HF dataset. Decide whether the Atack zip should move to HF before this branch is merged.
- **Surface classes are harmonized to Clason's four classes.** Blue Book phrases like "stone, dirt and gravelly dirt" map to `other` when dirt dominates. The mapping is in `scripts/maps/geo.py` and is crude.
- **Blue Book edges via another route** (Westminster–Baltimore, 29.1 mi along Route 495) are flagged `not_adjacent_via_other_route`.
- **Not done yet:**
  - the county mileage check against OPR Bulletin 41;
  - the yearly fill (1900–1925 panel);
  - the other 8 tiles and 4 Blue Book shards in `work/map_shards.csv`.

## Next steps (after your review)
1. You hand-check `output/maps/handcheck/clason1926_r1c1/` (or a 30-edge subset), plus 1–2 Blue Book pages. Then set acceptance thresholds.
2. Decide the per-year source list for the chosen pilot region once `output/coverage/REPORT.md` exists.
3. Open the `map_edges` queue type. Add a second-pass "missing edges" prompt and halve tile size in urban areas.
4. Build the yearly panel with fill flags, and run the OPR county-mileage check.
