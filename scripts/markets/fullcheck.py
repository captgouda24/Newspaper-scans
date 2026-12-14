"""Full-issue check of local market reports, with NO OCR shortcut: for every paper, a run of 15 consecutive issues,
every page of every issue read from the page images (overview plus native-resolution tiles).

Why: the market_local pipeline decides what to read from LoC's OCR (pre-location), closes a paper-decade after a
small sample (up to 7 issues), and reads one issue a month. A daily that prints its local market only on some
weekdays, or a report the OCR misses, can be lost at every one of those steps. This check measures that directly.

  python3 scripts/markets/fullcheck.py plan   [--states "Kansas,Nebraska,Iowa,Ohio,Michigan"] [--run 15] [--seed 20261207]
        -> data/markets/fullcheck_plan.csv: one run per paper (all issues of the run, in date order)
  python3 scripts/markets/fullcheck.py params <issue_id> <out.json>     # whole-issue params for fetch_page_tiles.py
  python3 scripts/markets/fullcheck.py prompt <issue_id> <workdir>      # the worker prompt
  python3 scripts/markets/fullcheck.py score  <results_dir>             # weekday pattern, OCR-pipeline comparison

Index and titles come from the queue worktree (~/.newspaper-queue or $QUEUE_WORKTREE), as for market_local.
"""
import argparse, collections, csv, datetime as dt, gzip, json, os, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT = Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
PLAN = Path(os.environ.get("FULLCHECK_PLAN") or ROOT / "data" / "markets" / "fullcheck_plan.csv")   # env: another plan (test sets)
STATES = "Kansas,Nebraska,Iowa,Ohio,Michigan"


def index_rows():
    src = json.loads((WT / "tasks/sources/markets_local.json").read_text())
    with gzip.open(WT / src["index"], "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            yield dict(zip(hdr, line.rstrip("\n").split("\t")))


def titles():
    src = json.loads((WT / "tasks/sources/markets_local.json").read_text())
    return json.loads((WT / src["titles"]).read_text())


def tid_of(r):
    return f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"


def kind_of(dates):
    d = sorted(dates)
    weeks = max(1.0, ((d[-1] - d[0]).days + 1) / 7)
    per = len(d) / weeks
    return "daily" if per >= 4 else ("semi/tri-weekly" if per >= 1.6 else "weekly or less")


def cmd_plan(a):
    ti = titles()
    states = set(s.strip() for s in a.states.split(","))
    by = collections.defaultdict(list)
    for r in index_rows():
        st = (ti.get(r["lccn"]) or {}).get("state", "")
        if st in states and r["edition"] in ("1", "01"):
            by[r["lccn"]].append(r)
    rng = random.Random(a.seed)
    out = []
    for lccn in sorted(by):
        rows = sorted(by[lccn], key=lambda r: r["dateed"])
        # runs of `a.run` consecutive issues that stay inside one decade
        starts = [i for i in range(len(rows) - a.run + 1)
                  if rows[i]["date"][:3] == rows[i + a.run - 1]["date"][:3]]
        if not starts:
            starts = [0] if rows else []
        if not starts:
            continue
        i = rng.choice(starts)
        run = rows[i:i + a.run]
        dates = [dt.date.fromisoformat(r["date"]) for r in run]
        # paper frequency from the whole decade, not just the run
        dec = [dt.date.fromisoformat(r["date"]) for r in rows if r["date"][:3] == run[0]["date"][:3]]
        kind = kind_of(dec)
        t = ti.get(lccn) or {}
        for k, (r, d) in enumerate(zip(run, dates)):
            out.append({"lccn": lccn, "paper": t.get("title", ""), "state": t.get("state", ""), "city": t.get("city", ""),
                        "kind": kind, "run_pos": k + 1, "issue": tid_of(r), "date": r["date"], "weekday": d.strftime("%a"),
                        "n_pages": r["n_pages"], "batch": r.get("batch", ""), "reel": r.get("reel", ""),
                        "dateed": r["dateed"], "edition": r["edition"]})
    PLAN.parent.mkdir(parents=True, exist_ok=True)
    with open(PLAN, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    papers = len({r["lccn"] for r in out})
    kinds = collections.Counter(r["kind"] for r in out if r["run_pos"] == 1)
    pages = sum(int(r["n_pages"]) for r in out)
    print(f"wrote {PLAN}: {papers} papers, {len(out)} issues, {pages} pages; runs by kind {dict(kinds)}")


def plan_rows():
    return list(csv.DictReader(open(PLAN)))


def cmd_params(a):
    r = next((x for x in plan_rows() if x["issue"] == a.issue), None)
    if not r:
        sys.exit(f"{a.issue} is not in {PLAN}")
    P = {"task_id": a.issue, "type": "market_fullcheck", "pages": [
        {"page_id": f"{r['lccn']}_{r['dateed'][:8]}_e{int(r['edition'])}_s{k:02d}", "lccn": r["lccn"],
         "paper": r["paper"], "place": r["city"], "state": r["state"], "pub_date": r["date"],
         "edition": int(r["edition"]), "page_seq": k, "issue_n_pages": int(r["n_pages"]),
         "batch": r["batch"], "reel": r["reel"], "resolve": True} for k in range(1, int(r["n_pages"]) + 1)]}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(P, indent=1))
    print(a.out)


PROMPT = """Check one newspaper issue COMPLETELY for market reports. Do not use OCR text; look at the images.

Issue {issue}: {paper}, {date} ({weekday}), {n_pages} pages. Params: {params}. Work dir: {wd}.
1. The pages are normally fetched already in {wd}/pages (one folder per page with overview.jpg and
   tile_r<R>c<C>.jpg at native resolution, plus tiles.json). If a page folder is missing or has no tiles, fetch:
   `python3 -I {root}/scripts/ads/fetch_page_tiles.py {params} {wd}/pages` (rate-limited, run it in the foreground).
   If a fetch fails, say so in "notes"; never guess a page's content.
2. For EVERY page: open overview.jpg, then EVERY tile of that page (several in one turn). Do not skip a page or a tile
   because the overview looks like ads or news: market reports are often small items in a column, under headings
   like "Local Markets", "Home Markets", "<Town> Markets", "Corrected weekly by ...", "Produce", "Prices paid",
   "The Markets", or a dealer's price list set as a table. Zoom further
   (`python3 -I {root}/scripts/ads/fetch_page_tiles.py --zoom <page_id> x0 y0 x1 y1 {params} {wd}/pages`, page fractions)
   whenever a block of short lines ending in figures is not clearly legible.
3. A market report is LOCAL if it gives prices in the paper's own town or nearby towns (farm produce, grain, live stock,
   dairy, poultry, hides, wool, wood, hay; buying or selling lists of local dealers). It is DISTANT if it is a big-city
   market (Chicago, New York, St. Louis, Kansas City, Omaha, Toledo, Cincinnati...) - record it, no rows. Retail store
   ads with prices are NOT market reports (note them only if they look like a dealer's produce list).
4. Transcribe each local report exactly as printed, one row per printed price; never invent; best reading of every digit, a doubtful digit in [brackets] ("4[0]"), "?" only if unreadable.
5. Work ONE PAGE AT A TIME. Images are removed from your context after a while, so as soon as you have finished a
   page (overview, every tile, zooms) and BEFORE opening the next page, append one JSON line for it to
   {wd}/out/pages.jsonl (shell `echo '...' >> file` is fine):
   {{"page_seq": 1, "market_report": "none|local|distant|both", "tiles_opened": 12, "note": null, "reports": [...same
   report objects as below, with rows...]}}
   Never re-open a page you have recorded; never record a page you did not see.
6. When every page has its line, write {wd}/out/issue.json with ONE write:
{{"schema": "market_fullcheck/v1", "issue": "{issue}", "pages_checked": [1, 2, ...every page...],
 "tiles_checked": <number of tile images you opened>,
 "pages": [{{"page_seq": 1, "market_report": "none|local|distant|both", "note": null}}, ...one per page...],
 "reports": [{{"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "...", "market_place": "..." or null,
   "date_text": "..." or null, "source_text": "..." or null, "note": null,
   "rows": [{{"section": null, "commodity_text": "Wheat", "grade_text": null, "price_text": "60@65", "per_text": null,
             "side": "buying|selling|unspecified", "legible": true}}]}}],
 "notes": "anything odd (missing or unreadable pages, report cut off, supplements)"}}
7. Reply with ONE line: local reports, local price rows, distant reports, pages checked, tiles opened.
"""


def cmd_prompt(a):
    r = next((x for x in plan_rows() if x["issue"] == a.issue), None)
    if not r:
        sys.exit(f"{a.issue} is not in {PLAN}")
    wd = Path(a.workdir)
    print(PROMPT.format(issue=a.issue, paper=r["paper"], date=r["date"], weekday=r["weekday"], n_pages=r["n_pages"],
                        params=wd / "params.json", wd=wd, root=ROOT))


def cmd_score(a):
    plan = {r["issue"]: r for r in plan_rows()}
    res = {}
    for p in Path(a.results).glob("*/out/issue.json"):
        try:
            d = json.load(open(p))
        except ValueError:
            continue
        res[d.get("issue") or p.parent.parent.name] = d
    import importlib.util       # a QPath: reads a sparse queue folder and archived tasks (scripts/queue_view.py)
    spec = importlib.util.spec_from_file_location("newspaper_queue_view", ROOT / "scripts" / "queue_view.py")
    qv = sys.modules.get("newspaper_queue_view")
    if qv is None:
        qv = importlib.util.module_from_spec(spec); sys.modules["newspaper_queue_view"] = qv; spec.loader.exec_module(qv)
    mlres = qv.view_path(WT / "results" / "market_local")
    by_paper = collections.defaultdict(list)
    for iss, d in res.items():
        if iss in plan:
            by_paper[plan[iss]["lccn"]].append((plan[iss], d))
    print(f"{len(res)} issues checked, {len(by_paper)} papers")
    for lccn, items in sorted(by_paper.items()):
        items.sort(key=lambda x: x[0]["date"])
        r0 = items[0][0]
        loc = [any(not x.get("distant") and x.get("rows") for x in d.get("reports", [])) for _, d in items]
        wd = collections.defaultdict(lambda: [0, 0])
        for (r, _), l in zip(items, loc):
            wd[r["weekday"]][0] += l
            wd[r["weekday"]][1] += 1
        pattern = " ".join(f"{k}:{v[0]}/{v[1]}" for k, v in sorted(wd.items(), key=lambda kv: "MonTueWedThuFriSatSun".index(kv[0])))
        pages = collections.Counter(x["page_seq"] for _, d in items for x in d.get("reports", []) if not x.get("distant") and x.get("report_type") != "securities")
        print(f"{r0['paper'][:55]} [{r0['kind']}] {r0['date'][:4]}: local in {sum(loc)}/{len(loc)} issues; "
              f"{pattern}; local report pages {dict(pages)}")
        # the OCR pipeline on the same issues, where it read them
        cmp = []
        for (r, d), l in zip(items, loc):
            f = mlres / r["issue"] / "issue.json"
            if f.exists():
                m = json.loads(f.read_text(encoding="utf-8"))
                ml = any(not x.get("distant") and x.get("rows") for x in m.get("reports", []))
                cmp.append((r["issue"], l, ml))
        if cmp:
            miss = [c[0] for c in cmp if c[1] and not c[2]]
            print(f"    pipeline also read {len(cmp)} of these issues: agrees on {sum(c[1] == c[2] for c in cmp)}; "
                  f"pipeline missed a local report in {len(miss)} {miss[:3]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("plan"); s.add_argument("--states", default=STATES); s.add_argument("--run", type=int, default=15)
    s.add_argument("--seed", type=int, default=20261207)
    s = sub.add_parser("params"); s.add_argument("issue"); s.add_argument("out")
    s = sub.add_parser("prompt"); s.add_argument("issue"); s.add_argument("workdir")
    s = sub.add_parser("score"); s.add_argument("results")
    a = ap.parse_args()
    {"plan": cmd_plan, "params": cmd_params, "prompt": cmd_prompt, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()
