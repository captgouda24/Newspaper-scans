# Does every paper print a local market? A sampling check of market_local (2026-12-08)

Question from the owner. Hypothesis H1: every small-town paper printed a local market report, so an issue where we
find none is a sampling or pipeline error. Alternative H2: some papers never printed one (ready-print or patent
insides with only Chicago/New York markets, a town too small for a market, prices only in merchants' ads,
non-commercial papers), and some printed one only now and then.

Data: the finished `market_local` results on `queue-state` (`~/.newspaper-queue/results/market_local`), read at
2026-12-08 06:40 UTC. That is 12,025 results: 10,550 first readings that were actually read, 1,420 second readings
(`_R`) and 55 "NOT READ" (LoC 503s). There are 269 papers in Kansas, Nebraska, Iowa, Ohio and Michigan. 3,967 of the
10,550 issues (38%) have a local report. A **hit** is an issue with at least one report that is not marked `distant`.
Analysis scripts: `scripts/markets/sampling_check/` (README there). The full-page re-read is
`scripts/markets/sampling_fullread.py`. Data: `data/markets/sampling_check/`. Figure: `output/market_local/sampling_check_hit_shares.png`.

## Verdict

**H1 is wrong as stated, but much less wrong than the finished results make it look.**

- **Genuine nevers exist.** They are mostly papers that are not ordinary town newspapers: the African-American
  press, Populist, labour and other reform weeklies, society, school and national-opinion papers, many of them in
  Topeka, Lincoln, Wichita and Des Moines. In 12 such papers re-read in full, no local report was found. They carry
  retail ads, sometimes "highest price paid for produce" ads, and sometimes a distant market.
- **Most papers that report do not do so in every issue.** The column comes and goes in spells that last years
  (P(hit | previous hit) = 0.72, P(hit | previous miss) = 0.19).
- **But about a quarter of the issues the pipeline calls empty are not.** Among empty issues, **about 27% (95% CI 17–38%)** do
  carry a proper local market report when every page is read. That rises to 35% if one-line price items in the
  news count. Correcting for it puts the local-report rate in open paper-decades near **60%**, not the observed 42%. So
  pipeline error explains about a third of the apparent "sometimes" (18 of 58 points). The rest is real
  intermittency, or misses the full read also makes.
- **The screen closes decades that do report.** Some "never" papers, above all the **German, Danish and Norwegian
  papers set in Fraktur**, are pipeline blind spots, not nevers. So are about 20% of decades the 4-issue screen
  closed.

## Part 2: 100 empty issues re-read in full (Sonnet, every page, no screen)

**Method.** `scripts/markets/sampling_fullread.py`. For each page:

- **Image:** one IIIF request (2300 px wide), paced by `scripts/loc_rate.py` through the shared limiter file of the
  live run (`LOC_RATE_FILE`). Staged images were off.
- **Model call:** the image is cut into an overview and four quarters, as `haiku_screen.py` does, and sent in one
  headless `claude -p --model sonnet` call with no tools. If the model says there is a local report, it must name
  the heading and quote the first price lines. It also reports distant markets, ad prices, legibility and the kind
  of page.
- **Size and cost:** 602 pages, about $22 at API prices. One LoC request per page plus one issue lookup.
- **Hand check:** every hit was checked by eye on a full-resolution zoom of its quarter, or on the 2300 px quarter
  where the LoC zoom tile was bad. Every heading and quote was confirmed. One-line news items were separated from
  real reports.
- **Files:** per-issue verdicts in `data/markets/sampling_check/fullread_100.csv`, page verdicts in
  `fullread_pages.json`.

**Sample.** Empty first readings, one issue per paper per stratum, drawn at random with seed 20261208, issues of
12 pages or fewer:

| stratum | population of empty issues | sampled | proper local report found | plus news-item prices |
|---|---:|---:|---:|---:|
| A: "never" papers (no hit in any issue, ≥3 read) | 763 | 40 | **4 (10%, CI 4–23%)** | 4 |
| B: open decade, screen gave 0 regions (no reader looked) | 3,302 | 30 | **10 (33%, CI 19–51%)** | 13 |
| C: open decade, a reader looked at regions | 2,116 | 20 | **5 (25%, CI 11–47%)** | 7 |
| D: closed decade of a paper that reports in other decades | 390 | 10 | **2 (20%, CI 6–51%)** | 2 |
| all, unweighted | 6,571 | 100 | 21 (CI 14–30%) | 26 (CI 18–35%) |
| **weighted by stratum** | | | **27% (CI 17–38%), about 1,800 issues** | 35% (CI 24–47%) |

These rates are lower bounds. The full read itself can miss, for example on faint pages (196 of 602 pages were
rated "fair" legibility). The intervals are Wilson intervals per stratum and a normal approximation when weighted.

### What the misses were (21 proper reports)

| cause | n | examples |
|---|---:|---|
| **Foreign language set in Fraktur: OCR screen saw nothing** (no Haiku screen) | 6 | Stjernen "St. Paul Markedet" (Danish); Der Deutsche Beobachter "Marktbericht ... New Philadelphia Produkten Markt"; Nebraska Staats-Zeitung "Nebraska City Marktbericht"; Stern des westlichen Ohio "New Bremen"; Westbote "Columbus Marktbericht"; Decorah-Posten "Markedsliste" (its region was on p8, the list on p7) |
| **Page filter** (`usual_pages`) dropped the page with the report | 5 | Emporia News p4 (usual 2,3); Democratic Northwest (Napoleon) p10 (usual 5,6,9); Oskaloosa Herald "Local Markets" p4 (usual 3,8); Spirit of Democracy, Woodsfield, p2 (usual 3); Mahoning Dispatch "The Canfield Market" p6 (usual 2,3,7) |
| **Screen region on another page or elsewhere on the page**, so the reader never saw the report | 5 | Weekly Kansas Chief "Troy Markets" p2 (region p4); Stark County Democrat "Canton Grain Market" p8 (region p2); Wichita Daily Eagle "Wichita Markets" p3 (region p4); Perrysburg Journal p4 (region on a distant list on p7; the Haiku screen failed on every page); McConnelsville and Millersburg (region on an ad on the same page) |
| **English OCR screen found nothing** | 4 | Ravenna Democratic Press "Ravenna Market"; Iola Register "Iola Market"; Perrysburg Journal 1885; Tri-County Bulletin "Local Market Report" |
| reader looked at the right region and missed it | 0 | |

The five news-item cases are prices mentioned in local items, not market columns. Examples are "Hogs 6¼ cents;
cattle 4 to 5 cents gross" (Belmont Chronicle), "topped the wheat market ... 93 cents" (Hays) and a mill's feed
price list (Valentine).

**None of the 21 issues had the Haiku screen working.** Only 7 of the 1,165 issues in closed decades were
Haiku-screened. 731 of them (63%) had zero regions, so no reader opened any page. All 109 issues of the
foreign-language closed decades had zero regions. The Haiku screen was switched on 2026-12-08, after most closed
decades were decided.

### The "never" papers in the sample (40 papers, one issue each)

| kind | papers | issue had a local report | distant market printed | ads with prices |
|---|---:|---:|---:|---:|
| ordinary town paper | 22 | 1 (Troy) | 9 | 21 |
| African-American press | 9 | 0 | 1 | 9 |
| foreign-language | 6 | **3** | 3 | 6 |
| political, reform or society | 3 | 0 | 1 | 2 |

The price information the 36 truly empty never-paper issues carry:

- **Distant markets** in 12: Chicago 11 times, St. Louis 9, Kansas City 7, New York 7, Omaha, Duluth, Milwaukee and
  Minneapolis twice each. These are often in the ready-print inside pages (19 pages were "ready-print/boilerplate").
- **Retail ads** in nearly all of them.
- **Produce-buying ads** in several, such as "Highest Market Price Paid for Produce" (Kinsley), "Highest market
  prices paid for butter and eggs" (Yale Expositor), "HIGHEST CASH PRICE PAID FOR POULTRY AND GAME" (Barbour County
  Index) and "Cash paid for Hides, Pelts ... Chickens" (Southern Argus).
- **Price lists in grocery or flour ads** in a few, for example "Pleazall, per 48 lb. sack $2.75 ... Bran, per 100
  lb. 2.50" (Julesburg) and "50 lb sack good Flour, 55 cents" (Weekly Call).
- **None of it** in 2 of the 36.

### Sampling implications

1. **Reopen the closed decades with the Haiku screen, not more OCR samples.** Re-screen the 289 closed decades
   (1,165 issues already read, 731 of them never shown to a reader) with Haiku on every page, about $0.002 a page.
   Reopen any decade with a local page. That costs about $15 for the screen plus readers for the hits. Then add 4
   more Haiku-screened issues per decade still closed. Eight issues bring the false close for a reporting decade
   to about 8–13% at today's per-issue recall, and lower with Haiku's.
2. **Prioritise the foreign-language papers.** The OCR screen's commodity words are English only (`COMM` in `locate.py`,
   `ST` in `screen.py`), and Fraktur OCR is poor, so all 17 foreign-language "never" papers are untested. Three of the six re-read had a local market.
   This is the biggest single source of false nevers. The screen needs German and Danish/Norwegian words (Marktbericht, Markt, Weizen, Hafer, Roggen,
   Kartoffeln; Markedsliste, Markedet, Hvede, Havre). Otherwise such papers should go straight to the Haiku
   screen.
3. **Turn off or loosen the `usual_pages` page filter.** It caused 5 of 21 misses, a quarter. Reports move between
   pages, for example when issues grow from 8 to 10 pages. At the least, take every page into the screen when the
   usual pages show nothing.
4. **Let a reader look at the whole page, not only the region**, when the region is an ad or a distant list.
   Alternatively, screen every page with Haiku even when OCR regions exist. Five misses had the screen pointing at
   the wrong place.
5. **Drop or deprioritise the non-commercial papers.** These are the African-American press, Populist, labour and
   reform weeklies, society papers, Haskell's Indian Leader, the Commoner and the American Issue: 46 of the 107
   never-papers. They are genuine nevers. The 4-issue screen is enough for them, and they could be skipped from
   the title list outright.
6. **Do not read "sometimes" as random noise inside a decade.** Reporting comes in multi-year spells, so spread
   the decade sample across years, as `build_local_index.pick` already does, rather than adding issues within one
   year.


## Part 1: what the finished issues say (no model calls)

![hit shares](../output/market_local/sampling_check_hit_shares.png)

### Per paper: never, or sometimes, but almost never always

| share of a paper's issues with a local report (258 papers with ≥3 issues read) | papers |
|---|---:|
| 0 | 107 |
| above 0 and below 0.5 | 88 |
| 0.5 up to but not including 1 | 58 |
| 1 | 5 |

- **Papers:** the "never" bar is real but thin on evidence. The median never-paper has only 4 to 5 issues read,
  because the paper-decade screen stops after its 4 to 7 sample issues. Papers with a hit have a median of 30.
- **Paper-decades with ≥10 issues read (191):** 188 are mixed. None is "never", and only 3 are "always". The
  hit share is spread almost evenly from 0.05 to 0.9. Among open decades with ≥12 issues the quartiles are 0.18,
  0.38 and 0.67. So the distribution is not bimodal within a paper that reports. A paper that prints a local market
  is found to do so in only about half of its issues.

### Why the misses inside "sometimes" papers (open decades: 9,385 issues, 42% hits)

1. **The screen, not the reader, decides most misses.** 3,302 of the 5,418 empty issues in open decades
   (61%) had **zero** regions after the pre-screen, so no reader looked at any page. Only 8 of 3,310 zero-region
   issues ended with a local report. Issues with at least one region: 65% hits.
2. **The Haiku screen finds more.** In the same open decades, issues screened by Haiku have 49% hits (690/1,400)
   against 38% (1,596/4,226) for OCR-only issues. This is confounded with year, because Haiku came later, but it
   points the same way as the screen test (OCR page recall 81%).
3. **The reader rarely misses.** For 426 second readings where both readings had regions, the second reader found
   a local report the first missed in 13 cases (3%). The reverse happened in 14.
4. **Real on/off spells (H2) are also there.** Between consecutive read issues of the same paper no more than 2
   months apart, P(hit | previous hit) = 0.72 and P(hit | previous miss) = 0.19. Paper-years with ≥6 issues read
   and zero hits number 117, against 60 expected if the decade's hits were spread at random. Some papers start
   or stop their market column partway through a decade. For example, the Ravenna Democratic Press (sn83035083) hit in
   33 of 47 issues read from 1880 to about 1887 and in none after that. Its four decade-sample issues (1885–89) all
   missed, so the screen closed a decade that had reported for seven years.
5. **No seasonality worth designing around.** Month-of-issue issues in open decades hit at 0.56 in DJF, 0.58 in
   MAM, 0.57 in JJA and 0.49 in SON. SON is lower partly because October is the yearly-layer month. 15 of 100
   papers with ≥24 issues show a seasonal difference at p < 0.05, against 5 expected by chance. Clustering in
   time explains most of the excess.

### Paper traits (paper-decades with ≥3 issues read; "open" = at least one local report)

| trait | decades | share open | mean hit share when open | closed decades: issues with a distant report |
|---|---:|---:|---:|---:|
| Ohio | 129 | 0.67 | 0.61 | 0.17 |
| Iowa | 88 | 0.53 | 0.46 | 0.13 |
| Michigan | 67 | 0.45 | 0.47 | 0.36 |
| Kansas | 112 | 0.37 | 0.40 | 0.22 |
| Nebraska | 115 | 0.37 | 0.31 | 0.17 |
| weekly | 410 | 0.48 | 0.47 | 0.20 |
| semi/tri-weekly | 23 | 0.61 | 0.64 | 0.14 |
| daily | 38 | 0.68 | 0.46 | 0.27 |
| English | 463 | 0.52 | 0.48 | 0.24 |
| non-English or bilingual | 48 | **0.12** | 0.34 | 0.01 |
| town of 25k+ in 1910 (Topeka, Lincoln, Wichita, Des Moines, Columbus...) | 94 | **0.31** | 0.52 | 0.11 |
| smaller town | 417 | 0.53 | 0.47 | 0.23 |
| 1870s | 71 | 0.73 | 0.55 | 0.20 |
| 1880s | 77 | 0.57 | 0.49 | 0.21 |
| 1890s | 125 | 0.38 | 0.45 | 0.30 |
| 1900s | 97 | 0.47 | 0.45 | 0.23 |
| 1910s | 88 | 0.42 | 0.42 | 0.07 |
| 1920s | 53 | 0.40 | 0.51 | 0.14 |

Notes on the table:

- Frequency is from Chronicling America's issues per year (upper quartile of years; 40 decades with gappy
  coverage are left out of the rows).
- The 1870s are read far more deeply (68% of monthly issues), so more of those decades get the chance to open.
- Town size is only "in a city on `data/ref/cities_1910.csv`" (25k+). No population is joined for smaller places.
- Fewer than 30% of closed decades have even a distant report, so "ready-print with only Chicago markets" is not
  the typical never-paper either.

### Who the "never" papers are (107 papers, 763 issues, hand-classified from the titles)

| kind | papers | issues read | papers with ≥8 issues read |
|---|---:|---:|---:|
| African-American press (Topeka Call, Colored Citizen, Iowa State Bystander, Leavenworth Advocate, National Reflector...) | 25 | 131 | 4 |
| political, Populist, reform, labour (Commoner, Advocate, Wealth Makers, Wageworker, American Issue, Dearborn Independent...) | 17 | 100 | 5 |
| foreign-language (German, Norwegian, Danish, Slovak, Hungarian) | 17 | 109 | 7 |
| society or institutional (Lincoln Courier papers, Haskell's Indian Leader) | 4 | 35 | 1 |
| ordinary town or county paper | 44 | 388 | 27 |

63 of the 107 never-papers are not general commercial newspapers, so H2 clearly holds for them. Many are city
papers whose readers bought from the city market. The test case is the 44 ordinary town papers. 27 of them have
≥8 issues read with no hit, for example the Leon Reporter (16), Missouri Valley Times (16), L'Anse Sentinel (17),
Yale Expositor (14, 12 of them with distant markets), Alpena Weekly Argus (14) and Barbour County Index (13).

### How many issues tell "never" from "sometimes"

The paper-decade screen reads 4 issues (up to 7 for a daily) and closes the decade if none has a hit.

- **Resampling inside open decades:** the chance that k randomly chosen read issues all miss is 0.58 for k = 1,
  0.40 for 2, 0.31 for 3, **0.25 for 4**, 0.17 for 6, 0.13 for 8, 0.09 for 10 and 0.06 for 12. When the k are
  spread over different years, as the screen picks them, the figures are 0.18 for 4, 0.11 for 6, 0.08 for 8 and
  0.04 for 12.
- **This is a lower bound.** It is computed only over decades that did open, so it leaves out the open decades
  whose sample happened to miss, which is where the danger lies.
- **A direct check:** of 43 closed decades where other issues were read anyway (pre-screen reads, 1-in-50
  audits), 9 (21%) turned out to have local reports.
- **What it implies:** with a 4-issue screen, roughly 20–25% of decades that do report are closed wrongly. To get
  the false-close rate under 5%, read about 12 issues spread over the decade. Alternatively, keep 4 issues but
  re-screen closed decades of ordinary town papers with the Haiku screen and every page, and stop at the first hit.
