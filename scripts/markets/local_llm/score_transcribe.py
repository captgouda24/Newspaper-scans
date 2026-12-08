"""Score transcription runs against the reference (Claude/Codex) readings of the eval set.

  python3 -I scripts/markets/local_llm/score_transcribe.py [RUN_TAG ...] [--json OUT.json] [--md OUT.md]

Per model, over the issues it was run on (a failed request counts as an empty reply):
- valid_strict: the reply as is -> compact_tsv.parse + validate_local.py checks (as a production reader file);
  valid_repaired after the deterministic repair of openweight_test.local_tsv_fix (same for every model).
- row recall / precision: exact rows, key = (commodity+grade, price) normalised as market_local_test.norm, multiset
  (scored on the REPAIRED reply, per-issue, so one bad line does not void an issue).
- commodity recall: rows whose commodity+grade appears in the model (multiset), whatever the price;
  price exact-match: share of commodity-matched rows whose price also matches; unit errors: commodity+price matched
  rows whose per_text differs (both non-empty after norm) or present in one only.
- hallucination: rows on negative issues (reference has no local report), and local reports on pages where the
  reference has no local report.
- issue detection: issue has a local report (ref) vs model.
95% CIs by bootstrap over issues (2000 resamples).
"""
import argparse, collections, csv, json, os, random, re, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import EVAL, ISSUES, RUNS, ROOT, clean, compact_tsv  # noqa: E402
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))


def norm(x):
    x = (x or "").lower().replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4")
    return re.sub(r"[^a-z0-9/@?]+", "", x)


def pnorm(x):
    """Price normalisation: a range written "20 a 22", "20 to 22", "20-22" or "20@22" is the same; "cents", "cts",
    a trailing "c" and "$" are dropped (the blind hand-check found 8 of 40 disagreements were only these)."""
    x = (x or "").lower().replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4").replace("⅓", " 1/3")
    x = re.sub(r"\b(cents?|cts?\.?|per)\b", " ", x)
    x = re.sub(r"(?<=[\d?])\s*c\b\.?", " ", x)
    x = re.sub(r"(?<=[\d?])\s*(@|a\b|to\b|-|–|—)\s*(?=[\d$?])", "@", x)
    return re.sub(r"[^0-9/@?]+", "", x)


def _row_ok(g):
    return bool(g[2].strip()) and bool(re.search(r"\d|\?", g[4])) and g[6].strip().lower()[:1] in ("b", "s", "u") \
        and g[7].strip() in ("0", "1")


def _fix_row(f):
    cands = [f]
    if len(f) > 8:
        cands += [f[:k] + f[k + 1:] for k in range(1, len(f) - 2) if not f[k].strip()]
    if len(f) < 8:
        cands.append(f[:1] + [""] + f[1:])
    if len(f) >= 7:
        cands.append(["", " ".join(x.strip() for x in f[1:-6] if x.strip())] + f[-6:])
    for c in cands:
        g = (c + [""] * 8)[:8] if len(c) <= 8 else c[:7] + ["\t".join(c[7:])]
        if _row_ok(g):
            return g
    return None


def repair(t):
    """openweight_test.local_tsv_fix plus: R page field '1 3' -> first number; markdown pipes ignored."""
    out = []
    for l in t.splitlines():
        if re.match(r"^(P|R|N)\t", l):
            if l.startswith("R\t"):
                f = l.split("\t")
                m = re.search(r"\d+", f[1]) if len(f) > 1 else None
                if not m:
                    continue
                f[1] = m.group(0)
                l = "\t".join(f)
            out.append(l)
        elif l.startswith("\t") and l.strip():
            f = l.split("\t")
            g = _fix_row(f)
            if g is None:
                g = (f + [""] * 8)[:max(8, len(f))]
                if not (g[2].strip() and g[4].strip()):
                    continue
            out.append("\t".join(g))
    keep, i = [], 0
    while i < len(out):
        l = out[i]
        if l.startswith("R\t"):
            f = l.split("\t")
            local = not (len(f) > 3 and f[3].strip().upper().startswith("D"))
            if local and not (i + 1 < len(out) and out[i + 1].startswith("\t")):
                i += 1
                continue
        keep.append(l); i += 1
    return "\n".join(keep)


def validate(issue, prm):
    seqs = {p["page_seq"] for p in prm["pages"]}
    for r in issue.get("reports") or []:
        b = r.get("bbox")
        if r.get("page_seq") not in seqs or not (isinstance(b, list) and len(b) == 4 and all(0 <= v <= 1 for v in b)
                                                  and b[0] < b[2] and b[1] < b[3]):
            return False
        if not r.get("distant"):
            if not r.get("rows") or any(not x.get("commodity_text") or not x.get("price_text") for x in r["rows"]):
                return False
    return True


def rows(issue):
    out = []
    for r in issue.get("reports") or []:
        if r.get("distant"):
            continue
        for w in r.get("rows") or []:
            g = re.sub(r"^no\.?\s*", "", (w.get("grade_text") or "").strip(), flags=re.I)
            out.append({"c": norm(w.get("commodity_text")) + "|" + norm(w.get("grade_text")),
                        "j": norm((w.get("commodity_text") or "") + g),
                        "p": pnorm(w.get("price_text")), "u": norm(w.get("per_text")), "page": r.get("page_seq"),
                        "raw": w})
    return out


def parse_any(txt, tid):
    try:
        return compact_tsv.parse(txt, tid)
    except ValueError:
        return None


WILDCARD = True    # --no-wild: count a filled-in digit against a gold "?" as an error (the old behaviour)
REF_TAG = None     # --ref RUN_TAG: score against another run's (repaired) reply, e.g. the Opus gold run


def load_issue(tid, tag):
    """A run's reply as market_local/v1 (repaired), or the queue reference for tag 'queue_ref'. None if unusable."""
    if tag == "queue_ref":
        return json.load(open(ISSUES / tid / "ref.json"))
    f = RUNS / tag / f"{tid}.json"
    if not f.exists():
        return None
    rec = json.load(open(f))
    return parse_any(repair(clean(rec.get("text") or "")), tid) if rec.get("ok") else None


def score_issue(tid, rec):
    ref = load_issue(tid, REF_TAG) if REF_TAG else json.load(open(ISSUES / tid / "ref.json"))
    prm = json.load(open(ISSUES / tid / "params.json"))
    R = rows(ref)
    if rec and rec.get("queue_ref"):
        rep = strict = json.load(open(ISSUES / tid / "ref.json"))
    else:
        txt = clean(rec.get("text") or "") if rec and rec.get("ok") else ""
        strict = parse_any(txt, tid) if txt else None
        rep = parse_any(repair(txt), tid) if txt else None
    G = rows(rep) if rep else []
    rk = collections.Counter((x["c"], x["p"]) for x in R)
    gk = collections.Counter((x["c"], x["p"]) for x in G)
    exact = sum((rk & gk).values())
    # gold price with "?" (a digit the gold reader would not commit to): a reading that fills those digits and
    # matches the rest counts as a match ("wild"), not an error; reported separately
    wild = 0
    if WILDCARD:
        left_r = list((rk - gk).elements()); left_g = collections.Counter((gk - rk).elements())
        for c, p in left_r:
            if "?" not in p:
                continue
            pat = re.compile("^" + re.escape(p).replace(r"\?", "[0-9]") + "$")
            for (c2, p2), n in left_g.items():
                if n and c2 == c and pat.match(p2):
                    left_g[(c2, p2)] -= 1; wild += 1; break
        exact += wild
    joined = sum((collections.Counter((x["j"], x["p"]) for x in R) & collections.Counter((x["j"], x["p"]) for x in G)).values())
    rc = collections.Counter(x["c"] for x in R); gc = collections.Counter(x["c"] for x in G)
    cmatch = sum((rc & gc).values())
    ru = collections.Counter((x["c"], x["p"], x["u"]) for x in R); gu = collections.Counter((x["c"], x["p"], x["u"]) for x in G)
    unit_ok = sum((ru & gu).values())
    ref_pages = {r["page_seq"] for r in ref.get("reports") or [] if not r.get("distant") and r.get("rows")}
    got_pages = {r["page_seq"] for r in (rep or {}).get("reports") or [] if not r.get("distant") and r.get("rows")}
    return {"id": tid, "ok": bool(rec and rec.get("ok")), "valid_strict": bool(strict and validate(strict, prm)),
            "valid_repaired": bool(rep and validate(rep, prm)), "parsed": rep is not None,
            "ref_rows": len(R), "got_rows": len(G), "exact": exact, "wild": wild, "joined": joined, "cmatch": cmatch, "unit_ok": unit_ok,
            "ref_local": bool(ref_pages), "got_local": bool(got_pages),
            "rows_on_wrong_pages": sum(1 for x in G if x["page"] not in ref_pages),
            "distant_ref": sum(1 for r in ref.get("reports") or [] if r.get("distant")),
            "distant_got": sum(1 for r in (rep or {}).get("reports") or [] if r.get("distant")),
            "cost": (rec or {}).get("cost") or 0, "seconds": (rec or {}).get("seconds") or 0,
            "in_tok": ((rec or {}).get("usage") or {}).get("prompt_tokens") or 0,
            "out_tok": ((rec or {}).get("usage") or {}).get("completion_tokens") or 0,
            "provider": (rec or {}).get("provider")}


def agg(S):
    ref = sum(s["ref_rows"] for s in S); got = sum(s["got_rows"] for s in S); ex = sum(s["exact"] for s in S)
    cm = sum(s["cmatch"] for s in S); jn = sum(s["joined"] for s in S)
    pos = [s for s in S if s["ref_local"]]; neg = [s for s in S if not s["ref_local"]]
    return {"issues": len(S), "ref_rows": ref, "got_rows": got, "exact": ex,
            "recall": ex / ref if ref else 0, "precision": ex / got if got else 0,
            "f1": 2 * ex / (ref + got) if ref + got else 0, "f1_joined": 2 * jn / (ref + got) if ref + got else 0,
            "recall_joined": jn / ref if ref else 0,
            "commodity_recall": cm / ref if ref else 0, "price_given_commodity": ex / cm if cm else 0,
            "unit_err_given_exact": 1 - sum(s["unit_ok"] for s in S) / ex if ex else 0,
            "valid_strict": sum(s["valid_strict"] for s in S) / len(S), "valid_repaired": sum(s["valid_repaired"] for s in S) / len(S),
            "issue_recall": sum(s["got_local"] for s in pos) / len(pos) if pos else None,
            "neg_false_issue": sum(s["got_local"] for s in neg) / len(neg) if neg else None,
            "neg_rows": sum(s["got_rows"] for s in neg), "rows_on_wrong_pages": sum(s["rows_on_wrong_pages"] for s in S),
            "perfect_issues": sum(1 for s in pos if s["exact"] == s["ref_rows"] == s["got_rows"]) / len(pos) if pos else None,
            "cost_per_issue": sum(s["cost"] for s in S) / len(S), "sec_per_issue": sum(s["seconds"] for s in S) / len(S),
            "in_tok": sum(s["in_tok"] for s in S) / len(S), "out_tok": sum(s["out_tok"] for s in S) / len(S),
            "failed": sum(not s["ok"] for s in S)}


def ci(S, key, n=2000, seed=1):
    rng = random.Random(seed); v = []
    for _ in range(n):
        v.append(agg([S[rng.randrange(len(S))] for _ in S])[key])
    v.sort()
    return v[int(0.025 * n)], v[int(0.975 * n)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tags", nargs="*"); ap.add_argument("--json"); ap.add_argument("--md")
    ap.add_argument("--common", action="store_true", help="score only issues every listed run has")
    ap.add_argument("--no-wild", action="store_true")
    ap.add_argument("--ref", help="reference run tag (default: the queue reference ref.json)")
    a = ap.parse_args()
    global REF_TAG
    REF_TAG = a.ref
    global WILDCARD
    WILDCARD = not a.no_wild
    sample = {r["task_id"]: r for r in csv.DictReader(open(EVAL / "sample.csv"))}
    tags = a.tags or sorted(p.name for p in RUNS.iterdir() if p.is_dir())
    have = {t: ({p.name for p in ISSUES.iterdir()} if t == "queue_ref" else {f.stem for f in (RUNS / t).glob("*.json")})
            for t in tags}
    if a.ref:   # only issues the reference run read successfully
        okref = ({p.name for p in ISSUES.iterdir()} if a.ref == "queue_ref" else
                 {f.stem for f in (RUNS / a.ref).glob("*.json") if load_issue(f.stem, a.ref) is not None})
        have = {t: v & okref for t, v in have.items() if t != a.ref}
        tags = [t for t in tags if t != a.ref]
    common = set.intersection(*have.values()) if a.common and have else None
    res, lines = {}, []
    hdr = ("| run | issues | row recall [95% CI] | row precision [95% CI] | commodity recall | price exact given commodity "
           "| unit err | valid strict / repaired | issue recall | false local on neg issues (rows) | perfect issues | $/issue | s/issue | out tok |")
    lines += [hdr, "|" + "---|" * 16]
    for t in tags:
        ids = sorted(common if common is not None else have[t])
        S = [score_issue(i, {"queue_ref": True, "ok": True} if t == "queue_ref" else json.load(open(RUNS / t / f"{i}.json")))
             for i in ids if i in sample]
        if not S:
            continue
        A = agg(S); A["recall_ci"] = ci(S, "recall"); A["precision_ci"] = ci(S, "precision"); A["f1_ci"] = ci(S, "f1")
        for fam in ("claude", "codex", "other"):
            Sf = [s for s in S if sample[s["id"]]["reader"] == fam]
            if Sf:
                A[f"recall_{fam}"] = agg(Sf)["recall"]
        res[t] = {"summary": A, "issues": S}
        f = lambda x: f"{100 * x:.1f}"
        lines.append(f"| {t} | {A['issues']} | {f(A['recall'])} [{f(A['recall_ci'][0])}–{f(A['recall_ci'][1])}] | "
                     f"{f(A['precision'])} [{f(A['precision_ci'][0])}–{f(A['precision_ci'][1])}] | {f(A['f1'])} [{f(A['f1_ci'][0])}–{f(A['f1_ci'][1])}] | {f(A['f1_joined'])} | {f(A['commodity_recall'])} | "
                     f"{f(A['price_given_commodity'])} | {f(A['unit_err_given_exact'])} | {f(A['valid_strict'])} / {f(A['valid_repaired'])} | "
                     f"{f(A['issue_recall'] or 0)} | {f(A['neg_false_issue'] or 0)} ({A['neg_rows']}) | {f(A['perfect_issues'] or 0)} | "
                     f"{A['cost_per_issue']:.4f} | {A['sec_per_issue']:.0f} | {A['out_tok']:.0f} |")
    print("\n".join(lines))
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)
    if a.md:
        open(a.md, "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
