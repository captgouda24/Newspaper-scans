"""Year x volume coverage of the Automobile Blue Book, and the by-hand list.

Usage (repo root): python3 output/bluebook_audit/code/06_coverage.py
Inputs: data/maps/bluebook_volumes_census.csv (every volume published, agent census), data/maps/bluebook_copies.csv
(every digitized copy found), data/maps/bluebook_shards.csv (queued), data/maps/bluebook_audit/readings.csv (read),
data/maps/bluebook_new_volumes.csv if present (newly staged open copies).
Status of a volume, best first: read (first readings done) > queued > open download (not yet queued) > by hand
(HathiTrust full view / Google Books only) > search only > not found.
By-hand ranking: the number of (state, year) cells the volume would add that no read/queued/open volume covers,
plus half a point for each such state also uncovered in the year before and after (a longer gap)."""
import os, re
import pandas as pd

M = "data/maps"
C = pd.read_csv(f"{M}/bluebook_volumes_census.csv")
C = C[C.series.str.contains("Blue Book")].copy()
K = pd.read_csv(f"{M}/bluebook_copies.csv")
K = K[K.series.str.contains("Blue Book", na=False)].copy()
S = pd.read_csv(f"{M}/bluebook_shards.csv")
S = S[S.series.str.contains("Blue Book")]          # Goodrich shards share years and volume numbers
R = pd.read_csv(f"{M}/bluebook_audit/readings.csv")


def vnorm(v):
    v = str(v).strip()
    if v in ("", "nan", "(single)", "None"):
        return "1"
    v = re.sub(r"\.0$", "", v)
    return v.upper()


C["v"] = C.volume.map(vnorm)
K["v"] = K.volume.map(vnorm)
C["year"] = C.year.astype(int)
K = K[K.year.notna()]
K["year"] = K.year.astype(int)
S["v"] = S.volume.map(vnorm)
read_ids = set(R[R.replicate == 0].archive_id)
q = S.groupby(["year", "v"]).agg(ids=("archive_id", lambda x: ";".join(sorted(set(x)))), tasks=("task_id", "size"))
done = S[S.task_id.isin(set(R.base_id))].groupby(["year", "v"]).task_id.size()
staged = pd.read_csv(f"{M}/bluebook_new_volumes.csv") if os.path.exists(f"{M}/bluebook_new_volumes.csv") else None

rank = {"read": 0, "queued": 1, "open download": 2, "by hand": 3, "search only": 4, "not found": 5}
rows = []
for r in C.itertuples():
    key = (r.year, r.v)
    cps = K[(K.year == r.year) & (K.v == r.v)]
    status, best = "not found", ""
    if key in q.index:
        t = int(q.loc[key, "tasks"]); d = int(done.get(key, 0))
        status = "read" if d >= 0.9 * t else "queued"
        best = q.loc[key, "ids"] + f" ({d}/{t} tasks read)"
    else:
        op = cps[cps.access == "open download"]
        hv = cps[cps.access.str.startswith("full view")]
        so = cps[cps.access == "search only"]
        if len(op):
            status, best = "open download", ";".join(op.host + ":" + op.identifier.astype(str))
        elif len(hv):
            status, best = "by hand", ";".join(hv.host + ":" + hv.identifier.astype(str))
        elif len(so):
            status, best = "search only", ";".join(so.identifier.astype(str))
    hand = cps[cps.access.str.startswith("full view")]
    rows.append(dict(year=r.year, volume=r.v, territory=r.territory, states=r.states if isinstance(r.states, str) else "",
                     census_confidence=r.confidence, status=status, best_copy=best, n_copies=len(cps),
                     hathitrust=";".join(hand[hand.host == "HathiTrust"].identifier.astype(str)),
                     hathitrust_url=";".join(hand[hand.host == "HathiTrust"].url.astype(str)),
                     google_books=";".join(cps[cps.host == "Google Books"].identifier.astype(str))))
V = pd.DataFrame(rows).sort_values(["year", "volume"])

# (state, year) cells covered by read / queued / open volumes
cov = set()
for r in V[V.status.isin(["read", "queued", "open download"])].itertuples():
    for s in str(r.states).split(";"):
        if s:
            cov.add((s, r.year))
score = []
for r in V.itertuples():
    if r.status not in ("by hand",):
        score.append(None); continue
    st = [s for s in str(r.states).split(";") if s]
    new = [s for s in st if (s, r.year) not in cov]
    longer = sum(0.5 for s in new if (s, r.year - 1) not in cov and (s, r.year + 1) not in cov)
    score.append(len(new) + longer)
V["gap_score"] = score
V.to_csv(f"{M}/bluebook_coverage.csv", index=False)

H = V[V.status == "by hand"].sort_values(["gap_score", "year"], ascending=[False, True])
H[["year", "volume", "territory", "states", "gap_score", "hathitrust", "hathitrust_url", "google_books",
   "census_confidence"]].to_csv(f"{M}/bluebook_by_hand.csv", index=False)
piv = V.pivot_table(index="year", columns="status", values="volume", aggfunc="count", fill_value=0)
piv = piv[[c for c in rank if c in piv.columns]]
print(piv.to_string()); print(V.status.value_counts().to_string())
print(H.head(15)[["year", "volume", "territory", "gap_score"]].to_string())
