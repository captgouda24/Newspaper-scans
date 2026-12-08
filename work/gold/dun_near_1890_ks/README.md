# Gold set: Dun Reference Book, July 1890, KANSAS, scan 497, columns 3 and 4

Source: LoC image 00078734103:0497 (public domain), left page. The answer key was made only from the crops
`pilot/p1890_KS_480_497_509/crops/00078734103_0497_L_c{3,4}_s{1,2,3}.jpg`. I also looked at `c2_s3` to find the town
in effect. No reader output (.txt, rows.csv or read/) was opened.

## Method
- I viewed each full segment first. Then I zoomed every block of about 10 lines at 2x with PIL (`zoom/c3s*_N.png`, `zoom/c4s*_N.png`).
  I checked firm name, line of trade, capital code and credit code character by character, and zoomed doubtful
  characters at 4 to 8x (`zoom/*_r.png`, `*_chk*.png`, `*statler8.png`, and others).
- Segments overlap vertically by about 139 px, and each entry is entered once. Text cut at the left or right edge from
  columns 2 and 5 is ignored. Continuation lines are folded into their entry: trade continuations go into
  line_of_trade, and parenthetical and "See ..." lines go into note.
- Credit-only ratings (a lone number) have a blank capital. No italic (d) appears anywhere in these two columns, so
  divided_liability_d is False on every row.
- Misprints and broken type are kept as printed: "Grc." (Straub) and "Co operative" (Osage County). Where a broken "r"
  makes a letter look like "ı" or "1" (Poıter, G1o., Cigaıs, Eckaıt), the intended letter is written and the break is
  recorded in note.

## Counts
- Column 3: 134 rows. 47 are at the top under "(continued)" (Rohrbaugh to Wright J. H). The rest fall under
  OTTERBOURNE 2, OTTO 5, OTTUMWA 7, OVERBROOK 19, OXFORD 43 and OZAWKIE 11.
- Column 4: 126 rows. OZRO 1, PADONIA 4, PAGE 1, PAGETON 1, PAINTER 1, PALACKY 1, PALATINE 1, PALCO 4,
  PALERMO 1, PALMER 18, PAOLA 93.
- towns.csv: 18 towns (every heading that appears in columns 3 and 4).

## Town at top of column 3
The column 2 heading is not visible in c2_s3, so the rows are labelled "(continued)" as instructed. The firms in
c2_s3 ("Ottawa Steam Laundry", "Ottawa Water Works", "Queen City Herald") show that the town is almost certainly
**OTTAWA, Franklin Co.**

## Uncertain or odd lines
- OZAWKIE, Statler & Co, Drugs. K 3½: ink smear over the credit. The "3" is doubled or blurred and the ½ is clear.
- OZAWKIE, Wieland Thomas, Furn'g & B. & S. M: the bottom line is smudged but readable.
- OZAWKIE, Metzger A, J: printed with a comma.
- PAOLA, Rainey Thos. W, B. & S. & D. G. K 3½: the bottom line is smudged but readable.
- PAOLA, Davis S. W, F 3½: an unusual pairing, confirmed at 6x.
- OXFORD, Ford J. E: dotted leader only, with no trade and no rating.
- OZRO, "Vandruff ——": the given name is printed as a dash.
- PAOLA, "Miami County Republican": the name is printed in quotation marks. No trade; see W. D. Greason.
- PAOLA, Paola Supply House: the line reads "A. K. Sellers, Manager." and it is put in note with no trade. Paola Glass Co,
  Paola Water Co. (Inc.) and Bank of Overbrook have ratings but no trade.
- No character was unreadable, so no "?" is used.

Note (2026-12-08): the 47 rows at the top of column 3 are labelled OTTAWA here (from firm names such as "Ottawa Steam Laundry" and the alphabetical order before OTTERBOURNE); the hand-checker wrote "(continued)".
