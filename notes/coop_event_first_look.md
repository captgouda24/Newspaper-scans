# Co-op entry and local grain prices: a FIRST LOOK (2026-12-17)

**This is a first look, not a result.** The entry dates are rough and only 42 towns contribute (36 for corn), 30 of them in Nebraska. The estimates
below say what the data can show today. They do not measure a co-op effect.

## Data

- **Entry dates:** `output/coop_event/coop_entry_rough.csv`, built by `output/coop_event/code/coop_entry_rough.py`. `data/coops/coop_entry.csv`, from the co-op-cards work, did not exist yet; the script uses it automatically once it does.
  - **T947 grain cards:** 3,403 cards from the regex parse, organized 1880-1925. For 2,761 of them, the card's town, or the first one or two words of the co-op's name, is a GNIS place in the card's state.
  - **Grain Dealers' Journal:** "organized" items whose dateline town is a GNIS place.
  - **Entry year of a town:** T947's earliest organized year. Where T947 has no date, GDJ's first "organized" year is used.
  - **Towns:** 3,245, of which 2,375 are in the 8 focus states. 631 towns are in both sources, and only 57.5% of those agree within ±1 year (cf. 53% in `notes/coop_sources.md`).
- **Prices:** the canonical market_local `prices` table, version `2026-12-16+main.0608525c4b+queue.683e5c8bda` (HF `market_local/dataset/latest/`).
  - It is built by `scripts/dataset/build.py` with commodities.py's `iter_rows` / `standardize` / `parse_price`, the rescue re-read superseding, the place tiers and `price_side.py`. Nothing was re-parsed here.
  - Rows kept: wheat and corn, per bushel, place tier `home` (the paper's own town or no place named), `in_band`. Stale reprints, "years ago" reprints, duplicate reports and spikes are dropped.
  - Main sample: buy side at high or medium confidence. The robustness sample also keeps rows with an unknown side.
- **Outcome:** log(local price / Chicago benchmark), using `price_gold` / `chicago_usd_gold`.
  - Aggregation: the median within an issue, then the mean over a town-year's issues.
  - Towns: the paper's town (first listed town) from `data/link/paper_county_year.csv.gz`, so several papers in one town pool together.
- **Matching:** a co-op town matches a paper town on normalized name plus state.
  - Event towns are matched towns with at least one price year in [-5, -1] and one in [0, +5].
  - Controls are paper towns in the 8 focus states with no co-op found.
  - Matched towns with prices but no pre/post window are dropped, and so are event-town years outside ±5.

## Estimates (buy side; town-clustered SE)

`y_ty = town FE + time FE + Σ_k β_k 1[t − entry = k]`, k = −5..+5, with k = −1 omitted. "Pooled" replaces the event dummies with one post (k ≥ 0) dummy.

**Event-time coefficients:**

| k | wheat: town + year FE | wheat: town + state×year FE | corn: town + year FE | corn: town + state×year FE |
|---|---|---|---|---|
| −5 | −0.024 (0.018) | −0.009 (0.019) | −0.067 (0.035) | −0.059 (0.029) |
| −4 | −0.015 (0.019) | −0.001 (0.021) | −0.049 (0.029) | −0.056 (0.033) |
| −3 | −0.028 (0.015) | −0.019 (0.018) | −0.025 (0.030) | −0.041 (0.032) |
| −2 | −0.011 (0.017) | −0.006 (0.021) | −0.047 (0.033) | −0.039 (0.033) |
| 0 | 0.011 (0.015) | 0.005 (0.017) | −0.026 (0.026) | −0.034 (0.033) |
| +1 | 0.037 (0.015) | 0.007 (0.016) | 0.014 (0.024) | 0.003 (0.026) |
| +2 | 0.046 (0.018) | 0.019 (0.016) | 0.019 (0.029) | −0.003 (0.029) |
| +3 | 0.044 (0.020) | 0.046 (0.021) | −0.002 (0.030) | 0.013 (0.029) |
| +4 | 0.047 (0.020) | 0.006 (0.018) | −0.008 (0.027) | −0.021 (0.031) |
| +5 | 0.098 (0.022) | 0.043 (0.021) | 0.039 (0.028) | 0.010 (0.031) |

**Pooled post dummy:**

| Sample | wheat: town + year FE | wheat: town + state×year FE | corn: town + year FE | corn: town + state×year FE |
|---|---|---|---|---|
| Buy side (main) | **0.057 (0.010)** | **0.024 (0.009)** | 0.041 (0.015) | 0.029 (0.016) |
| Not-sell side | 0.054 (0.011) | 0.020 (0.010) | 0.039 (0.015) | 0.027 (0.016) |
| T947 date that GDJ does not contradict (±1 yr) | 0.049 (0.014), 15 towns | 0.020 (0.011) | 0.031 (0.022), 12 towns | 0.034 (0.023) |

**Towns and town-years:**

| Product | Event towns | Control towns | Event town-years | Control town-years |
|---|---|---|---|---|
| Wheat | 42 | 100 | 284 | 890 |
| Corn | 36 | 96 | 256 | 875 |

140 co-op towns (wheat) have some home-town buying price, but only 42 of them have prices on both sides of entry. Entry years run from 1900 to 1922, with a median of 1914.

All estimates, the leave-one-out state-mean outcome and the per-k counts are in `output/coop_event/estimates.csv`. The figure is `output/coop_event/event_study_buy.png`.

**Reading it:**
- **Wheat, town and year FE:** the post-entry price relative to Chicago is about 5-6% higher, rising with event time, and the pre-period is roughly flat.
- **Wheat, state×year FE:** that falls to about 2.4%. Part of the year-FE estimate is Nebraska-wide movement, since the event towns are 70% Nebraska.
- **Wheat, leave-one-out state mean:** about 0. That outcome is noisier and is not the same comparison.
- **Corn:** has a pre-trend (−0.06 at k = −5, rising toward 0), so its post estimate cannot be read as an entry effect.
- **Direction:** a higher local buying price after a co-op enters would be what reduced buyer market power implies. With these caveats, it is suggestive at most.

## Caveats

1. **Entry-year error.** T947 and GDJ agree within ±1 year for only 53-58% of towns.
   - A town's "entry" is its earliest dated grain co-op. A town can have several co-ops, reorganizations, or GDJ items about co-ops that were only planned.
   - 18 of the 42 wheat event towns are dated by GDJ alone. Restricting to T947 dates that GDJ does not contradict leaves 15 towns, with similar point estimates and wider SEs.
   - Misdated entry biases event-time profiles toward zero and smears them across k.
2. **Controls may be treated.** "No co-op found" is not "no co-op":
   - T947 is incomplete (see the Iowa undercount in `notes/coop_sources.md`);
   - the regex parse drops cards;
   - GDJ coverage starts in 1903.
3. **Grades.** Quotes mix No. 2, No. 3, ungraded and variety-labelled wheat and corn. A co-op's arrival could change which grade a paper prints: in Beatrice the co-op lists No. 2 and the other dealer a top grade. Grade is not held fixed here.
4. **Distant-report contamination.** Only place tier `home` is kept, but a "home" quote can still be a reprinted city list with no place named. The dataset's place check and `in_band` filter reduce this but do not remove it.
5. **Quote frequency varies.**
   - Event-town years have a median of 5 issues with a quote, against 14 for control towns, and 21% of event town-years rest on a single issue.
   - Town-year means of 1 vs 50 quotes are weighted equally.
   - Within-year seasonality differs with which months were read. The sample layers read some months more than others.
6. **Who quotes.** Only 0.16% of local reports name a co-op (`notes/coop_sources.md`). The price is the paper's unnamed "local market", so this measures the town price, not the co-op's own bid.
7. **Geography and power.**
   - 30 of the 42 wheat event towns are in Nebraska. Minnesota, the Dakotas and Iowa, where co-ops were densest, are barely read (`notes/coverage_county_weeks.md`).
   - Clustered SEs with about 40 treated clusters are fragile.
   - With staggered timing and dynamic effects, two-way FE event studies can be biased. A Sun-Abraham or stacked design is the next step.

## Next steps

- Use `data/coops/coop_entry.csv` (the cleaned T947 model read) when it lands.
- Hold grade fixed (No. 2 wheat, No. 2 or shelled corn only).
- Use a stacked event design with not-yet-treated controls.
- Read MN, ND, SD and IA papers around entry years: the co-op pilot towns are mostly unread.
- Add a county-level version: the first co-op in the paper's county.
