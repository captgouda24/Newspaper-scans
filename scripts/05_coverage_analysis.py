"""Coverage summaries -> output/coverage/.
Inputs: data/raw/ca_titles.csv, data/raw/ca_title_5yr_issues.csv (all titles, 5-yr buckets),
data/raw/ca_title_year_issues.csv (per-year issues+pages, fetched titles), data/ref/cities_1910.csv."""
import sys, os; sys.path.insert(0, "scripts")
import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from common import *

OUT = "output/coverage"; os.makedirs(OUT, exist_ok=True)
Y0, Y1, R, MIN_ISS, DAILY = 1900, 1925, 150, 26, 250
YEARS = list(range(Y0, Y1 + 1))
t = load_titles(); c = load_cities()

# ---------- state x 5-year bucket (all titles in window) ----------
b = pd.read_csv("data/raw/ca_title_5yr_issues.csv", dtype={"lccn": str})
b = b[b.bucket_start != "total_1895_1930"].astype({"bucket_start": int})
b = b.merge(t[["lccn", "state", "english"]], on="lccn")
sb = b.groupby(["state", "bucket_start"]).agg(n_issues=("n_issues", "sum"),
        n_titles_any=("n_issues", lambda s: int((s > 0).sum())),
        n_titles_dense=("n_issues", lambda s: int((s >= 5 * MIN_ISS).sum()))).reset_index()
sb.to_csv(f"{OUT}/state_5yr_issues_titles.csv", index=False)

# ---------- state x year from title metadata (all titles; estimate) ----------
# Active years = first_issue..last_issue year; issues spread evenly over the span (issue_count / span).
m = t.dropna(subset=["fy", "ly"]).copy()
m["span"] = (m.ly - m.fy + 1).clip(lower=1); m["ipy"] = m.issue_count / m.span
rows = []
for yr in range(1895, 1931):
    a = m[(m.fy <= yr) & (m.ly >= yr)]
    for st, g in a.groupby("state"):
        rows.append(dict(state=st, year=yr, titles_active=len(g), titles_active_english=int(g.english.sum()),
                         titles_est_ge26=int((g.ipy >= MIN_ISS).sum()), issues_est=int(g.ipy.sum())))
sm = pd.DataFrame(rows); sm.to_csv(f"{OUT}/state_year_metadata_est.csv", index=False)

# ---------- per-year table ----------
y = pd.read_csv("data/raw/ca_title_year_issues.csv", dtype={"lccn": str})
import json
# titles covered by the per-year pass (candidate list; titles with no task had zero issues in the screen)
fetched = {json.loads(l)["key"].split("|")[0] for l in open("data/raw/_ckpt/yearly.jsonl")}
fetched |= set(open("data/raw/candidate_lccns.txt").read().split())
y = y.merge(t[["lccn", "state", "city", "english", "lat", "lon", "title"]], on="lccn")
full = len(fetched) >= 0.95 * b.lccn.nunique()
sy = y.groupby(["state", "year"]).agg(n_issues=("n_issues", "sum"), n_pages=("n_pages_est", "sum"),
        n_titles_any=("n_issues", lambda s: int((s > 0).sum())),
        n_titles_ge26=("n_issues", lambda s: int((s >= MIN_ISS).sum()))).reset_index()
sy.to_csv(f"{OUT}/state_year_issues_titles.csv", index=False)

def heat(df, col, xcol, fname, title):
    p = df.pivot_table(index="state", columns=xcol, values=col, aggfunc="sum").fillna(0)
    p = p.loc[p.sum(axis=1).sort_values(ascending=False).index]
    p = p[p.sum(axis=1) > 0]
    fig, ax = plt.subplots(figsize=(max(8, 0.32 * p.shape[1] + 3), 0.22 * p.shape[0] + 1.5))
    im = ax.imshow(np.log10(p.values + 1), aspect="auto", cmap="viridis")
    ax.set_yticks(range(p.shape[0])); ax.set_yticklabels(p.index, fontsize=7)
    ax.set_xticks(range(p.shape[1])); ax.set_xticklabels(p.columns, rotation=90, fontsize=7)
    cb = fig.colorbar(im, ax=ax); cb.set_label(f"log10({col} + 1)")
    ax.set_title(title, fontsize=9); fig.tight_layout(); fig.savefig(f"{OUT}/{fname}", dpi=130); plt.close(fig)

heat(sm, "issues_est", "year", "heatmap_state_year_issues_est.png", "CA digitized issues by state and year (all titles; estimated from first/last issue and issue_count)")
heat(sm, "titles_est_ge26", "year", "heatmap_state_year_titles_est.png", "CA titles active with >=26 issues/yr on average over their run, by state and year (metadata estimate)")
heat(sb, "n_titles_dense", "bucket_start", "heatmap_state_5yr_dense_titles_screened.png", "Titles with >=130 issues in 5-year bucket (screened subset of titles, exact facet counts)")
heat(sy, "n_issues", "year", "heatmap_state_year_issues.png",
     "CA digitized issues by state and year" + ("" if full else " (fetched candidate-region titles only)"))
heat(sy, "n_titles_ge26", "year", "heatmap_state_year_titles_ge26.png",
     "Titles with >=26 issues in year, by state" + ("" if full else " (fetched candidate-region titles only)"))

# ---------- centers ----------
iss = y.pivot_table(index="lccn", columns="year", values="n_issues", aggfunc="sum").reindex(columns=YEARS).fillna(0)
pg = y.pivot_table(index="lccn", columns="year", values="n_pages_est", aggfunc="sum").reindex(columns=YEARS).fillna(0)
tt = t.set_index("lccn").loc[iss.index]
dense = iss >= MIN_ISS
# A center is 'complete' if every title within 150 mi whose run overlaps 1900-1925 with >= 26
# digitized issues (metadata) was fetched per year.
tw = t[(t.fy <= Y1) & (t.ly >= Y0) & (t.issue_count >= MIN_ISS)]

def best_window(mask, minlen=15):
    """Longest window with max continuous titles; returns dict for L=26,20,15 best start & count."""
    out = {}
    for L in (26, 20, 15):
        best = (0, None)
        for s0 in range(Y0, Y1 - L + 2):
            n = int(mask[list(range(s0, s0 + L))].all(axis=1).sum())
            if n > best[0]: best = (n, s0)
        out[L] = best
    return out

rows, yrows = [], []
for _, r in c.iterrows():
    dall = haversine_mi(r.lat, r.lon, tw.lat.values, tw.lon.values)
    need = set(tw.lccn[dall <= R])
    missing = need - fetched
    d = haversine_mi(r.lat, r.lon, tt.lat.values, tt.lon.values)
    own = own_city(tt.reset_index(), r)
    inr = d <= R
    ring = inr & ~own & tt.english.values
    ringx = inr & ~own & ~tt.english.values
    own_e = own & tt.english.values
    dm = dense.values
    for j, yr in enumerate(YEARS):
        yrows.append(dict(center=r.center, year=yr, ring_titles_ge26=int((ring & dm[:, j]).sum()),
            ring_nonenglish_ge26=int((ringx & dm[:, j]).sum()),
            own_titles_ge26=int((own & dm[:, j]).sum()),
            own_daily=int((own & (iss.values[:, j] >= DAILY)).sum()),
            ring_pages=int(pg.values[inr & tt.english.values, j].sum())))
    cont = ring & dm.all(axis=1)
    bw = best_window(dense[ring])
    per = (dm[ring]).sum(axis=0)
    own_daily_years = int(((iss.values[own] >= DAILY).any(axis=0)).sum()) if own.any() else 0
    rows.append(dict(center=r.center, state=r.state, pop1910_k=r.pop1910_k,
        complete=len(missing) == 0, n_missing_titles=len(missing),
        ring_continuous_1900_1925=int(cont.sum()),
        ring_continuous_1900_1922=int((ring & dm[:, :23].all(axis=1)).sum()),
        own_daily_years_1900_1922=int(((iss.values[own][:, :23] >= DAILY).any(axis=0)).sum()) if own.any() else 0,
        pages_all_english_in_radius_1900_1922=int(pg.values[inr & tt.english.values][:, :23].sum()),
        best20_n=bw[20][0], best20_start=bw[20][1], best15_n=bw[15][0], best15_start=bw[15][1],
        ring_min_per_year=int(per.min()), ring_mean_per_year=round(float(per.mean()), 1), ring_max_per_year=int(per.max()),
        ring_nonenglish_continuous=int((ringx & dm.all(axis=1)).sum()),
        own_titles_any_ge26=int((own & dm.any(axis=1)).sum()),
        own_continuous=int((own & dm.all(axis=1)).sum()),
        own_daily_years=own_daily_years,
        own_daily_titles=";".join(tt.title[own & (iss.values >= DAILY).any(axis=1)].str.slice(0, 60)),
        pages_all_english_in_radius=int(pg.values[inr & tt.english.values].sum()),
        pages_continuous_plus_own=int(pg.values[cont | (own_e & dm.any(axis=1))].sum()),
        issues_all_english_in_radius=int(iss.values[inr & tt.english.values].sum()),
        states_dense=";".join(sorted(set(tt.state[(ring) & dm.any(axis=1)]))),
        states_continuous=";".join(f"{k}:{v}" for k, v in tt.state[cont].value_counts().items())))
S = pd.DataFrame(rows).sort_values(["complete", "ring_continuous_1900_1925", "ring_min_per_year"], ascending=False)
S.to_csv(f"{OUT}/center_summary.csv", index=False)
Yt = pd.DataFrame(yrows); Yt.to_csv(f"{OUT}/center_year_titles.csv", index=False)
wide = Yt[Yt.center.isin(S[S.complete].center)].pivot(index="center", columns="year", values="ring_titles_ge26")
wide = wide.loc[[x for x in S.center if x in wide.index]]
wide.to_csv(f"{OUT}/center_year_ring_titles_wide.csv")
print(S.head(15).drop(columns=["own_daily_titles", "states_continuous"]).to_string())

# ---------- per-region title lists for top centers ----------
top = [x for x in S[S.complete & (S.own_daily_years > 0)].center][:5]
top += [x for x in ["Wilmington, Delaware", "Richmond, Virginia", "Charlotte, North Carolina", "Harrisburg, Pennsylvania"] if x not in top]
for name in top:
    r = c[c.center == name].iloc[0]
    d = haversine_mi(r.lat, r.lon, tt.lat.values, tt.lon.values)
    own = own_city(tt.reset_index(), r)
    m = d <= R
    L = tt[m][["title", "state", "city", "language"]].copy()
    L["dist_mi"] = d[m].round(0); L["own_city"] = own[m]
    L["years_ge26"] = dense.values[m].sum(axis=1); L["continuous"] = dense.values[m].all(axis=1)
    L["issues_1900_1925"] = iss.values[m].sum(axis=1).astype(int); L["pages_1900_1925"] = pg.values[m].sum(axis=1).astype(int)
    L["pages_per_issue"] = (L.pages_1900_1925 / L.issues_1900_1925.replace(0, np.nan)).round(1)
    L = L[L.issues_1900_1925 > 0].sort_values(["own_city", "continuous", "years_ge26"], ascending=False)
    L.to_csv(f"{OUT}/region_titles_{name.split(',')[0].replace(' ', '_').replace('.', '')}_{r.state.replace(' ', '_')}.csv")
print("top:", top)
