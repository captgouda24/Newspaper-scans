"""Wisconsin. Main source: S. J. Buck, The Granger Movement (1913), ch. V (secondary). Wisconsin session laws were
not read (docs.legis.wisconsin.gov blocked). Post-1876 Wisconsin laws (incl. the 1905 Railroad Commission) are
coded from general knowledge with low confidence or not at all."""
BUCK = "https://archive.org/details/grangermovements00buckuoft"
PEIK = "https://tile.loc.gov/storage-services/service/ll/usrep/usrep094/usrep094164/usrep094164.pdf"

ROWS = [
    dict(law_id="WI-1874-273", state="WI", year_enacted=1874, date_enacted="1874-03", date_effective="1874-04",
         date_ended="1876-03-01", end_how="repealed by the Vance law (Laws 1876, ch. 57), in force on publication March 1, 1876",
         law_types="max_freight_rates;passenger_rate_cap;commission", grain_specific="y", covers_grain="y", commission_powers="rate-setting",
         provisions="Potter law: roads in classes A, B, C; passenger maxima 3/3.5/4c per mile; freight in four general and seven special classes incl. D = grain in carloads, with statutory graduated maxima for the special classes on class A and B roads; other freight capped at June 1, 1873 rates; three railroad commissioners could reclassify (except grain, flour/lime, lumber, livestock) and reduce rates.",
         numeric_details="Passenger 3/3.5/4c by road class; grain carload maxima graduated by distance (not extracted).",
         citation="Wisconsin Laws 1874, ch. 273 (Potter law)", source_urls=BUCK + "; " + PEIK,
         quote="the maximum rates on grain, lumber, and live-stock, in carloads, and on flour and lime, were fixed by the act for the more important roads and could not be raised though they might be lowered by the commission",
         source_type="secondary", verified_primary="n", coding_confidence="high",
         notes="Upheld by the Wisconsin Supreme Court (1874) and in Peik v. Chicago & N.W. Ry., 94 U.S. 164 (1877), after repeal. Chapter number 273 from general knowledge; effective date approximate (commission organized early May 1874). Commission coded rate-setting because it could lower statutory maxima."),
    dict(law_id="WI-1876-57", state="WI", year_enacted=1876, date_enacted="1876-02", date_effective="1876-03-01",
         date_ended="1905", end_how="commissioner superseded by the Railroad Commission of Wisconsin (1905); the three-road cap's later history not traced (coded as ending with it)",
         law_types="commission;max_freight_rates;anti_discrimination;repeal", grain_specific="n", covers_grain="y", commission_powers="advisory",
         provisions="Vance law: single railroad commissioner with supervisory powers only; prohibits unreasonable charges and discrimination for like services from the same place; the three principal roads limited to the St. Paul road's tariff of June 15, 1872; repeals the Potter rate sections and other restrictive 1874-75 legislation incl. the anti-pass law.",
         numeric_details="Cap = St. Paul tariff of June 15, 1872, for the three principal roads (non-binding: 'a maximum which the roads had no desire to exceed').",
         citation="Wisconsin Laws 1876, ch. 57 (Buck's footnote OCR reads 'ch. xxxvii')", source_urls=BUCK,
         quote="The new law provided for a single commission with merely supervisory powers in the place of the board established by the Potter law",
         source_type="secondary", verified_primary="n", coding_confidence="medium",
         notes="Chapter number uncertain (57 from general knowledge vs Buck's OCR). The commission's end date (1905) is not verified; panel treats the advisory commissioner as in force until the 1905 row."),
    dict(law_id="WI-1905-362", state="WI", year_enacted=1905, date_enacted="1905", date_effective="1905",
         date_ended="", end_how="",
         law_types="commission", grain_specific="n", covers_grain="y", commission_powers="rate-setting",
         provisions="Railroad Commission of Wisconsin (3 appointed members) with power to fix reasonable rates on complaint or own motion (La Follette reform); extended to public utilities 1907.",
         numeric_details="", citation="Wisconsin Laws 1905, ch. 362 (unverified)", source_urls="",
         quote="",
         source_type="secondary", verified_primary="n", coding_confidence="low",
         notes="From general knowledge only; not checked against any source in this session. Included so the panel does not show the 1876 advisory regime persisting; verify before use."),
]
