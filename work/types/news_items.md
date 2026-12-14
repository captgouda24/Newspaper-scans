# Task type `news_items` (v1): dateline news items of one Grain Dealers' Journal page

One task is **one page** (one archive.org leaf) of the *Grain Dealers' Journal* (Chicago, semi-monthly, 1898-1922).
Its state news columns print short items under datelines such as "Ames, Ia.—J. Smith has bought the elevator of ...".
Each item is a grain-buyer entry or exit event: an elevator built or building, bought, sold, leased, burned, closed,
a farmers' company organised. The task's params name the states to transcribe (`states`, now Iowa, Kansas and
Nebraska); items of other states on the page are skipped. Background: `notes/table_queue.md`.

## Steps
1. `python3 scripts/queue.py claim --who "<who>" --type news_items` (or `--batch 5`); read the task's `params_file`.
2. `python3 scripts/stat_tables/fetch_page.py --params <params_file> --out <workdir> --strips 4` (or `--vertical
   --strips 3` for the three-column pages). Read the image; the OCR (`ocr_url`) only helps to find the items.
   The queue's Grain Dealers' Journal leaves are the hOCR page numbers, one more than archive.org's: the page the
   task counted is almost always leaf n-1 (`--leaf <leaf - 1>`): check that it has items of the task's states.
3. If the page holds no dateline news (ads, market letters, articles), write `page.json` with `"is_news_page": false`
   and `close_reason` `not_a_news_page` (or `image_unreadable`, `duplicate`). A news page with no item of the task's
   states: `is_news_page` true and an `items.csv` with only the header.
4. One row per dateline item of the task's states, in printed order:
   - `town`, `state`: the dateline as printed ("Ames", "IA"; two-letter codes).
   - `firms`: the firm and person names in the item, `;`-separated, as printed.
   - `events`: `;`-separated, from: built, building, bought, sold, leased, burned, closed, opened, coop_organized,
     capacity_change, remodeled, other. An item can carry several ("J. Smith has sold his elevator to the Farmers'
     Co." = sold; bought). "bot" = bought, "eltr" = elevator.
   - `capacity_bu`: the elevator capacity if printed (whole bushels, no commas: "25,000 bus." -> 25000), else empty.
   - `snippet`: the item's text as printed (the whole item, up to about 400 characters).
   - `flags`: `illegible` or `uncertain` where a word cannot be read with confidence (write `?` for it).
5. Check: `python3 scripts/stat_tables/validate.py <folder> --params <params_file>`, then
   `python3 scripts/queue.py done --who "<who>" --id <task id> --results <folder> --items <rows> --tokens <n>`.
   `done` refuses results that need fixing.

## Output
`page.json`: `{"task_id", "leaf_read", "is_news_page", "close_reason", "issue_date", "notes"}`, with `leaf_read` the
archive.org leaf you read (the task's leaf, or a neighbour if the numbers are off by one) and `issue_date` as printed
in the running head.

`items.csv` (UTF-8, header exactly):
```
task_id,item,state,town,firms,events,capacity_bu,snippet,flags,note
NI_grain-feed-journals_1903-01-10_10_1_n0012,1,IA,Ames,J. Smith;Ames Grain Co.,bought,25000,"Ames, Ia.—J. Smith has bought ...",,
```

## Rules
Don't change this file, the validator or the params. Transcribe what is printed; never infer a town, a state or an
event that the item does not state. Use no paid APIs.
