# Greenback era (1862–1878): prices on a gold basis (2026-12-13)

Branch `claude/greenback` (not merged: it changes `scripts/`).

**Problem.** From January 1862 to specie resumption (1 January 1879) prices in the loyal states were quoted in
greenbacks, which traded below gold: $100 in gold cost 113 greenback dollars on average in 1862, 203 in 1864 (258.1 in
July 1864, the monthly peak; the daily high was 285 on 11 July), 157 in 1865, 133–140 in 1866–69, 111–115 in 1870–76,
105 in 1877, 101 in 1878. The Pacific coast stayed on gold coin; the Confederacy used Confederate notes.

**Series** (`data/ref/greenback_gold_monthly.csv`, `scripts/dataset/greenback_series.py`): E. B. Elliott's monthly
averages of the New York gold price, as printed in W. C. Mitchell, *Gold, Prices, and Wages under the Greenback
Standard* (1908), Table 2. NBER Macrohistory has no gold-premium series for these years (its chapter lists were
searched: gold *stock* from 1878 only), so the cross-check is internal and between scans: two archive.org scans' OCR
agree on 186 of 204 months; 10 are legible in one only; 8 differ by a 3/8 misreading and are settled by Table 2's own
greenbacks-in-gold column (every month's gold price × greenback price ≈ 10,000 within 0.6%); the 17 annual means
reproduce Mitchell's Table 1 to 0.1; the greenbacks-in-gold averages for 1862–65 are the same as in Mitchell's
*History of the Greenbacks* (1903), Appendix A (spot-checked). Daily highs and lows (Mitchell's appendix) are not
transcribed: the series is monthly.

**Build** (`scripts/dataset/build.py`, `docs/DATASET.md`): `price_currency_basis` (currency / gold / confederate /
unknown) and its source, `gold_premium`, `price_gold`, `chicago_usd_gold`, and `report_note` (the reader's report note,
now flattened by `commodities.iter_rows`). The Chicago benchmarks (NBER, Chicago Board of Trade cash prices) are
currency prices like the Midwest quotes, so a local/Chicago ratio of two currency prices does not change; it changes
for gold-basis rows (Pacific coast, lists marked gold or coin), and for levels across months.

**Exposure** (the 2026-12-13 rail_event build, which starts in 1865): 564,106 of 2,099,985 rows are dated 1862–1878
(almost all 1870–78; the build had 318 rows from 1865–69). Basis: 560,907 currency (assumed), 3,100 gold assumed on the
Pacific coast, 99 marked gold (Galveston "per lb. gold", Silver City, Idaho "Coin Rates", Charlotte "specie"), 3 marked
currency. No Confederate-era rows yet in that build; pre-1870 issues are being added to the queue now (years.py), so
future builds will have them. In the rail_event price panel: 45,166 of 277,971 issue × product observations (16%), 190
of 515 towns, are 1870–78; 7 of those towns are on the Pacific coast (Olympia, Snohomish, Astoria, Albany, Corvallis,
Dallas OR, Pioche NV). In the descriptive-regression-style panel (home, buy side, nine products) 59,742 of 414,700 rows
(14%), 193 of 531 towns; 337 rows gold-basis.

**Does any result depend on it?** Little, because the specifications absorb a national monthly factor:
- rail_event (product × year-month FE): re-run on the same build with `PRICE_BASIS=gold` (prices and benchmark
  converted; 7 observations fewer from the 4x trim). The currency run reproduces the note's `results.csv` exactly.
  Headline, ±10 years, all states: local price vs other towns −0.0796 (SE 0.031, wild p 0.087) → **−0.0816 (SE 0.031,
  wild p 0.072)**; gap to Chicago −0.0708 (p 0.169) → −0.0724 (p 0.158); absolute gap +0.034 → +0.036; switchers only
  −0.035 → −0.037; buy-side column +0.1415 unchanged; pass-through +0.12 → +0.13; within-year co-movement +0.23 →
  +0.25. No conclusion changes. `output/rail_event/gold_basis/results.csv`, `event_coefs.csv`.
- The grasshopper years 1874/75–1876/77 in the rail_event note compare local prices with Chicago (both currency):
  unchanged except for Pacific towns (none in Nebraska/Kansas).
- Descriptive regressions (`claude/descriptive-regs`, not re-run here): rail distance and market access use product ×
  year-month (or product × month) FE, so currency rows are unaffected; Pacific gold-basis towns in 1870–78 read ~10–15%
  too low relative to currency towns, which pushes far-west distance gradients slightly negative (337 rows). The wheat
  *dollar* gap per 100 miles pools 1870s currency cents with later gold cents (1870s rows ×1.11–1.15); its decade
  table starts in the 1880s. Pass-through in levels (town + month-of-year FE) regresses currency on currency prices;
  the conversion moves both sides by the same log factor, so the slope changes only through the era's share.
  Anything that compares price *levels* across 1862–1878 and later years (deflated series, trends from the 1870s)
  should use `price_gold`.

**Merging** `claude/greenback` changes `scripts/` (restarts volunteer machines): the nightly build then writes the new
columns (`price_currency_basis`, `price_currency_basis_source`, `gold_premium`, `price_gold`, `chicago_usd_gold`,
`report_note`); `scripts/rail_event/prep.py` uses gold prices by default when the build has `price_gold`
(`PRICE_BASIS=currency` for the old behaviour). Existing columns and their values do not change.
