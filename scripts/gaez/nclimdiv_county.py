"""NOAA nClimDiv county monthly series (modern counties), 1895-1920, for KS NE IA OH MI MO.

Source: https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/ (public domain).
Writes data/gaez/weather/nclimdiv_county_1895_1920.csv.gz: fips, state, year, month, pcpn (in), tmax, tmin, tmpc (F),
pdsi, phdi, pmdi, zndx. Usage: python3 scripts/gaez/nclimdiv_county.py <download dir>
"""
import sys, os, re, gzip, urllib.request
import pandas as pd

BASE = "https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/"
VARS = ["pcpn", "tmax", "tmin", "tmpc", "pdsi", "phdi", "pmdi", "zndx"]
NCDC = {"14": "KS", "25": "NE", "13": "IA", "33": "OH", "20": "MI", "23": "MO"}
FIPS = {"KS": "20", "NE": "31", "IA": "19", "OH": "39", "MI": "26", "MO": "29"}
dl = sys.argv[1]; os.makedirs(dl, exist_ok=True)
idx = urllib.request.urlopen(BASE).read().decode()
frames = []
for v in VARS:
    name = sorted(set(re.findall(rf"climdiv-{v}cy-v[0-9.]+-[0-9]+", idx)))[-1]
    p = os.path.join(dl, name)
    if not os.path.exists(p):
        urllib.request.urlretrieve(BASE + name, p)
    recs = []
    with open(p) as f:
        for line in f:
            st, cty, yr = line[0:2], line[2:5], int(line[7:11])
            if st in NCDC and 1895 <= yr <= 1920:
                vals = [float(x) for x in line[11:].split()]
                for m, x in enumerate(vals[:12], 1):
                    recs.append((FIPS[NCDC[st]] + cty, NCDC[st], yr, m, x))
    d = pd.DataFrame(recs, columns=["fips", "state", "year", "month", v]).set_index(["fips", "state", "year", "month"])
    frames.append(d)
    print(v, name, len(d))
out = pd.concat(frames, axis=1).reset_index()
os.makedirs("data/gaez/weather", exist_ok=True)
out.to_csv("data/gaez/weather/nclimdiv_county_1895_1920.csv.gz", index=False)
print(out.shape, out.groupby("state").fips.nunique().to_dict())
