#!/usr/bin/env python3
"""Pinned spots: where a paper prints its local market report, learned from finished market_local issues.

Idea: a paper's local report ("Corrected weekly by ...") often sits in the same place in every issue. Once finished
reads agree on that place, a later issue of the paper need only send the reader the OCR candidate region(s) at that
spot, not the distant-market regions (Chicago, New York ...) the OCR screen also flags.

    python3 -I scripts/markets/spots.py table  [--queue DIR] [--out FILE]   # the spot table (stdout or FILE)
    python3 -I scripts/markets/spots.py replay [--queue DIR] [--json FILE]  # Part A stability + no-leakage replay

DIR is a checkout of the queue-state branch (default: $QUEUE_WORKTREE or ~/.newspaper-queue). Nothing is fetched and
no model is called: everything comes from results/market_local/<id>/{issue,regions}.json, tasks/params/<id>.json and
done/<id>.json.

The table is not stored anywhere: scripts/markets/feeder.py derives it from the queue worktree it already reads (as it
does for a paper's usual pages), cached for 10 minutes, so a new spot (or a new contradiction) takes effect as soon as
the reads behind it are finished, and no committed file can go stale. `table` prints the same table for a look.

A spot is (paper, issue page count, page_seq, boxes). It exists only when
  * at least MIN_AGREE issues of that paper with the same page count had a local report (rows, not distant), and
  * EVERY such issue has a local report that agrees with the others (same page, centres within AGREE_CD of the
    cluster's first box, or IoU >= AGREE_IOU): one contradicting read and the paper is never pinned at that page count.
Boxes are all local-report boxes of those issues (so a second recurring report, e.g. live stock, is kept too).
The filter keeps the OCR candidate regions that overlap a spot box (grown by MARGIN); if none does, it keeps every
region (safe fallback). Pages without OCR are sent as overviews as before. Issues of another page count: no pinning.
"""
import argparse, collections, json, os, re, sys
from pathlib import Path

MIN_AGREE = 3       # issues that must agree before a paper is pinned (replay at 2 and 3: one secondary report lost each;
#                     at 4: none lost but almost nothing pinned; output/cost_tests/pinned_spots.md)
AGREE_CD = 0.10     # page fractions between report centres counted as "the same place"
AGREE_IOU = 0.30
MARGIN = 0.03       # spot boxes are grown by this before testing overlap with an OCR region
PAD_X, PAD_Y, PAD_UP = 0.01, 0.10, 0.10   # zoom padding (prefetch_zooms.py): a report counts as seen if it touches a padded zoom
TOK_PER_ZOOM = 900  # image tokens of a pre-fetched zoom: full-size reader zooms measure ~1,600 (w*h/750); at 75% ~900


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def cdist(a, b):
    return (((a[0] + a[2]) - (b[0] + b[2])) ** 2 + ((a[1] + a[3]) - (b[1] + b[3])) ** 2) ** 0.5 / 2


def touches(a, b, m=0.0):
    return a[0] - m < b[2] and b[0] - m < a[2] and a[1] - m < b[3] and b[1] - m < a[3]


def agree(a, b):
    return cdist(a, b) <= AGREE_CD or iou(a, b) >= AGREE_IOU


def zoom_box(r):
    x0, y0, x1, y1 = r["box"]
    return [max(0.0, x0 - PAD_X), max(0.0, y0 - PAD_UP), min(1.0, x1 + PAD_X), min(1.0, y1 + PAD_Y)]


def local_reports(issue_json):
    return [r for r in issue_json.get("reports") or []
            if not r.get("distant") and r.get("rows") and isinstance(r.get("bbox"), list) and len(r["bbox"]) == 4]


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


def queue_dir(arg=None):
    return queue_view_path(arg or os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))


def load(qdir, with_regions=True):
    """Finished market_local issues: [{id, lccn, date, n_pages, done_at, local, reports, regions...}], one per issue
    (a re-read *_R is used only when the first read has no result)."""
    qdir = queue_view_path(qdir)
    rdir = qdir / "results" / "market_local"
    out = []
    ds = sorted(rdir.glob("ML_*"))
    names = {d.name for d in ds}
    ds = [d for d in ds if not (d.name.endswith("_R") and d.name.removesuffix("_R") in names)]
    # every file in one batch per kind (a queue folder: archived tasks are read one archive file at a time)
    rd = sys.modules["newspaper_queue_view"].read_texts if "newspaper_queue_view" in sys.modules else (
        lambda ps, **k: [p.read_text(encoding="utf-8") if p.exists() else None for p in ps])
    T = {"issue": rd([d / "issue.json" for d in ds], encoding="utf-8"),
         "params": rd([qdir / "tasks" / "params" / f"{d.name}.json" for d in ds], encoding="utf-8"),
         "done": rd([qdir / "done" / f"{d.name}.json" for d in ds], encoding="utf-8"),
         "regions": rd([d / "regions.json" for d in ds], encoding="utf-8") if with_regions else [None] * len(ds)}
    for i, d in enumerate(ds):
        try:
            j = json.loads(T["issue"][i])
            p = json.loads(T["params"][i])
        except Exception:
            continue
        pg = p["pages"][0]
        rec = {"id": d.name, "lccn": pg["lccn"], "date": pg["pub_date"],
               "n_pages": pg.get("issue_n_pages") or len(p["pages"]), "paper": pg.get("paper", ""),
               "local": local_reports(j), "reports": j.get("reports") or [], "done_at": ""}
        try:
            rec["done_at"] = json.loads(T["done"][i])["done_at"]
        except Exception:
            pass
        if with_regions:
            try:
                g = json.loads(T["regions"][i])
            except Exception:
                g = {}
            rec["regions"] = g.get("regions") or []
            rec["pages_without_ocr"] = g.get("pages_without_ocr") or []
        out.append(rec)
    out.sort(key=lambda r: (r["done_at"], r["id"]))
    return out


def learn(history):
    """The spots one paper's finished issues support: {n_pages: {"page_seq", "boxes", "n", "issues"}}.
    `history`: that paper's finished issues (any order). A page count with a contradicting read gets no spot."""
    by_n = collections.defaultdict(list)
    for h in history:
        if h["local"]:
            by_n[h["n_pages"]].append(h)
    spots = {}
    for n, hs in by_n.items():
        if len(hs) < MIN_AGREE:
            continue
        hs = sorted(hs, key=lambda h: h["date"])
        best = None
        for anchor in hs[0]["local"]:     # the cluster must contain one report of every issue: try each of the first's
            ok = all(any(r["page_seq"] == anchor["page_seq"] and agree(r["bbox"], anchor["bbox"]) for r in h["local"])
                     for h in hs[1:])
            if ok:
                best = anchor
                break
        if best is None:
            continue
        boxes = [r["bbox"] for h in hs for r in h["local"] if r["page_seq"] == best["page_seq"]]
        spots[n] = {"page_seq": best["page_seq"], "boxes": boxes, "n": len(hs),
                    "issues": [h["id"] for h in hs],
                    "other_pages": sorted({r["page_seq"] for h in hs for r in h["local"]} - {best["page_seq"]})}
    return spots


def table(issues):
    by = collections.defaultdict(list)
    for r in issues:
        by[r["lccn"]].append(r)
    return {l: s for l, hs in sorted(by.items()) if (s := learn(hs))}


def pin(reg, spot):
    """Filter regions.json content `reg` to the spot. Returns (new reg, dropped count). Keeps everything when no
    candidate region overlaps the spot, and every region on a page where the paper also printed local reports."""
    if not spot:
        return reg, 0
    keep_pages = set(spot.get("other_pages") or [])
    regs = reg.get("regions") or []
    hit = [r for r in regs if r["page_seq"] == spot["page_seq"] and any(touches(r["box"], b, MARGIN) for b in spot["boxes"])]
    if not hit:
        return {**reg, "pin": {"page_seq": spot["page_seq"], "fallback": "no region at the spot", "dropped": 0}}, 0
    kept = [r for r in regs if r in hit or r["page_seq"] in keep_pages]
    return ({**reg, "regions": kept, "pin": {"page_seq": spot["page_seq"], "learned_from": spot["n"],
                                             "dropped": len(regs) - len(kept)}}, len(regs) - len(kept))


def seen(rep, regions, pages_without_ocr):
    """True if a report touches a (padded) zoom of one of `regions`, or lies on a page sent whole."""
    if rep["page_seq"] in pages_without_ocr:
        return True
    return any(r["page_seq"] == rep["page_seq"] and touches(zoom_box(r), rep["bbox"]) for r in regions)


# ---------------------------------------------------------------- analysis (Part A) and replay (Part B)
WEEKLY = re.compile(r"correct\w*[^\n]{0,40}?\b(weekly|every\s+week|each\s+week)\b|\bweekly\b[^\n]{0,30}correct|"
                    r"(revised|corrected)\s+(every|each)\s+(week|mon|tues|wednes|thurs|fri|satur)", re.I)
WEEKDAY = re.compile(r"correct\w*\s+(every\s+|each\s+|on\s+)?(mon|tues|wednes|thurs|fri|satur|sun)day", re.I)
OCR_WEEKLY = re.compile(r"c[o0]rr?ect\w*\W{0,3}w\w{2,5}", re.I)   # "CORRECTED WXKXT.T": OCR of "corrected weekly"


def stability(issues):
    """Consecutive (by date) pairs of a paper's issues with a local report: page and box agreement."""
    by = collections.defaultdict(list)
    for r in issues:
        if r["local"]:
            by[r["lccn"]].append(r)
    pairs = []
    for l, hs in by.items():
        hs.sort(key=lambda h: h["date"])
        for a, b in zip(hs, hs[1:]):
            same = [(iou(x["bbox"], y["bbox"]), cdist(x["bbox"], y["bbox"])) for x in a["local"] for y in b["local"]
                    if x["page_seq"] == y["page_seq"]]
            rel = {x["page_seq"] - a["n_pages"] for x in a["local"]} & {y["page_seq"] - b["n_pages"] for y in b["local"]}
            pairs.append({"lccn": l, "a": a["id"], "b": b["id"], "same_n_pages": a["n_pages"] == b["n_pages"],
                          "n_pages": [a["n_pages"], b["n_pages"]], "same_page": bool(same), "same_rel_page": bool(rel),
                          "iou": round(max((s[0] for s in same), default=0.0), 3),
                          "cdist": round(min((s[1] for s in same), default=1.0), 3),
                          "years": int(b["date"][:4]) - int(a["date"][:4]), "era": int(a["date"][:3]) * 10})
    return pairs


def summarize_pairs(ps):
    n = len(ps)
    if not n:
        return {"pairs": 0}
    ious = sorted(p["iou"] for p in ps)
    return {"pairs": n, "same_page": round(sum(p["same_page"] for p in ps) / n, 3),
            "same_rel_page": round(sum(p["same_rel_page"] for p in ps) / n, 3),
            "iou_ge_0.3": round(sum(p["iou"] >= 0.3 for p in ps) / n, 3),
            "cdist_le_0.10": round(sum(p["cdist"] <= 0.10 for p in ps) / n, 3),
            "agree": round(sum(p["cdist"] <= AGREE_CD or p["iou"] >= AGREE_IOU for p in ps) / n, 3),
            "median_iou": ious[n // 2],
            "median_cdist_same_page": sorted(p["cdist"] for p in ps if p["same_page"])[sum(p["same_page"] for p in ps) // 2]
            if any(p["same_page"] for p in ps) else None}


def extra_regions(issues):
    """Issues with a local report: how many of their regions show no local report (distant or nothing)."""
    out = {"issues": 0, "with_other_regions": 0, "regions": 0, "other_regions": 0}
    for r in issues:
        if not r["local"] or not r["regions"]:
            continue
        out["issues"] += 1
        other = [g for g in r["regions"] if not any(rep["page_seq"] == g["page_seq"] and touches(zoom_box(g), rep["bbox"])
                                                    for rep in r["local"])]
        out["regions"] += len(r["regions"]); out["other_regions"] += len(other)
        out["with_other_regions"] += bool(other)
    out["tokens_upper_bound"] = out["other_regions"] * TOK_PER_ZOOM
    return out


def weekly_phrases(issues):
    hits = collections.defaultdict(lambda: {"paper": "", "issues": set(), "kinds": collections.Counter(), "examples": []})
    for r in issues:
        texts = [("report", " | ".join(str(rep.get(k) or "") for k in ("heading", "date_text", "source_text", "note")))
                 for rep in r["local"]]
        texts += [("ocr_hint", g.get("ocr_hint") or "") for g in r.get("regions") or []]
        for kind, t in texts:
            k = ("weekly" if WEEKLY.search(t) else "weekday" if WEEKDAY.search(t)
                 else "ocr_weekly?" if kind == "ocr_hint" and OCR_WEEKLY.search(t) else None)
            if not k:
                continue
            h = hits[r["lccn"]]
            h["paper"] = r["paper"]; h["issues"].add(r["id"]); h["kinds"][f"{kind}:{k}"] += 1
            if len(h["examples"]) < 2:
                m = (WEEKLY.search(t) or WEEKDAY.search(t) or OCR_WEEKLY.search(t))
                h["examples"].append(t[max(0, m.start() - 30): m.end() + 30].replace("\n", " "))
    return {l: {"paper": h["paper"], "issues": len(h["issues"]), "kinds": dict(h["kinds"]), "examples": h["examples"]}
            for l, h in sorted(hits.items(), key=lambda kv: -len(kv[1]["issues"]))}


def replay(issues):
    """For each finished issue, filter its regions with the spots learned from issues finished BEFORE it."""
    rows, done = [], collections.defaultdict(list)
    for r in issues:
        spot = learn(done[r["lccn"]]).get(r["n_pages"])
        done[r["lccn"]].append(r)
        if not spot or not r["regions"]:
            continue
        new, dropped = pin({"regions": r["regions"], "pages_without_ocr": r["pages_without_ocr"]}, spot)
        dist = [x for x in r["reports"] if x.get("distant")]
        row = {"id": r["id"], "lccn": r["lccn"], "regions": len(r["regions"]), "dropped": dropped,
               "fallback": bool(new["pin"].get("fallback")), "local_reports": 0, "local_seen_before": 0,
               "local_kept": 0, "lost": [], "distant_only": bool(dist) and not r["local"], "no_report": not r["reports"]}
        for rep in r["local"]:
            row["local_reports"] += 1
            if seen(rep, r["regions"], r["pages_without_ocr"]):
                row["local_seen_before"] += 1
                if seen(rep, new["regions"], r["pages_without_ocr"]):
                    row["local_kept"] += 1
                else:
                    row["lost"].append({"page_seq": rep["page_seq"], "bbox": rep["bbox"], "heading": rep.get("heading"),
                                        "rows": len(rep["rows"])})
        rows.append(row)
    return rows


def summarize_replay(rows):
    def s(rs):
        seen_b = sum(r["local_seen_before"] for r in rs); kept = sum(r["local_kept"] for r in rs)
        return {"issues": len(rs), "regions": sum(r["regions"] for r in rs), "dropped": sum(r["dropped"] for r in rs),
                "fallbacks": sum(r["fallback"] for r in rs), "local_reports": sum(r["local_reports"] for r in rs),
                "local_seen_before": seen_b, "local_kept": kept,
                "local_kept_share": round(kept / seen_b, 4) if seen_b else None,
                "rows_lost": sum(x["rows"] for r in rs for x in r["lost"]),
                "tokens_saved": sum(r["dropped"] for r in rs) * TOK_PER_ZOOM}
    return {"all_pinned_issues": s(rows), "with_local": s([r for r in rows if r["local_reports"]]),
            "distant_only": s([r for r in rows if r["distant_only"]]),
            "no_report": s([r for r in rows if r["no_report"]])}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["table", "replay"])
    ap.add_argument("--queue", help="queue-state checkout (default $QUEUE_WORKTREE or ~/.newspaper-queue)")
    ap.add_argument("--out", help="table: write here instead of stdout")
    ap.add_argument("--json", help="replay: write the full results here")
    ap.add_argument("--min-agree", type=int, default=MIN_AGREE)
    a = ap.parse_args()
    globals()["MIN_AGREE"] = a.min_agree
    issues = load(queue_dir(a.queue))
    if a.cmd == "table":
        t = table(issues)
        txt = json.dumps(t, indent=1)
        (open(a.out, "w", encoding="utf-8").write(txt + "\n") if a.out else print(txt))
        print(f"{len(t)} papers with a spot (MIN_AGREE={MIN_AGREE})", file=sys.stderr)
        return
    pairs = stability(issues)
    by_era = collections.defaultdict(list); by_paper = collections.defaultdict(list)
    for p in pairs:
        by_era[p["era"]].append(p); by_paper[p["lccn"]].append(p)
    same_n = [p for p in pairs if p["same_n_pages"]]
    res = {"params": {"MIN_AGREE": MIN_AGREE, "AGREE_CD": AGREE_CD, "AGREE_IOU": AGREE_IOU, "MARGIN": MARGIN,
                      "TOK_PER_ZOOM": TOK_PER_ZOOM},
           "issues": len(issues), "issues_with_local": sum(bool(r["local"]) for r in issues),
           "papers_with_2plus_local": sum(1 for v in collections.Counter(r["lccn"] for r in issues if r["local"]).values() if v >= 2),
           "stability": {"all": summarize_pairs(pairs), "same_n_pages": summarize_pairs(same_n),
                         "different_n_pages": summarize_pairs([p for p in pairs if not p["same_n_pages"]]),
                         "same_n_pages_same_year": summarize_pairs([p for p in same_n if p["years"] == 0]),
                         "by_era": {e: summarize_pairs(v) for e, v in sorted(by_era.items())},
                         "by_paper": {l: {"paper": next(r["paper"] for r in issues if r["lccn"] == l), **summarize_pairs(v)}
                                      for l, v in sorted(by_paper.items())}},
           "extra_regions": extra_regions(issues),
           "weekly_phrases": weekly_phrases(issues),
           "replay": {}, "pairs": pairs}
    for k in (2, 3, 4):
        globals()["MIN_AGREE"] = k
        rows = replay(issues)
        res["replay"][f"min_agree_{k}"] = {"summary": summarize_replay(rows), "papers_pinned_at_end": len(table(issues)),
                                           "lost": [r for r in rows if r["lost"]]}
        if k == a.min_agree:
            res["replay_rows"] = rows
    globals()["MIN_AGREE"] = a.min_agree
    res["spot_table_now"] = {l: {str(n): v for n, v in t.items()} for l, t in table(issues).items()}
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1, default=list) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("pairs", "replay_rows", "weekly_phrases")}
                     | {"stability": {k: v for k, v in res["stability"].items() if k != "by_paper"}}, indent=1, default=list))


if __name__ == "__main__":
    main()
