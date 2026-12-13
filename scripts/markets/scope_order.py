"""Scope before thickness: reorder the market_local index so the queue first builds a THIN panel over the whole
span of the study's years (scripts/markets/years.py) for the focus state(s), then thickens it. Run
scripts/markets/rail_window.py apply afterwards: it puts the rail-window rows back at the front.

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

Every issue (--every-issue Kansas, with --read-all; owner, 2026-12-11: "change the queue to focus on one state --
Kansas ... and possibly look at every paper? Because I simply can't believe that they would appear then disappear"):
these states' rows come first, before the other focus states, and are read in every decade whatever the screen says.
A weekly (or semi-/tri-weekly) paper-decade reads every issue: layers 0-5 as above, then layer 6 (the rest). A daily
paper-decade (amendment, owner 2026-12-11: "not sample the days in between when it has that [a weekly update
schedule]") reads one issue a week (layers 0-5) plus a cadence probe of 6 consecutive issues in a harvest month
(layer 6); its other days are layer 7, read only once the probe's readings show local prices changing from one day
to the next (queue.py cadence_status / decide_cadence). Sets focus.every_issue and focus.probes.

Read all (--read-all, with --weekly; owner, 2026-12-11: "okay, so we're just going to read all of them"): in the focus
states the queue reads every in-scope paper-week (layers 0-5: one issue per paper per ISO week) whatever its
paper-decade's screen says: undecided (pending / extend) and closed decades too, not only open ones. The order of the
index does not change; queue.py (screen_state "focus") holds a focus row of a decade that is not open back until the
open-decade rows of the focus states (layers 0-5) are exhausted, then offers those, still before every other state.
Sets focus.read_all in markets_local.json. Other states are unchanged.

A month's fall-back issues (month_rank 1, 2) sit right after its month_rank-0 issue, in the same layer; the queue reads
them only when the earlier ones had no local report. Within a layer issues go in date order. Issues of other states
keep their previous relative order, after the focus state's. Adds a column `layer` (empty outside the focus).

  python3 scripts/markets/scope_order.py --states Ohio [--weekly [--read-all]] [--wt ~/.newspaper-queue]      (idempotent)

Run month_sample.py first (it sets month_rank); run this again after rebuilding the index or the monthly sample.
"""
import argparse, collections, datetime as dt, gzip, json, os
from pathlib import Path

QUARTER = (10, 4, 7, 1)     # the yearly issue is taken from the first of these months the paper has
PROBE_N = 6                 # a daily paper-decade's cadence probe: this many consecutive issues (one week of days)
PROBE_MONTHS = (7, 8, 9, 10, 6, 11)   # harvest months first (Kansas wheat in July, corn in the autumn)


def probe_days(days):
    """The cadence probe of a daily paper-decade: PROBE_N consecutive issue dates (no gap over 2 days, e.g. no Sunday
    paper), in the first of PROBE_MONTHS that has such a run, in the year nearest the decade's middle; else the first
    such run anywhere, else the first PROBE_N issues."""
    days = sorted(set(days))
    if len(days) <= PROBE_N:
        return days
    runs = []
    for k in range(len(days) - PROBE_N + 1):
        w = days[k:k + PROBE_N]
        if all((b - a).days <= 2 for a, b in zip(w, w[1:])) and w[0].month == w[-1].month:
            runs.append(w)
    if not runs:
        return days[:PROBE_N]
    mid = days[0].year // 10 * 10 + 5
    rank = lambda w: (PROBE_MONTHS.index(w[0].month) if w[0].month in PROBE_MONTHS else 99, abs(w[0].year - mid),
                      w[0])
    return min(runs, key=rank)


def every_issue_layers(rows, idx, lay):
    """Every-issue states (--every-issue; owner 2026-12-11: "not sample the days in between when it has that [a
    weekly update schedule], because we would have already gotten the info"): in a paper-decade that is not a daily
    (screen_runs.is_daily: fewer than ~4 issues a week) every issue outside layers 0-5 goes to layer 6 (read). A daily
    paper-decade keeps one issue per week (layers 0-5) plus a cadence probe (probe_days: one week of consecutive
    issues, a harvest month if it can) in layer 6; its other days go to layer 7, read only once the probe shows its
    local prices change from day to day (queue.py cadence_status). Returns {era: [probe dateed]} of the daily ones."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import screen_runs
    by_era = collections.defaultdict(list)
    for i in idx:
        by_era[rows[i]["era"].removeprefix("m:")].append(i)
    probes = {}
    for e, ix in by_era.items():
        day = lambda i: dt.date(int(rows[i]["dateed"][:4]), int(rows[i]["dateed"][4:6]), int(rows[i]["dateed"][6:8]))
        days = sorted({day(i) for i in ix})
        if not screen_runs.is_daily(days):
            for i in ix:
                if lay[i] == 9:
                    lay[i] = 6
            continue
        pd = set(probe_days(days))
        first = {}
        for i in sorted(ix, key=lambda i: (rows[i]["dateed"][:8], int(rows[i]["edition"]))):
            first.setdefault(day(i), i)            # one issue per probe date: its lowest edition
        pick = {first[d] for d in pd}
        probes[e] = sorted(rows[i]["dateed"] for i in pick)
        for i in ix:
            if lay[i] == 9:
                lay[i] = 6 if i in pick else 7
    return probes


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
    ap.add_argument("--read-all", action="store_true",
                    help="with --weekly: the focus states read every in-scope paper-week, whatever the decade screen says")
    ap.add_argument("--every-issue", default="",
                    help="with --read-all: focus state(s) whose EVERY issue is read (layer 6 = the issues outside "
                         "layers 0-5), whatever the screen; they come before the other focus states")
    ap.add_argument("--wt", default=os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
    a = ap.parse_args()
    wt = Path(a.wt)
    if a.read_all and not a.weekly:
        raise SystemExit("--read-all needs --weekly (it reads every in-scope paper-week: the weekly-fill layers too)")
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
    every = [x.strip() for x in (a.every_issue or "").split(",") if x.strip()]
    if set(every) - set(focus):
        raise SystemExit("--every-issue states must be focus states (--states)")
    if every and not a.read_all:
        raise SystemExit("--every-issue needs --read-all")
    ev = {i for i in focus_idx if state.get(rows[i]["lccn"]) in every}
    probes = every_issue_layers(rows, ev, lay) if ev else {}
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
        return (i not in ev, lay[i], grp, r["lccn"], r.get("month_rank") or "9", r["dateed"])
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
                               "2": "quarterly (Jan/Apr/Jul/Oct)", "3": "monthly",
                               **({"4": "weekly fill, twice a month" + ("" if a.read_all else " (open decades only)"),
                                   "5": "weekly fill, the other weeks" + ("" if a.read_all else " (open decades only)")}
                                  if a.weekly else {}),
                               **({"6": f"every other issue of weekly paper-decades, and the daily ones' cadence probe "
                                        f"({', '.join(every)} only)",
                                   "7": f"the other days of daily paper-decades, read only if their probe shows daily "
                                        f"price changes ({', '.join(every)} only)"} if every else {}),
                               "9": "not read"},
                    "weekly": a.weekly,
                    **({"every_issue": every, "every_issue_rule": "every digitized issue of these states' weekly "
                        "(and semi-/tri-weekly) paper-decades is read (layers 0-6), whatever the decade screen, before "
                        "the other focus states; a daily paper-decade reads one issue a week (layers 0-5) plus a probe "
                        "of 6 consecutive issues (layer 6), and its other days (layer 7) only once the probe shows its "
                        "local prices change from day to day (queue.py cadence_status) (owner, 2026-12-11)",
                        "probes": probes} if every else {}),
                    **({"read_all": True, "read_all_rule": "every layer 0-5 row of the focus states is read whatever "
                        "its paper-decade's screen state: open decades first, then undecided and closed ones, all before "
                        "every other state (queue.py screen_state 'focus')"} if a.read_all else {}),
                    "n_by_layer": {str(k): n[k] for k in sorted(n)}}
    src["description"] = src["description"].split(" Order: ")[0] + (
        (f" Order: {', '.join(every)} first, every issue (layers 0-6, whatever the screen);" if every else "") +
        (" Then the other focus states; within each, " if every else f" Order: {', '.join(focus)} first, ") + "scope before thickness (screen samples, then one issue per paper-year, "
        "quarterly, monthly" + ((", then weekly: twice a month, then every week; open paper-decades first, then every "
                                 "undecided and closed decade too" if a.read_all else
                                 ", then weekly in open paper-decades: twice a month, then every week") if a.weekly else "")
        + "; scripts/markets/scope_order.py), then everything else as before.")
    src_f.write_text(json.dumps(src, indent=1) + "\n")
    print(f"{len(focus_idx):,} {'/'.join(focus)} issues moved to the front; by layer {dict(sorted(n.items()))}; "
          f"{len(rows) - len(focus_idx):,} others keep their order")


if __name__ == "__main__":
    main()
