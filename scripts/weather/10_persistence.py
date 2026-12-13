"""Is county weather Markov? Persistence of growing-season ppt, temperature and summer PDSI, by state.

For each state (AHCB state_terr) and variable: pooled within-county AR(1) and AR(2) on county-demeaned values
(x_ct - mean_c), counties alive in consecutive years (same AHCB version). Reports rho1 (AR(1) slope), the AR(2)
coefficients (b1, b2) with a year-clustered t-stat on b2 (cross-county correlation within a year is the main dependence), n obs and counties; plus rho1 of the state-mean series.
Within-county AR(1) with T years has Nickell bias of about -(1+rho)/T (T=28 -> about -0.04).
Periods: ppt/temp PRISM 1895-1922; ppt/temp station-based 1850-1894 (counties with a station within 50 km);
PDSI LBDA v3 1800-1899 (tree-ring) and 1900-1922 (instrumental), and 1800-1922.
Output: data/weather/persistence_state.csv, data/weather/persistence_us.csv
"""
import numpy as np, pandas as pd

H = pd.read_parquet("data/weather/county_year.parquet")

def fit(d, v):
    d = d[["vid", "year", v]].dropna().sort_values(["vid", "year"]).copy()
    d["x"] = d[v] - d.groupby("vid")[v].transform("mean")
    g = d.groupby("vid")
    d["l1"] = g.x.shift(1); d["l2"] = g.x.shift(2)
    d["y1"] = g.year.shift(1); d["y2"] = g.year.shift(2)
    a = d[d.y1 == d.year - 1]
    out = {"n1": len(a), "counties": a.vid.nunique()}
    if len(a) < 50: return None
    out["rho1"] = float((a.x * a.l1).sum() / (a.l1 ** 2).sum())
    b = d[(d.y1 == d.year - 1) & (d.y2 == d.year - 2)]
    if len(b) > 50:
        X = b[["l1", "l2"]].values; yv = b.x.values
        XtX = X.T @ X; beta = np.linalg.solve(XtX, X.T @ yv); e = yv - X @ beta
        # year-clustered sandwich (counties in a year share one weather shock, so county clustering overstates t)
        S = np.zeros((2, 2))
        for _, idx in b.groupby("year").indices.items():
            u = X[idx].T @ e[idx]; S += np.outer(u, u)
        Vb = np.linalg.inv(XtX) @ S @ np.linalg.inv(XtX)
        out.update(b1=beta[0], t_b1=beta[0] / np.sqrt(Vb[0, 0]), b2=beta[1], t_b2=beta[1] / np.sqrt(Vb[1, 1]), n2=len(b))
    st = d.groupby("year")[v].mean()
    st = st.reindex(range(st.index.min(), st.index.max() + 1))
    z = st - st.mean()
    out["rho1_statemean"] = float(z.autocorr(1)) if z.notna().sum() > 10 else np.nan
    out["T"] = int(st.notna().sum())
    return out

specs = [("gs_ppt", "PRISM 1895-1922", lambda d: d[(d.year >= 1895) & (d.src_gs_ppt == "prism")]),
         ("gs_tmean", "PRISM 1895-1922", lambda d: d[(d.year >= 1895) & (d.src_gs_tmean == "prism")]),
         ("edd29", "GHCN-D 1895-1922", lambda d: d[(d.year >= 1895)]),
         ("gs_ppt", "station 1850-1894 (n50>=1)", lambda d: d[(d.year.between(1850, 1894)) & (d.g_n50_p >= 1)]),
         ("gs_tmean", "station 1850-1894 (n50>=1)", lambda d: d[(d.year.between(1850, 1894)) & (d.g_n50_t >= 1)]),
         ("pdsi", "LBDA v3 tree-ring 1800-1899", lambda d: d[d.year <= 1899]),
         ("pdsi", "LBDA v3 instrumental 1900-1922", lambda d: d[d.year >= 1900]),
         ("pdsi", "LBDA v3 1800-1922", lambda d: d),
         ("pdsi_tr", "LBDA v1 tree-ring 1800-1922", lambda d: d),
         ("cd_jja_pdsi", "nClimDiv JJA PDSI 1895-1922", lambda d: d[d.year >= 1896])]
rows = []
for v, lab, f in specs:
    sub = f(H)
    r = fit(sub, v)
    if r: rows.append({"state": "ALL", "var": v, "sample": lab, **r})
    for stt, g in sub.groupby("state_terr"):
        r = fit(g, v)
        if r: rows.append({"state": stt, "var": v, "sample": lab, **r})
R = pd.DataFrame(rows)
R.to_csv("data/weather/persistence_state.csv", index=False, float_format="%.4f")
print(R[R.state == "ALL"].to_string())
summ = R[R.state != "ALL"].groupby(["var", "sample"]).agg(states=("state", "size"), rho1_median=("rho1", "median"),
       rho1_p10=("rho1", lambda x: x.quantile(.1)), rho1_p90=("rho1", lambda x: x.quantile(.9)),
       b2_median=("b2", "median"), share_b2_sig=("t_b2", lambda x: (x.abs() > 1.96).mean()),
       rho1_statemean_median=("rho1_statemean", "median"))
summ.to_csv("data/weather/persistence_us.csv", float_format="%.4f")
print(summ.to_string())
