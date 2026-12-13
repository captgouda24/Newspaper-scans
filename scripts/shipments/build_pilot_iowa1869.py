"""Pilot: hand (vision) transcription of the consolidated station table, Illinois Central RR Iowa Division,
agricultural products carried eastward, year ending April 30 1869. Census of Iowa 1869, printed p.153,
archive.org censusofiowaasre00iowa_0 leaf n150 (page printed sideways). Writes data/shipments/pilot.csv
(long format) and checks every column against the printed road totals."""
import csv, os
SRC = "censusofiowaasre00iowa_0"
URL = f"https://archive.org/details/{SRC}/page/n150"
COLS = [("horses","head"),("cattle","head"),("hogs","head"),("sheep","head"),("dressed_hogs","lb"),
        ("lard_pork","bbl"),("wool","lb"),("wheat","bu"),("corn","bu"),("other_grain","bu"),
        ("flour_other_ag_products","bbl"),("hides_animal_products_nes","lb")]
N = None  # printed as dots (no shipments)
T = {
 "Cedar Falls and Minnesota Railroad": [
  ("Charles City", N,102,94,N,174900,N,4000,174160,N,10060,6462,41400),
  ("Nashua",       N,30,228,N,182800,N,N,65950,350,16670,1820,10600),
  ("Plainfield",   N,82,186,N,7500,N,N,19000,N,6620,N,N),
  ("Waverly",      N,571,2650,75,307400,12,54000,318700,29580,86530,20160,70600),
  ("Janesville",   N,N,279,N,17600,N,N,6990,1420,2380,11800,N),
  ("TOTAL",        N,785,3437,75,690200,12,58000,584800,31350,122260,40242,122600)],
 "Dubuque and Sioux City Railroad": [
  ("Iowa Falls",   N,180,658,N,108800,19,19300,71260,6750,14360,1005,21600),
  ("Ackley",       N,675,2605,225,127500,N,12400,227790,32730,21800,2723,33200),
  ("Aplington",    N,N,7,N,25800,N,N,27970,1050,1240,N,N),
  ("Parkersburg",  18,45,100,N,25800,N,N,38330,N,1860,N,1000),
  ("New Hartford", N,104,164,N,16100,N,N,38960,4260,4340,N,N),
  ("Cedar Falls",  N,194,850,N,87800,N,6400,133550,16400,18490,33762,75400),
  ("Waterloo",     14,165,1366,N,155700,N,49300,485920,33900,19610,41202,98400),
  ("Raymond",      N,N,218,N,1500,N,N,60240,1400,330,N,N),
  ("Jesup",        N,230,677,75,49800,N,1000,132930,2820,16160,N,8900),
  ("Independence", 6,303,3263,95,268400,N,31100,350180,37390,105350,34,58700),
  ("Winthrop",     N,456,1142,208,37000,N,6200,158510,13800,67830,360,5700),
  ("Masonville",   N,N,N,N,N,N,N,18980,1050,8270,N,N),
  ("Manchester",   N,1109,4955,N,433600,N,30000,166740,39950,94020,8730,42600),
  ("Delaware",     7,403,1614,68,69000,N,N,27290,3550,21160,3056,1200),
  ("Earlville",    N,337,1226,14,61500,N,N,69930,13540,35840,69,6900),
  ("Dyersville",   7,196,2119,N,2363100,129,3300,103500,34190,90800,2834,22400),
  ("Farley",       4,60,278,N,76400,N,N,22990,12110,43200,N,3400),
  ("Epworth",      N,30,350,N,11500,N,N,660,4580,14380,N,N),
  ("Peosta",       N,51,2282,N,N,N,1800,3980,2100,4980,N,N),
  ("TOTAL",        56,4538,23874,685,3919300,148,161800,2139710,261570,584020,93775,379400)],
}
out = os.path.join(os.path.dirname(__file__), "../../data/shipments/pilot.csv")
rows, bad = [], []
for road, recs in T.items():
    tot = [r for r in recs if r[0]=="TOTAL"][0]
    body = [r for r in recs if r[0]!="TOTAL"]
    for j,(c,u) in enumerate(COLS):
        s = sum(r[j+1] or 0 for r in body); p = tot[j+1] or 0
        if s != p: bad.append((road,c,s,p))
    for r in recs:
        for j,(c,u) in enumerate(COLS):
            rows.append(dict(source="Census of Iowa 1869 (Iowa Secretary of State / State Agricultural Society)",
                archive_id=SRC, leaf=150, printed_page=153, url=URL, period_start="1868-05-01", period_end="1869-04-30",
                state="IA", railroad="Illinois Central Railroad (Iowa Division)", subdivision=road,
                station=r[0], is_total=int(r[0]=="TOTAL"), direction="eastward", commodity=c, unit=u,
                value="" if r[j+1] is None else r[j+1], printed_blank=int(r[j+1] is None),
                note=("printed total 161800 exceeds the sum of station rows (160800) by 1000; rows re-checked at full resolution" if (road.startswith("Dubuque") and c=="wool" and r[0]=="TOTAL") else "")))
with open(out,"w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
KNOWN = {("Dubuque and Sioux City Railroad","wool",160800,161800)}  # printing error in source
print(len(rows),"rows; column checks:", "all match" if set(bad)<=KNOWN else f"MISMATCH {set(bad)-KNOWN}", f"({len(bad)} known printed discrepancy)")
