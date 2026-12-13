"""Modern-county (SSURGO survey area) NCCPI 3.0 means from NRCS Soil Data Access (no login).

Writes data/gaez/soils/county_nccpi_sda_modern.csv: areasymbol, areaname, rulename, wmean, acres_rated.
wmean = map-unit-acres x component-percent weighted mean of cointerp.interphr (0-1) over rated components.
Usage: python3 scripts/gaez/sda_county_nccpi.py [out.csv]
"""
import csv, json, sys, urllib.request

URL = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
STATES = ("KS", "NE", "IA", "OH", "MI", "MO")
Q = f"""
SELECT l.areasymbol, l.areaname, ci.rulename,
       SUM(m.muacres*c.comppct_r/100.0*ci.interphr)/NULLIF(SUM(m.muacres*c.comppct_r/100.0),0) AS wmean,
       SUM(m.muacres*c.comppct_r/100.0) AS acres_rated
FROM legend l JOIN mapunit m ON m.lkey=l.lkey JOIN component c ON c.mukey=m.mukey
     JOIN cointerp ci ON ci.cokey=c.cokey
WHERE LEFT(l.areasymbol,2) IN ({",".join("'%s'" % s for s in STATES)})
  AND ci.mrulename='NCCPI - National Commodity Crop Productivity Index (Ver 3.0)'
  AND (ci.ruledepth=0 OR ci.rulename LIKE '%Submodel%') AND ci.interphr IS NOT NULL
GROUP BY l.areasymbol, l.areaname, ci.rulename
ORDER BY l.areasymbol, ci.rulename
"""

def sda(query):
    req = urllib.request.Request(URL, data=json.dumps({"query": query, "format": "JSON+COLUMNNAME"}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["Table"]

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "data/gaez/soils/county_nccpi_sda_modern.csv"
    rows = sda(Q)
    with open(out, "w", newline="") as f:
        csv.writer(f).writerows(rows)
    print(out, len(rows) - 1, "rows")
