# Reports whose columns are defined by a headnote (2026-12-09)

Question (owner): "Lexington Market." (Lexington, Mo., sn87052143 and sn93060412, 1876-1887) opens with
"In this report the wholesale prices are given in left hand column, and retail prices in right hand column. In
country produce, the figures on the left denote what the merchants are paying, and on the right the prices at
which they sell." Rows then carry two unlabelled figures. Are they captured correctly?

Readings checked: every `results/market_local/*/issue.json` on queue-state (72,479 first readings, 662,563 rows),
read-only. Side and level from `price_side.assign_report` via `commodities.iter_rows` on main 188db056d3.

## Lexington Market: mostly right

90 Lexington Market reports with the headnote (1876-05 to 1887-07, 4,805 rows). In 85 of them the reader split the
two columns into two rows with side buying (left) and selling (right), put a single figure on the side of the
column it is printed in (flour, salt, sugar, coffee only in the right column), and wrote the headnote's meaning in
the report `note`. `section` stays null: the headnote is not a column label, so rule 8 did not fire.
Example, 1880-03-27 (image checked): "Potatoes ... 50 60" became Potatoes 50 buying and Potatoes 60 selling;
"Choice butter 20 25" became 20 buying and 25 selling; Salt 2 20 selling.

price_side: column > everything, so left rows get buy / column / high / level farmgate, right rows get sell /
column / high / level empty (the headnote's "retail" is not seen: price_side does not read `note`).
Counts over the 90 reports: 2,212 buy (wheat 254, butter 174, hides 173, ham 158, corn 118 ...), 2,338 sell.

The "wholesale" twist barely bites here, because this paper prints groceries in the right column only:
- 3 store goods in the left column marked buying (Salt 1880-09-18, 1880-10-16; one lumber row): flagged
  store_good_buy, low confidence. Harmless.
- "City S. C. hams" (city sugar-cured hams, a packer's product): 70 left-column rows labelled buy / farmgate.
  The left figure is the wholesale price merchants pay a packer, not a farm price. These enter analysis_default
  as ham bought from farmers. This is the one real mislabel.

Failures (5 reports, 184 rows):
- 1876-05-27: the paper then printed the two columns as "10@20" (image checked: "Potatoes ... 10@20",
  "Butter ... 20@25"). The reader read them as ranges, side unspecified (34 rows, 21 of them pairs). The panel
  treats them as low-high ranges of one price. Wrong.
- 1885-04-18 (sn87052143) and 1887-06-18 (sn93060412): split into two rows but every side left unspecified,
  51 rows each. Dual goods become unknown, farm goods buy by default, so the right-column (retail) wheat, hides
  etc. are counted as buying.
- 1887-01-22: headnote hidden by a pasted scrap; 48 rows unspecified (pairs in printed order).

## How common

Reports whose printed note defines the columns (found from reader notes; readers' notes are the only place the
headnote survives, so a reader who ignored it is missed): 4 titles, 119 reports, 119 issues, 7,266 rows
(1.1% of rows, 0.16% of issues):

| paper | years | reports | rows | headnote |
|---|---|---|---|---|
| Lexington, Mo. (sn87052143, sn93060412) | 1876-1887 | 90 | 4,805 | left wholesale / merchants pay, right retail / sell |
| Wichita, Kan. (sn85032573) "Wholesale and Retail Prices Current" | 1873-1875 | 19 | 1,662 | first column by the package, last retail |
| Emporia, Kan. (sn82016419) "Wholesale & Retail Market Report" | 1871 | 10 | 799 | first column by the package (jobbing), last retail; Country Produce first = buying |

Wichita and Emporia: readers mostly split the columns and kept "by the package" / "retail" in section or set
side selling. Both columns are store prices, so buy/sell is not at stake except Emporia's Country Produce part,
which readers labelled buying/selling correctly. Losses: Emporia 1871-05-05 merged both columns into one
price_text "35 / 40" (34 rows; parse_price keeps the first figure only); Wichita 1875-01-07, -01-21, -02-04,
-06-17, 1874-01-29 kept most rows unspecified with no column word (about 230 rows: wholesale vs retail lost).

Possible merged columns without any headnote (price_text with two dollars-and-cents figures and no @ or dash,
"2 00 2 25"): 426 rows in 262 reports, 35 papers; with a wide gap ("8  10"): 102 rows, 21 reports, 13 papers;
with " / ": 70 rows, 12 reports, 4 papers. parse_price reads "2 00 2 25" as the range 2.00-2.25. Largest: Fair Play,
Ste. Genevieve, Mo. (sn87052181), whose "Markets. Corrected weekly by our city merchants" (1880-07-17, image
checked) has Lexington's exact layout (farm goods in two columns, flour, salt, lime, nails in the right one only)
but no headnote; readers call the pair low/high. Nothing printed says buying/selling, so these stay as they are.

## Smallest fix

1. Reader rule (work/types/market_local.md rule 8 and the same bullet in prefetch_zooms.py READER rules): "If a
   note under the heading says what the columns mean ('left-hand column wholesale, right retail; in country
   produce the left figures are what merchants pay'), give each column its own row with side buying / selling,
   and put the note's words for that row's column in `section` ('Country produce: merchants paying', 'Wholesale',
   'Retail'). Two figures joined by @ or / that the note says are two columns are two rows, not a range."
   With the words in section, price_side's existing cues do the rest: "merchants paying" -> buy farmgate;
   "Wholesale" on a store good -> sell wholesale; "Retail" -> sell retail.
2. price_side.py (optional, no re-read): a left-column buying row of a city-packed or store good ("City",
   "S. C.", "sugar cured" in commodity/grade, or good_class store) -> level wholesale and out of
   analysis_default (73 Lexington rows).

Re-reads needed: 5 issues where buy/sell is wrong or lost (Lexington 1876-05-27, 1885-04-18, 1887-01-22,
1887-06-18; Emporia 1871-05-05; 235 rows), plus about 6 Wichita/Emporia issues where only wholesale vs retail is
lost (optional). The other 108 issues are fine as read. Script and outputs: scratch folder `lexcheck`.
