#!/usr/bin/env python3
"""Which towns have local price readings before AND after their first railroad (+-5 and +-10 years)?

  python3 scripts/rail_event/counts.py <prep_dir> <out_dir>

Bracket [L, U] as in rail_event.py (bracket years themselves count as neither side). "Before" = a year in
[L - k, L - 1], "after" = a year in [U + 1, U + k]. Price readings = issue x product observations of obs.parquet (nine
products, buy side, home market); also counted: read issues and read issues with a local market report.
Writes towns_before_after.csv (every town with a rail date), counts_by_state.csv, counts.md, fig_timeline.png.
"""
import sys, os, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

P, OUT = sys.argv[1:3]
os.makedirs(OUT, exist_ok=True)
obs = pd.read_parquet(f"{P}/obs.parquet")
iss = pd.read_parquet(f"{P}/issues.parquet").dropna(subset=["town_key"])
tw = pd.read_parquet(f"{P}/towns.parquet")
if os.environ.get("TIMING") == "mid":
    tw["L"] = tw["U"] = np.floor((tw.L + tw.U) / 2)
tw = tw[tw.town_key.isin(set(obs.town_key) | set(iss.town_key))].copy()


def side_counts(d, prefix, ycol="year"):
    d = d.merge(tw[["town_key", "L", "U"]], on="town_key")
    out = {}
    for k in (5, 10):
        pre = d[(d[ycol] >= d.L - k) & (d[ycol] <= d.L - 1)].groupby("town_key").size()
        post = d[(d[ycol] >= d.U + 1) & (d[ycol] <= d.U + k)].groupby("town_key").size()
        out[f"{prefix}_pre{k}"], out[f"{prefix}_post{k}"] = pre, post
    return pd.DataFrame(out)


src = pd.concat([obs[["town_key", "source"]], iss[["town_key", "source"]]]).groupby("town_key").source.agg(
    lambda v: ",".join(sorted(set(v))))
t = tw.set_index("town_key")
t["price_sources"] = obs.groupby("town_key").source.agg(lambda v: ",".join(sorted(set(v))))
t["price_years"] = obs.groupby("town_key").year.agg(lambda v: f"{v.min()}-{v.max()}")
t["n_price_obs"] = obs.groupby("town_key").size()
t["read_issue_years"] = iss.groupby("town_key").year.agg(lambda v: f"{v.min()}-{v.max()}")
for d, pfx in ((obs, "price"), (iss, "read"), (iss[iss.has_local == 1], "mkt")):
    t = t.join(side_counts(d, pfx))
t = t.fillna({c: 0 for c in t.columns if c.endswith(("pre5", "post5", "pre10", "post10"))})
for k in (5, 10):
    for pfx in ("price", "read", "mkt"):
        t[f"{pfx}_both{k}"] = (t[f"{pfx}_pre{k}"] > 0) & (t[f"{pfx}_post{k}"] > 0)
t["bracket"] = t.L.map(lambda v: "" if pd.isna(v) else str(int(v))) + "-" + t.U.map(lambda v: "" if pd.isna(v) else str(int(v)))
t = t.reset_index()
t.to_csv(f"{OUT}/towns_before_after.csv", index=False)
has = t.L.notna()
g = t.groupby("state").agg(towns=("town_key", "size"), with_rail_date=("L", lambda v: v.notna().sum()),
                           price_both5=("price_both5", "sum"), price_both10=("price_both10", "sum"),
                           mkt_both10=("mkt_both10", "sum"), read_both10=("read_both10", "sum")).reset_index()
g = g[(g.price_both10 > 0) | (g.read_both10 > 0)].sort_values("price_both10", ascending=False)
tot = g.sum(numeric_only=True)
tot["state"] = "total"
g = pd.concat([g, tot.to_frame().T])
g.to_csv(f"{OUT}/counts_by_state.csv", index=False)

L = ["# Towns with local price readings before and after their first railroad", "",
     "Bracket [L, U] = Atack first-rail bracket within 2 km (or a hand-read Wikipedia year, L = U); bracket years "
     "count as neither side. Before = year in [L-k, L-1]; after = year in [U+1, U+k]. 'price' = issue x product price "
     "observations (9 products, buy side, home market); 'mkt' = read issues with a local market report; "
     "'read' = any read issue.", "",
     f"Towns with any read issue or price: {len(t)}; with a first-rail date by 1920: {int(has.sum())}.", "",
     "| state | towns | with rail date | price both sides +-5 | price both sides +-10 | market report both sides +-10 | read issues both sides +-10 |",
     "|---|---|---|---|---|---|---|"]
for _, r in g.iterrows():
    L.append(f"| {r.state} | {int(r.towns)} | {int(r.with_rail_date)} | {int(r.price_both5)} | {int(r.price_both10)} | "
             f"{int(r.mkt_both10)} | {int(r.read_both10)} |")
L += ["", "## Towns with prices on both sides within +-10 years", "",
      "| town | state | rail bracket | date source | price sources | price years | obs before (+-10) | obs after (+-10) | both +-5 |",
      "|---|---|---|---|---|---|---|---|---|"]
for _, r in t[t.price_both10].sort_values(["state", "L"]).iterrows():
    L.append(f"| {r.town} | {r.state} | {r.bracket} | {r.date_source} | {r.price_sources} | {r.price_years} | "
             f"{int(r.price_pre10)} | {int(r.price_post10)} | {'yes' if r.price_both5 else ''} |")
open(f"{OUT}/counts.md", "w").write("\n".join(L) + "\n")
print("\n".join(L[:20]))

# timeline: switchers (price both sides +-10)
s = t[t.price_both10].sort_values("L").reset_index(drop=True)
fig, ax = plt.subplots(figsize=(8, max(3, 0.16 * len(s) + 1)))
for i, r in s.iterrows():
    yrs = obs.loc[obs.town_key == r.town_key, "year"].value_counts()
    ax.scatter(yrs.index, [i] * len(yrs), s=np.clip(yrs.values, 2, 40), color="#257de0", alpha=0.7, lw=0)
    ax.plot([r.L, r.U], [i, i], color="#f47230", lw=3, solid_capstyle="butt")
ax.set_yticks(range(len(s)))
ax.set_yticklabels([f"{a}, {b}" for a, b in zip(s.town, s.state)], fontsize=5.5)
ax.set_xlim(1868, 1923)
ax.grid(axis="x", color="#e6e6e6", lw=0.6)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
ax.set_title(f"{len(s)} towns with local prices within 10 years before and after the first railroad\n"
             "blue: years with price readings (size = observations); orange: rail-arrival bracket", fontsize=8, loc="left")
fig.tight_layout()
fig.savefig(f"{OUT}/fig_timeline.png", dpi=150)
plt.close(fig)
