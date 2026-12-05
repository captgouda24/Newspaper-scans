# Shard prompt: road edges from a georeferenced road-map tile (v1)

Pinned model: the model named in work/map_shards.csv (pilot: claude-opus-5-5 in Claude Code).
Input: one tile image (`scripts/maps/06_make_tiles.py` output) plus the map's legend crop.
Output: JSON following `prompts/maps/map_tile_roads_v1.schema.json`, saved to `work/maps/tiles/<tile_id>.json`.

## Instructions given to the model
You are reading a 1920s road map tile. Using the legend, list every **road edge**: a drawn road segment
that runs between two **adjacent named places** (town circles, or labeled junction places) with no
other named place on the segment between them.
For each edge give:
- `a`, `b`: the place names exactly as printed (expand nothing; keep "Mt. Joy", "W. Fairview").
- `miles`: the mileage number printed along that segment, or null if none is printed.
- `surface`: legend class of the line symbol: `concrete` (solid heavy line), `hard_surfaced`
  (heavy line with dots/ticks), `macadam_gravel` (double line with fill pattern), `other`
  (plain double line, "other thoroughfares"), or `unclear`.
- `route_marker`: state highway number / trail symbol printed on the segment, or null.
- `confidence`: `high` if both names, the line and the number are clearly legible; else `low`.
Rules:
- Include an edge if at least one endpoint lies inside the tile and the other endpoint's name is legible.
- Do not report an edge unless you can see the line between the two places. Do not complete
  connections you cannot see; leave them out instead (precision matters more than recall).
- Do not report railroads, rivers, county or state boundaries.
- Also list `places`: every named place circle inside the tile (names as printed).
Location comes from the georeference + gazetteer, not from you: do not output coordinates.
