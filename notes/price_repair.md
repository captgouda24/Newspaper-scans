# Repairing misread local prices after the fact

Question (owner): can transcribed prices be disambiguated programmatically, e.g. "Flour: 275" meaning $2.75, and how
common is the problem? Prototype: `scripts/markets/price_repair.py`. Outputs: `output/price_repair/`. Data: all
first readings in `results/market_local` on `queue-state` (fetched 2026-12-09: 337,828 price rows, 12,141 issues),
flattened with `scripts/markets/commodities.py flatten`; Chicago / New York monthly benchmarks from
`data/rail_price_regs/chicago_benchmarks.csv` (branch `claude/rail-price-regs`; wheat, corn, oats, potatoes, hogs,
cattle 1865/1890-1925, butter and eggs New York 1890-1913/16).

## Short answer

Yes, for discrete errors, and the method is cheap. But in this data the textbook case ("275" for $2.75) almost never
happens: the readers copy the print, and the parser already reads bare numbers as cents or dollars by nearness to the
product's typical price. Only 530 rows (0.16%) are bare 3+ digit numbers. What does happen, in order of size:

1. **Unit mix-ups, mostly livestock quoted in cents per pound** ("Bulls 3a3½c", "Hogs 5c") put on the default per-cwt
   unit, and hogs/cattle whose unit was taken from a weight class in the grade ("over 200 lbs" makes the unit lb: 702
   livestock rows). 4.1% of benchmarked rows. These are nearly all real prices with the wrong unit, and nearly all of
   the rows the 0.2-2x Chicago filter drops.
2. **'?' digits** (1.6% of all rows) and lone printed zeros ("15@00", Dried Apples "0": 907 rows): flagged, and only a
   '?' in the last digit is filled (see the rule below).
3. **Parser bugs, not transcription errors**: a fraction after decimals or after "dollars cents" is added in the wrong
   place (".12½" -> $0.62, "3 77½" -> $0.775, "4 22½" -> $22.50, "4 1/2c" -> 4c): 1,314 rows (0.4%), in band or not.
   Two plain numbers without a separator ("18 22", "25 30") are read as $18.22 instead of 18@22c (707 rows repaired).
   These should be fixed in `commodities.parse_price`, not repaired afterwards.
4. **Cents/dollars marks contradicting each other** (".56c", ".10 c", "$ 42"): 597 rows. Factor-10 shifts (".8" eggs,
   ".5c" chickens): 815 rows, half of them low confidence.

## Method

For each row the as-parsed dollars go to the product's standard unit and are compared with an external reference:
Chicago (NY) price that month x the product's median local/Chicago ratio by decade, or, for products with no
benchmark, the median across towns of that product, unit and year (decade if thin). A row is in band when it is within
the product's tolerance (2.5 robust SDs, clipped to a factor 1.8-2.5). Rows out of band get candidate readings, all
fixed by the text: x/100 (dropped decimal or cents/dollars; lb<->cwt for livestock), x/10, every other unit the product
can be quoted in (lb, cwt, ton, bushel, barrel, head, case of 30 dozen), and deterministic re-reads (fractions, ranges
without a separator, unparsed bare numbers). **The reference only chooses among these discrete readings; no value is
ever adjusted toward Chicago.** A reading is taken only if it is the single one in band and the runner-up is at least
2x (0.3 log10) further away after a small prior (text re-reads 0, x100/unit 0.1-0.15, x10 0.3); a x10 shift needs the
town's own neighbouring months or the same issue's other rows to confirm it. Then the local references are checked:
the paper's own in-band prices for that product within 6 months (other issues), and the same issue's other rows for
the product (other grades, other columns of a multi-town table). They break ties (confidence `low`), raise it (`high`:
a local reference agrees, or 3+ rows of the report need the same repair), or veto it (`conflict`).

Owner's rules (2026-12-09), now built in:
- a printed lone 0 ("0", "15@00", "25 to 00") is `missing_print`: flagged, never repaired;
- a '?' is filled only when it is the last digit of its number, with a round digit (5 after 2 or 7, giving 25/75;
  otherwise 0; after a two-digit whole number, ½: "12?c" -> 12½c), confidence `inferred`; a leading or middle '?',
  '?' before a fraction, or a fill that breaks the range ("7to7?") is flagged `illegible`;
- only factors of 10/100 and unit conversions (plus deterministic re-parses) are candidates.

Nothing transcribed is overwritten: the script adds `repaired_value` (dollars per `repaired_unit`), `repaired_std`
(per the product's standard unit), `repair_type`, `repair_confidence`, `repair_note` (the candidate readings and their
distance from the reference) and the second reading's text where the issue was read twice (`check_price_text`).

## Prevalence

All 337,828 first-reading rows: 323,826 have a reference (14,002 do not: no product or no unit). 273,492 (84.5% of
those) are in band as parsed. Of the rest: 22,490 are products too heterogeneous for a cross-town reference ("other",
seeds, hides, lumber, fish, ...: counted, not repaired), 10,635 are out of band with no candidate reading in band
(mostly 1.5-3x off: grades, retail vs wholesale, odd units: not misreadings of the kinds above), 4,873 ambiguous,
2,347 illegible, 907 missing prints, 159 conflicts, and **9,197 repaired** (3,929 high, 1,104 medium, 2,998 low,
1,166 inferred '?' fills). Factor-10 shifts are always `low` (hand check below).

Benchmarked products only (Chicago/NY reference; 79,515 rows), share of rows:

| outcome | 1870s | 1880s | 1890s | 1900s | 1910s | 1920s | all | rows |
|---|---|---|---|---|---|---|---|---|
| in band as parsed | 88.1 | 88.8 | 87.1 | 90.0 | 93.7 | 88.6 | 89.5 | 71,143 |
| unit mismatch | 3.75 | 4.46 | 5.11 | 4.00 | 2.54 | 4.93 | 4.05 | 3,224 |
| '?' last digit filled | 0.58 | 0.70 | 0.47 | 1.29 | 0.23 | 1.83 | 0.76 | 604 |
| '?' flagged (illegible) | 1.57 | 1.46 | 1.12 | 1.20 | 0.47 | 0.09 | 1.13 | 900 |
| range without separator | 0.23 | 0.23 | 0.92 | 0.25 | 0.12 | 0 | 0.37 | 298 |
| fraction (parser) | 0 | 0.01 | 0.63 | 0.21 | 0.05 | 0 | 0.22 | 178 |
| decimal shift x10 | 0.13 | 0.10 | 0.10 | 0.27 | 0.31 | 0.55 | 0.20 | 158 |
| cents/dollars x100 | 0.08 | 0.04 | 0.13 | 0.28 | 0.08 | 0.09 | 0.15 | 121 |
| lone 0 (missing print) | 0.15 | 0.05 | 0.21 | 0.05 | 0 | 0 | 0.09 | 75 |
| ambiguous | 1.80 | 0.90 | 1.78 | 0.87 | 0.66 | 1.46 | 1.20 | 952 |
| out of band, no candidate | 3.50 | 3.18 | 2.34 | 1.42 | 1.82 | 2.37 | 2.22 | 1,769 |
| conflict / unparsed | 0.16 | 0.10 | 0.13 | 0.14 | 0.03 | 0.09 | 0.12 | 93 |

Unit mismatches are cattle (1,507) and hogs (1,214) quoted per lb; the dropped-decimal case ("275") is folded into
cents/dollars and is negligible (the parser already handles bare "275" for flour, wheat, coal). Other products
(cross-town reference): 0.96% unit mismatch, 0.27% x10, 0.19% cents/dollars, 0.17% range, 0.23% '?' filled, 0.59%
'?' flagged, 0.23% missing prints (full tables in `prevalence_by_decade.csv`, `prevalence_by_reference.csv`).

Text shapes (all rows, independent of any reference, `text_shapes.csv`): '?' 1.6%, bracketed guesses 3.2%, fractions
8.4%, ranges 29%, bare numbers 20%, "a bb" pairs 9.7% (mostly "$1 25" dollars-cents, correctly parsed).

## The 0.2-2x Chicago filter

At row level the filter used in `scripts/elevator_rents/rents.py` and `scripts/caps_downgrading/town_grades.py`
(town price outside 0.2-2x Chicago, same commodity-month) drops 5,140 of 77,669 benchmarked rows (6.6%). The repair
brings 3,624 of them (70%) back into 0.2-2x: 2,549 high confidence, 419 medium, 656 low; **2,968 (58%) at high or
medium confidence**, the ones I would use. By product: cattle
1,513/1,822, hogs 1,142/1,393, corn 417/806, wheat 171/290, butter 128/216, oats 87/181, potatoes 96/344, eggs 70/88.
By type of the dropped rows: unit mismatch 2,919 (2,476 high/medium), range 297, fraction 150, x10 158, cents/dollars
121; not rescued: 861 ambiguous, 403 no candidate, 75 conflict, 156 inside the repair tolerance but outside 0.2-2x.
(The panel also drops rows earlier, with the 8x `price_check` and the 0.25-4x product-decade median; most livestock
per-lb rows are dropped there already, so the gain in the analysis panel is of the same order but not identical.)

## Validation

Second readings: 98 repaired '?' fills have an independent second reading with a number: it matches the filled value
exactly in 32 (within 10%: 41). The fill is a guess by construction (hence `inferred`); the second reading often
read the digit outright, so where a check reading exists it should be preferred. For unit repairs the second reading
gives the same number (389 of 422), as expected: the print is right, the unit is the error.

Adjudicated items (`claude/adjudicate-cheap` output/cost_tests/adjudication.csv; 12 price items relevant, table in
`adjudication_check.csv`): 8 correct (5 correct flags, the "7,0?" fill, Dried Apples "0" flagged as missing, "1 50
1 60" read as a range), 2 safe flags (the print is legible but the rule abstains), 2 wrong '?' fills (48 read 40, 13
read 10; both marked inferred, off by 17-23%). No item was given a wrong factor-of-10 or unit.

Images (44 repaired rows read on the LoC page images, crops through the shared rate limiter `scripts/loc_rate.py`;
`validation_images.csv`):

| repair | confidence | right | wrong | can't tell |
|---|---|---|---|---|
| unit mismatch | high / medium | 10 | 0 | 1 |
| cents/dollars | high / medium | 5 | 0 | 0 |
| range without separator | high / medium | 5 | 0 | 0 |
| fraction | high | 4 | 0 | 0 |
| unparsed bare number | high | 2 | 0 | 0 |
| **all high / medium** | | **26** | **0** | 1 |
| x10 shift | low (was high for 4 of them) | 2 | 4 | 0 |
| unit mismatch / fraction | low | 2 | 2 | 0 |
| '?' last digit filled | inferred | 3 | 2 | 2 |

The four x10 errors: a product misclassified ("N.O. 13@14" is New Orleans sugar per lb, read as molasses per gallon),
a fraction bug combined with a unit taken from "200 to 250 lbs" (hogs $4.47½@4.52½ per cwt, repaired to $5.00 instead
of $4.50), and two prices printed as transcribed (onions 20c a bushel, sweet potatoes 7c a pound) that the reference
found odd. So factor-10 shifts are demoted to `low` in the script. The two low unit errors are flour "per sack" read
as per bushel (the sack is not among the candidate units). The '?' fills are guesses by design: 20 read 25, 20c read
25c (the 5-after-2 rule), so `inferred` values should not be used where a second reading exists.

## Recommendation

- **Use the high and medium repairs** (5,033 rows; 26/26 right on the images) as a new column in the panel instead of
  dropping those rows, and keep the 0.2-2x filter for what is left. That recovers 2,968 of the 5,140 rows the filter
  drops now (58%), almost all livestock quoted per pound.
- **Fix the parser rather than repairing its output** (`scripts/markets/commodities.py`): fractions after decimals or
  after dollars-and-cents (1,314 rows, 0.4%, many in band and so silently wrong by up to 10x), two numbers without a
  separator as a range, and units read from weight classes in the grade ("over 200 lbs", "test 59 lbs": 702 livestock
  rows get unit lb). Then re-run this script; the unit, range and fraction repair counts should mostly disappear.
- **Livestock default unit**: a bare cents price for cattle, hogs, sheep and calves ("5c", "3a3½c") is per pound; the
  default per-cwt unit is what makes them look 100x too low. A rule in `commodities.standardize` (cents-marked
  livestock price -> lb) would replace the 3,224 benchmarked unit repairs with a deterministic reading.
- Do not use `low` (ties broken by the town's own prices, factor-10 shifts: 4/10 right) or `inferred` '?' fills (3/5)
  in estimation; keep them for review. Leading/middle '?' and lone printed zeros stay missing.
- What this cannot fix: 10,635 rows 1.5-3x off with no discrete explanation (grades, retail vs wholesale, sacks,
  local units) and 4,873 ambiguous ones (two units equally plausible, e.g. flour per barrel vs per 100 lb at a factor
  1.96). These are not transcription errors of the kinds asked about.

Re-run: `python3 scripts/markets/commodities.py flatten --results <queue-state results/market_local> --out P.csv.gz`
then `python3 scripts/markets/price_repair.py --prices P.csv.gz --chicago <rail-price-regs chicago_benchmarks.csv>`
(about 3 minutes; `--all-rows FILE` writes every row with the repair columns).
