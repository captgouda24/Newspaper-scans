# Elevator rents: does near-complete log pass-through mean competitive grain buying?

Script: `scripts/elevator_rents/rents.py` (`python3 scripts/elevator_rents/rents.py`, ~10 s). It reuses the estimator in
`scripts/passthrough/passthrough.py`. The data are the same as there:
- town prices: `output/market_access/panel_ma.csv.gz`, averaged to town × commodity × month;
- Chicago monthly benchmark: `data/rail_price_regs/chicago_benchmarks.csv`.

All prices are nominal cents per bushel (hogs: cents per cwt live). They are not deflated, because the changes span at
most 12 months. SEs are clustered by town. Everything is in `results.csv`.

**Theory.**
- Competitive buyers: w = P − t − h, so level pass-through dw/dP = 1. Log pass-through is then P/w > 1.
- Proportional (constant-elasticity) markdown: level pass-through μ < 1.
- Linear-supply monopsony: level pass-through ≈ 0.5.

## 1. Level pass-through (same matched-interval spec, town FE, cumulative over months 0–3)

| commodity | towns | obs | level cum 0–3 | t vs 1 | t vs 0.5 | level impact | log cum (same sample) | log predicted by competition (mean P/w) |
|---|---|---|---|---|---|---|---|---|
| wheat | 93 | 3528 | **0.85** (0.02) | −6.1 | 14.6 | 0.57 | 0.96 (0.03) | 1.10 |
| corn | 94 | 3404 | **0.84** (0.06) | −2.9 | 6.2 | 0.56 | 1.05 (0.06) | 1.19 |
| oats | 57 | 1230 | **0.86** (0.04) | −3.5 | 9.2 | 0.53 | 0.94 (0.04) | 1.10 |
| hogs (live) | 72 | 1992 | **0.92** (0.06) | −1.4 | 7.7 | 0.70 | 1.00 (0.04) | 1.17 |

- **Level pass-through is about 0.85 for the grains.**
  - That is far above 0.5, so a linear-supply monopsony is rejected decisively.
  - It is also 3–6 SE below 1.
  - The estimated log pass-through is 0.94–1.05, below the 1.10–1.19 that competition predicts.
- **Both gaps have the same size, about 13%.** The log/level ratio (1.13 wheat, 1.25 corn, 1.09 oats) is close to the
  mean P/w, as any linear w = a + bP implies.
- **So log ≈ 1 does not establish competition.** A log coefficient of 1 is what you get from a level coefficient of
  about 0.87.
- **The shortfall from 1 cannot be told apart from attenuation.**
  - OCR noise and month-averaging bias both the level and the log coefficients towards zero by the same factor.
  - The passthrough README already treats those estimates as lower bounds.
  - If attenuation is about 13%, these numbers are consistent with competition. A markdown of up to 15% (μ ≈ 0.85)
    fits equally well.
- **Bottom line:** the data rule out large, linear-type rents. They cannot by themselves separate competition from a
  modest proportional markdown.

## 2. Margin vs freight (same month): gap = P_Chicago − w

**Freight.** I used the Donaldson–Hornbeck least-cost county→Chicago cost:
- It is in $/ton at DH's 1890 link rates (0.63¢ per ton-mile rail, 23.1¢ wagon, 50¢ transshipment), on each decade's
  network.
- I recovered it from the panel's lntau_chicago = log(1 + c/38.7) (see `output/market_access/README.md`).
- Converted at cents/bu = c × 100 × lb/2000, with lb = 60 for wheat, 56 for corn, 32 for oats and 100 for a cwt of hogs.
- That gives a median of about 12¢/bu for wheat, 11.6 for corn and 5.7 for oats.
- The repo has no railroad grain tariffs, so this is the only freight measure.

Town-months with w/P outside [0.2, 2] are dropped as OCR errors.

**All towns vs IA/KS/NE.** Ohio and Michigan towns (half the sample) typically price grain **above** Chicago. They are
in the eastern surplus/deficit zone and ship east or consume locally, so Chicago minus freight is the wrong benchmark
for them. The table therefore reports:
- all towns;
- the grain-surplus **IA/KS/NE** towns that actually ship to Chicago (the preferred sample).

| commodity | sample | towns / obs | slope of gap on freight (pooled; with yr-month FE) | intercept | median excess = gap − freight (IQR) | as % of P |
|---|---|---|---|---|---|---|
| wheat | all | 101 / 3761 | 0.83 (0.50); 1.04 (0.48) | −6.3 | −6.1 (−18.5, 3.8) | −7% |
| wheat | IA/KS/NE | 52 / 1514 | 0.23 (0.31); −0.07 (0.36) | 16.3 | **+4.9** (−1.7, 12.2) | +5% |
| corn | all | 103 / 3630 | 0.54 (0.41); 0.39 (0.39) | −2.7 | −6.4 (−15.6, 0.1) | −13% |
| corn | IA/KS/NE | 54 / 1580 | 0.08 (0.18); −0.04 (0.19) | 10.9 | **−1.3** (−7.0, 4.0) | −3% |
| oats | all | 64 / 1381 | 0.41 (0.24); 0.53 (0.21) | 0.1 | −3.2 (−6.7, −0.3) | −10% |
| oats | IA/KS/NE | 37 / 723 | −0.47 (0.23); −0.56 (0.21) | 8.7 | **−1.9** (−5.5, 0.8) | −6% |
| hogs | IA/KS/NE | 48 / 1355 | 0.44 (0.63); 0.76 (0.45) | 80 | +57¢/cwt (29, 94) | +11% |

**Median excess margin by decade, IA/KS/NE (¢/bu):**

| | 1870s | 1880s | 1890s | 1900s | 1910s |
|---|---|---|---|---|---|
| wheat | +10.0 | +9.1 | +2.8 | +1.4 | 0.0 |
| corn | +3.2 | −0.9 | −3.5 | −4.7 | −2.5 |
| oats | – | – | −2.3 | −1.9 | −0.3 |

(1920s cells have fewer than 15 obs; see `results.csv`.)

- **On average, western towns' grain prices sit at Chicago minus freight.**
  - The typical gap is 20¢/bu for wheat against 15¢ of freight, 12¢ against 14¢ for corn, and 5¢ against 8¢ for oats.
  - The median "excess" is within a few cents of zero, about the size of a handling charge.
  - It is not a large elevator rent.
- **Wheat had an excess of about 10¢/bu (9–10% of price) in the 1870s–80s.** It disappeared by 1900–1910.
- **The across-town slope is about 0, not 1, within the West.**
  - DH freight differences across these towns (roughly 11¢ IA vs 17¢ KS/NE for wheat) are not reflected in the gaps.
  - That is either noise in the town-mean gaps (grade and OCR) or the DH 1890-rate cost misranking actual tariffs.
  - Rate-making put western points on group or basing rates, not on mileage.
  - The all-towns slope of about 1 for wheat is driven by the OH/MI vs West contrast, not by freight within the West.
  - The level test in section 2 is therefore a test of the mean, not the slope.
- **Hogs show a large positive excess (about 57¢/cwt, 11%).**
  - This is not evidence of rents.
  - The generic per-ton DH cost badly understates live-stock freight (car-lot rates, shrinkage, yardage, commission).
  - Chicago is a packers' price for heavy hogs.

![gap vs freight](fig_gap_vs_freight.png)

Grey dots are town-months; large dots are town means (blue IA/KS/NE, orange OH/MI); the dashed line is gap = freight.

## 3. Number of grain buyers

Skipped. `data/dun_near` (branch `claude/dun-near-papers`) has paper and nearby-town lists with counts of papers, not
1905 grain/elevator dealer counts.

## Plain words

- **Near-1 log pass-through does not by itself prove competition.**
  - Under competition it should be about 1.1.
  - The matching level pass-through is about 0.85, between competition (1) and a 15% proportional markdown. It is far
    from linear monopsony (0.5).
  - Measurement-error attenuation of about 13% would reconcile it fully with competition.
- **The margin check points to small rents in western wheat, corn and oats towns.**
  - Wheat buyers kept about 5¢/bu more than freight (10¢ in the 1870s–80s, about 0 after 1900).
  - Corn and oats buyers kept slightly less than DH freight.
- **Caveats.**
  - **Grade and unit mismatch:** Chicago is a contract-grade (No. 2) wholesale price; town quotes are street or
    farm-gate prices of mixed grades. Lower local grades inflate the gap, and that bias runs toward finding rents.
  - **Freight conversion:** DH costs are a generic per-ton cost at 1890 rates, decade-stepped. Actual grain rates were
    higher in the 1870s and lower later, and were set on group or basing points.
  - **Sample:** the 1870s wheat sample is 17 western towns.
  - **Chicago benchmark:** it is wrong for the OH/MI half of the sample.
