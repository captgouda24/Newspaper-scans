# Pinned prompt: coding newspaper freight-rate statements (version 1, 2026-12-05)

Input: rows of `data/freight/news/rate_statements.csv.gz` (or a shard of it listed in `work/freight_news_shards.csv`). Each row has the paper, date, the regex-extracted number and unit, and ~240 characters of context; the full window is in `data/freight/news/snippets_<year>.csv.gz` (join on `article_id`). Read the full window, not just the context.

For each row, write one line to `data/freight/news/coded_<shard_id>.csv` with these fields:

| field | values |
|---|---|
| article_id, value_raw | copied from the input |
| is_rail_rate | 1 if the number is a railroad freight rate (or a change in one) for a named commodity or class; 0 otherwise (customs duty, ocean or lake freight, express, price of goods, passenger fare, wage, OCR junk) |
| kind | level (a rate in force) / change (old→new, or an increase or cut amount) / proposed (asked, filed, suspended, under hearing) / comparison (rate cited to compare places) / ordered (commission or court order) |
| origin, destination | place names as printed, corrected for obvious OCR (e.g. "Bowbells"); "here" → the paper's town; blank if not stated |
| commodity | as printed (wheat, corn, grain, hay, cotton, cattle, hogs, flour, coal, lumber, fertilizer, "first class", ...) |
| cl_lcl | CL / LCL / blank |
| rate | numeric value in the stated unit after OCR correction (e.g. "55 cents" that must be 5½ → 5.5, with note) |
| rate_old, rate_new | for changes, if both given |
| change_amount, change_pct | if given |
| unit | cents_per_100lb / cents_per_bu / cents_per_bbl / dollars_per_ton / dollars_per_car / dollars_per_head / dollars_per_bale / percent |
| carrier | railroad(s) named |
| effective_date | YYYY-MM-DD if stated |
| applies_to_town | 1 if origin or destination is the paper's town or within its county; else 0 |
| confidence | high / medium / low |
| note | OCR corrections, ambiguities |

Rules: never guess a digit; if a number is ambiguous, give your best reading and confidence=low. One row per distinct rate (a sentence with old and new rate is one row, kind=change). If the window holds several distinct rates, add rows with the same article_id and a suffix -2, -3 in a `sub` column.

After coding: commit and push `coded_<shard_id>.csv`, add a MANIFEST line, set the shard to done in `work/freight_news_shards.csv`.
