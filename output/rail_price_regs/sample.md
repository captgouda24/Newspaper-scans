# Sample

Price rows (market_local, first readings):

- rows_all: 185,122
- rows_9_products: 47,169
- dropped_illegible_or_unparsed: 1,939
- guessed_bracket_digits: 109
- rows_used: 38,278

Analysis panel: 27,515 issue x product observations (median log price of the issue's rows), 4,500 issues, 161 papers, 113 towns, 1870-1922.

| product | obs | towns | obs with Chicago/NY benchmark |
|---|---|---|---|
| butter | 3,879 | 108 | 1,308 |
| cattle | 1,442 | 64 | 1,442 |
| corn | 3,690 | 103 | 3,690 |
| eggs | 3,813 | 103 | 1,174 |
| hay | 1,797 | 70 | 0 |
| hogs | 2,202 | 84 | 2,202 |
| oats | 3,798 | 101 | 1,396 |
| potatoes | 3,097 | 93 | 792 |
| wheat | 3,797 | 101 | 3,797 |

Towns with prices before and after first rail arrival (2 km). Strict: a price dated before the bracket's lower year L and one after its upper year U. Generous: prices on both sides of the bracket midpoint. Exact: before and after a hand-read Wikipedia year (or Atack exact year).

| state | towns | rail by 1920 | before & after (strict) | (generous) | exact-year towns | second railroad before & after |
|---|---|---|---|---|---|---|
| IA | 17 | 17 | 1 | 1 | 1 | 1 |
| KS | 22 | 21 | 0 | 0 | 0 | 3 |
| MI | 12 | 12 | 1 | 2 | 0 | 0 |
| NE | 18 | 18 | 1 | 2 | 0 | 0 |
| OH | 44 | 44 | 1 | 2 | 0 | 0 |
| all | 113 | 112 | 4 | 7 | 1 | 4 |

Strict switchers (prices before L and after U):

| town | state | bracket | price years | obs before | obs after |
|---|---|---|---|---|---|
| Toledo | IA | [1872, 1877] | 1870-1878 | 24 | 2 |
| Red Cloud | NE | [1877, 1881] | 1875-1906 | 47 | 106 |
| McConnelsville | OH | [1881, 1889] | 1870-1922 | 105 | 33 |
| Belding | MI | [1898, 1903] | 1895-1921 | 35 | 169 |

Stable control towns (never rail by 1920, or every price 15+ years after U): 60.

Observations dated before the town's bracket: 1,333 (9 towns; 13 of them in towns with no line within 2 km by 1920). In-bracket: 1,700. After: 24,482.

