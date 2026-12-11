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
  layer 4  (--weekly) twice a month: in each paper-month, the weekly-fill issue nearest the 1st
  layer 5  (--weekly) weekly: every other weekly-fill issue
  layer 9  issues never read (outside the monthly sample)

Weekly fill (--weekly; owner, 2026-12-09: thick data from the five focus states before anything national;
notes/weekly_thickening.md): one issue per paper per ISO week, for every week with no screen sample or month_rank-0
issue: an issue outside the monthly sample if the week has one (edition 1 first, then the weekday of the paper-month's
monthly issue or the next weekday after it, then the earliest), else the week's fall-back issue (month_rank 1 or 2),
which moves from its month's layer to the fill layer. queue.py reads a fill issue (layer 4 or 5) only once its
paper-decade is open (a local market report seen), at its place in the order: after the focus states' monthly layers,
before every other state.

National fill (--fill-others, with --weekly; owner, 2026-12-11: "I endorse just doing thicker panels for the states we
already have"): the same weekly-fill issues are drawn for every OTHER state and put at the very end of the order, after
every other state's issues (their monthly sample keeps its place and order): first all other states' layer-4
(twice-a-month) issues, then all their layer-5 (weekly) issues, each in date order across states (no state ahead of
another). queue.py reads them, like the focus states' fill, only in open paper-decades; deprioritised issues of empty
decades still come after all of this (queue.py LATER_PRIORITY). The other states' layers 0-3 stay unlabelled: only
their fill rows get a layer (4 or 5).

A month's fall-back issues (month_rank 1, 2) sit right after its month_rank-0 issue, in the same layer; the queue reads
them only when the earlier ones had no local report. Within a layer issues go in date order. Issues of other states
keep their previous relative order, after the focus state's. Adds a column `layer` (empty outside the focus).

  python3 scripts/markets/scope_order.py --states Ohio [--weekly [--fill-others]] [--wt ~/.newspaper-queue]   (idempotent)

Run month_sample.py first (it sets month_rank); run this again after rebuilding the index or the monthly sample.
"""
import argparse, collections, datetime as dt, gzip, json, os
from pathlib import Path

QUARTER = (10, 4, 7, 1)     # the yearly issue is taken from the first of these months the paper has


def week_fill(rows, focus_idx):
    """{row index: 4 | 5}: the weekly-fill issue of every focus paper-week with no screen sample or month_rank-0
    issue (module docstring)."""
    day = lambda r: dt.date(int(r["dateed"][:4]), int(r["dateed"][4:6]), int(r["dateed"][6:8]))
    covered, weeks, anchor = set(), collections.defaultdict(list), {}
    for i in focus_idx:
        r = rows[i]
        d = day(r)
        wk = (r["lccn"],) + tuple(d.isocalendar()[:2])
        if r.get("screen") == "1" or r.get("month_rank") == "0":
            covered.add(wk)
            if r.get("month_rank") == "0":
                anchor[(r["lccn"], r["dateed"][:6])] = d.weekday()
        else:
            weeks[wk].append((d, i))
    picks = []
    for wk, xs in weeks.items():
        if wk not in covered:
            wd = lambda d: anchor.get((wk[0], d.strftime("%Y%m")), 0)
            picks.append(min(xs, key=lambda x: (rows[x[1]].get("month_rank", "") != "", int(rows[x[1]]["edition"]),
                                                (x[0].weekday() - wd(x[0])) % 7, x[0])))
    first = {}                       # paper-month -> its fill issue nearest the 1st
    for d, i in picks:
        m = (rows[i]["lccn"], rows[i]["dateed"][:6])
        if m not in first or d < first[m][0]:
            first[m] = (d, i)
    one = {i for _, i in first.values()}
    return {i: 4 if i in one else 5 for _, i in picks}


def layers(rows, focus_idx, weekly=False):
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
    if weekly:
        lay.update(week_fill(rows, focus_idx))
    return lay


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", required=True, help='focus state(s), comma-separated, e.g. "Ohio"')
    ap.add_argument("--weekly", action="store_true", help="also add the weekly-fill layers 4 and 5")
    ap.add_argument("--fill-others", action="store_true",
                    help="with --weekly: also the weekly-fill layers 4 and 5 of every other state, after all their issues")
    ap.add_argument("--wt", default=os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
    a = ap.parse_args()
    wt = Path(a.wt)
    if a.fill_others and not a.weekly:
        raise SystemExit("--fill-others needs --weekly (the focus states' fill comes first)")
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
    lay = layers(rows, focus_idx, a.weekly)
    # a month's rank-0 row and its fall-backs stay together, ordered by the rank-0 row's date
    anchor = {}
    for i in focus_idx:
        r = rows[i]
        if r.get("month_rank") == "0" and r.get("screen") != "1":
            anchor[(r["lccn"], r["dateed"][:6])] = r["dateed"]
    def key(i):
        r = rows[i]
        grp = anchor.get((r["lccn"], r["dateed"][:6]), r["dateed"]) if lay[i] in (1, 2, 3) else r["dateed"]
        # (a fall-back moved to a fill layer sorts by its own date there)
        return (lay[i], grp, r["lccn"], r.get("month_rank") or "9", r["dateed"])
    order = sorted(focus_idx, key=key)
    fset = set(focus_idx)
    others = [i for i in range(len(rows)) if i not in fset]
    ofill = week_fill(rows, others) if a.fill_others else {}
    order += [i for i in others if i not in ofill]
    for L in (4, 5):        # every other state's fill, after all their issues: twice a month, then weekly, by date
        order += sorted((i for i, x in ofill.items() if x == L), key=lambda i: (rows[i]["dateed"], rows[i]["lccn"]))
    for i, r in enumerate(rows):
        r["layer"] = str(lay[i]) if i in lay else str(ofill[i]) if i in ofill else ""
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
                               "2": "quarterly (Jan/Apr/Jul/Oct)", "3": "monthly",
                               **({"4": "weekly fill, twice a month (open decades only)",
                                   "5": "weekly fill, the other weeks (open decades only)"} if a.weekly else {}),
                               "9": "not read"},
                    "weekly": a.weekly,
                    "fill_others": a.fill_others,
                    **({"others_n_by_layer": {str(L): sum(1 for x in ofill.values() if x == L) for L in (4, 5)}}
                       if a.fill_others else {}),
                    "n_by_layer": {str(k): n[k] for k in sorted(n)}}
    src["description"] = src["description"].split(" Order: ")[0] + (
        f" Order: {', '.join(focus)} first, scope before thickness (screen samples, then one issue per paper-year, "
        "quarterly, monthly" + (", then weekly in open paper-decades: twice a month, then every week" if a.weekly else "")
        + "; scripts/markets/scope_order.py), then everything else as before"
        + (", then every other state's weekly fill in open paper-decades: twice a month, then every week." if a.fill_others
           else "."))
    src_f.write_text(json.dumps(src, indent=1) + "\n")
    print(f"{len(focus_idx):,} {'/'.join(focus)} issues moved to the front; by layer {dict(sorted(n.items()))}; "
          f"{len(rows) - len(focus_idx):,} others keep their order"
          + (f", {len(ofill):,} of them weekly fill moved to the end ({sum(1 for x in ofill.values() if x == 4):,} "
             f"twice-monthly, {sum(1 for x in ofill.values() if x == 5):,} weekly)" if a.fill_others else ""))


if __name__ == "__main__":
    main()
