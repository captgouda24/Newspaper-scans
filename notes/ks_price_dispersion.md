# Kansas county price dispersion, 1874-1922: real compression or a change in the Board's method?

Branch `claude/ks-dispersion`, 2026-12-14. Aggregate numbers only. The county values of ICPSR 7594 are private (ICPSR terms) and are
not in this branch. The code is in `output/ks_dispersion/code/`. It reads the private panel from the owner's machine; the panel is not committed.

Figure: `output/ks_dispersion/ks_dispersion.png`. Top row: cross-county sd of the Board's county prices (blue), with the newspaper cross-town sd for Iowa and Nebraska. Bottom row: the Board's east-west slope.

## Short answer

1. **Wheat: the compression is real.** It is not a change of method.
   - The cross-county sd of winter wheat falls from about 7 cents (1874-89) to 4.3 (1890-1906) and 3.1 (1907-22).
   - It falls by the same amount on a fixed set of 68 counties.
   - It shows in every robust measure: IQR 10 to 7 to 4 cents; median absolute deviation 5 to 3 to 2.
   - Newspaper buying prices compress in the same direction, in Kansas and in Iowa and Nebraska.
   - I found no statement of a new valuation method. The Board's county price has the same construction in every year: county value = bushels × one whole-cent county price.
   - Rounding to 5 cents changes about 1888 and 1894, not 1907. It is too small to matter.
2. **Corn: the compression in cents mostly is not there.** After dropping county-years more than 50% from the year's median, the corn sd is flat at about 4 cents (3.9 / 4.2 / 3.7), and the median absolute deviation is 2 cents in every era.
   - The fall in the corn sd in cents comes from tails before 1890. These are 67 county-years in frontier counties of the west (median longitude −99.3), priced 50% or more above the state median. They look like corn-deficit areas that bought corn in at Kansas City price plus freight. They are gone after 1890.
   - The sharp drop in the corn CV around 1907-08 comes from the price level: the state mean rises from 36 to 57 cents while the sd stays at about 4 cents.
3. **Timing of wheat.**
   - It falls in two steps: the 1880s to the 1890s, then about 1904-1914 (sd 4.1 for 1900-06, about 3.0 for 1907-13, 1.5 in 1914).
   - In wartime, 1915-20, the sd is back to about 5 cents, with prices doubled, so the CV stays low.
   - The east-west wheat gradient falls from +2.3 cents/degree (1874-89) to +1.5 (1890-1906) to +0.6 (1907-22). Wheat is dearer in the east.
   - Within 1907-22, the gradient is about 0 in 1915-17 and 1921-22, and jumps back to about +1.8 in 1918 and 1920. Those are the two years of general freight-rate increases (USRA, June 1918; Ex parte 74, August 1920).

## 1. Did the Board's method change?

### What the Board and the codebook say

- **Codebook (ICPSR 7594, `cb.txt`), on the 1873 report:** "market prices of all crops were obtained from the averages paid by milling companies and other wholesale dealers."
- **Codebook, on the system adopted for the 1874 report:** "The average yield was obtained through county correspondents and, when practicable, from those running threshing machines. The value of the crops was obtained from milling companies, wholesale dealers and other reliable sources."
- **Codebook, on later years:** "This system of reporting remained substantially unchanged until 1924." In 1924 the Board began joint work with the USDA crop estimates division.
- **Codebook, how prices are built:** price = total value of the crop / bushels.
  - Where the bushels are zero, ICPSR filled the price with a fitted value. **These rows must be dropped.** Here I drop every county-year with fewer than 5,000 bu.
  - Table 5: total value of field crops comes from the County Tables in 1874-1907 and 1909, not the summary tables. Table 8 lists missing returns filled with zeros or the previous year (1874-1902). None of this falls near 1907.
- **1883-84 biennial** (IA `kansasagricultur9418kans`, leaf 20, printed p. 7-8): the Board thanks "the county clerks, the county superintendents of public instruction, the volunteer and legal correspondents of the Board, for much of the information relating to their respective counties."
- **1893-94 biennial** (IA `kansasagricultur1491kans`):
  - Livestock tables are headed "Table showing the numbers returned by assessors in March, and values given by correspondents in October, for 1893 and 1894" (first at leaf 23).
  - The crop tables say only "acres, product and value of field crops."
  - The secretary changes: "At the annual meeting of the Board in 1894, Hon. Martin Mohler retired, after six years ... as its Secretary"; F. D. Coburn follows (leaf 20, printed p. 8). E. W. Longshore is the chief clerk "especially in charge of the very important statistical work."
- **1879 Q4 quarterly** (IA `quarterlyreporto00unse`, leaf 10): acreage "as estimated by our monthly correspondents."
- **1917-18 biennial** (IA `kansasagricultur2621kans`):
  - The volume has no statement on how crops are valued.
  - It reports "As to prices in 1918, wheat averaged about $2 a bushel ..." (printed p. xii).
  - Statistical work is under I. E. Davis, assistant secretary (p. xv).
- **The Board's crop bulletins as reprinted in the *Kansas Farmer*** (K-REx). I read 166 December and January issues for 1887-96 and 1903-11. Every bulletin from 1903 to 1908 uses the same term, "home value":
  - 1903-12-10: "final returns of the state's agricultural, horticultural, and live-stock products and their (home) values."
  - 1904-12-01: winter wheat "Its home value is given as $51,149,917."
  - 1906-12-06: "a home value of $65,178,712."
  - 1907-12-12: corn "its home value $63,040,743."
  - 1908-12-19: "The average value per bushel this year was above 83 cents, the highest since 1881."
  - No issue mentions a new valuation method in 1905-09.
- **Not read: the prefaces of the 1889-90, 1891-92, 1905-06 and 1907-08 biennials.** They are on HathiTrust only, and babel.hathitrust.org answers scripts with a Cloudflare challenge. Those prefaces are the remaining place a method statement could be. To check them, open coo.31924089848067 (1905-06) and coo.31924094269432 (1907-08) by hand.

### What the numbers show (`board_yearly_clustering.csv`, `board_era_medians.csv`)

| | wheat 1874-89 | wheat 1890-1906 | wheat 1907-22 | corn 1874-89 | corn 1890-1906 | corn 1907-22 |
|---|---|---|---|---|---|---|
| county-years where value/bu is a whole cent | 97% | 98% | 99.5% | 98% | 97% | 99% |
| prices on a multiple of 5 cents (20% if random) | 0.69 | 0.34 | 0.31 | 0.48 | 0.40 | 0.31 |
| distinct prices in a year | 18 | 18 | 13 | 14 | 18 | 14.5 |
| share of counties at the modal price | 0.19 | 0.17 | 0.18 | 0.28 | 0.20 | 0.18 |
| neighbours (<42 mi) with an identical price | 0.22 | 0.15 | 0.18 | 0.27 | 0.16 | 0.20 |
| non-neighbours with an identical price | 0.09 | 0.07 | 0.10 | 0.13 | 0.09 | 0.10 |
| correlation of a county's residual with its neighbours' mean | 0.47 | 0.37 | 0.55 | 0.76 | 0.65 | 0.69 |
| residual autocorrelation, year to year | 0.28 | 0.22 | 0.18 | 0.40 | 0.33 | 0.28 |

- **The construction never changes.** In every era the Board assigned each county one whole-cent price and multiplied it by bushels. Nothing like a formula or a district price appears.
- **No district imputation.** Neighbours share a price about twice as often as non-neighbours, at the same ratio in every era. There are no blocks of contiguous counties with identical prices, which a district price would produce. The neighbour correlation is the smooth spatial pattern you would expect from freight.
- **The visible changes are in rounding, and they come early.**
  - 1874, 1876-77, 1881 and 1885-87 are almost all on multiples of 5 cents. Wheat in 1887 has only 4 distinct prices.
  - Rounding drops in 1888 (Mohler becomes secretary) and again from 1894 (Coburn).
  - Nothing changes in 1905-09: multiples of 5 are 0.24 in 1906, 0.35 in 1907, 0.31 in 1908.
  - Rounding to 5 cents adds only about 1.4 cents of sd, against the 7.2 to 3.1 cent fall.
- **The Board did not copy forward.** If it had carried last year's relative prices, residuals would persist. Persistence is low and falls over time.

### Board prices against our newspapers in the same county (`news_vs_board_matched.csv`)

The test pairs Kansas town quotes (October-January mean, crop year) with the Board's price for the town's county in the same year. Deviations are from the year mean.

| | era | pairs | sd news | sd Board | corr | slope of news on Board |
|---|---|---|---|---|---|---|
| wheat | 1874-89 | 70 | 8.6 | 6.7 | 0.51 | 0.66 |
| wheat | 1890-1906 | 69 | 5.8 | 3.0 | 0.50 | 0.95 |
| wheat | 1907-22 | 39 | 4.8 | 2.1 | 0.30 | 0.67 |
| corn | 1874-89 | 58 | 5.6 | 6.0 | 0.84 | 0.80 |
| corn | 1890-1906 | 76 | 4.0 | 3.0 | 0.51 | 0.68 |
| corn | 1907-22 | 31 | 3.9 | 3.0 | 0.43 | 0.56 |

- The newspaper towns compress as well: wheat 8.6 to 5.8 to 4.8 cents.
- A one-cent Board deviation maps into 0.6-0.95 cents of newspaper deviation in every era. If the Board had begun to shrink county prices toward the state price, this slope would rise above 1. It does not.
- The Board's sd is smaller than the newspapers'. A county average over the year and over several buyers should be smoother than one town's quote.
- Samples are small: only 9-19 Kansas towns.

## 2. Our newspapers (`news_state_month_dispersion.csv`, `news_state_year_dispersion.csv`)

**Source.** HF `market_local/dataset/latest`, build 2026-12-13.
- Rows: `analysis_default == 1`, per bushel, home-town quotes.
- Dropped: stale, duplicate, years-ago, spike and out-of-band rows; ear corn; spring wheat in Kansas.
- A town's monthly price is the median of its quotes.

Two measures:
- (a) Within one state-month (5 or more towns): the sd across towns. Era medians are shown.
- (b) A town-year effect: the town's mean deviation from the state-month mean (3 or more months), with the sd taken across 5 or more towns. This one is comparable to the Board's annual county price.

| | | (a) within month: months, towns, sd, CV, slope | (b) town-year: years, sd, CV |
|---|---|---|---|
| Iowa wheat | 1870-89 / 1890-1906 / 1907-22 | 47, 5, 6.9, .106 / 66, 5, 5.3, .083 / 58, 5, 5.2, .060 | 7.2, .096 / 3.9, .058 / 2.9, .039 |
| Nebraska wheat | same | 50, 6, 6.6, .109 / 179, 10, 4.4, .079 / 186, 9, 6.1, .060 | 4.2, .079 / 3.3, .054 / 4.2, .043 |
| Kansas wheat | same | 47, 5, 10.2, .119 / 21, 5, 7.1, .102 / 1 month only | 5.1, .070 / 5.7, .079 / 3.4, .046 (1 year) |
| Iowa corn | same | 24, 5, 4.5, .119 / 90, 7, 4.3, .111 / 95, 6, 5.6, .096 | 3.1, .076 / 4.1, .096 / 3.7, .062 |
| Nebraska corn | same | 36, 5.5, 2.9, .108 / 164, 11, 3.0, .101 / 187, 10, 5.0, .091 | 2.3, .092 / 2.7, .086 / 3.3, .065 |
| Kansas corn | same | 13, 5, 4.2, .113 / 45, 5, 3.9, .116 / none | 3.5, .150 / 3.2, .086 / 2.5, .062 (1 year) |

- **Wheat compresses in the newspapers too.**
  - The CV falls in all three states: about 0.11 to 0.08 to 0.06 within a month.
  - In cents it falls clearly in Iowa and Kansas. In Nebraska it falls by 1906 and then comes back in the wartime years.
  - The Kansas east-west wheat slope in newspapers (within month) falls 5.1 to 2.6 cents/degree. The Board's falls 2.3 to 1.5 over the same years.
- **Corn in the newspapers is flat or rising in cents.** Its CV falls slowly, which again is the price level. This matches the Board once the frontier tails are trimmed.
- **Timing.** The newspapers have too few Kansas towns after 1906 to date a break: one month with 5 or more towns. In Iowa and Nebraska wheat falls gradually from the 1880s, with no step at 1907.
- **Kansas coverage is the limit.** Only 28-29 Kansas towns have usable corn or wheat series in the whole build.

## 3. Candidate explanations and their timing

What the project already has, and what it shows:

| candidate | timing | evidence | fits |
|---|---|---|---|
| **Rail network fill-in** (`data/national/town_rail_arrival.csv.gz`) | Kansas GNIS places on rail by the Atack benchmark year: 433 (1875), 567 (1880), 821 (1885), 1,551 (1890); after that almost unchanged (1,572 in 1905, 1,607 in 1911). West of 99°W: 31, 87, 94, 260, then flat. | Network complete by about 1889-90 | The **first step** (1880s to 1890s) in wheat, and the end of the corn frontier premium. It cannot explain anything after 1890. |
| **Market access / freight to Chicago** (`data/market_access/county_ma_1870_1920.csv.gz`, Donaldson-Hornbeck network with fixed 1890 costs) | Same as above: network-driven | County absolute residual from the longitude fit on log MA, with year FE, controlling log bushels, lon and lon² (`county_absres_on_ma.csv`). Wheat 1874-89: −1.82 cents per log point (se 0.35). 1890-1906: −0.03 (0.27). 1907-22: −0.19 (0.40). Within county (county and year FE): wheat −1.79 (0.31); corn −0.29 (0.23). Number of rail places adds nothing (wheat −0.004, se 0.13). | Poorly connected counties had noisier prices **only before 1890**. Market access does not explain the later step. |
| **Freight-rate levels** | Kansas distance tariff 1893; Elkins Act 1903; Hepburn Act (June 1906); Mann-Elkins 1910; USRA +25% (June 1918); Ex parte 74 (August 1920); cuts in 1921-22 | Wheat gradient: about 1.4 cents/degree for 1900-06; about 0.9 for 1907-14; about 0 in 1915-17; 1.8 in 1918 and 1.9 in 1920; about 0 in 1921-22 (`board_yearly_aggregates.csv`) | Suggestive. The gradient steps down at 1907 and jumps in both years of a general rate increase. It is a pattern in yearly coefficients, not a test. |
| **Kansas rate and elevator laws** (`claude/terminal-grades:data/rail_laws/laws.csv`) | Board of Railroad Commissioners re-created 1901. The **1905 package**: elective Board with supervision of all freight schedules (ch. 340), side-track rights for any elevator of 10,000 bu or more within ¼ mile of a station (ch. 350, 351), car distribution without discrimination (ch. 345), rebate ban. State grain inspector 1897. Public Utilities Commission 1911. | Dates only | The 1905 elevator side-track and car-supply rights, plus Hepburn's rebate enforcement, are the best-timed candidates for the 1907 step in wheat. They make entry by independent buyers easier at every station. Not yet tested by county. |
| **Farmers' co-ops and elevator entry** (Grain Dealers' Journal dateline counts, `data/entry/journal_dateline_counts.csv`) | Kansas items with a "farmers" keyword per GDJ issue: about 2 a year in 1903-12 (1.8-3.5); 4.9 (1913), 7.3 (1914), 12.1 (1915), 12.4 (1916), 9-13 (1917-19). Iowa surges earlier (5.6 in 1906). | Counts by state and year only; the item-level parse (`gdj_news` task) has not been run | Fits the **continued** fall to 1914 (wheat sd 1.5). It is too late for 1907. |
| **Interior mills and Gulf export** | Not in the project | — | A gradient falling to about 0 is what you would expect if central and western Kansas wheat stopped pricing off Kansas City: Wichita, Hutchinson and Salina mills, or Galveston export. Unverified. |
| **Telephone, rural free delivery** | No county data in the project. `notes/literature.md`: "No US paper found on RFD, telephone or ..." | — | Not testable here. Farm telephones in Kansas spread about 1902-12, which overlaps the 1907 step. |
| **Wheat grading** | Kansas state grain inspection from 1897; US Grain Standards Act August 1916 (wheat grades 1917) | Grade-share series for Chicago are on `claude/terminal-grades` | Too early (1897) or too late (1917) for the 1907 step. Possibly part of the 1915-22 flattening. |

**County cross-section** (`county_rail_corr.csv`). The test correlates each county's mean residual from the longitude fit, and its mean absolute residual, with rail measures, by era.
- The signed residual is barely related to first-rail year, rail places or market access (|r| ≤ 0.23). The one exception is corn 1890-1906: r = −0.47 with log market access.
- The absolute residual is strongly related to low market access before 1907: corn r = −0.39 and −0.74; wheat −0.40 and −0.33.
- In 1907-22 the absolute residual is barely related to market access (corn −0.20, wheat −0.14).
- So remote counties had idiosyncratic prices until the 1900s, and that difference disappeared.

## Caveats
- The figures in the brief (corn sd 5.9 to 3.9; corn slope −1.39) include tiny and outlying county crops. With 5,000 bu or more and a 50%-of-median trim, corn is flat in cents. Wheat compresses with or without the trim.
- Newspaper Kansas coverage after 1906 is thin. Iowa and Nebraska carry the newspaper comparison.
- The Board's 1905-08 method prefaces were not read (HathiTrust only).
