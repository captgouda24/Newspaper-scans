"""Evaluate the distant filter's local override and sub-block crops (scripts/markets/distant_filter.py: override,
local_subblocks) against finished market_local reads, on issues whose page ALTO is at hand.

  python3 -I scripts/experiments/local_override_eval.py --ref origin/queue-state --alto-dirs DIR [DIR ...] [--out F.json]

Each DIR holds <task id>/alto/<page_id>.xml (feeder work directories, or ALTO fetched by local_override_requeue.py).
For every pre-located region of those issues (results/market_local/<id>/regions.json, kept and dropped) it replays
the distant filter on the region's ALTO text, runs override(), and scores against the readers' reports (a report
counts where its bbox centre falls): which dropped columns hold local reports, how many of those the new crops cover,
how many new crops hold only distant reports (false positives), what narrowing a kept region loses, and the precision
of each cue phrase in sub-blocks (local vs distant reports in the same sub-block). Prints tables for
notes/local_override.md. No network.
"""
import argparse, collections, csv, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts", "markets"))
import distant_filter as DF  # noqa: E402

CUES = {   # the alternatives of STRONG_CUE / WEAK_CUE, scored one by one
    "local (OCR-fuzzy)": r"\b" + DF._L + r"\b", "home market": r"\bhome\s+m\W?[a-z]?rk", "our market": r"\bour\s+m\W?[a-z]?rk",
    "buying prices": r"\bbuying\s+pric", "paying prices/for": r"\bpaying\s+(pric|for)", "we pay / we are paying": r"\bwe\s+(are\s+)?(pay|paying|buy)\b",
    "what we pay": r"\bwhat\s+we\s+(pay|are)", "street prices": r"\bstreet\s+(pric|quot|m\W?rk)", "on our streets": r"\bon\s+our\s+streets?",
    "delivered here": r"\bdelivered\s+(here|at\s+the\s+(elevator|mill|depot|station))", "at the elevator/mill": r"\bat\s+the\s+(elevator|mill)s?\b",
    "farmers' prices": r"\bfarmers'?\s*(pric|m\W?rk)", "in exchange": r"\bin\s+exchange\b",
    "furnished by": r"\bfurn[il1|!][s5]h(ed|e)?\b", "corrected": r"\bcorr?ected\b", "prices paid": r"\bpric\w*\s+paid\b",
    "paid for": r"\bpaid\s+for\b", "cash poultry/produce": r"\bcash\s+(poultry|produce)", "butter and eggs": r"\bbutter\s+(and|&)\s+eggs\b",
    "produce (heading)": r"^\W*(country\s+)?produce\b", "retail": r"\bretail\b", "grocers": r"\bgrocer", "selling prices": r"\bselling\s+pric",
    "paid here": r"\bpaid\s+here\b",
    # dropped after the hand check (notes/local_override.md); scored to show why
    "this market/city": r"\bthis\s+(market|city)\b", "here": r"\bhere\b", "wagon": r"\bwagon\b",
}
CUES = {k: re.compile(v, re.I | re.M) for k, v in CUES.items()}


def git_json(ref, paths):
    """{path: parsed JSON} for paths on ref (one git cat-file process)."""
    p = subprocess.Popen(["git", "-C", ROOT, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    out = {}
    for path in paths:
        p.stdin.write(f"{ref}:{path}\n".encode()); p.stdin.flush()
        hdr = p.stdout.readline().split()
        if len(hdr) < 3 or hdr[1] == b"missing":
            continue
        body = p.stdout.read(int(hdr[2])); p.stdout.read(1)
        try:
            out[path] = json.loads(body)
        except ValueError:
            pass
    p.stdin.close(); p.wait()
    return out


def titles():
    with open(os.path.join(ROOT, "data", "raw", "ca_titles.csv"), encoding="utf-8") as f:
        return {r["lccn"]: (r["city"], r["state"]) for r in csv.DictReader(f)}


def centre(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def inside(pt, b, pad=0.0):
    return b[0] - pad <= pt[0] <= b[2] + pad and b[1] - pad <= pt[1] <= b[3] + pad


def page_id(tid, seq):
    _, lccn, de = tid.removesuffix("_R").split("_")[:3]
    return f"{lccn}_{de[:8]}_e{int(de.split('e')[1])}_s{int(seq):02d}"


def issue_cases(ref, tasks):
    """[(tid, task dir, regions.json, issue.json)] for task dirs with ALTO and finished results."""
    paths = []
    for tid in tasks:
        paths += [f"results/market_local/{tid}/regions.json", f"results/market_local/{tid}/issue.json"]
    J = git_json(ref, paths)
    out = []
    for tid, d in tasks.items():
        reg, iss = J.get(f"results/market_local/{tid}/regions.json"), J.get(f"results/market_local/{tid}/issue.json")
        if reg and iss:
            out.append((tid, d, reg, iss))
    return out


def evaluate(cases, T):
    S = collections.Counter()
    cue = collections.defaultdict(collections.Counter)
    fp_list, new_list, loss_list = [], [], []
    for tid, d, reg, iss in cases:
        place, state = T.get(tid.split("_")[1], (None, None))
        reps = [r for r in iss.get("reports") or [] if r.get("bbox") and len(r["bbox"]) == 4]
        loc = [(r["page_seq"], centre(r["bbox"]), r) for r in reps if not r.get("distant") and r.get("rows")]
        dis = [(r["page_seq"], centre(r["bbox"])) for r in reps if r.get("distant")]
        regs = [r for r in reg.get("regions") or [] if not r.get("source")]
        regs += [{**x, "page_id": x.get("page_id") or page_id(tid, x["page_seq"])}
                 for x in (reg.get("distant_filter") or {}).get("dropped") or []]
        kept, dropped = [], []
        for r in regs:
            r = {**r, "page_id": r.get("page_id") or page_id(tid, r["page_seq"])}
            f = os.path.join(d, "alto", r["page_id"] + ".xml")
            if not os.path.exists(f):
                continue
            txt = DF.region_blocks(f, r["box"]) or r.get("ocr_hint") or ""
            dd, cs = DF.is_distant(txt, place, state, **DF.DEFAULT)
            S["regions"] += 1
            (dropped if dd else kept).append(r)
            ls = DF.page_lines(f)
            # sub-block cue precision, every region's column
            for sb in DF.split_subblocks(DF.column_lines(ls, r["box"])):
                L = sb["lines"]
                bb = [min(l["x0"] for l in L), L[0]["y0"], max(l["x1"] for l in L), L[-1]["y1"]]
                lab = ("local" if any(s == r["page_seq"] and inside(c, bb, 0.005) for s, c, _ in loc) else
                       "distant" if any(s == r["page_seq"] and inside(c, bb, 0.005) for s, c in dis) else None)
                if not lab:
                    continue
                first = "\n".join(l["t"] for l in L[:DF.CUE_LINES])
                hc = bool(DF.cities_in("\n".join(l["t"] for l in L[:3] if not DF.PRICE_ROW.search(l["t"])))
                          - DF.home_cities(place, state))
                for k, c in CUES.items():
                    if c.search(first):
                        cue[k][lab, hc] += 1
                if DF._town_fuzzy(first, place):
                    cue["paper's town"][lab, hc] += 1
                if DF.named_market_head(L[0]["t"]):
                    cue["<Place> MARKET heading"][lab, hc] += 1
                cls = DF.classify_subblock(sb, place, state)
                cue["=> classified local"][lab, hc] += cls == "local"
                cue["=> classified distant"][lab, hc] += cls == "distant"
        if not kept and not dropped:
            continue
        S["issues"] += 1
        W = d
        prm = {"pages": [{"place": place, "state": state}]}
        new = DF.override({"regions": kept, "distant_filter": {"dropped": dropped}}, prm, W, fetch=False)
        added = [r for r in new["regions"] if r.get("source") == "local_override"]
        narrowed = (new.get("distant_filter") or {}).get("narrowed") or []
        # dropped regions: local reports in the box / in the column below it
        for r in dropped:
            S["dropped"] += 1
            b = r["box"]
            col = [b[0], b[1], b[2], min(1, b[3] + DF.EXTEND)]
            inbox = [x for x in loc if x[0] == r["page_seq"] and inside(x[1], b)]
            incol = [x for x in loc if x[0] == r["page_seq"] and inside(x[1], col)]
            S["dropped with local report in box"] += bool(inbox)
            S["dropped with local report in column"] += bool(incol)
            for x in incol:
                S["local reports in dropped columns"] += 1
                cov = any(a["page_seq"] == x[0] and inside(x[1], a["box"], 0.01) for a in added)
                S["... covered by new crops"] += cov
                if not cov:
                    loss_list.append((tid, x[0], x[2].get("heading"), b))
        for a in added:
            S["new crops"] += 1
            hasl = any(x[0] == a["page_seq"] and inside(x[1], a["box"], 0.01) for x in loc)
            hasd = any(s == a["page_seq"] and inside(c, a["box"], 0.01) for s, c in dis)
            S["new crops with a local report"] += hasl
            S["new crops with only distant reports (FP)"] += (hasd and not hasl)
            S["new crops with no report (unlabelled)"] += (not hasd and not hasl)
            (fp_list if hasd and not hasl else new_list).append((tid, a["page_seq"], a["box"], a["ocr_hint"][:120]))
        S["new crops: issues"] += bool(added)
        S["new crops: issues whose read found no local report"] += bool(added) and not loc
        for n in narrowed:
            S["narrowed regions"] += 1
            b = n["box"]
            h0 = b[3] - b[1]
            S["narrowed: area before (sum of heights x1000)"] += round(h0 * 1000)
            S["narrowed: area after"] += round(sum(c[3] - c[1] for c in n["crops"]) * 1000)
            for x in loc:
                if x[0] == n["page_seq"] and inside(x[1], b):
                    S["narrowed: local reports in the old box"] += 1
                    ok = any(inside(x[1], c, 0.01) for c in n["crops"])
                    S["narrowed: ... still in a crop"] += ok
                    if not ok:
                        loss_list.append((tid, x[0], "NARROW: " + str(x[2].get("heading")), b))
    return S, cue, fp_list, new_list, loss_list


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="origin/queue-state")
    ap.add_argument("--alto-dirs", nargs="+", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    tasks = {}
    for D in a.alto_dirs:
        for tid in sorted(os.listdir(D)):
            if tid.startswith("ML_") and os.path.isdir(os.path.join(D, tid, "alto")):
                tasks.setdefault(tid, os.path.join(D, tid))
    cases = issue_cases(a.ref, tasks)
    S, cue, fp, new, loss = evaluate(cases, titles())
    for k, v in S.items():
        print(f"{k:55s} {v}")
    print("\ncue (first CUE_LINES lines of a sub-block)   local/distant  [no big city in heading]  [big city in heading]")
    for k, c in sorted(cue.items(), key=lambda kv: -sum(kv[1].values())):
        l0, d0, l1, d1 = c["local", False], c["distant", False], c["local", True], c["distant", True]
        pr = lambda l, d: f"{l / (l + d):.2f}" if l + d else "  - "
        print(f"{k:28s} {l0 + l1:4d}/{d0 + d1:<4d} prec {pr(l0 + l1, d0 + d1)}   [{l0}/{d0} {pr(l0, d0)}]  [{l1}/{d1} {pr(l1, d1)}]")
    if a.out:
        json.dump({"summary": S, "cues": {k: {f"{l}|{h}": n for (l, h), n in c.items()} for k, c in cue.items()},
                   "false_positive_crops": fp, "new_crops": new, "local_reports_missed": loss}, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
