# georef/ (reserved, empty so far)

Georeferencing of each staged sheet. Planned: one parquet per state, `georef/<state>.parquet`, one row per
(item, sheet, version):

| column | meaning |
|---|---|
| item, sheet | as in `index/staged/` |
| gcps | list of {px, py, lon, lat, source}: control points; px/py in the **staged JPEG's** pixel space (half the master's linear size; multiply by `src_width / width` for the LoC master) |
| crs | CRS of lon/lat (EPSG:4326) |
| transform | `affine`, `poly2` or `tps`, with its parameters (`params`, JSON) mapping staged-JPEG pixels to the CRS |
| rmse_m | residual error of the fit, metres |
| method, version | how the points were found (hand, street-network matching, model name) and a version tag |

Licence: CC-BY-4.0 (see the dataset card).
