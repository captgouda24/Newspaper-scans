"""Summarize effort routing and cache use without fitting to hidden reference rows."""
import argparse
import itertools
import json
import re
from types import SimpleNamespace

import openai_readers as bench

PRICE = re.compile(r"^[\$¢]?(?:\d{1,4}(?:[.,]\d{1,2})?|[½¼¾])(?:[c¢]|cts\.?)?$", re.I)
EFFORTS = ("minimal", "low", "medium", "high", "xhigh")


def features(tid):
    from PIL import Image

    kit = bench.nc.KIT / tid
    zooms = json.loads((kit / "zooms.json").read_text())
    area, boxes = 0, {}
    for z in zooms:
        with Image.open(z["path"]) as img:
            area += img.width * img.height
        boxes.setdefault(z["page_id"], []).append(z.get("box") or [0, 0, 1, 1])
    tokens, lines, missing = 0, 0, []
    for page, regions in boxes.items():
        if not (kit / "alto" / f"{page}.xml").exists():
            missing.append(page)
            continue
        for words in bench.nc.adj.alto_lines(tid, page):
            n = sum(bool(PRICE.fullmatch(w["t"].strip()))
                    for w in words
                    if any(x0 <= (w["x0"] + w["x1"]) / 2 <= x1 and
                           y0 <= (w["y0"] + w["y1"]) / 2 <= y1 for x0, y0, x1, y1 in regions))
            lines += bool(n)
            tokens += n
    return dict(crops=len(zooms), pixels=area, price_like_tokens=tokens, price_like_lines=lines,
                missing_ocr_pages=missing)


def metrics(items):
    readings = [a for row in items for a in row["attempts"]]
    t = [a["tokens"] for a in readings]
    return dict(issues=len(items), matched=sum(row["scores"]["lumber_out"]["matched"] for row in items),
                target=sum(row["scores"]["lumber_out"]["target"] for row in items),
                seconds=sum(a["seconds"] for a in readings),
                **{k: sum(v.get(k, 0) for v in t) if all(k in v for v in t) else None for k in (
                    "input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")})


def claude_baselines():
    target = bench.targets()
    side = json.loads(bench.OUT.with_name("no_local_call_results.json").read_text())["arms"]
    rerun = json.loads(bench.OUT.with_name("adjudication_rerun.json").read_text())
    data = [(name, v["texts"], v["cost_per_issue"], v["lumber_out"]["per_issue"])
            for name, v in side.items() if name.startswith("Sonnet single, no local call")]
    name = "Opus lean (re-run)"
    data.append((name, {tid: r["text"] for tid, r in rerun["lean:opus"].items()},
                 side[name]["cost_per_issue"], side[name]["lumber_out"]["per_issue"]))
    totals = {}
    for name, texts, cost, reference_scores in data:
        groups = {}
        for scope, lumber in (("lumber_out", False), ("lumber_in", True)):
            per = {}
            for tid, text in texts.items():
                invalid = reference_scores[tid].get("invalid", False)
                reps = [] if invalid else bench.nc.reports_of(text, tid) or []
                s = bench.align([w for w in target[tid] if lumber or w["rep"] != "lumber"],
                                bench.nc.reader_rows(reps, tid, lumber))
                per[tid] = {**s, "invalid": invalid}
            groups[scope] = dict(full=bench.nc.tot(per), screen=bench.nc.tot({k: per[k] for k in bench.SCREEN}))
        totals[name] = dict(api_cost_per_issue=cost, **groups)
    return totals


def completeness(arm, budget):
    model, effort, structure = arm
    original = bench.RUNS / ("_".join(arm) + "_r1")
    feedback = {}
    for tid in bench.nc.IDS:
        path = original / tid / "result.json"
        if not path.exists():
            continue
        r = json.loads(path.read_text())
        if not r["done"] or r["invalid"]:
            continue
        f = features(tid)
        if f["missing_ocr_pages"]:
            continue
        n = sum(len(q["rows"]) for q in bench.nc.reports_of(r["text"], tid))
        m = f["price_like_lines"]
        if m >= 5 and n < .65 * m:
            feedback[tid] = (f"You returned {n} rows. The OCR suggests about {m} price lines, which may be noisy. "
                             "Recheck each visible report and town column. List every printed price line.")
    print("Completeness reread triggered on", len(feedback), "issues", flush=True)
    if feedback:
        bench.run(SimpleNamespace(model=model, effort=effort, structure=structure, only=list(feedback),
                                  screen=False, batch_read=True, rep=1, budget=budget,
                                  feedback=feedback, prefix="completeness_"))
        bench.score()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--threshold", type=int, default=15, help="Higher effort above this OCR price-like line count")
    p.add_argument("--completeness", nargs=3, metavar=("MODEL", "EFFORT", "STRUCTURE"))
    p.add_argument("--budget", type=float, default=15)
    a = p.parse_args()
    if a.completeness:
        completeness(a.completeness, a.budget)
    snapshot = json.loads(bench.OUT.read_text())
    feats = {tid: features(tid) for tid in bench.nc.IDS}
    out = dict(threshold=a.threshold, features=feats, effort=[], tokens={}, claude=claude_baselines())
    full = {}
    for name, per in snapshot.get("per_issue", {}).items():
        out["tokens"][name] = metrics(list(per.values()))
        first = next(iter(per.values()))
        if len(per) != len(bench.nc.IDS) or first["rep"] != 1:
            continue
        full[(first["model"], first["structure"], first["effort"])] = per
        for tid, row in per.items():
            feats[tid]["reference_rows"] = row["scores"]["lumber_out"]["target"]
    for lo, hi in itertools.combinations(sorted(full), 2):
        if lo[:2] != hi[:2] or EFFORTS.index(lo[2]) >= EFFORTS.index(hi[2]):
            continue
        x, y = full[lo], full[hi]
        large = {tid for tid, f in feats.items() if f["price_like_lines"] > a.threshold or f["missing_ocr_pages"]}
        out["effort"].append(dict(model=lo[0], structure=lo[1], low=lo[2], high=hi[2], high_issues=sorted(large),
                                  fixed_low=metrics(list(x.values())), fixed_high=metrics(list(y.values())),
                                  routed=metrics([y[i] if i in large else x[i] for i in x])))
    out["completeness"] = []
    for name, reread in snapshot.get("per_issue", {}).items():
        if not name.startswith("completeness_"):
            continue
        base = snapshot["per_issue"][name.removeprefix("completeness_")]
        out["completeness"].append(dict(arm=name, issues=sorted(reread), reread=metrics(list(reread.values())),
                                        baseline=metrics([base[tid] for tid in reread])))
    bench.dump(bench.OUT.with_name("openai_tuning_results.json"), out)


if __name__ == "__main__":
    main()
