"""GHCN-Monthly v4 (PRCP and unadjusted TAVG) for US stations, 1830-1922 -> station-year seasonal measures.
Used to fill station-years that GHCN-Daily lacks (mainly before 1892); no degree days (monthly only).

Sources (NOAA NCEI, public domain):
  https://www.ncei.noaa.gov/data/ghcnm/v4/precipitation/archive/ghcn-m_v4.00.00_prcp_s16970101_e20261130_c20261204.tar.gz
  https://www.ncei.noaa.gov/data/ghcnm/v4/precipitation/doc/ghcn-m_v4_prcp_inventory.txt  (Menne et al. 2018)
  https://www.ncei.noaa.gov/pub/data/ghcn/v4/ghcnm.tavg.latest.qcu.tar.gz  (v4.0.1.20261212, unadjusted)
QC-flagged values dropped; PRCP trace (-1) -> 0; tenths mm -> mm; TAVG hundredths C -> C.
Outputs: data/weather/ghcnm/station_month_ghcnm.parquet (sid, year, month, ppt, tavg)
         data/weather/ghcnm/station_year_ghcnm.parquet (sid, year, gs_ppt, jja_ppt, win_ppt, gs_tmean, win_tmean)
         data/weather/ghcnm/stations_ghcnm.csv (sid, lat, lon, elev, state, name)
Usage: python3 scripts/weather/07b_ghcnm.py <dir with the downloads>
"""
import sys, os, glob, tarfile, io
import numpy as np, pandas as pd

D = sys.argv[1]; OUT = "data/weather/ghcnm"; os.makedirs(OUT, exist_ok=True)
inv = pd.read_fwf(f"{D}/ghcn-m_v4_prcp_inventory.txt", colspecs=[(0, 11), (12, 20), (21, 30), (31, 37), (38, 40), (41, 79), (86, 90), (91, 95)],
                  names=["sid", "lat", "lon", "elev", "state", "name", "fy", "ly"], header=None)
inv = inv[inv.sid.str.startswith("US") & (inv.fy <= 1922)]
want = set(inv.sid)
recs = []
with tarfile.open(glob.glob(f"{D}/ghcn-m_v4.00.00_prcp_*.tar.gz")[0], "r|gz") as t:
    for m in t:
        sid = os.path.basename(m.name)[:-4]
        if sid not in want: continue
        for line in t.extractfile(m).read().decode("latin-1").splitlines():
            f = line.split(",")
            ym = int(f[-6]); y = ym // 100
            if y < 1830 or y > 1922: continue
            v = int(f[-5]); qc = f[-3].strip()
            if qc: continue
            recs.append((sid, y, ym % 100, 0.0 if v == -1 else v / 10.0))
P = pd.DataFrame(recs, columns=["sid", "year", "month", "ppt"])
print("prcp station-months", len(P), P.sid.nunique(), flush=True)
tf = tarfile.open(glob.glob(f"{D}/ghcnm.tavg.latest.qcu.tar.gz")[0])
dat = [n for n in tf.getnames() if n.endswith(".qcu.dat")][0]
ivn = [n for n in tf.getnames() if n.endswith(".qcu.inv")][0]
recs = []
for line in tf.extractfile(dat).read().decode("latin-1").splitlines():
    sid = line[:11]
    if not sid.startswith("US"): continue
    y = int(line[11:15])
    if y < 1830 or y > 1922: continue
    for mo in range(12):
        s = line[19 + 8 * mo: 27 + 8 * mo]
        v = int(s[:5]); qc = s[6]
        if v != -9999 and qc == " ":
            recs.append((sid, y, mo + 1, v / 100.0))
T = pd.DataFrame(recs, columns=["sid", "year", "month", "tavg"])
print("tavg station-months", len(T), T.sid.nunique(), flush=True)
ti = pd.read_fwf(io.BytesIO(tf.extractfile(ivn).read()), colspecs=[(0, 11), (12, 20), (21, 30), (31, 37), (38, 68)], names=["sid", "lat", "lon", "elev", "name"], header=None)
ti = ti[ti.sid.isin(T.sid)]
SM = P.merge(T, on=["sid", "year", "month"], how="outer")
SM.to_parquet(f"{OUT}/station_month_ghcnm.parquet", index=False, compression="zstd")
def seas(months, col, how, shift=False):
    x = SM[SM.month.isin(months) & SM[col].notna()].copy()
    if shift: x["year"] = np.where(x.month >= 10, x.year + 1, x.year)
    g = x.groupby(["sid", "year"])[col]
    r = g.agg(how); return r[g.count() == len(months)]
Y = pd.concat({"gs_ppt": seas(range(4, 10), "ppt", "sum"), "jja_ppt": seas([6, 7, 8], "ppt", "sum"),
               "win_ppt": seas([10, 11, 12, 1, 2, 3], "ppt", "sum", True), "gs_tmean": seas(range(4, 10), "tavg", "mean"),
               "win_tmean": seas([10, 11, 12, 1, 2, 3], "tavg", "mean", True)}, axis=1).reset_index()
Y = Y[Y.year <= 1922]
Y.to_parquet(f"{OUT}/station_year_ghcnm.parquet", index=False, compression="zstd")
st = pd.concat([inv[["sid", "lat", "lon", "elev", "state", "name"]], ti[~ti.sid.isin(inv.sid)]]).drop_duplicates("sid")
st = st[st.sid.isin(SM.sid)]
st.to_csv(f"{OUT}/stations_ghcnm.csv", index=False)
print("station-years", len(Y)); print(Y.groupby(Y.year // 10 * 10)[["gs_ppt", "gs_tmean"]].count().to_string())
