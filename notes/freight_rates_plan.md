# Freight rates and intermediary market power: plan

Status: pilot done (Georgia Standard Tariff, 1908). Not yet scaled. Branch `claude/freight-rates`.
Companion notes: `notes/freight_literature.md`, `notes/freight_sources.md`, `notes/freight_margins_coops.md`.

## 1. Question and accounting

For a good sold out of town *i* to terminal *T* (wheat, corn, oats, hogs, cattle in exporting areas):

    p_T,t − p_i,t = f_iT,t + c_i,t + μ_i,t

where f = freight per unit, c = handling, shrink, interest, storage, grading, risk, and μ = the intermediary's markdown. With f measured, the residual is c + μ. The tests below separate μ from c by using *changes* (pass-through, rate shocks, entry) rather than levels, since c is plausibly stable over short windows while μ responds to conditions.

**Direction depends on region.** The candidate centers (Harrisburg, Charlotte, Augusta, Richmond, Huntington) are mostly in grain-deficit areas. The Industrial Commission (1900–01, v.6 pp.72–73) says Pennsylvania and North Carolina grain prices were set by the nearest western primary market plus freight. So in the South and East:
- corn, flour, hay and (often) pork are **imported**: p_i = p_T + f_Ti + c + μ. The intermediary is a seller (merchant or dealer), and μ is a markup.
- cotton (South), tobacco, butter, eggs and local livestock are **exported**: the farm-gate formula above applies, and μ is a markdown.

The test design is the same in both directions; the sign of freight flips.

## 2. Sources chosen

| Purpose | Source | Why |
|---|---|---|
| Intrastate local legs, GA (Augusta region) | Railroad Commission of Georgia, *Standard Tariff* and classification, every annual report 1900–1925 (IA and HathiTrust; DLG has OCR for 1901–1925) | Statutory maximum by distance (5–460 mi), all classes. Grain is Class D, which takes no railroad percentage, so column D is the maximum on every Georgia road. Reprinted each year, so changes can be dated. Pilot done for 1908. |
| Intrastate, NC (Charlotte region) | NC Corporation Commission reports; 1907 report railroad tariffs pp.82–135 | Railroad-by-railroad tariffs printed sideways. Needs vision transcription. |
| Intrastate, VA (Richmond region) | VA State Corporation Commission 1911 volume, "Mileage Freight Rates on Railways in Virginia" pp.193–280 | Class and commodity tariffs by railroad, incl. grain and livestock carloads, per car by distance. |
| SC (Augusta and Charlotte regions) | SC Railroad Commission reports (HT rec 008922915) | Schedule likely but **not verified**. Shard 0 checks it. |
| PA, WV (Harrisburg, Huntington) | No state freight schedule exists. Use interstate sources only (below) and rail distance. | Freight measurement is weakest here. **This should count against Harrisburg and Huntington when choosing the region.** |
| Midwest (if region moves) | Illinois 1906 schedule (IA specialreportofr00illirich); Iowa Distance Tariff supplements (1916); Minnesota 1907 ch.232 | Clean OCR (IL). Full Iowa schedule not found. |
| Inbound/through rates to the region | USDA Yearbook freight tables (Chicago–New York lake/rail/all-rail; KC/Omaha to ports; live stock from Chicago), 1900–1922 | Clean OCR. Gives the terminal-to-seaboard leg. Through rates from Ohio River crossings to Southern points still missing (see threats). |
| System-wide shocks | USRA General Order 28 (HT rec 002101245); ICC v.58 (Ex Parte 74); v.64 (grain and hay 1921); v.68 (Reduced Rates 1922) | Percentage changes by rate group and dates. |
| Station distances | Georgia reports print station-mileage tables by railroad (1908: leaves ~378–394); Atack railroad GIS on `claude/maps` | Needed to map towns to distance bands. |
| Margin benchmarks | FTC 1920 v.1; Kansas Bull. 246; Minnesota Bulls. 152, 224; USDA Bull. 558; Harvard retail bulletins | Priors on the size of c. |
| Entry and number of buyers | Iowa 1903 dealer directory; trade-journal "Town, State" items; Nourse 1923 (Iowa); Minnesota 1925 buyer census; for the South, cotton-warehouse lists (Nixon 1915, county-level only) | Town-level lists exist mainly for the Midwest. |

## 3. Freight table schema

`prompts/freight/freight_schema.csv` defines the long format. Core fields:

`table_id, state, issuer, tariff_name, basis (distance|point_to_point|percent_change), origin, destination, distance_lo_mi (exclusive), distance_hi_mi, class_code, commodity, cl_lcl, unit (cents_per_100lb|cents_per_bbl|cents_per_bu|dollars_per_ton|dollars_per_car|percent), rate, rate_printed, effective_from, effective_to, in_force_evidence, scope, source_title, source_url, printed_page, leaf, transcription, second_key, verify_status, flag, note`

Commodity rates come from a class table joined to a per-year class map (`data/freight/ga_class_map_1908.csv`: grain D, flour C, hay D, cattle and hogs CL class 3, LCL class 2). Convert cents/cwt to cents/bu with 60 lb wheat, 56 lb corn and rye, 32 lb oats, 48 lb barley. Distance rule (GA): where the exact distance is not shown, the next greater distance governs.

## 4. Identification, by test

Notation: i town, t week, T terminal, d_i rail distance to the shipping or receiving point.

**Test 1: pass-through of terminal prices, with asymmetry.**
- Regression: Δp_i,t = Σ_k β_k⁺ Δp⁺_T,t−k + Σ_k β_k⁻ Δp⁻_T,t−k + town and month effects, estimated within periods where f is constant (between dated tariff changes).
- Benchmark: with constant per-unit freight and competitive intermediaries facing constant marginal cost, long-run pass-through is 1.
- Under market power, pass-through depends on the curvature of farm supply (or retail demand). Weyl–Fabinger and Bulow–Pfleiderer turn pass-through into incidence. Atkin–Donaldson show how to correct price-gap trade-cost estimates for markups using pass-through. Asymmetry tests follow Peltzman (2000).
- Heterogeneity: interact β with number of buyers and co-op presence.
- Caveats:
  - Pass-through below 1 also arises under competitive spatial pricing with freight absorption (Graubner–Balmann–Sexton 2011), so a low β is not proof of collusion. Comparisons across towns with different buyer counts are more informative than the level.
  - Stale weekly quotes mechanically lower short-run β. Use long-run sums and drop repeated quotes as a robustness check, following Brunt & Cannon on stale prices.

**Test 2: incidence of dated system-wide rate shocks.**
- Shocks:
  - USRA GO 28, June 1918 (~25%)
  - Ex Parte 74, decided July 29, 1920 (percentages by rate group; western group 35%)
  - 1921 grain and hay reduction (half the 1920 increase)
  - Reduced Rates 1922 (~10%)
  - Exact effective dates still to be transcribed (shards S30–S32).
- Because the changes were percentages, Δf_i = g·f_i(d_i): the dose rises with distance.
- Regression: event study of the spread s_i,t = p_T,t − p_i,t on Δf_i, with incidence share θ = Δs_i / Δf_i. Competitive pricing with an elastic terminal and inelastic short-run farm supply implies θ ≈ 1 for exporters (farmers bear the freight). Imported goods: θ ≈ 1 means consumers bear it.
- Identification comes from the distance gradient within a shock date, which differences out common terminal-price moves.
- Threats:
  - 1920 was also the start of the farm price collapse, which is common to all towns but may interact with distance.
  - Intrastate rates often rose later than interstate rates, because state commissions resisted. This is a second source of timing variation, but it must be measured state by state from the commission reports.
  - Wheat was price-controlled 1917–20 (Food Administration and Grain Corporation guaranteed price with zone differentials), and hogs had price floors 1917–19. Use corn, oats and unregulated goods for the 1918 shock, or model the controlled period separately.

**Test 3: margins and number of buyers; co-op entry.**
- Regressions:
  - residual r_i,t = p_T,t − p_i,t − f_i,t on number of buyers N_i,t
  - event study around the founding date of a farmers' cooperative elevator (or, in the South, a farmers' warehouse or livestock shipping association), with never-treated and not-yet-treated towns as controls (staggered difference-in-differences).
- Expected under market power: r falls at entry. Contemporary testimony suggests 1–6¢/bu (Kenkel 1922).
- Threats:
  - entry is endogenous to high margins, so check pre-trends
  - co-ops paid patronage dividends, so the posted price understates the effective price and biases the estimate toward zero (USDA Bull. 371)
  - grading and dockage change at entry (Kenkel)
  - the newspaper quote may be the co-op's own price
  - in the candidate Southern and Eastern regions, town-level entry lists are thin (see `notes/freight_margins_coops.md`)

**Test 4: retail margin.**
- m_i,t = p^ad_i,t − p^wholesale_T,t − f^in_i,t, where f^in is the LCL or CL class rate (via the class map) from the wholesale point to town *i*.
- Compare m with Harvard operating-expense ratios (grocery expense 14–15% of sales in 1918–19; gross margin 19% in 1923) to bound the markup.
- Pass-through and rate-shock designs as in tests 1–2, applied to staple goods with clear wholesale quotes (flour, sugar, coffee, lard).
- Threats: product and pack differences between ad and wholesale quote; credit versus cash prices (Ransom–Sutch dual prices); loss leaders.

## 5. Main threats (all tests)

1. **Published vs actual rates.** Before the Elkins (1903) and Hepburn (1906) Acts rebates were common, so published rates overstate what large shippers paid. State standard tariffs are maximums: Georgia lets roads charge less, and the commission orders list reductions. Mitigation: treat the tariff as an upper bound before 1906; check commission complaint dockets for actual charges; rely mainly on changes.
2. **Through vs local rates; basing points.** Interstate shipments into the South moved on through rates built from basing points (rate to a basing point plus the local rate beyond). A state tariff gives only the local leg. Through rates from Ohio River crossings (Cincinnati, Louisville) and from Chicago or St. Louis to Southern points are not yet located in digitized form. The NC 1923 brief in the ICC Southern class rate case (IA corporationcommi00nort) and the ICC Reports are the next places to look.
3. **CL vs LCL, minimum weights, transit privileges.** Farmers' sales are aggregated by dealers into carloads, while store goods arrive LCL. Milling-in-transit lets grain move at through rates via mills. Record cl_lcl and minimum weights. Treat flour and grain in mill towns separately.
4. **The residual is not pure markup.** It includes handling (benchmarks: 1–5¢/bu Midwest; 4.7¢ Minnesota 1922–23; 7–8¢ full cost Kansas 1920s), shrink, interest, storage, grading and dockage, and price risk. Only changes and cross-town comparisons isolate μ.
5. **Quote quality.** Newspaper local markets may be buying or selling prices, stale, or rounded (Norton & Wilson 1930). Grade is often unstated. Terminal quotes must match grade and timing: country weekly vs daily terminal close.
6. **Which terminal.** Exporters ship to the market with the highest net price, which can change over time. Estimate using the max-netback terminal and report alternatives.
7. **Price controls 1917–20** for wheat and hogs (see test 2).
8. **Distance mapping.** Short-line mileage vs actual routing; junction rules (Georgia applies the standard tariff over connecting lines under its own rules). Use the station-mileage tables in the reports where possible.

## 6. Pilot results (Georgia Standard Tariff, 1908)

- Page: 36th Report (1908) p.324, https://archive.org/details/reportrailroadc01georgoog/page/n332 . 56 distance rows × 14 classes = 784 cells.
- Transcribed by vision from cropped page images: `data/freight/ga_1908_standard_tariff_wide.txt`. Long format: `data/freight/ga_standard_tariff_1908_long.csv`.
- Second key from a different scan of the 1903 printing (`ga_1903_standard_tariff_wide.txt`). The two disagree in one cell: H at 450 mi, which reads 58 in the 1908 scan and 56 in the 1903 scan. Set to 56 and flagged. The second key was done by the same transcriber, so it is not fully independent.
- Machine check against DLG OCR of a third physical copy (`scripts/freight/dlg_crosscheck.py`): 701/728 aligned cells agree on the integer part (96.3%). All 27 disagreements are OCR 3/8, 5/6 or fraction-glyph errors, except B at 370 (DLG 36, ours 35; both our scans read 35, and 35 fits the column). DLG also reads 56 at H/450.
- OCR findings:
  - archive.org `_djvu.txt` loses the row structure.
  - Tesseract 5.3, cell by cell, reached 46% integer agreement.
  - So vision transcription is required, and DLG-quality OCR is useful as an automatic second key.
- Hand-check for the user: `output/freight/handcheck/`
  - `ga1908_sample_rows.png`: 12 random rows, page image with our values underneath
  - `ga1908_classD_grain_column.png`: the full grain column beside our values
  - `ga1908_flag_H450.png` and `ga1903_rows440_460.png`: the flagged cell in both printings
  - `sample.csv`: reviewer columns to fill in
  - `ga1908_dlg_crosscheck.csv`
- Rule context (from the report): grain is Class D, and C, D, F, J and P take no railroad percentage in any freight-tariff class, so the D column is the binding intrastate maximum for grain on every Georgia road.
- Grain rates, cents per 100 lb: 3.5 at 5 mi, 8 at 50, 11 at 100, 15.5 at 200, 23 at 400. As cents per bushel of corn (×0.56): about 2.0, 4.5, 6.2, 8.7, 12.9.

## 7. Shard design for bulk transcription

- `work/freight_shards.csv` lists one row per shard: a contiguous run of page leaves holding one table or one railroad's tariff (≤ ~12 leaves, about one session).
- Columns: `shard_id, priority, region, source_id, repo, ia_or_htid, leaves, table_desc, state, year, unit_hint, class_map_needed, second_key_source, est_leaves, status, assignee, commit`.
- Each co-author runs one shard in their own Claude Code session with the pinned prompt `prompts/freight/transcribe_prompt.md` (v1) and schema `prompts/freight/freight_schema.csv`. No paid APIs; transcription is by the session model from page images.
- Outputs per shard: `data/freight/<shard_id>_wide.txt`, `_long.csv`, optional `_class_map.csv`, and hand-check crops in `output/freight/handcheck/<shard_id>_*`.
- Every shard is double-keyed: against another year's printing where the table recurs (Georgia), or against DLG or IA OCR where it is usable. Disagreements are resolved by zooming in and recorded in `verify_status`.
- To claim a shard, set `status=claimed` and `assignee`, then commit and push before starting. This avoids two people taking the same row.
- Priority depends on the region:
  - Georgia/SC shards (Augusta) and NC (Charlotte) are P1 if those regions are chosen; VA is P1 for Richmond.
  - National shock shards are P1 for every region.
  - Midwest shards are P3 unless the region moves.
- Rows with `leaves=locate` need a short locating step first: find the leaves, update the row, then transcribe.

## 8. Next steps (after review)
1. User review of the hand-check sheet. If the error rate is acceptable, fix the double-key protocol.
2. Choose the region (`output/coverage/REPORT.md` on main). Then reprioritize shards.
3. Run the national shock shards (S30–S32) and the Georgia year-series shards to date tariff changes, 1900–1925.
4. Find through rates into the region (threat 2) before any test-2 estimates for imported goods.
