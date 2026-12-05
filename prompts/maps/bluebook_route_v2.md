# Shard prompt: Automobile Blue Book route extraction (v2)

Changes from v1 (2026-12-05, after the first subagent shards): page-boundary continuations, variants/notes,
mileage resets, and railroad stations. Everything else is unchanged.

Pinned model: run with the model the shard manifest names (pilot: claude-opus-5-5 in Claude Code).
Do not change this prompt within a shard series; bump to v2 and record it in work/map_shards.csv instead.

## Input
- Page images of the route section: `https://archive.org/download/<ia_id>/page/n<leaf>_w1300.jpg`,
  leaf = printed page + offset (offset is recorded in the shard row).
- Optional: the volume's `_djvu.txt` OCR (column order is scrambled; use only to double-check spellings).

## Task
For every route whose header ("Route NNN—A to B—XX.X m.") appears on the given pages, read the page
images and write one JSON object per route following `prompts/maps/bluebook_route_v1.schema.json`:
1. `header`: route number, origin, destination, total miles as printed, "Reverse Route" number.
2. `surface_text`: the summary paragraph verbatim (e.g. "Macadam and concrete roads all the way").
3. `surface_segments`: if the summary gives mileages per surface ("First 4.4 miles macadam; then 10.6
   miles gravel..."), convert to cumulative intervals [from_mi, to_mi, surface_verbatim]. Otherwise one
   segment covering the whole route with the route-level text.
4. `places`: every populated place named along the route, in order, with its cumulative mileage:
   - bold step entries ("3.2 2.7 Steelton, ...") -> `kind: "step"`
   - places passed in the instruction text ("Thru Highspire 6.4") -> `kind: "thru"`
   - places reached only by following another route (e.g. "follow Route 495 balance of the way") ->
     set `via_other_route: true` on the destination.
   Do NOT include non-places (forks, 4-corners, toll gates, streets, bridges, RR crossings).
   Copy names as printed (keep "E. Berlin", "York Spring"); add `state` only if printed.
5. Do not infer anything not printed. If a number is illegible, set it to null and add a `note`.

## Additional rules (v2)
6. **Continuations.** If the first page starts in the middle of a route (no header on this page), add a route
   object with `"continuation": true`, the route number from the running page header, `origin`/`destination`
   null, and the places on these pages with their printed cumulative mileage. Do the same at the end: if the
   last route continues past the last page, record what is there and set `checks.last_equals_total` false.
7. **Notes / variants.** "Note (a) Route NNN—X to Y" alternates are separate route objects with
   `"variant": "a"` and their own mileage starting at 0.0.
8. **Mileage resets.** If the book says to follow another route to place P and "reset odometer", give
   `cum_mi` measured from the route origin (printed + offset) and keep the printed figure in `printed_mi`.
9. **Stations.** Omit railroad stations ("X Sta.") unless the name is also a town on the route.
10. **Misprints.** Record numbers as printed; if one breaks the increasing order, keep it and add a `note`.

## Checks to run before saving (record results in `checks`)
- cumulative mileage strictly increasing;
- last place's mileage equals header total;
- surface segments tile [0, total] (allow 0.2 mi slack).
