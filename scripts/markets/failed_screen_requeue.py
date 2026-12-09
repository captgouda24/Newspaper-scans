#!/usr/bin/env python3
"""List the market_local issues finished EMPTY while the Haiku page screen was failing on the reader's machine (every
page failed: the empty verdict came from the OCR keyword screen alone), measure how reliable such OCR-only empty
verdicts are, and write the requeue list that scripts/queue.py offers for a second reading (<id>_R; reopened_hits).

Evidence printed (from the same queue-state snapshot):
  - rescue rate: of first readings on machines where the screen WORKED and the OCR alone found nothing (no OCR
    region, none dropped by the screen, every page with OCR, not a foreign-language paper), the share whose reading
    found local price rows (the screen flagged a page the OCR missed). This is the share of OCR-only empties expected
    to hold a local report;
  - on the papers of the failed-screen empties: the share of issues with local rows on failing machines (OCR only)
    against screened machines, reweighted to the same paper mix.

  python3 -I scripts/markets/failed_screen_requeue.py [--ref origin/queue-state] [--since 2026-12-08T01:27] [--write]
--write writes data/markets/rescreen/requeue_failed_screen.txt (first readings with no second reading yet), with the
issues submitted as read but never read (every model call failed; `finish` sent the untouched placeholder).
"""
import argparse, collections, json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "markets" / "rescreen" / "requeue_failed_screen.txt"
SINCE = "2026-12-08T01:27"      # the Haiku screen went into the feeder (30fe3d8fa0)


def git(*a, **k):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, **k)


def batch(ref, paths):
    """{path: bytes} for the paths that exist at ref (one git cat-file --batch)."""
    p = subprocess.Popen(["git", "-C", str(ROOT), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    import threading
    threading.Thread(target=lambda: (p.stdin.write(("\n".join(f"{ref}:{x}" for x in paths) + "\n").encode()),
                                     p.stdin.close())).start()
    out = {}
    for x in paths:
        hdr = p.stdout.readline().decode().split()
        if len(hdr) < 3 or hdr[-1] == "missing":
            continue
        b = p.stdout.read(int(hdr[2])); p.stdout.read(1)
        out[x] = b
    p.wait()
    return out


def load(ref, since):
    names = git("ls-tree", "--name-only", f"{ref}:done", text=True).stdout.split()
    names = [n for n in names if n.startswith("ML_") and n.endswith(".json")]
    recs = {}
    for path, b in batch(ref, [f"done/{n}" for n in names]).items():
        try:
            d = json.loads(b)
        except ValueError:
            continue
        if d.get("type") == "market_local" and (d.get("done_at") or "") >= since:
            recs[d["task_id"]] = d
    paths = [f"results/market_local/{t}/{f}" for t in recs for f in ("regions.json", "issue.json")]
    got = batch(ref, paths)
    res = {}
    for t in recs:
        try:
            reg = json.loads(got.get(f"results/market_local/{t}/regions.json") or b"{}")
            iss = json.loads(got.get(f"results/market_local/{t}/issue.json") or b"{}")
        except ValueError:
            continue
        res[t] = {"hs": reg.get("haiku_screen"), "src": [r.get("source") for r in reg.get("regions") or []],
                  "noocr": any(p.get("ocr") is False for p in reg.get("pages") or []), "ks": reg.get("keyword_screen"),
                  "local": sum(len(r.get("rows") or []) for r in iss.get("reports") or [] if not r.get("distant")),
                  # the untouched placeholder pre-locate writes: nobody read the issue
                  "placeholder": bool(iss) and not iss.get("reports") and not iss.get("pages_checked")
                  and iss.get("notes") in (None, "")}
    return recs, res


def analyse(recs, res):
    empty = lambda t: "nothing to read" in (recs[t].get("notes") or "")
    first = lambda t: not t.endswith("_R")
    failed = {t for t, o in res.items() if (o["hs"] or {}).get("failed") and not (o["hs"] or {}).get("screened")}
    worked = {t for t, o in res.items() if (o["hs"] or {}).get("screened") and not (o["hs"] or {}).get("failed")}
    fe = sorted(t for t in failed if empty(t))

    def ocr_empty(o):
        return (not o["ks"] and not any(s != "haiku_screen" for s in o["src"]) and not o["hs"].get("ocr_regions_dropped")
                and not o["noocr"])
    oe = [t for t in worked if first(t) and ocr_empty(res[t])]
    rescued = [t for t in oe if res[t]["local"] > 0]
    lc = lambda t: t.split("_")[1]
    papers = {lc(t) for t in fe}
    pa = collections.defaultdict(lambda: [0, 0, 0, 0])
    for t in failed:
        if first(t):
            pa[lc(t)][0] += 1; pa[lc(t)][1] += res[t]["local"] > 0
    for t in worked:
        if first(t) and lc(t) in papers:
            pa[lc(t)][2] += 1; pa[lc(t)][3] += res[t]["local"] > 0
    both = [k for k, v in pa.items() if v[0] and v[2]]
    a = sum(pa[k][0] for k in both); al = sum(pa[k][1] for k in both)
    exp = sum(pa[k][0] * pa[k][3] / pa[k][2] for k in both)
    done = set(recs)
    # submitted as read but never read: every model call failed and `finish` sent the placeholder (fixed 2026-12-09)
    unread = sorted(t for t, o in res.items() if not empty(t) and not recs[t].get("tokens") and o["placeholder"])
    req = sorted({t for t in fe + unread if first(t) and t + "_R" not in done})
    stats = {"failed_screen_issues": len(failed), "failed_screen_empties": len(fe),
             "failed_screen_empties_first": sum(map(first, fe)), "by_who": dict(collections.Counter(recs[t]["who"] for t in fe)),
             "ocr_only_empty_where_screen_worked": len(oe), "of_which_local_rows": len(rescued),
             "rescue_rate": round(len(rescued) / max(len(oe), 1), 3), "same_papers": len(both),
             "local_rate_failing_machines": round(al / max(a, 1), 3),
             "local_rate_screened_reweighted": round(exp / max(a, 1), 3),
             "submitted_unread": len(unread), "submitted_unread_by_who": dict(collections.Counter(recs[t]["who"] for t in unread)),
             "requeue": len(req), "not_requeued_is_R_or_has_R": len(set(fe) | set(unread)) - len(req)}
    return stats, req


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", default="origin/queue-state")
    ap.add_argument("--since", default=SINCE)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    recs, res = load(a.ref, a.since)
    stats, req = analyse(recs, res)
    print(json.dumps(stats, indent=1))
    if a.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        head = (f"# market_local issues finished empty on the OCR alone while the Haiku screen failed on every page, and issues\n"
                f"# submitted as read but never read (every model call failed)\n"
                f"# ({a.ref} done since {a.since}); offered for a second reading (<id>_R) by scripts/queue.py.\n"
                f"# Evidence: {json.dumps({k: stats[k] for k in ('rescue_rate', 'local_rate_failing_machines', 'local_rate_screened_reweighted')})}\n")
        OUT.write_text(head + "\n".join(req) + "\n", encoding="utf-8")
        print(f"wrote {len(req)} ids to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
