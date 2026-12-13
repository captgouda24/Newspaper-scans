# Elevator charge caps and downgrading (waterbed): first feasibility pass

**The idea (owner).** A state cap on elevator storage and handling charges may bind. If it does, an elevator with local
market power could recoup the lost charge by grading or docking farmers' grain harder. Year by year after a binding
cap, this would show up as:
- a larger wheat margin (Chicago − local − freight);
- more local quotes at low grades;
- a wider local No.2 − No.3 spread.

Script: `scripts/caps_downgrading/town_grades.py`. To rerun:
1. Flatten the queue-state `results/market_local` with `scripts/markets/commodities.py flatten`.
2. Fetch `data/dun_near/paper_towns.csv` from `claude/dun-near-papers`.
3. Run `python3 scripts/caps_downgrading/town_grades.py --prices <flat.csv.gz> --towns <paper_towns.csv>` (about 2 min).

Every number below is in `results.csv`. The other outputs here are:
- `grade_counts_*.csv` and `grade_multi_issue.csv`: grade counts;
- `wheat_yearly_by_state.csv`: year-by-year series;
- `town_month_grades.csv.gz`: the town × month panel;
- figures `fig_*.png`.

## Bottom line

1. **The test cannot be run on the laws that matter.** The real elevator-charge caps in `data/rail_laws` are:
   - IL 1871 (2¢/bu, Chicago terminal elevators);
   - MN 1885 (terminal elevators) and MN 1895 (country elevators, charges set by the commission);
   - ND 1891 (2¢/bu, country elevators too).

   **None of IL, MN or ND has a single town grain quote in the market_local readings so far.** The towns we have are
   in OH, KS, IA, MI, NE and MO. Their only coded elevator or warehouse events are:
   - NE 1891: warehouses put under the Board of Transportation, with grain inspection. No cap was verified, and
     enforcement is doubtful.
   - KS 1897: a state grain inspector.
   - KS 1905: a warehouse-receipt law.

   None of these is a charge cap. So the "binding" proxy is **unknown or not applicable** for every event we can
   estimate. ND 1891 is the one law that states a cap on country elevators (2¢/bu for receiving, 20 days' storage
   and delivery). Its pre-law charges are not in our sources. Kansas's charges before 1905 are unknown too.
2. **Grades are in the quotes, but mostly for wheat.** Of 16,553 local wheat quotes, 4,947 (30%) carry a numbered
   grade (No.1–No.4, with "rejected" counted as No.4). Only 462 of 15,733 corn quotes and 407 of 12,165 oats quotes
   do (about 3%).
   - Graded wheat is concentrated in Kansas (2,132) and Ohio (1,230), then MI, MO, NE and IA (about 300–600 each).
   - 1,337 town-dates quote two or more wheat grades (527 of them in KS), which gives a local grade spread.
   - In practice, though, the grade outcomes come from **1–4 towns per state-year**.
   - The control states have almost no graded quotes inside the event windows. So every event study of the
     low-grade share or the No.2 − No.3 spread is **unidentified** (skipped: rank or too few control obs).
   - What is left is description (below).
3. **Wheat excess margin around the events:** no consistent sign, and nothing passes few-cluster inference.
   - NE 1891: the wheat margin *falls* after the law (Nebraska towns get closer to Chicago-minus-freight). The
     pooled post coefficient is −7.7¢/bu (town SE 2.7; wild-cluster-bootstrap p = 0.12, 4 state clusters) against
     IA+MI+OH controls.
   - KS 1897: the margin *rises* by +3.5¢ (town SE 2.1; WCR p = 0.22).
   - Pre-trends are visible in both. The corn and oats placebos move by similar amounts in some years.
   - So the waterbed story is **not supported and not testable here**.

## 1. Grades in local quotes

Graded wheat quotes (No.1–No.4, rejected counted as No.4) by state and decade:

| state | 1870 | 1880 | 1890 | 1900 | 1910 | 1920 | all |
|---|---|---|---|---|---|---|---|
| KS | 418 | 567 | 475 | 600 | 48 | 24 | 2132 |
| OH | 394 | 276 | 283 | 49 | 212 | 16 | 1230 |
| MI | 69 | 154 | 47 | 20 | 276 | 47 | 613 |
| MO | 44 | 243 | 11 | 2 | 7 | 0 | 307 |
| NE | 81 | 99 | 18 | 69 | 33 | 3 | 303 |
| IA | 139 | 85 | 33 | 0 | 42 | 0 | 299 |
| other (DE, MD, PA) | 0 | 37 | 0 | 26 | 0 | 0 | 63 |
| **all** | 1145 | 1461 | 867 | 766 | 618 | 90 | 4947 |

- **By grade (wheat):** No.1 773, No.2 2,281, No.3 1,233, No.4/rejected 660.
- **Issues quoting 2+ wheat grades:** KS 527, OH 319, MI 202, IA 107, MO 99, NE 75.
- **Other grade-like words.** Variety and class words (red, white, hard, soft, winter, spring) appear in about 24%
  of wheat quotes. They are not used here.

**Year by year** (`fig_wheat_yearly.png`, `wheat_yearly_by_state.csv`):
- In Kansas, the share of graded wheat quotes at No.3 or lower swings between 0.3 and 0.77. It is high in
  1876–80 and again in 1903–07.
- The Kansas No.2 − No.3 spread is about 10¢/bu in the 1870s–80s and about 3¢ from 1888 on. It does not break
  around 1897 or 1905.
- Nebraska's series are too thin (1–3 towns, with gaps) to read.

**Caveat for any grade outcome.** A newspaper's list of grades is a menu of posted prices. It is not the grade
actually assigned to a farmer's load. A rising share of low-grade *quotes* means the paper prints more low grades, which
is at best a weak proxy for harder grading. Dockage (pounds deducted) is never in these quotes.

## 2. Event studies (town × month, town and year-month fixed effects)

**Outcome.** excess = Chicago monthly price (NBER, cents/bu) − local price − DH freight to Chicago (cents/bu).
- For wheat, the local No.2 quote is used where one exists; otherwise the median quote.
- The NBER Chicago wheat series is the cash series. Its grade is assumed to be the contract grade (No.2 spring);
  this is not verified.

**Design.**
- Event-time dummies run from −5 to +10. The endpoints are binned, and −1 is the reference year.
- The sample is a ±8/15-year calendar window.
- Controls are never-treated states: IA (the "IA+MO" spec, since MO has no towns in the windows) or IA+MI+OH.
- SEs are clustered by town. Wild-cluster restricted bootstrap p-values are by state (Webb weights, 999 draws).
- **With 2–4 state clusters no inference is reliable.** The WCR p-values are the honest ones, and none is below
  0.1 for a pooled effect.
- `panel_frac.csv` is not needed, because the events are dated by year: NE 1891 has no month, and KS 1897 and
  KS 1905 are annual.

Pooled post (years 0..10) vs year −1:

| outcome | event | controls | coef ¢/bu | town SE | WCR p (state) | treated towns | treated town-months post |
|---|---|---|---|---|---|---|---|
| wheat excess | NE 1891 | IA+MI+OH | −7.7 | 2.7 | 0.12 | 12 | 455 |
| corn excess (placebo) | NE 1891 | IA+MI+OH | −0.3 | 2.0 | 0.82 | 12 | 422 |
| oats excess (placebo) | NE 1891 | IA+MI+OH | n/a: no NE oats quotes before 1891 in window (year-by-year post coefs −6 to +4) | | | 11 | 447 |
| wheat excess | KS 1897 | IA+MI+OH | +3.5 | 2.1 | 0.22 | 15 | 417 |
| corn excess (placebo) | KS 1897 | IA+MI+OH | −0.9 | 0.9 | 0.46 | 16 | 459 |
| oats excess (placebo) | KS 1897 | IA+MI+OH | +1.7 | 0.8 | 0.13 | 12 | 385 |
| wheat excess | KS 1905 | IA | +1.9 | 3.0 | 0.10 (2 clusters) | 11 | 140 |

**Year by year** (wheat, IA+MI+OH controls; `fig_event_excess.png` uses IA only):
- **NE 1891:** pre-years are −3 to +2¢. After the law the margin is +2 (year 0), +0.5, −7, −19, −16, then about
  −9¢ through year 10.
- **KS 1897:** pre-years run from +10 (year −5) down to −2.5 (year −2), a downward pre-trend. After the law it is
  +2 to +9¢.

Neither pattern looks like a clean break at the law. Both are within the noise of 12–15 treated towns in a single
state.

**Grade outcomes** (low-grade share, No.2 − No.3 spread, No.2-only margin): skipped in every spec. There are too few
graded control observations in the window, and the event dummies are collinear with the fixed effects. See the
`skipped*` rows in `results.csv`.

## 3. Terminal (Chicago) inspection by grade

**Located, not extracted.** The sources are listed in `data/grain_grades/terminal_grade_sources.csv`.

- **Chicago Board of Trade, *Annual Report of the Trade and Commerce of Chicago*.** Archive.org has about 50 distinct
  volumes from 1860 to 1922, plus University of Illinois scans of v.29–44 (1886–1901; report no. N = year 1857+N).
  - Each volume has "Number of cars inspected in, by months, during the year" (State Inspection Department). It
    gives wheat by class and grade (No.1–4, no grade; winter, hard, red, spring, white, mixed), corn, oats, rye and
    barley. It is on printed p. ~20–22.
  - It also has "Statement of grain received by lake and canal and inspected" (bushels by grade).
- **Illinois Railroad and Warehouse Commission annual reports.** 1872, 1876–79, 1886, 1888–1902, 1912–13 are on
  archive.org. The Chief Inspector's section gives Chicago inspection by grade from 1871.
- **Minnesota Railroad and Warehouse Commission reports** (Minneapolis and Duluth inspection from 1885) were not
  found on archive.org. They are probably on HathiTrust.

**Why nothing was extracted.**
- The archive.org OCR of these tables is column-scrambled. The grade labels come out as one list, and the monthly
  columns and the "Total" column follow as separate number lists.
- The Google scans are worse: many cells are garbled.
- A per-grade annual total therefore needs page-image transcription (a vision read of one page per volume). That is
  about 60 pages for Chicago 1871–1922.
- `data/grain_grades/terminal_grades.csv` was **not** built, and there is no plot of the share graded No.2 or better.

## What would make this convincing

1. **Town quotes from the capped states.** Read market_local issues from **ND** (cap 1891, country elevators), **MN**
   (1895 country-elevator schedule), **SD** and **IL**, about 10 towns each with years either side of the law. These
   are the only states where the cap plausibly bound at the country elevator. paper_towns lists 24 ND and 31 MN
   towns.
2. **The pre-law charge.** ND's 2¢ cap needs the earlier elevator charge (Dakota territorial reports, the 1890 ND
   commission report, farmers' complaints) to say whether it bound. MN 1895 needs the commission's actual schedule.
3. **Terminal grade shares.** Transcribe the CBOT "cars inspected in" tables (one page per year), plus Minneapolis and
   Duluth from the MN commission reports. Country downgrading shows up as a gap between the grade a farmer is paid on
   and the terminal grade the same grain receives. Terminal shares by origin state are the best available proxy.
4. **Dockage and price-by-grade at the country point.** Minnesota and North Dakota commission complaint files and
   the Industrial Commission (1901) testimony give direct evidence on docking that a price series cannot.
