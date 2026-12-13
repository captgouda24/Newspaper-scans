# Task type `rail_town`: when the railroad reached one town

Version: v1 (2026-12-13). Output schema `rail_town/v1`. Don't edit this file in a collaborator session: everyone's
output must be comparable. Design and pilot: `notes/rail_dates.md`.

## Why this matters
The railroad study compares each town's prices before and after its first railroad. The dates the project had are
Atack GIS map brackets, 4-8 years wide in the 1870s-80s and wrong by a year or more for about a third of towns.
Poor's Manual of the Railroads prints each company's opening dates segment by segment, usually to the day, and the
Railroad Gazette prints every year's new track. One task dates one town.

## What a task is
One of the 679 towns with a rail-window issue in the market_local queue (`data/rail_dates/window_towns.csv`; the 221
towns with issues on both sides of the bracket first). `scripts/rail_dates/build_tasks.py` searched the Internet
Archive OCR of Poor's Manual (26 editions 1869-1903, Poor's 1860 History) and of the Railroad Gazette's
December-February issues for the town's name near an opening verb and a year, and cropped up to 8 paragraphs (public
domain; staged on Hugging Face `captgouda24/newspaper-ads-data`, `rail_sources/rail_town/<town_key>/`). The task's
params list each crop with its source, page leaf and OCR text.

## How it is read
Nobody runs these by hand: `scripts/markets/feeder.py` claims a few at a time ahead of its market_local issues
(Claude readers only) and hands them to the next free lane; `scripts/markets/single_reader.py` reads one with ONE
model call, every crop in one message. An agent lane gets the same rules with the image paths and writes
`<workdir>/out/rail.json`. `feeder.py finish` checks it (`scripts/rail_dates/rail_tasks.py validate`) and submits it.

## Rules (the reader's prompt: `scripts/rail_dates/rail_tasks.py`, TOWN_RULES)
List every statement in the crops that a railroad, or a segment of one, was opened, completed, built, extended, or
had its track laid to, from or through this town (this town in this state). One row per road and event:
`image`, `road` (as printed), `from`, `to` (segment termini as printed), `town_named` (true if the town's own name is
in the statement), `reaches_town` (true only if the date is when the line reached this town; false when it dates
another section, e.g. "Line of Road: Fremont to Valentine ... road opened in Aug., 1871" is the first section, not
Valentine; matching uses only true rows), `event` (opened / completed / track laid / built / extended), `date` (as precise as printed:
YYYY-MM-DD, YYYY-MM, YYYY; a range A/B; a fiscal year as its span), `quote` (the exact words, at most 40).
Leave out projected, surveyed or graded-only lines, charters and leases, street railways, officers' addresses. No
crop dates the town: `"rows": []`, `"none_found": true`. Never a date from memory or from the edition's year.

## Output (`out/rail.json`)
```
{"rows": [{"image": 4, "road": "Toledo and North-Western Railway", "from": "Toledo", "to": "Tama", "town_named": true,
  "reaches_town": true, "event": "opened", "date": "1872-01-01", "quote": "Opened January 1, 1872"}], "none_found": false, "notes": null}
```
`finish` adds to each row its source (`edition`, `ia_identifier`, `page_leaf`, `page_url`) and `quote_ocr` (share of
the quote's words in the crop's OCR: a check against invented quotes; the OCR is noisy, so it is recorded, not
enforced), and the task's `town_key`, `gnis_id`, `schema`.

## Checks (`rail_tasks.validate`)
Rows a list; `none_found` true exactly when there are no rows; `image` a crop number; `event` one of the five;
`date` parses (years 1825-1925, months 1-12, days 1-31, a range in order); `road` and `quote` present, quote at most
60 words. An invalid reply is sent back once with the problems; still invalid, the task is released for another
reader.

## After the queue
`scripts/rail_dates/match_segments.py` combines these rows with the `rail_segment` rows: town date = the earliest
opened/completed date over its roads (`data/rail_dates/town_rail_dates.csv`).
