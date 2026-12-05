# `ads_page` pilot: 8 hand-labelled pages transcribed page-level (2026-12-05)

## What was tested
The page-level task type `ads_page` ([`work/types/ads_page.md`](../../work/types/ads_page.md)). Its tools are
`scripts/ads/fetch_page_tiles.py`, which fetches an overview and overlapping native-resolution tiles and supports `--zoom`,
and `scripts/ads/validate_page.py`. One session (Claude) followed the instructions on 8 of the 60 recall-audit pages
**without looking at `output/ads_recall/hand_boxes.csv` for them first**. The records were then compared with the hand boxes
using `scripts/ads/page_test/compare_hand.py`.

The 8 pages run from 1900 to 1922: two 1900 pages, one of them a page with no NN boxes, plus a candidate-announcement
classified column, a weekly with wants and legal notices (1920), and a financial page (1915).

## Results
- **Recall of hand-labelled ads: 75/87 (86%) by the audit's strict rule.** The rule requires the ad's centre to lie in a
  record box that covers at least 50% of the ad. **84/87 (97%) pass the loose rule**, where either box's centre lies in the other.
  On the same 87 ads, NN found 46 (53%) and NN+AS found 66 (76%).
- **The remaining 3 are box errors, not missed ads.** All three ads were found and transcribed:
  - The Hall's Catarrh reader on the 1900 Marlboro page. **The hand box is in the wrong column** (x 0.74-0.875). The tile shows
    the reader in the column to its left, which is where it was recorded (x 0.62-0.74).
  - Two "--adv." locals on the 1922 Big Stone Gap page. **My boxes were 0.03-0.05 too low.** I wrote them from memory of
    the tile rather than from the tick labels. The hand boxes are also about 0.02 off. The instructions now say to read y from
    the nearest labelled tick.
- **Most strict-rule failures are granularity, not misses.** The hand list puts runs of readers, legal notices and bank
  statements in one block per column. `ads_page` records one per notice, so each record covers only part of a hand block.
  This affects 3 Monroe reader blocks, 4 Greenbrier blocks and the Big Stone Gap stockholders' block.
- **Extra ads not in the hand list: 7 records, judged as follows.**
  - 5 are real paid items the hand pass missed: Kennedy's Laxative Honey and Tar reader (Monroe 1905), L. O. Haynes's
    diploma-test notice with insertion code "-2t", Dr. McCorkle's eye-specialist local card, the tail of the Johnston
    deposition notice (Greenbrier 1920) and the sewing-machine "--adv." local.
  - 2 are the same ads as hand ads, with the box disagreement described above.
  - Net: the page procedure found everything the hand list has, plus at least 4-5 ads it lacks.
- **Possible misses on my side (judgement calls).**
  - "Sale of Uriah Hevener's personal property" (Greenbrier, col 1) was read as a news local and not recorded. It probably
    is a paid sale notice.
  - On the 1915 page, I merged four separately ruled resort ads (Chamberlin, Edgewood, Berkshire Inn, Biscayne) into one
    "Summer Resorts" classified record. The hand list has 4. The instructions now say these are separate records.
- **Overview reading is not enough for figures.** On the overview, the Millard farm read "185 acres". The zoom showed 135.
  Dr. Chase's price line stayed illegible even at native resolution.

## Per page
Tiles fetched = grid. "Viewed" = tiles opened. Hand = hand-labelled ads. Strict / loose = hand ads found.
Sweep = records first found in the tile sweep. Extra = records matching no hand ad.

| year | paper (page) | native px | grid | tiles viewed | zooms | hand ads | strict | loose | records | sweep finds | extra | items |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1900 | Anderson Intelligencer (seq 1160) | 6980x9020 | 3x4 | 10 | 3 | 11 | 11 | 11 | 11 | 1 | 0 | 100 |
| 1900 | Marlboro Democrat (0293, zero-NN) | 7757x9686 | 4x5 | 8 | 0 | 8 | 7 | 7 | 8 | 1 | 1* | 34 |
| 1905 | Monroe Journal (0611, front) | 4784x6796 | 2x3 | 6 | 0 | 11 | 8 | 11 | 16 | 7 | 1 | 52 |
| 1910 | Perth Amboy Evening News (0400) | 5050x6996 | 3x3 | 4 | 0 | 9 | 8 | 9 | 9 | 1 | 0 | 20 |
| 1915 | Washington Herald (0281, finance) | 4996x6756 | 3x3 | 2 | 2 | 12 | 12 | 12 | 9 | 0 | 0 | 20 |
| 1920 | Greenbrier Independent (0505) | 6139x8547 | 3x4 | 8 | 0 | 9 | 5 | 9 | 18 | 6 | 3 | 37 |
| 1922 | Licking Valley Courier (0694) | 5280x7439 | 3x4 | 2 | 1 | 18 | 18 | 18 | 18 | 0 | 0 | 24 |
| 1922 | Big Stone Gap Post (0237) | 3884x5372 | 2x3 | 2 | 0 | 9 | 6 | 7 | 11 | 3 | 2* | 18 |
| | **total** | | 75 tiles | **42** | **6** | **87** | **75** | **84** | **100** | **19** | **7** | **305** |

\* includes a record that is a hand ad with a mismatched box (see above).

Records by format: display 60, reading notice 17, legal 15, classified 6, card 2. Ads per page: 8-18 (mean 12.5).

## Effort
- **Fetching.** A page needs 9-20 tiles, one overview and one info.json, about 12-22 s at 1 request/s. Tiles came back at
  scale 0.80-1.00 of native with the default `--min-scale 0.8`. One transient IncompleteRead was retried.
- **Viewing.** 42 tiles and 6 zooms were opened over 8 pages, plus 8 overviews: about 7 images per page.
  - **Not every tile was opened.** Tiles that the overview showed as plainly editorial or tables were skipped on 5 pages.
  - On the pages where the sweep was done fully (1905, 1920), it found 13 of the 19 sweep finds. A strict full sweep means
    9-20 tile views per page.
  - The instructions now say to open every tile. Expect about 12-25 image views per page.
- **Transcribing.** Comparable per ad to the crop task, but a page needs extra work: the inventory, boxes and the column count.
  Reading notices and wants are short and fast. Long price-list ads (100 items on the 1900 Anderson page) dominate.
- **Estimate.** At 8-18 ads and 12-25 image views per page, **one page is about 0.6-1.0 of a 25-ad crop task**. Pages with
  classified columns or many legal notices (1920 Greenbrier type), or a dense 1900 page, run to about 1.0-1.5. In the crop
  task, 25 ads need about 25-35 image views.

## Changes made to the instructions after the pilot
`work/types/ads_page.md` v1 was edited before release:
- Step C requires every tile to be opened.
- Boxes must be read from the tick labels.
- Separately ruled ads under a directory heading are separate records.

`validate_page.py` no longer warns about amounts over $1,000 in `bank_finance` records, which are bank statements.

## Files
- `params.json`: the 8 pages as a task params file.
- `records/<page_id>/aNNN.json` and `page.json`: the 100 records. They validate with 0 errors.
- `specs/p1.py` ... `p8.py` and `rec.py`: the scripts that wrote the records, a transcription log in Python form.
- `cmp_hand_match.csv`: one row per hand ad. `cmp_records_match.csv`: one row per record.
- Page images are not stored. To re-fetch them:
  `python3 -I scripts/ads/fetch_page_tiles.py output/ads_page_test/params.json <dir>`.

## Caveats
- **There was one transcriber**, the same model that drew the hand labels earlier. The procedures are not independent, and
  the shared definition of "ad" probably inflates agreement.
- **8 pages is a small sample.** Dense 1900 pages with full classified columns and long legal columns are under-represented.
