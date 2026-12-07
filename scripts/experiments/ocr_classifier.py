"""Cost test #2: can LoC's OCR text alone tell, before any model reads an issue, whether it has a local market report?

python3 scripts/experiments/ocr_classifier.py

Population: finished market_local issues that were sent to a model reader (prelocate found regions or a page had no
OCR). Label: the reading has a report with distant=false and at least one row (a replicate reading that found one
also counts). Features come from the OCR lines inside the prelocated regions (the same regions the reader got) plus
a few page-wide ones. Models: a hand-written score and logistic regression / gradient boosting, all scored by
repeated stratified 5-fold cross-validation (out-of-fold probabilities). Writes output/cost_tests/ocr_classifier.json
and .md (thresholds: share of model reads skipped, share of local reports lost, share of reader tokens saved).
"""
import json, os, re, sys, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr_lib as L  # noqa: E402

STAPLE = re.compile(r"\b(wheat|corn|oats|rye|barley|butter|eggs|hogs|cattle|hay|potatoes|chickens|hens|lard|wool|hides|"
                    r"flour|steers|sheep|poultry|beans|onions|apples|turkeys|ducks|geese|calves|veal|cows|bran|shorts|"
                    r"tallow|cheese|honey|wood|coal)\b", re.I)
PRICE = re.compile(r"\d\s*[@®©]\s*\d|\$\s?\d|\d\s?c\b|\d\s?(cts|cents|ct|cta)\b|\d\s?\d/\d|\d+\.\d\d|\b\d{1,3}\s*$|\bto\s+\d", re.I)
UNIT = re.compile(r"\bper\s+(bu|bushel|lb|pound|doz|dozen|cwt|ton|cord|hundred|head|bbl|barrel|sack)\b|"
                  r"\b(bu|lb|doz|cwt)\b\.?", re.I)
LOCALH = re.compile(r"\b(local|home|our|city|town)\s+(markets?|prices|produce)|corrected\s+(weekly|every|by|each)|"
                    r"prices\s+paid|paying\s+for|market\s+report|produce\s+market|markets?\s+corrected|"
                    r"farmers?\s+(are|get|receive)", re.I)
MARKETH = re.compile(r"m\W?[a-z]?\W?r\W?k\W?[a-z]?\W?t\W?s?\b|quotations|prices\s+current", re.I)
DIST = re.compile(r"chicago|kansas city|omaha|st\.? louis|new york|toledo|detroit|buffalo|liverpool|minneapolis|duluth|"
                  r"milwaukee|cincinnati|pittsburg|philadelphia|baltimore|boston|elgin|peoria|st\.? joseph|denver|"
                  r"cleveland|indianapolis|louisville|london|new orleans|san francisco|by telegraph|telegraphic", re.I)
RETAIL = re.compile(r"\bcans?\b|per\s+yd|\byards?\b|sugar|coffee|calico|muslin|shoes|suits?|\bsale\b|flannel|overcoats?|"
                    r"\btea\b|prints|boots|clothing|bargains?", re.I)
NAMES = ["n_regions", "share_distant_hint", "lines", "comm_price_lines", "staples", "units", "local_head", "town",
         "town_market", "market_head", "dist_mentions", "retail", "price_tokens", "short_lines", "page_town_market",
         "page_local_head", "no_ocr_pages", "best_cp_lines", "best_staples", "dist_share_lines", "corrected"]


def town_re(P):
    t = (P["pages"][0].get("place") or "").strip()
    if not t:
        return None
    t = re.sub(r"[^a-z ]", "", t.lower())
    return re.compile(r"\b" + r"\s*".join(re.escape(w) for w in t.split()) + r"\b", re.I)


def features(rec):
    iid = rec["issue"]; P = L.params(iid); TR = town_re(P)
    per_region = []
    for rg in rec["regions"]:
        f = L.alto_path(iid, rg["page_seq"])
        if not f:
            continue
        ls = L.box_lines(f, rg["box"])
        txt = "\n".join(l["t"] for l in ls)
        cp = sum(1 for l in ls if STAPLE.search(l["t"]) and PRICE.search(l["t"]))
        dl = sum(1 for l in ls if DIST.search(l["t"]))
        per_region.append(dict(lines=len(ls), cp=cp, st=len({m.lower() for m in STAPLE.findall(txt)}),
                               units=len(UNIT.findall(txt)), lh=len(LOCALH.findall(txt)),
                               town=int(bool(TR and TR.search(txt))),
                               town_market=int(bool(TR and re.search(TR.pattern + r"\W{0,3}(\w+\W+){0,2}(m\W?[a-z]?rk|prices|produce)",
                                                                       txt, re.I))),
                               mh=len(MARKETH.findall(txt)), dist=len(DIST.findall(txt)), dl=dl,
                               retail=len(RETAIL.findall(txt)), pt=len(PRICE.findall(txt)),
                               short=sum(1 for l in ls if len(l["t"].split()) <= 6 and re.search(r"\d", l["t"])),
                               cor=len(re.findall(r"corrected", txt, re.I)), dh=int(bool(rg.get("distant_hint")))))
    # page-wide: the town's market heading or a local-market phrase anywhere on a page that has a region
    ptm = plh = 0
    for seq in sorted({rg["page_seq"] for rg in rec["regions"]}):
        f = L.alto_path(iid, seq)
        if not f:
            continue
        for l in L.lines(f):
            if len(l["t"].split()) <= 7:
                if TR and TR.search(l["t"]) and MARKETH.search(l["t"]):
                    ptm += 1
                if LOCALH.search(l["t"]):
                    plh += 1
    s = lambda k: sum(r[k] for r in per_region)  # noqa: E731
    best = max(per_region, key=lambda r: (r["cp"], r["st"]), default=None)
    v = [len(rec["regions"]), (sum(r["dh"] for r in per_region) / len(per_region)) if per_region else 0,
         s("lines"), s("cp"), max((r["st"] for r in per_region), default=0), s("units"), s("lh"), s("town"),
         s("town_market"), s("mh"), s("dist"), s("retail"), s("pt"), s("short"), ptm, plh, len(rec["no_ocr"]),
         best["cp"] if best else 0, best["st"] if best else 0, (s("dl") / s("lines")) if s("lines") else 0, s("cor")]
    return v, bool(per_region)


def hand_score(x):
    d = dict(zip(NAMES, x))
    sc = 0.0
    sc += 2.0 * min(d["local_head"], 2) + 2.0 * min(d["town_market"], 1) + 1.5 * min(d["page_town_market"], 1)
    sc += 1.0 * min(d["corrected"], 2) + 0.5 * min(d["town"], 2)
    sc += 0.25 * min(d["best_cp_lines"], 12) + 0.2 * min(d["best_staples"], 10) + 0.1 * min(d["units"], 10)
    sc -= 3.0 * d["dist_share_lines"] - 0.0 + 1.0 * d["share_distant_hint"] + 0.15 * min(d["retail"], 10)
    return sc


def cv_probs(X, y, make, reps=20, k=5, seed=0):
    from sklearn.model_selection import StratifiedKFold
    P = np.zeros((reps, len(y)))
    for r in range(reps):
        for tr, te in StratifiedKFold(k, shuffle=True, random_state=seed + r).split(X, y):
            m = make(); m.fit(X[tr], y[tr]); P[r, te] = m.predict_proba(X[te])[:, 1]
    return P


def table(score, y, tok, cuts, lrows):
    """Skip every issue whose score is below the cut."""
    rows = []
    n, npos = len(y), int(y.sum())
    ttot = np.nansum(tok)
    for c in cuts:
        skip = score < c
        rows.append(dict(cut=round(float(c), 4), skipped=int(skip.sum()), skip_share=round(skip.mean(), 3),
                         lost_local=int((skip & (y == 1)).sum()), lost_share=round(float((skip & (y == 1)).sum() / npos), 3),
                         neg_caught=round(float((skip & (y == 0)).sum() / (n - npos)), 3),
                         tokens_saved_share=round(float(np.nansum(tok[skip]) / ttot), 3),
                         rows_lost_share=round(float(lrows[skip].sum() / lrows.sum()), 3)))
    return rows


def main():
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import roc_auc_score
    I = L.issues()
    X, y, ids, tok, skipped, nrows = [], [], [], [], [], []
    for iid, rec in I.items():
        if not rec["read"]:
            continue
        if not rec["regions"]:          # read only because a page had no OCR: no text to classify
            skipped.append((iid, "no regions, pages without OCR")); continue
        if not L.has_alto(iid, {r["page_seq"] for r in rec["regions"]}):
            skipped.append((iid, "ALTO not fetched")); continue
        v, ok = features(rec)
        if not ok:
            skipped.append((iid, "regions without ALTO lines")); continue
        lab = rec["local_rows"] > 0 or rec.get("replicate_local_rows", 0) > 0
        X.append(v); y.append(int(lab)); ids.append(iid); tok.append(L.tokens(iid) or np.nan)
        nrows.append(max(rec["local_rows"], rec.get("replicate_local_rows", 0)))
    X = np.array(X, float); y = np.array(y); tok = np.array(tok, float); nrows = np.array(nrows, float)
    print(f"{len(y)} read issues with OCR ({y.sum()} with a local report); left out: {len(skipped)}")
    res = dict(n=len(y), n_pos=int(y.sum()), left_out=skipped, features=NAMES,
               tokens_mean_pos=float(np.nanmean(tok[y == 1])), tokens_mean_neg=float(np.nanmean(tok[y == 0])))
    models = {
        "hand_score": None,
        "logistic": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=2000, class_weight="balanced")),
        "boosting": lambda: GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.8,
                                                       random_state=0),
    }
    out_scores = {}
    for name, make in models.items():
        if make is None:
            sc = np.array([hand_score(x) for x in X])
            cuts = np.quantile(sc, [0.05, 0.1, 0.15, 0.2, 0.25, 0.3])
        else:
            P = cv_probs(X, y, make)
            sc = P.mean(0)        # out-of-fold, averaged over 20 repetitions of 5-fold CV
            cuts = [0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5]
            # spread over repetitions at each cut (each repetition's own out-of-fold scores)
            res[name + "_rep_spread"] = {str(c): [round(float(((P[r] < c) & (y == 1)).sum() / y.sum()), 3) for r in range(len(P))][:5]
                                         for c in cuts}
        auc = roc_auc_score(y, sc)
        res[name] = dict(auc=round(float(auc), 3), table=table(sc, y, tok, cuts, nrows))
        out_scores[name] = sc
        print(f"\n{name}: AUC {auc:.3f}")
        for r in res[name]["table"]:
            print(f"  skip if < {r['cut']:.3f}: skip {r['skip_share']:.0%} of reads ({r['skipped']}), catch "
                  f"{r['neg_caught']:.0%} of no-local reads, lose {r['lost_share']:.1%} of local ({r['lost_local']}), "
                  f"rows lost {r['rows_lost_share']:.1%}, tokens saved {r['tokens_saved_share']:.0%}")
    # which local issues are lost first by logistic regression: show them
    lo = np.argsort(out_scores["logistic"])
    res["lowest_logistic"] = [dict(issue=ids[i], p=round(float(out_scores["logistic"][i]), 3), local=int(y[i]),
                                   local_rows=I[ids[i]]["local_rows"], **{k: X[i][j] for j, k in enumerate(NAMES)})
                              for i in lo[:30]]
    m = models["logistic"](); m.fit(X, y)
    res["logistic_coef"] = dict(zip(NAMES, [round(float(c), 3) for c in m[-1].coef_[0]]))
    os.makedirs(L.OUT, exist_ok=True)
    json.dump(res, open(os.path.join(L.OUT, "ocr_classifier.json"), "w"), indent=1, default=float)
    print("\nwrote output/cost_tests/ocr_classifier.json")


if __name__ == "__main__":
    main()
