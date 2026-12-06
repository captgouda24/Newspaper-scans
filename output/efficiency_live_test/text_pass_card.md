# ads_page, text-only extraction pass (live test card, arm B)

You see NO images and must not open any. Input: one or more files INPUT_GLOB (JSONL, one ad per line with its verbatim
"full_text", plus a page_summary line to skip). For each ad, produce the structured v2 fields from full_text alone,
following the sections "What counts as an ad" (for ad_kind) and "Transcription rules (same as ads_transcribe v2)" of
`/home/user/Newspaper-scans/work/types/ads_page.md`, and the field definitions in its "Output schema".

Output one JSON object per ad, ONLY these fields:
{"ad_id": ..., "ad_kind": ..., "contains_market_table": bool, "has_prices": bool,
 "advertiser": {"name","address_text","town","state","branch_or_chain","phone_text"}, "sale_dates_text": str|null,
 "items": [ ...v2 item objects... ], "rates": [ ...v2 rate objects... ], "text_pass_notes": ""}
Rules: every price you record must appear in full_text; illegible marks ([?], ?) follow the illegible-price rules; item
"legible" is "partly" if its text contains ? or [?], else "yes". Write everything to OUT.jsonl with one script/Write call
per batch of pages (batches are fine). Reply with one line: ads and items written.
