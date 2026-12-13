# Cost levers that needed an accuracy check (2026-12-09)

The owner approved testing four levers from notes/cost_map.md (claude/cost-map) §4:
- A: smaller pre-fetched zooms (`prefetch_zooms.SCALE` 0.75 → 0.6 or 0.65);
- B: Sonnet effort medium → low;
- C: A and B together;
- D: a lower-resolution Haiku page screen.

The accuracy gate was set for the owner:
- A reader variant is adopted only if its price-recovery accuracy is at most 0.5 points below production, and it
  loses no more local commodity cells than run-to-run noise.
- The screen variant is adopted only if its misses of local-report pages do not rise beyond noise.

**Result: no variant passes. Nothing was adopted, and main is unchanged.**
- A (0.6 / 0.65): **does not save money.** Image input falls by about 1,500 tokens per issue. Sonnet then writes and
  thinks more (+300 output tokens, +260 thinking), so $/issue stays the same (+0% / +2%). It also misreads more:
  56 digits differ at 0.6, against 37 at 0.75.
- B (effort low): −9% $/issue, but −1.6 points of accuracy (gate: −0.5) and 63 cells lost against 52. It loses rows,
  not digits: 93 missed against 63. Its runs are also the least stable (range 4.2 points).
- C (0.6 + low): −20% $/issue and −3.9 points. Clearly fails.
- D (Haiku screen at 1600 px): −35 to −40% of the screen's dollars. It misses 3 local pages of 107 in every run,
  against 1-2 at 2300 px; all six 1600-px runs are worse than every production run. 1900 px (−20%) misses 2-3, also
  above production.

## Set-up

**Reader.** The production single-shot reader is `single_reader.read_single`: v2 rules, rules-block caching
(4a95051b26), MORE re-reads, one retry. Only `prefetch_zooms.SCALE` (enlarged zooms included) and `--effort` change.
- Each issue's zooms are fetched once at full size (production padding and bridging), then shrunk with production's
  own `_shrink` to 0.75, 0.65 or 0.6. All arms see the same pixels before scaling.
- Images come from LoC, not the staged Hugging Face pages.

**Gold: 80 issues, 1,986 target rows, 1,300 local commodity cells.**
- The 40-issue Sonnet gate set (`sonnet_gate_ids.json`; 1,031 rows).
- 40 more issues (955 rows), drawn the same way by `cost_levers.py select` (seed 20261210):
  - double-read: a first reading and its `_R` check;
  - both readings made before the Sonnet switch (50d898f), so no Sonnet reading is in the target;
  - 1880-1919;
  - ≥ 90% of rows agreeing and ≥ 5 agreed rows;
  - one issue per paper, none of the gate's papers.
- The target is the set of rows on which the two stored readings agree.
- Scoring is sonnet_gate.py's: labels as word sets, prices as digits.
- A **cell** is (issue, product). The product comes from `commodities.classify_name` on the target rows. A cell is
  lost when none of its target rows comes back.
- The 13 adjudicated issues and the owner's hand grades (claude/adjudicate-cheap) were not re-run. Their 225 rows
  are 1870 papers read with a different prompt, and the gate sets are larger and on the production prompt.

**Runs.**
- Production (0.75, medium): 5 runs.
- Effort low: 5 runs.
- 0.6 medium, 0.65 medium and 0.6 low: 2 runs each.
- Δ is the paired per-issue difference to the production mean, with a bootstrap over issues.

## Results: Sonnet reader (80 issues)

| variant | runs | accuracy per run (%) | mean | Δ vs prod (points) | cells lost per run (of 1,300) | mean cells lost | digits differ / rows missed | $/issue (mean) | Δ $ | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| **production 0.75, medium** | 5 | 95.92, 93.86, 94.86, 95.42, 94.91 | **94.99** | - | 37, 64, 54, 47, 57 | 51.8 | 36.8 / 62.6 | **0.0293** | - | - |
| A: 0.6, medium | 2 | 94.96, 93.05 | 94.00 | −0.99 (CI −3.7 to +1.5) | 36, 54 | 45 | **56.0** / 63.0 | 0.0294 | +0% | fail: no saving, more misreads |
| A: 0.65, medium | 2 | 92.60, 94.66 | 93.63 | −1.36 (CI −4.1 to +1.3) | 71, 44 | 57.5 | 40.0 / 86.5 | 0.0300 | +2% | fail |
| B: 0.75, low | 5 | 94.06, 95.27, 92.35, 94.11, 91.09 | 93.38 | **−1.62** (CI −3.9 to +0.4) | 52, 50, 80, 63, 72 | **63.4** | 38.6 / **93.0** | 0.0268 | −9% | fail: −1.6 > 0.5; +12 cells |
| C: 0.6, low | 2 | 90.84, 91.39 | 91.12 | −3.88 (CI −8.4 to −0.5) | 79, 76 | 77.5 | 45.5 / 131.0 | 0.0234 | −20% | fail |

**Run-to-run noise.** Production across 5 runs:
- accuracy SD 0.77 points (range 2.06), so the SE of a 5-run mean is ≈ 0.35;
- cells lost SD 10.3 (range 37-64).

Effort low:
- accuracy SD 1.65 (range 4.2);
- cells lost SD 12.8.

On the 40-issue gate subset, production scored 92.0-97.8% (gate r2 reported 98.0% from a single run). The swings
come from single issues, not from scattered rows:
- Napoleon 1884 fell from 60 to 30 of 63 rows in one run. Sonnet wrote an extra empty field between grade and price.
  `compact_tsv.fix_row` re-aligned the row with the commodity in the grade slot, and the rows no longer matched.
- Hillsboro 1913 fell from 31 to 2 rows. The fields were shifted and `a` was used as a price.

These format slips hit every arm at random, which is why several runs per arm were needed.

**Usage per issue (tokens, mean over runs).** At 0.6, input falls by 26%, but output rises by 18% and thinking by
46%. Sonnet appears to work harder on the blurrier zooms, which cancels the saving at $10/M output.

| variant | input (uncached) | cache read (rules block) | output | thinking | retries / 80 | MORE re-reads / 80 |
|---|---|---|---|---|---|---|
| production 0.75 medium | 5,880 | 2,612 | 1,724 | 569 | 1.0 | 12.6 |
| 0.65 medium | 5,090 | 2,724 | 1,952 | 700 | 5.5 | 11.5 |
| 0.6 medium | 4,324 | 2,654 | 2,041 | 830 | 3.0 | 13.0 |
| 0.75 low | 5,896 | 2,680 | 1,473 | 282 | 3.8 | 11.6 |
| 0.6 low | 4,339 | 2,640 | 1,451 | 307 | 3.0 | 11.0 |

The rules-block cache works in production: about 2.6k tokens read per call, with almost no cache writes.

## Results: Haiku page screen (D)

Production cuts the page at **2300 px** wide into 4 overlapping quarters, plus an overview at 1600 px with a grid.
The variants change the quarter width (`haiku_screen.WIDTH`) and the overview size (`OVERVIEW_PX`).

Pages:
- each page is fetched once at 2300 px, grayscale, and resized locally;
- 414 pages in all: the 50 screen-test issues (334 pages, gold = a full read of every tile) and the 81 local-report
  pages of the 80 reader issues;
- that makes **107 pages with a local report**.

Each variant was run 3 times.

| variant (quarters px / overview px) | misses of 107 local pages, per run | false alarms of 307 non-local screen-test pages | tokens/page | $/page | $/issue (×2.36 pages) | Δ screen $ | verdict |
|---|---|---|---|---|---|---|---|
| **production 2300 / 1600** | **2, 1, 1** | 4, 3, 3 | 16,160 | 0.00176 | 0.0042 | - | - |
| 1900 / 1600 | 2, 3, 2 | 3, 1, 2 | 12,520 | 0.00140 | 0.0033 | −20% | fail (every run ≥ production's worst) |
| 1600 / 1600 | 3, 3, 4 | 1, 1, 2 | 10,240 | 0.00118 | 0.0028 | −33% | fail |
| 1600 / 1200 | 3, 3, 3 | 1, 0, 1 | 9,140 | 0.00107 | 0.0025 | −39% | fail |

The pages missed:
- **Wichita 1887-03-23 p8.** A one-sentence news item quoting mill prices. Every model missed it in the original
  screen test. Production caught it in all 3 runs; 1600 px missed it in 5 of 6 runs, 1900 px in 1 of 3.
- **Chariton Courier (Keytesville, Mo.) 1908-04-17 p4.** Missed by every 1900-px run and 3 of 6 1600-px runs, against 1 of
  3 production runs.
- Two pages miss at random at every resolution: sn84028473 1918-06-21 p5 and sn84029853 1905-06-15 p7.

Lower resolution gives fewer false alarms, so the screen does get "more conservative". But the screen exists for
recall, and its misses rise by about one page in 100. The screen is about 11% of pipeline dollars, so 1600 px would
have saved only about 4% of total dollars.

## Spend

| part | $ |
|---|---|
| Sonnet reader runs (16 runs × 80 issues, plus 1 smoke call) | 35.72 |
| Haiku screen runs (12 runs × 414 pages) | 6.71 |
| **total** | **≈ 42.4** |

## What next (not done here)

- The largest source of lost rows and of noise is **misaligned row fields**, not resolution or effort.
  - 10% of Sonnet's price rows have 9 fields instead of 8.
  - `fix_row` usually re-aligns them. When the grade is filled and the stray empty field sits after it, it picks the
    wrong one: it drops the first empty field, so the commodity lands in the section slot.
  - A first try at dropping the right-most empty field instead re-aligns these rows. It breaks a Canton pattern,
    where the section was written in the commodity slot.
  - So the fix needs its own test, for example a validator error ("price in the per field") that sends the reply
    back for its one retry.
- Levers that need no accuracy test remain (cost_map §4):
  - `_R` check readings on Sonnet: an owner decision;
  - the instrumentation items.

## Reproduce
```
COST_LEVERS_DIR=<scratch> python3 scripts/experiments/cost_levers.py select | prep | run s0.75_medium 1 | score | table
COST_LEVERS_DIR=<scratch> python3 scripts/experiments/screen_res.py fetch | run 2300 1600 1 | score
```
Outputs:
- `output/cost_tests/cost_levers_ids.json` (the 80 issues);
- `cost_levers_results.json` (per run and per issue: matched, differ, missed, cells lost, $);
- `screen_res_results.json`;
- `cost_levers_tables.md`.

Raw replies are in the scratch work dir and were not kept.
