# Shard prompt: steam-railroad and electric-railway edges from a georeferenced atlas tile (v1)

For Rand McNally state maps (Library Atlas 1912, Commercial Atlas 1924 and similar):
- steam railroads are black lines with small station circles;
- each railroad has a red number keyed to the "Railroads" list printed on the sheet;
- electric (interurban/trolley) lines are drawn in red.

Pinned model: the model named in work/map_shards.csv. Output: JSON per `prompts/maps/map_tile_rail_v1.schema.json`.

## Instructions
1. Read the legend image, if one is given, then the tile quadrants.
2. List every **rail edge**: a drawn railroad between two **adjacent named stations/places** on that line, with no other named place on the line between them. For each edge give:
   - `a`, `b`: names exactly as printed;
   - `mode`: `steam` (black line) or `electric` (red line);
   - `rr_number`: the red route number printed along the line, or null;
   - `confidence`: `high` or `low`.
3. Rules:
   - Report an edge only if you can see the line connect the two places. Never complete connections you cannot see.
   - Where two lines run in parallel, record each line's edges separately.
   - Do not report roads, rivers, county or state boundaries.
   - Include an edge if at least one endpoint is inside the tile and the other's name is legible.
   - In crowded urban areas, leave out pairs you cannot resolve. You may crop and enlarge into `work/maps/shard_inputs/<shard>/`.
   - Do not output coordinates.
