# Buying prices vs selling prices in the market reports (2026-12-09)

Owner: "we need to take this seriously". A country market report mixes two prices:
- **buy**: what dealers, elevators, stock buyers and grocers PAID farmers ("Prices paid to farmers", "We pay",
  "Buying prices for country produce", "Dealers are buying at these prices");
- **sell**: what stores CHARGED ("Retail prices", "Selling", "Grocery market", coffee, sugar, salt, kerosene; retail
  butter, eggs, flour, meat).

Pass-through from Chicago, trade costs and margins of farm goods need the buy side. The sell side measures store
markups. Both are kept, labelled. Code: `scripts/markets/price_side.py`. Outputs: `output/price_side/`. Data: all
54,046 results in `results/market_local` on `queue-state` (2026-12-09 02:45 UTC): 16,737 reports with rows in 12,767
issues, 353,855 first-reading rows.

## 1. How often the print says which side

Per report (`cue_coverage.csv`; `cue_phrases.csv` lists the phrases):

| | reports | any explicit cue | heading/source buy | heading sell / wholesale | section buy | section sell / wholesale | reader's column buy | column sell | two sides in one report | rows under any cue |
|---|---|---|---|---|---|---|---|---|---|---|
| all | 16,737 | **33.4%** | 6.6 | 3.6 / 2.0 | 6.7 | 8.6 / 1.7 | 23.3 | 17.2 | 11.2 | **46.3%** |
| 1870s | 4,020 | 35.4 | 3.5 | 7.7 / 2.7 | 5.2 | 8.0 / 1.7 | 19.7 | 22.0 | 13.4 | 49.1 |
| 1880s | 3,223 | 29.4 | 2.6 | 4.9 / 2.1 | 5.1 | 5.5 / 1.4 | 17.6 | 20.0 | 11.9 | 44.0 |
| 1890s | 2,777 | 25.7 | 7.8 | 0.4 / 1.8 | 5.8 | 8.2 / 0.8 | 20.3 | 12.4 | 9.8 | 32.4 |
| 1900s | 3,602 | 36.9 | 10.9 | 1.7 / 2.2 | 8.3 | 10.9 / 3.4 | 29.5 | 14.7 | 10.2 | 51.1 |
| 1910s | 2,664 | 39.0 | 8.9 | 2.1 / 1.0 | 9.2 | 11.0 / 0.8 | 29.2 | 16.0 | 10.1 | 53.2 |
| 1920s | 451 | 31.9 | 9.1 | 0.4 / 0 | 10.6 | 7.8 / 0 | 31.0 | 11.1 | 10.2 | 40.4 |
| Ohio | 5,564 | 46.8 | 8.9 | 7.2 / 1.7 | 15.0 | 16.9 / 1.9 | 36.3 | 30.5 | 24.1 | 60.4 |
| Iowa | 2,723 | 27.5 | 3.2 | 2.5 / 5.0 | 3.7 | 6.2 / 2.1 | 16.8 | 10.7 | 5.5 | 48.8 |
| Kansas | 2,736 | 28.4 | 6.1 | 0.8 / 2.1 | 1.2 | 4.0 / 3.5 | 17.8 | 10.2 | 4.8 | 36.0 |
| Michigan | 1,322 | 30.9 | 13.8 | 0.4 / 0.4 | 6.1 | 8.6 / 0.8 | 24.1 | 12.3 | 7.3 | 30.8 |
| Nebraska | 1,850 | 22.4 | 5.1 | 0.9 / 0 | 1.6 | 2.8 / 0 | 12.6 | 5.8 | 0.4 | 20.1 |
| Missouri | 975 | 29.4 | 3.7 | 0 / 0 | 3.5 | 3.5 / 0 | 24.3 | 17.9 | 12.8 | 32.8 |

(Other states have under 450 reports each; they are in the CSV.)

- **Two thirds of reports (65.7%) carry no cue at all**: "Local Markets. Wheat 60, Corn 30, Butter 15, Eggs 10".
  Labelled reports are longer, so 46% of rows sit under some cue.
- "Column" is the reader's per-row `side` (buying / selling), which the reader prompt asks for when the print has
  buying and selling columns. Readers also set it from a printed part label ("Dealers are selling at these prices").
  Twice in the hand check they set it with nothing printed: a grade ("Eggs, cash") read as buying, and a Perrysburg
  list marked buying, probably from the paper's other issues.
- Ohio papers label most often (Canton, Hillsboro, Perrysburg, Wooster: separate Retail parts, Buying | Selling
  columns). Nebraska and Kansas papers rarely do.
- **Trade descriptions are not cues.** "Corrected weekly by Scott & Roads, wholesale and retail grocers and produce
  dealers" (6,799 rows) says who corrected the list. Such phrases ("retail grocers", "dealer in groceries") are
  removed before matching. A grocer's list usually has both sides.
- **"Wholesale" is ambiguous.** In a city ("Wheeling Wholesale Market", "Dubuque wholesale Marktbericht") it is the
  jobbers' selling price. In a country town's Wholesale | Retail table it often means what merchants pay ("left
  column = wholesale / what merchants pay"). It is also the package column of a Wholesale and Retail list (Wichita
  1874). So a wholesale label makes store goods sell, and leaves farm and dual goods unknown (flag `wholesale_farm`,
  10,177 rows). Relative to Chicago those rows sit between the labelled buy and sell rows (butter 0.80-0.84 against
  0.71 buy and 1.04 sell; wheat 0.85-0.96 against 0.96 and 1.14).
- German papers: "Preise für den Großverkauf" is wholesale; "Kleinhandel" is retail; "bezahlt", "Einkauf" are
  buying.

## 2. The rules (`price_side.py`)

Each row gets `price_side` (buy / sell / unknown), `price_side_source`, `price_side_conf` (high / medium / low),
`price_side_level` (farmgate / wholesale / retail), `price_side_cue` (the deciding text) and `price_side_flag`.
Transcribed fields are never changed. The first rule that applies decides:

1. **column**: the reader's row side. High confidence. It gets low confidence, flagged `label_conflict`, when a
   section or heading says the opposite (478 rows). It gets medium, flagged `lone_label`, when it is the only
   labelled row of a list of 3+ rows.
2. **row_text**: the row's own words ("SALT, per bbl. retail", "Timothy seed, selling", "Eggs, paying").
3. **section**: the row's section label ("Retail prices", "Buying prices for country produce", "Dealers pay").
4. **heading**: the heading, else a phrase of the source or date line ("Prices paid by our merchants and dealers",
   "Report corrected by Mills & Co., Grain Buyers", "prices quoted to wagons"). A firm named Buyers ("Buyers &
   Kennedy", Mifflintown) is not a cue.
   - A label with both sides ("Wholesale and Retail Prices Current", "Buying and selling prices") decides nothing.
   - A buying phrase beats "wholesale" in one label ("Wholesale (prices paid producer)", "Wholesale prices. Grain
     and hay - street price").
   - "Consumers pay" is retail, "Retailers pay" wholesale: both are sell.
5. **report**: a dual good in a clearly one-sided report. All its labelled rows are on one side, nothing in it is
   labelled the other way or mixed, and no unlabelled row defaults the other way (a coffee row stops it). The label
   covers only rows printed after the first labelled row: Canfield 1913 prints "Butter, prints, 22c", then "Retail
   Prices." "Butter, prints, 24c", and the first butter is not retail. Mill products (flour, meal, bran, chop) never
   inherit a buying label: Brandywine Mills pays for wheat and sells flour.
6. **report_goods** (low confidence): a dual good in a list with no label at all whose other rows include at least 2
   raw farm goods and no store good. This is the classic dealer's list. Nothing printed says buy. Butter, eggs and
   potatoes from these lists are in the default sample (owner's decision, 2026-12-09; see "Default sample" below);
   the other dual goods of these lists are not.
7. **commodity_default**:
   - store goods → sell, high confidence: coffee, tea, sugar, molasses, salt, rice, spices, soap, candles, tobacco,
     liquor, vinegar, canned goods, imported fruit, kerosene, coal, lumber, lime, paint, hardware, dry goods;
   - raw farm goods → buy, medium confidence: grain, hay, straw, live stock, dressed hogs, hides, pelts, wool, tallow,
     furs, feathers, beeswax, broomcorn, hops, junk, butterfat, raw cotton ("Good middling" is filed under dry_goods
     with cloth and is caught by its words);
   - dual goods → unknown: butter, eggs, lard, potatoes, flour and mill feed, meat, poultry, cheese, fruit and
     vegetables, honey, seed, firewood, fish, horses.
8. Weak cues ("Groceries" → sell, "Country produce" or "Wanted" → buy) decide only dual goods, at low confidence,
   flag `weak_cue`. "Farm produce" and "Provisions" are categories, not sides: the hand check found a "Farm Produce"
   list priced by the dozen bunches.

Contradiction flags (the label is kept):
- `store_good_buy`: coffee or salt under a buying label (372 rows, mostly the Charlotte cotton lists' cloth and
  Ashtabula's vinegar). Low confidence.
- `farm_good_sell`: raw grain under a retail label (6,778 rows). Feed stores and retail lists do sell oats, corn and
  hay. These rows lie between the two sides relative to Chicago (wheat 1.05 under a sell heading against 0.96 buy
  and 1.14 sell column). Medium or low confidence when the label is the heading.

### The Chicago check (flags only, never assigns)

`price_side.py check` (needs `chicago_benchmarks.csv` from branch claude/rail-price-regs) writes `price_side_check`.
Products: wheat, corn, oats, potatoes, hogs, cattle (Chicago); butter, eggs (New York).
- `high_for_buy`: a buy row whose price relative to Chicago is above both the labelled sell median for its product
  and decade and the midpoint between the two sides.
- `low_for_sell`: the mirror case for a sell row.
- `pair_inverted`: in the same report, the same commodity words and grade are bought for more than they are sold
  (by less than 2x; larger gaps are units left unprinted, potatoes per bushel against per peck).

**The labels separate prices as economics predicts.** Median price relative to Chicago or New York, labelled rows
(`chicago_ratio_by_source.csv`):

| product | buy, column label | sell, column label | buy, unlabelled farm list (report_goods) | buy, commodity default |
|---|---|---|---|---|
| butter | 0.71 | 1.04 | 0.71 | - |
| eggs | 0.66 | 0.83 | 0.63 | - |
| potatoes | 1.04 | 1.41 | 0.99 | - |
| corn | 0.98 | 1.25 | - | 0.87 |
| oats | 0.98 | 1.26 | - | 0.92 |
| wheat | 0.96 | 1.14 | - | 0.92 |
| hogs | 0.90 | 0.93 | - | 0.91 |
| cattle | 0.66 | 0.67 | - | 0.67 |

- The store markup is about 45% on butter, 25% on eggs, 35% on potatoes and 15-30% on grain bought as feed. Live
  stock barely differs: the few "sell" livestock rows are other columns of the same list.
- Butter, eggs and potatoes in unlabelled farm lists sit exactly where labelled buying prices sit, not where
  selling prices sit.
- Flag rates (`check_by_source.csv`, share of checked rows):
  - buy: column 10.2%, heading 3.5%, section 2.1%, row_text 0.8%, report_goods 7.0%, commodity_default 5.6%;
  - sell: column 14.1%;
  - the sell rows of a farm good under a retail heading: 46%.
  The two sides' distributions overlap, so a flag marks a price to look at, not an error.

## 3. Hand check against the page images

68 rows were drawn across sides, sources and decades (`price_side.py sample`, seed 20261209). 56 were judged: 42
on crops of the LoC page images (fetched through `scripts/loc_rate.py` with the repository's helpers, one machine,
no UA changes), 14 from the printed label text alone. Table: `output/price_side/validation.csv` (labels under the
first rule set and the final one).

| source (final rules) | judged | right | consistent (nothing printed says; nothing contradicts) | wrong | unverifiable |
|---|---|---|---|---|---|
| column | 12 | 12 | | 0 | |
| heading (incl. source / date line) | 12 | 12 | | 0 | |
| section | 5 | 5 | | 0 | |
| row_text | 1 | 1 | | 0 | |
| report | 2 | | 1 | 0 | 1 |
| report_goods | 6 | | 4 | 0 | 2 |
| commodity_default | 5 | 1 | 4 | 0 | |
| left unknown | 13 | 7 where the image shows no side either; 6 where it does (abstentions) | | | |

- **Precision of explicit labels (column, row_text, section, heading): 30/30.** Defaults and report rules: 0 wrong
  of 13.
- The first rule set made 4 errors on the same rows, and the rules were changed:
  - the weak "Country produce" cue under a "Wholesale and Retail" heading (Wichita 1874): now ignored under a mixed
    heading;
  - flour in a mill's list labelled buying on its wheat (Brandywine Mills): mill products no longer inherit;
  - two rows above a later "Retail Prices" part (Canton 1905, Canfield 1913) labelled sell: labels now cover only
    the rows after them.
  Three more cues were found false and dropped or fixed: "Buyers & Kennedy" as a buying cue, "Farm produce" and
  "Provisions".
- The 6 abstentions cost coverage, not accuracy: a mill's flour (sell), Wichita's wholesale column (sell), jobbers'
  cheese (sell), Beatrice poultry above a "Produce in Trade" part (buy), and the two rows above "Retail Prices"
  (probably buy).
- **Readers' column labels are not always printed** (2 of the reports seen; side right both times). A paper's later
  issues can be checked against its labelled ones if this matters.

## 4. Shares per commodity (first readings; `side_by_product.csv`)

| product | rows | buy % | sell % | unknown % | buy rows: labelled / unlabelled farm list (low) / default |
|---|---|---|---|---|---|
| wheat | 17,593 | 94.9 | 3.2 | 1.9 | 3,045 / - / 13,649 |
| corn | 16,784 | 89.5 | 8.7 | 1.9 | 2,793 / - / 12,221 |
| butter | 14,922 | 53.0 | 14.8 | 32.2 | 3,142 / 4,768 / - |
| chickens | 13,882 | 59.6 | 11.2 | 29.3 | 4,067 / 4,204 / - |
| flour (wheat) | 13,187 | 4.4 | 43.5 | 52.1 | 577 / - / - |
| oats | 13,143 | 91.5 | 6.5 | 2.0 | 2,138 / - / 9,889 |
| hogs | 12,830 | 94.8 | 0.9 | 4.3 | 1,419 / - / 10,741 |
| eggs | 12,604 | 59.2 | 11.9 | 28.8 | 3,044 / 4,419 / - |
| cattle | 11,312 | 94.2 | 1.0 | 4.7 | 1,490 / - / 9,167 |
| potatoes | 9,851 | 53.9 | 15.2 | 30.9 | 1,918 / 3,391 / - |
| field seed | 9,596 | 53.3 | 10.9 | 35.8 | 1,307 / 3,812 / - |
| hides | 8,296 | 92.2 | 2.0 | 5.8 | 1,027 / - / 6,623 |
| hay | 6,744 | 84.2 | 12.8 | 3.0 | 1,258 / - / 4,418 |
| lard | 6,721 | 38.6 | 19.0 | 42.4 | 1,411 / 1,183 / - |
| sugar | 6,716 | 0.2 | 99.8 | 0 | |
| bacon | 5,654 | 36.3 | 21.8 | 41.9 | 1,417 / 637 / - |
| beef, fresh | 5,062 | 27.1 | 30.0 | 42.9 | 433 / 938 / - |
| ham | 4,908 | 27.4 | 34.3 | 38.3 | 627 / 716 / - |
| cheese | 3,938 | 19.0 | 42.8 | 38.2 | 386 / 364 / - |
| salt | 4,639 | 2.7 | 97.3 | 0 | |

By class of good (`side_summary.json`):

| class | rows | buy | sell | unknown |
|---|---|---|---|---|
| farm | 124,474 | 91.0% | 5.5% | 3.6% |
| dual | 176,844 | 36.5% (labelled or one-sided 16.2%, unlabelled farm list 20.3%, low) | 25.4% | **38.1%** |
| store | 40,711 | 1.0% | 99.0% | 0 |

**Dual goods: 38.1% are left unknown.** 58.4% are unknown or only low confidence (unlabelled farm list).

## 5. Wired in

- `commodities.py flatten`: every row carries `good_class` and the six `price_side*` columns (computed per report
  in `iter_rows`). The old `side_std` / `side_source` stay.
- `commodities.py panel`:
  - quotes carry `good_class`, `price_side`, `price_side_source`, `price_side_conf`, `price_side_level`,
    **`side_labelled`** and **`analysis_default`** (see "Default sample" below);
  - the panel keys on `price_side`, not `side_std`.
  - Store markups: filter `price_side == "sell"` (83,638 quotes of farm, dual and store goods).
- **Reader rule** (Claude and Codex prompts share `prefetch_zooms.RULES_BASE`; also `work/types/market_local.md`
  worker rule 8): "If a report, part or column is labelled as buying or selling prices ("Prices paid", "We pay",
  "Buying", "Selling", "Retail", "Wholesale"), keep that label in the section field of each of its rows, as printed
  ..., with any other section words."
  - The output format, schema `market_local/v2` and `RULES_VERSION` are unchanged. The rule adds words to an
    existing field and changes no row or price, so readings stay comparable.
  - The row `side` instruction was already there.
- Tests: `scripts/tests/test_price_side.py` (cases from real headings, the default sample and its labelled-only
  split, plus the prompt rule). All of `scripts/tests` pass. `onboarding_smoke.py` fails here only when run from a worktree whose local `main` branch is
  stale (it clones local `main`); it passes on a clone of this branch.

## Default sample (owner's decision, 2026-12-09)

The owner accepted "an unlabelled list of farm goods is a buying list" for butter, eggs and potatoes: their
unlabelled-list prices sit where labelled buying prices sit relative to Chicago / New York (section 2), and no hand
check contradicted them. They now join the default sample; a labelled-only sample stays one filter away.

- **`analysis_default`** = 1 for a farm or dual good on the buy side at high or medium confidence, **plus** butter,
  eggs and potatoes on the buy side by `report_goods` (an unlabelled farm list, confidence low).
  `price_side.LIST_DEFAULT` holds the three products.
- **`side_labelled`** = 1 when the side comes from something printed (`price_side_source` column, row_text, section,
  heading or report), 0 when it comes from a rule (`report_goods`, `commodity_default`) or is unknown.
- Panel built from the same results (queue-state f59dd5850c, 2026-12-09 02:45 UTC): 320,590 quotes.

| sample | filter | quotes |
|---|---|---|
| default | `analysis_default == 1` | **146,759** (farm 107,694; dual 39,065) |
| of which unlabelled-list butter / eggs / potatoes | `analysis_default == 1 and side_labelled == 0 and good_class == "dual"` | 12,315 (butter 4,691; eggs 4,309; potatoes 3,315) |
| labelled-only robustness (the old default) | `analysis_default == 1 and (side_labelled == 1 or good_class == "farm")` | 134,444 (farm 107,694; dual 26,750) |

The labelled-only filter is the same as `analysis_default == 1 and price_side_source != "report_goods"`. Farm goods
keep their commodity default (side_labelled 0) in both samples: grain and live stock in a country list are bought,
and the Chicago ratios confirm it.

Still out of the default: the other dual goods of unlabelled farm lists (chickens 3,965, field seed 3,641, turkeys
1,774, beans, ducks, lard, beef, apples...: 21,954 quotes of `report_goods`), and the 368 dual buy rows that are low
for other reasons (label_conflict, weak_cue, store_good_buy). To add a product, add it to `LIST_DEFAULT`; check its
Chicago ratio first.

## Recommendation

1. **Pass-through and trade-cost work**: use `analysis_default == 1`. Farm goods are buy by label or default (91%;
   the default is confirmed by the Chicago ratios). Butter, eggs and potatoes are included where the print labels
   them and where they sit in an unlabelled farm list; poultry and other dual goods only where labelled.
2. **Robustness**: rerun on the labelled-only sample, `analysis_default == 1 and (side_labelled == 1 or
   good_class == "farm")`. The unlabelled lists roughly double butter and eggs; their Chicago ratios match labelled
   buying prices (butter 0.71, eggs 0.63 against 0.66, potatoes 0.99 against 1.04). Including them is a judgement on
   the period's conventions (the owner's, 2026-12-09), not something the print shows.
3. **Markups**: compare same-report buy and sell rows of the same commodity: about 1,870 reports (11.2%) print both sides. Do not
   compare a retail list with another town's buying list.
4. **Wholesale-labelled farm goods** (10,177 rows) stay unknown. If they matter, split them by place: city wholesale
   markets (sell) against country Wholesale | Retail tables (mostly buy).
5. **Re-read nothing.** The new reader rule only makes future readings keep part labels in `section`. Readers
   already record most of them, and the labels they keep are right (30/30).
