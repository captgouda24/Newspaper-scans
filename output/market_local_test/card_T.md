# Local market prices from pre-located regions (test card)

OCR text has flagged a few regions of this issue that may hold market reports. **Look only at those regions**: do not fetch page overviews or tiles.

1. For each region in the regions file, fetch a zoom:
   `cd /home/user/newspaper-scans && python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> <params> $W/pages`
   If a report runs past the region's edge (cut off at the top or bottom, or continuing in the next column), fetch one more zoom to cover the rest. Zoom further on any unclear figure.
2. Decide what each region holds, then follow `card_local.md` (same folder) for what counts as local, what is distant, the transcription rules and the output format. Most flagged regions are not market reports (retail ads, articles): just skip those.
3. Write the issue's JSON exactly as in card_local.md. Set `pages_checked` to the page_seq values you looked at.
