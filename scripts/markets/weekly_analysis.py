"""Per-state cost of thickening local market prices (market_local) from one issue per paper per month to one per
paper per week (notes/weekly_thickening.md). Read-only: works on copies of the queue's files, writes one TSV.

For each state: titles, places and issues on Chronicling America 1870-1922 (all papers, from the all-CA index), the
same for the market_local index (market-city papers left out), the monthly scope (screen samples + month_rank 0) and
how much of it is done, paper-weeks, the extra issues a weekly rule adds (weeks with no issue in the monthly scope) and
how many of those are still unread, and the days of current reading capacity they cost.

  python3 scripts/markets/weekly_analysis.py --wt ~/.newspaper-queue --per-day 48000 --out notes/weekly_thickening.tsv
  (--wt: a queue-state checkout; or --src-dir with markets_local.json, the two indexes and ca_titles.json, and
   --done-list: a file of done/<task id>.json names, e.g. `git ls-tree -r --name-only origin/queue-state -- done`)
"""
import argparse, collections, datetime as dt, gzip, json, os, sys
from pathlib import Path


def rows(p):
    with gzip.open(p, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            yield dict(zip(hdr, line.rstrip("\n").split("\t")))


def week(dateed):
    y, w, _ = dt.date(int(dateed[:4]), int(dateed[4:6]), int(dateed[6:8])).isocalendar()
    return y * 100 + w


def queue_view_path(p):
    """A folder inside a queue folder, readable also when that folder is a sparse checkout (scripts/queue_view.py:
    results that are not checked out are read from git); any other folder unchanged."""
    import importlib.util
    name = "newspaper_queue_view"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, Path(__file__).resolve().parents[2] / "scripts" / "queue_view.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name].view_path(p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wt", help="queue-state checkout")
    ap.add_argument("--src-dir", help="folder with markets_local.json, index_markets_local.tsv.gz, "
                                      "index_all_ca_1850_1922.tsv.gz, ca_titles.json")
    ap.add_argument("--done-list", help="file listing done task files (default: <wt>/done)")
    ap.add_argument("--per-day", type=float, required=True, help="issues read per day by all volunteers now")
    ap.add_argument("--per-day-low", type=float, default=0, help="a lower rate for a second cost column")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.wt:
        wt = Path(a.wt).expanduser()
        f = {"idx": wt / "tasks/sources/index_markets_local.tsv.gz",
             "all": wt / "tasks/sources/index_all_ca_1850_1922.tsv.gz",
             "titles": wt / "tasks/sources/titles/ca_titles.json"}
        done = [p.name for p in queue_view_path(wt / "done").iterdir() if p.name.endswith(".json")]
    else:
        d = Path(a.src_dir)
        f = {"idx": d / "index_markets_local.tsv.gz", "all": d / "index_all_ca_1850_1922.tsv.gz",
             "titles": d / "ca_titles.json"}
        done = [Path(l.strip()).name for l in open(a.done_list) if l.strip()]
    titles = json.loads(Path(f["titles"]).read_text())
    st = lambda l: (titles.get(l) or {}).get("state") or "?"
    city = lambda l: (titles.get(l) or {}).get("city") or "?"
    done = {n[:-5] for n in done if n.startswith("ML_") and not n[:-5].endswith("_R")}
    done_keys = {(t.split("_")[1], t.split("_")[2]) for t in done}       # (lccn, dateed as YYYYMMDDe<ed>)

    S = collections.defaultdict(lambda: collections.defaultdict(set))
    C = collections.defaultdict(collections.Counter)
    for r in rows(f["all"]):
        if not ("1870" <= r["date"][:4] <= "1922"):
            continue
        s = st(r["lccn"])
        C[s]["ca_issues"] += 1
        S[s]["ca_titles"].add(r["lccn"]); S[s]["ca_places"].add(city(r["lccn"]))
    for r in rows(f["idx"]):
        s, l = st(r["lccn"]), r["lccn"]
        key = (l, f"{r['dateed'][:8]}e{int(r['edition'])}")
        wk, mo = (l, week(r["dateed"])), (l, r["dateed"][:6])
        C[s]["ml_issues"] += 1
        S[s]["ml_titles"].add(l); S[s]["ml_places"].add(city(l))
        S[s]["weeks"].add(wk); S[s]["months"].add(mo)
        monthly = r.get("screen") == "1" or r.get("month_rank") == "0"
        isdone = key in done_keys
        if monthly:
            C[s]["monthly"] += 1
            S[s]["weeks_monthly"].add(wk)
            if isdone:
                C[s]["monthly_done"] += 1
        if isdone:
            C[s]["done_all"] += 1
            S[s]["weeks_done"].add(wk)
    out = []
    for s in sorted(set(C) | set(S)):
        c, x = C[s], S[s]
        extra = x["weeks"] - x["weeks_monthly"]                  # paper-weeks without a monthly-scope issue
        extra_left = len(extra - x["weeks_done"])
        out.append({"state": s, "ca_titles": len(x["ca_titles"]), "ca_places": len(x["ca_places"]),
                    "ca_issues": c["ca_issues"], "ml_titles": len(x["ml_titles"]), "ml_places": len(x["ml_places"]),
                    "ml_issues": c["ml_issues"], "paper_months": len(x["months"]), "monthly_scope": c["monthly"],
                    "monthly_done": c["monthly_done"], "monthly_left": c["monthly"] - c["monthly_done"],
                    "monthly_pct_done": round(100 * c["monthly_done"] / c["monthly"], 1) if c["monthly"] else 0,
                    "done_all": c["done_all"], "paper_weeks": len(x["weeks"]),
                    "weeks_per_month": round(len(x["weeks"]) / len(x["months"]), 2) if x["months"] else 0,
                    "weekly_extra": len(extra), "weekly_extra_left": extra_left,
                    "weekly_days": round(extra_left / a.per_day, 2),
                    "weekly_days_low": round(extra_left / a.per_day_low, 1) if a.per_day_low else ""})
    out.sort(key=lambda r: -r["weekly_extra_left"])
    cols = list(out[0])
    with open(a.out, "w") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in out:
            fh.write("\t".join(str(r[c]) for c in cols) + "\n")
    tot = {c: sum(r[c] for r in out if isinstance(r[c], (int, float))) for c in cols[1:]}
    print(f"{len(out)} states; monthly scope {tot['monthly_scope']:,} ({tot['monthly_done']:,} done); "
          f"weekly extra {tot['weekly_extra']:,} ({tot['weekly_extra_left']:,} unread); wrote {a.out}")


if __name__ == "__main__":
    main()
