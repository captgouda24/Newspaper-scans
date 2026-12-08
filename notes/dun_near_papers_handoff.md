# Dun Reference Books near the market_local towns: handoff (2026-12-08)

Branch `claude/dun-near-papers` (worktree was /home/user/ns-dun). Stopped early because the owner is moving the Dun
work to its own session. No background processes are left running.

## Done
**Step 1 (paper towns): finished and pushed.** Files are in `data/dun_near/` and listed in `data/MANIFEST.md`.
- `market_found_issues.csv`: 13,713 market_local issues read so far. 5,174 have a local report; the rest have distant markets only or none. Made by `scripts/dun_near/market_found.py`, which reads queue-state results with git and needs no network.
- `paper_titles.csv`: all 2,872 papers in the market_local index, with town, decades, issues read and local reports found.
- `paper_towns.csv`: 1,308 paper towns with a GNIS point. Matches: 1,140 on name and county, 97 on name only, 71 on the LoC point (Alaska and others not in GNIS).
  - 152 are in the five focus states: OH 55, KS 33, NE 24, IA 22, MI 18.
  - 113 of those have a local market report found so far. These 113 are the strictest "market_local towns"; outside the focus states nothing has been read yet.
  - Decades of local reports found (focus towns): 1870s 49, 1880s 50, 1890s 43, 1900s 43, 1910s 34, 1920s 21.
- `near_towns.csv.gz`: every GNIS populated place within 30 miles of a paper town.
  - All states: 84,840 within 15 miles, 58,399 at 15–30 miles. Focus states: 8,938 within 15 miles, 7,367 at 15–30 miles.
  - GNIS counts modern places and neighbourhoods too. The real target list is the GNIS places that also appear as Dun town headings, which `map_towns.py` makes.
- Script: `scripts/dun_near/paper_towns.py`. The command is below.

## In progress (code committed, not run to completion)
**Step 2 (page mapping).**
- `scripts/dun_geo/town_index.py`: replaced with the newer `claude/dun` version and extended:
  - reads ALTO v3 and v4 (the pre-1900 volumes are v4);
  - handles any number of columns and single-page images;
  - `compact_geometry()` finds column edges from LoC OCR word boxes, so no image request is needed;
  - `compact_lines()` reads the compact OCR copy;
  - POP also matches "Pop. 300".
- `scripts/dun_near/fetch_alto_lines.py`: bulk ALTO fetch.
  - Keeps a compact copy of each page (~45 KB per image, gzipped).
  - Goes through `scripts/loc_rate.py`. Set `LOC_RATE_FILE` to the live checkout's `work/loc-rate.json` so it shares the clock. It also enforces its own gap and runs 4 threads, because LoC takes 3–40 s per file.
  - Uses an honest User-Agent.
- `scripts/dun_near/book_index.py`: indexes a whole volume.
  - Finds headings, the state of each page from its running head (with filling and smoothing), and checks alphabetical order separately for each state's stretch.
  - Adds `n_lines` (OCR lines under each heading, about the number of firm lines) and `last_image`.
  - Writes `<vol>_headings.csv.gz` and `<vol>_pages.csv`.
- `scripts/dun_near/map_towns.py`: matches headings to GNIS by state, name and county (with a fuzzy fallback). Writes `town_pages.csv` with volume, image, side, column, last_image, n_lines, band and nearest paper town. **Not yet run.**

Volumes chosen (LoC stbdandb ids; layout found by looking at the images):

| Year | Volume | Layout |
|---|---|---|
| 1870 | `00099410346` (Jan) | single page, 4 columns |
| 1880 | `00221930344` (Jan) | single page, 5 columns |
| 1890 | `00078734103` (Jul; there is no Jan 1890) | single page, 5 columns |
| 1900 | `mar1900v128p1`, `mar1900v128p2` (Mar; there is no Jan 1900) | two-page spreads, 5 columns per page |
| 1910 | `jan1910v167p1`, `jan1910v167p2` | two-page spreads, 5 columns per page |
| 1860 | 5 parts: `00050715176`, `00050714937`, `00050714895`, `00050715188`, `00050715139` | not checked |

What the early tests showed:
- The LoC OCR of the old volumes is good. On 1890 image 410 (Iowa, ARCHER–BANCROFT), 32 of 32 headings were found and every one was in alphabetical order.
- On the 1890 test of images 1–85: 3,881 headings, 114 out of order, and the state read from the running head on 54 of 79 pages.
- The state logic needs one more rule: change state only where the headings start again at A. In the 1890 Alabama pages, image 23 was misread as GEORGIA.
- About 360 images had been fetched when I stopped. That cache was in the scratchpad, was not uploaded, and can be fetched again.

**Not started:**
- **Step 3 (pilot).** The plan was Iowa and Kansas, in 1910 and 1890.
  - 1910: run the existing reader exactly as `work/types/dun_refbook_pages.md` on `claude/dun` says. Run it with `--par 2`: this machine allows at most 2–3 Claude processes.
  - 1890: needs a single-page crop maker. `crops.py` assumes spreads. Use the 15-crop naming `<vol>_<img>_L_c{1..5}_s{1..3}.jpg`, with crops cut from the `compact_geometry` edges.
  - 1890 also needs the pre-1900 key to ratings, read from the book's front matter and added to `data/dun/keys_ratings.csv` (as, say, `k1890`). Without it, `read_images.py` falls back to `k1910`.
- **Step 4 (estimate).** Use `n_lines` from `town_pages.csv`: roughly 700 firm lines per printed page side, at about $0.50 per side for the Sonnet reader. Pages are then about the sum of `n_lines` divided by 700 for each state and year.

## Step 2 fixes (2026-12-08, later session)
Measured on the partial OCR downloads (scratch indexes, not committed):
- **1910 out-of-order headings were mostly the state bank lists.** After each state's towns the 1900-24 books print
  "IOWA BANKS AND BANKERS", a second A-Z of town headings (Iowa 320-326, Indiana 289-291 in jan1910v167p1). These are
  now `section=banks` in the headings file, checked apart, and skipped by `map_towns.py`. Iowa 1910 town list:
  41.9% out of order before, 4.4% after. Whole volumes now: 1890 0.9%, 1880 5.4%, 1910 part 1 6.7%, part 2 16%
  (the part 2 film OCR loses first letters of many headings: "YTON" for CLAYTON).
- **States** come from a cheapest path over the running heads: a change of state is free at an alphabetical
  restart near A and costs 2.5 head votes elsewhere; city headings ("CHICAGO, COOK CO., ILL.") vote double.
  Fixes 1890 KANSAS-for-ARKANSAS, Connecticut's first pages, Washington D.C., Illinois opening with Chicago, and the
  many misread heads of 1910 part 2.
- **Heading reading** (`town_index.py`): "Go."/"C0." for "Co.", digit-first counties, mixed-case towns, Q->G,
  firm names ending "Telephone Co." and rating marks ("III") rejected, town lines across columns no longer taken as
  city headings, Dun filing order (Mc first in M, St. = Saint), prefix repair. Gold page (Jan 1910 image 300 L,
  cols 1-2): 6 of 7 headings both before and after; CURLEW is not in the LoC OCR at all. Against the tesseract+LoC
  index of images 299-301: 78 -> 82 of 94 (about 85 are in the LoC text at all).
- **map_towns.py**: fuzzy county, suffix stems (STATION, CITY ...), Q->G and the pre-repair reading. US headings
  matched to GNIS: 1880 72%, 1890 74%, 1910 75% (Iowa 1910 town list 85% -> 88%; trusted 90%). Most of the rest are
  places GNIS does not have (Dun's defunct post offices: CLAY WORKS, GYPSUM, HARKES), Canada, or OCR garbage.
- **Interpolated rows** go to `<out>_interpolated.csv` (match=interpolated): each target GNIS place no heading
  matched, put between the nearest trusted headings of its state (image range image..last_image, prev/next heading
  named). Many are not in Dun at all; treat them as a search range.

## Commands
```bash
S=<scratch dir>; export LOC_RATE_FILE=<live checkout>/work/loc-rate.json
git show origin/queue-state:tasks/sources/index_markets_local.tsv.gz > $S/index_ml.tsv.gz
git show origin/claude/maps:data/national/gazetteer_gnis_us.csv.gz > $S/gnis.csv.gz
python3 scripts/dun_near/market_found.py $S/market_found.csv
python3 scripts/dun_near/paper_towns.py --index $S/index_ml.tsv.gz --found $S/market_found.csv --gnis $S/gnis.csv.gz
# Step 2, one volume (about 1,400-2,200 images; runs at roughly 30-45 images a minute per process):
python3 scripts/dun_near/fetch_alto_lines.py $S/lines 00078734103:1:2180 --gap 2
python3 scripts/dun_near/book_index.py 00078734103 $S/lines data/dun_near/book_index
python3 scripts/dun_near/map_towns.py --index-dir data/dun_near/book_index --out data/dun_near/town_pages.csv \
    --gnis $S/gnis.csv.gz 00099410346=1870 00221930344=1880 00078734103=1890 mar1900v128p1=1900 mar1900v128p2=1900 \
    jan1910v167p1=1910 jan1910v167p2=1910
```
The compact OCR for all seven target volumes comes to about 7,700 images and roughly 350 MB. This machine's disk was nearly full; it hit 0 MB free once during this session, though not because of this work. Do it one volume at a time:
1. fetch the volume;
2. run `book_index.py` on it and commit the index;
3. upload the compact OCR as one tar to the HF dataset (LoC OCR, public domain);
4. delete the local copy.
