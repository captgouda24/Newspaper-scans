"""Figures for notes/analysis/rail_distance.md.
Usage: python scripts/rail/rail_distance_figs.py <panel_dir> <results.csv> <fig_dir>"""
import sys, os, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

pdir, res_csv, fdir = sys.argv[1:4]; os.makedirs(fdir, exist_ok=True)
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True})
NC = {"Ohio", "Indiana", "Illinois", "Michigan", "Wisconsin", "Minnesota", "Iowa", "Missouri", "North Dakota",
      "South Dakota", "Nebraska", "Kansas"}
NAMES = {"wheat": "Wheat ($/bu)", "corn": "Corn ($/bu)", "oats": "Oats ($/bu, 1890-)", "hogs_live": "Hogs ($/cwt)",
         "cattle": "Cattle ($/cwt)", "butter": "Butter (vs NY, 1890-1916)", "eggs": "Eggs (vs NY, 1890-1913)",
         "potatoes": "Potatoes ($/bu, 1890-)"}

d = pd.read_parquet(f"{pdir}/panel_buy.parquet")
d = d[d.paper_state.isin(NC) & np.isfinite(d.rail_mi_chicago) & d.gap.notna()].copy()
d["west"] = d.paper_lon < -87.63
# gap net of product x calendar-month means (seasonality), re-centred on the product mean
d["pcm"] = d["product"] + d.ym.str[5:]
d["g"] = d.gap - d.groupby("pcm").gap.transform("mean") + d.groupby("product").gap.transform("mean")

fig, axs = plt.subplots(2, 4, figsize=(11, 5.6), sharex=True)
for ax, pr in zip(axs.flat, NAMES):
    for west, col, lab in [(True, BLUE, "Towns west of Chicago"), (False, ORANGE, "Towns east of Chicago")]:
        s = d[(d["product"] == pr) & (d.west == west)]
        if len(s) < 100: continue
        s = s.assign(bin=pd.qcut(s.rail_mi_chicago, 15, duplicates="drop"))
        b = s.groupby("bin", observed=True).agg(x=("rail_mi_chicago", "mean"), y=("g", "mean"))
        ax.scatter(b.x, b.y, s=22, color=col, edgecolor="white", linewidth=1.0, zorder=3, label=lab)
        cf = np.polyfit(s.rail_mi_chicago, s.g, 1)
        xs = np.linspace(s.rail_mi_chicago.min(), s.rail_mi_chicago.max(), 10)
        ax.plot(xs, np.polyval(cf, xs), color=col, linewidth=2)
        if west:
            ax.text(0.97, 0.95, f"west: {100*cf[0]*100:+.1f}% / 100 mi", transform=ax.transAxes, ha="right",
                    va="top", color=INK2, fontsize=8)
    ax.set_title(NAMES[pr], fontsize=9, color=INK, loc="left")
    ax.axhline(0, color=INK2, linewidth=0.8)
fig.supxlabel("Rail miles to Chicago (Atack lines open that year)", fontsize=9, color=INK)
for ax in axs[:, 0]: ax.set_ylabel("log(local / Chicago or NY)")
h, l = axs[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="upper left", ncol=2, frameon=False, bbox_to_anchor=(0.005, 0.955), fontsize=8)
fig.suptitle("Farm-gate buying price relative to Chicago (butter, eggs: New York) wholesale, by rail distance "
             "(15 quantile bins of town-months, North Central states)", x=0.01, ha="left", fontsize=10, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.92))
fig.savefig(f"{fdir}/fig_binscatter_gap_rail.png", dpi=150); plt.close(fig)

# gradient by decade
r = pd.read_csv(res_csv)
r = r[(r["sample"] == "buy:west_nc") & r.spec.str.startswith("a_lin_dec") & r["product"].isin(["export", "local"])]
r["decade"] = r.spec.str[-4:].astype(int)
fig, ax = plt.subplots(figsize=(6.4, 3.8))
for grp, col, off, lab in [("export", BLUE, -1.2, "Export goods (wheat, corn, oats, hogs, cattle)"),
                           ("local", ORANGE, 1.2, "Local goods (butter, eggs, potatoes)")]:
    s = r[r["product"] == grp].sort_values("decade")
    ax.errorbar(s.decade + 5 + off, 100 * s.coef, yerr=196 * s.se, fmt="o-", color=col, linewidth=2, markersize=6,
                capsize=0, elinewidth=1.2, label=lab, markeredgecolor="white")
ax.axhline(0, color=INK2, linewidth=0.8)
ax.set_xticks([1875, 1885, 1895, 1905, 1915]); ax.set_xticklabels(["1870s", "1880s", "1890s", "1900s", "1910-22"])
ax.set_ylabel("% change in local price per 100 rail miles")
ax.set_title("Rail-distance gradient by decade, towns west of Chicago (95% CI, county clusters)", fontsize=9,
             loc="left", color=INK)
ax.legend(frameon=False, fontsize=8, loc="lower right")
fig.tight_layout(); fig.savefig(f"{fdir}/fig_gradient_by_decade.png", dpi=150); plt.close(fig)

# rail vs straight-line distance (one point per town, 1900 network)
t = d[d.year.between(1895, 1905)].groupby("town").agg(r=("rail_mi_chicago", "median"),
                                                       c=("crow_mi_chicago", "median"), w=("west", "first"))
fig, ax = plt.subplots(figsize=(4.8, 4.2))
for west, col, lab in [(True, BLUE, "West of Chicago"), (False, ORANGE, "East of Chicago")]:
    s = t[t.w == west]
    ax.scatter(s.c, s.r, s=14, color=col, edgecolor="white", linewidth=0.8, label=lab)
mx = t.r.max(); ax.plot([0, mx], [0, mx], color=INK2, linewidth=0.8)
ax.set_xlabel("Straight-line miles to Chicago"); ax.set_ylabel("Rail miles to Chicago (c. 1900)")
ax.set_title("Rail vs straight-line distance, price towns", fontsize=9, loc="left", color=INK)
ax.legend(frameon=False, fontsize=8)
fig.tight_layout(); fig.savefig(f"{fdir}/fig_rail_vs_crow.png", dpi=150); plt.close(fig)
print("figs done")
