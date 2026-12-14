# Task type `bluebook_routes` (v2): the routes on 5-8 pages of a 1910s road guide

**Why.** The project builds a year-by-year road network, 1900-1925, to measure each newspaper town's market access.
The Automobile Blue Books (and Goodrich Route Books) print every motor route with its total miles, a road-surface
summary and running miles town by town. One task is one shard of one volume: 5-8 **core** pages plus up to 3
**extra** pages for finishing the last route. Background: `notes/bluebook_focus_plan.md`.

**Images come from archive.org (or the Hugging Face copy), never from the Library of Congress.** So the feeder
(`scripts/markets/feeder.py`, `claim_fallback`) hands these tasks to the reader lanes whenever no market_local issue
can be prepared: no market_local work, LoC failing (`scripts/loc_rate.py` `loc_down`), or nothing ready for 5 minutes.
You do not need to claim them yourself when you run `scripts/lanes.py`.

## How a lane reads one (automatic)
1. The feeder claims it (`queue.py claim --type bluebook_routes`) and prepares it: `scripts/maps/bluebook_tasks.py`
   `prepare` downloads each page and cuts it into a top and a bottom half. Pages come from the Hugging Face copy
   when the task's `hf_dir` names one (`maps/bluebook/pages/<archive_id>/n<leaf>.jpg`, staged from the archive.org
   PDF by `scripts/maps/bluebook_stage_hf.py`), else from archive.org
   (`https://archive.org/download/<id>/page/n<leaf>_w1600.jpg`, one request a second per machine).
2. The single-shot reader (`scripts/markets/single_reader.py`, model `pages_model` in `scripts/reader_settings.json`,
   now Sonnet, medium) gets the rules (`bluebook_tasks.RULES`), the page list and every image in ONE message and
   replies with the JSON object below. The reply is validated; a failing reply is sent back once with the problems.
3. `feeder.py finish` checks `out/routes.json` again and submits it with the next `done-many`; `queue.py done`
   refuses a result that fails `bluebook_tasks.validate`.

## By hand (a volunteer's own agent)
1. `python3 scripts/queue.py calibrate --who "<who>" --type bluebook_routes`. Read the 2 gold tasks it lists as real
   tasks into `<results>/<task_id>/routes.json`. Then run `python3 scripts/queue.py calibrate-score --who "<who>"
   --type bluebook_routes --results <results>`. You must pass before claiming. Lanes calibrate themselves:
   `single_reader.py calibrate`.
2. `python3 scripts/queue.py claim --who "<who>" --type bluebook_routes`, then read the task's `params_file`.
3. `python3 scripts/maps/bluebook_tasks.py prompt <params_file>` prints the rules and the page list. Fetch the pages
   with the `prepare` function, or open the `image_url` of each leaf in `leaves` + `extra_leaves`. Read every page.
4. Write `<folder>/routes.json` (format below).
   - Check it: `python3 scripts/maps/bluebook_tasks.py validate <params_file> <folder>/..`. The command expects the
     folder that contains `out/`; with a flat folder, give the folder itself as `OUT_DIR`.
   - Then run `python3 scripts/queue.py done --who "<who>" --id <task id> --results <folder> --items <places>
     --tokens <n>`.

## Output: `routes.json`
```
{"routes": [{"route": "971", "origin": "Des Moines, Ia.", "destination": "Mason City, Ia.", "total_mi": 128.5,
             "reverse_route": "930", "surface": "Good dirt road all the way, kept in shape by dragging.",
             "complete": true,
             "places": [{"name": "Des Moines", "mi": 0.0, "page": 1}, {"name": "Ankeny", "mi": 10.7, "page": 1}]}],
 "none_found": false, "notes": null}
```

Route fields:
- `route`: the route number as printed. A lettered note route is "973a".
- `origin`, `destination`: as in the header.
- `total_mi`: the header total.
- `reverse_route`: from "Reverse Route, No. 930".
- `surface`: the road paragraph under the header, verbatim.
- `complete`: true if the destination's entry is on the pages given.

Each entry in `places` is a populated place in the running directions, in order. It takes the following fields:
- `mi`: running miles from the route's origin (the left "total" column).
- `page`: the task page number, 1.. in the order listed.
- Optional `note`:
  - `"rebuilt"`: the total column was cut off in the binding and rebuilt from the intermediate column.
  - `"reset"`: the directions restart at 0.0 after "follow Route N to X". Add the miles to X, and keep the printed
    figure in `printed_mi`.

The feeder adds `leaf` and `printed_page` to each place, and the volume's `year`, `volume`, `region`, `archive_id`
and `leaves` to the file.

## Rules
- Only routes whose **header** is on a core page; follow a route that runs on into the extra pages to its end.
- Ignore text before the first header of page 1 (the previous task has it).
- Skip pages with no routes (maps, advertisements, city plans).
- **Places inside the text count.** Take every place named in an entry with its own figure, not only the bold
  marginal entries: "Thru Highland Mills 12.2", "through Skokan (15.4 m)", "passing Cannon (on right—39.4 m)". Its mi
  is the figure printed with the name, not the line's left-column total ("Cross RR 19.1. Pass W. Lebanon P. O. (on
  left—21.7.)" gives 21.7).
  - The 1901–1911 books put most places in long paragraphs between a few marginal entries. Read every paragraph.
    (Held-out test: Sonnet found 66% of the places on 1908–1910 pages without this rule, 96.5% with it;
    `notes/bluebook_accuracy.md`.)
  - A place named with no figure of its own (a ferry landing, "through Canaan and Canaan Center") has mi null.
- A route printed as "general directions and approximate distance only", with no mileage columns, is still a route.
- Leave out:
  - forks, corners, bridges, railroad crossings, streets, hotels and stores;
  - names printed as a station or siding ("Bryson Sta.", "ROBLA STATION", "McCONNELL Station on right"), unless the
    same name is also a place of the route;
  - places off the road given with a distance ("left leads to Ft. Apache one mile", "Pass Letts 1 mile to right").
- A place passed "over to the right" with no distance is kept.
- A place named twice in one route is listed once, at the entry where the road reaches it.
- A lettered note route that starts at a mileage point of another route ("Note (a) Route 632—Mileage 48.8 to
  Flagstaff"):
  - its first place is the start point as printed, at 0.0, with `"note": "start point"`;
  - later figures are rebased (printed minus 48.8), with `printed_mi` and `"note": "rebased"`.
- A figure that is clearly a misprint (it would make the running miles decrease): mi null, `printed_mi` as printed,
  `"note": "misprint"`.
- Record numbers as printed. Never correct or infer.
- No route header on any core page: `routes []`, `"none_found": true`.

## Checks (`bluebook_tasks.validate`; done centrally too)
- Running miles never decrease (a place with a note is exempt), and the first place is the origin at 0.0.
- A complete route ends at its printed total (±0.15 mi), unless the last place carries a note.
- No route appears twice. Pages are within the task.
- Every 10th task is read twice (`_R`) for agreement rates.
- Centrally, each route's total is also checked against its reverse route, and towns are matched to GNIS
  (`scripts/maps/10_bluebook_edges.py`).

## Calibration set
`work/gold/bluebook_routes/` holds two shards of the 1917 vol. 5 Des Moines section, from the hand-checked pilot
(`work/maps/bluebook/bb1917v5_desmoines_leaf1032-1046.json`; 24/24 hand checks). They cover 9 routes and 93 places.
Scorer: `bluebook_tasks.py score`.
- Routes are keyed by number and occurrence.
- Same-name places are matched by the closest miles.
- Miles are scored only where the gold has a figure; `mi_alt` lists other figures printed with the same name.

The gold was re-checked by Opus against the images on 2026-12-14. It has no transcription errors. Its one extra
reading is Letts, which is off the road and correctly left out. Its one null figure (Liberty Center) used to count as a
mileage miss. Sonnet's 98.9% on miles was that artifact: with the current scorer it is 100%.

Held-out test (`notes/bluebook_accuracy.md`, `data/maps/bluebook_eval/`, model-adjudicated, not human-checked): 16
shards from 1908–1923 and Goodrich. Sonnet single-shot under the v1 rules:

| Measure | Result |
|---|---|
| routes found | 97/98 |
| totals right | 77/77 |
| place recall | 93.9% |
| place precision | 98.2% |
| miles | 99.8% |

- 1911–1923 and Goodrich: recall 99.3%.
- 1908–1910: recall 66%. These are held on the queue until these rules are live.
- This calibration set has no early-format page.

Pass thresholds:

| Measure | Threshold |
|---|---|
| routes found | ≥ 95% |
| totals right | ≥ 95% |
| place recall | ≥ 85% |
| place precision | ≥ 85% |
| miles within 0.15 of the matched places | ≥ 90% |
| replies | all valid |

Sonnet single-shot (medium) on the gold shards, 2026-12-14, before the reset rule was added:

| Measure | Result |
|---|---|
| routes found | 9/9 |
| totals right | 9/9 |
| place recall | 97.8% |
| place precision | 97.8% |
| miles | 91% |

All 8 mileage misses were routes that restart at 0.0 after "follow Route 973 to …". The reset rule now covers them.
Cost: about 100k tokens, or $0.24, a task.

## Model and effort
Single-shot Sonnet (medium) through the lanes. By hand: any Claude model at default effort after calibration.
Codex single-shot lanes take it too once their --who (model and setting) passes the calibration: the feeder runs it
with the lane's own reader (`single_reader.py calibrate --engine codex`) before the first claim, and `queue.py`
lets a calibrated non-Claude --who claim it (`CALIBRATED_TYPES`). Codex agent lanes are never handed one.
