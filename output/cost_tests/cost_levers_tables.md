# Cost-lever accuracy test: tables (scripts/experiments/cost_levers.py table, screen_res.py score; notes/cost_levers_test.md)

## Sonnet single-shot reader: 80 issues, 1,986 target rows, 1,300 local commodity cells

| arm | runs | accuracy per run (%) | mean (%) | Δ vs production (points, 95% CI) | cells lost per run (of 1300) | differ / missed (mean) | invalid | $/issue per run | mean $/issue | Δ $ |
|---|---|---|---|---|---|---|---|---|---|---|
| s0.75_medium | 5 | 95.92, 93.86, 94.86, 95.42, 94.91 | 94.99 | - | 37, 64, 54, 47, 57 | 36.8 / 62.6 | 0 | 0.0294, 0.0297, 0.0300, 0.0283, 0.0290 | 0.0293 | - |
| s0.65_medium | 2 | 92.60, 94.66 | 93.63 | -1.36 (-4.10 to +1.33) | 71, 44 | 40.0 / 86.5 | 1 | 0.0294, 0.0305 | 0.0300 | +2% |
| s0.6_low | 2 | 90.84, 91.39 | 91.12 | -3.88 (-8.43 to -0.47) | 79, 76 | 45.5 / 131.0 | 0 | 0.0253, 0.0216 | 0.0234 | -20% |
| s0.6_medium | 2 | 94.96, 93.05 | 94.00 | -0.99 (-3.73 to +1.46) | 36, 54 | 56.0 / 63.0 | 0 | 0.0300, 0.0289 | 0.0294 | +0% |
| s0.75_low | 5 | 94.06, 95.27, 92.35, 94.11, 91.09 | 93.38 | -1.62 (-3.94 to +0.38) | 52, 50, 80, 63, 72 | 38.6 / 93.0 | 1 | 0.0273, 0.0257, 0.0270, 0.0258, 0.0282 | 0.0268 | -9% |

| arm | input (uncached) | cache read | cache write | output | thinking | retries | MORE re-reads |
|---|---|---|---|---|---|---|---|
| s0.75_medium | 5880 | 2612 | 17 | 1724 | 569 | 1.0 | 12.6 |
| s0.65_medium | 5090 | 2724 | 0 | 1952 | 700 | 5.5 | 11.5 |
| s0.6_low | 4339 | 2640 | 0 | 1451 | 307 | 3.0 | 11.0 |
| s0.6_medium | 4324 | 2654 | 42 | 2041 | 830 | 3.0 | 13.0 |
| s0.75_low | 5896 | 2680 | 0 | 1473 | 282 | 3.8 | 11.6 |

noise s0.65_medium: accuracy range 2.06 points over 2 runs; cells lost 44-71

noise s0.6_low: accuracy range 0.55 points over 2 runs; cells lost 76-79

noise s0.6_medium: accuracy range 1.91 points over 2 runs; cells lost 36-54

noise s0.75_low: accuracy range 4.18 points over 5 runs; cells lost 50-80

noise s0.75_medium: accuracy range 2.06 points over 5 runs; cells lost 37-64

## Haiku page screen resolution (screen_res.py): 414 pages, 107 with a local report (26 screen-test gold + 81 cost-lever pages), 3 runs each

    w1600_ov1200_r1    recall screen_test 25/26 levers 79/81 all 104/107  false alarms 1 (of 307)  failed 0  $0.00107/page 9137 tok/page
    w1600_ov1200_r2    recall screen_test 25/26 levers 79/81 all 104/107  false alarms 0 (of 307)  failed 0  $0.00106/page 9120 tok/page
    w1600_ov1200_r3    recall screen_test 25/26 levers 79/81 all 104/107  false alarms 1 (of 307)  failed 0  $0.00107/page 9151 tok/page
    w1600_ov1600_r1    recall screen_test 25/26 levers 79/81 all 104/107  false alarms 1 (of 307)  failed 0  $0.00118/page 10245 tok/page
    w1600_ov1600_r2    recall screen_test 26/26 levers 78/81 all 104/107  false alarms 1 (of 307)  failed 0  $0.00118/page 10247 tok/page
    w1600_ov1600_r3    recall screen_test 25/26 levers 78/81 all 103/107  false alarms 2 (of 307)  failed 0  $0.00118/page 10235 tok/page
    w1900_ov1600_r1    recall screen_test 26/26 levers 79/81 all 105/107  false alarms 3 (of 307)  failed 0  $0.00140/page 12529 tok/page
    w1900_ov1600_r2    recall screen_test 25/26 levers 79/81 all 104/107  false alarms 1 (of 307)  failed 0  $0.00140/page 12517 tok/page
    w1900_ov1600_r3    recall screen_test 26/26 levers 79/81 all 105/107  false alarms 2 (of 307)  failed 0  $0.00140/page 12518 tok/page
    w2300_ov1600_r1    recall screen_test 26/26 levers 79/81 all 105/107  false alarms 4 (of 307)  failed 0  $0.00176/page 16167 tok/page
    w2300_ov1600_r2    recall screen_test 26/26 levers 80/81 all 106/107  false alarms 3 (of 307)  failed 0  $0.00175/page 16155 tok/page
    w2300_ov1600_r3    recall screen_test 26/26 levers 80/81 all 106/107  false alarms 3 (of 307)  failed 0  $0.00176/page 16167 tok/page
