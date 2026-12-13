#!/usr/bin/env python3
"""Rail-window priority for local market prices (market_local; owner, 2026-12-13; notes/rail_window.md).

The rail-arrival event study (notes/rail_event_2026-12-13.md) found only 18 towns with local prices read both before
and after their railroad: almost every paper read so far starts after its town's railroad. Owner's decisions
(2026-12-13): (a) read the years around each town's railroad arrival first; (b) take the study back "as far back as
we can go. We need a before period" (scripts/markets/years.py; build_local_index.py --add-years adds the issues
before 1870).

Rail window of a paper: [rail_lo - BEFORE, rail_hi + AFTER] years, rail_lo..rail_hi its town's first-railroad
bracket (Atack railroad GIS / Donaldson-Hornbeck 1920 via data/national/town_rail_arrival.csv.gz, matched to the
paper's town as the dataset build does, scripts/dataset/build.py rail_match; towns it cannot match by place, by name
and state; replaced by an exact Poor's / Railroad Gazette date (data/rail_dates/town_rail_dates.csv) or else the hand-read Wikipedia year where one exists, output/rail_arrival/pilot_wiki_years.csv, as
scripts/rail_event/prep.py does). Every Chronicling America paper with such a date, every state.

In a paper's window, the issues of the monthly sample (screen samples and month_rank 0) get a `rail` value, sampled
like scope_order.py's layers:
  R1  one issue per paper-year: October, else April, July, January, else the year's earliest month
  R2  quarterly: the rest of January / April / July / October
  R3  monthly: every other month
and move to the FRONT of the index, ahead of every ordinary layer (the Nebraska every-issue rows and the focus states'
layers included), in this order: papers whose town has digitized issues on both sides of its railroad inside the
window (BOTH: a year in [lo - BEFORE, lo - 1] and one in [hi + 1, hi + AFTER]) first, R1 then R2 then R3; then the
other window papers, R1, R2, R3; within each, focus states first (markets_local.json focus.states), then date. Every
other row keeps its previous relative order (focus states first, scripts/markets/scope_order.py).

The queue (scripts/queue.py screen_state, RAIL_WINDOW) reads a window row whatever its paper-decade's screen says
(pending, extend, closed): the before period is mostly decades the screen would close (a pre-railroad paper rarely
prints a local market; that absence is itself the newspaper-side result). Fall-backs (month_rank 1/2) are NOT marked:
they keep their place and the screen's rules (read when due, in an open decade; in a closed one after all open work),
so a window paper with no local market costs one issue a month, not three (marking them would add up to ~133,000
reads, ~$2,700, almost all in pre-railroad decades with no market). The window reads only the monthly layers, so
the dead-decade rule (DEAD_DECADE_MONTHLY_ONLY: a dead decade's weekly layers wait) is not overridden: it never held
monthly rows. Rows outside the monthly sample are never marked.

  python3 scripts/markets/rail_window.py dates [--out data/markets/rail_window_papers.csv]   (needs pandas)
  python3 scripts/markets/rail_window.py apply [--wt ~/.newspaper-queue] [--dry-run] [--report out.json]

Run `apply` after month_sample.py and scope_order.py (they rewrite month_rank and the order; `apply` is idempotent:
it clears the old `rail` marks and re-sorts). --dry-run writes nothing and prints counts, the towns that would gain
read issues on both sides, and the expected cost (COST_PER_TASK).
"""
import argparse, collections, csv, gzip, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import years as YRS  # noqa: E402

BEFORE, AFTER = 15, 10          # window: [rail_lo - BEFORE, rail_hi + AFTER]
QUARTER = (10, 4, 7, 1)         # as scope_order.py: the paper-year issue is the first of these months the paper has
RAIL_LAYERS = ("R1", "R2", "R3")
FILL_LAYERS = ("4", "5", "6", "7")   # weekly fill / every-issue rows (a fall-back moved there keeps its layer)
PAPERS_CSV = ROOT / "data" / "markets" / "rail_window_papers.csv"
COST_PER_TASK = 0.02            # measured market_local cost per finished issue, USD (2026-12-13)


def tkey(town, st):
    k = re.sub(r"[^a-z]", "", str(town or "").split(";")[0].lower())
    return f"{k}_{st}" if k and st else ""


# ------------------------------------------------------------------ dates

def dates(out):
    """One row per CA paper whose town has a first-railroad date: lccn, state, town, town_key, gnis_id, rail_lo,
    rail_hi, date_source (atack_exact | atack_bracket | dh1920 | wikipedia | poors_gazette: an exact date from
    data/rail_dates/town_rail_dates.csv, preferred over every other source)."""
    import importlib.util
    import pandas as pd
    spec = importlib.util.spec_from_file_location("dataset_build", ROOT / "scripts" / "dataset" / "build.py")
    B = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(B)
    p = B.load_papers(None)
    p = p[p.source == "ca"].copy()
    p = p.set_index("lccn").join(B.rail_match(p.reset_index())).reset_index()
    p["town_key"] = [tkey(t, s) for t, s in zip(p.town, p.state_abbr)]
    nr = pd.read_csv(ROOT / "data/national/town_rail_arrival.csv.gz", dtype={"gnis_id": str},
                     usecols=["gnis_id", "name", "state", "earliest_year_lower", "earliest_year_upper", "exact",
                              "source"])
    nr["town_key"] = [tkey(n, s) for n, s in zip(nr.name, nr.state)]
    nr = nr[nr.town_key != ""].drop_duplicates("town_key", keep=False).set_index("town_key")
    src = nr.source.to_dict()
    miss = p.rail_first_year_upper.isna() & p.town_key.isin(nr.index)       # e.g. "O'Neill;O'Neill City"
    for a, b in (("rail_gnis_id", "gnis_id"), ("rail_first_year_lower", "earliest_year_lower"),
                 ("rail_first_year_upper", "earliest_year_upper"), ("rail_first_exact", "exact")):
        p[a] = p[a].astype(object)
        p.loc[miss, a] = p.loc[miss, "town_key"].map(nr[b]).values
    gsrc = pd.read_csv(ROOT / "data/national/town_rail_arrival.csv.gz", dtype={"gnis_id": str},
                       usecols=["gnis_id", "source"]).drop_duplicates("gnis_id").set_index("gnis_id").source
    w = pd.read_csv(ROOT / "output/rail_arrival/pilot_wiki_years.csv", dtype={"gnis_id": str})
    wy = w.dropna(subset=["narrowed_year"]).drop_duplicates("gnis_id").set_index("gnis_id").narrowed_year
    ex = exact_dates()
    rows = []
    for r in p.itertuples():
        g = str(r.rail_gnis_id) if isinstance(r.rail_gnis_id, str) or pd.notna(r.rail_gnis_id) else ""
        g = g[:-2] if g.endswith(".0") else g
        lo, hi = r.rail_first_year_lower, r.rail_first_year_upper
        if g in ex:             # Poor's Manual / Railroad Gazette date: wins over the Wikipedia year and Atack
            lo = hi = ex[g]
            how = "poors_gazette"
        elif g in wy.index:
            lo = hi = float(wy[g])
            how = "wikipedia"
        elif pd.notna(hi):
            s = gsrc.get(g, src.get(r.town_key, ""))
            how = "dh1920" if s == "dh1920" else "atack_exact" if str(r.rail_first_exact) in ("True", "true", "1") \
                else "atack_bracket"
        else:
            continue
        rows.append({"lccn": r.lccn, "state": r.state, "town": r.town, "town_key": r.town_key, "gnis_id": g,
                     "rail_lo": int(lo), "rail_hi": int(hi), "date_source": how})
    rows.sort(key=lambda x: x["lccn"])
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    c = collections.Counter(x["date_source"] for x in rows)
    print(f"{len(rows):,} CA papers with a rail date ({dict(c)}) -> {out}")


def exact_dates():
    """gnis_id -> first-railroad year from data/rail_dates/town_rail_dates.csv (Poor's Manual / Railroad Gazette,
    scripts/rail_dates/match_segments.py; rows with use = 0, dated after the Atack bracket, are left out); {} if the
    file is absent"""
    f = ROOT / "data" / "rail_dates" / "town_rail_dates.csv"
    if not f.exists():
        return {}
    with open(f, encoding="utf-8") as fh:
        return {r["gnis_id"]: int(r["rail_year"]) for r in csv.DictReader(fh)
                if r.get("rail_year") and r.get("gnis_id") and r.get("use", "1") != "0"}


# ------------------------------------------------------------------ apply

def load_papers_csv(path):
    with open(path, encoding="utf-8") as fh:
        return {r["lccn"]: r for r in csv.DictReader(fh)}


def window_of(p):
    """(first year, last year, rail_lo, rail_hi) of a paper's rail window."""
    lo, hi = int(p["rail_lo"]), int(p["rail_hi"])
    return lo - BEFORE, hi + AFTER, lo, hi


def side(year, w):
    """'before' / 'after' / 'bracket' / None (outside the window) of a year in window w."""
    a, b, lo, hi = w
    if not a <= year <= b:
        return None
    return "before" if year < lo else "after" if year > hi else "bracket"


def in_scope(r):
    return r.get("screen") == "1" or r.get("month_rank") == "0"


def mark(rows, papers):
    """Set r["rail"] (R1/R2/R3 or "") on every row (dicts with lccn, dateed, screen, month_rank, layer). Returns
    {(lccn, yyyymm): rail}."""
    win = {l: window_of(p) for l, p in papers.items()}
    by_year = collections.defaultdict(set)
    cand = []
    for i, r in enumerate(rows):
        r["rail"] = ""
        w = win.get(r["lccn"])
        if w is None or r.get("layer") in FILL_LAYERS:
            continue
        y = int(r["dateed"][:4])
        if not w[0] <= y <= w[1]:
            continue
        if in_scope(r):
            cand.append(i)
            by_year[(r["lccn"], y)].add(int(r["dateed"][4:6]))
    month = {}
    for (l, y), ms in by_year.items():
        y1 = next((m for m in QUARTER if m in ms), min(ms))
        for m in ms:
            month[(l, f"{y}{m:02d}")] = "R1" if m == y1 else ("R2" if m in QUARTER else "R3")
    for i in cand:
        r = rows[i]
        r["rail"] = month.get((r["lccn"], r["dateed"][:6]), "")
    return month


def both_sided(rows, papers):
    """Town keys with digitized issues (any index row) on both sides of the railroad inside the window."""
    win = {l: window_of(p) for l, p in papers.items()}
    sides = collections.defaultdict(set)
    for r in rows:
        w = win.get(r["lccn"])
        if w:
            s = side(int(r["dateed"][:4]), w)
            if s in ("before", "after"):
                sides[papers[r["lccn"]]["town_key"]].add(s)
    return {t for t, s in sides.items() if s == {"before", "after"}}


def order(rows, papers, focus, both):
    """Row indexes in the new order: window rows first (module docstring), then the others in their order."""
    fi = {s: k for k, s in enumerate(focus)}
    anchor = {}
    for r in rows:
        if r["rail"] and r.get("month_rank") == "0":
            anchor[(r["lccn"], r["dateed"][:6])] = r["dateed"]

    def key(i):
        r = rows[i]
        p = papers[r["lccn"]]
        return (p["town_key"] not in both, r["rail"], fi.get(p["state"], len(fi)),
                anchor.get((r["lccn"], r["dateed"][:6]), r["dateed"]), r["lccn"], r.get("screen") != "1",
                r.get("month_rank") or "9", r["dateed"])
    win = sorted((i for i, r in enumerate(rows) if r["rail"]), key=key)
    return win + [i for i, r in enumerate(rows) if not r["rail"]]


def done_ids(wt, pfx="ML_"):
    d = Path(wt) / "done"
    return {p[:-5] for p in os.listdir(d) if p.startswith(pfx) and p.endswith(".json") and not p.endswith("_R.json")} \
        if d.exists() else set()


def tid(r, pfx="ML"):
    return f"{pfx}_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"


def report(rows, papers, both, done, focus, old_min=YRS.OLD_YEAR_MIN):
    """Dry-run counts (notes/rail_window.md): window issues (screen samples + month_rank 0) by state, decade and layer,
    split done / to read; towns with READ issues on both sides now and once the window is read."""
    out = {"window_papers": 0, "window_towns": 0, "both_sided_towns_digitized": len(both)}
    cnt = collections.Counter()
    by_state, by_dec, by_lay = (collections.defaultdict(collections.Counter) for _ in range(3))
    read_sides, will_sides = collections.defaultdict(set), collections.defaultdict(set)
    papers_w, towns_w = set(), set()
    win = {l: window_of(p) for l, p in papers.items()}
    for r in rows:
        w = win.get(r["lccn"])
        t = tid(r)
        s = side(int(r["dateed"][:4]), w) if w else None
        tk = papers[r["lccn"]]["town_key"] if w else None
        if s in ("before", "after") and t in done:
            read_sides[tk].add(s)
        if not r.get("rail"):
            continue
        papers_w.add(r["lccn"]); towns_w.add(tk)
        st = papers[r["lccn"]]["state"]
        k = "done" if t in done else "to_read"
        grp = "both" if tk in both else "one"
        cnt[k] += 1
        cnt[f"{k}_{grp}"] += 1
        if k == "to_read":
            cnt["to_read_pre%d" % old_min if int(r["dateed"][:4]) < old_min else "to_read_post%d" % old_min] += 1
            if s in ("before", "after"):
                will_sides[tk].add(s)
            by_state[st][grp] += 1
            by_dec[r["dateed"][:3] + "0"][grp] += 1
            by_lay[r["rail"]][grp] += 1
    for tk in read_sides:
        will_sides[tk] |= read_sides[tk]
    now = {t for t, s in read_sides.items() if s == {"before", "after"}}
    after = {t for t, s in will_sides.items() if s == {"before", "after"}}
    out.update(window_papers=len(papers_w), window_towns=len(towns_w), issues=dict(cnt),
               towns_read_both_sides_now=len(now), towns_read_both_sides_after=len(after),
               towns_gaining_both_sides=len(after - now),
               towns_gaining_both_sides_by_state=dict(collections.Counter(t.rsplit("_", 1)[1] for t in after - now)
                                                      .most_common()),
               cost_usd=round(cnt["to_read"] * COST_PER_TASK), cost_usd_both_sided_only=round(cnt["to_read_both"] * COST_PER_TASK),
               by_layer={k: dict(v) for k, v in sorted(by_lay.items())},
               by_decade={k: dict(v) for k, v in sorted(by_dec.items())},
               by_state={k: dict(v) for k, v in sorted(by_state.items(), key=lambda x: -sum(x[1].values()))},
               focus_states=focus)
    return out


def apply(wt, papers_csv, dry_run=False, report_path=None, done_wt=None):
    wt = Path(wt)
    src_f = wt / "tasks/sources/markets_local.json"
    src = json.loads(src_f.read_text())
    titles = json.loads((wt / src["titles"]).read_text())
    idx = wt / src["index"]
    with gzip.open(idx, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, l.rstrip("\n").split("\t"))) for l in fh]
    if "month_rank" not in hdr:
        raise SystemExit("index has no month_rank column: run scripts/markets/month_sample.py first")
    papers = {}
    for l, p in load_papers_csv(papers_csv).items():
        p = dict(p)
        p["state"] = (titles.get(l) or {}).get("state") or p.get("state", "")
        papers[l] = p
    focus = ((src.get("focus") or {}).get("states")) or []
    mark(rows, papers)
    both = both_sided(rows, papers)
    rep = report(rows, papers, both, done_ids(done_wt or wt), focus)
    rep["window"] = f"[rail_lo - {BEFORE}, rail_hi + {AFTER}]"
    if report_path:
        Path(report_path).write_text(json.dumps(rep, indent=1) + "\n")
    if dry_run:
        print(json.dumps(rep, indent=1))
        return rep
    new = order(rows, papers, focus, both)
    cols = [h for h in hdr if h != "rail"] + ["rail"]
    tmp = idx.with_suffix(".tmp.gz")
    with gzip.open(tmp, "wt") as fh:
        fh.write("\t".join(cols) + "\n")
        for i in new:
            fh.write("\t".join(rows[i].get(c, "") for c in cols) + "\n")
    os.replace(tmp, idx)
    n = collections.Counter(r["rail"] for r in rows if r["rail"])
    src["rail_window"] = {
        "script": "scripts/markets/rail_window.py", "papers": str(Path(papers_csv).name),
        "window": rep["window"], "n_by_layer": dict(sorted(n.items())), "both_sided_towns": len(both),
        "rule": "monthly-sample rows (screen samples, month_rank 0 and their fall-backs) of a paper's rail window go "
                "first, read whatever their paper-decade's screen says (queue.py RAIL_WINDOW): towns with digitized "
                "issues on both sides of the railroad first; R1 one issue per paper-year, R2 quarterly, R3 monthly; "
                "focus states first, then date (owner, 2026-12-13; notes/rail_window.md)"}
    d = src.get("description", "").split(" Rail window first:")[0]
    src["description"] = d + (" Rail window first: the years around each town's railroad arrival "
                              f"[{BEFORE} before, {AFTER} after], one issue per paper-year, then quarterly, then "
                              "monthly, whatever the decade screen (scripts/markets/rail_window.py).")
    src_f.write_text(json.dumps(src, indent=1) + "\n")
    print(f"{sum(n.values()):,} window rows moved to the front {dict(sorted(n.items()))}; both-sided towns {len(both)}")
    return rep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dates")
    d.add_argument("--out", default=str(PAPERS_CSV))
    a_ = sub.add_parser("apply")
    a_.add_argument("--wt", default=os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
    a_.add_argument("--papers", default=str(PAPERS_CSV))
    a_.add_argument("--dry-run", action="store_true")
    a_.add_argument("--report", default=None, help="also write the counts as JSON here")
    a_.add_argument("--done-from", default=None, help="read finished issues from this queue folder's done/ (default --wt)")
    a = ap.parse_args()
    if a.cmd == "dates":
        dates(a.out)
    else:
        apply(a.wt, a.papers, a.dry_run, a.report, a.done_from)


if __name__ == "__main__":
    main()
