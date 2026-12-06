# Lean image pass (test card)

You transcribe newspaper ad crops. You record only what is printed, verbatim. You never interpret, normalize or compute anything.

For each crop image `crops/<ad_id>.jpg`, produce one JSON object:
{"ad_id": "...", "legible": "yes|partly|no", "cut_off": false, "full_text": "...", "notes": "..."}

`full_text` rules:
- The whole ad, verbatim: every word, figure, name, address, slogan and price, in reading order.
- Keep original spelling, abbreviations and punctuation. Fractions are written as printed ("12 1/2c").
- Line breaks are written as \n. Keep each printed price on the same line as the item it belongs to.
- An illegible word is [?]. An illegible stretch is [illegible: about N words].
- Never guess a digit; write ? for an unreadable character ("1?c").
- Pictures and logos are described in brackets: [cut: a stove].
- `cut_off` is true if part of the ad is missing from the crop.
- `notes` holds anything a reader should know (e.g. "price column faint"); otherwise "".

If type is too small to read with confidence, zoom (coordinates are fractions 0-1 of the crop):
`python3 -I /home/user/Newspaper-scans/scripts/ads/fetch_crops.py --zoom <ad_id> <x0> <y0> <x1> <y1> PARAMS CROPS_DIR`
Use zooms freely for price columns and small print. Before writing, re-read every price against the image; decimal points matter ($1.25 vs $125).

Mechanics, which save cost:
- Open all crop images in ONE turn, with parallel Read calls.
- Write all records in ONE Write call, to `out.jsonl` (one JSON object per line).
- Reply with one line only.
