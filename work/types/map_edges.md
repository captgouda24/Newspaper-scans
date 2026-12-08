# Task type `map_edges`: read one road-map tile (Clason's Touring Atlas, 1926)

**Why.** The project is building a year-by-year GIS of US roads and railroads, 1900–1925, to measure how each newspaper town's market access changed. Clason's 1926 atlas is the only national road map of the period with road surface (concrete / paved / hard-surfaced / graveled / other) and printed mileages. One task is one tile of one state sheet, about 70 × 50 miles.

**Source.** Clason's Touring Atlas of the United States (1926), David Rumsey Map Collection, pub. list 13359.000 (CC BY-NC-SA). The scans are stitched and georeferenced on branch `claude/maps`, and the images are on the public Hugging Face dataset `captgouda24/newspaper-ads-data` under `maps/scans/clason1926/`.

## Steps
1. Run the task's `setup` command from the repository root. It installs four Python packages and fetches the runner, the prompt and the shard manifest from branch `claude/maps`. Do not commit these files.
2. `python3 scripts/maps/run_shard.py prepare <shard_id>`, with `shard_id` taken from the task params.
   - It downloads the sheet from Hugging Face.
   - It cuts the tile into 4 overlapping quadrants, enlarged 1.6×, plus a legend crop, all in `work/maps/shard_inputs/<shard_id>/`.
   - It prints the prompt file, the schema, the `classes=` list and the output path.
3. Read `prompts/maps/map_tile_roads_v2.md` and `prompts/maps/map_tile_roads_v2.schema.json`, and follow them exactly.
   - Read the legend image first, then all 4 quadrants: a = top-left, b = top-right, c = bottom-left, d = bottom-right.
   - Legend → class: Concrete → `concrete`, Paved → `paved`, Hard surfaced (main or secondary) → `hard_surfaced`, Graveled (or Macadam & gravel) → `graveled`, Improved → `improved`, Other thoroughfares → `other_thoroughfare`.
   - Small numbers printed along a road are the miles between the two adjacent dots.
   - If the legend crop is cut off, find the ROAD LEGEND on the sheet or infer the classes from the line styles, and say so in `reading`.
   - In crowded areas, crop and enlarge with PIL into `work/maps/shard_inputs/<shard_id>/`.
   - **Precision matters more than recall.** Never report a connection you cannot see. Mark an edge `low` confidence whenever a name, the line or its class is not clearly legible.
4. Write the output JSON:
   - Use the path printed in step 2, with `"model"` set to the model you used.
   - Validate it: `python3 -c "import json,jsonschema;jsonschema.validate(json.load(open('<out>')),json.load(open('prompts/maps/map_tile_roads_v2.schema.json')))"`.
5. Copy the output JSON into a results folder and finish:
   - `mkdir -p /tmp/res/<task_id> && cp <out> /tmp/res/<task_id>/`
   - `python3 scripts/queue.py done --who "<name>" --id <task_id> --results /tmp/res/<task_id> --items <number of edges> --tokens <subagent tokens> --notes "<problems>"`

## Model and effort
- Opus at default effort. Map reading needs care; low effort misses edges and misreads classes.
- One subagent per task. With `--batch 5`, start the 5 subagents in parallel.
- A tile costs about 40–60k tokens.

## Checks done centrally (not by you)
- Each place name is geocoded through the sheet's georeference and the GNIS gazetteer.
- Printed miles are checked against crow-fly distance (detour ratio).
- Edges are compared with Automobile Blue Book routes and with the neighbouring tiles.
- In the regional pilot, this procedure read 70–74% of Blue Book town pairs directly, and 80–85% along a path. The improved/unimproved class agreed with the Blue Books 82–92% of the time.
