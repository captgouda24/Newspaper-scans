# Maps workstream: first milestone (worked example, Harrisburg test region)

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
