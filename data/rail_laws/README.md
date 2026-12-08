# Railroad-rate and grain-elevator regulation, state x year, 1865-1925

A hand-coded panel of state laws on railroad freight rates and on grain elevators and warehouses. It is meant for
relating local grain prices (wheat basis vs. Chicago-minus-freight) to the regulatory regime.

The CSVs are built by `python3 scripts/rail_laws/build.py` from the hand-coded rows in
`scripts/rail_laws/rows/<ST>.py` and `rows/federal.py`. To fix or add a law, edit the rows file and rebuild. Never
edit the CSVs by hand. The build checks ids, the type vocabulary, commission powers, the enumerated fields, and
that every end date is on or after the effective date.

States: IA, KS, NE, OH, MI (first priority), then MN, ND (with Dakota Territory 1885-89), IL, WI, MO.
**South Dakota is not coded.** Coverage is deepest for IA, KS, NE, MN and ND; it is thinnest for IL, WI and MO
(the Granger era plus a few 20th-century acts).

## Files

| file | content |
|---|---|
| `laws.csv` | One row per act, commission schedule or court decision (102 rows). |
| `federal.csv` | Federal acts and U.S. Supreme Court decisions that bound the states (25 rows). |
| `panel.csv` | State x year, 1865-1925, with indicators as of **July 1** of each year. |
| `panel_frac.csv` | The same indicators as the **share of the year** in force (mean over the 1st of each month). Count columns are omitted. |
| `sources/*.txt` | Excerpts (OCR or text layer) of the source passages behind each row. Each file starts with its source URL and citation. |

## laws.csv columns

- `law_id`: `ST-YEAR-KEY`. The key is usually the session-law chapter number; otherwise a short tag (`DIST`, `TARIFF`, `CONST` ...).
- `year_enacted`, `date_enacted`, `date_effective`, `date_ended`: ISO dates, possibly partial (`1874`, `1874-03`).
  - `date_ended` is when the law stopped being in force: repealed, superseded, invalidated or enjoined.
  - Blank means in force through 1925, or that the end was not traced (see `end_how`).
- `end_how`: how it ended (repeal, replacement, court decision, injunction), with the citation.
- `law_types`: one or more of the types below, separated by `;`.
- `grain_specific` (y/n): the law names grain explicitly, e.g. a grain column or class in a rate schedule, or a grain-elevator law.
- `covers_grain` (y/n): the rule applies to grain traffic, whether or not grain is named.
  - A general class-rate schedule that excludes commodity rates has `covers_grain=n`.
  - An anti-discrimination act has `covers_grain=y`.
- `commission_powers` (rows that create or restructure a commission): one of
  - `statistical`: inspection and returns only.
  - `advisory`: investigates complaints and recommends; no binding orders.
  - `enforcement`: may sue or prosecute, or its findings are prima facie evidence on complaint, but it cannot prescribe a general tariff.
  - `rate-setting`: prescribes binding or prima facie maximum rates or schedules, or substitutes tariffs on complaint.
- `provisions`, `numeric_details`: the main provisions, with rate figures where they were read.
- `citation`: session-law chapter (or page) and approval date as far as verified. Text in parentheses says what was not identified.
- `source_urls`, `quote`: a short verbatim quote from the source. OCR spelling is lightly normalized.
- `source_type`:
  - `primary`: statute text, an official compilation, or a U.S. Supreme Court opinion quoting the statute.
  - `secondary`: a historian, the Cullom Committee summary, or a commission's own description.
  - `primary+secondary`: both.
- `verified_primary`:
  - `y`: the provisions coded were read in primary text.
  - `partial`: some were read, the rest come from secondary sources (see notes).
  - `n`: secondary only.
- `coding_confidence`: high/medium/low. `notes` say why. A row that is only from general knowledge is always `low` and says so.

### law_types

| type | meaning |
|---|---|
| commission | creates or restructures a railroad commission or commissioner (see `commission_powers`) |
| max_freight_rates | maximum freight rates fixed **by statute** (schedule, distance tariff, freeze at a past date's rates, per ton-mile cap) |
| commission_rate_schedule | a maximum freight schedule actually **prescribed by a commission** (dated row) |
| passenger_rate_cap | maximum passenger fare |
| anti_discrimination | bans unjust discrimination between persons or places |
| long_short_haul | no greater charge for a shorter than a longer haul (pro rata clauses included) |
| pooling_ban, rebate_ban, pass_ban, tariff_publication | as named |
| joint_rates | commission power over joint or through rates |
| warehouse_regulation | licensing, bonding, receipts or supervision of public grain warehouses and elevators |
| elevator_rate_cap | statutory or commission maximum storage and handling charges |
| grain_inspection | state grain inspection or grading |
| elevator_access | railroads must allow elevators or warehouses on the right of way, side-tracks or loading platforms |
| car_distribution | railroads must furnish cars in order and without discrimination |
| grain_trade | other grain-market rules (bans on buyer combinations, state elevator, grain-buyer licensing) |
| coop_enabling | general cooperative-association act |
| constitution | constitutional provision (enabling; not itself a cap) |
| repeal | repeals earlier regulation |
| court_invalidation | a court decision. A row whose only type is this is an **event**: it is never "in force", but it is counted in `n_court_events`. |

## Panel variables (panel.csv / panel_frac.csv)

A row counts as in force on a date if `date_effective <= date < date_ended`. Partial dates are read as follows:

- A year-only date counts as July 1. In panel.csv this means "in force by mid-year".
- A year-month date counts as the 1st of that month.

Use `panel_frac.csv` when the July 1 cut matters. For example, Iowa's 1874 act took effect on July 4.

| variable | definition |
|---|---|
| commission_any | a commission with rank >= 1 is in force |
| commission_advisory_only | the highest commission rank in force is statistical or advisory |
| commission_rate_setting | the highest rank is rate-setting |
| commission_power_rank | 0 none, 1 statistical, 2 advisory, 3 enforcement, 4 rate-setting (max over rows in force) |
| max_rate_law_in_force | a statutory maximum (`max_freight_rates`) or a commission schedule (`commission_rate_schedule`) row is in force |
| max_rate_statutory / max_rate_commission | the same, split by origin |
| grain_rate_cap_in_force | one of those rows has `covers_grain=y` |
| grain_specific_rate_cap | one of those rows names grain explicitly (`grain_specific=y`) |
| passenger_rate_cap ... car_distribution, coop_enabling | a row of that type is in force |
| anti_discrimination | any anti_discrimination, long_short_haul or rebate_ban row is in force |
| inspection_grading | grain_inspection |
| grain_trade_rules | grain_trade |
| n_acts_enacted | rows enacted that year, court events excluded (panel.csv only) |
| n_court_events | court-decision rows that year (panel.csv only) |
| n_rows_in_force, law_ids_in_force | audit columns |

A commission that may *reduce* statutory maxima (Potter-law type: WI 1874, MO 1875) is coded `rate-setting`. A
commission whose schedules are *prima facie* reasonable (IL 1873, IA 1888, ND 1897, MN after 1891) is also
`rate-setting`. Commissions that could only certify or act on complaint without a general tariff are `enforcement`
(KS 1883, IA 1884, MN 1885).

## Read before using

1. **State caps reach only intrastate traffic after Wabash (Oct 1886).** Grain leaving a state was mostly
   interstate, so a state cap or commission schedule often did not touch it. The Kansas Board of Railroad
   Commissioners, 1897 (`sources/KS_1897_report_distance_tariff_grain.txt`): "but little, if any, grain moves under
   the distance tariff ... Nearly all grain shipments are interstate, and over these the Board has no control." Read
   `grain_rate_cap_in_force` after 1886 as "a cap that would bind intrastate grain moves", not as a cap on the rate
   to Chicago. Federal regulation (ICC 1887; real rate power from 1906) is in `federal.csv`.
2. **Enacted is not enforced.** Several caps were dead letters or non-binding, even where the panel codes them in force:
   - OH 1873: 5c per ton-mile, far above actual rates, never enforced.
   - MN 1871: the railroads ignored it.
   - MI 1873 carload proviso; IL 1874 schedules (by the late 1870s actual rates had fallen below the maxima).
   - WI 1876 three-road cap.
   - Rate laws enjoined before taking effect get a `date_effective` equal to the decision that freed them, or an
     end date equal to their start. Examples: NE 1893 Newberry law; KS 1898 Court of Visitation; MN 1907 ch. 232
     (effective 1913-06-09); MO 1905 and 1907 commodity acts; ND 1919 rates (federal control until 1920-03-01).
3. **Federal overrides.**
   - Federal control of the railroads (Jan 1, 1918 to Mar 1, 1920) displaced state rate power (Northern Pacific v.
     North Dakota, 1919).
   - After 1920 the ICC could raise intrastate rates (Wisconsin RR Comm. v. CB&Q, 1922).
   - The Federal Grain Standards Act (1916) displaced state grading for interstate shipments.
   - Lemke v. Farmers Grain (1922) voided North Dakota's grain-buying regulation.
   
   These are federal.csv events. They are **not** netted out of the state panel.
4. Rows from secondary sources only are marked `verified_primary=n`. Rows from general knowledge alone are marked
   low confidence and say so:
   - WI 1905 commission;
   - MN 1893 state-elevator invalidation;
   - KS 1907 fare;
   - several effective dates.

## Sources used

- **Iowa.** Iowa Acts chapter PDFs (legis.iowa.gov) and session tables of contents. Primary.
- **Kansas.**
  - Archive.org scans of Kansas session laws and General Statutes, and Board of Railroad Commissioners reports. Primary.
  - Godard v. Johnson and other cases.
- **Nebraska.**
  - Dixon, "Railroad Control in Nebraska", PSQ 1898. Secondary.
  - Constitution and 1887 act text quoted in Missouri Pacific v. Nebraska (164 U.S. 403).
  - Smyth v. Ames.
  - Nebraska session laws were not available online.
- **Ohio.** Revised Statutes reprinted in Marshall (1903); Railroad Commission of Ohio reports 1907-11; Public
  Service Commission of Ohio first report.
- **Michigan.**
  - Michigan Commissioner of Railroads' statement in the Cullom report (1886, appendix). It quotes the 1855, 1871 and 1873 statutes.
  - legislature.mi.gov compiled text of Act 300 of 1909.
  - Michigan Central v. Michigan RR Comm. (236 U.S. 615).
- **Minnesota.** Official 1897 compilation of the railroad and warehouse laws; Buck, *The Granger Movement* (1913);
  Cullom report; Minnesota Rate Cases (230 U.S. 352).
- **North Dakota.** ndlegis.gov session-law scans by subject (1889-90 to 1923). Primary.
- **Illinois and Wisconsin.** Buck (1913). Secondary. The ilga.gov and docs.legis.wisconsin.gov sites were not reachable.
- **Missouri.** Cullom report; Buck; Missouri Rate Cases (230 U.S. 474).
- **Federal.** U.S. Reports scans at the Library of Congress (tile.loc.gov) for all decisions; Statutes at Large citations for acts.
- **Cross-check.** Cullom Committee report, S. Rep. 46, 49th Cong. (1886), state summaries for 1885. Saved as `sources/*_cullom_1886.txt`.

## Known gaps

- **South Dakota** is not coded. Dakota Territory's 1885 act is coded under ND only.
- **Rate levels.** Grain rate levels in the schedules (cents per 100 lb by distance) are mostly **not extracted**.
  Exceptions: Iowa 1874 (classes), Ohio 1873, the Michigan 1873 carload proviso, and ND 1919 first class.
  The schedules sit in the cited sources.
- **Chapter numbers** not identified:
  - Minnesota 1871-1875;
  - Illinois 1871/1873;
  - Michigan before 1907;
  - Ohio 1873 and 1911;
  - Missouri 1875;
  - Wisconsin 1876 (57 vs 37) and 1905.
- **Kansas.** Kansas 1907 fare and 1911 PUC chapters are unverified. The start date of the Kansas distance tariff is unknown (KS-1893-DIST, low confidence).
- **Nebraska** 1905-1907 acts come from later court opinions and newspapers.
- **Missing later laws:**
  - Illinois after 1874 (1913 PUC; warehouse amendments);
  - Wisconsin 1877-1904 and after 1905 (grain inspection, 2c fare);
  - Missouri 1887-1889 commission and grain-inspection laws, and 1913 PSC;
  - Michigan fare laws;
  - most cooperative-enabling acts (only Iowa 1915 is coded).
- Many effective dates are approximate (year or month). See the notes column.
- Grain inspection is coded where seen. Its absence in a state-year means "not found", not "verified absent".
