# Population and price regressions on the rebuilt panel (main d1c1f98b53): old vs A vs B (2026-12-09, exploratory)

The script is `pop_price_regs.py`, a copy of `output/analysis_panel/population/pop_price_regs.py` with three changes:
a `--sample A|B` argument; `price_side_source`/`side_labelled` read from `rows.parquet`; and a new section 4b. Every
other specification, cleaning rule, population, DH-cost and geography step is unchanged. To rerun, use `run.sh` (about
4 min per sample at `nice 19`). `paper_towns.csv` is from origin/claude/dun-near-papers.

- **old**: `output/analysis_panel/population/results.csv`, with analysis_default as of main 36f0078a.
- **A (new default)**: `analysis_default == 1`. 58,582 issue × product obs. 14% of rows are `report_goods`, but 61% of
  butter/eggs/potato obs.
- **B (labelled only)**: A minus `price_side_source == 'report_goods'`. 47,779 obs. The spread sample also drops
  report_goods rows. That changes nothing, because no report_goods row forms a buy-sell pair.

Files:
- `results_compare.csv`: every coefficient, old/A/B side by side, with est, se, p, n, papers and counties.
- `out_A/results.csv` and `out_B/results.csv`: the raw results.
- `out_*/panel.csv.gz`, `spreads.csv.gz`, `papers.csv`, `coverage.csv`.
- `compare_all.md`: every population term as a markdown table.

Cells read: coef (county-clustered SE) [N / papers / counties].

## Headline

| quantity | spec | old | A new default | B labelled only |
|---|---|---|---|---|
| (1) cross-section elasticity, all | lp ~ lcpop \| pym + sy | −0.004 (0.019) [46,519/305/207] | −0.010 (0.017) [58,455/309/210] | −0.006 (0.019) [47,501/306/208] |
| (1) same, + DH cost, prod×state×year FE | | 0.009 (0.017) [46,234/279/190] | 0.006 (0.015) [58,147/281/192] | 0.007 (0.017) [47,199/280/191] |
| (2) within county KS/NE, + state×year | lp ~ lcpop \| pym + sy + cty | −0.082 (0.032) [10,679/67/43] | −0.063 (0.033) [13,779/67/43] | −0.082 (0.032) [10,699/67/43] |
| (2) within county KS/NE, prod×state×year | | −0.085 (0.036) [10,645/67/43] | −0.081 (0.039) [13,726/67/43] | −0.085 (0.036) [10,665/67/43] |
| (2) within county all, + state×year | | −0.014 (0.027) [46,518/304/206] | −0.015 (0.025) [58,454/308/209] | −0.015 (0.028) [47,500/305/207] |
| (3) sell−buy spread, state×year + DH | spread ~ lcpop + ldhchi \| py + sy | −0.015 (0.010) [3,023/48/38] | −0.014 (0.011) [3,035/49/39] | −0.014 (0.011) [3,035/49/39] |
| (3) spread, 5 states | | −0.021 (0.010) [2,658/43/34] | −0.020 (0.010) [2,670/44/35] | −0.020 (0.010) [2,670/44/35] |
| (3) spread, within county + state×year | | −0.141 (0.100) [3,021/46/36] | −0.142 (0.099) [3,034/48/38] | −0.142 (0.099) [3,034/48/38] |
| **(4) local − export, cross-section** | prod×state×year FE + DH×local | **0.056 (0.022)** [29,885/274/187] | **0.017 (0.018)** [41,380/276/189] | **0.058 (0.022)** [30,432/275/188] |
| **(4) local − export, within county** | prod×state×year + county FE | **0.082 (0.029)** [29,878/268/181] | **0.033 (0.020)** [41,373/270/183] | **0.084 (0.028)** [30,425/269/182] |
| (4) export slope, cross-section | | 0.007 (0.017) | 0.007 (0.017) | 0.007 (0.017) |
| (4) local − export, within, KS/NE | | 0.049 (0.022) [6,842/65/42] | 0.033 (0.022) [9,916/65/42] | 0.050 (0.022) [6,855/65/42] |
| (4) local − export, within, OH/IA/MI | | 0.065 (0.033) [20,026/99/66] | 0.025 (0.030) [27,234/99/66] | 0.068 (0.033) [20,145/99/66] |

## (4b) Labelled vs unlabelled-list quotes (sample A; new)

Cells are issue × product × side_labelled (the median within a cell), FE product × ym × unl and product × state × year
× unl, clustered by county. "unl" = not side_labelled: report_goods for butter/eggs/potatoes, commodity_default for
wheat/corn/hogs.

| term | cross-section | within county |
|---|---|---|
| lcpop (export, labelled) | 0.025 (0.033) | −0.031 (0.034) |
| × local (labelled local − labelled export) | **0.049 (0.023)** | **0.084 (0.022)** |
| × unl (export commodity_default − labelled) | −0.025 (0.036) | −0.019 (0.023) |
| **× local × unl** (does the differential differ for unlabelled lists?) | **−0.035 (0.031)** | **−0.054 (0.029)**, p = 0.06 |
| N / papers / counties | 40,704 / 272 / 188 | 40,696 / 265 / 181 |

Simpler split (each set of local quotes against all export quotes, prod×state×year FE):

| local quotes used | cross-section | within county |
|---|---|---|
| labelled only | 0.071 (0.024) [30,522/276/189] | 0.084 (0.029) [30,515/270/183] |
| report_goods only | 0.010 (0.021) [34,500/271/184] | 0.033 (0.020) [34,493/265/178] |

Local goods only, report_goods slope minus labelled slope: −0.061 (0.031) in the cross-section (prod×state×year×unl FE,
17,334/196/142), −0.060 (0.040) within county. Labelled local quotes come from 110 (butter), 116 (eggs) and 83
(potatoes) papers. report_goods quotes come from 158, 159 and 132 papers.

## Reading

**(1)–(3) do not move.** The cross-sectional elasticity is still a tight zero in A and B. The spread result is
unchanged, because report_goods rows never form buy/sell pairs. The KS/NE within-county estimate is identical in B. In
A it shrinks a little with state×year FE (−0.063, SE 0.033), because unlabelled butter/egg/potato lists add Plains
local-goods observations (47 papers vs 13). With product×state×year FE it holds at −0.081 (0.039). B reproduces the
old build almost exactly. The place-resolution changes add about 1,000 observations and 1–3 papers and counties, and
no coefficient moves by more than 0.01.

**(4) The local-vs-export differential survives only for labelled quotes.** In B, and for labelled local quotes inside
A, the differential is as before or larger: about 0.06–0.07 cross-section and 0.08 within county, in both regions.
Pooling in the report_goods quotes (sample A) cuts it to 0.017 (0.018) and 0.033 (0.020), because the unlabelled
farm-list quotes have essentially the export goods' population slope. The triple interaction says the difference
between the two kinds of quote is −0.035 (0.031) cross-section and −0.054 (0.029) within county. So it is marginal,
but the point estimates put the report_goods differential near zero. There are two readings:

- The report_goods lists are a different price concept, for example store "trade" prices for produce taken in exchange.
  These would be set more uniformly, or would track the dealer's resale price rather than local demand.
- The labelled-quote result is driven by which papers print labelled buy/sell columns. Bigger-town papers with
  retail-style markets might be the ones doing so, which is the grade/channel confound already flagged in the old
  README.

Either way, the claim "local goods carry a higher population gradient" now needs the qualifier "in labelled
market-report quotes (about 110 papers)". It is not a property of all butter/egg/potato buy prices in the panel.

## Odd things

- In A, specifications with a *common* state×year FE give a significantly **negative** local differential within county:
  `pym + sy + cty` gives −0.061 (0.018), and `pym + cty` gives −0.063 (0.019). The old and B values are −0.02/−0.03
  (n.s.). The A result flips sign with the FE structure, and that matters more now.
- By product, butter's population slope collapses in A: cross-section 0.122 → 0.041; within county 0.614 → 0.146.
  Eggs go from 0.056 to 0.038. Potatoes within county go from −0.44 (0.56) to −0.09 (0.07). B's per-product numbers equal the old ones.
- In B the 4b "report_goods only" regressions have no local observations. The row left is an export-only regression
  and is meaningless. The ×local×unl term is not estimable in B, as it should not be.
- In A, the "unl" export cells are commodity_default quotes (the main export sample). Their slope does not differ from
  labelled export quotes (−0.025, SE 0.036), so the label itself does not shift slopes for export goods.
