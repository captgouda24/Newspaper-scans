"""GHCN-Daily TMAX/TMIN/PRCP 1870-1920 -> station-month table (stations in a ~300 km buffer around KS NE IA OH MI MO).

Source: https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_year/{yyyy}.csv.gz (NOAA, public domain) and
ghcnd-stations.txt. Each year file is downloaded to scratch, filtered and deleted. Values with a non-blank QC flag
are dropped. Per station-month: number of days and means of TMAX, TMIN (deg C), PRCP total (mm, scaled to the full
month if 1-3 days are missing), and, for months with >= 25 days having both TMAX and TMIN, the true daily
degree days (single-sine method per day, see gaez_dd.py) and the SD of daily (TMAX+TMIN)/2 around its monthly mean.
These last columns calibrate and validate the monthly degree-day approximation.
Output: OUTDIR/ghcnd_monthly.csv.gz (scratch), plus station table.
Usage: nice -n 19 python3 scripts/gaez/ghcnd_monthly.py STATIONS_TXT OUTDIR
"""
import io, os, subprocess, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from gaez_dd import dd_sine

ST, OUT = sys.argv[1], sys.argv[2]
BOX = (-109.0, 32.5, -75.5, 51.5)
st = pd.read_fwf(ST, colspecs=[(0, 11), (12, 20), (21, 30), (38, 40)], names=["sid", "lat", "lon", "st"], header=None)
st = st[st.lon.between(BOX[0], BOX[2]) & st.lat.between(BOX[1], BOX[3]) & st.sid.str[:2].isin(["US", "CA"])]
st.to_csv(f"{OUT}/ghcnd_stations_box.csv", index=False)
ids = set(st.sid)
res = []
for y in range(1870, 1921):
    gz = f"{OUT}/by_{y}.csv.gz"
    subprocess.run(["curl", "-sf", "--retry", "5", "-o", gz, f"https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_year/{y}.csv.gz"], check=True)
    p = subprocess.run(f"zcat {gz} | grep -E ',(TMAX|TMIN|PRCP),'", shell=True, capture_output=True, text=True)
    os.remove(gz)
    d = pd.read_csv(io.StringIO(p.stdout), header=None, usecols=[0, 1, 2, 3, 5], names=["sid", "date", "el", "val", "q"],
                    dtype={"date": str, "q": str})
    d = d[d.sid.isin(ids) & d.q.isna()]
    d = d.pivot_table(index=["sid", "date"], columns="el", values="val", aggfunc="first").reset_index()
    for c in ["TMAX", "TMIN", "PRCP"]:
        if c not in d:
            d[c] = np.nan
    d["year"] = d.date.str[:4].astype(int); d["month"] = d.date.str[4:6].astype(int)
    d[["TMAX", "TMIN", "PRCP"]] /= 10.0
    both = d.TMAX.notna() & d.TMIN.notna() & (d.TMAX >= d.TMIN)
    g1, e1 = dd_sine(d.TMIN.values, d.TMAX.values, 10, 29), dd_sine(d.TMIN.values, d.TMAX.values, 29, 999)
    d["gdd"] = np.where(both, g1, np.nan); d["edd"] = np.where(both, e1, np.nan)
    d["tav"] = np.where(both, (d.TMAX + d.TMIN) / 2, np.nan)
    gb = d.groupby(["sid", "year", "month"])
    m = pd.DataFrame({"n_tx": gb.TMAX.count(), "tmax": gb.TMAX.mean(), "n_tn": gb.TMIN.count(), "tmin": gb.TMIN.mean(),
                      "n_p": gb.PRCP.count(), "prcp": gb.PRCP.sum(), "n_b": gb.tav.count(), "tav_sd": gb.tav.std(),
                      "gdd": gb.gdd.mean(), "edd": gb.edd.mean()}).reset_index()
    # means over both-days only, for calibration
    bd = d[both].groupby(["sid", "year", "month"]).agg(tmax_b=("TMAX", "mean"), tmin_b=("TMIN", "mean"))
    m = m.merge(bd.reset_index(), on=["sid", "year", "month"], how="left")
    nd = pd.to_datetime(dict(year=m.year, month=m.month, day=1)).dt.days_in_month
    m["ndays"] = nd
    m.loc[m.n_p < nd - 3, "prcp"] = np.nan
    m["prcp"] = m.prcp * nd / m.n_p
    m.loc[m.n_b < 25, ["gdd", "edd", "tav_sd", "tmax_b", "tmin_b"]] = np.nan
    m["gdd"] *= nd; m["edd"] *= nd   # monthly sums from mean daily values
    res.append(m)
    print(y, len(m), flush=True)
pd.concat(res).to_csv(f"{OUT}/ghcnd_monthly.csv.gz", index=False, float_format="%.3f")
