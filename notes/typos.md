# Typos in market prices: reader and printer errors (2026-12-09)

Branch `claude/analysis-panel`. Data: first readings in `output/analysis_panel/rows.parquet` (queue-state `d9b77572`)
and their check (_R) readings. Outputs and scripts: `output/analysis_panel/typos/` (`tables.out` has every table).
Question (owner): how common are plain typos that the band check (factor ~2 of a reference) cannot catch, above all
**printer errors** (the figure set wrong in the paper, read correctly), e.g. "50" set as "05"?

## Short answer
- **Printer errors are rare**: about 0.1% of testable quotes, mostly worn or wrong type (3/8, 6/9), not transpositions.
- **The leading-zero rule does not work as a flag**: of 3,785 leading-zero tokens (3,331 rows, 89 papers) only ~4-5
  look like misprints. "05", "08" is how these papers set single-digit cents to line up a column.
- **Reader typos are commoner than printer errors**: about 0.8% of rows carry a one-digit reader typo (a lower bound),
  mostly from the GPT-6.1 Sol lane (~1.8% per reading) vs Claude (~0.35%).
- The band check misses ~95% of one-digit errors (only 4.8% are off by more than 2x; median |log| difference 0.118).

## A. Double readings (reader errors)
First and check readings matched one-to-one within issue in stages (place+commodity+grade+occurrence, then
commodity+grade, then joined label): 34,882 pairs, 87% of first-reading rows of double-read issues.

| identical | same digits, other format | one has '?' | fraction only | one digit | two digits | digit dropped/added | range end missing | other |
|---|---|---|---|---|---|---|---|---|
| 84.3 | 9.5 | 3.2 | 0.39 | **1.71** | 0.24 | 0.09 | 0.29 | 0.34 |

(% of pairs.) One-digit disagreement by first reader: Claude 0.69% (e ~ 0.35% per reading), GPT-6.1 Sol 2.15%
(~1.8%), Gemini 0.25%, Terra 1.0%. Panel-weighted (66.5% Claude, 31.6% Sol) ~0.8% of rows. Correlated errors make
this a lower bound. By decade 1870s 1.97 ... 1910s 0.77 (later decades mostly Claude). Confused digits: 5/6, 2/3,
0/5, 3/8, 3/5, 6/8, 5/8, 8/9. One adjacent transposition between readers in 34,882 pairs. No ground truth: only 4
image-checked rows have a check pair; ~100 of the 595 one-digit pairs need an image check to say which reader errs.

## B. Spikes in a paper's own series
A quote >20% from both neighbours (each within 42 days), same direction, neighbours within 5% of each other:
1,372 of 158,788 eligible quotes (0.86%); cattle 2.6%, potatoes and eggs 1.6%, wheat 0.28%, hogs 0.24%. Flag rate
9.5% where the check reading disagrees on digits vs 0.66% where it agrees, but it catches only ~10% of reader
disagreements.

## D. Printer errors
**D1 leading zero.** Tokens with a leading zero in a whole-number position, excluding "1 05", "1.05", ".05", all-zero
tokens (`missing_print`) and "4 90@05" abbreviations. Swapping the first two digits ("05" -> "50"):

| test | testable | printed fits | swapped fits | swapped fits, printed not |
|---|---|---|---|---|
| series neighbours (20%) | 2,760 | 90.6% | 0.5% | 5 |
| same-issue other grades (1.5x) | 1,737 | 65.4% | 0.9% | 12 |
| band (in scope) | 2,735 | 92.3% | 1.7% | 11 |

Overall the swap wins 13 times (0.4%), printed wins 2,806, both 16, neither 527, untestable 423. Real misprints among
the 13: ~4-5 (Watertown Leader 1911-01-13 wheat "09c", neighbours 88c; Mexico Weekly Ledger 1910-08-11 oats "[0]3",
neighbours 32c; Highland Weekly News 1875-10-28 starch "8a 01", neighbours 9c; Lexington Intelligencer 1887-01-22
feathers "0[5]", neighbours 50c). 62% of leading zeros come from 10 papers.

**D2/D3 compositor errors on spikes** (1,539 spikes; "explained" = within 5% of both neighbours after the change):

| change | spikes explained | hits per 100 alternatives |
|---|---|---|
| any one-digit change (chance) | 58% | 2.27 |
| adjacent transposition | 46 | 3.33 |
| 3<->8 | 89 | **15.6** |
| 6<->9 | 17 | 6.5 |
| 1<->7 | 12 | 1.5 |
| doubled digit | 45 | 1.0 |
| dropped digit | 58 | 1.7 |

Transpositions are barely above chance; 3/8 and 6/9 are real (7x and 3x chance). In 12 of 29 such spikes with a check
reading, the check reader read the same text, so the error is in the print (worn type) or a shared misread.

**D4 reprints.** 28 genuine reprint issue pairs (different papers, same place, within 3 days, >=80% rows identical;
374 rows): 235 identical, 119 format, 8 fraction, 7 one-digit, no transpositions, no leading-zero differences. Same
place x date x product x grade across papers otherwise (281 cells) is mostly Wichita futures tables printing
different days' boards: not evidence of errors.

## Recommended flag (flag only, no repair)
Flag a quote when it is a B spike, a 3<->8, 6<->9, adjacent-transposition or leading-zero swap brings it within 5% of
both neighbours, and no check reading disagrees (if one does, prefer the check or image-check it). ~120 quotes
(~0.1%). For more recall, flag every B spike (0.86%) and run robustness checks without them.
