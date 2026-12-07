# Linking goods: the commodity lookup for `market_local`

Transcribers record exactly what the paper printed: "Wheat, No. 2 red", "XX Spring Wheat Flour", "Turkies",
"Y. Hyson", "N. O.", priced as "90@$1.00" or "1 20a1 25" with or without "per bush.". The 6,370 results finished by
2026-12-07 hold 92,884 local price rows under **2,497 distinct commodity names**. To compare towns and dates, each row
needs to say which good it is, in which form and unit, and what it cost in dollars. That is done after transcription,
by `scripts/markets/commodities.py`, from rule tables in `data/ref/`. No transcribed field is ever changed.

## What each row gets

| Field | Example | From |
|---|---|---|
| `product` | `flour_wheat` | `commodity_rules.csv`: ordered regexes on the commodity name, first match wins |
| `family` | `wheat` | same rule. Links related goods: wheat, flour, graham, bran all have family `wheat`; hogs, hams, lard, mess pork have family `hogs`; cattle, beef, hides, tallow have family `cattle` |
| `group` | `mill_products` | same rule. 16 broad groups (grain, mill_products, feed, livestock, meat, dairy, poultry, produce, seeds, groceries, hides_wool, fuel_building, ...) |
| `matched_by` | `name:240` | which rule matched: `override`, `name:<order>`, `section:<order>` (name meaningless alone, e.g. "Imperial" under TEAS), `fallback:<order>`, `ditto`, `none` |
| `variety`, `form`, `grade`, `crop`, `channel` | `spring`, `shelled`, `no2`, `new`, `retail` | `commodity_attributes.csv`, on commodity + grade text |
| `unit`, `unit_qty`, `unit_source` | `bbl`, `0.5`, `per` | printed unit (per text, then grade, then price), else the product's usual unit (`default`) |
| `usd_lo`, `usd_hi`, `usd` | `0.90`, `1.00`, `0.95` | price text parsed to dollars |
| `price_flag` | `ok` / `inferred` / `no_price` / `illegible` / `unparsed` | `inferred`: a bare number ("62") read as cents or dollars |
| `price_check` | `ok` / `high` / `low` | within 8x of the product's typical price in that unit, or not: a unit mix-up or misreading to look at |
| `side_std`, `side_source` | `buying`, `section` | the row's side, else from a section or heading ("Buying prices for country produce", "Retail prices") |

## The tables

- `data/ref/commodity_rules.csv`: about 150 rules. **Order matters**: specific before general (buckwheat flour before
  buckwheat before flour before wheat; hides and pelts before meats and livestock; straw and hay before grains).
  Patterns use word boundaries to avoid substring traps (strawberries are not straw, gooseberries not geese,
  cottonwood not cotton, pecan not can, egg plant not eggs). Section rules (scope `section`) handle names that only
  mean something under a heading: tea and coffee grades, sugar grades ("White", "Brown"), fish, nuts. `fallback`
  rules catch a few names after the section ("New Orleans" is molasses unless a section says sugar).
- `data/ref/commodity_attributes.csv`: variety (spring/winter/red/white wheat, creamery/dairy/country butter, Rio/Java
  coffee, tea kinds, fish kinds, fur animal), form (live/dressed, shelled/ear, green/salted/dry hides,
  washed/unwashed wool, sugar-cured/smoked meats, pared/evaporated dried fruit), grade (No. 1-4, choice/medium/common,
  flour X grades, heavy/light), crop (new/old), channel (retail/wholesale).
- `data/ref/commodity_overrides.csv`: hand fixes, name -> product, beating the rules. Empty for now.
- `data/ref/commodity_lookup.csv` (generated): every name seen, with rows, issues, product, how matched and an example
  of the raw spelling. **This is the table to review**: sort by `n_rows` and check the products.
- `data/ref/commodity_products.csv` (generated): one line per product with family, group, usual unit (the most common
  printed unit when 20+ rows print one and it is over half; `unit_basis` says which), and the typical price in that
  unit (median of prices that print the unit and mark cents or dollars).

## How prices are read

- A cents mark (`c`, `cts`, `¢`) or a decimal point (`.18`, `1,50`, `1 30` = 1.30) fixes the unit. `$1 25c.` is $1.25.
- Ranges (`@`, `a`, `to`, dash) are split and each side read on its own: `90@$1.00` is 0.90 to 1.00; `$1.10 to 115`
  is 1.10 to 1.15.
- A bare number ("62", "6") is read as cents or dollars, whichever is nearer the other side of its range, else
  nearer the product's typical price in the row's unit: 62 on wheat is 62 cents, 6 on flour is $6.
- "3 for 25c" is the price of one. "None in market" and the like are `no_price`; any `?` is `illegible`.

## Coverage on the 2026-12-07 results

- 99.5% of rows get a product: 98.7% by name, 0.8% by section heading, a few by fallback. The rest (about 420 rows,
  190 names) are mostly flour brands of one store (Camp, Randall & Co.'s "Florence", "Empire", "Atlantic"), dry goods
  and odd one-offs.
- The top 200 names cover 86% of rows and the top 500 cover 94%; those were checked product by product.

## Known limits

- **Unit when none is printed.** About 60% of rows print no unit; they get the product's usual unit. That's right for
  most (wheat per bushel, butter per pound) but not all: dried peaches are often quoted per bushel without saying
  so, fish by the kit or half barrel, flour by the barrel or the sack. `price_check` = `high`/`low` marks most such
  rows; don't convert their prices across units without checking.
- **Ambiguous short names** depend on the section; without one, "Calf" (live calf or calf skin), "Lamb" (live or meat)
  and "Cream" (retail cream or butterfat) take the more common reading.
- **Brands** (flour mills, coffee brands) are matched only where they include a telling word (Mills, Patent, XXX).
- Buying versus selling is often unspecified (about 69% of rows); context fills some of it.

## Commands

```
python3 scripts/markets/commodities.py build      # regenerate lookup + products tables; prints unmatched names
python3 scripts/markets/commodities.py flatten    # output/market_local/prices.csv.gz, one row per price
python3 scripts/tests/test_commodities.py         # unit tests (real transcriptions)
```
Both commands read the queue worktree (`~/.newspaper-queue/results/market_local`, or `--results DIR`). After adding a
rule: run the tests, run `build`, check the names that moved in `commodity_lookup.csv`, and commit the rules and the
regenerated tables together.
