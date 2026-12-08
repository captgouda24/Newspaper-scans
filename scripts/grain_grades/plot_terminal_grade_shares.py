"""Share of rail arrivals graded No. 2 or better, Chicago, by grain and year.

Reads data/grain_grades/terminal_grades.csv (rail_in_cars* tables, cars) and writes
output/caps_downgrading/fig_terminal_grade_shares.png and
data/grain_grades/terminal_grade_shares.csv.
"""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
df = pd.read_csv(ROOT / "data/grain_grades/terminal_grades.csv")
d = df[df.table.str.startswith("rail_in_cars") & ~df.table.str.endswith("_note") & (df.unit == "cars")]
d = d[d.grain.isin(["wheat", "corn", "oats", "rye", "barley"])]
d = d.assign(top=d.value.where(d.grade_rank <= 2, 0))
g = d.groupby(["market", "grain", "year"]).agg(cars=("value", "sum"), cars_no2_or_better=("top", "sum")).reset_index()
g["share_no2_or_better"] = g.cars_no2_or_better / g.cars
g.to_csv(ROOT / "data/grain_grades/terminal_grade_shares.csv", index=False, float_format="%.4f")

LAWS = [(1871, "IL inspection law"), (1877, "Munn v. Illinois"), (1885, "MN 1885"),
        (1891, "ND 1891"), (1895, "MN 1895"), (1916, "U.S. Grain Standards Act")]
RULES = [1880.6, 1884.9, 1917.5]  # Chicago grade-schedule changes (barley Aug 1880; Dec 1884; federal wheat grades Jul/Aug 1917)
INK, INK2, GRID, LINE = "#191919", "#666666", "#e6e6e6", "#257de0"
grains = ["wheat", "corn", "oats", "rye", "barley"]
fig, axes = plt.subplots(len(grains), 1, figsize=(10, 11), sharex=True)
for ax, gr in zip(axes, grains):
    s = g[(g.grain == gr) & (g.market == "Chicago")].sort_values("year")
    s = s.set_index("year").reindex(range(1871, 1923))
    for x, _ in LAWS:
        ax.axvline(x, color=INK2, lw=0.8, ls="--", zorder=1)
    for x in RULES:
        ax.axvline(x, color=INK2, lw=0.8, ls=":", zorder=1)
    ax.plot(s.index, 100 * s.share_no2_or_better, color=LINE, lw=2, zorder=3)
    ax.scatter(s.index, 100 * s.share_no2_or_better, s=12, color=LINE, zorder=4, edgecolor="white", linewidth=0.8)
    ax.set_ylim(0, 100)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    for sp in ["left", "bottom"]:
        ax.spines[sp].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.set_ylabel("%", color=INK2, fontsize=9, rotation=0, labelpad=10)
    ax.text(0.005, 0.97, gr.capitalize(), transform=ax.transAxes, va="top", ha="left",
            fontsize=11, color=INK, fontweight="bold")
for x, lab in LAWS:
    axes[0].text(x + 0.3, 102, lab, rotation=0, fontsize=7.5, color=INK2, va="bottom", ha="left")
axes[-1].set_xlim(1870, 1923)
axes[-1].set_xlabel("Year", color=INK2, fontsize=9)
fig.suptitle("Chicago: share of rail cars inspected on arrival graded No. 2 or better, 1878-1922",
             fontsize=12, color=INK, x=0.01, ha="left", y=0.995)
fig.text(0.01, 0.005,
         "Source: CBOT Annual Reports (Illinois State Grain Inspection Dept. tables), data/grain_grades/terminal_grades.csv. "
         "No by-grade tables found for 1871-1877.\n"
         "Dashed: law dates (IL 1871, Munn 1877, MN 1885/1895, ND 1891, U.S. Grain Standards Act 1916). "
         "Dotted: Chicago grade-schedule changes (Aug 1880 barley, Dec 1884 rules, 1917 federal wheat grades).\n"
         "No. 2 or better includes Extra/No. 1, Standard oats (coded 2); Minneapolis/Duluth not yet transcribed.",
         fontsize=7.5, color=INK2, va="bottom", ha="left")
fig.tight_layout(rect=(0, 0.05, 1, 0.97))
out = ROOT / "output/caps_downgrading/fig_terminal_grade_shares.png"
fig.savefig(out, dpi=150)
print(out)
print(g.pivot(index="year", columns="grain", values="share_no2_or_better").round(2).to_string())
