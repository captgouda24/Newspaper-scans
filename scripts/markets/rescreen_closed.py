#!/usr/bin/env python3
"""Re-screen the empty issues of closed paper-decades of market_local with the Haiku page screen, on every page, and
reopen any decade where it finds a local market report.

Why (notes/sampling_check.md, 2026-12-08): 27% (CI 17-38%) of issues the pipeline called empty carry a local market
column when every page is read; none of those misses had been through the Haiku screen, and only 7 of 1,165 issues in
closed decades had been. Most decades were closed by the OCR keyword screen alone (and before CLOSE_AFTER was raised
to 8, after 4 issues).

Target: every paper-decade whose sample is read without a local report (era_status "closed" or "extend"), and in it
every finished first reading (not _R) that was not already Haiku-screened on all its pages. Order: foreign-language
papers first (the OCR screen is blind to them), then ordinary papers, non-commercial papers last
(data/markets/noncommercial_papers.csv). Within a decade the issues go in a seeded random order and the decade stops
at its first local page (one is enough to reopen it).

Per page: one image (staged on Hugging Face, else one IIIF request paced by scripts/loc_rate.py through the SHARED
limiter file of the live run: pass LOC_RATE_FILE=<main checkout>/work/loc-rate.json) and one Haiku call
(scripts/markets/haiku_screen.py), about $0.002.

  QUEUE_WORKTREE=<read-only copy of queue-state> LOC_RATE_FILE=.../work/loc-rate.json \\
    python3 scripts/markets/rescreen_closed.py run --budget 15        # resumable: skips issues already screened
  python3 scripts/markets/rescreen_closed.py summary                  # writes reopen.json from the results

Output (data/markets/rescreen/):
  rescreen_issues.jsonl  one line per screened issue: issue, era, pages, verdicts per page, local pages, cost
  reopen.json            {era: {"issues": [...], "pages": {issue: [seq, ...]}}} for decades with a local page at
                         confidence high or medium. scripts/queue.py reads it: those decades are open again, and their
                         hit issues are offered for a second reading (<id>_R) like the checks/ issues.
"""
import argparse, collections, concurrent.futures, csv, json, os, random, sys, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
OUT = ROOT / "data" / "markets" / "rescreen"
ISSUES = OUT / "rescreen_issues.jsonl"
REOPEN = OUT / "reopen.json"
WORK = ROOT / "work" / "rescreen"
SEED = 20261208
import re
GOOD_IIIF = re.compile(r"service:ndnp:[a-z]+:batch_[a-z0-9_]+:data:[a-z0-9]+:[0-9a-z]+:\d{10}:\d{4}$", re.I)   # as feeder.py
_W = threading.Lock()


def _queue():
    import importlib.util
    spec = importlib.util.spec_from_file_location("queue_mod", ROOT / "scripts" / "queue.py")
    Q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(Q)
    return Q


def noncommercial():
    f = ROOT / "data" / "markets" / "noncommercial_papers.csv"
    return {r["lccn"] for r in csv.DictReader(open(f, encoding="utf-8"))} if f.exists() else set()


def foreign(lccn):
    import ocr_quality
    langs = [x.strip() for x in (ocr_quality.title_language(lccn) or "").split(",") if x.strip()]
    return any(x != "English" for x in langs)


def all_records():
    """Every record in rescreen_issues.jsonl, in order (an issue retried for failed pages has several)."""
    out = []
    if ISSUES.exists():
        for line in open(ISSUES, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def done_screened():
    """Issues already in rescreen_issues.jsonl (resume): the latest record of each."""
    return {j["issue"]: j for j in all_records()}


def total_spent():
    """USD spent on the re-screen so far: every record, retries included."""
    return sum(r.get("cost_usd") or 0 for r in all_records())


def append_record(rec):
    """Append one line; first end a line cut short by an interrupted run, so the new record is not glued to it."""
    with open(ISSUES, "a+b") as fh:
        fh.seek(0, 2)
        if fh.tell():
            fh.seek(-1, 2)
            if fh.read(1) != b"\n":
                fh.write(b"\n")
        fh.write((json.dumps(rec) + "\n").encode("utf-8"))


def full_haiku(reg, n_pages):
    h = (reg or {}).get("haiku_screen") or {}
    return bool(h) and len(h.get("screened") or []) >= n_pages and not h.get("failed")


def plan(Q):
    """[(era, [issue, ...])] in screening order, and {issue: page dicts}."""
    src = Q.read_json(Q.WT / "tasks" / "sources" / "markets_local.json")
    st = Q.era_status(src)
    target = {e for e, v in st.items() if v in ("closed", "extend")}
    titles = Q.read_json(Q.WT / src["titles"]) or {}
    rows = {}
    for r in Q._source_rows(src):            # batch and page count of each issue
        e = r["era"].removeprefix("m:")
        if e in target:
            rows[Q._source_tid(r, 1, src)] = r
    by_era, pages = collections.defaultdict(list), {}
    tids = []
    for f in sorted((Q.WT / "done").glob("ML_*.json")):
        tid = f.stem
        if tid.endswith("_R"):
            continue
        p = tid.split("_")
        if f"{p[1]}:{int(p[2][:4]) // 10 * 10}" in target:
            tids.append(tid)
    # the regions files in one batch (archived tasks: one archive file at a time, not one per issue)
    regs = dict(zip(tids, Q.read_jsons([Q.WT / "results" / "market_local" / t / "regions.json" for t in tids])))
    for tid in tids:
        p = tid.split("_")
        e = f"{p[1]}:{int(p[2][:4]) // 10 * 10}"
        reg = regs.get(tid) or {}
        r = rows.get(tid)
        n = int(r["n_pages"]) if r else len(reg.get("pages") or [])
        if not n or full_haiku(reg, n):
            continue                          # already screened by Haiku on every page
        # only well-formed addresses (bulk OCR files carry some that 404; feeder.GOOD_IIIF); else loc.gov resolves it
        base = {pg["page_seq"]: pg.get("iiif_base") for pg in reg.get("pages") or []
                if GOOD_IIIF.search(pg.get("iiif_base") or "")}
        ti = titles.get(p[1], {})
        ed = int(p[2].split("e")[1])
        d8 = p[2][:8]
        date = f"{d8[:4]}-{d8[4:6]}-{d8[6:]}"
        pages[tid] = [{"page_id": f"{p[1]}_{d8}_e{ed}_s{k:02d}", "lccn": p[1], "paper": ti.get("title", ""),
                       "place": ti.get("city", ""), "state": ti.get("state", ""), "pub_date": date, "edition": ed,
                       "page_seq": k, "issue_n_pages": n, "batch": (r or {}).get("batch", ""),
                       "iiif_base": base.get(k), "resolve": not base.get(k)} for k in range(1, n + 1)]
        by_era[e].append(tid)
    nc = noncommercial()
    rnd = random.Random(SEED)

    def rank(e):
        l = e.split(":")[0]
        return (0 if foreign(l) else 2 if l in nc else 1, e)
    out = []
    for e in sorted(by_era, key=rank):
        ids = sorted(by_era[e])
        rnd.shuffle(ids)
        out.append((e, ids))
    return out, pages, st


_BULK = {}
_BULK_LOCK = threading.Lock()


def bulk_bases(batch):
    """{(issue, seq): iiif_base} from the repo's bulk_regions file of the batch (exact addresses), or {}."""
    import gzip
    with _BULK_LOCK:
        if batch not in _BULK:
            f = ROOT / "data" / "markets" / "bulk_regions" / f"{batch}.jsonl.gz"
            d = {}
            if batch and f.exists():
                for line in gzip.open(f, "rt", encoding="utf-8"):
                    j = json.loads(line)
                    for pg in j.get("pages") or []:
                        if GOOD_IIIF.search(pg.get("iiif_base") or ""):
                            d[(j["issue"], pg["page_seq"])] = pg["iiif_base"]
            _BULK[batch] = d
        return _BULK[batch]


def resolve_pages(tid, pg, pages_dir):
    """Give every page an IIIF address before the screen: from the bulk OCR files in the repo, else one loc.gov issue
    lookup in THIS thread (haiku_screen.page_views does it under a process-wide lock, which made the issues of all
    threads wait for each other's lookups)."""
    import haiku_screen
    bb = bulk_bases(pg[0].get("batch"))
    for p in pg:
        if p.get("resolve") and bb.get((tid, p["page_seq"])):
            p["iiif_base"], p["resolve"] = bb[(tid, p["page_seq"])], False
    if any(p.get("resolve") for p in pg):
        os.makedirs(pages_dir, exist_ok=True)
        svc, _ = haiku_screen._fetcher().resolve_issue(pg[0], pages_dir)
        for p in pg:
            k = p["page_seq"] - 1
            if svc and k < len(svc) and svc[k]:
                p["iiif_base"], p["resolve"] = svc[k], False
    return pg


def screen_one(tid, pg, jobs):
    import haiku_screen
    W = WORK / tid
    W.mkdir(parents=True, exist_ok=True)
    pg = resolve_pages(tid, pg, str(W / "pages"))
    P = W / "params.json"
    P.write_text(json.dumps({"task_id": tid, "pages": pg}, indent=1))
    t0 = time.time()
    try:
        scr = haiku_screen.screen_issue(str(P), str(W), pages=None, jobs=jobs)
    finally:            # the page views are not kept (2 MB an issue; the disk is shared with the live run)
        import glob, shutil
        for d in glob.glob(str(W / "pages" / "*" / "screen")):
            shutil.rmtree(d, ignore_errors=True)
    v = scr.get("pages") or {}
    local = sorted(int(s) for s, x in v.items() if x and x["market_report"] in ("local", "both"))
    return {"issue": tid, "n_pages": len(pg), "screened": sorted(int(s) for s, x in v.items() if x),
            "failed": sorted(int(s) for s, x in v.items() if not x), "local_pages": local,
            "verdicts": v, "cost_usd": scr.get("cost_usd", 0.0), "seconds": round(time.time() - t0, 1),
            "model": scr.get("model"), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def is_hit(rec, strong=True):
    for s in rec.get("local_pages") or []:
        x = (rec.get("verdicts") or {}).get(str(s)) or {}
        if not strong or x.get("confidence") in ("high", "medium"):
            return True
    return False


def cmd_run(a):
    Q = _queue()
    order, pages, _ = plan(Q)
    done = done_screened()
    spent = total_spent()
    hit_eras = {r["era"] for r in done.values() if is_hit(r)}
    n_pages = sum(len(pages[t]) for _, ids in order for t in ids if t not in done or done[t].get("failed"))
    print(f"{len(order)} decades, {sum(len(i) for _, i in order)} issues to screen ({n_pages} pages not yet done); "
          f"already spent ${spent:.2f}, {len(hit_eras)} decades hit", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    state = {"spent": spent, "stop": False}

    def era_job(e, ids):
        for tid in ids:
            with _W:
                if state["stop"] or e in hit_eras:
                    return
                if state["spent"] >= a.budget:
                    state["stop"] = True
                    return
            if tid in done and not done[tid].get("failed"):
                continue                      # screened already (pages that failed are tried again)
            try:
                rec = screen_one(tid, pages[tid], a.page_jobs)
            except Exception as ex:
                print(f"{tid}: {type(ex).__name__}: {ex}", flush=True)
                continue
            rec["era"] = e
            with _W:
                state["spent"] += rec["cost_usd"] or 0
                append_record(rec)
                if is_hit(rec):
                    hit_eras.add(e)
                print(f"{tid} {e}: {len(rec['screened'])}/{rec['n_pages']} pages, local {rec['local_pages']}, "
                      f"${rec['cost_usd']:.4f}, {rec['seconds']} s | spent ${state['spent']:.2f}, "
                      f"{len(hit_eras)} decades hit", flush=True)

    with concurrent.futures.ThreadPoolExecutor(a.eras) as ex:
        for f in [ex.submit(era_job, e, ids) for e, ids in order[: a.limit or None]]:
            f.result()
    write_reopen()
    print(f"DONE: spent ${state['spent']:.2f}; {len(hit_eras)} decades to reopen", flush=True)


def write_reopen():
    out = {}
    for rec in done_screened().values():
        if is_hit(rec):
            o = out.setdefault(rec["era"], {"issues": [], "pages": {}})
            o["issues"].append(rec["issue"])
            o["pages"][rec["issue"]] = rec["local_pages"]
    REOPEN.parent.mkdir(parents=True, exist_ok=True)
    REOPEN.write_text(json.dumps(dict(sorted(out.items())), indent=1) + "\n")
    return out


def cmd_summary(a):
    recs = done_screened()
    out = write_reopen()
    nc = noncommercial()
    eras = collections.defaultdict(list)
    for r in recs.values():
        eras[r["era"]].append(r)
    kinds = collections.Counter()
    for e, rs in eras.items():
        l = e.split(":")[0]
        k = "foreign" if foreign(l) else "noncommercial" if l in nc else "ordinary"
        kinds[(k, "screened")] += 1
        kinds[(k, "reopened")] += e in out
    print(json.dumps({"issues": len(recs), "pages": sum(len(r["screened"]) for r in recs.values()),
                      "pages_failed": sum(len(r["failed"]) for r in recs.values()),
                      "cost_usd": round(total_spent(), 2),
                      "decades_screened": len(eras), "decades_reopened": len(out),
                      "weak_hits_not_reopened": sum(1 for r in recs.values() if is_hit(r, False) and not is_hit(r)),
                      "by_kind": {f"{k}/{w}": n for (k, w), n in sorted(kinds.items())}}, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("--budget", type=float, default=15.0, help="stop starting issues once this many USD are spent")
    r.add_argument("--eras", type=int, default=4, help="decades screened at once")
    r.add_argument("--page-jobs", type=int, default=4, help="pages of one issue screened at once")
    r.add_argument("--limit", type=int, help="only the first N decades (testing)")
    sp.add_parser("summary")
    a = ap.parse_args()
    {"run": cmd_run, "summary": cmd_summary}[a.cmd](a)


if __name__ == "__main__":
    main()
