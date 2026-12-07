"""Cost test #6 (offline part): how close is LoC's raw OCR of a local market report to the model's transcription?

python3 scripts/experiments/ocr_vs_model.py

For every finished local report (distant=false, rows) whose page OCR is cached: the OCR lines inside the report's
bbox (padded 0.01; price columns set as a separate OCR block are joined to their row), then for each model row:
  - commodity found: an OCR line contains the commodity word (first 5 letters, normalised) or is >= 0.8 similar;
  - price exact: on that line, the price's digits appear in order (digits only: OCR drops '@' and spacing);
  - character similarity: best difflib ratio between "commodity grade price" and any OCR line (normalised).
  - price in region (upper bound): every number of the price appears somewhere in the report's OCR.\nOCR quality of a report = share of its alphabetic OCR tokens that are English words (wordfreq zipf > 1).
Writes output/cost_tests/ocr_vs_model.json.
"""
import difflib, json, os, re, sys, collections
import numpy as np
from wordfreq import zipf_frequency  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr_lib as L  # noqa: E402

PRICE_ONLY = re.compile(r"^[\s\d$@/.,\-c½¼¾'\"]+$")


def _pricey(t):
    t = re.sub(r"\b(to|per|cts?|c)\b", "", t).replace(" ", "")
    return bool(t) and sum(ch.isdigit() or ch in "$@/.,-½¼¾" for ch in t) >= 0.4 * len(t)


def merged_lines(alto, box):
    """OCR lines in the box; a price column the OCR set as separate blocks is joined to the row on its left
    (same height, up to 0.13 page widths to the right)."""
    ls = L.box_raw_lines(alto, box, tol=0.0)
    used, out = set(), []
    for i, l in enumerate(ls):
        if i in used or _pricey(l["t"]) and any(r["x1"] < l["x0"] and abs((r["y0"] + r["y1"]) / 2 - (l["y0"] + l["y1"]) / 2)
                                                < 0.6 * max(l["y1"] - l["y0"], 0.002) and l["x0"] - r["x1"] < 0.13 for r in ls):
            continue
        t = l["t"]; h = max(l["y1"] - l["y0"], 0.002); yc = (l["y0"] + l["y1"]) / 2
        for j in sorted((j for j, r in enumerate(ls) if j != i and j not in used and r["x0"] > l["x1"] - 0.005 and
                         r["x0"] - l["x1"] < 0.13 and abs((r["y0"] + r["y1"]) / 2 - yc) < 0.6 * h and _pricey(r["t"])),
                        key=lambda j: ls[j]["x0"]):
            t += "  " + ls[j]["t"]; used.add(j)
        out.append(t)
    return out


def quality(lines):
    toks = [re.sub(r"[^a-z]", "", w.lower()) for t in lines for w in t.split()]
    toks = [w for w in toks if len(w) >= 3]
    if not toks:
        return None
    return sum(zipf_frequency(w, "en") > 1.0 for w in toks) / len(toks)


def region_numbers(lines):
    """Every digit run in the region, plus runs of 2-3 neighbouring numbers on one line joined ("1 50" -> 150)."""
    out = set()
    for t in lines:
        nums = re.findall(r"\d+", t.replace("½", "12").replace("¼", "14").replace("¾", "34"))
        for k in range(len(nums)):
            for n in (1, 2, 3):
                if k + n <= len(nums):
                    out.add("".join(nums[k:k + n]))
    return out


def price_parts(pt):
    pt = (pt or "").replace("½", "12").replace("¼", "14").replace("¾", "34")
    parts = re.split(r"@|\bto\b|-|—|–", pt)
    return [re.sub(r"\D", "", x) for x in parts if re.search(r"\d", x)]


def row_match(row, lines, nums=None):
    c = L.norm_text(row.get("commodity_text"))
    ck = re.sub(r"[^a-z]", "", c)[:5]
    gk = re.sub(r"[^a-z]", "", L.norm_text(row.get("grade_text")))[:5]
    # digits only on both sides: the OCR rarely keeps '@' ("50@80" is read "5080") and the spacing varies
    dig = lambda x: re.sub(r"\D", "", L.norm_price(x))  # noqa: E731
    p = dig(row.get("price_text"))
    cand = []
    for t in lines:
        # split prose lines at ';' so a price is looked for near its own commodity
        for seg in re.split(r";", t) if t.count(";") >= 1 else [t]:
            n = L.norm_text(seg)
            hit = bool(ck) and ck in n or len(gk) >= 4 and gk in n
            if not hit and ck:
                words = re.findall(r"[a-z]+", seg.lower())
                hit = any(difflib.SequenceMatcher(None, ck, w[:len(ck)]).ratio() >= 0.8 for w in words)
            if hit:
                cand.append(seg)
    price_ok = bool(p) and any(p in dig(s) for s in cand)
    tgt = L.norm_text(" ".join(x or "" for x in (row.get("commodity_text"), row.get("grade_text"), row.get("price_text"))))
    sim = max((difflib.SequenceMatcher(None, tgt, L.norm_text(t)).ratio() for t in lines), default=0.0)
    pp = price_parts(row.get("price_text"))
    loose = bool(pp) and nums is not None and all(x in nums for x in pp)
    return dict(comm=bool(cand), price=price_ok, price_loose=loose or price_ok, has_price=bool(p), sim=sim)


def main():
    I = L.issues()
    reps = []
    for iid, rec in I.items():
        for r in rec["local_reports"]:
            f = L.alto_path(iid, r["page_seq"])
            if not f or not r.get("bbox"):
                continue
            b = r["bbox"]; box = [b[0] - 0.01, b[1] - 0.01, b[2] + 0.01, b[3] + 0.01]
            lines = merged_lines(f, box)
            nums = region_numbers(lines)
            ms = [row_match(w, lines, nums) for w in r["rows"]]
            priced = [m for m in ms if m["has_price"]]
            reps.append(dict(issue=iid, page_seq=r["page_seq"], heading=r.get("heading"), rows=len(ms),
                             priced_rows=len(priced), ocr_lines=len(lines), quality=quality(lines),
                             comm_found=sum(m["comm"] for m in ms), price_exact=sum(m["price"] for m in priced),
                             price_loose=sum(m["price_loose"] for m in priced),
                             sim_mean=float(np.mean([m["sim"] for m in ms])) if ms else None,
                             wrong_prices=len(priced) - sum(m["price"] for m in priced)))
    reps = [r for r in reps if r["priced_rows"] > 0]
    tot_rows = sum(r["priced_rows"] for r in reps)
    res = dict(reports=len(reps), issues=len({r["issue"] for r in reps}), priced_rows=tot_rows,
               price_exact_share=round(sum(r["price_exact"] for r in reps) / tot_rows, 3),
               price_in_region_share_upper_bound=round(sum(r["price_loose"] for r in reps) / tot_rows, 3),
               commodity_found_share=round(sum(r["comm_found"] for r in reps) / sum(r["rows"] for r in reps), 3),
               char_similarity_mean=round(float(np.mean([r["sim_mean"] for r in reps])), 3),
               no_ocr_text=sum(1 for r in reps if r["ocr_lines"] == 0))
    acc = np.array([r["price_exact"] / r["priced_rows"] for r in reps])
    wrong = np.array([r["wrong_prices"] for r in reps])
    res["report_price_accuracy_quantiles"] = {q: round(float(np.quantile(acc, q)), 3) for q in (0.1, 0.25, 0.5, 0.75, 0.9)}
    res["share_reports_acc_ge"] = {t: round(float((acc >= t).mean()), 3) for t in (0.5, 0.7, 0.8, 0.9, 0.95)}
    res["share_reports_wrong_le"] = {k: round(float((wrong <= k).mean()), 3) for k in (0, 1, 2, 3, 5)}
    # "model would only correct a few prices": at least 80% of prices exact and at most 3 wrong
    few = (acc >= 0.8) & (wrong <= 3)
    res["share_reports_few_corrections(acc>=0.8 & wrong<=3)"] = round(float(few.mean()), 3)
    accu = np.array([r["price_loose"] / r["priced_rows"] for r in reps])
    wu = np.array([r["priced_rows"] - r["price_loose"] for r in reps])
    res["upper_bound_share_reports_acc_ge"] = {t: round(float((accu >= t).mean()), 3) for t in (0.5, 0.7, 0.8, 0.9)}
    res["upper_bound_share_reports_few_corrections"] = round(float(((accu >= 0.8) & (wu <= 3)).mean()), 3)
    qs = [r for r in reps if r["quality"] is not None]
    cut = np.quantile([r["quality"] for r in qs], [0.25, 0.5, 0.75])
    bins = collections.defaultdict(list)
    for r in qs:
        k = int(np.searchsorted(cut, r["quality"]))
        bins[k].append(r)
    res["by_quality_quartile"] = []
    for k in sorted(bins):
        rs = bins[k]
        a = np.array([r["price_exact"] / r["priced_rows"] for r in rs])
        res["by_quality_quartile"].append(dict(
            quartile=k + 1, reports=len(rs), quality_range=[round(min(r["quality"] for r in rs), 2), round(max(r["quality"] for r in rs), 2)],
            price_exact_share=round(sum(r["price_exact"] for r in rs) / sum(r["priced_rows"] for r in rs), 3),
            price_upper_bound=round(sum(r["price_loose"] for r in rs) / sum(r["priced_rows"] for r in rs), 3),
            median_report_acc=round(float(np.median(a)), 3), share_acc_ge_0_9=round(float((a >= 0.9).mean()), 3),
            share_few_corrections=round(float(((a >= 0.8) & (np.array([r["wrong_prices"] for r in rs]) <= 3)).mean()), 3),
            char_similarity=round(float(np.mean([r["sim_mean"] for r in rs])), 3)))
    res["per_report"] = reps
    json.dump(res, open(os.path.join(L.OUT, "ocr_vs_model.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "per_report"}, indent=1))


if __name__ == "__main__":
    main()
