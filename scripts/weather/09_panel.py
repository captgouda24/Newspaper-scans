"""Assemble the county-year weather panel on AHCB historical county versions (and on modern counties).

Inputs (all built by scripts/weather/0[1-8]*.py): geo/, prism/prism_county_month.parquet, ghcnd/county_year_ghcnd_idw.parquet,
paleo/county_year_pdsi.parquet, climdiv/county_year_climdiv.parquet, r20c/county_year_20cr.parquet.
Headline columns (see notes/weather.md):
  gs_ppt (mm, Apr-Sep), gs_tmean (C, Apr-Sep), win_ppt (mm, Oct y-1..Mar y), win_tmean:
      PRISM 1895-1922 (src 'prism'); before 1895 GHCN-D IDW, bias-adjusted to PRISM by the county's 1895-1922 overlap
      (ratio for ppt, difference for temperature; needs >= 10 overlap years) -> 'ghcnd_adj', else 'ghcnd_raw'.
  gdd10_29, edd29 (C-days, Apr-Sep): GHCN-D daily IDW all years (single-sine daily DD), adjusted to nothing;
      PRISM monthly-sine versions are kept as p_gdd10_29 / p_edd29 (they understate EDD).
  pdsi: LBDA v3 JJA PMDI (tree-ring <=1899, instrumental >=1900); pdsi_tr = LBDA v1 pure tree-ring; nada_pdsi.
Outputs: data/weather/county_year.parquet (historical county versions alive on 1 June, 1800-1922)
         data/weather/county_year_modern.parquet (2000 county versions, keyed by fips, 1800-1922)
"""
import numpy as np, pandas as pd, geopandas as gpd

B = "data/weather"
V = gpd.read_parquet(f"{B}/geo/ahcb_versions.parquet").drop(columns="geometry")
CY = pd.read_parquet(f"{B}/geo/ahcb_county_year.parquet")

# PRISM month -> year
P = pd.read_parquet(f"{B}/prism/prism_county_month.parquet")
def s(months, agg, shift=False):
    x = P[P.month.isin(months)].copy()
    if shift: x["year"] = np.where(x.month >= 10, x.year + 1, x.year)
    g = x.groupby(["vid", "year"])
    r = g.agg(agg); n = g.size()
    return r[n == len(months)]
gs = s(range(4, 10), {"ppt": "sum", "tmean": "mean", "tmax": "mean", "tmin": "mean", "gdd10_29": "sum", "edd29": "sum", "nstn_ppt": "mean", "nstn_tmax": "mean"})
gs.columns = ["p_gs_ppt", "p_gs_tmean", "p_gs_tmax", "p_gs_tmin", "p_gdd10_29", "p_edd29", "p_nstn_ppt", "p_nstn_tmax"]
jja = s([6, 7, 8], {"ppt": "sum"}).rename(columns={"ppt": "p_jja_ppt"})
win = s([10, 11, 12, 1, 2, 3], {"ppt": "sum", "tmean": "mean"}, True).rename(columns={"ppt": "p_win_ppt", "tmean": "p_win_tmean"})
PY = gs.join(jja, how="outer").join(win, how="outer").reset_index()

G = pd.read_parquet(f"{B}/ghcnd/county_year_ghcnd_idw.parquet")
G = G.rename(columns={c: "g_" + c for c in G.columns if c not in ("vid", "year")})
PD = pd.read_parquet(f"{B}/paleo/county_year_pdsi.parquet")
CD = pd.read_parquet(f"{B}/climdiv/county_year_climdiv.parquet")
R = pd.read_parquet(f"{B}/r20c/county_year_20cr.parquet")

def build(keys):
    d = keys.merge(PD, on=["vid", "year"], how="left").merge(G, on=["vid", "year"], how="left")
    d = d.merge(PY, on=["vid", "year"], how="left").merge(CD, on=["vid", "year"], how="left").merge(R, on=["vid", "year"], how="left")
    for h, p, g, kind in [("gs_ppt", "p_gs_ppt", "g_gs_ppt", "ratio"), ("gs_tmean", "p_gs_tmean", "g_gs_tmean", "diff"),
                          ("win_ppt", "p_win_ppt", "g_win_ppt", "ratio"), ("win_tmean", "p_win_tmean", "g_win_tmean", "diff")]:
        ov = d[d[p].notna() & d[g].notna()]
        st = ov.groupby("vid").agg(n=(p, "size"), pm=(p, "mean"), gm=(g, "mean"))
        st = st[st.n >= 10]
        adj = (st.pm / st.gm.replace(0, np.nan)) if kind == "ratio" else (st.pm - st.gm)
        if kind == "ratio": adj = adj.clip(0.5, 2.0)
        a = d.vid.map(adj)
        gadj = d[g] * a if kind == "ratio" else d[g] + a
        d[h] = np.where(d[p].notna(), d[p], np.where(gadj.notna(), gadj, d[g]))
        d[f"src_{h}"] = np.where(d[p].notna(), "prism", np.where(gadj.notna(), "ghcnd_adj", np.where(d[g].notna(), "ghcnd_raw", "")))
    d["gdd10_29"] = d.g_gdd10_29; d["edd29"] = d.g_edd29
    d["src_dd"] = np.where(d.g_gdd10_29.notna(), "ghcnd", "")
    d["pdsi"] = d.lbda3_pmdi; d["pdsi_tr"] = d.lbda1_pmdi
    d["src_pdsi"] = np.where(d.pdsi.isna(), "", np.where(d.year <= 1899, "lbda3_treering", "lbda3_instrumental"))
    head = ["gs_ppt", "gs_tmean", "gdd10_29", "edd29", "win_ppt", "win_tmean", "pdsi", "pdsi_tr", "nada_pdsi",
            "src_gs_ppt", "src_gs_tmean", "src_dd", "src_win_ppt", "src_win_tmean", "src_pdsi",
            "g_n_p", "g_n50_p", "g_dist_p", "g_n_t", "g_n50_t", "g_dist_t", "g_n_d", "g_n50_d", "g_dist_d"]
    rest = [c for c in d.columns if c not in head and c not in keys.columns]
    d = d[list(keys.columns) + head + rest]
    for c in d.columns:
        if d[c].dtype == "float64": d[c] = d[c].astype("float32")
    return d

k = CY[["vid", "id", "version", "state_terr", "fips", "cnty_type", "year"]]
H = build(k)
H.to_parquet(f"{B}/county_year.parquet", index=False, compression="zstd")
Vm = V[V.modern == 1]
km = pd.MultiIndex.from_product([Vm.vid, range(1800, 1923)], names=["vid", "year"]).to_frame(index=False).merge(Vm[["vid", "fips", "state_terr", "name"]], on="vid")
M = build(km[["vid", "fips", "state_terr", "name", "year"]])
M.to_parquet(f"{B}/county_year_modern.parquet", index=False, compression="zstd")
print("historical", H.shape, "modern", M.shape)
print(H.groupby(H.year // 10 * 10)[["gs_ppt", "gs_tmean", "gdd10_29", "pdsi"]].apply(lambda x: x.notna().mean()).round(3).to_string())
print(H[H.year >= 1895][["gs_ppt", "g_gs_ppt", "cd_gs_ppt", "r20_gs_ppt"]].corr().round(3).to_string())
print(H[H.year >= 1895][["gs_tmean", "g_gs_tmean", "cd_gs_tmean", "r20_gs_tmean"]].corr().round(3).to_string())
print(H[H.year >= 1895][["gdd10_29", "p_gdd10_29", "edd29", "p_edd29"]].corr().round(3).to_string())
print(H[H.year >= 1895][["pdsi", "pdsi_tr", "nada_pdsi", "cd_jja_pdsi", "cd_jja_pmdi"]].corr().round(3).to_string())
