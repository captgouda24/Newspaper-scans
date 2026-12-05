# Task type `sanborn_sheets` (DRAFT, held; do not open until the owner has checked the Avoca pilot)

One task = one Sanborn town-edition from the Library of Congress (LoC) online collection, or, for editions over 12 sheets, a block of about 10 sheets of one edition.
The default scope is the business-district sheets only (`params.scope = "bd"`). `scope = "all"` does every sheet.

You will read map labels yourself, as the vision model in this session. Python and OpenCV trace the building outlines, so you never trace or give outline coordinates.
Do not change the prompt, the schema or the scripts. Everyone's output must be comparable.

## Task parameters (from `queue.py claim`)
```json
{"item_id": "sanborn02572_005", "town": "Avoca", "county": "Pottawattamie", "state": "Iowa", "date": "1909-06",
 "n_sheets": 3, "iiif_sheet1": "service:gmd:gmd415m:g4154m:g4154am:g025721909:02572_1909-0001",
 "scope": "bd", "sheets": [] }
```
`sheets` is empty for `scope = "bd"`: you choose the sheets in step 2. For a block task, it lists the sheet numbers.

## Setup (once per session)
```bash
pip install -q opencv-python-headless shapely pandas pillow
python3 scripts/sanborn/00_fetch_sheet.py <iiif_sheet1> 1 /tmp/sb/test.jpg --pct 5   # must print width height
```
Use python, as these scripts do. loc.gov's front end blocks curl's default user agent.
Keep images in a scratch folder. Never commit them.

## Steps
Let `W=/tmp/sb/<item_id>`, `R=<results folder from claim>`.

1. **Sheet 1 (title page, key, index).** Fetch it at 25% (`--pct 25`), then zoom (`13_zoom.py`, full-resolution region) on the KEY box and the title cartouche. Write `R/sheet_meta.json` with these fields:
   - `item_id`, `town`, `state`, `date_on_title`
   - `population_on_title`
   - `n_sheets_on_title`
   - `key_colours`: the colour-to-material list exactly as printed, e.g. `{"yellow":"frame","red":"brick","blue":"stone","gray":"iron","brown":"adobe","green":"specials"}`. It varies by edition.
   - `street_numbers_note`: e.g. "Alternate street nos are actual, consecutive arbitrary"
   - `paste_in_corrections`: yes/no/unsure. Look for pasted slips (paper of a different tone, cut edges, later dates in the margin, "corrected to" notes).
   - `bd_sheets`: the sheets that hold the business district, from the key map. Pink/brick blocks on the main street, with sheet numbers drawn on the key map. Usually 1–2 sheets in towns under ~10 sheets.
   - `notes`
2. **Choose sheets.** `scope="bd"` means the `bd_sheets` from step 1; a block task means `params.sheets`.
3. **For each sheet `s`:**
   1. Fetch the full sheet:
      ```bash
      python3 scripts/sanborn/00_fetch_sheet.py <iiif_sheet1> s $W/s{s}.jpg
      ```
      (about 6450×7650 px, roughly 3–8 MB)
   2. **Scale.** Find the "Scale of Feet" bar on a 10% preview. Then run:
      ```bash
      python3 scripts/sanborn/11_scalebar.py $W/s{s}.jpg x0 y0 x1 y1
      ```
      `px_per_ft` = median small segment ÷ 10 (the 10-ft subdivisions). Cross-check it with the large segments (50 ft).
      If there is no bar on the sheet, use the bar from another sheet of the same edition, and say so in the notes.
      The Avoca pilot measured 5.82 px/ft.
   3. **Footprints:**
      ```bash
      python3 scripts/sanborn/10_segment.py $W/s{s}.jpg <px_per_ft> $W/seg{s}
      ```
      Then `python3 scripts/sanborn/12_tiles.py $W/seg{s}`.
      Use the default settings: `--absorb_gray 1`, `--min_sqft 12`.
   4. **Read every tile** in `$W/seg{s}/tiles/` with the READING PROMPT below. Append the rows to `R/readings_s{s}.csv`.
      Zoom on the original image with `13_zoom.py` (3×) whenever a label is small, crossed by lines, or uncertain. In the pilot, 2 of 9 zoomed labels changed and 4 were unreadable at tile scale.
   5. List the street numbers printed along every street frontage of the sheet, one per line, in `R/frontage_s{s}.txt`.
   6. **Validate:**
      ```bash
      python3 scripts/sanborn/21_validate.py $W/seg{s}/footprints.json R/readings_s{s}.csv R/frontage_s{s}.txt
      ```
      - Fix every FAIL.
      - For each WARN, either fix it or explain it in `notes`.
   7. **Spot re-read.** Pick 5 random rows with a use label. Re-read each at 3× zoom and append to `R/reread_s{s}.csv`: `fid, field, first_value, reread_value`.
   8. Copy `$W/seg{s}/footprints.json` to `R/footprints_s{s}.json` (small text).
4. **Finish.** Run `queue.py done` with `--items <number of rows written>`. Put in `--notes`: any sheet you could not finish, pasted-over areas, legend oddities, and a scale taken from another sheet.

## READING PROMPT (follow verbatim for each tile)
> This tile is part of Sanborn sheet {s} of {town}, {state}, {date}. Coloured outlines with red numbers are machine-traced building footprints. Use the edition's key from sheet_meta.json.
> For EVERY red number on this tile, write one CSV row with these columns:
> `edition,sheet,fid,block,use_raw,stories,address,material_read,units,merge_into,notes`
> - `use_raw`: the use label exactly as printed, abbreviations kept ("Gro.", "D.G.", "Hdw.", "B.&S.", "Garage", "Auto Ho.", "Filling Sta.", "Dwg" or "D" for dwelling, "S" for store). Join several labels with "; ". Mark upper-floor uses with "2nd" (e.g. "Hall 2nd") and basement uses with "B." as printed. Leave it empty if nothing is printed. Copy the capacity notes on garages ("capy 25 cars") into `notes`.
> - `stories`: the number printed in the building's corner (1, 1½ → 1.5, 2, ...). A dwelling with no number is 1. Leave it empty only if `units=0`.
> - `address`: the street number(s) printed on the frontage in front of the building ("113-114", "135 1/2", "A"). Leave it empty for back buildings.
> - `material_read`: the material from the fill colour and the key: brick | frame | stone | iron | adobe | fireproof | concrete | green (special). Add qualifiers as printed: "frame (iron clad)", "brick (tile)", "brick 1st (iron clad 2nd)".
> - `units`: the number of separate ground-floor premises inside this footprint (party walls or separate labels). Use 0 if the footprint is NOT a building: cistern, wall, stair, text, an outline across the street that belongs to another tile, and so on.
> - `merge_into`: the fid of the main footprint when this one is a fragment of the same building (stable cut by its X, label strokes, a rear part with no wall between). Otherwise leave it empty.
> - `notes`: anything that changes interpretation, e.g. "X = stable", "to be removed", "pasted correction", "label partly illegible", "front 2 st / rear 1 st".
> Do NOT give coordinates or describe outlines. If a building on the tile has no red number (the tracer missed it), add a row with `fid` = "miss-<n>", your best `use_raw`/`stories`/`material_read`/`address`, and `notes` = "missed by tracer near <nearest fid>".
> If the same fid appears on two overlapping tiles, write it once.

## Output schema (all small text)
| file | content |
|---|---|
| `sheet_meta.json` | see step 1 |
| `readings_s{s}.csv` | the columns above, one row per footprint id |
| `footprints_s{s}.json` | written by `10_segment.py`: fid, material (colour class), area_sqft, bbox, polygon (sheet pixels), px_per_ft |
| `frontage_s{s}.txt` | street numbers printed on the frontages |
| `reread_s{s}.csv` | the 5-row spot re-read |

Central scripts, not the task, then build the analysis tables:
- `buildings`: edition, sheet, building_id, polygon, footprint and floor area, material, stories, use code, address
- links across editions
- town-edition summaries

See `scripts/sanborn/20_build_tables.py` and `notes/sanborn_plan.md`.

## Effort
The Avoca pilot business-district crop held about 60 footprints per edition.

| Unit | Images | New context |
|---|---|---|
| Business-district sheet | about 4 tiles + 3–6 zooms | about 20k tokens |
| Full sheet | 6–9 tiles | about 35–45k tokens |

Stop and release the task if you cannot finish a sheet.
