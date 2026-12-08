# Gold set: Dun Reference Book, July 1890, Iowa, scan 0410 (left page), columns 1-2

Source crops: `test1890c/00078734103_0410_L_c{1,2}_s{1,2,3}.jpg` (Library of Congress, public domain).
The `pilot/` directory was not opened.

## Method
1. Viewed each of the six crops at full resolution.
2. For every block of about 10 lines, cropped and upscaled 2x with PIL (Lanczos) into `zoom/` and checked
   each firm name, line of trade, capital code and credit code character by character. Doubtful glyphs were
   re-cropped at 4x-8x (`zoom/palner8.png`, `zoom/hoglaud4x.png`, `zoom/rowe_sanders*.png`, `zoom/cole.png`, ...).
3. Segment overlaps were removed by hand (each entry appears once); continuation lines were folded into their entry.
4. Codes were checked against the allowed sets in `src/build.py` (capital AA A+ A B+ B C+ C D E F G H K L M;
   credit A1 1 1½ 2 2½ 3 3½ 4).

## Counts
- Column 1: 107 rows (towns: continued-from-previous-page block, ARCHER, ARGYLE, ARION, ARMOUR, ARMSTRONG,
  ARTHUR, ASH GROVE, ASHTON, ASPINWALL, ASTOR, ATALISSA, ATKINS, ATLANTIC start)
- Column 2: 135 rows, all ATLANTIC (no new heading in column 2)
- Total: 242 rows; 13 town headings in `towns.csv`.

## Conventions
- `line_of_trade` keeps the printed trailing period ("Grain.", "G. S.") and joins wrapped lines with a space.
- "Rated in X" (rating taken from another town) is put in `note`, not in `line_of_trade`; when that phrase stands
  where a trade would be, `line_of_trade` is blank (e.g. Bowman S. H. Lumber Co, Green Bay Lumber Co,
  Shaver & Dows Cheese Co, Bostedo Package & Cash Carrier Co). The codes printed on that line are recorded.
- Cross-references "(See ...)" printed where the trade would be go in `note` with blank codes.
- `divided_liability_d` is False for every row: no italic (d) occurs in these two columns.
- Margin trade symbols are not transcribed.
- Firm-name trailing punctuation before the dot leader is dropped ("Atlantic Supply Co. (Copartnership)," -> no comma).

## Layout notes
- The "strip" at the left edge of the column-2 crops is just the right edge of column 1 (it even shows the word
  "or" from "Keokuk or"); its figures match column 1's credit codes line for line. Likewise the right edge of the
  column-2 crops shows column-3 margin symbols. No separate repeated-credit strip with differing values was found,
  so no strip notes were needed.
- ARION heading has no grid reference and an extra italic line "(See Lydia P. O.)".
- The last line of column 2 (Webber L. A) sits below the end of the column's vertical rule.

## Uncertain lines (all legible; flagged for print defects or odd spellings)
1. c1 ARTHUR "Hoglaud John & Son": printed "Hoglaud" (likely a misprint of Hoglund); transcribed as printed.
2. c1 ASTOR "Palner & Gregg": letters read P-a-l-n-e-r at 8x; could be a damaged "Palmer".
3. c1 ASTOR Crawford Wm. F. & Co credit "1½": the fraction is ink-smudged, but 1½ is clear enough.
4. c1 ATALISSA Rowe & Co credit "3": figure smudged/bold; read as 3.
5. c1 ATALISSA Sanders Elias credit "3½": the leading digit is blotted; read as 3 (not 2).
6. c1 ATALISSA Hyatt J capital "M": blotted heavy glyph; read as M.
7. c2 Bilderbach & Chase trade: printed "At antic Democrat." (broken l); transcribed "Atlantic Democrat." in quotes.
8. c2 "Bostedo Co operative Store Co": no hyphen visible between Co and operative; transcribed as printed.
9. c2 "Cole F. B": the B is broken (looks a little like R); read as B.
10. c2 "Burnea Joseph & Son", "Lang & Hennishiedt", "Southwich Bros", "Neetham Hans" (c1), "Offineer F. M" (c1):
    unusual spellings, clearly printed as given.
No characters were unreadable, so no "?" was needed.
