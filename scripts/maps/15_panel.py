"""Yearly town-pair panel 1900-1925 from data/maps/edges_observed.csv.
Rules (every filled cell is flagged in `basis`):
- An edge (pair, mode) observed in year t exists from t on; years after the last observation carry it forward.
- Before the first observation it is 'unobserved' (exists = NA), except steam rail, where Atack benchmarks
  give full coverage: absent if not in the latest benchmark <= year (benchmarks 1898, 1903, 1911).
- Road surface for year y = surface of the latest observation <= y (carried forward); if the only
  observations are later than y, surface is NA. Observations after 1925 (Clason 1926) are used only for
  existence of roads seen in an earlier source, and are kept in a separate column `surface_1926`.
- A map dated 1926 is used as the 1925 observation (maps lag the ground by about a year); such cells say
  'from 1926 map' in `basis`.
- distance_mi = median of printed/network distances over all observations of the pair and mode.
Usage: python scripts/maps/15_panel.py data/maps/edges_observed.csv data/maps/panel_edges.csv"""
import sys, numpy as np, pandas as pd
E = pd.read_csv(sys.argv[1]).dropna(subset=["gnis_a", "gnis_b"])
E = E[E.check_flag.fillna("") != "not_adjacent_via_other_route"]
E[["gnis_a", "gnis_b"]] = E[["gnis_a", "gnis_b"]].astype(int)
sw = E.gnis_a > E.gnis_b
E.loc[sw, ["gnis_a", "gnis_b", "town_a", "town_b"]] = E.loc[sw, ["gnis_b", "gnis_a", "town_b", "town_a"]].values
E = E[E.gnis_a != E.gnis_b]
E["obs_year"] = E.year; E.loc[E.year == 1926, "year"] = 1925
YEARS = range(1900, 1926); rows = []
bench = sorted(E[E.source.str.startswith("Atack")].year.unique())
for (a, b, mode), g in E.groupby(["gnis_a", "gnis_b", "mode"]):
    g = g.sort_values("year"); obs_years = sorted(g.year.unique())
    dist = g.distance_mi.median(); ta, tb = g.town_a.iloc[0], g.town_b.iloc[0]
    s1926 = g[g.obs_year > 1925].surface.dropna()
    for y in YEARS:
        prior = g[g.year <= y]
        if mode == "steam_railroad":
            bprior = [t for t in bench if t <= y]
            inb = bool(bprior) and (g[(g.source.str.startswith("Atack")) & (g.year == bprior[-1])].shape[0] > 0)
            other = prior[~prior.source.str.startswith("Atack")]
            exists = 1 if (inb or len(other)) else 0
            basis = (f"Atack benchmark {bprior[-1]}" if bprior else "no benchmark") + ("; map obs" if len(other) else "")
            surf = None
        else:
            if len(prior):
                exists = 1; last = prior.iloc[-1]
                basis = ("observed" if last.year == y else f"carried forward from {int(last.year)}") + (" (from 1926 map)" if last.obs_year == 1926 else "")
                sp = prior.surface.dropna(); surf = sp.iloc[-1] if len(sp) else None
            elif mode == "road" and len(g[g.year > 1925]) and len(g[g.year <= 1925]) == 0:
                exists, basis, surf = np.nan, "unobserved (only post-1925 map)", None
            else:
                exists, basis, surf = np.nan, "unobserved", None
        rows.append(dict(year=y, gnis_a=a, gnis_b=b, town_a=ta, town_b=tb, mode=mode, exists=exists, surface=surf,
                         distance_mi=round(dist, 2) if pd.notna(dist) else None, basis=basis,
                         n_sources=g.source.nunique(), surface_1926=s1926.iloc[-1] if len(s1926) else None,
                         sources="; ".join(sorted(set(g.source_ref.astype(str)))[:6])))
P = pd.DataFrame(rows); P.to_csv(sys.argv[2], index=False, compression="gzip" if sys.argv[2].endswith(".gz") else None)
print(len(P), "rows;", P.groupby("mode")[["gnis_a"]].size().div(len(YEARS)).astype(int).to_dict(), "pairs per mode")
print(P[P.year.isin([1900, 1910, 1915, 1920, 1925])].groupby(["year", "mode"]).exists.agg(lambda s: f"{int(np.nansum(s))} exist / {s.isna().sum()} NA").unstack())
