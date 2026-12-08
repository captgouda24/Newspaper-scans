# Transport network from scanned maps and route guides: plan

Branch `claude/maps`, 2026-12-05.

**Target.** A yearly town-to-town edge list for 1900–1925. Each row has:
- town A and town B (GNIS ids);
- mode: steam railroad, electric interurban or road;
- road surface;
- distance;
- source plus page or map/tile id.

A town gazetteer with coordinates goes with it.

**Region.** The test region is Harrisburg, PA, the top provisional candidate. `output/coverage/REPORT.md` was not on `main` when this was written. All code takes a centre, a radius and a state list, so the method can be moved to another region.

**Sources.** See `notes/maps_sources_inventory.md` (this branch) and `notes/infrastructure_sources.md` (on `main`).

## 1. Sources chosen per mode and year

| Mode | 1900–1911 | 1912–1925 | Notes |
|---|---|---|---|
| Steam railroad | [Atack GIS](https://my.vanderbilt.edu/jeremyatack/data-downloads/); `InOpBy` gives 1903 and 1911 snapshots | Rand McNally state maps: Library Atlas 1912 ([Rumsey 2790.061](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~308343~90078505)) and Commercial Atlas 1924 ([Rumsey 201559](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~201559~3000595)); PA post route maps 1900–1924 ([LoC folders](https://www.loc.gov/item/2022589309/)); *Official Guide* on HathiTrust (not scriptable here) | Atack gives the base network. Maps only add lines opened or closed after 1911, which should be few in this region. |
| Electric interurban | Rand McNally 1912 red "electric lines"; McGraw *Electric Railway Manual* 1903/1905 on archive.org | RM 1912 and 1924 "Pennsylvania Electric Lines" index pages; McGraw 1913 company maps ([UT Austin](https://maps.lib.utexas.edu/maps/mcgraw_electric.html)) | No GIS exists. A few hundred route-miles per region, so a vision pass plus hand check is affordable. |
| Road, connectivity and distance | Blue Book 1910 vol. 3 ([IA](https://archive.org/details/baskes_gv1024_a92_1910_vol_3)) | Blue Book 1915/1916/1917/1920/1923 vol. 3 on IA, with gaps (1912, 1914, 1921, 1922, 1924) on HathiTrust | Text source with printed cumulative mileage. Gives about one observation every 1–5 years. |
| Road surface | Blue Book route surface summaries; OPR county tables for 1904, 1909 and 1914 (Bulletins 32, 41 and 386) | AAA "Pennsylvania main-traveled routes", annual 1916–1924 ([LoC 73693017](https://www.loc.gov/item/73693017/)); Clason road atlases, annual 1923–1931 (1926 PA: [Rumsey 13359.019](https://www.davidrumsey.com/luna/servlet/detail/RUMSEY~8~1~368041~90135300)) | The Clason legend has concrete / hard surfaced / macadam & gravel / other, which is the coarsest common surface scale. |

Years with no observation are filled by carrying the last observed state forward. A road edge never disappears, and a surface class never gets worse unless a source says so. Every filled cell is flagged in a `filled` column.

## 2. Method

1. **Gazetteer** (`scripts/maps/01_gazetteer.py`). USGS GNIS populated places, 2021 archive, which keeps historical names. Every name in every source is resolved to a GNIS id.
2. **Georeference before reading** (`05_georef.py`).
   - Reuse Allmaps or Rumsey control points where they exist; lookup method in the inventory note.
   - Otherwise do it automatically: Tesseract OCR of map labels, exact match of normalized names to GNIS, a RANSAC affine fit, snapping each control point to the detected town-circle symbol, then a 2nd-order polynomial fit with leave-one-out error.
   - No manual control points.
3. **Vision reading on tiles** (`06_make_tiles.py`; prompt `prompts/maps/map_tile_roads_v1.md`).
   - The model lists edges between adjacent named places, with the printed mileage, the legend surface class and a confidence flag. It never outputs coordinates.
   - Names are resolved to GNIS through the georeference (`07_tile_edges.py`): the candidate pair that fits the printed mileage wins, with a per-name vote across edges.
4. **Text sources** (`prompts/maps/bluebook_route_v1.md`, `10_bluebook_edges.py`).
   - Blue Book routes are read from page images. The archive.org OCR scrambles the mileage columns.
   - Output is a place list with cumulative miles and the surface summary converted to mileage intervals. Edges are consecutive places.
5. **Geometry** (secondary). Not needed for the analyses. If wanted, classic line extraction on USGS GeoTIFF topos following Uhl et al. (2022), not the vision model.

## 3. Validation design

| Check | Applies to | Ground truth | Metric |
|---|---|---|---|
| Rail vs Atack (`11_validate_rail_atack.py`) | map-extracted steam edges | Atack segments with `InOpBy` ≤ 1911; adjacency = network path between stations not passing another station, network miles ≤ 1.3 × straight line + 1 | precision, recall |
| Road map vs Blue Book (`08_validate_roads_bb.py`) | map road edges | Blue Book route edges on the towns both sources name | recall (direct edge); mileage agreement; surface ordering (later source ≥ earlier) |
| Detour ratio | every edge with a distance | printed miles / great-circle miles in [0.8, 1.6] | share flagged |
| Hand check (`09_handcheck.py`) | random sample of edges | owner reviews crops in `output/maps/handcheck/` | precision of edge, miles, surface |
| County mileage | roads, aggregated | OPR 1904/1909/1914 county improved-road miles | not yet run; needs a full county's edges |

## 4. Shard design

- **Manifest.** `work/map_shards.csv` has one row per map tile or Blue Book page range. Each row records the input spec (HF scan path and pixel crop, or archive.org pages and leaf offset), the prompt, the schema, the model, the output path, status, who ran it, when, the number of edges and a usage note.
- **Runner.** `scripts/maps/run_shard.py prepare N` fetches the inputs. `finish N` validates the output and updates the row.
- **Task type.** Fits `main`'s queue as type `map_edges` (`work/types/map_edges.md`), held until the hand check passes.
- **Unit sizes in the pilot.** One map tile is 1300×1000 px of the scan (about 70×50 miles at 1:1.8M), read as 4 quadrants. One Blue Book shard is about 5–7 pages.
