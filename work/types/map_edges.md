# Task type `map_edges` (held: pilot done on branch `claude/maps`, waiting for the owner's hand check)

A task is one row of `work/map_shards.csv`: either one tile of a georeferenced road map, or one page
range of an Automobile Blue Book. The queue parameter is `{"shard_id": N}`.

## Steps
1. `pip install -q pandas pillow huggingface_hub jsonschema`
2. `python scripts/maps/run_shard.py prepare N`. It downloads the inputs and prints the prompt file,
   the schema and the image paths.
3. Follow the printed prompt file exactly:
   - map tiles: `prompts/maps/map_tile_roads_v1.md`
   - Blue Book pages: `prompts/maps/bluebook_route_v1.md`

   Read every listed image with the Read tool and write the output JSON. Do not output coordinates.
   Locations come from the georeference and the gazetteer.
4. `python scripts/maps/run_shard.py finish N "<name>" "<usage note>"`. This validates against the schema
   and updates the manifest row.
5. Hand in the output JSON through `queue.py done`, or commit it on the maps branch while the type is being designed.

## Model
Use the model in the manifest row (pilot: claude-opus-5-5). If you run another model, record it in the JSON `model` field.

## Checks done centrally (not by the runner)
- Geocoding and detour ratio (printed miles / great-circle miles): `scripts/maps/07_tile_edges.py`, `10_bluebook_edges.py`.
- Cross-source agreement with Blue Book routes: `08_validate_roads_bb.py`.
- Rail edges against Atack: `11_validate_rail_atack.py`.
