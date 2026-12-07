"""Cost test #3: how often is a paper's local market report (nearly) unchanged from its previous issue?

python3 scripts/experiments/repeat_reports.py

Two sources:
 A. Truth pairs: papers with two consecutive issues (<= 14 days apart) that both have a model reading: row overlap
    (same commodity, grade and price) straight from the two readings, plus the OCR-only similarity of the two reports.
 B. OCR estimate on many more papers: for each issue with a local table (fetch_prev.py fetched the previous issue's
    report page), the previous issue's report is found by its heading (else by commodity-word overlap), and for each
    model row whose price the OCR of the current issue confirms (strict line match, ocr_vs_model.row_match), we ask
    whether the previous issue's OCR shows the same price on the same commodity line. Since the previous issue's
    OCR also misreads prices, the raw share is a lower bound; dividing by the OCR's own strict confirmation rate
    (measured on the current issue) gives the estimate.
 The naive correction (divide by the overall OCR confirmation rate) overshoots past 1, because a price the OCR
    reads right in one issue is usually printed from the same standing type and read right again; so the
    repeat-confirmation rate is measured on the truth pairs (rows both readings agree are unchanged) and used instead.
 OCR-only detection: share of numbers (region_numbers) shared between the two OCR reports; tested against A.
Writes output/cost_tests/repeat_reports.json.
"""
import collections, difflib, json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr_vs_model as M  # noqa: E402  (imports wordfreq before ocr_lib)
import ocr_lib as L  # noqa: E402
import datetime as dt  # noqa: E402

PREV = os.path.join(L.CACHE, "prev")


def norm_rows(rep):
    out = []
    for w in rep["rows"]:
        out.append((L.norm_text(w.get("commodity_text")), L.norm_text(w.get("grade_text")), re.sub(r"\D", "", L.norm_price(w.get("price_text")))))
    return out


def find_prev_box(prev_alto, rep, cur_lines):
    """Box of the same report in the previous issue: by its heading, else the market-like candidate whose
    commodity words overlap most with the current report's OCR."""
    b = rep["bbox"]; w, h = b[2] - b[0], b[3] - b[1]
    head = L.norm_text(rep.get("heading"))
    raw = L.raw_lines(prev_alto)
    if len(head) >= 5:
        best = max(raw, key=lambda l: difflib.SequenceMatcher(None, head, L.norm_text(l["t"])).ratio(), default=None)
        if best and difflib.SequenceMatcher(None, head, L.norm_text(best["t"])).ratio() >= 0.75:
            x0 = min(best["x0"], b[0] if abs(best["x0"] - b[0]) < 0.03 else best["x0"])
            return [x0 - 0.01, best["y0"] - 0.01, x0 + w + 0.01, best["y0"] + h + 0.015], "heading"
    words = lambda ls: {x for t in ls for x in re.findall(r"[a-z]{4,}", t.lower())}  # noqa: E731
    cw = words(cur_lines)
    cands = [c["bbox"] for c in L.locate.candidates(L.lines(prev_alto))] + [b]
    best, bs = None, -1
    for c in cands:
        box = [c[0] - 0.01, c[1] - 0.01, c[0] + max(w, c[2] - c[0]) + 0.01, c[1] + max(h, c[3] - c[1]) + 0.01]
        pw = words(M.merged_lines(prev_alto, box))
        s = len(cw & pw) / max(1, len(cw | pw))
        if s > bs:
            best, bs = box, s
    return best, f"words {bs:.2f}"


def ocr_similarity(a_lines, b_lines):
    na, nb = M.region_numbers(a_lines), M.region_numbers(b_lines)
    # only "real" numbers (2+ digits) from single runs, to keep the joined runs from inflating the overlap
    sa = collections.Counter(x for t in a_lines for x in re.findall(r"\d{2,}", t))
    sb = collections.Counter(x for t in b_lines for x in re.findall(r"\d{2,}", t))
    num_share = sum((sa & sb).values()) / max(1, sum(sa.values()))
    la = [L.norm_text(t) for t in a_lines if len(L.norm_text(t)) >= 4]
    lb = [L.norm_text(t) for t in b_lines if len(L.norm_text(t)) >= 4]
    line_share = (sum(1 for x in la if any(difflib.SequenceMatcher(None, x, y).ratio() >= 0.9 for y in lb)) / len(la)) if la else 0
    return dict(number_share=round(num_share, 3), identical_line_share=round(line_share, 3), n_a=len(na), n_b=len(nb))


def main():
    I = L.issues()
    res = {}
    # ---- A: truth pairs from two model readings
    by = collections.defaultdict(list)
    for iid, rec in I.items():
        if rec["local_rows"]:
            _, l, de = iid.split("_")
            by[l].append((dt.date(int(de[:4]), int(de[4:6]), int(de[6:8])), iid))
    pairs = []
    for l, v in by.items():
        v.sort()
        for (d1, a), (d2, b) in zip(v, v[1:]):
            if (d2 - d1).days <= 14:
                ra, rb = I[a]["local_reports"], I[b]["local_reports"]
                Ra = collections.Counter(x for r in ra for x in norm_rows(r))
                Rb = collections.Counter(x for r in rb for x in norm_rows(r))
                Ka = collections.Counter((c, g) for c, g, _ in Ra.elements()); Kb = collections.Counter((c, g) for c, g, _ in Rb.elements())
                same_item = sum((Ka & Kb).values())
                same_price = sum((Ra & Rb).values())
                rec = dict(earlier=a, later=b, gap_days=(d2 - d1).days, rows_earlier=sum(Ra.values()), rows_later=sum(Rb.values()),
                           same_items=same_item, same_item_and_price=same_price,
                           share_unchanged_of_later=round(same_price / max(1, sum(Rb.values())), 3),
                           share_unchanged_of_matched_items=round(same_price / max(1, same_item), 3))
                fa, fb = L.alto_path(a, ra[0]["page_seq"]), L.alto_path(b, rb[0]["page_seq"])
                if fa and fb:
                    ba, bb = ra[0]["bbox"], rb[0]["bbox"]
                    la = M.merged_lines(fa, [ba[0] - .01, ba[1] - .01, ba[2] + .01, ba[3] + .01])
                    lb = M.merged_lines(fb, [bb[0] - .01, bb[1] - .01, bb[2] + .01, bb[3] + .01])
                    rec["ocr"] = ocr_similarity(lb, la)
                    # calibration: for rows the two readings agree are unchanged and that the later OCR confirms,
                    # how often does the earlier OCR confirm them too? (the OCR's repeat-confirmation rate)
                    na, nb = M.region_numbers(la), M.region_numbers(lb)
                    keys_a = set(x for r in ra for x in norm_rows(r))
                    c_both = c_later = 0
                    for r in rb:
                        for w, k in zip(r["rows"], norm_rows(r)):
                            if k in keys_a and k[2]:
                                if M.row_match(w, lb, nb)["price"]:
                                    c_later += 1
                                    c_both += M.row_match(w, la, na)["price"]
                    rec["calib_unchanged_confirmed_later"] = c_later
                    rec["calib_also_confirmed_earlier"] = c_both
                pairs.append(rec)
    res["truth_pairs"] = pairs
    # ---- B: OCR estimate
    est = []
    for iid in sorted(os.listdir(PREV)):
        mp = os.path.join(PREV, iid, "prev.json")
        if not os.path.exists(mp) or iid not in I:
            continue
        meta = json.load(open(mp))
        for rep in I[iid]["local_reports"]:
            pid = meta["pages"].get(str(rep["page_seq"]))
            cur = L.alto_path(iid, rep["page_seq"])
            if not pid or not cur:
                continue
            pa = os.path.join(PREV, iid, pid + ".xml")
            b = rep["bbox"]
            cl = M.merged_lines(cur, [b[0] - .01, b[1] - .01, b[2] + .01, b[3] + .01])
            box, how = find_prev_box(pa, rep, cl)
            pl = M.merged_lines(pa, box) if box else []
            cn, pn = M.region_numbers(cl), M.region_numbers(pl)
            ver = same = ver_l = same_l = priced = 0
            for w in rep["rows"]:
                mc = M.row_match(w, cl, cn)
                if not mc["has_price"]:
                    continue
                priced += 1
                if mc["price"]:
                    ver += 1
                    mp_ = M.row_match(w, pl, pn)
                    same += mp_["price"]
                if mc["price_loose"]:
                    ver_l += 1
                    same_l += M.row_match(w, pl, pn)["price_loose"]
            est.append(dict(issue=iid, heading=rep.get("heading"), gap_days=meta["gap_days"], found_by=how, priced=priced,
                            verified=ver, same_in_prev=same, verified_loose=ver_l, same_loose=same_l, **ocr_similarity(cl, pl)))
    est = [e for e in est if e["priced"] >= 5]
    res["ocr_estimate_reports"] = est
    if est:
        V = sum(e["verified"] for e in est); S = sum(e["same_in_prev"] for e in est); Pr = sum(e["priced"] for e in est)
        b_ = V / Pr
        cl_ = sum(p.get("calib_unchanged_confirmed_later", 0) for p in pairs)
        cb_ = sum(p.get("calib_also_confirmed_earlier", 0) for p in pairs)
        c_ = cb_ / cl_ if cl_ else None
        res["ocr_estimate"] = dict(
            reports=len(est), priced_rows=Pr, strict_ocr_confirm_rate=round(b_, 3), verified_rows=V, same_in_prev=S,
            raw_share_same_lower_bound=round(S / max(1, V), 3),
            naive_estimate_divided_by_confirm_rate_INVALID=round(S / max(1, V) / b_, 3),
            repeat_confirm_rate_from_truth_pairs=round(c_, 3) if c_ else None, repeat_confirm_rows=[cb_, cl_],
            estimated_share_unchanged=round(min(1.0, S / max(1, V) / c_), 3) if c_ else None,
            loose_raw_share_same=round(sum(e["same_loose"] for e in est) / max(1, sum(e["verified_loose"] for e in est)), 3),
            loose_confirm_rate=round(sum(e["verified_loose"] for e in est) / Pr, 3))
        res["ocr_estimate"]["loose_estimated_share_unchanged"] = round(min(1.0, res["ocr_estimate"]["loose_raw_share_same"] /
                                                                            res["ocr_estimate"]["loose_confirm_rate"]), 3)
        per = [min(1.0, (e["same_in_prev"] / e["verified"]) / (c_ or 1)) for e in est if e["verified"] >= 3]
        res["ocr_estimate"]["per_report_estimated_unchanged_quantiles"] = {q: round(float(np.quantile(per, q)), 3) for q in (0.1, 0.25, 0.5, 0.75, 0.9)} if per else None
        res["ocr_estimate"]["share_reports_est_unchanged_ge_0_9"] = round(float(np.mean([p >= 0.9 for p in per])), 3) if per else None
        res["ocr_estimate"]["number_share_quantiles"] = {q: round(float(np.quantile([e["number_share"] for e in est], q)), 3) for q in (0.1, 0.25, 0.5, 0.75, 0.9)}
    json.dump(res, open(os.path.join(L.OUT, "repeat_reports.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "ocr_estimate_reports"}, indent=1))


if __name__ == "__main__":
    main()
