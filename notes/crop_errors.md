# Are reader "errors" caused by bad crops? (2026-12-09, claude/hand-grade)

The owner graded e160, e161 and e163 (Alma 1889) as "can't read: bad crop" and could not at first find e118's coal
row (Emporia 1885). This note checks every missed-row and digit item of the hand-grade set against the zooms the
production reader got. Code: `scripts/experiments/hand_grade_crops.py` (`items`, `survey`); per item:
`output/hand_grade/crops.csv`.

## 1. Is the gold row inside the reader's crops?

Method:
- Zooms are `prefetch_zooms.plan` at production settings, from the issue's stored regions.json. The page's zooms
  are the same plan, re-fetched.
- The row's position is the LoC OCR line matched to its words and digits (found for 145 of 250 items). Without a
  line, the gold report's box is used.
- Classes: (a) inside a crop; (b) the line is cut at a crop edge; (c) outside every crop; (d) no line, and the
  report box is only partly inside.
- "Per run" weights each item by runs/5 × sample weight, so it is in rows per production run.

| items | n | a inside | b cut at edge | c outside | d unknown |
|---|---|---|---|---|---|
| missed rows (112) | unweighted | 73 | 11 | 10 | 18 |
| | per run (of 62.6) | 44.0 | 4.4 | 6.2 | 7.9 |
| digits wrong (78) | unweighted | 71 | 3 | 0 | 4 |
| | per run (of 36.8) | 34.2 | 1.2 | 0 | 1.4 |

Every b, c and d missed row comes from four of the 80 issues. All are crop failures:

| issue | missed per run | digits per run | what happened |
|---|---|---|---|
| Alma 1889 (sn85038709) p5 | 9.6 (24 items) | 2.0 (5 items) | the crop is too narrow: the price column is cut on the right |
| Napoleon 1884 (sn84028296) p5 | 4.4 (8) | - | a second report (Meat Market) lies below the crop |
| Wichita 1905 (sn84029853) p7 | 3.6 (6) | - | the local block lies just below the crop |
| sn85038158 1883 p1 | 1.0 (1) | - | the row sits on the bottom edge of the last zoom |

- **Crop-caused missed rows: about 18.6 per run of 62.6 (30%).** Unweighted, 39 of 112. Without Alma it is 9 per run
  (14%).
- Crop-caused digit errors: about 2 per run of 36.8 (Alma: prices truncated at the right edge, e.g. "1 1[0]@1 25"
  read as "1 10").
- Together that is about 20 rows per run, so about **1.0 point** of the 5.0-point gap to 100%.
- The other 70% of missed rows lie inside the crop: format slips, skipped lines and label mismatches.

**e118 (coal, Emporia 1885) is not a crop failure.** The owner later found the row, so the saved grade (reader
missed a real row) stands.
- The row sits well inside the zoom, about two-thirds of the way down a 1,500 px tall image.
- It is in a small two-column sub-block under "COAL" (Osage Shaft / McAlister / Rich Hill on the left, Weir City /
  Anthracite on the right).
- The OCR line could not be matched, so the page opened at the top of the crop, and the label is "McAlister", not
  "coal".
- The page now scrolls to the report box when no line is found.

## 2. Why the crops went wrong

All three main failures have one cause. The pre-located OCR region (regions.json, from bulk_prelocate/loc_prep)
covers only **part** of the report, and the fixed padding does not reach the rest:
- **Alma:** the region is the heading block only ("ALMA MARKETS", box 0.069-0.157 × 0.01-0.099, height 0.089).
  - The table's OCR is garbled, so it is not part of the region.
  - PAD_X 0.01 gives a zoom 0.108 wide; the report is 0.15 wide (0.04-0.19).
  - PAD_Y 0.10 stops at 0.199, against a report bottom of 0.20.
- **Wichita 1905:** the region is the "LATE MARKET REPORT" wire block (0.02-0.153). The local "Wichita Live Stock"
  block below it (0.26-0.29) is 0.04 past the padded zoom (0.253).
- **Napoleon 1884:** the region covers the first report (to 0.265). The second report runs to 0.43; the zoom stops
  at 0.365.

**MORE / enlarge.** These fixed it only sometimes, so the same issue fails in some runs and not others:
- **Alma:** an enlargement fired in all 5 runs.
  - In runs 1, 2 and 4 the re-read had every row.
  - In runs 3 and 5 the final reply still said "MORE 3 right … cut off at the right edge". Only one enlargement round
    is allowed, so those rows were lost.
- **Napoleon:** an enlargement fired in every run that missed rows, and still lost rows in some. The test notes show
  a separate field-alignment slip on this issue too.
- **Wichita:** no run asked for more (0 of 3 missing runs). The crop ends at a clean break, so the reader cannot
  know the local block exists.

**The two stored (gold) readings** were made by the Opus agent-lane reader (pre-Sonnet, 50d898f). It fetches its own
zooms and tiles, so it saw the whole column. That is why gold has these rows and the single shot does not. Their
crops are not stored. The readings only carry report boxes, which match the full report.

## 3. Does the grading page show the reader's crop?

- **Yes:** the page shows the same zooms (same plan, re-fetched at 0.75 and re-encoded to at most 1,400 px).
  - It shows only the zooms on the report's page that overlap the report box.
  - It shows the **first** crops, before any MORE enlargement. In runs 1, 2 and 4, Alma's reader saw a wider,
    enlarged zoom that the page does not show.
- **So "bad crop" is real.** For Alma, the page also understates what the reader had in its good runs.
- **New W key / "Whole page" button:**
  - It shows the full page (LoC, 2000 px long side, JPEG) with the pink report box, the yellow line and the reader's
    crops outlined in blue.
  - Z switches between the native-size view and fitting the whole page.
- The artifact was republished at the same URL. The 16 grades saved so far are untouched, and the page stays
  blinded.

## 4. Recommended fix (not applied; pipeline code unchanged)

1. **A minimum zoom size around each region, in `prefetch_zooms.plan`:**
   - Widen a region narrower than **0.17** page to 0.17, about its centre.
   - Extend it down so the zoom reaches at least **0.40** below the region's top.
   - On the four failing issues this makes the report boxes 100% inside, against 70%, 20% and 0% now (the last one
     was already inside).
   - Zoom area on the 80 gold issues: 0.172 → 0.210 page per issue (+22%).
   - Images are about 4,200 of the 5,900 uncached input tokens (cost-lever test: 0.6 scale saved about 1,500). So
     this adds about 900 input tokens: about +$0.003 per issue, +9% of $0.029. Output tokens may also change.
   - Height alone fixes Napoleon and Wichita (+13% area); width alone fixes Alma (+6%).
2. **One more MORE round:** allow it when the re-read still says a report is cut off (Alma runs 3 and 5).
3. **Treat heading-only regions as headings:** a short region whose OCR hint is mostly a heading should get the
   larger zoom, as in item 1.
4. **Test before adopting,** like the cost-lever gate: 80 issues, 2-3 runs. Expected gain: up to about 1 point
   (about 20 rows per run).

**How many already-read issues are affected?**
- The single shot has read **10,242** issues (8,258 Sonnet first readings, 548 Codex single shot, 1,437 rescue
  re-reads); **7,418** of them have a local report.
- **Survey:** in 2,293 Opus-era first readings with local reports, 11.5% of local reports (12.7% of issues) lie less
  than 90% inside the production zooms. 82 reports lie wholly outside: region-location misses, not padding.
  - With the fix (both): 7.3% of reports and 8.2% of issues; zoom area +54% in that set.
- **On the 80-issue gold set:** 5 of 100 local reports, in 5 issues; 4 issues actually lost rows.
- **Estimate:** about **5-13% of the 7,418 issues, i.e. roughly 370-940 issues**, have a local report partly
  outside the reader's crops.
  - 3,241 of them (44%) have a report box touching a zoom edge. That is an upper-bound signal, since most reports
    simply fill their crop.
- Re-reading only those issues with the larger zooms would be the cheap repair: about $0.03 per issue, so roughly
  $10-30.
