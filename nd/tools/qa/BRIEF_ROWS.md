# Check rows of a transcription against one page of the R. G. Dun Reference Book

A program transcribed this page. For each row in your rows file, look at the page and say, field by field, whether
the transcription matches what is printed.

## The page
- Your rows file names a folder of crop images of ONE printed page: five columns (c1 to c5, left to right), each cut
  into three segments (s1 top, s2 middle, s3 bottom). File name: `<prefix>_c<column>_s<segment>.jpg`. View them with
  the Read tool. They are local files; do not download anything.
- The line of large type at the very top of the page (in the s1 crops) is the running head. It names the state
  ("Cha Che--ILLINOIS") or, on a page that lies inside a large city, the city ("CHICAGO, ILL.--Joh Kah").
- Each firm is one entry: an optional small trade symbol at the left margin, the firm name (surname first), a row of
  dots, the line of trade, and at the right edge the ratings: a capital code (letters such as AA, A+, A, B+, B, C+, C,
  D+, D, E, F, G, H, J, K, L, M, or nothing) and a credit code (A1, 1, 1½, 2, 2½, 3, 3½, 4, or nothing). An entry can
  run over two or three printed lines. Either rating can be absent.
- A town starts with a heading in bold capitals ("CUMBERLAND, Cass Co.--5 D"), usually followed by a population line.
  The firms below it, in alphabetical order, belong to it until the next heading; a town's firms can run on into the
  next column with no new heading.
- A large city is different: a heading across the whole page width, then its firms in a band of all five columns,
  closed by a horizontal rule across the page. A city can run over many pages; on a page wholly inside a city there is
  no town heading at all and the running head names the city. A city's last page has the end of its list (names late
  in the alphabet) across the top of the columns, then a rule, then small towns below. Its first page has small towns
  at the top, then the full-width heading, then the city's first firms below it in every column.

## What to check for each row
Find the firm in the crop for its column and segment (look in the neighbouring segment if it sits at a cut). Then:
- **town**: is `town` the town or city this firm is listed under? Work it out from the headings, rules and bands above
  it and from the running head. A spelling that differs from the print by one or two letters is `wrong-spelling`; a
  different town is `wrong`. If the town's heading is not on this page and the running head does not settle it,
  answer `cannot tell`. If `town` is a placeholder such as "(continued from previous task)" or "(city, heading not
  read)", answer `not given`.
- **firm**: is `firm` the firm name as printed? Ignore differences in spacing and in full stops; a wrong, missing or
  extra letter or word is `wrong`.
- **trade**: is `trade` the line of trade as printed (same tolerance)? An empty `trade` is right only if none is printed.
- **capital** and **credit**: exactly the printed codes; empty is right only if nothing is printed there.
- If the row is not a firm entry at all (a line of a county list, a heading, a note), answer `not a firm` for firm.
- If you cannot find the firm on the page, say `not found` for firm and leave the rest as `-`.

## Answer
Exactly one line per row, nothing else:
`<n> | town: <right|wrong|wrong-spelling|cannot tell|not given> | firm: <right|wrong|not a firm|not found> | trade: <right|wrong|-> | capital: <right|wrong|-> | credit: <right|wrong|-> | <what is printed, only for the fields you marked wrong>`
Do not write or edit any file and do not start subagents.
