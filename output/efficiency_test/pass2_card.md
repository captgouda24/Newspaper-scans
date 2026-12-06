# Text-only extraction pass (test card)

Input: `INPUT.jsonl` has one ad per line, with the verbatim `full_text` of a newspaper ad (transcribed from the image by an earlier pass). You do not see images; do not try to open any.

For each ad, produce one record in the `ads_transcribe/v2` schema. Follow the sections "Transcription rules" and "Output schema" of `/home/user/Newspaper-scans/work/types/ads_transcribe.md` exactly, applying them to `full_text`.
- Fill `lccn`, `pub_date` and `page_seq` from PARAMS (match on ad_id). Copy `legible` and `cut_off` from the input.
- Every price you record must appear in `full_text`. If the text has `?` or [?] in a price, follow the rules for illegible prices.
- Item `legible` is "yes" unless the item's text contains ? or [?], in which case it is "partly".
- `transcriber`: {"who": "efficiency test pass 2", "model_note": "", "zoom_used": false}.

Mechanics, which save cost:
- Write all records in ONE Write call, to `out.jsonl` (one JSON object per line).
- Reply with one line only.
