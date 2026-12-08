# Dun Reference Books near the market_local towns: pilot and plan (2026-12-08)

Branch `claude/dun-near-papers`. Goal: firms (name, trade, estimated capital, credit) listed in the R.G. Dun Mercantile
Agency Reference Books for the towns whose papers we read for local market prices, and the towns within 15 and 30
miles of them, one book per decade 1860–1910. Library of Congress scans, public domain.

**Status: steps 1–3 done; step 4 (estimate) done for 1900 and 1910, pending for 1870–1890 while their OCR downloads.**
This file is updated as the remaining volumes are indexed.

## 1. Paper towns (step 1)
`data/dun_near/paper_towns.csv`: 1,308 towns of market_local papers with GNIS points; 152 in the five focus states
(OH 55, KS 33, NE 24, IA 22, MI 18), 113 of them with a local market report found so far.
`near_towns.csv.gz`: every GNIS populated place within 30 miles (focus states: 8,938 within 15 mi, 7,367 at 15–30 mi).
Details: `notes/dun_near_papers_handoff.md`.

## 2. Finding the pages (step 2)
LoC's own OCR of every image of the chosen volume (`fetch_alto_lines.py`, compact copy, ~45 KB an image) gives the
running heads and the town headings (`book_index.py`), which are checked for alphabetical order within each state and
matched to GNIS (`map_towns.py`). No model is used.

| Year | Volume (LoC) | Layout | Images | Headings | Out of alphabetical order | Matched to GNIS |
|---|---|---|---:|---:|---:|---:|
| 1910 | `jan1910v167p1` + `p2` | 2-page spreads, 5 col | 1,375 | 50,450 | 1910 p1 6.7%, p2 16% | 70.5% |
| 1900 | `mar1900v128p1` (+ `p2` downloading) | spreads, 5 col | 410 | 20,991 | 5.2% | 75.6% |
| 1890 | `00078734103` (Jul; no Jan 1890 at LoC) | 1 page, 5 col | 2,180 | (downloading) | 0.9% on 1–560 | ~74% |
| 1880 | `00221930344` (Jan) | 1 page, 5 col | 1,420 | (indexing) | 5.4% | ~72% |
| 1870 | `00099410346` (Jan) | 1 page, 4 col | 1,664 | (downloading) | | |
| 1860 | 5 parts | not checked | | | | |

- Each state's town list is followed (1900–24) by a "Banks and Bankers" list, a second A–Z of the same towns; it is
  indexed separately and not used for firms.
- Unmatched headings are mostly places not in GNIS (old post offices), Canadian towns and OCR garbage. Target places
  with no matching heading get an alphabetical search range (`*_interpolated.csv`); most are probably not in Dun.
- 1910 part 2's film OCR often drops the first letters of headings; the 1900–24 town assignment for firm rows uses
  tesseract on the crops as well (`scripts/dun/town_index.py`), which recovers them.

**Key finding: in the focus states the near-paper towns are the whole state.** Every page side of the five focus
states' town lists holds at least one town within 30 miles of a paper town (1910: Iowa 52/52 sides, Kansas 39/39,
Michigan 59/59, Ohio 83/83, Nebraska 27/27). Selecting towns saves nothing there; read each focus state in full.

## 3. Pilot (step 3): Iowa and Kansas, 1910 and 1890
Reader: `scripts/dun/read_images.py` (Claude Sonnet 5.5 reads a page side in one call; a validator checks every rating
against the edition's key; Claude Opus 5.5 re-reads flagged lines), exactly as in queue type `dun_refbook_pages`.
Pre-1900 pages needed: a single-page crop maker (`crops_single.py`, columns from the LoC OCR word boxes, scaled to the
image), a short rules preface (`dun_prompt_pre1900.md`) and the 1890 key (below). Driver: `pilot_task.sh`.

### Accuracy against hand-checked samples
| Sample (hand-checked at 2–8x zoom) | Rows | Found | Firm name | Trade | Capital | Credit | Town |
|---|---:|---:|---:|---:|---:|---:|---:|
| Jan 1910 Iowa, image 300 L, cols 1–2 (existing gold) | 280 | 1.000 | 0.993 | 0.993 | 1.000 | 1.000 | 1.000 |
| Jul 1890 Iowa, image 410, cols 1–2 (`work/gold/dun_near_1890_ia`) | 242 | 1.000 | 0.996 | 1.000 | 1.000 | 1.000 | 0.963* |
| Jul 1890 Kansas, image 497, cols 3–4 (`work/gold/dun_near_1890_ks`) | 260 | 1.000 | 1.000 | 0.996 | 0.996 | 0.996 | 1.000 |

\*The 9 misses are rows carried over from the previous page, labelled "(continued)": the book index supplies that town.
One capital/credit miss in 782 lines.

### Cost
(list prices of the API calls the reader made; table from `pilot_summary.py`)

| task | page sides | rows | towns | target towns (paper / ≤15 mi / ≤30 mi) | rows in target towns | USD | USD/side | USD/target town | USD/1k rows |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| p1910_IA_312_317 | 4 | 3029 | 148 | 82 (2 / 31 / 49) | 1826 | 2.04 | 0.51 | 0.025 | 0.68 |
| p1910_KS_336_345 | 4 | 3030 | 100 | 62 (2 / 20 / 40) | 1933 | 2.56 | 0.64 | 0.041 | 0.85 |
| p1890_0410 | 1 | 601 | 31 | 23 (1 / 13 / 9) | 503 | 0.31 | 0.31 | 0.013 | 0.51 |
| p1890_IA_457_ncol5 | 1 | 601 | 1 | 1 (0 / 1 / 0) | 601 | 0.45 | 0.45 | 0.445 | 0.74 |
| p1890_KS_480_509_ncol5 | 2 | 798 | 56 | 30 (1 / 13 / 16) | 595 | 0.61 | 0.30 | 0.020 | 0.76 |
| p1890_IA_424_457 | 2 | 1175 | 13 | 9 (2 / 3 / 4) | 1166 | 1.99 | 1.00 | 0.222 | 1.70 |
| p1890_KS_480_497_509 | 3 | 1503 | 84 | 45 (2 / 19 / 24) | 1127 | 1.54 | 0.51 | 0.034 | 1.03 |

The last two rows are the first 1890 runs, superseded: images 424/457 and 480/509 were cut into 6 columns (below).
"Target towns" counts only towns whose heading matched a GNIS place within 30 miles; per town, cost is driven by
city pages (Des Moines fills all of image 457). **Per 1,000 firm rows the reader costs $0.51–0.85; per page side
$0.30–0.45 (1890) and $0.51–0.64 (1910).** Total pilot: 17 page sides, 10,737 rows, $9.50 (including the superseded runs), plus $0.21 for the 1910 calibration.

- A 1910 page side holds ~750 firm lines and costs ~$0.51–0.64; an 1890 page ~600 lines and ~$0.31–0.50.
- Two 1890 pages were first cut into 6 columns (a column split between names and trades). That produced "empty firm
  name" lines and, on image 457, a failed first pass re-read crop by crop at four times the cost. Fixed: 1880–99 pages
  are cut into 5 columns (`--ncol 5`).

### The 1890 key
LoC did not scan the key (the title page says "and Key": it was a separate card). The Toronto copy on the Internet
Archive (`mercantileagenc1890dunr_0`, leaf n1) is half covered by a bookplate. Readable: capital codes AA A+ A B+ B C+ C
D E F G H K L M (**no D+ and no J**, unlike 1900–24), worth floors (D $40,000, E $20,000, H $2,000, K $1,000, L under
$1,000, M under $500) and the credits for L and M (3½, 4). The allowed credits for AA–K are copied from 1910 and marked
UNVERIFIED in `data/dun/keys_ratings.csv` (`k1890`). The codes as printed are what is stored; decoding can be redone.

## 4. Estimate and plan (step 4)

ESTIMATE

## Files
- Code: `scripts/dun_near/` (fetch_alto_lines, book_index, map_towns, estimate, crops_single, pilot_task.sh,
  pilot_summary, dun_prompt_pre1900.md), `scripts/dun_geo/town_index.py`; reader scripts copied from `claude/dun`
  into `scripts/dun/` (two small additions: `--extra-rules` in read_images.py, gold image and columns from params in
  score_gold.py).
- Data: `data/dun_near/` (paper towns, near towns, `book_index/` heading indexes, `town_pages.csv`),
  `output/dun_near/pilot/` (pilot rows, transcriptions, reader logs), `work/gold/dun_near_1890_{ia,ks}/`.
