"""County-year growing-season weather 1870-1920 on historical (AHCB) county boundaries.

Steps (method and validation written up in notes/gaez.md, "Phase 2: weather"):
 1. PRISM AN 4 km monthly tmax/tmin/ppt 1895-1920 (clipped stacks from prism_fetch.py) -> area-weighted means for
    every AHCB county version (cell x polygon intersection areas), monthly; degree days per cell.
 2. Degree days from monthly tmin/tmax: single-sine daily cycle plus N(0, sd_m^2) day-to-day shifts of the whole
    cycle (gaez_dd.dd_month); sd_m fitted by calendar month on GHCN-Daily station-months 1895-1920 in the 6 states,
    separately for GDD 10-29C and EDD >29C.
 3. Station method (all years 1870-1920): station-month anomalies against PRISM 1895-1920 climatology at the station
    cell plus a per-series offset (temperature, additive) or factor (precipitation, multiplicative) from the series'
    overlap with PRISM 1895-1920 (>= 5 years for that calendar month); series without overlap are anchored to
    neighbouring anchored series in the years they share (median of x - clim - interpolated anomaly). Anomalies are
    averaged per site (0.02 deg) and interpolated to county-version centroids by inverse distance squared
    (<= 12 nearest sites within 300 km for temperature, 150 km for precipitation), then added to (multiplied with)
    the PRISM 1895-1920 county climatology. tmax/tmin = clim + tavg anomaly +/- half the interpolated DTR anomaly
    (from max/min stations; 0 when none within 300 km).
 4. LBDA v3 JJA PMDI (0.5 deg) area-weighted to counties.
 5. Panel and validation tables.

Inputs: W = scratch weather dir (prism_clip/, station_month.csv.gz, ghcnd/ghcnd_monthly.csv.gz,
        paleo/LBDA-v3.nc); repo data/gaez/counties/*, data/gaez/panel/county_year_weather.csv.gz (nClimDiv).
Outputs: data/gaez/weather/prism_county_month_1895_1920.csv.gz, station_county_month_1870_1920.csv.gz,
         station_series.csv, dd_calibration.csv, validation_*.csv; data/gaez/panel/county_year_weather_1870_1920.csv.gz
Usage: nice -n 19 python3 scripts/gaez/weather_panel.py W
"""
import json, os, sys
import numpy as np, pandas as pd, geopandas as gpd, shapely
from scipy import sparse
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(__file__))
from gaez_dd import dd_month, dd_sine

W = sys.argv[1]
OUTW, OUTP = "data/gaez/weather", "data/gaez/panel"
os.makedirs(OUTW, exist_ok=True)
YP = list(range(1895, 1921))
GS = [4, 5, 6, 7, 8, 9]
NDAYS = {m: d for m, d in zip(range(1, 13), [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])}
RT, RP, KMAX = 300.0, 150.0, 12
log = open(f"{OUTW}/weather_panel_log.txt", "w")
def say(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); log.write(s + "\n"); log.flush()

# ---------------------------------------------------------------- counties
cv = gpd.read_file("data/gaez/counties/ahcb_versions.gpkg")
cv["key"] = cv.id + "|" + cv.version.astype(str)
cent = cv.geometry.representative_point()   # inside the polygon, EPSG:5070
cv_ll = cv.to_crs(4269)
cxy = gpd.GeoSeries(cent, crs=cv.crs).to_crs(4269)
cv["clon"], cv["clat"] = cxy.x.values, cxy.y.values
cy = pd.read_csv("data/gaez/counties/county_year.csv")
cy = cy[cy.year.between(1870, 1920)][["year", "id", "version", "state"]]

def poly_weights(geoms, left, top, dx, dy, nx, ny):
    r, c, v = [], [], []
    for i, g in enumerate(geoms):
        minx, miny, maxx, maxy = g.bounds
        c0, c1 = max(int(np.floor((minx - left) / dx)), 0), min(int(np.ceil((maxx - left) / dx)), nx)
        r0, r1 = max(int(np.floor((top - maxy) / dy)), 0), min(int(np.ceil((top - miny) / dy)), ny)
        cc, rr = np.meshgrid(np.arange(c0, c1), np.arange(r0, r1))
        cc, rr = cc.ravel(), rr.ravel()
        boxes = shapely.box(left + cc * dx, top - (rr + 1) * dy, left + (cc + 1) * dx, top - rr * dy)
        a = shapely.area(shapely.intersection(boxes, g)) * np.cos(np.radians(top - (rr + 0.5) * dy))
        k = a > 0
        r += [i] * int(k.sum()); c += list(rr[k] * nx + cc[k]); v += list(a[k])
    return sparse.csr_matrix((v, (r, c)), shape=(len(geoms), nx * ny))

def wmean(Wm, X, valid):
    """Wm (n x cells) weights, X (cells x T); cells with valid==False get no weight."""
    Wv = Wm.multiply(valid[None, :].astype(float)).tocsr()
    s = np.asarray(Wv.sum(axis=1)).ravel()
    return (Wv @ X) / s[:, None], s / np.asarray(Wm.sum(axis=1)).ravel()

# ---------------------------------------------------------------- PRISM
g = json.load(open(f"{W}/prism_clip/grid.json"))
ny, nx = g["shape"]; dx, dy, left, top = g["a"], -g["e"], g["c"], g["f"]
P = {}
for v in ["tmax", "tmin", "ppt"]:
    P[v] = np.concatenate([np.load(f"{W}/prism_clip/{v}_{y}.npy").reshape(12, -1) for y in YP]).T  # cells x 312
valid = np.isfinite(P["tmax"]).all(1) & np.isfinite(P["tmin"]).all(1) & np.isfinite(P["ppt"]).all(1)
say("PRISM cells", nx * ny, "valid", valid.sum())
tidx = pd.DataFrame([(y, m) for y in YP for m in range(1, 13)], columns=["year", "month"])
Wc = poly_weights(cv_ll.geometry.values, left, top, dx, dy, nx, ny)
Pc = {}
for v in P:
    Pc[v], cover = wmean(Wc, np.nan_to_num(P[v]), valid)
say("county cover (share of polygon on valid PRISM cells) min", cover.min().round(3))

# ---------------------------------------------------------------- degree-day calibration (GHCN-D daily)
gd = pd.read_csv(f"{W}/ghcnd/ghcnd_monthly.csv.gz")
stb = pd.read_csv(f"{W}/ghcnd/ghcnd_stations_box.csv").set_index("sid")
gd = gd.join(stb[["lat", "lon"]], on="sid")
cal = gd[gd.year.between(1895, 1920) & gd.month.isin(GS) & gd.gdd.notna() & gd.lon.between(-104.1, -80.5) & gd.lat.between(36, 48.3)].copy()
sig_grid = np.arange(0, 7.01, 0.1)
SIG, calrows = {}, []
for m in GS:
    c = cal[cal.month == m]
    out = {}
    for nm, lo, hi in [("gdd", 10, 29), ("edd", 29, 999)]:
        sse = [np.mean((dd_month(c.tmin_b, c.tmax_b, s, NDAYS[m], lo, hi) - c[nm]) ** 2) for s in sig_grid]
        s = sig_grid[int(np.argmin(sse))]
        e0 = dd_month(c.tmin_b, c.tmax_b, 0.0, NDAYS[m], lo, hi); e1 = dd_month(c.tmin_b, c.tmax_b, s, NDAYS[m], lo, hi)
        out[nm] = s
        calrows.append(dict(month=m, measure=nm, n=len(c), sd_fit=s, sd_daily_tavg_median=c.tav_sd.median(),
                            mean_true=c[nm].mean(), bias_sd0=(e0 - c[nm]).mean(), r2_sd0=1 - np.mean((e0 - c[nm]) ** 2) / c[nm].var(),
                            bias_fit=(e1 - c[nm]).mean(), r2_fit=1 - np.mean((e1 - c[nm]) ** 2) / c[nm].var()))
    SIG[m] = out
calt = pd.DataFrame(calrows)
# season-level check (station-years with all 6 months)
cs = cal.copy()
for nm, lo, hi in [("gdd", 10, 29), ("edd", 29, 999)]:
    cs[nm + "_hat"] = [dd_month(a, b, SIG[m][nm], NDAYS[m], lo, hi) for a, b, m in zip(cs.tmin_b, cs.tmax_b, cs.month)]
ss = cs.groupby(["sid", "year"]).filter(lambda d: len(d) == 6).groupby(["sid", "year"])[["gdd", "gdd_hat", "edd", "edd_hat"]].sum()
for nm in ["gdd", "edd"]:
    calt = pd.concat([calt, pd.DataFrame([dict(month=0, measure=nm, n=len(ss), mean_true=ss[nm].mean(), bias_fit=(ss[nm + "_hat"] - ss[nm]).mean(),
                                               r2_fit=1 - ((ss[nm + "_hat"] - ss[nm]) ** 2).mean() / ss[nm].var(),
                                               corr_fit=np.corrcoef(ss[nm], ss[nm + "_hat"])[0, 1])])])
calt.to_csv(f"{OUTW}/dd_calibration.csv", index=False, float_format="%.4f")
say("DD calibration (month 0 = Apr-Sep station-years)\n" + calt.round(3).to_string())

# PRISM degree days per cell, then county means
gsi = np.where(tidx.month.isin(GS))[0]
DDc = {}
for nm, lo, hi in [("gdd", 10, 29), ("edd", 29, 999)]:
    X = np.zeros((nx * ny, len(gsi)), dtype="float32")
    for j, t in enumerate(gsi):
        m = tidx.month[t]
        X[valid, j] = dd_month(P["tmin"][valid, t], P["tmax"][valid, t], SIG[m][nm], NDAYS[m], lo, hi)
    DDc[nm], _ = wmean(Wc, X, valid)
say("PRISM cell degree days done")

# ---------------------------------------------------------------- PRISM county-month file
recs = []
alive = cy[cy.year >= 1895].assign(key=lambda d: d.id + "|" + d.version.astype(str))
kix = pd.Series(np.arange(len(cv)), index=cv.key)
for y in YP:
    ks = alive[alive.year == y].key.values
    ii = kix[ks].values
    for m in range(1, 13):
        t = (y - 1895) * 12 + m - 1
        recs.append(pd.DataFrame({"key": ks, "year": y, "month": m, "tmax": Pc["tmax"][ii, t], "tmin": Pc["tmin"][ii, t], "ppt": Pc["ppt"][ii, t]}))
pm = pd.concat(recs)
pm[["id", "version"]] = pm.key.str.split("|", expand=True)
pm[["id", "version", "year", "month", "tmax", "tmin", "ppt"]].to_csv(f"{OUTW}/prism_county_month_1895_1920.csv.gz", index=False, float_format="%.3f")

def season(tmax, tmin, ppt_mm, months, gdd=None, edd=None):
    """arrays (n x len(months)) in C / mm -> dict of growing-season variables in nClimDiv units."""
    gi = [i for i, m in enumerate(months) if m in GS]
    tx, tn = tmax[:, gi] * 1.8 + 32, tmin[:, gi] * 1.8 + 32
    tm = (tx + tn) / 2
    days = np.array([NDAYS[months[i]] for i in gi])
    out = dict(gs_pcpn=ppt_mm[:, gi].sum(1) / 25.4, gs_tmax=tx.mean(1), gs_tmin=tn.mean(1), gs_tmpc=tm.mean(1),
               gdd_approx=(days * np.maximum(0, tm - 50)).sum(1), ann_pcpn=ppt_mm.sum(1) / 25.4,
               jja_pcpn=ppt_mm[:, [i for i, m in enumerate(months) if m in (6, 7, 8)]].sum(1) / 25.4)
    if gdd is None:
        gdd = np.stack([dd_month(tmin[:, i], tmax[:, i], SIG[months[i]]["gdd"], NDAYS[months[i]], 10, 29) for i in gi], 1)
        edd = np.stack([dd_month(tmin[:, i], tmax[:, i], SIG[months[i]]["edd"], NDAYS[months[i]], 29, 999) for i in gi], 1)
    out["gdd10_29"] = gdd.sum(1); out["edd29"] = edd.sum(1)
    return out

prow = []
for y in YP:
    ks = alive[alive.year == y].key.values; ii = kix[ks].values
    t0 = (y - 1895) * 12
    sl = slice(t0, t0 + 12); gsl = slice((y - 1895) * 6, (y - 1895) * 6 + 6)
    s = season(Pc["tmax"][ii, sl], Pc["tmin"][ii, sl], Pc["ppt"][ii, sl], list(range(1, 13)), DDc["gdd"][ii, gsl], DDc["edd"][ii, gsl])
    s2 = season(Pc["tmax"][ii, sl], Pc["tmin"][ii, sl], Pc["ppt"][ii, sl], list(range(1, 13)))   # county-mean based DD
    d = pd.DataFrame(s); d["gdd10_29_cm"] = s2["gdd10_29"]; d["edd29_cm"] = s2["edd29"]
    d["key"] = ks; d["year"] = y; d["prism_cover"] = cover[ii]
    prow.append(d)
pr = pd.concat(prow)
say("PRISM cell-level minus county-mean-level DD: gdd %.1f, edd %.2f (mean); edd ratio %.3f" % (
    (pr.gdd10_29 - pr.gdd10_29_cm).mean(), (pr.edd29 - pr.edd29_cm).mean(), pr.edd29.mean() / pr.edd29_cm.mean()))

# ---------------------------------------------------------------- station anomalies
sm = pd.read_csv(f"{W}/station_month.csv.gz")
loc = sm.groupby("series")[["lat", "lon"]].median()
sm = sm.drop(columns=["lat", "lon"]).join(loc, on="series")
vc = np.where(valid)[0]
vr, vcc = vc // nx, vc % nx
vtree = cKDTree(np.c_[left + (vcc + 0.5) * dx, top - (vr + 0.5) * dy])
dd_, nn = vtree.query(np.c_[loc.lon, loc.lat])
loc["cell"] = np.where(dd_ < 0.15, vc[nn], -1)       # nearest valid PRISM cell within ~15 km
loc = loc[loc.cell >= 0]
sm = sm[sm.series.isin(loc.index)]
say("series with a PRISM cell:", len(loc), "dropped (outside PRISM, e.g. Canada):", sm.series.nunique() - len(loc))

def xyz(lon, lat):
    lo, la = np.radians(lon), np.radians(lat)
    return np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)] * 6371.0

Ptv = {"tmax": P["tmax"], "tmin": P["tmin"], "tavg": (P["tmax"] + P["tmin"]) / 2, "prcp": P["ppt"]}
clim = {v: Ptv[v].reshape(-1, 26, 12).mean(1) for v in Ptv}   # cells x 12

def interp(sites, vals, qxyz, R):
    """IDW^2 of vals at sites (xyz) to query points; returns est, n, dmin."""
    n = len(sites)
    est = np.full(len(qxyz), np.nan); cnt = np.zeros(len(qxyz), int); dmin = np.full(len(qxyz), np.nan)
    if n == 0:
        return est, cnt, dmin
    tr = cKDTree(sites)
    d, i = tr.query(qxyz, k=min(KMAX, n), distance_upper_bound=R)
    d = d.reshape(len(qxyz), -1); i = i.reshape(len(qxyz), -1)
    ok = np.isfinite(d)
    w = np.where(ok, 1 / np.maximum(d, 10.0) ** 2, 0)
    vv = np.where(ok, vals[np.minimum(i, n - 1)], 0)
    sw = w.sum(1)
    est = np.where(sw > 0, (w * vv).sum(1) / np.where(sw > 0, sw, 1), np.nan)
    cnt = ok.sum(1); dmin = np.where(cnt > 0, d[:, 0], np.nan)
    return est, cnt, dmin

def anomalies(var):
    mult = var == "prcp"
    d = sm[sm["var"] == var].join(loc[["cell"]], on="series")
    c = clim[var][d.cell.values, d.month.values - 1]
    pv = np.full(len(d), np.nan)
    inP = d.year.between(1895, 1920).values
    pv[inP] = Ptv[var][d.cell.values[inP], (d.year.values[inP] - 1895) * 12 + d.month.values[inP] - 1]
    d = d.assign(clim=c, pv=pv)
    ov = d[inP].groupby(["series", "month"]).agg(n=("val", "size"), sx=("val", "sum"), sp=("pv", "sum"))
    ov = ov[ov.n >= 5]
    ov["adj"] = ov.sx / ov.sp if mult else (ov.sx - ov.sp) / ov.n
    d = d.join(ov[["adj"]], on=["series", "month"])
    base = d.clim * d.adj if mult else d.clim + d.adj
    d["anom"] = d.val / base.where(base > 1.0) if mult else d.val - base
    d["anchor"] = np.where(d.adj.notna(), "overlap", "")
    # second step: anchor series-months without overlap to neighbouring anchored anomalies
    a1 = d[d.adj.notna()].copy()
    a1["site"] = (a1.lat / 0.02).round().astype(int).astype(str) + "_" + (a1.lon / 0.02).round().astype(int).astype(str)
    un = d[d.adj.isna()]
    R = RP if mult else RT
    est = np.full(len(un), np.nan)
    for (y, m), grp in un.groupby(["year", "month"]):
        ref = a1[(a1.year == y) & (a1.month == m)]
        if ref.empty:
            continue
        rs = ref.groupby("site").agg(lat=("lat", "first"), lon=("lon", "first"), anom=("anom", "mean"))
        e, _, dm = interp(xyz(rs.lon.values, rs.lat.values), rs.anom.values, xyz(grp.lon.values, grp.lat.values), R)
        e[dm < 3.0] = np.nan   # don't anchor on the same site
        est[un.index.get_indexer(grp.index)] = e
    un = un.assign(aref=est)
    if mult:
        k = un[un.aref.notna() & (un.aref > 0)].groupby(["series", "month"]).apply(
            lambda t: pd.Series({"n": len(t), "adj2": t.val.sum() / (t.clim * t.aref).sum()}), include_groups=False)
    else:
        k = un[un.aref.notna()].groupby(["series", "month"]).apply(
            lambda t: pd.Series({"n": len(t), "adj2": (t.val - t.clim - t.aref).median()}), include_groups=False)
    k = k[k.n >= 3]
    d = d.join(k[["adj2"]], on=["series", "month"])
    m2 = d.adj.isna() & d.adj2.notna()
    base2 = d.clim * d.adj2 if mult else d.clim + d.adj2
    d.loc[m2, "anom"] = (d.val / base2.where(base2 > 1.0) if mult else d.val - base2)[m2]
    d.loc[m2, "anchor"] = "neighbours"
    d = d[d.anchor != ""]
    d = d[(d.anom.between(0, 8)) if mult else d.anom.abs().le(10)]
    d["site"] = (d.lat / 0.02).round().astype(int).astype(str) + "_" + (d.lon / 0.02).round().astype(int).astype(str)
    return d

AN = {}
ser_info = []
for v in ["tavg", "tmax", "tmin", "prcp"]:
    AN[v] = anomalies(v)
    a = AN[v]
    ser_info.append(a.groupby("series").agg(src=("src", "first"), method=("method", "first"), lat=("lat", "first"), lon=("lon", "first"),
                                             first=("year", "min"), last=("year", "max"), n_months=("anom", "size"),
                                             anchor=("anchor", lambda s: s.mode().iloc[0])).assign(var=v))
    say(v, "series used", a.series.nunique(), "anchored by overlap", a[a.anchor == "overlap"].series.nunique(),
        "by neighbours", a[a.anchor == "neighbours"].series.nunique(), "| pre-1895 site-months",
        a[a.year < 1895].groupby(["site", "year", "month"]).ngroups)
pd.concat(ser_info).reset_index().to_csv(f"{OUTW}/station_series.csv", index=False, float_format="%.4f")
# DTR anomaly per site-month from max/min stations
dtr = AN["tmax"][["site", "series", "year", "month", "lat", "lon", "anom"]].merge(
    AN["tmin"][["series", "year", "month", "anom"]], on=["series", "year", "month"], suffixes=("_x", "_n"))
dtr["anom"] = dtr.anom_x - dtr.anom_n
AN["dtr"] = dtr

def site_table(a, years=None):
    if years is not None:
        a = a[a.site.isin(years)]
    return a.groupby(["year", "month", "site"]).agg(lat=("lat", "first"), lon=("lon", "first"), anom=("anom", "mean")).reset_index()

cq = xyz(cv.clon.values, cv.clat.values)
Ccl = {v: wmean(Wc, np.nan_to_num(clim[v]), valid)[0] for v in ["tmax", "tmin", "tavg", "prcp"]}

def station_run(restrict=None, years=range(1870, 1921)):
    """returns dict var -> (n_county_versions x n_years x 12) estimates + diagnostics."""
    ny_ = len(years); out = {}
    for v in ["tavg", "dtr", "prcp"]:
        a = AN[v]
        if restrict is not None:
            a = a[a.site.isin(restrict[v])]
        st = site_table(a)
        E = np.full((len(cv), ny_, 12), np.nan); N = np.zeros((len(cv), ny_, 12)); D = np.full((len(cv), ny_, 12), np.nan)
        for (y, m), grp in st.groupby(["year", "month"]):
            if y not in years:
                continue
            e, n, dmin = interp(xyz(grp.lon.values, grp.lat.values), grp.anom.values, cq, RP if v == "prcp" else RT)
            E[:, y - years[0], m - 1] = e; N[:, y - years[0], m - 1] = n; D[:, y - years[0], m - 1] = dmin
        out[v] = (E, N, D)
    tav = Ccl["tavg"][:, None, :] + out["tavg"][0]
    dt = np.nan_to_num(out["dtr"][0])
    tmax = Ccl["tmax"][:, None, :] + out["tavg"][0] + dt / 2
    tmin = Ccl["tmin"][:, None, :] + out["tavg"][0] - dt / 2
    ppt = Ccl["prcp"][:, None, :] * out["prcp"][0]
    return dict(tmax=tmax, tmin=tmin, ppt=ppt, tavg=tav, nt=out["tavg"][1], dt=out["tavg"][2], ndtr=out["dtr"][1],
                np_=out["prcp"][1], dp=out["prcp"][2])

YS = list(range(1870, 1921))
S = station_run(years=YS)
say("station run done")

def station_season(S, years):
    rows = []
    for j, y in enumerate(years):
        ks = cy[cy.year == y]
        ks = (ks.id + "|" + ks.version.astype(str)).values
        ii = kix[ks].values
        s = season(S["tmax"][ii, j], S["tmin"][ii, j], S["ppt"][ii, j], list(range(1, 13)))
        d = pd.DataFrame(s); d["key"] = ks; d["year"] = y
        g = slice(3, 9)
        d["st_n_t"] = S["nt"][ii, j, g].mean(1); d["st_dist_t_km"] = S["dt"][ii, j, g].mean(1)
        d["st_n_dtr"] = S["ndtr"][ii, j, g].mean(1)
        d["st_n_p"] = S["np_"][ii, j, g].mean(1); d["st_dist_p_km"] = S["dp"][ii, j, g].mean(1)
        rows.append(d)
    return pd.concat(rows)

st_gs = station_season(S, YS)
# station county-month file
recs = []
for j, y in enumerate(YS):
    ks = cy[cy.year == y]; ks = (ks.id + "|" + ks.version.astype(str)).values; ii = kix[ks].values
    for m in range(12):
        recs.append(pd.DataFrame({"key": ks, "year": y, "month": m + 1, "tmax": S["tmax"][ii, j, m], "tmin": S["tmin"][ii, j, m],
                                  "ppt": S["ppt"][ii, j, m], "n_t": S["nt"][ii, j, m], "dist_t_km": S["dt"][ii, j, m],
                                  "n_p": S["np_"][ii, j, m], "dist_p_km": S["dp"][ii, j, m]}))
smo = pd.concat(recs)
smo[["id", "version"]] = smo.key.str.split("|", expand=True)
smo[["id", "version", "year", "month", "tmax", "tmin", "ppt", "n_t", "dist_t_km", "n_p", "dist_p_km"]].to_csv(
    f"{OUTW}/station_county_month_1870_1920.csv.gz", index=False, float_format="%.3f")

# ---------------------------------------------------------------- validation 1895-1920
VARS = ["gs_pcpn", "gs_tmax", "gs_tmin", "gs_tmpc", "gdd10_29", "edd29", "jja_pcpn"]
def validate(st, label):
    m = pr.merge(st, on=["key", "year"], suffixes=("_p", "_s"))
    rows = []
    for v in VARS:
        ok = m[[v + "_p", v + "_s"]].notna().all(1)
        mm = m[ok]
        pc = mm.groupby("key").filter(lambda d: len(d) >= 15).groupby("key")[[v + "_p", v + "_s"]].corr().unstack().iloc[:, 1]
        dm = mm.assign(a=mm[v + "_p"] - mm.groupby("key")[v + "_p"].transform("mean"), b=mm[v + "_s"] - mm.groupby("key")[v + "_s"].transform("mean"))
        rows.append(dict(network=label, var=v, n=len(mm), coverage=ok.mean(), corr_pooled=np.corrcoef(mm[v + "_p"], mm[v + "_s"])[0, 1],
                         corr_within=np.corrcoef(dm.a, dm.b)[0, 1], corr_county_median=pc.median(), corr_county_p10=pc.quantile(0.1),
                         n_counties=len(pc), mean_prism=mm[v + "_p"].mean(), bias=(mm[v + "_s"] - mm[v + "_p"]).mean(),
                         rmse=np.sqrt(((mm[v + "_s"] - mm[v + "_p"]) ** 2).mean())))
    return pd.DataFrame(rows), m

val_full, mfull = validate(st_gs[st_gs.year >= 1895], "full 1895-1920 network")
# sparse network: only sites that reported in 1880-1889 (the network that carries the 1880s)
early = {v: set(AN[v][AN[v].year.between(1880, 1889)].site) for v in ["tavg", "dtr", "prcp"]}
S2 = station_run(restrict=early, years=YP)
st2 = station_season(S2, YP)
val_sparse, msp = validate(st2, "1880s sites only")
early70 = {v: set(AN[v][AN[v].year.between(1870, 1879)].site) for v in ["tavg", "dtr", "prcp"]}
S3 = station_run(restrict=early70, years=YP)
val_sparse70, _ = validate(station_season(S3, YP), "1870s sites only")
val = pd.concat([val_full, val_sparse, val_sparse70])
val.to_csv(f"{OUTW}/validation_station_vs_prism.csv", index=False, float_format="%.4f")
say("VALIDATION (1895-1920, station method vs PRISM; corr_within = demeaned by county)\n" + val.round(3).to_string())
# by state, full network
st_by = mfull.merge(cv[["key", "state"]], on="key").groupby("state").apply(
    lambda d: pd.Series({v: np.corrcoef(d[v + "_p"], d[v + "_s"])[0, 1] for v in ["gs_tmpc", "gs_pcpn", "edd29"]
                         if d[[v + "_p", v + "_s"]].notna().all(axis=1).sum() > 10}), include_groups=False)
say("pooled corr by state (full network)\n" + st_by.round(3).to_string())
cnt = st_gs.groupby("year")[["st_n_t", "st_dist_t_km", "st_n_p", "st_dist_p_km"]].median()
cnt["share_t_missing"] = st_gs.groupby("year").gs_tmpc.apply(lambda s: s.isna().mean())
cnt["share_p_missing"] = st_gs.groupby("year").gs_pcpn.apply(lambda s: s.isna().mean())
cnt.to_csv(f"{OUTW}/station_coverage_by_year.csv", float_format="%.3f")
say("station coverage by year (median over county-years)\n" + cnt.round(2).to_string())

# ---------------------------------------------------------------- LBDA v3
import netCDF4
nc = netCDF4.Dataset(f"{W}/paleo/LBDA-v3.nc")
lat, lon, tm = nc["lat"][:].data, nc["lon"][:].data, nc["time"][:].data
it = np.where((tm >= 1870) & (tm <= 1920))[0]
A = np.asarray(nc["PMDI"][:, :, it[0]:it[-1] + 1]).transpose(1, 0, 2)[::-1]   # lat desc x lon x yrs
la = lat[::-1]
Wl = poly_weights(cv_ll.geometry.values, lon[0] - 0.25, la[0] + 0.25, 0.5, 0.5, len(lon), len(la))
Al = A.reshape(-1, A.shape[2])
lv = np.isfinite(Al).all(1)
LB, lcov = wmean(Wl, np.nan_to_num(Al), lv)
# counties with no valid LBDA cell (lake-shore cells are NaN): nearest valid cell to the county centroid
lr, lc = np.divmod(np.where(lv)[0], len(lon))
_, nn = cKDTree(np.c_[lon[lc], la[lr]]).query(np.c_[cv.clon, cv.clat])
miss = ~np.isfinite(LB[:, 0])
LB[miss] = Al[np.where(lv)[0][nn[miss]]]
say("LBDA: counties filled from nearest valid cell:", int(miss.sum()))
lb = pd.DataFrame(LB, columns=tm[it].astype(int)); lb["key"] = cv.key.values
lb = lb.melt(id_vars="key", var_name="year", value_name="lbda_pdsi")
lb["year"] = lb.year.astype(int)
say("LBDA cover min", lcov.min().round(3))

# ---------------------------------------------------------------- panel
base = cy.assign(key=cy.id + "|" + cy.version.astype(str))
out = base.merge(pr.drop(columns=["gdd10_29_cm", "edd29_cm"]), on=["key", "year"], how="left")
stc = st_gs.rename(columns={c: "st_" + c for c in ["gs_pcpn", "gs_tmax", "gs_tmin", "gs_tmpc", "gdd_approx", "gdd10_29", "edd29", "ann_pcpn", "jja_pcpn"]})
out = out.merge(stc, on=["key", "year"], how="left")
pre = out.year < 1895
for c in ["gs_pcpn", "gs_tmax", "gs_tmin", "gs_tmpc", "gdd_approx", "gdd10_29", "edd29", "ann_pcpn", "jja_pcpn"]:
    out.loc[pre, c] = out.loc[pre, "st_" + c]
out["source"] = np.where(pre, "station", "prism")
out = out.merge(lb, on=["key", "year"], how="left")
ncd = pd.read_csv(f"{OUTP}/county_year_weather.csv.gz")
ncd = ncd.rename(columns={c: "nc_" + c for c in ncd.columns if c not in ("id", "version", "year")})
out = out.merge(ncd, on=["id", "version", "year"], how="left")
cols = ["year", "id", "version", "state", "source", "gs_pcpn", "gs_tmax", "gs_tmin", "gs_tmpc", "gdd_approx", "gdd10_29", "edd29",
        "jja_pcpn", "ann_pcpn", "prism_cover", "st_gs_pcpn", "st_gs_tmax", "st_gs_tmin", "st_gs_tmpc", "st_gdd_approx", "st_gdd10_29",
        "st_edd29", "st_jja_pcpn", "st_ann_pcpn", "st_n_t", "st_dist_t_km", "st_n_dtr", "st_n_p", "st_dist_p_km", "lbda_pdsi"] + \
       [c for c in out.columns if c.startswith("nc_")]
out = out[cols].sort_values(["state", "id", "year"])
out.to_csv(f"{OUTP}/county_year_weather_1870_1920.csv.gz", index=False, float_format="%.3f")
say("panel", out.shape, "missing gs_tmpc by source:", out.groupby("source").gs_tmpc.apply(lambda s: s.isna().mean()).round(3).to_dict(),
    "missing gs_pcpn:", out.groupby("source").gs_pcpn.apply(lambda s: s.isna().mean()).round(3).to_dict())
# nClimDiv vs PRISM agreement (1895-1920)
q = out[out.year >= 1895]
for a, b in [("gs_tmpc", "nc_gs_tmpc"), ("gs_pcpn", "nc_gs_pcpn"), ("gdd_approx", "nc_gdd_approx")]:
    ok = q[[a, b]].notna().all(axis=1)
    say(f"PRISM vs nClimDiv {a}: corr {np.corrcoef(q[a][ok], q[b][ok])[0, 1]:.3f}, mean diff {(q[a] - q[b])[ok].mean():.3f}")
ok = out[["lbda_pdsi", "nc_jja_pdsi"]].notna().all(axis=1)
say("LBDA vs nClimDiv JJA PDSI corr (1895-1920): %.3f; 1900-1920: %.3f" % (
    np.corrcoef(out.lbda_pdsi[ok], out.nc_jja_pdsi[ok])[0, 1],
    np.corrcoef(out.lbda_pdsi[ok & (out.year >= 1900)], out.nc_jja_pdsi[ok & (out.year >= 1900)])[0, 1]))
ok = out[["lbda_pdsi", "gs_pcpn"]].notna().all(axis=1)
for per, sel in [("1870-1894", out.year < 1895), ("1895-1899", out.year.between(1895, 1899)), ("1900-1920", out.year >= 1900)]:
    k = ok & sel
    say(f"LBDA vs gs_pcpn corr {per}: {np.corrcoef(out.lbda_pdsi[k], out.gs_pcpn[k])[0, 1]:.3f}")
