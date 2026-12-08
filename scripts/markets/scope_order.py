"""Scope before thickness: reorder the market_local index so the queue first builds a THIN panel over the whole
1870-1922 span for the focus state(s), then thickens it.

The queue hands out market_local issues in index order (scripts/queue.py source_candidates; the paper-decade screen
and the monthly sample decide WHICH issues are read, the order decides WHEN). Until now the order was every first-group
screen sample, then everything else by date, so 1870s issues were read long before any 1900s issue. This script
moves the focus state's issues to the front, in layers:

  layer 0  paper-decade screen samples (decide which decades are read at all)
  layer 1  one issue per paper per year: the month's issue (month_rank 0) of October, else April, July, January,
           else the year's earliest month in the index
  layer 2  quarterly: the rest of January / April / July / October
  layer 3  monthly: every other month's issue
  layer 9  issues never read (outside the monthly sample)

A month's fall-back issues (month_rank 1, 2) sit right after its month_rank-0 issue, in the same layer; the queue reads
them only when the earlier ones had no local report. Within a layer issues go in date order. Issues of other states
keep their previous relative order, after the focus state's. Adds a column `layer` (empty outside the focus).

  python3 scripts/markets/scope_order.py --states Ohio [--wt ~/.newspaper-queue]      (idempotent)

Run month_sample.py first (it sets month_rank); run this again after rebuilding the index or the monthly sample.
"""
import argparse, collections, gzip, json, os
from pathlib import Path

QUARTER = (10, 4, 7, 1)     # the yearly issue is taken from the first of these months the paper has


def layers(rows, focus_idx):
    """{row index: layer} for the focus rows."""
    by_year = collections.defaultdict(dict)          # (lccn, year) -> {month: row index of month_rank 0}
    for i in focus_idx:
        r = rows[i]
        if r.get("month_rank") == "0":
            by_year[(r["lccn"], r["date"][:4])][int(r["date"][5:7])] = i
    lay = {}
    for ms in by_year.values():
        y1 = next((m for m in QUARTER if m in ms), min(ms))
        for m, i in ms.items():
            lay[i] = 1 if m == y1 else (2 if m in QUARTER else 3)
    month_layer = {(rows[i]["lccn"], rows[i]["dateed"][:6]): L for i, L in lay.items()}
    for i in focus_idx:
        r = rows[i]
        if r.get("screen") == "1":
            lay[i] = 0
        elif r.get("month_rank") in ("1", "2"):
            lay[i] = month_layer.get((r["lccn"], r["dateed"][:6]), 3)
        elif i not in lay:
            lay[i] = 9
    return lay


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", required=True, help='focus state(s), comma-separated, e.g. "Ohio"')
    ap.add_argument("--wt", default=os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
    a = ap.parse_args()
    wt = Path(a.wt)
    focus = [s.strip() for s in a.states.split(",") if s.strip()]
    src_f = wt / "tasks/sources/markets_local.json"
    src = json.loads(src_f.read_text())
    titles = json.loads((wt / src["titles"]).read_text())
    state = {k: (v or {}).get("state", "") for k, v in titles.items()}
    idx = wt / src["index"]
    with gzip.open(idx, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, l.rstrip("\n").split("\t"))) for l in fh]
    if "month_rank" not in hdr:
        raise SystemExit("index has no month_rank column: run scripts/markets/month_sample.py first")
    focus_idx = [i for i, r in enumerate(rows) if state.get(r["lccn"]) in focus]
    lay = layers(rows, focus_idx)
    # a month's rank-0 row and its fall-backs stay together, ordered by the rank-0 row's date
    anchor = {}
    for i in focus_idx:
        r = rows[i]
        if r.get("month_rank") == "0" and r.get("screen") != "1":
            anchor[(r["lccn"], r["dateed"][:6])] = r["dateed"]
    def key(i):
        r = rows[i]
        grp = anchor.get((r["lccn"], r["dateed"][:6]), r["dateed"]) if lay[i] in (1, 2, 3) else r["dateed"]
        return (lay[i], grp, r["lccn"], r.get("month_rank") or "9", r["dateed"])
    order = sorted(focus_idx, key=key)
    fset = set(focus_idx)
    order += [i for i in range(len(rows)) if i not in fset]
    for i, r in enumerate(rows):
        r["layer"] = str(lay[i]) if i in lay else ""
    cols = [h for h in hdr if h != "layer"] + ["layer"]
    tmp = idx.with_suffix(".tmp.gz")
    with gzip.open(tmp, "wt") as fh:
        fh.write("\t".join(cols) + "\n")
        for i in order:
            fh.write("\t".join(rows[i].get(c, "") for c in cols) + "\n")
    os.replace(tmp, idx)
    n = collections.Counter(lay.values())
    src["focus"] = {"states": focus, "script": "scripts/markets/scope_order.py",
                    "layers": {"0": "screen samples", "1": "one issue per paper-year (Oct, else Apr, Jul, Jan)",
                               "2": "quarterly (Jan/Apr/Jul/Oct)", "3": "monthly", "9": "not read"},
                    "n_by_layer": {str(k): n[k] for k in sorted(n)}}
    src["description"] = src["description"].split(" Order: ")[0] + (
        f" Order: {', '.join(focus)} first, scope before thickness (screen samples, then one issue per paper-year, "
        "quarterly, monthly; scripts/markets/scope_order.py), then everything else as before.")
    src_f.write_text(json.dumps(src, indent=1) + "\n")
    print(f"{len(focus_idx):,} {'/'.join(focus)} issues moved to the front; by layer {dict(sorted(n.items()))}; "
          f"{len(rows) - len(focus_idx):,} others keep their order")


if __name__ == "__main__":
    main()
