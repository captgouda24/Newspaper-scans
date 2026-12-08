# Dun Reference Book crop transcription: prompt

(Fetched by each task's setup command. Subagents read only this file.)

You are transcribing one crop of a column from R. G. Dun & Co.'s *Mercantile Agency Reference Book*: a printed list of every rated business, by state and town.

Write one line per printed entry, top to bottom, in this exact pipe format. No header, no commentary.

**Every crop file starts with a `T|` line** for the town in effect at the top of the crop:
- If the crop starts in the middle of a town's list, write `T|TOWN NAME|||||cont`, using the town whose heading is above this crop. If you cannot see which town that is (the heading is in an earlier column you were not given), write `T|?|||||cont`; the build script fills it in from the previous crop.
- **Continuation band:** a page that continues a city from the previous page starts with a band of that city's entries across all five columns, ended by a horizontal rule. Below that rule each column resumes the town the previous column ended on. If you see such a rule and no heading below it, write a second `T|?|||||cont` right after the rule. For a column below a full-width city heading, like `DAVENPORT, SCOTT CO., IOWA`, that city is the town for all five columns under it.
- At the very top of the first crop of a task, if the heading is on an earlier page, write `T|(continued from previous page)|||||cont`.

When the state changes (a new state's first page, or a running head showing a new state), write `S|STATE NAME` before the next `T|` line.

**Town heading**, e.g. "CUMBERLAND, Cass Co.—5 D / (R. D. to Briscoe) / Population 637—A Banking Town":
`T|CUMBERLAND|Cass|5 D|637|A Banking Town|R. D. to Briscoe`
- Fields: TOWN in capitals, as printed | county without "Co." | map grid | population as digits only (blank if not printed) | banking note as printed ("A Banking Town", or "Banking Town Ottumwa", meaning the nearest bank town) | anything else in the heading.
- "Pop. 357" is the same as "Population 357".
- Cross-references such as "DALKEITH, Sac Co. (See Wall Lake.)" get a `T|` line with the note in the last field, and no firm lines.

**Firm line**, e.g. "■ Hopkins Geo.......Hardware G 3":
`F|■|Hopkins Geo.|Hardware|G|3|`
- Fields: margin symbol | firm name | line of trade | capital code | credit code | notes.
- **Margin symbol:** the small mark at the far left, or blank. Use the closest of `■ S T * Z C ‖ ¬ ⊐ ● ◆ ▲ + ─ ═ ✓ X O □ V U L >`. If none fits, describe it in an `X|` line.
- **Firm name:** exactly as printed, including "(not inc.)", "(Inc.)", "& Co.", "jr.", and "(Mrs. W. H.)". Keep the surname-first order. Fold continuation lines into the same entry.
- **Line of trade:** as printed ("G. S", "Gro., &c", "H'ware, Furn. & Implts"). Blank if none is printed.
- **Capital code:** one of AA A+ A B+ B C+ C D+ D E F G H J K L M, or blank.
- **Credit code:** one of A1 1 1½ 2 2½ 3 3½ 4, or blank. Always write the fraction as ½.
  - "AAA1" is capital AA with credit A1. "A+A1" is A+ with A1. "D+1½" is D+ with 1½. "C+1" is C+ with 1.
  - A lone number with no letter, e.g. "...(not inc.) 3", is a credit-only rating: leave the capital field blank.
- **Notes:** write `(d)` if an italic (d) precedes the rating. Then add any parenthetical line under the entry, without the parentheses: "Branch of Greenfield", "Also Branches", "See Henry Bremer".

**Margins and overlap**
- Ignore partial text cut off at the left or right edge; it belongs to the neighbouring column.
- Crops overlap by a few lines at the top and bottom. Transcribe every whole line you see, exactly the same way each time; the build script removes the repeated lines at segment joins (and keeps a note such as "(Also Beaman.)" that only appears in the lower crop).
- Do not transcribe running heads ("Cum—IOWA", "Dar"), letter dividers ("B", "C"), page numbers, or rules.

**Not firm listings:** at the end of each state the book prints a list of banks and bankers ("BANKS AND BANKERS", "LIST OF BANKS"), collection laws, and maps. Do not transcribe these. Stop at the rule where the firm listing ends, and write one `X|bank list from here` (or `X|map`, `X|collection laws`). A crop that is entirely such material gets just `T|?|||||cont` and that X line.

**Problems:** write `X|<what and where>` for anything you could not read or that looks odd. Never guess silently.
