#!/usr/bin/env python3
"""Seasonal profile of local farm-gate prices vs the Chicago/NY benchmark (new in 2026-12-13: no earlier branch has a
seasonality specification, so this is a plain descriptive add-on, not a re-run).

Per product, on the rail-distance buy panel (town x product x month median log price, scripts/rail/rail_distance_panel.py):
  local:     lp  ~ i(calendar month, ref = January) | town + year          CRV1 by county
  benchmark: lchi ~ i(calendar month, ref = January) | year                 (one series; HC1), same months as the local
                                                                            sample (benchmark-covered years only)
  gap:       gap ~ i(calendar month, ref = January) | town + year          CRV1 by county
Coefficient x 100 = % above January. Samples: all, ne, ne_ca, ne_portal.

Usage: python3 scripts/descriptive_regs/seasonality.py <prep_dir with panel_<sample>/> <out_dir>
"""
import sys, os, warnings, numpy as np, pandas as pd, pyfixest as pf, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
warnings.filterwarnings("ignore")
P, out = sys.argv[1:3]
os.makedirs(out, exist_ok=True)
PRODS = ["wheat", "corn", "oats", "hogs_live", "cattle", "butter", "eggs", "potatoes"]
R = []
for s in ["all", "ne", "ne_ca", "ne_portal"]:
    f = f"{P}/panel_{s}/panel_buy.parquet"
    if not os.path.exists(f):
        continue
    d = pd.read_parquet(f)
    d["cm"] = d.ym.str[5:7].astype(int)
    for pr in PRODS:
        x = d[d["product"] == pr]
        if len(x) < 200 or x.town.nunique() < 5:
            continue
        for y, data in [("lp", x), ("gap", x.dropna(subset=["gap"]))]:
            if len(data) < 200:
                continue
            try:
                fit = pf.feols(f"{y} ~ i(cm, ref=1) | town + year", data, vcov={"CRV1": "county"})
            except Exception as e:
                print("FAIL", s, pr, y, e); continue
            for k, v in fit.coef().items():
                R.append(dict(sample=s, product=pr, outcome=y, month=int(k.split("::")[1].rstrip("]")), coef=v,
                              se=fit.se()[k], N=fit._N, towns=data.town.nunique(), r2=fit._r2))
        b = x.dropna(subset=["lchi"]).drop_duplicates("ym")
        if len(b) > 24:
            fit = pf.feols("lchi ~ i(cm, ref=1) | year", b, vcov="hetero")
            for k, v in fit.coef().items():
                R.append(dict(sample=s, product=pr, outcome="benchmark", month=int(k.split("::")[1].rstrip("]")),
                              coef=v, se=fit.se()[k], N=fit._N, towns=0, r2=fit._r2))
res = pd.DataFrame(R)
res.to_csv(f"{out}/results.csv", index=False, float_format="%.5g")
BLUE, ORANGE, GREY, INK2, GRID = "#257de0", "#f47230", "#666666", "#666666", "#e6e6e6"
for s in res["sample"].unique():
    fig, axs = plt.subplots(2, 4, figsize=(11, 5.4), sharex=True)
    for ax, pr in zip(axs.flat, PRODS):
        for oc, col, lab in [("lp", BLUE, "local price"), ("benchmark", GREY, "Chicago/NY benchmark")]:
            r = res[(res["sample"] == s) & (res["product"] == pr) & (res.outcome == oc)].sort_values("month")
            if r.empty:
                continue
            m = np.r_[1, r.month]; e = np.r_[0, r.coef] * 100; se = np.r_[0, r.se] * 100
            ax.plot(m, e, color=col, lw=1.6, marker="o", ms=3, label=lab)
            if oc == "lp":
                ax.fill_between(m, e - 1.96 * se, e + 1.96 * se, color=col, alpha=0.15, lw=0)
        ax.axhline(0, color=INK2, lw=0.7)
        ax.set_title(pr, fontsize=9, loc="left")
        ax.set_xticks([1, 4, 7, 10]); ax.set_xticklabels(["Jan", "Apr", "Jul", "Oct"])
        ax.grid(color=GRID, lw=0.6)
        for sp in ["top", "right"]:
            ax.spines[sp].set_visible(False)
    axs[0, 0].set_ylabel("% above January"); axs[1, 0].set_ylabel("% above January")
    axs[0, 0].legend(frameon=False, fontsize=7)
    fig.suptitle(f"Seasonal profile of local buying prices (town + year FE, 95% CI by county) vs benchmark; sample {s}",
                 fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(f"{out}/fig_seasonality_{s}.png", dpi=140)
    plt.close(fig)
print("seasonality rows", len(res))
