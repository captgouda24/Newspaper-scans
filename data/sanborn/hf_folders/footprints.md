# footprints/ (reserved, empty so far)

Building footprints segmented from the sheets. Planned: GeoParquet (WGS84 geometry, `geo` metadata), partitioned by
state, `footprints/state=<state>/part-<n>.parquet`, one row per building polygon on a sheet:

| column | meaning |
|---|---|
| item, sheet, footprint_id | sheet and a per-sheet id |
| geometry | polygon in EPSG:4326 (via `georef/`), null until the sheet is georeferenced |
| pixel_polygon | the polygon in the staged JPEG's pixel space (WKT) |
| material | Sanborn colour/construction class: brick, frame, stone, iron/metal-clad, adobe, fireproof, other |
| stories, use, address | from the sheet's labels where read (see `labels/`) |
| confidence, model, version | segmentation model and score |

Licence: CC-BY-4.0 (see the dataset card).
