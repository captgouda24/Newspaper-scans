# Local agricultural market prices from Chronicling America newspapers, up to 1922 (market_local dataset)

(The study's years were 1870–1922 until 2026-12-13; since then there is no lower bound, `scripts/markets/years.py`: issues before 1870 are added to the scope, the years around each town's railroad arrival first, `notes/rail_window.md`. Counts below are for builds before that change.)

The canonical, versioned dataset of the project's local market price transcriptions. One script,
[`scripts/dataset/build.py`](../scripts/dataset/build.py), builds it from the raw readings and the parsing code on
`main`; a nightly GitHub Action ([`.github/workflows/dataset_nightly.yml`](../.github/workflows/dataset_nightly.yml))
rebuilds and publishes it. Use this, not the older files on `claude/analysis-panel` (`output/analysis_panel/rows.parquet`,
frozen at queue-state `d9b77572`, 2026-12-09).

**Where**: Hugging Face dataset [`captgouda24/newspaper-ads-data`](https://huggingface.co/datasets/captgouda24/newspaper-ads-data),
folder `market_local/dataset/latest/` (the newest build) and `market_local/dataset/v<YYYY-MM-DD>/` (each build,
kept). Each folder holds `prices`, `coverage` and `papers` as `.parquet` (zstd) and `.csv.gz`, plus
`summary_state_decade.csv`, `validation.json`, `dataset_info.json` and a `README.md` (this file with the build's
counts).

```python
import pandas as pd
base = "hf://datasets/captgouda24/newspaper-ads-data/market_local/dataset/latest/"
prices = pd.read_parquet(base + "prices.parquet")
default = prices[prices.analysis_default == 1]          # the default analysis sample (buy side, farm goods)
```

**Version**: every row carries `dataset_version` = `<build date>+main.<sha>+queue.<sha>`: the date, the `main` commit
whose parser built it, and the `queue-state` commit whose readings it holds. A build is fully determined by those two
commits.

**Licence**: the newspapers are public domain (Library of Congress, Chronicling America). The tables are this
project's transcriptions and derived data; see the dataset card for the licence of the project's own transcriptions.
No personal data: volunteer names are not included (only the reading model).

## Sample design (what was read, and why)

- **Universe**: every Chronicling America issue dated 1870–1922 (2.35 million issues, index
  `tasks/sources/index_all_ca_1850_1922.tsv.gz` on `queue-state`). `coverage` has one row for each.
- **Scope** (`in_scope`): all issues except those of papers in the 61 market cities whose prices are already
  covered by published series (`data/market_cities.csv`, `exclude = 1`: 301 papers, 307,590 issues;
  `market_city_paper = True`). In-scope issues are the 2,046,362 rows of `index_markets_local.tsv.gz`.
- **Paper-decade screen**: for each paper and decade a *screen sample* (one run: 4 consecutive weekly issues, or 8
  days of a daily; `screen_sample`) is read first. The rest of the decade is read in the open decades (a read issue
  had a local market report); decades whose sample (plus one or two extra runs) shows none are *deprioritised*
  (read last), not skipped. `decade_screen_state`: `open`, `pending` (sample not finished), `extend` (empty sample,
  extra runs being read), `closed` / `deprioritised` (no local market found so far), `out_of_scope`.
- **Sampling within a decade** (`sample_layer`, from `scripts/markets/scope_order.py` / `month_sample.py`): 0 screen
  samples, 1 one issue per paper-year, 2 quarterly, 3 monthly (one issue per paper-month: `month_rank` 0 is the
  month's issue, 1–2 fall-backs read only if the earlier ones had no local report), 4 weekly fill twice a month and
  5 the other weeks (Kansas, Nebraska, Iowa, Ohio, Michigan, open decades only), 9 not in the monthly sample. The
  focus states are read first and most thickly; other states only at the monthly layer so far.
- **Reading**: a page screen (bulk OCR + a Haiku vision screen) finds market regions; a vision model transcribes each
  local market report row by row exactly as printed (`commodity_text`, `grade_text`, `price_text`, `per_text`).
  About one issue in 20 (and every rescue) is read a second time (`_R`): a *check* reading leaves the first reading
  in use (its prices are in `check_price_text` / `check_usd`); a *rescue* re-read (of a failed, empty or badly
  cropped first reading) replaces it when it has rows (`reading_used = rescue_reread`).
- **Portal (county-archive) papers** (`source = portal` in `coverage`, `adv` / `unl` in `papers`; ids
  `ML_adv<pub_id>_*`, `ML_unl<id>_*`): Nebraska papers not on Chronicling America, from Advantage Archives' county
  sites and UNL's Nebraska Newspapers (`scripts/portal/reading_stage.py`, index `index_markets_portal.tsv.gz`, read
  after CA's Nebraska rows). `coverage` holds every issue of that index (1865–1922; issues with a local market region
  in the site's OCR only, so not comparable with CA's sample layers). Their title, town, county and coordinates come
  from `data/portal/reading_titles.csv` (the reading stage's `paper_town()` and the GNIS gazetteer).
- **The Ord Quiz** (`source = ord_quiz`, lccn `ordquiz`, ids `ML_ordquiz_<date>e1`; Ord, Valley County, NE): read
  outside the queue, from crops of the Ord Township Library scans transcribed into `data/portal/ord_quiz/quotes.csv`
  (1897–1921, one report per located 'Ord Market' list; re-scans left out; `notes/ord_quiz.md`). Same parser.
- **So the read issues are not a random sample of CA issues**: they are weighted toward the five focus states, toward
  decades whose papers print local markets, and toward one issue per month. Weight by `coverage` (e.g. issues read /
  issues in scope per paper-decade) where that matters.

## Table `prices` (one row per quote)

Rows: every transcribed local market price row of every read issue's reading in use (market_local/v1: local
reports; v2: every report except big-exchange wire reports, each placed by `market_place_lookup.py`). Distant reports
(v1) are not included. Rows without a parsable price or product are kept (filter on `usd` / `product`).

| column | meaning |
|---|---|
| `quote_id` | `issue_id:report:row` (unique) |
| `issue_id`, `task_id`, `reading` | issue `ML_<lccn>_<YYYYMMDD>e<edition>`; the task read (`_R` = the re-read in use); `first` |
| `schema` | `market_local/v1` (local reports only) or `/v2` (all reports placed afterwards) |
| `lccn`, `source`, `paper_title`, `paper_town`, `paper_county`, `paper_state`, `paper_lat`, `paper_lon` | the paper (see `papers`); `source` = `papers.source` |
| `date`, `year`, `decade`, `page_seq`, `report`, `row` | issue date; page; report and row number within the reading |
| `heading`, `market_place`, `section` | as printed: report heading, market town named, section label |
| `place_key`, `place_tier`, `place_miles`, `place_lat`, `place_lon`, `place_terminal` | resolved market place; tier `home` (the paper's town or none named), `nearby` (≤ ~50 mi), `regional`, `terminal` (a terminal market, `data/market_cities.csv` tier A, or foreign), `unknown`; miles from the paper |
| `commodity_text`, `grade_text`, `price_text`, `per_text`, `side_printed`, `legible` | transcribed exactly as printed; `side_printed` the reader's buying/selling column |
| `product`, `family`, `group`, `matched_by` | normalized commodity (`data/ref/commodity_rules.csv`, `commodity_lookup.csv`): e.g. `flour_wheat` / `wheat` / `mill_products` |
| `variety`, `form`, `grade`, `crop`, `channel` | attributes read from the commodity and grade text |
| `unit`, `unit_qty`, `unit_source` | the unit the price is for: printed (`per`, `grade`, `price`), the product's usual unit (`default`, inferred), or `cents_lb` (livestock in cents: per lb, stored per 100 lb) |
| `usd_lo`, `usd_hi`, `usd` | the price in dollars per `unit` (range ends and midpoint) |
| `price_flag` | how the text was read: `ok` (cents/dollars marked), `inferred` (bare number resolved by the product's typical price or the other side of the range), `guessed` (a digit in [brackets], the reader's best reading), `illegible` ('?'), `no_price`, `unparsed`, `shillings` (shillings and pence, not converted) |
| `price_check` | `ok` / `high` / `low`: within 8x of the product's typical price in this unit |
| `unit_std`, `factor_to_std`, `price_std` | standardized unit (bu, cwt, lb, doz, bbl ...) and dollars per standard unit (`usd * factor_to_std`); units that cannot be converted (sack, pack, each for most goods) stay in their own unit |
| `ref_ext`, `ref_src`, `dev_log10`, `tol_log10`, `in_scope`, `in_band`, `ref_town`, `ref_issue`, `chicago_usd` | reference price for the product-month (Chicago/NY benchmark × typical local ratio, else all towns' median), log10 deviation, the product's tolerance, whether repair is attempted for this product, in band (as parsed), the paper's own and the issue's other in-band prices, the Chicago benchmark (`data/ref/chicago_benchmarks.csv`) |
| `repair_type`, `repair_confidence`, `repaired_value`, `repaired_unit`, `repaired_std`, `repair_note` | `scripts/markets/price_repair.py`: discrete re-readings of an out-of-band price (dropped decimal, cents/dollars, ×10 shift, unit mix-up, fraction, range, '?' last digit) chosen only when unique; confidence `high`/`medium` (validated 26/26 on page images), `low`, `inferred` ('?' fill). Never adjusted toward the reference |
| `price_std_best`, `price_std_best_source` | `price_std`, or `repaired_std` for high/medium repairs: the recommended value per standard unit |
| `good_class`, `price_side`, `price_side_source`, `price_side_conf`, `price_side_level`, `price_side_cue`, `price_side_flag` | buy (paid to farmers) / sell (store price) / unknown and why (`scripts/markets/price_side.py`) |
| `side_labelled` | the side comes from a printed label (else from a rule) |
| `analysis_default` | 1 = default analysis sample: farm or dual goods on the BUY side at high/medium confidence, plus butter, eggs, potatoes of unlabelled farm lists. Labelled-only robustness: `analysis_default == 1 & (side_labelled | good_class == 'farm')` |
| `flag_guessed_digit` | a bracketed digit ("4[0]") |
| `flag_illegible`, `flag_missing_print` | a '?' digit; a lone printed 0 (a digit that failed to print) |
| `flag_legible_0` | the reader marked the line not fully legible (`legible` = 0); the row is kept |
| `flag_out_of_band` | as parsed, outside the reference band (`|dev_log10| > tol_log10`) |
| `flag_repaired_factor10`, `flag_repaired_unit`, `flag_repaired_other` | a repair was found (any confidence): ×10/×100 (dropped decimal, cents/dollars, decimal shift); unit mix-up; fraction/range/'?'/unparsed |
| `flag_flour_sack_suspect` | flour with no printed unit (barrel assumed) at 0.15–0.65 of the barrel reference: probably a sack price |
| `flag_spike` | > 20% from both neighbours of the paper's own series (same place, product, grade, unit; each neighbour ≤ 42 days away and within 5% of the other) |
| `flag_digit_swap_suspect` | a spike that one 3↔8 or 6↔9 exchange in the printed price explains (worn type or misreading; `notes/typos.md`) |
| `flag_years_ago_reprint` | the report's heading or section says it reprints old markets ("Twenty-four Years Ago", "TWENTY-ONE YEARS AGO THIS WEEK", a section "one year ago"): its prices belong to an earlier year but carry the issue's date. Drop these for price series |
| `flag_duplicate_report`, `duplicate_of_report` | the same report transcribed twice in the issue (printed twice, or one report read on two pages): ≥ 3 priced rows, ≥ 90% of its (commodity, grade, price text) in an earlier report of the issue (by page, then report). The first copy is not flagged, so dropping flagged rows keeps one copy |
| `flag_stale_reprint`, `stale_share`, `prev_issue` | share of this report's rows printed identically (commodity, grade, price text) in the paper's previous read issue ≤ 35 days earlier; flagged at ≥ 90% (≥ 3 rows). Often a standing report not updated: the quotes may be stale |
| `has_check_reading`, `check_price_text`, `check_usd`, `flag_check_disagrees` | an independent second reading of the issue exists; its text and dollars for the same commodity + grade (k-th occurrence); the two disagree |
| `reader_model`, `reader_lane`, `date_read` | the model that read it (from the done marker: e.g. `Claude Sonnet`, `Claude Opus`, `GPT-6.1 Terra, xhigh`, `GPT-6.1 Sol, medium`, `Claude (model not recorded)`), the reading lane, when |
| `report_note` | the reader's note on the report (the reading's `note`), as written |
| `price_currency_basis`, `price_currency_basis_source` | the money the price is in (greenback era, below): `currency` (greenbacks, below gold), `gold` (gold, coin or specie; and every date outside 1862-01..1878-12, when the dollar was on specie), `confederate` (Confederate notes: never converted), `unknown` (no date, or the price text says both); and why: `price text: gold/currency` (a mark printed with the price or in `per_text`: "16¼@18 cents, gold", "per lb. gold"), `list heading/section/note: …` ("Coin Rates", "Pay, IN GREENBACKS", "prices in gold" in `report_note`), `assumed: greenback era …`, `assumed: Pacific coast gold basis …`, `assumed: Confederate state …`, `specie standard (…)` |
| `gold_premium` | the month's average price of $100 in gold, in greenbacks, New York (1862-01..1878-12; empty otherwise): 258.1 in July 1864, 100.1 in December 1878. (The premium in percent is `gold_premium − 100`.) `data/ref/greenback_gold_monthly.csv` |
| `price_gold` | `price_std_best` on a gold basis: `price_std_best × 100 / gold_premium` for `currency` rows, `= price_std_best` for `gold` rows (so equal to it outside 1862–1878), empty for `confederate` and `unknown` rows |
| `chicago_usd_gold` | `chicago_usd` on the same gold basis (`× 100 / gold_premium` in 1862–1878). Use `price_gold / chicago_usd_gold` for a local/Chicago ratio in any year |

## Table `coverage` (one row per CA issue 1870–1922, and per portal issue)

| column | meaning |
|---|---|
| `issue_id`, `lccn`, `source`, `date`, `year`, `decade`, `edition`, `state`, `town` | the issue; `ca` (Chronicling America), `portal` (county archives) or `ord_quiz` |
| `n_pages`, `batch` | pages held by Chronicling America; LoC batch |
| `in_scope`, `market_city_paper`, `noncommercial` | in the market_local index; paper left out as a market-city paper; non-commercial paper (`data/markets/noncommercial_papers.csv`: religious, African-American, labour, ... press) |
| `sample_layer`, `sample_layer_label`, `screen_sample`, `month_rank` | sample design (above) |
| `decade_screen_state` | the paper-decade's screen state at this build (`scripts/queue.py era_status`); `no screen (portal source)` for portal issues |
| `read`, `n_readings`, `reading_used`, `reread_kind` | first reading finished; 1 or 2 readings; `first` / `rescue_reread`; kind of second reading |
| `date_read`, `date_reread`, `reader_model`, `reread_model` | when and by which model (reader of the reading in use) |
| `schema`, `has_local_report`, `n_local_reports`, `n_quotes` | of the reading in use: a local report with rows; local reports; local price rows |
| `n_quotes_priced`, `n_quotes_in_prices` | rows with product and dollars; rows in `prices` |
| `first_reading_n_quotes`, `has_distant_report`, `dist_mi` | local rows of the first reading (status.json counts these); a distant market report; the paper's distance used by the queue order |

An issue with `read = True` and `has_local_report = False` was read and printed no local market report (or the
screen found no market region: `reader_model = none (screen: no market region)`).

## Table `papers` (one row per paper with an issue 1870–1922)

`lccn`, `title`, `source` (`ca`, the portal site `adv` / `unl`, or `ord_quiz`), `town`, `county`, `state`, `state_abbr`, `lat`, `lon` (LoC place of publication, with
`data/ref/ca_title_coord_fixes.csv` applied where LoC's coordinates were wrong: `coord_fixed`, `coord_fix_source`;
the LoC values in `town_loc`, `county_loc`, `lat_loc`, `lon_loc`; the county is the LoC/fix county name, not
boundary-harmonized), `language`, `noncommercial`, `noncommercial_kind`, `market_city_paper`, `loc_first_issue`,
`loc_last_issue` (LoC run), `first_year_held`, `last_year_held`, `n_years_held`, `n_issues_held`, `n_pages_held`
(digitized issues 1870–1922), `n_issues_in_scope`, `n_issues_read`, `n_issues_with_local`, `n_quotes`; railroad
arrival of the town: `rail_gnis_id`, `rail_match_km` (GNIS place of the same name in the state within 25 km),
`rail_first_year_lower` / `_upper` (bracket of the first railroad's arrival within 2 km, Atack 1826–1911 + DH 1920),
`rail_first_exact`, `rail_second_year_lower` / `_upper` (`data/national/town_rail_arrival.csv.gz`).

## Known caveats

- **Work in progress**: reading continues; each nightly version adds issues. Compare versions by `dataset_version`.
- **Selection**: see the sample design. Within read issues, a paper that prints no market report contributes nothing.
- **Reader errors**: about 0.8% of rows carry a one-digit reader typo (double readings, `notes/typos.md`), more from
  the GPT-6.1 Sol lane (~1.8%) than Claude (~0.35%); the reference band misses ~95% of one-digit errors. Use
  `reader_model` for robustness, and `check_usd` where a second reading exists.
- **Printer errors** are rare (~0.1%: mostly worn 3/8 and 6/9 type, `flag_digit_swap_suspect`).
- **Units**: when no unit is printed the product's usual unit is assumed (`unit_source = default`); flour sacks and
  barrels, cattle per head vs per cwt, retail vs wholesale grades remain the main sources of 2–4x outliers. A sack
  (49/98 lb) is never converted. `price_check`, `flag_out_of_band` and `flag_flour_sack_suspect` mark them.
- **Stale reports**: many local reports repeat the previous issue's prices unchanged; in the first build 88,481 quotes
  (5%) are in reports at least 90% identical to the same paper's previous read issue (`flag_stale_reprint`). With the
  monthly sample most consecutive read issues are a month apart, so the weekly reprint rate is higher.
- **Papers missing from the title list**: 5 LCCNs (2010218501, 2025200831, sn85038313, sn87093109, sn93070024;
  1,329 issues) are not in `data/raw/ca_titles.csv`, so their title, town and state are empty.
- **References move with the data**: `ref_ext`, `tol_log10` and so `in_band` / repairs are recomputed on every build
  from all rows, so a row's band status can change between versions without its text changing (2.6% of the
  2026-12-09 panel's rows did in the first build).
- **Market places**: `place_tier = unknown` (~0.2%) are names the gazetteer cannot place; their `place_key` keeps the
  printed name and the paper.
- **Same quote, several papers**: wire reports of the same place and date printed by several papers are separate rows
  here (one per paper); `commodities.py panel` merges them if needed.
- **Benchmarks**: `ref_ext` uses NBER Macrohistory Chicago/NY monthly prices (FRED) for wheat, corn, oats, hogs,
  cattle, potatoes, butter, eggs; other products use the cross-town median (no external check).
- **Greenback era, 1862–1878** (`price_currency_basis`, `gold_premium`, `price_gold`, `chicago_usd_gold`). From the
  banks' suspension of specie payments (30 December 1861) to resumption (1 January 1879) prices in the loyal states
  were quoted in greenbacks, worth less than gold: $100 in gold cost on average 113 greenback dollars in 1862, 203 in
  1864 (258 in July 1864), 157 in 1865, 133–140 in 1866–69, 111–115 in 1870–76, 105 in 1877 and 101 in 1878. Prices
  in the dataset are as printed; `price_gold` divides currency prices by the month's gold price.
  *Series*: E. B. Elliott's (Actuary of the Treasury) monthly averages of the daily New York quotations, as printed in
  W. C. Mitchell, *Gold, Prices, and Wages under the Greenback Standard* (1908), Table 2; read from two archive.org
  scans' OCR and reconciled month by month (`scripts/dataset/greenback_series.py`; 186 of 204 months identical in
  both OCRs, 10 legible in one, 8 differing by a 3/8 misreading and settled by the same row's
  greenbacks-in-gold column). The 17 annual means reproduce Mitchell's Table 1 to 0.1. Monthly, not daily: within a
  month the gold price moved by up to 25% in 1864 (daily highs and lows are in Mitchell's appendix Table 1, not
  transcribed here).
  *Basis*: a mark printed with the price or a heading / section / reader's note saying "gold", "coin", "specie" or
  "currency", "greenbacks" decides; otherwise currency is assumed in 1862-01..1878-12 except on the Pacific coast
  (California, Oregon, Nevada, Washington), which kept gold coin as its money through the war and is assumed gold.
  The basis follows the state of the market quoted (`place_key`'s state, else the paper's), so a San Francisco quote
  in an Ohio paper is gold and a Chicago quote in an Oregon paper is currency. Interior mining territories (Idaho,
  Montana, Utah, Colorado) are assumed currency unless the report says "coin": some of their lists were in coin
  (Silver City, Idaho, 1870 "Coin Rates"), so treat them with care. Texts that use "currency" to mean prices current
  (a heading "ASHLAND CURRENCY") or "Gold" as a commodity are not read as marks.
  *Confederacy*: in the eleven Confederate states from 1861-04 to 1865-05 prices were in Confederate notes (unless
  marked gold); these rows are `confederate`, have no `price_gold`, and should be analysed separately. Places under
  Union occupation (New Orleans from May 1862, Nashville from February 1862, …) may have quoted in greenbacks; this
  is not resolved. Border states (Maryland, Kentucky, Missouri, Delaware, West Virginia) are loyal: greenbacks.
  *Benchmarks*: the NBER Macrohistory Chicago series (Chicago Board of Trade cash prices; wheat, corn, cattle and hogs
  from 1865) are currency prices, like the Midwest local quotes; `chicago_usd_gold` puts them on the gold basis.
  A ratio of two currency prices is unchanged by the conversion; what changes is (a) gold-basis rows (Pacific coast,
  marked lists) compared with currency benchmarks or towns, and (b) price levels compared across months of the era
  or with years after 1878. `ref_ext` and the repair bands are still computed on prices as printed (a Pacific-coast
  gold quote in the 1870s sits ~10% low against the currency benchmark, well inside the bands).


## First build vs the 2026-12-09 analysis panel

The regressions of 2026-12-09 used `output/analysis_panel/rows.parquet` on `claude/analysis-panel` (queue-state
`d9b77572`, 366,717 rows, 13,311 issues). The first canonical build (2026-12-11, queue-state `fff0e9397e`, main
`8d1fed89fa`) has 1,786,036 quote rows from 56,377 issues: every one of the panel's 13,311 issues and 366,717 rows is
still there (366,694 rows with identical text and dollars; 21 texts re-transcribed; no product changed; one issue has
one more row), plus 43,066 newly read issues (1,419,318 rows; 145,367 of all rows come from rescue re-reads that
replace an empty or failed first reading). The sample definition is unchanged (`analysis_default`: 99.97% of the
panel's rows keep their value; 742,585 default rows now vs 159,253). `validation.json` in each version has the
numbers.

## Rebuild

```bash
git clone --depth 1 --branch queue-state --single-branch --sparse https://github.com/captgouda24/Newspaper-scans q
git -C q sparse-checkout set --cone tasks/sources collaborators calibration released wip checks model_tests
python3 scripts/dataset/build.py --queue q --out out/ [--compare-panel rows.parquet] [--upload]
python3 -m pytest -q scripts/tests/test_dataset.py
```
About 20–40 minutes and 6–8 GB of memory for ~1.7 million rows.
