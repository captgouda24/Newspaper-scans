"""GHCN-Daily US extract (03_ghcnd_fetch.py) -> station-month, station-year growing-season measures.

Daily degree days use a single-sine daily cycle between TMIN and TMAX (Baskerville-Emin), in deg C:
gdd10_29 = DD(10) - DD(29), edd29 = DD(29). Month validity: PRCP needs >= (days-3) reported days; temperature needs
>= 20 days with both TMAX and TMIN (means and DD sums are scaled to the full month).
Station-year: gs = Apr-Sep (all six months valid), jja = Jun-Aug, win = Oct (y-1) .. Mar (y) (all six valid).
Outputs: data/weather/ghcnd/stations_pre1923.csv (sid, lat, lon, elev, state, name, first/last year used)
         data/weather/ghcnd/station_month.parquet (sid, year, month, ppt mm, n_p, tmax, tmin C, n_t, gdd10_29, edd29)
         data/weather/ghcnd/station_year.parquet  (sid, year, gs_ppt, jja_ppt, win_ppt, gs_tmax, gs_tmin, gs_tmean,
                                                   gdd10_29, edd29, win_tmean)
Usage: python3 scripts/weather/07_ghcnd_station.py <stage dir of 03_ghcnd_fetch.py>
"""
import sys, os, glob, calendar
import numpy as np, pandas as pd

S = sys.argv[1]; OUT = "data/weather/ghcnd"; os.makedirs(OUT, exist_ok=True)

def sine_dd(tmin, tmax, b):
    m = (tmax + tmin) / 2; amp = (tmax - tmin) / 2
    with np.errstate(invalid="ignore", divide="ignore"):
        th = np.arcsin(np.clip((b - m) / np.where(amp > 0, amp, np.nan), -1, 1))
        dd = ((m - b) * (np.pi / 2 - th) + amp * np.cos(th)) / np.pi
    return np.where(tmin >= b, m - b, np.where(tmax <= b, 0.0, dd))

SM = []
for f in sorted(glob.glob(f"{S}/us/*.parquet")):
    d = pd.read_parquet(f, columns=["sid", "date", "element", "value"])
    if d.empty: continue
    d["year"] = d.date // 10000; d["month"] = d.date // 100 % 100
    p = d[d.element == "PRCP"].groupby(["sid", "year", "month"]).agg(ppt=("value", "sum"), n_p=("value", "size"))
    p["ppt"] /= 10.0
    t = d[d.element.isin(["TMAX", "TMIN"])].pivot_table(index=["sid", "date", "year", "month"], columns="element", values="value", aggfunc="first").reset_index()
    if "TMAX" in t and "TMIN" in t:
        t = t.dropna(subset=["TMAX", "TMIN"])
        tx, tn = t.TMAX.values / 10.0, t.TMIN.values / 10.0
        bad = (tx < tn) | (tx > 55) | (tn < -60)
        t = t[~bad]; tx, tn = tx[~bad], tn[~bad]
        d10, d29 = sine_dd(tn, tx, 10.0), sine_dd(tn, tx, 29.0)
        t = t.assign(tmax=tx, tmin=tn, gdd10_29=d10 - d29, edd29=d29)
        tt = t.groupby(["sid", "year", "month"]).agg(tmax=("tmax", "mean"), tmin=("tmin", "mean"), n_t=("tmax", "size"),
                                                      gdd10_29=("gdd10_29", "mean"), edd29=("edd29", "mean"))
        m = p.join(tt, how="outer")
    else:
        m = p
    SM.append(m.reset_index())
    print(os.path.basename(f), len(m), flush=True)
SM = pd.concat(SM, ignore_index=True)
nd = np.array([calendar.monthrange(y, mo)[1] for y, mo in zip(SM.year, SM.month)])
okp = SM.n_p >= nd - 3
SM.loc[~okp, "ppt"] = np.nan
SM.loc[okp, "ppt"] = SM.ppt[okp] * nd[okp] / SM.n_p[okp]
okt = SM.n_t >= 20
for c in ["tmax", "tmin", "gdd10_29", "edd29"]:
    SM.loc[~okt, c] = np.nan
SM["gdd10_29"] *= nd; SM["edd29"] *= nd
for c in ["ppt", "tmax", "tmin", "gdd10_29", "edd29"]:
    SM[c] = SM[c].astype("float32")
SM[["n_p", "n_t"]] = SM[["n_p", "n_t"]].fillna(0).astype("int16")
SM["year"] = SM.year.astype("int16"); SM["month"] = SM.month.astype("int8")
SM.to_parquet(f"{OUT}/station_month.parquet", index=False, compression="zstd")

def seas(months, cols, how, shift=False):
    x = SM[SM.month.isin(months)].copy()
    if shift: x["year"] = np.where(x.month >= 10, x.year + 1, x.year)
    g = x.groupby(["sid", "year"])
    r = g[cols].agg(how)
    cnt = g[cols].count()
    return r.where(cnt == len(months))
gs = seas(range(4, 10), ["ppt"], "sum").rename(columns={"ppt": "gs_ppt"})
gs = gs.join(seas(range(4, 10), ["tmax", "tmin"], "mean").rename(columns={"tmax": "gs_tmax", "tmin": "gs_tmin"}), how="outer")
gs = gs.join(seas(range(4, 10), ["gdd10_29", "edd29"], "sum"), how="outer")
gs = gs.join(seas([6, 7, 8], ["ppt"], "sum").rename(columns={"ppt": "jja_ppt"}), how="outer")
gs = gs.join(seas([10, 11, 12, 1, 2, 3], ["ppt"], "sum", True).rename(columns={"ppt": "win_ppt"}), how="outer")
w = seas([10, 11, 12, 1, 2, 3], ["tmax", "tmin"], "mean", True)
gs = gs.join(((w.tmax + w.tmin) / 2).rename("win_tmean"), how="outer")
gs["gs_tmean"] = (gs.gs_tmax + gs.gs_tmin) / 2
gs = gs.dropna(how="all").reset_index()
gs = gs[gs.year <= 1922]
gs.to_parquet(f"{OUT}/station_year.parquet", index=False, compression="zstd")
st = pd.read_fwf(f"{S}/ghcnd-stations.txt", colspecs=[(0, 11), (12, 20), (21, 30), (31, 37), (38, 40), (41, 71)],
                 names=["sid", "lat", "lon", "elev", "state", "name"], header=None)
yr = SM.groupby("sid").year.agg(first_year="min", last_year="max")
st = st.set_index("sid").join(yr, how="inner").reset_index()
st.to_csv(f"{OUT}/stations_pre1923.csv", index=False)
print("station-months", len(SM), "station-years", len(gs), "stations", len(st))
print(gs.groupby(gs.year // 10 * 10)[["gs_ppt", "gs_tmean", "edd29"]].count().to_string())
