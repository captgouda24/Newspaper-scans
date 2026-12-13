# Task type `rail_segment`: one page of a new-railroad-construction record

Version: v1 (2026-12-13). Output schema `rail_segment/v1`. Don't edit this file in a collaborator session.
Design: `notes/rail_dates.md`.

## Why
Many towns are never named in a company history: they lie on a segment "opened from A to B". The Railroad Gazette's
annual "Record of New Railroad Construction" (January issues, years 1871-1916) and Poor's construction tables list
every year's new track by state and company, with termini and miles. With the endpoints geocoded and the Atack lines,
`scripts/rail_dates/match_segments.py` dates the towns on each segment.

## What a task is
One record page (`scripts/rail_dates/build_tasks.py segments`), cut into column pieces readable at the model's image
size (staged on Hugging Face `rail_sources/rail_segment/<page>/`). Claimed and read like `rail_town`
(work/types/rail_town.md, "How it is read").

## Rules (`scripts/rail_dates/rail_tasks.py`, SEGMENT_RULES)
Every segment on the page, one row each: `image`, `state` (the heading it is under; the last one seen if the page
starts mid-state), `company`, `from`, `to`, `miles` (number or null), `date` (as printed, "" if the row has none: the
record's year is used), `event` (as printed or ""). Pieces overlap: a row seen twice is written once. Leave out
totals and projected or graded-only lines. A page with no rows: `"rows": []`, `"none_found": true`.

## Output (`out/rail.json`)
```
{"rows": [{"image": 2, "state": "Iowa", "company": "Burlington, Cedar Rapids & Northern", "from": "Iowa Falls",
  "to": "Estherville", "miles": 112.0, "date": "", "event": ""}], "none_found": false, "notes": null}
```
`finish` adds `record_year`, `page_key` and each row's source.
