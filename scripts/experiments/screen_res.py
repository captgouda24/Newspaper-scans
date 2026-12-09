"""Lower-resolution Haiku page screen: does recall of local-report pages hold? (cost lever D, notes/cost_levers_test.md)

Production (scripts/markets/haiku_screen.py): the page fetched at WIDTH 2300 px, cut into an overview (OVERVIEW_PX
1600, with a grid) and four overlapping quarters; one Haiku call per page. Variants change WIDTH (the quarters'
resolution) and OVERVIEW_PX. Each page is fetched once from LoC at 2300 px wide (grayscale, cached) and resized to
the variant's WIDTH locally, then cut and classified with haiku_screen's own cut_views() and classify().

Pages:
  - the screen test (data/markets/screen_test/, 50 issues, 334 pages; gold = a full-resolution read of every tile,
    scored as scripts/markets/screen_test/score.py does): recall of local pages and false alarms;
  - the local-report pages of the cost-lever Sonnet set (cost_levers.py: pages holding rows both stored readings
    agree on): recall only.

  python3 scripts/experiments/screen_res.py fetch [--par 3]
  python3 scripts/experiments/screen_res.py run W OV REP [--par 4]    e.g. run 2300 1600 1 (production), run 1600 1600 1
  python3 scripts/experiments/screen_res.py score                     -> output/cost_tests/screen_res_results.json
Work dir: $COST_LEVERS_DIR/screen (MARKET_STAGED_IMAGES=0).
"""
import argparse, collections, concurrent.futures as cf, glob, json, os, sys
from pathlib import Path

os.environ.setdefault("MARKET_STAGED_IMAGES", "0")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "markets")]
import haiku_screen as hs  # noqa: E402

G = Path(os.environ.get("COST_LEVERS_DIR", str(ROOT / "work" / "cost_tests" / "cost_levers"))) / "screen"
ST = ROOT / "data" / "markets" / "screen_test"
OUT = ROOT / "output" / "cost_tests" / "screen_res_results.json"
FULL = 2300


def gold_screen_test():
    """[(issue, page dict, gold label)] for every page of the screen test (score.py's rule: the reports list wins)"""
    out = []
    for d in sorted(ST.iterdir()):
        P, Gd = json.load(open(d / "params.json")), json.load(open(d / "issue.json"))
        g = {p["page_seq"]: p.get("market_report", "none") for p in Gd.get("pages", [])}
        for r in Gd.get("reports", []):
            s, cur = r["page_seq"], g.get(r["page_seq"], "none")
            kind = "distant" if r.get("distant") else "local"
            if kind == "local" and not r.get("rows"):
                continue
            g[s] = kind if cur in ("none", kind) else "both"
        for pg in P["pages"]:
            out.append(("screen_test", P["task_id"], pg, g.get(pg["page_seq"], "none")))
    return out


def gold_levers():
    """local-report pages of the cost-lever set: pages of reports holding >= 1 agreed (target) row"""
    sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
    import cost_levers as cl
    out = []
    for tid in cl.ids():
        f = cl.G / "readings" / f"{tid}.json"
        if not f.exists():
            continue
        R = json.load(open(f))
        reps = (R["first"] or {}).get("reports") or []
        pages = sorted({reps[i]["page_seq"] for _, _, i, _ in cl.target_rows(tid)})
        P = json.load(open(cl.G / "kit_full" / tid / "params.json")) if (cl.G / "kit_full" / tid / "params.json").exists() \
            else cl.sg.show(f"tasks/params/{tid}.json")
        by = {pg["page_seq"]: pg for pg in P["pages"]}
        out += [("levers", tid, by[s], "local") for s in pages if s in by]
    return out


def pages():
    return gold_screen_test() + gold_levers()


def raw_path(pg):
    return G / "raw" / f"{pg['page_id']}.jpg"


def fetch_one(pg):
    """the page at 2300 px wide, grayscale (as page_views makes it before cutting)"""
    f = raw_path(pg)
    if f.exists():
        return pg["page_id"], "cached"
    f.parent.mkdir(parents=True, exist_ok=True)
    F = hs._fetcher()
    pd = str(G / "pages")
    with hs._FLOCK:
        base, _ = F.page_service(pg, pd)
    if not base:
        return pg["page_id"], "no service"
    b = F.get(f"{base}/full/{FULL},/0/default.jpg", tries=3)
    if b is None:
        svc, _, _ = F.resolve_service(base)
        b = F.get(f"{svc}/full/{FULL},/0/default.jpg", tries=3) if svc else None
    if b is None:
        return pg["page_id"], "FAILED"
    import io
    from PIL import Image
    Image.open(io.BytesIO(b)).convert("L").save(f, quality=90)
    return pg["page_id"], "ok"


def fetch(a):
    with cf.ThreadPoolExecutor(a.par) as ex:
        for pid, s in ex.map(fetch_one, [p for _, _, p, _ in pages()]):
            print("fetch", pid, s, flush=True)


def run_one(w, ov, rep, set_, tid, pg):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    A = G / "runs" / f"w{w}_ov{ov}_r{rep}"
    out = A / f"{pg['page_id']}.json"
    if out.exists():
        return
    if not raw_path(pg).exists():
        return
    d = G / "views" / f"w{w}_ov{ov}" / pg["page_id"]
    names = ["overview.jpg"] + [f"q_{q}.jpg" for q in hs.QUARTERS]
    paths = [str(d / n) for n in names]
    if not all(os.path.exists(p) for p in paths):
        d.mkdir(parents=True, exist_ok=True)
        im = Image.open(raw_path(pg)).convert("L")
        if w != FULL:
            im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        hs.cut_views(im, paths)
    v = hs.classify(paths, pg)
    A.mkdir(parents=True, exist_ok=True)
    json.dump({"set": set_, "issue": tid, "page_seq": pg["page_seq"], "verdict": v,
               "error": None if v else hs.last_failure()}, open(out, "w"))


def run(a):
    hs.OVERVIEW_PX = a.ov
    ps = pages()
    with cf.ThreadPoolExecutor(a.par) as ex:
        list(ex.map(lambda x: run_one(a.w, a.ov, a.rep, x[0], x[1], x[2]), ps))
    print("done", a.w, a.ov, a.rep, len(ps))


def score(a):
    ps = pages()
    gold = {p["page_id"]: (s, t, g) for s, t, p, g in ps}
    res = {}
    for A in sorted((G / "runs").glob("w*_r*")):
        R = {Path(f).stem: json.load(open(f)) for f in glob.glob(str(A / "*.json"))}
        st = collections.Counter()
        missed = []
        cost = toks = n = 0
        for pid, (s, t, g) in gold.items():
            r = R.get(pid)
            if not r:
                st["not_run"] += 1
                continue
            v = r["verdict"]
            if not v:
                st["failed"] += 1
                continue
            n += 1
            cost += v["cost_usd"]; toks += v["tokens"]
            loc = v["market_report"] in ("local", "both")
            gl = g in ("local", "both")
            st[f"{s}_pages"] += 1
            if gl:
                st[f"{s}_pos"] += 1
                st[f"{s}_tp"] += loc
                if not loc:
                    missed.append(f"{t} p{r['page_seq']}")
            elif s == "screen_test":
                st["screen_test_fa"] += loc
                st["screen_test_any_fa"] += v["market_report"] != "none" and g == "none"
        pos = st["screen_test_pos"] + st["levers_pos"]
        tp = st["screen_test_tp"] + st["levers_tp"]
        res[A.name] = dict(counts=dict(st), recall=f"{tp}/{pos}", missed=sorted(missed), pages_scored=n,
                           usd_per_page=cost / max(1, n), tokens_per_page=toks / max(1, n))
        print(f"{A.name:18} recall screen_test {st['screen_test_tp']}/{st['screen_test_pos']} levers "
              f"{st['levers_tp']}/{st['levers_pos']} all {tp}/{pos}  false alarms {st['screen_test_fa']} "
              f"(of {st['screen_test_pages'] - st['screen_test_pos']})  failed {st['failed']}  "
              f"${cost / max(1, n):.5f}/page {toks / max(1, n):.0f} tok/page")
    json.dump(res, open(OUT, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("fetch"); f.add_argument("--par", type=int, default=3)
    r = sp.add_parser("run"); r.add_argument("w", type=int); r.add_argument("ov", type=int); r.add_argument("rep", type=int)
    r.add_argument("--par", type=int, default=4)
    sp.add_parser("score")
    a = ap.parse_args()
    {"fetch": fetch, "run": run, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()
