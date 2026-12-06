# market_tables pilot, 2026-12-06

Two issues done outside the queue by one Claude session (Opus), following `work/types/market_tables.md` v1:

| Task | Paper | Pages | Reports | Quotations | Validator |
|---|---|---:|---:|---:|---|
| MT_sn84026822_18700203e1 | Delaware Tribune, 1870-02-03 (weekly) | 4 | 5 (all p3 col 4: Wilmington markets, financial quotations, curb-stone/meat market, Philadelphia, Baltimore) | 95 | 0 errors |
| MT_sn85042354_19100401e1 | Evening Journal, Wilmington, 1910-04-01 (daily) | 16 | 3 (p2 stock table, p2 grain futures line cut off at foot, p12 coal prices) | 49 | 0 errors |

About 10 minutes wall time for both, no subagents (the pilot session had none).

Found and fixed:
- **Fetcher bug (also affected ads_page):** image numbers can skip inside an issue (here 0549-0550), so computing page k as page 1 + k-1 gave wrong or missing pages. `fetch_page_tiles.py` now reads every page's image from loc.gov's per-page file list, and never guesses an address. Task 2 was refetched with the correct images before transcription.
- Instruction gaps, now ruled in `market_tables.md`: price-free commentary (page note, not a report), news items listing current prices (retail_prices report), mixed tables (`also_types`), securities per 100 of par (`money_unit: other` + note), local enlarging of zooms when native resolution isn't enough, `--zoom` instead of `--only` for single reports, "$28 50" prices (validator now accepts them).

Spot checks for the owner (compare with the page images):
- 1870: Gold "121¼" -> 121.25 (fraction blurred, marked partly); Philadelphia red wheat "$1.24@1.25"; new yellow corn "87@91½c"; curb-stone butter "55c."; flour "6.50@6.75" per bbl; smoked pork shoulders "13@ 12½c" (printed high to low).
- 1910: Reading "168¾"; U. S. Steel common "82⅞"; Union Pacific "185⅝"; corn Dec. "62" (partly legible); pea coal "$4.50" a ton of 2000 lb.
