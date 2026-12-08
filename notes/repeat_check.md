# Repeat check: is this week's market report a reprint of last week's? (2026-12-08)

`scripts/markets/repeat_check.py`. It shows a vision model two printings of a paper's local market report side by
side and asks only whether every price is identical, and if not, which prices changed. It is a cheap way to
sample more often (biweekly or weekly) without re-reading reprinted lists. It is not in the queue or feeder yet.

## Why
- About 60% of a local report's prices are unchanged from one week to the next, and about a third of reports are
  reprinted essentially unchanged (`output/cost_tests/repeat_reports.json`).
- OCR text cannot tell the two cases apart. On truth pairs, the share of numbers two OCR texts share does not
  track the true unchanged share (`output/cost_tests/ocr_ideas.md`, #3).

## What was tested (pairs 1-14 days apart, same paper, both issues read by the production readers)
1. **Pixel comparison** (SIFT registration of the two report blocks, then word-by-word matching on ink maps; code
   and data on branch `claude/local-llm-markets`, `scripts/markets/local_llm/samecheck.py`).
   - It recognises identical standing type well: every word matched, even with the block moved, scanned at another
     resolution, or inked lighter or heavier.
   - It is **not reliable enough to skip a read**. One-digit changes in small type pass as identical: wheat
     $1.50 → $1.40, corn 56 → 50, and corn 38c → 26c set inline in a paragraph. Of the pairs it called
     "reprinted", about 1 in 5 had a changed price.
2. **Pairwise vision check** (this tool; Qwen4-35B-A3B through OpenRouter, one request per pair, both crops at
   native resolution, long side ≤ 1600 px).
   - **Hand-checked pairs: 11 of 11 right**, judged against the images by eye. 6 were reprints and 5 had 1–9
     changed prices.
   - Every changed price was named correctly. Examples: Woodsfield 1870 (Beans 1 75 → 1.25, Eggs 15 → 12, Dried
     Peaches 2.50 → 2 00, Onions 75 → 50, Potatoes 50 → 40, Lard 18 → 15, Soap 8 → 6); "Market Quotations"
     1885–86 (Corn 38c → 26c, Hogs $3.70 → $3.75); Clio 1907 (identical).
   - Twice it was right where the first hand label was wrong: Ashtabula 1880 eggs .15 → .13, and Somerset 1876,
     which really is identical.
   - About **$0.0005 a pair**, a few seconds each.
   - **All 72 report pairs** (no hand labels): 24 called identical (33%, as the repeat_reports estimate), 48
     changed, every reply parsed, $0.05 in total. Two cases where it said "identical" but the pixel method flagged
     many words were checked by eye. Fremont 1870 really is identical. Wichita 1884 cannot be checked by eye: one
     print is over-inked and the other faint.

## Two printings are also a free accuracy check
On a pair the model calls identical, the two transcriptions of the report should match. In the test data they often
did not: on a 3-day Beatrice, Nebraska pair (identical type, 302 words), the two production readings agreed on only 54% of
prices. Comparing the two readings of every identical pair is an audit of the readers, at no reading cost.

## How it would be used (not wired in yet)
- **Biweekly or weekly layer:** for the issue after one already read, crop the report at the same heading,
  run the repeat check, then:
  - identical: copy the previous rows, flagged `reprint_of: <issue>`, with no reading cost;
  - changed: read the whole report as now, or only the lines the check names.
- **Staleness:** a run of identical printings marks a list that was not really "corrected weekly". Analysis can
  weight or drop those prices.
- The model judges prices only, not the date line, so a reprint with a new date still counts as identical.

## Limits
- Small test: 11 hand-checked pairs, plus the all-pairs run above without hand labels.
- The tool needs both reports already located (a transcribed bbox, or a screen region on the later issue).
- One model and one prompt. Before it replaces any reading, a larger hand-checked sample (about 100 pairs) should
  confirm a false-"identical" rate well under 1%.
