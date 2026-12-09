"""Combine station monthly series (1870-1920) from GHCN-Daily, GHCN-Monthly v4 TAVG/PRCP and MRCC FORTS.

Inputs (scratch, made by ghcnd_monthly.py and downloads listed in notes/gaez.md "Phase 2: weather"):
  W/ghcnd/ghcnd_monthly.csv.gz, W/ghcnd/ghcnd_stations_box.csv
  W/ghcnm/ghcnm.v4*/ghcnm.tavg.*.qcu.{dat,inv}   (TAVG, hundredths C; QC-flagged values dropped)
  W/ghcnm/prcp/*.csv                               (PRCP, tenths mm; trace -> 0; QC-flagged values dropped)
  W/forts/daily/*.data.csv, *.metadata.csv         (MRCC CDMP FORTS daily, deg F / inches)
Output: W/station_month.csv.gz with columns series, src, method, lat, lon, year, month, var, val
  var in tavg/tmax/tmin (deg C), prcp (mm). A "series" is one station x source x observing method; each gets
  its own offset later. FORTS: method "mm" (max/min thermometer: TMAX/TMIN columns) or "fh" (fixed-hour mean of
  the at-hour readings, >= 3 a day); months need >= 20 days for temperature and >= 25 reported days for precip.
Usage: nice -n 19 python3 scripts/gaez/station_prep.py W
"""
import glob, os, re, sys
import numpy as np, pandas as pd

W = sys.argv[1]
BOX = (-109.0, 32.5, -75.5, 51.5)
Y0, Y1 = 1870, 1920
rows = []

# --- GHCN-Daily monthly
st = pd.read_csv(f"{W}/ghcnd/ghcnd_stations_box.csv").set_index("sid")
g = pd.read_csv(f"{W}/ghcnd/ghcnd_monthly.csv.gz")
g = g.join(st[["lat", "lon"]], on="sid")
g["series"] = "D:" + g.sid
for v, n in [("tmax", "n_tx"), ("tmin", "n_tn")]:
    t = g[g[n] >= 20]
    rows.append(t.assign(var=v, val=t[v], src="ghcnd", method="mm")[["series", "src", "method", "lat", "lon", "year", "month", "var", "val"]])
t = g[(g.n_tx >= 20) & (g.n_tn >= 20)]
rows.append(t.assign(var="tavg", val=(t.tmax + t.tmin) / 2, src="ghcnd", method="mm")[["series", "src", "method", "lat", "lon", "year", "month", "var", "val"]])
t = g[g.prcp.notna()]
rows.append(t.assign(var="prcp", val=t.prcp, src="ghcnd", method="d")[["series", "src", "method", "lat", "lon", "year", "month", "var", "val"]])
print("ghcnd done", flush=True)

# --- GHCN-M TAVG (qcu)
inv = glob.glob(f"{W}/ghcnm/ghcnm.v4*/*.qcu.inv")[0]
iv = pd.read_fwf(inv, colspecs=[(0, 11), (12, 20), (21, 30)], names=["sid", "lat", "lon"], header=None).set_index("sid")
iv = iv[iv.lon.between(BOX[0], BOX[2]) & iv.lat.between(BOX[1], BOX[3])]
recs = []
with open(inv.replace(".inv", ".dat")) as f:
    for line in f:
        sid = line[:11]
        if sid not in iv.index:
            continue
        y = int(line[11:15])
        if y < Y0 or y > Y1:
            continue
        for m in range(12):
            s = line[19 + 8 * m: 27 + 8 * m]
            v = int(s[:5]); qc = s[6]
            if v != -9999 and qc == " ":
                recs.append((sid, y, m + 1, v / 100.0))
t = pd.DataFrame(recs, columns=["sid", "year", "month", "val"]).join(iv, on="sid")
rows.append(t.assign(series="M:" + t.sid, src="ghcnm", method="m", var="tavg")[["series", "src", "method", "lat", "lon", "year", "month", "var", "val"]])
print("ghcnm tavg", len(t), flush=True)

# --- GHCN-M PRCP
recs = []
for fn in glob.glob(f"{W}/ghcnm/prcp/*.csv"):
    d = pd.read_csv(fn, header=None, usecols=[0, 2, 3, 5, 6, 8], names=["sid", "lat", "lon", "ym", "val", "qc"],
                    dtype={"qc": str}, skipinitialspace=True)
    d = d[(d.ym // 100).between(Y0, Y1) & (d.qc.isna() | (d.qc.str.strip() == ""))]
    recs.append(d)
t = pd.concat(recs)
t["year"] = t.ym // 100; t["month"] = t.ym % 100
t["val"] = np.where(t.val < 0, 0, t.val / 10.0)
rows.append(t.assign(series="P:" + t.sid, src="ghcnm", method="m", var="prcp")[["series", "src", "method", "lat", "lon", "year", "month", "var", "val"]])
print("ghcnm prcp", len(t), flush=True)

# --- FORTS
def num(s):
    s = s.astype(str).str.strip()
    flag = s.str.extract(r"_(\w+)$")[0]
    v = pd.to_numeric(s.str.replace(r"_\w+$", "", regex=True), errors="coerce")
    v[flag.isin(["2", "3", "ER", "M"])] = np.nan
    return v, flag

for fn in sorted(glob.glob(f"{W}/forts/daily/*.data.csv")):
    name = os.path.basename(fn).replace(".data.csv", "")
    d = pd.read_csv(fn, dtype=str)
    d.columns = [re.sub(r"\.\d+$", "", c) for c in d.columns]
    d["year"] = pd.to_numeric(d.YEAR, errors="coerce"); d["month"] = pd.to_numeric(d.MO, errors="coerce")
    d = d[d.year.between(Y0, Y1)]
    if d.empty:
        continue
    lat = pd.to_numeric(d.LAT, errors="coerce"); lon = -pd.to_numeric(d.LON, errors="coerce").abs()
    lat[lat < -90] = np.nan; lon[lon < -900] = np.nan
    d["lat"] = lat; d["lon"] = lon
    def block(prefix, how):
        cols = [i for i, c in enumerate(d.columns) if c.startswith(prefix)]
        if not cols:
            return pd.Series(np.nan, index=d.index)
        vals = []
        for i in cols:
            v, flag = num(d.iloc[:, i])
            if prefix == "PRCP":
                v[flag == "T"] = 0.0
            vals.append(v)
        a = pd.concat(vals, axis=1)
        return getattr(a, how)(axis=1)
    tx = block("TMAX", "max"); tn = block("TMIN", "min")
    ah = [i for i, c in enumerate(d.columns) if c.startswith("TAHR")]
    ahv = pd.concat([num(d.iloc[:, i])[0] for i in ah], axis=1) if ah else pd.DataFrame(index=d.index)
    nah = ahv.notna().sum(axis=1) if ah else pd.Series(0, index=d.index)
    fh = ahv.mean(axis=1).where(nah >= 3) if ah else pd.Series(np.nan, index=d.index)
    pc = [i for i, c in enumerate(d.columns) if c.startswith("PRCP")]
    pv = pd.concat([num(d.iloc[:, i])[0].where(~num(d.iloc[:, i])[1].eq("T"), 0.0) for i in pc], axis=1) if pc else None
    pr = pv.sum(axis=1, min_count=1) if pc else pd.Series(np.nan, index=d.index)
    ok_mm = tx.notna() & tn.notna() & (tx >= tn) & (tx - tn < 60)
    dd = pd.DataFrame({"year": d.year, "month": d.month, "lat": d.lat, "lon": d.lon,
                       "tmax": ((tx - 32) / 1.8).where(ok_mm), "tmin": ((tn - 32) / 1.8).where(ok_mm),
                       "fh": (fh - 32) / 1.8, "prcp": pr * 25.4})
    gb = dd.groupby(["year", "month"])
    m = gb.agg(lat=("lat", "median"), lon=("lon", "median"), tmax=("tmax", "mean"), tmin=("tmin", "mean"),
               n_mm=("tmax", "count"), fh=("fh", "mean"), n_fh=("fh", "count"), prcp=("prcp", "sum"), n_p=("prcp", "count")).reset_index()
    m["lat"] = m.lat.fillna(dd.lat.median()); m["lon"] = m.lon.fillna(dd.lon.median())
    m = m[m.lon.between(BOX[0], BOX[2]) & m.lat.between(BOX[1], BOX[3])]
    if m.empty:
        continue
    nd = pd.to_datetime(dict(year=m.year, month=m.month, day=1)).dt.days_in_month
    s = "F:" + name
    out = []
    t = m[m.n_mm >= 20]
    for v in ["tmax", "tmin"]:
        out.append(t.assign(series=s + ":mm", method="mm", var=v, val=t[v]))
    out.append(t.assign(series=s + ":mm", method="mm", var="tavg", val=(t.tmax + t.tmin) / 2))
    t = m[(m.n_fh >= 20) & (m.n_mm < 20)]
    out.append(t.assign(series=s + ":fh", method="fh", var="tavg", val=t.fh))
    t = m[m.n_p >= 25]
    out.append(t.assign(series=s + ":p", method="d", var="prcp", val=t.prcp * nd / t.n_p))
    rows.append(pd.concat(out).assign(src="forts")[["series", "src", "method", "lat", "lon", "year", "month", "var", "val"]])
print("forts done", flush=True)

allr = pd.concat(rows)
allr = allr[allr.val.notna() & allr.lat.notna() & allr.lon.notna()]
# crude range checks
bad = ((allr["var"] != "prcp") & ~allr.val.between(-45, 45)) | ((allr["var"] == "prcp") & ~allr.val.between(0, 1000))
allr = allr[~bad]
allr.to_csv(f"{W}/station_month.csv.gz", index=False, float_format="%.3f")
print(allr.groupby(["src", "var"]).size())
print(allr[allr.year < 1895].groupby(["src", "var"]).series.nunique())
