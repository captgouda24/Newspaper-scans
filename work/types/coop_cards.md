# Task type `coop_cards` (v1): 12 farmers' co-operative record cards (NARA T947)

**Why.** The project's event study needs the date a farmers' co-operative elevator (or store) entered each town and
the date it closed. NARA microfilm publication T947, *Records of Farmers' Marketing and Purchasing Cooperatives*
(RG 103, series NAID 688989625; 38 reels, 57,000 frames), holds one record card per co-op. It gives:
- name, town, county and state;
- the line of business;
- year organized and year incorporated;
- members and sales by year;
- on the back, when the co-op went **out of business** and why.

Reels 1-16 are the co-ops alive in 1943, filed by commodity and state. Reels 17-38 are those gone before 1943, filed
by state and town. NARA's own OCR of the cards is too rough to use directly (`notes/coop_sources.md`). One task is
up to 12 **card groups**, about 24 images: each group is a card's front plus the frames filmed after it, normally
its back. Background: `notes/coop_sources.md`.

**Images come from Hugging Face, never from the Library of Congress.** They are staged at
`coops/t947/images/reelNN/T947-00NN-FFFFF.jpg` by `data/coops/tools/t947_images.py`, rendered from NARA's reel PDFs.
Each image is one side of one card, cut to the card. So the feeder (`scripts/markets/feeder.py`, `claim_fallback`)
hands these tasks to the reader lanes whenever no market_local issue can be prepared. Its order is
`bluebook_routes`, then `coop_cards`, then `news_items` and `stat_table`.

Priority (tiers, claimed strictly in order; state and line are NARA OCR guesses):
1. grain, store and farm-supply co-ops in IA, KS, NE, OH, MI, MN, ND, SD;
2. the same lines in WI, IL, IN, MO;
3. other lines (livestock shipping, creameries ...) in the 8 focus states;
4. other lines in WI, IL, IN, MO.

## How a lane reads one (automatic)
1. The feeder claims it (`queue.py claim --type coop_cards`) and prepares it. `scripts/coops/coop_tasks.py`
   `prepare` downloads each frame from Hugging Face. If HF lacks a frame, it falls back to NARA's 24 MB TIFF, cut to
   the card.
2. The single-shot reader (`scripts/markets/single_reader.py`, `pages_model` in `scripts/reader_settings.json`) gets
   the rules (`coop_tasks.RULES`), the card groups and every image in ONE message, and replies with the JSON below.
   The reply is validated; a failing reply is sent back once with the problems.
3. `feeder.py finish` checks `out/cards.json` again and submits it. `queue.py done` refuses a result that fails
   `coop_tasks.validate`.

## By hand (a volunteer's own agent)
1. **Calibrate.** You must pass calibration before claiming; lanes calibrate themselves (`single_reader.py
   calibrate`).
   - Run `python3 scripts/queue.py calibrate --who "<who>" --type coop_cards`.
   - Read the 3 gold tasks it lists as real tasks into `<results>/<task_id>/cards.json`.
   - Run `python3 scripts/queue.py calibrate-score --who "<who>" --type coop_cards --results <results>`.
2. **Claim.** Run `python3 scripts/queue.py claim --who "<who>" --type coop_cards`, then read the task's
   `params_file`.
3. **Read.**
   - `python3 scripts/coops/coop_tasks.py prompt <params_file>` prints the rules and the card groups.
   - `python3 scripts/coops/coop_tasks.py fetch <params_file> <workdir>` downloads the images.
   - Read every image.
4. **Write and finish.**
   - Write `<workdir>/out/cards.json` in the format below.
   - Check it with `python3 scripts/coops/coop_tasks.py validate <params_file> <workdir>/out`.
   - Then run `python3 scripts/queue.py done --who "<who>" --id <task id> --results <workdir>/out --items <cards>`.

## The card
- **Front.** The top line holds:
  - a commodity code ("6 BMQT": 6 grain, 7 livestock, 2 dairy, 101 store, 190-199 purchasing);
  - the co-op's name;
  - the state, at the right ("Ind.").

  Below are the town and, on the next line, the county. The left column has ENTERPRISE, SELLING, BUYING, ORGANIZED,
  REORG., INC., COOP., CAP. STK. and so on. In the middle is the MEMBERSHIP table (year, members, patrons); at the
  right, the BUSINESS table (year, sales, total income).
- **Back.** Headed "OUT OF BUSINESS", it has ORGANIZED, OUT, YEARS ACTIVE, CAPITAL STOCK ISSUED, LOSS OF CAPITAL,
  OTHER LOSSES, LOSS ON PRODUCTS, LOSS TO OUTSIDE CREDITORS, ASSETS, LIABILITIES, LEGAL ACTION and CAUSE. SOURCE
  MATERIAL is at the right.

  A back can be empty: the co-op was still in business. Older card stock prints the same fields with dotted lines.
  Entries can be typed, stamped or handwritten, including pencilled years and remarks.

## Output: `cards.json`
One record per co-op card:
```
{"cards": [{"images": [1, 2], "front": true, "code": "6 BMQT", "name": "Farmers Grain Company", "town": "Carlos",
            "county": "Randolph", "state": "IN", "enterprise": "Elevator", "selling": "Corn, wheat, oats",
            "buying": "Feed, flour, coal, twine", "business": ["grain"],
            "organized": "April 24, 1918", "organized_year": 1918, "reorganized": null,
            "incorporated": "1920", "incorporated_year": 1920,
            "out": "Bet. 1934 & 1936", "out_mark": "1935", "ceased_year": null, "ceased_between": [1934, 1936],
            "years_active": null, "cause": null, "cause_text": "either out, private or in Receivership",
            "membership": [{"year": "1923", "members": "150", "patrons": null}],
            "sales": [{"year": "1919", "sales": null, "total_income": "200,000"}],
            "source_material": "Annual Reports 1926",
            "notes": "5-21-36 Prof. A.F. Hinrichs said this was either out, private or in Receivership",
            "legibility": "good"}],
 "skipped": [], "notes": null}
```
- `images`: the task's image numbers for this card, front first. Every image is in exactly one card or in `skipped`.
  A continuation front of the same co-op (often marked "Card 2" or "Card #2") goes in that co-op's record, even
  when the task lists it as a group of its own.
  - Two co-ops' fronts in one group: two records.
  - A back whose front is in another task: `"front": false`, name "".
- `state`: the two-letter postal code. `business`: one or more of grain, livestock, dairy, store, purchasing,
  fruit_veg, poultry_eggs, cotton, wool, tobacco, other.
- The text fields (organized, incorporated, out, out_mark, years_active, cause) are copied as written. The `*_year`
  fields are their 4-digit years: 4-24-18 -> 1918.
- `ceased_year` is the OUT entry's year. If OUT is blank, use the pencilled year at the top of the back (`out_mark`),
  else the year of a remark saying it is out of business. A range goes in `ceased_between` and leaves
  `ceased_year` null. null if the card never says the co-op went out.
- Never guess a year that is not on the card. The validator refuses a year that is not written in the entry it
  comes from.

`finish` adds `frames` (the NARA frame ids, `T947-0021-00100`) to every card.

## Checks (`coop_tasks.validate`)
- Every image is accounted for once.
- Name and state are present on fronts.
- Years fall in 1840-1960, and each one is written in its source entry.
- `ceased_year` is not before `organized_year`.
- A card has either one ceased year or a range, never both.

## Calibration (`work/gold/coop_cards/`)
The gold set is 3 tasks, 33 cards, hand-read from the images: 1943 grain cards and pre-1943 cards on both card
stocks. Fronts and backs are matched by front frame. To pass, a reader needs:
- card recall and precision of 0.95;
- name and town agreement of 0.9 (text similarity 0.85); county 0.85; state 0.97;
- organized year 0.9; incorporated year 0.85; ceased year 0.85 (a year read where the card has none counts as
  wrong);
- business line 0.85.
