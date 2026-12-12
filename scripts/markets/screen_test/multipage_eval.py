"""The screen accuracy test (notes/screen_test.md: 15/16 local-report pages
found, 0 false alarms) re-run with the production Haiku screen, one page a call (haiku_screen.classify) against k pages
a call (haiku_screen.classify_many), on the same pages and the same gold labels (data/markets/screen_test_scores.csv).

  python3 scripts/markets/screen_test/multipage_eval.py --cache /tmp/mp_cache --k 1,4 [--haiku-set] [--out R.json]

Page images: haiku_screen.page_views (Hugging Face staging, else loc.gov through scripts/loc_rate.py), cached in
--cache. Positive = the page has a LOCAL market report (gold "local" or "both"); recall = flagged / gold positives,
false alarms = flagged pages that are not gold positives. --haiku-set: only the 223 pages the 2026-12-08 test scored
for Haiku (16 local); default: all 334 pages (26 local).
"""
import argparse, concurrent.futures, csv, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import haiku_screen as H  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--k", default="1,4")
    ap.add_argument("--haiku-set", action="store_true")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out")
    ap.add_argument("--limit-issues", type=int, default=0)
    ap.add_argument("--chunks", action="store_true", help="groups as the first test (k, k, ..., remainder)")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(ROOT / "data" / "markets" / "screen_test_scores.csv")))
    if a.haiku_set:
        rows = [r for r in rows if r["lowres_haiku_local"] != ""]
    gold = {(r["issue"], int(r["page_seq"])): r for r in rows}
    issues = sorted({r["issue"] for r in rows})[: a.limit_issues or None]
    pages = {}
    for iss in issues:
        P = json.load(open(ROOT / "data" / "markets" / "screen_test" / iss / "params.json"))
        pages[iss] = [pg for pg in P["pages"] if (iss, pg["page_seq"]) in gold]

    # 1. views, once (cached)
    t0 = time.time()

    def views(item):
        iss, pg = item
        d = os.path.join(a.cache, iss, "pages")
        os.makedirs(d, exist_ok=True)
        try:
            return item, H.page_views(pg, d)
        except Exception as e:
            return item, None
    todo = [(iss, pg) for iss in issues for pg in pages[iss]]
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        V = {(iss, pg["page_seq"]): p for (iss, pg), p in ex.map(views, todo)}
    ok = [k for k, v in V.items() if v]
    print(f"views: {len(ok)}/{len(V)} pages in {time.time() - t0:.0f} s", flush=True)

    # 2. each variant
    results = {}
    for k in [int(x) for x in a.k.split(",")]:
        groups = []
        for iss in issues:
            pgs = [pg for pg in pages[iss] if V.get((iss, pg["page_seq"]))]
            if a.chunks:        # the 2026-12-12 test: k, k, ..., remainder
                groups += [(iss, pgs[i:i + k]) for i in range(0, len(pgs), k)]
            else:               # as production (haiku_screen.screen_issue): even groups, a lone page alone
                groups += [(iss, g) for g in H.groups_of(pgs, k)]

        def run(g):
            iss, pgs = g
            if len(pgs) == 1 and not a.chunks:
                return iss, {pgs[0]["page_seq"]: H.classify(V[(iss, pgs[0]["page_seq"])], pgs[0])}
            if k == 1:
                v = H.classify(V[(iss, pgs[0]["page_seq"])], pgs[0])
                return iss, {pgs[0]["page_seq"]: v}
            return iss, H.classify_many([V[(iss, pg["page_seq"])] for pg in pgs], pgs)
        t1 = time.time()
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
            out = list(ex.map(run, groups))
        secs = time.time() - t1
        verdict = {(iss, s): v for iss, m in out for s, v in m.items()}
        pos = [key for key in verdict if gold[key]["gold_local"] == "True"]
        flag = {key for key, v in verdict.items() if v and v["market_report"] in ("local", "both")}
        anyg = [key for key in verdict if gold[key]["gold_any"] == "True"]
        flag_any = {key for key, v in verdict.items() if v and v["market_report"] != "none"}
        failed = [key for key, v in verdict.items() if not v]
        cost = sum((v or {}).get("cost_usd", 0) for v in verdict.values())
        res = {"k": k, "pages": len(verdict), "calls": len(groups), "issues": len(issues),
               "calls_per_issue": round(len(groups) / len(issues), 2), "seconds": round(secs),
               "local_recall": f"{len(flag & set(pos))}/{len(pos)}",
               "local_false_alarms": len(flag - set(pos)),
               "missed": sorted(f"{i} p{s}" for i, s in set(pos) - flag),
               "false_alarm_pages": sorted(f"{i} p{s}" for i, s in flag - set(pos)),
               "any_recall": f"{len(flag_any & set(anyg))}/{len(anyg)}", "any_false_alarms": len(flag_any - set(anyg)),
               "failed_pages": len(failed), "cost_usd": round(cost, 4),
               "tokens_per_page": round(sum((v or {}).get("tokens", 0) for v in verdict.values()) / max(1, len(verdict)))}
        results[k] = res
        print(json.dumps(res), flush=True)
    if a.out:
        json.dump(results, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
