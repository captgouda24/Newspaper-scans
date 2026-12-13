# Freight rates printed in newspapers: systematic probe (Dec 2026)

Question: can newspaper-printed railroad rates supply freight for towns that have no state tariff (e.g. Pennsylvania, West Virginia), or for the whole country?

## What was done
1. **Scan.** `scripts/freight/news_rates_scan.py` read every article in American Stories (https://huggingface.co/datasets/biglam/AmericanStories-parquet, article-level OCR of Chronicling America), 1900–1925, about 25 GB.
   - It kept ±350-character windows around freight/rate words that also contain a commodity word, a number with a money or weight unit, and a rail word.
   - Output: `data/freight/news/snippets_<year>.csv.gz`, 35,780 windows.
   - It also counted articles per paper and year: `denoms_<year>.csv.gz`.
   - A second pass (`--class`) kept windows with class-rate words ("first class", "less than carload") and no commodity word: `classsnip_<year>.csv.gz`.
2. **Extract.** `scripts/freight/news_rates_extract.py` pulled each number-with-unit near "rate"/"freight" and a commodity: 7,646 statements (`data/freight/news/rate_statements.csv.gz`).
   - Flags mark ocean/lake/express, customs duties and market quotes.
   - "Usable" means a per-unit rate (per 100 lb, bushel, ton, car, bale, head or barrel) with none of those flags: 1,589.
   - Coverage tables by paper, year and candidate region: `output/freight/news/`.
3. **Hand coding.** I read and coded two sets:
   - a random sample of 80 usable statements (`data/freight/news/coded_sample80.csv`)
   - all 59 unique candidate-region statements on farm or staple goods outside Washington DC (`data/freight/news/coded_region_pilot.csv`)

## Results

**National sample (80 usable statements):**

| | share |
|---|---|
| A railroad freight rate or rate change | 63/80 (79%) |
| ... on a farm product or store staple (grain, hay, cotton, livestock, flour, meal, sugar, potatoes) | 22/80 (28%) |
| ... that applies to the paper's own town or district | 11/80 (14%) |

Coal rates dominate the rest. Bare "N cents" items (1,925 after filters, not in "usable"): in a sample of 30, about 14 were rail rates and about 3 were town-applicable farm or staple rates.

Rough national yield: about 1,589 × 0.14 + 1,925 × 0.10 ≈ 400 town-applicable farm or staple rate statements over 26 years, from about 278 papers that have any farm or staple statement. That is a few per paper over the whole period. Items cluster in the West (Arizona, Colorado, Alaska), Alabama, and 1921–22 (the rate-reduction debates).

**Candidate regions** (papers within 150 miles of each center, excluding Washington DC dailies, which carry national rate news):
- **Augusta:** American Stories has no Georgia papers for 1900–1925, so there are zero items.
- **Charlotte, Richmond, Harrisburg, Huntington:** 59 unique farm or staple statements, of which about 15 are town or regional rail rates over 26 years:
  - Delaware peninsula papers (Milford, Middletown, Wilmington), in the Harrisburg and Richmond circles: a corn and wheat schedule effective March 1, 1906; a Dover–New York rate cut; Dover–Philadelphia potato carload rates; potato freight per barrel.
  - West Liberty, KY (Huntington circle): sugar freight 40¢/100 lb (1918).
  - Mount Sterling, KY: freight 32¢/100 lb (1901).
  - Wilson, NC: Warsaw–Wilson 5th class 25¢ and leaf tobacco 28¢/cwt (1921).
  - Scotland Neck and Roanoke Rapids, NC: lime and limestone freight per ton (1922–23).

**Class-rate pass** (windows with "first class" or "less than carload" wording and no commodity word): 1,973 windows nationally, 128 in the candidate regions (excluding DC). Most are passenger fares and excursion or steamer ads. About 5 are useful:
- Milford Chronicle and Wilmington, Nov 1910: PRR class rates from Milford to New York, old and new, effective Dec 1910. This recovers the item found earlier by hand, which is a small recall check.
- Wilmington, Jan 1918: the proposed increase per class (first to sixth), also applied to through rates from Wilmington.
- Wilson, NC, Dec 1921: a 10% reduction on rates to North Carolina from points in the north, effective Jan 18.
- Wilson, NC, Feb 1922: carriers asking the ICC for $1.85 first class per 100 lb from Cincinnati, Louisville and other points west. This is direct evidence on the basing-point through rates into the Carolinas (threat 2 in the plan).

**Accuracy check against a tariff.** Birmingham Age-Herald, 1903-04-05: the Central of Georgia hauls grain and hay in carloads 10 miles at "55 cents per hundred" (OCR for 5½), against 11¢ in Alabama. The Georgia Standard Tariff in force that year gives 5¢ for Class D (grain, hay) and 5½¢ for Class C at 10 miles. So the paper has the right magnitude and comparison but may quote the neighbouring class.

## Verdict
- Newspaper rates **cannot** supply freight for town panels in the candidate regions, or systematically anywhere: the yield is far too low.
- They are a **useful supplement** for:
  1. dating local rate changes and schedule revisions (e.g., Delaware 1906; NC 1921–22)
  2. occasional town anchors in states without commission tariffs
  3. evidence on how intermediaries priced, e.g. Food Administration rules of 1918 printed in local papers. West Liberty, KY and Thurmont, MD papers give retail sugar as wholesale + freight + capped margin, and wholesale grocer margins of 25¢/100 lb plus freight. This is a lead for the retail-margin test: county "fair price" lists, 1917–19.

## Caveats
- American Stories is a subset of the Chronicling America pages and has no Georgia papers in this period. Papers available only on loc.gov were not searched; a loc.gov full-text search restricted to the candidate-region titles is the next check.
- Recall is unknown. Statements phrased without "rate"/"freight" near the number, or badly OCR'd, are missed. Retrieval needed a commodity word (main pass) or a class word (class pass).
- Hand coding was done by one reader (me) without a second coder.
