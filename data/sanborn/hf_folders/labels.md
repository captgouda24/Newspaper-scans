# labels/ (reserved, empty so far)

Text read from the sheets (street names, house numbers, business and use labels, stories, construction notes).
Planned: `labels/<state>.parquet`, one row per label: item, sheet, bbox (x0, y0, x1, y1 in the staged JPEG's pixel
space), text, kind (street, house_number, use, stories, material, note, title), footprint_id (when tied to a
building), confidence, model, version.

Licence: CC-BY-4.0 (see the dataset card).
