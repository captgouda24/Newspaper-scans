"""Ohio. Sources: Cullom Committee report (1886) state summary; Ohio Revised Statutes secs. 245, 3374, 3375 as
reprinted in Marshall, Law Governing Private Corporations in Ohio (1903, archive.org ohiocorplaw00mars); Railroad
Commission of Ohio annual reports 1907-1911 (archive.org report03ohiogoog), which quote the act of April 2, 1906
(98 O.L. 342); First Report of the Public Service Commission of Ohio (archive.org reportofpublicse00ohiorich).
Ohio session laws (Ohio Laws volumes) were not read directly."""
CUL = "https://archive.org/details/reportofsenatese00unitiala"
RS = "https://archive.org/details/ohiocorplaw00mars"
RCO = "https://archive.org/details/report03ohiogoog"
PSC = "https://archive.org/details/reportofpublicse00ohiorich"

ROWS = [
    dict(law_id="OH-1867-COMM", state="OH", year_enacted=1867, date_enacted="1867-04-05", date_effective="1867",
         date_ended="1906", end_how="office absorbed by the Railroad Commission of Ohio created by the act of April 2, 1906 (98 O.L. 342); the commission's reports continue the commissioner's numbered series",
         law_types="commission", grain_specific="n", covers_grain="n", commission_powers="statistical",
         provisions="Commissioner of Railroads and Telegraphs, appointed by the governor for two years: inspects physical condition and safety, collects detailed annual returns (incl. passenger fares per mile and highest freight rate per ton-mile), investigates accidents and alleged violations of law; no power over rates and (per Cullom) no authority to prosecute rate violations.",
         numeric_details="", citation="Ohio act of April 5, 1867, 64 O.L. 111 (Rev. Stat. sec. 245)", source_urls=RS + "; " + CUL,
         quote="A commissioner of railroads and telegraphs shall be appointed by the governor, by and with the advice and consent of the senate; and he shall hold his office for two years",
         source_type="primary+secondary", verified_primary="partial", coding_confidence="high",
         notes="Statute text read as reprinted in a 1903 compilation of the Revised Statutes (sec. 245, citing 64 v. 111); Cullom: inspection and statistics were 'practically the extent of the work'. Other sources give the act date as April 15, 1867. A 1902 act made the commissioner enforce a short anti-discrimination statute (95 v. 522), not coded separately."),
    dict(law_id="OH-1873-MAX", state="OH", year_enacted=1873, date_enacted="1873", date_effective="1873",
         date_ended="", end_how="still in the Revised Statutes in 1903 (sec. 3375); not traced after the 1906 commission act / 1910 General Code",
         law_types="max_freight_rates;long_short_haul", grain_specific="n", covers_grain="y", commission_powers="",
         provisions="Statutory maximum freight rate of 5 cents per ton-mile for property carried 30 miles or more (shorter hauls and less than a ton at 'reasonable' rates); same 5-cent cap for coal, pig iron, ore, stone and lumber over 10 miles. Cullom reports the 1873 act also forbade a greater charge for a short than a long haul in the same direction.",
         numeric_details="Max 5c per ton-mile for hauls >= 30 miles (about 15c per 100 lb for 60 miles); far above actual rates of the period.",
         citation="Ohio act of 1873 (per Cullom); carried in Rev. Stat. sec. 3375 citing act of April 6, 1876, 73 O.L. 102, sec. 13", source_urls=RS + "; " + CUL,
         quote="Such company may receive for transportation of property not exceeding five cents per ton per mile, when the same is transported a distance of thirty miles or more",
         source_type="primary+secondary", verified_primary="partial", coding_confidence="medium",
         notes="Cullom (1886): 'This statute does not appear to have been enforced, and the commissioner is not authorized to prosecute.' The cap was not binding in practice (5c/ton-mile is several times typical rates), and the Ohio Supreme Court held companies chartered under the 1848 act were exempt from later rate reductions. Treat max_rate_law_in_force for Ohio as nominal. 1873 session-law chapter not identified; long-short clause from Cullom only."),
    dict(law_id="OH-1876-FARE", state="OH", year_enacted=1876, date_enacted="1876-04-06", date_effective="1876-04-06",
         date_ended="1906-02-08", end_how="amended to 2 cents by act of Feb 8, 1906 (sec. 3374)",
         law_types="passenger_rate_cap", grain_specific="n", covers_grain="n", commission_powers="",
         provisions="Maximum passenger fare 3 cents per mile for distances over eight miles.",
         numeric_details="3c/mile (>8 miles)", citation="Ohio act of April 6, 1876, 73 O.L. 102, sec. 13 (Rev. Stat. sec. 3374)", source_urls=RS,
         quote="may demand and receive for the transportation of passengers on its road not exceeding three cents per mile, for a distance of more than eight miles",
         source_type="primary", verified_primary="y", coding_confidence="medium",
         notes="Read in 1903 statute compilation. A 3-cent limit may predate 1876 (general railroad acts); start date coded from the cited act."),
    dict(law_id="OH-1906-FARE", state="OH", year_enacted=1906, date_enacted="1906-02-08", date_effective="1906-02-08",
         date_ended="", end_how="",
         law_types="passenger_rate_cap", grain_specific="n", covers_grain="n", commission_powers="",
         provisions="Amendment of Rev. Stat. sec. 3374 reducing the maximum passenger fare from 3 to 2 cents per mile for distances over five miles.",
         numeric_details="2c/mile (>5 miles)", citation="Ohio act of Feb 8, 1906 amending Rev. Stat. sec. 3374 (98 O.L.; page not read)", source_urls=RCO,
         quote="The amendment to Section 3374, as stated, reduced the maximum legal rate of passenger fare in Ohio, from 3 to 2 cents per mile",
         source_type="secondary", verified_primary="n", coding_confidence="high",
         notes="Described in Railroad Commission of Ohio decisions (official, but not the statute text). Effective date assumed = approval date."),
    dict(law_id="OH-1906-RRCOMM", state="OH", year_enacted=1906, date_enacted="1906-04-02", date_effective="1906",
         date_ended="", end_how="act continued; the Railroad Commission became the Public Service Commission of Ohio on July 1, 1911 (same members; powers continued and broadened)",
         law_types="commission;anti_discrimination;long_short_haul;rebate_ban;tariff_publication;car_distribution;elevator_access", grain_specific="n", covers_grain="y", commission_powers="rate-setting",
         provisions="'Act to regulate railroads and other common carriers in this state' creating the Railroad Commission of Ohio (3 members): on complaint the commission determines and by order fixes just and reasonable rates and practices to be followed; prohibits undue preference and discrimination; requires railroads to furnish cars on reasonable notice and distribute them without discrimination when short, under commission rules; mileage/commutation tickets must be open to all.",
         numeric_details="", citation="Ohio act of April 2, 1906, 98 O.L. 342 (secs. 8, 10, 14, 15, 23 quoted)", source_urls=RCO,
         quote="Section 15 of the act authorizes and empowers the Commission and makes it its duty, not alone to determine and prescribe \"what will be the just and reasonable rate\" but \"what regulation or practice in respect to such transportation is just, fair, and reasonable to be thereafter followed\"",
         source_type="primary+secondary", verified_primary="partial", coding_confidence="medium",
         notes="Sections read only as quoted in the commission's own orders and the Attorney General's opinions printed in its reports. Long-short-haul and side-track (elevator_access) clauses assumed from the Hepburn-style model, not read: treat those two flags as low confidence. Effective date not read (coded mid-1906; orders under it begin by Oct 1906)."),
    dict(law_id="OH-1911-PSC", state="OH", year_enacted=1911, date_enacted="1911", date_effective="1911-07-01",
         date_ended="", end_how="renamed Public Utilities Commission of Ohio in 1913 (not separately coded)",
         law_types="commission", grain_specific="n", covers_grain="y", commission_powers="rate-setting",
         provisions="Railroad Commission converted into the Public Service Commission of Ohio with jurisdiction over rates, service and capitalization of all public-service corporations.",
         numeric_details="", citation="Ohio public service commission act of 1911 (102 O.L.; chapter/page not read)", source_urls=PSC,
         quote="the Railroad Commission of Ohio, which became, by legislative enactment, the Public Service Commission on the first day of July, 1911",
         source_type="secondary", verified_primary="n", coding_confidence="high",
         notes="Date from the commission's first report (official). 1913 rename to PUCO from general knowledge, not verified."),
]
