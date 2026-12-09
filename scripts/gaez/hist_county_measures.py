"""Move modern-county measures onto historical county-years (area-weighted, AHCB versions).

Outputs:
  data/gaez/panel/county_soil.csv          id, version, nccpi, nccpi_corn, nccpi_smallgrain, nccpi_soy, nccpi_cover
  data/gaez/panel/county_year_weather.csv.gz  year, id, version, growing-season (Apr-Sep) and annual nClimDiv weather
    gs_pcpn (in, Apr-Sep total), gs_tmax/gs_tmin/gs_tmpc (F, Apr-Sep mean), jja_pdsi (Jun-Aug mean),
    jul_pdsi, ann_pcpn, gdd_approx (Apr-Sep sum over months of days*max(0, tmpc-50F)), 1895-1920
Usage: python3 scripts/gaez/hist_county_measures.py
"""
import os
import pandas as pd, numpy as np

xw = pd.read_csv("data/gaez/counties/xwalk_modern_hist.csv", dtype={"modern_fips": str})
cy = pd.read_csv("data/gaez/counties/county_year.csv", dtype={"fips": str})
os.makedirs("data/gaez/panel", exist_ok=True)

def to_hist(df, keycols, valcols):
    """df keyed by modern_fips (+ keycols); returns area-weighted means per (id, version, keycols)."""
    m = xw.merge(df, on="modern_fips")
    out = []
    for v in valcols:
        t = m[m[v].notna()]
        g = t.assign(w=t.share_of_hist, wx=t.share_of_hist * t[v]).groupby(["id", "version"] + keycols)[["w", "wx"]].sum()
        out.append((g.wx / g.w).rename(v))
    cover = m.groupby(["id", "version"] + keycols).share_of_hist.sum().rename("cover")
    return pd.concat(out + [cover], axis=1).reset_index()

# --- soils (SSURGO survey area symbol -> FIPS; MO189/MI600/MI614 combined areas, MI606 Isle Royale)
s = pd.read_csv("data/gaez/soils/county_nccpi_sda_modern.csv")
SF = {"KS": "20", "NE": "31", "IA": "19", "OH": "39", "MI": "26", "MO": "29"}
rule = {"NCCPI - National Commodity Crop Productivity Index (Ver 3.0)": "nccpi", "NCCPI - NCCPI Corn Submodel (I)": "nccpi_corn",
        "NCCPI - NCCPI Small Grains Submodel (II)": "nccpi_smallgrain", "NCCPI - NCCPI Soybeans Submodel (I)": "nccpi_soy"}
s = s[s.rulename.isin(rule)].assign(v=lambda d: d.rulename.map(rule))
s = s.pivot_table(index="areasymbol", columns="v", values="wmean").reset_index()
s["modern_fips"] = s.areasymbol.str[:2].map(SF) + s.areasymbol.str[2:]
extra = {"MO189": ["29510"], "MI600": ["26085", "26165"], "MI614": ["26019", "26101"]}  # combined survey areas
for a, fl in extra.items():
    r = s[s.areasymbol == a]
    for f in fl:
        s = pd.concat([s, r.assign(modern_fips=f)])
soil = to_hist(s, [], list(rule.values())).rename(columns={"cover": "nccpi_cover"})
soil.to_csv("data/gaez/panel/county_soil.csv", index=False, float_format="%.4f")
print("soil:", len(soil), "versions; low cover:", (soil.nccpi_cover < 0.9).sum())

# --- weather (nClimDiv, 1895-1920)
w = pd.read_csv("data/gaez/weather/nclimdiv_county_1895_1920.csv.gz", dtype={"fips": str})
w = w.rename(columns={"fips": "modern_fips"})
days = {4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30}
gs = w[w.month.between(4, 9)].copy()
gs["gdd"] = gs.month.map(days) * np.maximum(0, gs.tmpc - 50)
agg = gs.groupby(["modern_fips", "year"]).agg(gs_pcpn=("pcpn", "sum"), gs_tmax=("tmax", "mean"), gs_tmin=("tmin", "mean"),
                                            gs_tmpc=("tmpc", "mean"), gdd_approx=("gdd", "sum"))
agg["jja_pdsi"] = w[w.month.between(6, 8)].groupby(["modern_fips", "year"]).pdsi.mean()
agg["jul_pdsi"] = w[w.month == 7].set_index(["modern_fips", "year"]).pdsi
agg["ann_pcpn"] = w.groupby(["modern_fips", "year"]).pcpn.sum()
agg = agg.reset_index()
vals = [c for c in agg.columns if c not in ("modern_fips", "year")]
wh = to_hist(agg, ["year"], vals)
# keep only the county version alive in that year
wh = wh.merge(cy[["year", "id", "version"]], on=["year", "id", "version"])
wh.to_csv("data/gaez/panel/county_year_weather.csv.gz", index=False, float_format="%.3f")
print("weather:", wh.shape, wh.year.min(), wh.year.max())
