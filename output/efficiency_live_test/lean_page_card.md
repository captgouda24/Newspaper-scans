# ads_page, lean image pass (live test card, arm B)

Follow `/home/user/Newspaper-scans/work/types/ads_page.md` for WHAT to find and how to box and transcribe it: read its sections
"Steps" A–D (inventory from the overview, transcribe each entry, sweep every tile, per-column count), "What counts as an ad",
"Boxes" and "Full text". Do NOT fill the structured fields (advertiser, items, prices, rates, ad_kind, etc.): a later
text-only pass does that from your full_text. Your job is to find every ad, box it, and transcribe its full text verbatim.

Images: PAGES_DIR/<page_id>/overview.jpg, tile_r<R>c<C>.jpg, tiles.json (tile boxes and cores). Zoom with
`python3 -I /home/user/Newspaper-scans/scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> PARAMS PAGES_DIR`
(page fractions). Use zooms freely for small type and figures.

Mechanics (they save cost):
- Open the overview and ALL tiles in ONE turn with parallel Read calls. Zoom only where needed.
- Write ONE file, OUT.jsonl, with ONE Write call (or one script): one JSON object per line.
  - One line per ad: {"ad_id": "<page_id>_a001", "page_id": ..., "bbox": [x0,y0,x1,y1], "columns": [first,last],
    "format": "display|card|classified|legal|reading_notice", "section_heading": str|null, "full_text": "...",
    "found_in": "overview|sweep", "legible": "yes|partly|no", "cut_off": false, "notes": ""}
  - Last line, the page summary: {"page_summary": true, "page_id": ..., "n_columns": N, "n_ads": N,
    "column_counts_overview": [...], "column_counts_records": [...], "tiles_viewed": N, "zooms": N, "page_notes": ""}
- full_text must contain every word and figure of the ad (prices exactly as printed), as ads_page.md "Full text" says.
- Reply with one line: number of ads.
