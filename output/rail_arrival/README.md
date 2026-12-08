# When did the railroad reach each US town? (2026-12-08, branch `claude/rail-arrival`)

## Step 1: national table `data/national/town_rail_arrival.csv.gz`

One row per GNIS populated place (188,561; gazetteer `data/national/gazetteer_gnis_us.csv.gz` from `claude/maps`).
Built by `scripts/rail/town_rail_arrival.py` (35 s) from the Atack railroad GIS 1826–1911
(`data/raw/maps/atack/RR1826-1911Modified103123.zip`) and the Donaldson–Hornbeck 1920 additions
(`data/national/dh1920_new_vs_1911.gpkg`). Method essay: `docs/rail/atack_2021_creating_historical_transportation_shapefiles.pdf`.

**Dating each rail segment** as an interval (lower, upper]:

| source | rule | interval |
|---|---|---|
| `atack_exact` | `ExactDate` > 0 (Hallberg year built; almost all before 1861) | (Y−1, Y] |
| `atack_inopby` | `InOpBy` not a benchmark year (Atack: mostly dated river bridges) | (Y−1, Y] |
| `atack_benchmark` | `InOpBy` = benchmark map year B | (previous benchmark, B] |
| `dh1920` | DH 1920 pieces > 1.5 km from any Atack 1911 line | (1911, 1920] |

Benchmarks (Atack's map pairs, essay fn. 34): 1826, 1830, 1835, 1840, 1845, 1850, 1852, 1854, 1856, 1858, 1861, 1863,
1868, 1872, 1877, 1881, 1889, 1893, 1898, 1903, 1911 (+1920 DH). Three segments whose ExactDate is later than InOpBy keep the map bracket.

**Per town** (point = GNIS coordinate): arrival T = min over segments within D of the segment's year, so
T ∈ (min lower, min upper]. `exact` = the bracket is one year wide (then `earliest_year_lower` = `earliest_year_upper`).

Columns: `gnis_id, name, state, county, lat, lon`; primary D = **2 km**: `earliest_year_upper`, `earliest_year_lower`
(exclusive; previous map year), `exact`, `source`, `line_dist_m` (distance to the dated line), `line_name` (Atack
`RRname`; only filled before ~1862), `n_later_intervals` (number of later benchmark intervals in which more track
appears within D), `rays_first` / `rays_1920` (tracks crossing the 2 km circle at first arrival / by 1920: through line
= 2, terminus = 1), `second_rr_year_upper/lower` (interval in which crossings first reach 3 = a second line or a branch);
the same seven arrival fields with suffix `_1km` and `_3km`; `nearest_line_dist_m`, `nearest_line_year_upper` (nearest
line of any date, ≤ 25 km).

**Counts (D = 2 km).** 93,972 of 188,561 places have a line within 2 km by 1920 (1 km: 73,286; 3 km: 109,606).
Exact year: 6,877 (7.3%; 5,861 of them before 1851). Bracket width: 1 yr (exact) 6,877; 2 yr 12,260; 3 yr 2,497;
4 yr 29,489; 5 yr 16,259; 8 yr (1881–89) 24,946; 9 yr (1911–20) 1,641; mean 4.7, median 4. 24.7% of rail towns get a
third crossing track (second railroad or branch) by 1920. GNIS includes many places founded after 1920; a missing year
means no line within D by 1920, not "no railroad ever".

### Validation against Wikipedia (64 towns outside KS/NE/OH/MI/IA)

16 from a random sample of 300 rail towns (only 104 of them have a Wikipedia article; 16 state a usable year) plus 48
drawn at random from towns whose article has a rail-arrival sentence. Years hand-read from the article sentences
(`validation_handcoded.csv`; joined results `validation_results.csv`, summary `validation_summary.csv`).

| D | n | true year in (lower, upper] | also allowing year = lower | within ±1 yr |
|---|---|---|---|---|
| 1 km | 59 (5 no line) | 39 (66%) | 46 (78%) | 49 (83%) |
| **2 km** | 64 | **45 (70%)** | **52 (81%)** | 55 (86%) |
| 3 km | 64 | 46 (72%) | 53 (83%) | 57 (89%) |

Random-sample subset (2 km): 10/16 strict, 14/16 allowing the lower year. Pooled with the Step 2 pilot (110 towns):
strict 64.5%; allowing the previous map year 74%; widening the lower bound by 2 years 81%; by 2 years down and 1 up 84%.

Patterns in the misses: (1) **map lag**: the true year often equals the previous benchmark year or the year before
it (Abilene, Hays, Salina KS 1867 vs (1868,1872]; Beatrice, Falls City NE 1871 vs (1872,1877]; Hearne TX 1868;
Eupora MS 1889) — a benchmark map apparently shows the network a year or so before its date, so **treat the lower
bound as inclusive, and allow one more year down when precision matters**. (2) Early maps showing lines before they
opened (Delaware OH 1851, Clarksburg WV 1856, Youngstown 1856, Marietta 1857 vs brackets ending 1850–1854; Raymond NH 1861
vs 1850). (3) `atack_inopby` "exact" years are bridge dates and can be 1–2 years after the line reached a town
(Eltopia WA, Thompson Falls MT: 1881 vs 1883). (4) A few Wikipedia statements are themselves doubtful (Grand Island
1868, Adamana 1896). 2 km is kept as primary: 1 km loses towns whose GNIS point is off the station, 3 km gains little.

## Step 2 pilot: exact years from Wikipedia (paper towns of KS, NE, OH, MI, IA)

`pilot_towns.csv`: the 176 paper towns of `output/region_rail_check/paper_towns_rail.csv` matched to GNIS by name +
Chronicling America county: 166 matched (9 are mis-labelled cities such as "Chicago, Ohio"; Lexington OH is a KY paper).
157 have a line within 2 km by 1920 (6 exact). `pilot_wiki_years.csv`: per town the article URL, the regex guess, and the
hand-read year with the quote, confidence, position relative to the bracket and `narrowed_year` (wiki year when
high/medium confidence and within (lower−2, upper+1]).

- Articles found: 162/166. Articles with a rail+year sentence: 69. Usable first-arrival year: **46 (28%)**; 35 accepted
  as `narrowed_year`.
- Agreement with the Atack bracket: inside 26 (57%), equal to the lower year 3, before the bracket 11 (mostly by 1 year:
  map lag), after 6. High-confidence statements: 20/31 inside.
- Regex alone (earliest year in a sentence with an arrival verb) gives a year for 54 towns but agrees with the hand
  reading in only 32 of 44 and falls in the bracket 41% of the time: it picks founding dates, later lines, and
  quotations about other places. No Anthropic API key is configured here (the project uses no paid APIs), so the
  reading was done in-session instead of with Haiku; cost $0.

Wikipedia text: the live API throttled generic User-Agents (HTTP 429), so the English Wikipedia dump of 2023-11-01 on
Hugging Face (`wikimedia/wikipedia`, 20231101.en, CC BY-SA 4.0) was scanned once
(`scripts/rail/wiki_dump_rail_sentences.py`): all 94,172 articles titled "<Place>, <State>", of which 9,746 have a
sentence with a rail word and a year 1826–1925. Those sentences are in `data/national/wiki_us_places_rail_sentences.jsonl.gz`
(quotes, CC BY-SA; attribute to the article URL), ready for a national pass. `scripts/rail/wiki_rail_years.py` (live
REST fetch) is kept but rate-limited without a contact address in the User-Agent.

## Filling the rest (notes, not built)

- **Poor's Manual of the Railroads of the United States** (annual from 1868; HathiTrust/Google full text for most
  years, public domain) prints for each company the line "opened" with termini and mileage, and from the 1870s a
  yearly "new mileage constructed" table by state and road (e.g. "Chicago, Kansas & Nebraska: Herington to Caldwell,
  91 m."). Matching segment termini to GNIS towns and interpolating along the Atack geometry would date each 1872–1911
  segment to a single year, i.e. narrow every benchmark bracket at once. The Railroad Gazette's weekly "Track laying"
  notes give month-level dates for the same.
- **Our own newspapers**: the first appearance of a railroad time-table ad, "the first train arrived", "the iron horse",
  or a depot opening in the town's own paper dates arrival to the week. The OCR index can be searched per paper town
  for these phrases within the Atack bracket; but most digitized paper runs start after arrival (see
  `output/region_rail_check/README.md`), so this helps mainly for the second railroad.
- National Wikipedia pass: run the Step 2 reading over the 9,746 articles with rail sentences (≈5% of GNIS places,
  but most of the towns that matter).
