# Dun Reference Books for the sample states: what we know, what is left to test (2026-12-09)

Priority states: **Kansas, Nebraska, Iowa, Ohio, Michigan.** Source: the Library of Congress scans of R.G. Dun & Co.'s
*Mercantile Agency Reference Book* (public domain). Each firm line gives name, trade, capital code and credit code.
Branch: `claude/dun-near-papers`. Detailed outputs are in `output/dun_near/`.

## 1. What we know

### Sources and coverage
- LoC holds Jan. (or the year's earliest) editions for 1864–1924, except 1867 and 1891–98. 1890 is July.
- 1920–22 come in several parts; the page-finder failed on them, and they still need locating.
- The layouts differ by period:
  - 1900–24: two-page microfilm spreads, 5 columns a page, with LoC OCR (ALTO) at about image scale.
  - Before 1900: one page per image, 5 columns (4 in 1870), with ALTO at 75% of image size.
- Each state's firm list is followed by a "Banks and Bankers" list, which we skip.
- The page-finder (`scripts/dun_near/locate_states.py`) reads the running heads. It undercounts a few editions, and
  pre-1880 heading formats defeat the town index.

### Reading pipeline (`scripts/dun/read_images.py`)
- Each page side is cut into 15 crops (5 columns × 3 segments).
- One Sonnet call per side, with no tools, the lean headless flags and a 5-minute cache. Output is pipe lines
  (`T|` town, `F|` firm, `X|` problem).
- A validator checks every F line against the edition's rating key (`data/dun/keys_ratings.csv`). Flagged lines go
  to Opus for a re-read of that crop.
- `build_rows.py` turns the lines into rows; towns come from the reader's own headings.
- `fix_city_towns.py` relabels the bands on city pages. Its rule is the "wide heading repeated across columns" plus the
  heading set that is alphabetical.
- `link_firms.py` links firms across editions:
  - an exact name, then a fuzzy match ≥ 0.88 with a compatible trade;
  - then the successor rules: a base name with '& Son' and '(Mrs.)' set aside, or the same surname with the same
    trade;
  - then the same exact name under another town.

### Accuracy (hand-checked gold pages, firm by firm)
| Gold set | Rows found | Names | Codes | Towns |
|---|---|---|---|---|
| 1910 Iowa, p. 300 cols 1–2 | 1.00 | .993 | 1.00 | 1.00 |
| 1890 Iowa, image 410 | 1.00 | .996 | 1.00 | .963 (carried-in rows) |
| 1890 Kansas, image 497 | 1.00 | 1.00 | .996 | .996 |

- **Rating key check:** only 5 of about 22,000 final 1909/1910 Kansas ratings fall outside the key.
- **Linkage hand-check** (200 KS firms, 1909→1910): all 100 linked pairs were the same firm. Only 60% of entries and
  64% of exits were real. The false ones came from:
  - strip gaps;
  - city blocks under a small town's name;
  - the line above a heading;
  - renamed successors.

  Whole-page reading removes the first two causes, and the linking rules now handle the last two.
- **Share of 1909 firms still listed in 1910:** 0.75 overall, 0.76 in small towns, and 0.64–0.87 in cities.

### Cost (list prices; on a subscription this draws on the plan allowance instead)
- **Measured per page:**
  - 1900–24 sides: about $0.50–0.64.
  - Pre-1900 pages: about $0.30–0.45.
- **Where the money went on the pilots:** $68 first reads, $33 Opus fixes.
- **Fix spend:** 88% of the fix calls only repaired the layout of a line (a missing empty field, a rating in the notes
  column).
  - Since 2026-12-09 a script realigns those lines before any Opus call. Run over the pilots' past reads, it would have
    avoided 1,066 of 1,206 fix calls ($29 of $33), with the same codes and layout Opus gave.
- **KS/NE/IA panel, one edition a year:** about 6,100 sides, about $3.1k reading at list prices before that saving.

## 2. Lessons carried over from the market-report pipeline
- **Find where the money and the errors actually go before changing anything.** Here it was the Opus fixes, which were
  mostly layout.
- **Let scripts decide what they can.** The layout realignment and the key validation are scripts.
- **Give the reader the purpose and the closed vocabulary.** The rating alphabet is tiny and fully known per edition,
  so the prompt can list it, along with the book's alphabetical order as a self-check (`scripts/dun/dun_context.md`).
- **Best reading, flagged, rather than dropping a doubtful line.**
- **Smaller images:** image tokens scale with area.

## 3. What remains to test
1. **Context prompt** (`DUN_CONTEXT=1`): does it cut misreads and fix calls?
2. **75% images** (`DUN_SCALE=0.75`): is it cheaper without losing ½ and 3?
3. **Haiku as first reader**, with the Opus fix kept: how much cheaper, and how much worse?
4. **Ohio and Michigan:** page ranges, layout and gold pages. These are bigger books, with Cleveland, Cincinnati,
   Detroit and Columbus as cities.
5. **Locating 1920–22**, and pre-1880 headings.
6. **A second hand-check** of the full-read linkage once one more state-pair of years is done.

Results of 1–3 are in section 4 below.

## 4. Test results
(filled in when the runs finish)
