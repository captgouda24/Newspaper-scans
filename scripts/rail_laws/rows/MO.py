"""Missouri. Sources: Cullom Committee report 1886 (state summary, quoting the commission chairman); Buck (1913)
for the 1875 constitution; Missouri Rate Cases, 230 U.S. 474 (1913) for 1905-1907. Missouri session laws not read;
the 1887-1889 railroad and warehouse/grain-inspection laws and the 1913 Public Service Commission are not coded."""
CUL = "https://archive.org/details/reportofsenatese00unitiala"
BUCK = "https://archive.org/details/grangermovements00buckuoft"
MRC = "https://tile.loc.gov/storage-services/service/ll/usrep/usrep230/usrep230474/usrep230474.pdf"

ROWS = [
    dict(law_id="MO-1875-CONST", state="MO", year_enacted=1875, date_enacted="1875-10-30", date_effective="1875-11-30",
         date_ended="", end_how="",
         law_types="constitution;long_short_haul;pass_ban", grain_specific="n", covers_grain="y", commission_powers="",
         provisions="Constitution of 1875, art. XII: railroads public highways and common carriers; no greater charge for a shorter than a longer distance; legislature shall establish reasonable maximum rates and pass laws against unjust discrimination and extortion; free passes to state officers prohibited.",
         numeric_details="", citation="Missouri Constitution of 1875, art. XII, secs. 12-14, 24 (per Buck)", source_urls=BUCK + "; " + CUL,
         quote="prohibit any railroad from charging more for a less than for a greater distance, and make it obligatory upon the legislature to establish reasonable maximum rates",
         source_type="secondary", verified_primary="n", coding_confidence="medium",
         notes="Adoption/effective dates from general knowledge. The constitutional long-short clause is self-executing in form; coded as law_type but enforcement doubtful (Buck: 'by no means always enforced')."),
    dict(law_id="MO-1875-ACT", state="MO", year_enacted=1875, date_enacted="1875", date_effective="1875",
         date_ended="", end_how="amended by later acts (1887 and after, not traced)",
         law_types="commission;max_freight_rates", grain_specific="y", covers_grain="y", commission_powers="rate-setting",
         provisions="Board of Railroad Commissioners (3) and statutory rates: freight in four general and seven special classes (Potter-law model); statute fixes maximum rates on the special classes incl. class D = grain, which the commissioners may not reclassify; commissioners may classify other freight and reduce rates on any class (exercised on the attorney general's advice); no power to enforce, left to aggrieved parties; railroads generally acquiesced in reductions.",
         numeric_details="Statutory maxima on 7 special classes incl. grain (values not extracted).", citation="Missouri Laws 1875, railroad commission act (chapter/page not read)", source_urls=CUL + "; " + BUCK,
         quote="It is the same as to class D, which is the grain class.",
         source_type="secondary", verified_primary="n", coding_confidence="medium",
         notes="Commission coded rate-setting because it could reduce rates and the roads complied (Cullom); its authority was legally contested. Grain caps were statutory and fixed, i.e. grain_specific."),
    dict(law_id="MO-1905-COMMOD", state="MO", year_enacted=1905, date_enacted="1905-04-15", date_effective="1905-06-16",
         date_ended="1907-06-14", end_how="enforcement enjoined from June 1905 (preliminary injunctions); repealed by the 1907 commodity act",
         law_types="max_freight_rates", grain_specific="n", covers_grain="y", commission_powers="",
         provisions="Statutory maximum intrastate rates for certain commodities in carload lots.",
         numeric_details="", citation="Missouri Laws 1905, p. 102 (act of April 15, 1905)", source_urls=MRC,
         quote="the act of April 15, 1905 (effective June 16, 1905), which prescribed maximum rates for intrastate transportation of certain commodities in carload lots",
         source_type="primary", verified_primary="partial", coding_confidence="low",
         notes="Enjoined almost immediately, so effectively never in force; the commodity list (whether grain was included) was not read: covers_grain=y is an assumption (grain was the main carload commodity in such acts)."),
    dict(law_id="MO-1907-FARE", state="MO", year_enacted=1907, date_enacted="1907-02-27", date_effective="1907-06-14",
         date_ended="", end_how="decrees of 1909 holding it confiscatory reversed for most roads in 230 U.S. 474 (June 16, 1913)",
         law_types="passenger_rate_cap", grain_specific="n", covers_grain="n", commission_powers="",
         provisions="Maximum intrastate passenger fare 2 cents a mile for railroads over 45 miles long; allowed to go into effect pending suit.",
         numeric_details="2c/mile", citation="Missouri Laws 1907, p. 170 (act of Feb 27, 1907)", source_urls=MRC,
         quote="That of February 27, 1907, fixing a maximum passenger fare within the State of two cents a mile, for railroads over forty-five miles in length.",
         source_type="primary", verified_primary="y", coding_confidence="high", notes=""),
    dict(law_id="MO-1907-COMMOD", state="MO", year_enacted=1907, date_enacted="1907-03-19", date_effective="1913-06-16",
         date_ended="", end_how="",
         law_types="max_freight_rates", grain_specific="n", covers_grain="y", commission_powers="",
         provisions="New maximum intrastate rates for specified commodities in carload lots (repealing the 1905 act); took effect June 14, 1907 but enforcement was immediately restrained by federal injunction; upheld for most roads (confiscatory as to three of nine plaintiffs) by the U.S. Supreme Court on June 16, 1913.",
         numeric_details="", citation="Missouri Laws 1907, p. 171 (act of March 19, 1907)", source_urls=MRC,
         quote="a temporary injunction was allowed as to the freight rate laws of 1907, but not as to the passenger fare law",
         source_type="primary", verified_primary="y", coding_confidence="low",
         notes="date_effective = Supreme Court decision; actual adoption by roads after 1913 not checked. Commodity list not read (covers_grain assumed)."),
]
