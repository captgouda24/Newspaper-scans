"""GHCN-Daily by_year 1830-1922 -> US stations, PRCP/TMAX/TMIN, quality-flagged values dropped.

Source: https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_year/{YYYY}.csv.gz (NOAA NCEI, public domain; cite
Menne et al. 2012, doi:10.7289/V5D21VHZ) and ghcnd-stations.txt / ghcnd-inventory.txt.
Each year file is streamed to <stage>, filtered, written as <stage>/us/{YYYY}.parquet, and deleted.
Columns: sid, date (int YYYYMMDD), element, value (tenths mm / tenths C), mflag, sflag, obstime.
Usage: python3 scripts/weather/03_ghcnd_fetch.py <stage>
"""
import sys, os, time, urllib.request
import pandas as pd

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
B = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/"
st = sys.argv[1]; os.makedirs(f"{st}/us", exist_ok=True)

def get(url, p):
    for k in range(5):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300)
            with open(p + ".part", "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b: break
                    f.write(b)
            os.replace(p + ".part", p); return
        except Exception as e:
            print("retry", url, e, flush=True); time.sleep(30 * (k + 1))
    raise RuntimeError(url)

for f in ["ghcnd-stations.txt", "ghcnd-inventory.txt", "readme.txt"]:
    if not os.path.exists(f"{st}/{f}"): get(B + f, f"{st}/{f}")
for y in range(1830, 1923):
    out = f"{st}/us/{y}.parquet"
    if os.path.exists(out): continue
    p = f"{st}/{y}.csv.gz"
    get(f"{B}by_year/{y}.csv.gz", p)
    parts = []
    for c in pd.read_csv(p, header=None, names=["sid", "date", "element", "value", "mflag", "qflag", "sflag", "obstime"],
                         dtype={"sid": str, "date": "int32", "element": str, "value": "int32", "mflag": str,
                                "qflag": str, "sflag": str, "obstime": str}, chunksize=2_000_000):
        c = c[c.sid.str.startswith("US") & c.element.isin(["PRCP", "TMAX", "TMIN"]) & c.qflag.isna()]
        parts.append(c.drop(columns="qflag"))
    d = pd.concat(parts)
    d.to_parquet(out, index=False)
    os.remove(p)
    print(y, len(d), d.sid.nunique(), time.strftime("%H:%M:%S"), flush=True)
    time.sleep(1)
print("DONE")
