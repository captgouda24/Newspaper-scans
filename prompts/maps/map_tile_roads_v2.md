# Shard prompt: road edges from a georeferenced road-map tile (v2, any map)

Changes from v1:
- works for any road map;
- the legend crop is supplied as an image;
- the surface/line classes are given in the shard row (`classes=` in input_spec, also printed by `run_shard.py prepare`);
- printed mileage is optional, because some maps print none.

Pinned model: the model named in work/map_shards.csv. Output: JSON per `prompts/maps/map_tile_roads_v2.schema.json`.

## Instructions
1. Read the legend image first and learn how each class in `classes=` is drawn on this map.
2. Read the tile quadrants. List every **road edge**: a drawn road segment running between two **adjacent named places** (town circles or dots), with no other named place on the segment between them.
3. For each edge give:
   - `a`, `b`: place names exactly as printed.
   - `miles`: the printed mileage on that segment, or null if none is printed. Never estimate.
   - `surface`: one of the `classes=` values for the line symbol, or `unclear`. If the symbol changes along the segment, use `mixed` and describe it in `note`.
   - `route_marker`: the route number or shield on the segment, or null.
   - `confidence`: `high` only if both names, the line and its class are clearly legible; otherwise `low`.
4. Rules:
   - Include an edge if at least one endpoint is inside the tile and the other endpoint's name is legible.
   - Report an edge only if you can see the line between the two places. Never complete connections you cannot see.
   - Do not report railroads, rivers, county or state boundaries, or trolley lines, unless `classes=` asks for them.
   - In crowded areas you may crop and enlarge parts of the images into `work/maps/shard_inputs/<shard>/`. Leave out pairs you cannot resolve; do not guess.
   - Also list `places`: every named place inside the tile.
   - Do not output coordinates.
