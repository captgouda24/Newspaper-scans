# Running a map or route-guide shard

Each row of `work/map_shards.csv` is one self-contained job: one map tile or one Blue Book page range.
No paid API is used: the reading is done by the Claude Code session that runs the shard, under the
runner's own account.

Tell Claude Code: **"run map shard N"** (in this repo, branch `claude/maps` until it is merged). The session should:
1. `git pull`, then `pip install -q pandas pillow huggingface_hub jsonschema`.
2. `python scripts/maps/run_shard.py prepare N`. This downloads the inputs into `work/maps/shard_inputs/N/`
   (git-ignored) and prints the prompt file, the schema and the image list.
3. Read the prompt file, then read each image and write the output JSON exactly as the prompt and
   schema say. Use the model pinned in the manifest row. If you use another model, note it in the JSON's `model` field.
4. `python scripts/maps/run_shard.py finish N "<your name>" "<usage note, e.g. from /cost>"`.
5. Commit `work/map_shards.csv` and the output JSON, then push.

Post-processing (geocoding, checks, edge list) is deterministic and is run centrally:
`scripts/maps/07_tile_edges.py`, `10_bluebook_edges.py`, `08_validate_roads_bb.py`, `12_assemble.py`.
