"""Year x volume coverage of the Automobile Blue Book, and the by-hand list.

Usage (repo root): python3 output/bluebook_audit/code/06_coverage.py [--queue-done FILE]
  FILE: the queue branch's done/ (and claims/) names, e.g. from a blobless clone of queue-state:
  git ls-tree -r --name-only <queue-state commit> | grep -E '^(done|claims)/BB_' > FILE
  Done tasks there count as read alongside data/maps/bluebook_audit/readings.csv (which lags the queue).
Inputs: data/maps/bluebook_volumes_census.csv (every volume published, agent census), data/maps/bluebook_copies.csv
(every digitized copy found), data/maps/bluebook_shards.csv and bluebook_shards_append.csv (queued), data/maps/bluebook_audit/readings.csv (read),
data/maps/bluebook_new_volumes.csv if present (newly staged open copies: their PDFs are on HF at hf_path),
data/maps/bluebook_exclude.csv (volumes staged but not to be queued, and why).
Status of a volume, best first: read (first readings done) > queued > staged on HF (PDF on the HF dataset, not yet
queued; best_copy gives the path) > open download (downloadable, not staged) > by hand (HathiTrust full view / Google
Books only) > search only > not found.
Also writes data/maps/bluebook_other_coverage.csv: the same status for every other-series route book that is queued
or staged (Goodrich, Scarborough, Photo-Auto, White, Red Book, King's, regional guides).
By-hand ranking: the number of (state, year) cells the volume would add that no read/queued/open volume covers,
plus half a point for each such state also uncovered in the year before and after (a longer gap)."""
import os, re, sys
import pandas as pd

M = "data/maps"
C = pd.read_csv(f"{M}/bluebook_volumes_census.csv")
C = C[C.series.str.contains("Blue Book")].copy()
K = pd.read_csv(f"{M}/bluebook_copies.csv")
K = K[K.series.str.contains("Blue Book", na=False)].copy()
SHARDS = [f"{M}/bluebook_shards.csv"] + ([f"{M}/bluebook_shards_append.csv"]   # appended to the live queue
                                       if os.path.exists(f"{M}/bluebook_shards_append.csv") else [])
S = pd.concat([pd.read_csv(f) for f in SHARDS], ignore_index=True)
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
DONE = set(R.base_id)
if "--queue-done" in sys.argv:
    for ln in open(sys.argv[sys.argv.index("--queue-done") + 1], encoding="utf-8"):
        ln = ln.strip()
        if ln.startswith("done/") and ln.endswith(".json") and not ln.endswith("_R.json"):
            DONE.add(ln[5:-5])
q = S.groupby(["year", "v"]).agg(ids=("archive_id", lambda x: ";".join(sorted(set(x)))), tasks=("task_id", "size"))
done = S[S.task_id.isin(DONE)].groupby(["year", "v"]).task_id.size()
staged = pd.read_csv(f"{M}/bluebook_new_volumes.csv", dtype=str) if os.path.exists(f"{M}/bluebook_new_volumes.csv") \
    else pd.DataFrame(columns=["series", "year", "volume", "identifier", "hf_path"])
EX = pd.read_csv(f"{M}/bluebook_exclude.csv", dtype=str).fillna("") if os.path.exists(f"{M}/bluebook_exclude.csv") \
    else pd.DataFrame(columns=["archive_id", "leaves", "reason"])
ex_vol = {r.archive_id: r.reason for r in EX.itertuples() if not r.leaves}
ex_part = {r.archive_id: r.reason for r in EX.itertuples() if r.leaves}
staged["v"] = staged.volume.map(vnorm)
staged["yr"] = staged.year.astype(int)
SB = staged[staged.series == "Automobile Blue Book"]


def staged_note(i):
    if i in ex_vol:
        return f"{i}: not queued ({ex_vol[i]})"
    if i in ex_part:
        return f"{i}: some leaves left out ({ex_part[i]})"
    return ""


rank = {"read": 0, "queued": 1, "staged on HF": 2, "open download": 3, "by hand": 4, "search only": 5, "not found": 6}
rows = []
for r in C.itertuples():
    key = (r.year, r.v)
    cps = K[(K.year == r.year) & (K.v == r.v)]
    status, best, note = "not found", "", ""
    sb = SB[(SB.yr == r.year) & (SB.v == r.v)]
    if len(sb):
        note = "; ".join(x for x in map(staged_note, sb.identifier) if x)
    if key in q.index:
        t = int(q.loc[key, "tasks"]); d = int(done.get(key, 0))
        status = "read" if d >= 0.9 * t else "queued"
        best = q.loc[key, "ids"] + f" ({d}/{t} tasks read)"
    else:
        op = cps[cps.access == "open download"]
        hv = cps[cps.access.str.startswith("full view")]
        so = cps[cps.access == "search only"]
        if len(sb):
            status, best = "staged on HF", ";".join("HF:" + sb.hf_path)
        elif len(op):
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
                     google_books=";".join(cps[cps.host == "Google Books"].identifier.astype(str)), note=note))
V = pd.DataFrame(rows).sort_values(["year", "volume"])

# (state, year) cells covered by read / queued / open volumes
cov = set()
for r in V[V.status.isin(["read", "queued", "staged on HF", "open download"])].itertuples():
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

# other series: the route books queued (Goodrich) or staged on HF (bluebook_new_volumes.csv)
S_all = pd.concat([pd.read_csv(f) for f in SHARDS], ignore_index=True)
O = []
for a, g in S_all[~S_all.series.str.contains("Blue Book")].groupby("archive_id"):
    t, d = len(g), int(g.task_id.isin(DONE).sum())
    O.append(dict(series=g.series.iloc[0], year=int(g.year.iloc[0]), volume="", identifier=a,
                  status="read" if d >= 0.9 * t else "queued", where=f"{d}/{t} tasks read", note=""))
for r in staged[(staged.series != "Automobile Blue Book") & ~staged.identifier.isin(S_all.archive_id)].itertuples():
    O.append(dict(series=r.series, year=r.yr, volume=r.volume if isinstance(r.volume, str) else "",
                  identifier=r.identifier, status="staged on HF", where="HF:" + r.hf_path, note=staged_note(r.identifier)))
pd.DataFrame(O).sort_values(["year", "series", "identifier"]).to_csv(f"{M}/bluebook_other_coverage.csv", index=False)

H = V[V.status == "by hand"].sort_values(["gap_score", "year"], ascending=[False, True])
H[["year", "volume", "territory", "states", "gap_score", "hathitrust", "hathitrust_url", "google_books",
   "census_confidence"]].to_csv(f"{M}/bluebook_by_hand.csv", index=False)
piv = V.pivot_table(index="year", columns="status", values="volume", aggfunc="count", fill_value=0)
piv = piv[[c for c in rank if c in piv.columns]]
print(piv.to_string()); print(V.status.value_counts().to_string())
print(H.head(15)[["year", "volume", "territory", "gap_score"]].to_string())
