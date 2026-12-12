---
license: cc0-1.0
language:
- en
pretty_name: R. G. Dun Reference Books, firm listings (January 1913 and January 1920)
size_categories:
- 1M<n<10M
---

# R. G. Dun Reference Books: firm listings, January 1913 and January 1920

A machine transcription of the firm listings of two editions of *The Mercantile Agency Reference Book* (R. G. Dun & Co.):
every firm with its town, state, line of trade and the two rating codes (estimated pecuniary strength and general credit).

| Edition | Scans (Library of Congress) | Tasks | Firm rows |
|---|---|---|---|
| January 1913 | `jan1913v179p1`, `jan1913v179p2` | 515 | 1,194,440 |
| January 1920 | `jan1920v207p1`, `jan1920v207p2` | 730 | 1,793,726 |

The page scans are the Library of Congress's microfilm of the Dun & Bradstreet reference books (`tile.loc.gov`,
collection `stbdandb`). The Library states that the contents of that collection are in the public domain and free to use
and reuse. This transcription is released under CC0.

**Nobody has proofread this data.** It was read by small fine-tuned vision models and assembled by rules. The measured
accuracy and the known faults are below; read them before using it.

## Layout

The layout follows the project's task queue on GitHub (`results/dun_refbook_pages/<task id>/`).

```
results/dun_refbook_pages/<task id>/
    rows.csv            one row per firm (the data)
    towns.csv           the towns of the task in reading order, with county, map grid, population, number of firms
    check_report.txt    what the row builder flagged (rating codes outside the key, empty names, ...)
    <loc>_<image>_<L|R>_c<1-5>_s<1-3>.txt    the text of each column strip as read, one line per printed entry
done/<task id>.json     one record per task: number of rows, how it was made, flagged errors
```

A task is two scan images, each a two-page spread. The task id names the Library of Congress volume and the first image:
`Djan1920v207p1_0089` is images 89 and 90 of `jan1920v207p1`. A strip file is one third of one column of one page:
`L`/`R` is the left or right page, `c` the column, `s` the segment from the top. In the strip files `T|` lines are
town headings (`T|NAME|county|map grid|population|banking note|other note`, or `T|NAME|||||cont` where a town runs
on), `F|` lines are firms (`F|margin symbol|firm|trade|capital code|credit code|note`), `S|` lines give the state,
and `X|` lines are notes from the pipeline.

A task with no firm listings (state map, bank directory, collection laws, title pages) has an empty `rows.csv`.
All 99 such tasks were looked at page by page and confirmed.

## `rows.csv`

| Column | Meaning |
|---|---|
| `edition_date`, `loc_id`, `image`, `side`, `column`, `segment`, `line` | where the firm is printed: edition, Library of Congress volume, scan image, page side, column, segment, and its number in the column |
| `state`, `town`, `county` | where the firm is listed. `county` is the county printed in the town's heading |
| `town_population_if_given`, `banking_note` | from the town's heading |
| `margin_trade_symbol` | the mark printed in the margin before the firm (it classifies the trade) |
| `firm_name`, `line_of_trade` | as printed, surname first |
| `capital_rating_code`, `credit_rating_code` | the two rating codes as printed; either can be empty |
| `divided_liability_d`, `worth_low_usd`, `worth_high_usd`, `credit_grade`, `key_id` | the codes decoded with the edition's key to ratings |
| `notes`, `check_flag` | text after the ratings; what the row builder flagged on this row |
| `state_source` | where `state` comes from: `running head` (the line printed above the columns of that page) |
| `town_source` | where `town` comes from: `read` (the heading above the firm, or the page's running head inside a large city) or `previous task` (the town running on from the page before) |
| `running_head` | the running head of the firm's page as it was read |

The first 24 columns are the project's own. The GitHub queue's files carry seven further columns from a second,
independent town reading (`town_index`, `county_index`, `town_source`, `town_pos`, `town_disagree`, `town_worker`,
`county_worker`) and a `town_index.csv` per task. **They are not here**, and `town_source` here means something else.
That second reading (tesseract and the Library of Congress OCR) was left out because, where it disagreed with the
readers, a check against the scans found the readers right on 33 of 36 rows. It can be computed for any page from the
public scans with `scripts/dun/town_index.py` in the project's GitHub repository.

Values of `town` that are not a town:

| Value | Meaning | Rows, 1913 | Rows, 1920 |
|---|---|---|---|
| `(city, heading not read)` | the firm is in a city's listing whose heading could not be read | 3,787 | 4,630 |
| `?` | under a town heading whose name could not be read | 400 | 553 |
| `(continued from previous task)` | at the top of a page, with the page before missing | 2 | 7 |
| `(no listings)` | a reader's note on a page without listings | 17 | 0 |

That is 0.35% of the rows of 1913 and 0.29% of the rows of 1920.

## How it was made

1. Each page is cut into fifteen strips (five columns, three segments).
2. Two small vision-language models, both fine-tuned on pages transcribed by Claude under the project's task guide
   (a GLM-OCR model and an OvisOCR model), read every strip. Their readings are merged line by line; where they
   differ, rules and the models' confidence pick one.
3. The running head of every page is read with the released GLM-OCR model. It gives the state, and on a page inside
   a large city the city.
4. Rules name the town of every firm: the last town heading above it; inside a city's band, the city. The rows are
   built with the project's `scripts/dun/build_rows.py`, which also decodes the rating codes.

The reading was done by rented GPU cards and a volunteer machine through a small coordinator (the `nd/` folder of the
project's repository); the rows were then built again from the stored readings with the final rules (packager 7, 12 December 2026).

## Accuracy

An independent check on 12 December 2026: 657 rows on 30 pages (15 per edition; 10 pages inside a city, 6 next to a
city's first or last page, 14 ordinary), each compared with the scan, field by field, by Claude Opus. The rows were the
top and bottom of every column, the rows either side of a change of town, and 8 at random per page, so towns were
tested harder than a random sample would.

| Field | Rows checked | Wrong |
|---|---|---|
| Capital rating code | 643 | 2 (0.3%) |
| Credit rating code | 643 | 3 (0.5%) |
| Line of trade | 643 | 6 (0.9%) |
| Firm name | 644 | 10 (1.6%) |
| Town | 618 that could be judged | 15 another town (2.4%), 7 misspelt (1.1%) |

Eight of the fifteen wrong towns were on one page, where a city's listing begins partway down; the rule at fault was
corrected afterwards and that page is now right, but the check was not repeated. Each page was checked once.

## Known faults

- **Towns at the edge of a city.** On the page where a large city's listing begins or ends, the first or last firm of
  the city in a column can be given to the small town next to it, and occasionally a larger part of the page is wrong.
- **Misspelt towns.** A town's name is what the readers made of its heading (`EPHRASTON` for Ephrata). About 1% of rows.
  Nothing corrects spelling. `towns.csv` helps: a misspelt town is one name with its county and map grid.
- **Unknown towns**: see the table above.
- **Lines that are not firms.** A few lines of other matter (a county list, a note) are in the rows as firms, a handful
  on the pages concerned. Rows the readers wrote on pages between two states (maps, bank directories) were taken out.
- **Flagged rows.** `check_report.txt` lists 3,141 flags for 1913 and 19,348 for 1920, mostly rating codes outside
  the edition's key. They were not looked into; the field accuracy above suggests most are not misreadings.
- **Margin symbols** were not part of the check.
- **One blank scan**: image 463 of `jan1920v207p1` is a grey frame in the reduced copy that was looked at.
- Three pages that an earlier run had skipped (the last page of New York in both editions and Hawaii in 1920) were read
  again with a corrected page cutter on 12 December 2026.
- The 1905 and 1910 editions, read in part by the same pipeline, are not included.

## Source and contact

Scans: Library of Congress, Dun & Bradstreet reference book collection. Transcription: made with the small-model pipeline
of the project this dataset belongs to (its `nd/` and `scripts/smallmodel/` folders). Per-task records are signed `ttmx`.
