"""GAEZ-like potential yield: a Schlenker-Roberts-style yield-weather-soil model for corn, wheat and oats, estimated
where county yields and weather overlap, and predicted for every historical county-year with weather.

log(yield_ct) = soil_c'b + gaez_c'g + f(weather_ct) + state FE + year FE + e,  weighted by acres
  soil:  NCCPI crop submodel (corn: nccpi_corn; wheat/oats: nccpi_smallgrain) and overall NCCPI
  (GAEZ v4 is NOT used: modern cultivars. It is kept in county_gaez_v4.csv only as a modern comparison.)
  weather (harvest-year growing season): see WEATHER below; quadratic terms
Predictions: (1) yhat_weather: county-year potential yield (year FE set to the sample mean, i.e. no aggregate shock)
             (2) yhat_suit: time-invariant suitability = prediction at the county's mean weather over WEATHER_YEARS
Out-of-sample check: leave-one-year-out R2 (within the estimation sample).
Inputs: data/gaez/panel/{county_year_yields.csv, county_soil.csv, county_gaez_v4.csv} and a county-year weather file
        (default data/gaez/panel/county_year_weather_1870_1920.csv.gz if present, else county_year_weather.csv.gz)
Outputs: data/gaez/panel/potential_yield_county_year.csv.gz, data/gaez/panel/suitability_county.csv,
         output/gaez/yield_model_<crop>.txt
"""
import os, sys
import numpy as np, pandas as pd
import statsmodels.formula.api as smf

wfile = "data/gaez/panel/county_year_weather_1870_1920.csv.gz"
if not os.path.exists(wfile) or "--nclimdiv" in sys.argv:
    wfile = "data/gaez/panel/county_year_weather.csv.gz"
W = pd.read_csv(wfile)
# weather spec: prefer degree days (gdd/edd from PRISM/station) if present, else nClimDiv approximations.
# Corn: Apr-Sep season. Wheat/oats: Apr-Jun season (+ Oct-Mar precipitation for wheat) when the small-grain file exists.
if {"gdd10_29", "edd29"} <= set(W.columns):
    GS = ["gdd10_29", "edd29", "gs_pcpn"]
else:
    GS = ["gdd_approx", "gs_tmax", "gs_pcpn"]
DROUGHT = [v for v in ("lbda_pdsi", "jja_pdsi") if v in W.columns][:1]
sgf = "data/gaez/panel/county_year_weather_smallgrain.csv.gz"
if os.path.exists(sgf) and "lbda_pdsi" in W.columns and "--nclimdiv" not in sys.argv:
    SG = pd.read_csv(sgf).drop(columns="source")
    W = W.merge(SG, on=["year", "id", "version"], how="left")
    WEATHER_BY_CROP = {"corn": GS, "wheat": ["sg_gdd", "sg_edd", "sg_pcpn", "fw_pcpn"], "oats": ["sg_gdd", "sg_edd", "sg_pcpn"]}
else:
    WEATHER_BY_CROP = {c: GS for c in ("corn", "wheat", "oats")}
W = W.drop(columns=[c for c in ("state", "source") if c in W.columns])
for v in set(sum(WEATHER_BY_CROP.values(), [])):
    W[v + "_sq"] = W[v] ** 2
soil = pd.read_csv("data/gaez/panel/county_soil.csv")
gz = pd.read_csv("data/gaez/panel/county_gaez_v4.csv")
Y = pd.read_csv("data/gaez/panel/county_year_yields.csv")
SOILV = {"corn": "nccpi_corn", "wheat": "nccpi_smallgrain", "oats": "nccpi_smallgrain"}
GZV = {"corn": "gaez_sxLr_mze", "wheat": "gaez_sxLr_whe", "oats": "gaez_sxLr_oat"}
cy = pd.read_csv("data/gaez/counties/county_year.csv")
base = cy[["year", "id", "version", "state"]].merge(W, on=["year", "id", "version"]).merge(soil, on=["id", "version"]).merge(gz, on=["id", "version"])
os.makedirs("output/gaez", exist_ok=True)
preds, suits = [], []
for crop in ["corn", "wheat", "oats"]:
    sv, gv = SOILV[crop], GZV[crop]
    WEATHER, WEATHER_EXTRA = WEATHER_BY_CROP[crop], DROUGHT
    d = Y[Y.crop == crop].merge(base, on=["year", "id", "version", "state"])
    d = d.dropna(subset=[sv, gv] + WEATHER + WEATHER_EXTRA)
    d["ly"] = np.log(d.yield_bu_ac)
    d["gz"] = d[gv] / 1000
    rhs = [sv, "nccpi"] + WEATHER + [v + "_sq" for v in WEATHER] + WEATHER_EXTRA
    f = "ly ~ " + " + ".join(rhs) + " + C(state) + C(year)"
    m = smf.wls(f, data=d, weights=d.acres).fit(cov_type="cluster", cov_kwds={"groups": d.id})
    # leave-one-year-out (prediction without that year's FE: use mean of other year FEs)
    oos = []
    for yv in sorted(d.year.unique()):
        tr, te = d[d.year != yv], d[d.year == yv]
        if tr.year.nunique() < 2 or len(te) < 10:
            continue
        mm = smf.wls(f, data=tr, weights=tr.acres).fit()
        te = te.assign(year=tr.year.iloc[0])
        fe = mm.params.filter(like="C(year)")
        p = mm.predict(te) + (fe.mean() if len(fe) else 0) * (len(fe) / (len(fe) + 1))
        oos.append(pd.DataFrame({"y": te.ly, "p": p, "yr": yv}))
    oos = pd.concat(oos) if oos else pd.DataFrame(columns=["y", "p", "yr"])
    r2_oos = 1 - ((oos.y - oos.p) ** 2).sum() / ((oos.y - oos.y.mean()) ** 2).sum() if len(oos) else np.nan
    # 5-fold cross-validation grouped by county (year and state FE estimated on the other counties): cross-sectional skill
    rng = np.random.default_rng(20261209)
    ids = d.id.unique(); fold = dict(zip(ids, rng.integers(0, 5, len(ids))))
    cv = []
    for k in range(5):
        tr, te = d[d.id.map(fold) != k], d[d.id.map(fold) == k]
        te = te[te.year.isin(tr.year.unique()) & te.state.isin(tr.state.unique())]
        mm = smf.wls(f, data=tr, weights=tr.acres).fit()
        cv.append(pd.DataFrame({"y": te.ly, "p": mm.predict(te), "yr": te.year}))
    cv = pd.concat(cv)
    r2_cv = 1 - ((cv.y - cv.p) ** 2).sum() / ((cv.y - cv.y.mean()) ** 2).sum()
    loyo_by = oos.groupby("yr").apply(lambda g: pd.Series({"n": len(g), "bias": (g.p - g.y).mean()})).round(3) if len(oos) else ""
    with open(f"output/gaez/yield_model_{crop}.txt", "w") as fh:
        fh.write(f"county-grouped 5-fold CV R2 (log yield) = {r2_cv:.3f}\nleave-one-year-out bias by year:\n{loyo_by}\n")
        fh.write(f"weather file: {wfile}; weather vars: {WEATHER + WEATHER_EXTRA}\nN={len(d)} counties={d.id.nunique()} years={sorted(d.year.unique())}\n")
        fh.write(f"sources: {d.source.value_counts().to_dict()}\nleave-one-year-out R2 (log yield) = {r2_oos:.3f}\n\n")
        fh.write(m.summary().as_text())
    print(crop, "N", len(d), "R2 %.3f" % m.rsquared, "LOYO R2 %.3f" % r2_oos, "county-CV R2 %.3f" % r2_cv)
    # predictions: linear index by hand. Year FE -> mean over estimation years (reference year = 0);
    # state FE -> own state's effect, or the mean state effect for states without yield data.
    b = m.params
    fe = b.filter(like="C(year)"); yfe = fe.sum() / (len(fe) + 1)
    sfe = b.filter(like="C(state)")
    ref_state = sorted(d.state.unique())[0]
    st_eff = {ref_state: 0.0, **{k.split("[T.")[1].rstrip("]"): v for k, v in sfe.items()}}
    st_mean = sum(st_eff.values()) / len(st_eff)
    def linpred(X):
        lp = b["Intercept"] + sum(b[v] * X[v] for v in rhs) + yfe
        return lp + X.state.map(st_eff).fillna(st_mean)
    sigma2 = np.average(m.resid ** 2, weights=d.acres)   # (WLS mse_resid is on the weighted scale)
    P = base.dropna(subset=[sv, gv] + WEATHER + WEATHER_EXTRA).copy()
    P["gz"] = P[gv] / 1000
    preds.append(pd.DataFrame({"year": P.year, "id": P.id, "version": P.version, "state": P.state, "crop": crop,
                               "yhat_bu_ac": np.exp(linpred(P) + sigma2 / 2), "in_est_states": P.state.isin(d.state.unique())}))
    # suitability: expected log yield at the county's own weather distribution (mean of x and of x^2)
    S = P.groupby(["id", "version", "state"])[rhs].mean().reset_index()
    suits.append(pd.DataFrame({"id": S.id, "version": S.version, "state": S.state, "crop": crop,
                               "suit_bu_ac": np.exp(linpred(S) + sigma2 / 2), "suit_n_years": P.groupby(["id", "version", "state"]).size().values}))
pd.concat(preds).to_csv("data/gaez/panel/potential_yield_county_year.csv.gz", index=False, float_format="%.2f")
pd.concat(suits).pivot_table(index=["id", "version", "state"], columns="crop", values="suit_bu_ac").add_prefix("suit_").reset_index() \
    .to_csv("data/gaez/panel/suitability_county.csv", index=False, float_format="%.2f")
print("weather:", wfile, WEATHER_BY_CROP, DROUGHT)
