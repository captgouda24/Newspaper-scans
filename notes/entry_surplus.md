# Home-vs-away exports and grain-buyer entry: sources, downloads, pilots, queue sizing

Branch `claude/entry-surplus`, 2026-12-13. This follows up leads in `notes/model_data_inventory.md` (branch `claude/model-data`).

Machine-readable catalogues:
- `data/surplus/surplus_sources.csv`: every surplus-shipment table located or cited, with state, year, report, IA id, leaves and layout.
- `data/surplus/terminal_sources.csv`: exchange annual reports for the four terminals, with price-table leaves.
- `data/entry/ia_grain_dealers_journal_items.csv` and `data/entry/ia_american_elevator_grain_trade_items.csv`: every issue on IA.

"Leaf" means the IA page index. The OCR page index (`hocr_pageindex`) and the image URL `.../page/n{N}.jpg` can differ by one, so check the image.

## 1. County "surplus products shipped" tables

**What they are.** Railroad station agents reported each car-load shipped out of their station during the year. The state labour bureau totalled the reports by county and commodity: head of cattle, hogs and sheep; bushels of wheat, corn and oats; pounds of flour, hay, butter, eggs and poultry; and so on, often 40-90 commodities, plus the county's aggregate value. Missouri's 1890 introduction says shipments from St Louis and Kansas City were excluded and credited to the counties of origin. This is the most direct county-level measure of "away" sales we have.

**States and years** (details in `surplus_sources.csv`):

| State | Data years located | On IA (downloaded) | Cited but not on IA |
|---|---|---|---|
| **Missouri** (Bureau of Labor Statistics "Red Book"; also issued as bulletins "Surplus products of Missouri counties" and as an official map) | 1890 (first: "commodities marketed in car-load lots from each county"), then annually | **1890, 1894, 1896, 1897, 1903, 1915, 1916** | 1891, 1892 (Governor's message 1893), 1898 (Rixey map; county figures quoted in *Encyclopedia of the History of Missouri* 1901), 1902, 1905, 1906, 1907 (29th report p.85), 1908-09, 1909, 1910. The full run is in the Missouri Digital Heritage "Red Book" collection (mdh.contentdm.oclc.org, collection `redbk`), which sits behind a Cloudflare challenge; it was not fetched (no challenge circumvention). The owner can browse it by hand. |
| **Nebraska** (Bureau of Labor & Industrial Statistics biennials) | 1898, 1899, 1903, 1913 | **all four** | The 8th and 10th-13th biennials (1901-02, 1905-12) and 15th-16th are not on IA; the statute obliges surplus bulletins |
| **Oklahoma** (Dept of Labor annual reports 1-5) | 1907 (state, half coverage), **1908-1911 by county** (2nd report pp.134-220; 3rd pp.397-426; 4th pp.367-402; 5th pp.316-349) | none (reports not on IA) | Located through the USDA *Oklahoma: an index to the state official sources of agricultural statistics* (1927; IA `oklahomaindextos21unit`, downloaded). Territorial governors' reports of 1898-1901 give shipments by railroad only. |
| Kansas, Iowa, Illinois | not found | - | No surplus series turned up in IA full-text search. Kansas has annual county production instead (Board of Agriculture / ICPSR 7594). |
| Arkansas | not found | biennial 1903-04 checked, none | |

**Layouts**
- Missouri 1894-1903 prints one block per county: a two-column label/quantity list, with 2 counties per page in 1903.
- Missouri 1915-16 prints three columns per page, grouped by commodity class ("Live Stock", "Farm Crops", "Mill Products" ...), about 3 counties per page.
- Nebraska 1903 and 1913 print a county x commodity matrix, which is easier.
- Nebraska 1898-99 prints county blocks.

**OCR is not enough.** On the 4 pilot counties, 141 of 180 values (78%) appear verbatim in IA's OCR. The two-column layout also breaks the label-value pairing, so the tables need image reading.

## 2. Grain-buyer entry

| Source | Coverage on IA | What it gives | Status |
|---|---|---|---|
| **Iowa Grain Dealers' Assn, *Official Directory of Regular Grain Dealers*** | **1903 only** (`officialdirector1903unse`, June 1903, 120 leaves). Other years exist in print (e.g. the 1906 edition is noted in AEGT 1906-09-15) but are not digitised on IA | Stations by railroad (CNW, CMStP, CRI&P, IC, CGW, Iowa Central, M&StL, DMIF&N; CB&Q excluded) and the dealers at each. Parentheses mark "line houses" (firms with more than one house; their headquarters are listed on leaves 8-9). An asterisk marks some dealers; its meaning is not stated on the pages read, and is probably association membership. | PDF on HF, OCR in git, **pilot transcribed** |
| Similar directories in other states | Indiana (annual, e.g. 1918), Illinois (1907), Wisconsin (2nd annual 1905) and Ohio: cited in GDJ/AEGT; **none found on IA** | | not digitised (HathiTrust search is Cloudflare-blocked) |
| **Polk's Flour Mill, Grain and Baker's Directory** 1900 | `polksflourmillgr00chic` (718 leaves). Grain dealers pp.245-370 by state and town (Iowa about leaves 275-294) | a national cross-section of dealers and elevators by town, 1900 | PDF on HF, OCR in git |
| Clark's *Grain Dealers' and Shippers' Gazetteer* (1891-1903 eds.) | advertised in AEGT and GDJ; **not on IA** | stations with dealers, by railroad | not found |
| **Grain Dealers' Journal** (semi-monthly, Chicago) | **1898-07 to 1922: 571 issues** (24 per year; 1901 has only 7) | "Town, St.—" news items: elevator built, bought or sold, burned, closed, new farmers' co-operatives. About **98,000 dateline items** across the 571 issues, roughly 200 per issue, on about 4,750 news pages (8.4 per issue). Per issue: IA 27, KS 27, IL 26, NE 25, MN 23, IN 17, OH 15, OK 12, MO 11, MI 9, WI 8. About 89 items per issue carry a build, buy/sell or exit keyword. These are regex counts on OCR, an approximation. | OCR (hOCR searchtext + page index) of all 571 issues on HF `entry/journals_ocr/`; item counts in `data/entry/journal_dateline_counts.csv` |
| **American Elevator and Grain Trade** (monthly) | **1882-06 to 1922: 486 issues** (12 per year) | similar state news, in a different format: items are not "Town, St.—" datelines, so the regex catches only about 1,500 across all issues; needs its own parser. Also market letters | OCR of all 486 issues on HF `entry/journals_ocr/` |
| Dun reference books | queue already running (`notes/dun_plan.md`) | | - |

## 3. Terminal cash prices (KC, Omaha, St Louis, Minneapolis)

Chicago is excluded here; it is covered on `claude/shipments`. Holdings on IA are thin:
- **St Louis** Merchants' Exchange *Annual statement*: 1875, 1883, 1890-91, 1892, 1910-12 and 1913-14. These have weekly comparative wheat prices and "Range of prices of No. 2 ..." and "Highest and lowest cash prices of No. 2 ..." tables; leaves are in `terminal_sources.csv`.
- **Kansas City** Board of Trade: 1st report (1877) only.
- **Omaha** Board of Trade: 11th report (FY1888) only.
- **Minneapolis** Chamber of Commerce: 10th report (1892) only, with "Highest and lowest prices of No. 1 northern" at leaves 71-76.

All of these were downloaded (PDFs on HF `surplus/terminal/`, OCR in git).

To fill the gaps:
- **GDJ and AEGT** (above) carry weekly market letters from these terminals for 1882-1922. That is the realistic weekly series.
- **USDA Yearbook** wholesale-price tables (1896-1922) give monthly low/high by market. The 1909 Yearbook wheat table, checked on the image (`yoa1909` leaf 489, printed p.453), covers New York, Baltimore, Chicago, Detroit, **St Louis (No. 2 red winter)**, **Minneapolis (No. 1 northern)** and San Francisco: annual 1896-1905 and monthly 1906-09. It has **no Kansas City or Omaha**. Each Yearbook repeats the last few years, so about 6 Yearbooks (1909, 1913, 1917, 1921 ...) give monthly St Louis and Minneapolis wheat, corn and oats for 1896-1922. That is about 3 tables x 6 volumes ≈ 20 page tasks. Livestock tables include St Louis and Omaha.
- HathiTrust likely holds the KC Board of Trade and Omaha Grain Exchange runs (unverified, because search is blocked).

## 4. Pilots (transcribed from page images by Claude)

- `data/surplus/pilot_missouri_1903.csv`: Missouri, shipments of 1903, 26th report leaves 25-26 (printed pp.17-18). Counties Adair, Andrew, Atchison and Audrain: 180 county x commodity values plus county total value. One digit is uncertain (Adair hogs 13,249 vs 18,249) and is flagged.
  - Takeaway: the 1903 type is clean and a reader does a 2-county page in one pass. Commodity names vary across counties, so a fixed schema needs an "other" list.
- `data/entry/pilot_iowa_regular_dealers_1903.csv`: CNW stations Blencoe to Clarence (leaf 12, p.13), 28 station-dealer rows.
  - Flags captured: starred, line house (parenthesised), farmers' co-op, junction.

## 5. Volunteer queue tasks (design and size; about 2¢ per task)

| Task | Unit | Schema (one row per ...) | Instructions (key points) | Tasks | Est. cost |
|---|---|---|---|---|---|
| `surplus_mo_block` | one county block (MO 1894, 1896, 1897, 1903) or one page (MO 1915-16, 3 counties) | county, data_year, commodity (as printed), unit, quantity, county_total_value, uncertain flag | copy every line, left column then right; keep the printed commodity text; numbers without commas; mark an illegible digit with `?` | 4 x 114 = 456 blocks + about 43 pages for 1915-16 + about 80 pages for 1890 ≈ **580** | ≈ **$12** |
| `surplus_ne` | one page (NE 1903, 1913 matrices) or one county block (1898, 1899) | as above | for matrices, one row per county x column header | 12 + 26 pages + about 180 blocks ≈ **220** | ≈ **$4** |
| `surplus_ok` | one page | as above | | Oklahoma 1908-11 is about 190 printed pages, but **scans are not yet located** | (≈ $4 once found) |
| `dealer_dir_ia` | one directory page | railroad, station, junction, dealer as printed, starred, line_house | one row per name; the station carries down; ignore ads | about 55 pages (1903) | ≈ **$1** |
| `polk1900_grain` | one page of Polk 1900 grain-dealer list | state, town, firm, business type (elevator/dealer/mill) | | about 126 pages (all US), about 40 for focus states | ≈ $1-3 |
| `gdj_news` | one GDJ news page (pre-filtered: ≥5 dateline items in OCR) | issue date, town, state, firm(s), event {new elevator built/building, bought, sold, leased, burned, closed/quit, opened/entered, farmers co-op organised, capacity change}, capacity in bu, verbatim snippet | one row per item; an item can carry several events; "bot" = bought, "eltr" = elevator | **4,750** news pages (OCR-filtered, ≥5 datelines each), ≈ 98,000 items | ≈ **$95** (≈ $190 if split into half-page tasks). Restricted to IA, KS and NE items (≈ 40%): ≈ $40 |
| `aegt_news` | one AEGT state-news page | as gdj_news | | 486 issues x about 4 pages ≈ **1,900** (pages not yet filtered) | ≈ **$40** |
| `terminal_prices` | one price-table page | market, grade, date (week or month), low, high | | St Louis about 40 pages + Minneapolis 6 + KC/Omaha to be located ≈ **50** | ≈ **$1** |

**Cheapest high-value start:**
1. `surplus_mo_block` 1903 and 1897, plus Nebraska 1903 and 1913: about 300 tasks, ≈ $6.
2. `gdj_news` restricted to IA, KS and NE pages (about a third of items).

## 6. Storage

- Git (this branch):
  - catalogues, pilots, per-page OCR (`data/surplus/ocr/*.pages.jsonl.gz`, `data/entry/ocr/*.pages.jsonl.gz`)
  - collector scripts (`scripts/entry_surplus/`)
  - dateline counts
- HF `captgouda24/newspaper-ads-data` (public; all items are pre-1923 US public documents):
  - `surplus/missouri/`, `surplus/nebraska/`, `surplus/oklahoma/`, `surplus/terminal/`, `entry/directories/` (IA PDFs)
  - `entry/journals_ocr/` (GDJ and AEGT hOCR searchtext + page index, 1882-1922)
- See `data/MANIFEST.md`.
