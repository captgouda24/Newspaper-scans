"""Cost test #2, second round: retrain the OCR market-report screen on every labelled issue the queue has read.

  python3 scripts/experiments/ocr_screen_v2.py snapshot   # copy results/done/params from origin/queue-state (read-only)
  python3 scripts/experiments/ocr_screen_v2.py fetch      # fetch missing ALTO OCR (scripts/experiments/fetch_ocr.py)
  python3 scripts/experiments/ocr_screen_v2.py run        # features, grouped CV, cut table -> output/cost_tests/

Population: finished market_local issues that were sent to a reader because the pre-locate found regions (base issues
only; "_R" re-reads are not separate rows, but a re-read that found a local report counts for its base issue).
Label: the reading has a report with distant=false and at least one row. Features come from the LoC ALTO lines inside
the regions the reader got (regions.json after the feeder's page filter), as in ocr_classifier.py, plus features aimed
at distant-only flags: a big-city name in a region with no local cue (the paper's own town or a nearby place name,
"local", "home market", "corrected by", "paid for", ...). Scored with grouped 5-fold CV by paper (lccn), repeated 20
times; out-of-fold probabilities are averaged.

The queue snapshot is copied (git archive) to work/cost_tests/ocr_screen_v2/queue so the live worktree is not touched.
ALTO cache: work/cost_tests/ocr_ideas/alto/ (shared with the earlier tests). Nothing here changes production.
"""
import collections, json, os, re, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
WORK = os.path.join(ROOT, "work", "cost_tests", "ocr_screen_v2")
SNAP = os.path.join(WORK, "queue")
QWT = os.environ.get("QUEUE_WORKTREE", os.path.expanduser("~/.newspaper-queue"))

import ocr_lib as L  # noqa: E402
L.RES = os.path.join(SNAP, "results", "market_local")
L.PAR = os.path.join(SNAP, "tasks", "params")
L.DONE = os.path.join(SNAP, "done")
import ocr_classifier as C  # noqa: E402  (regexes and the first-round features)

BIG = re.compile(r"chicago|kansas\s+city|omaha|st\.?\s*louis|new\s+york|toledo|detroit|buffalo|liverpool|minneapolis|"
                 r"duluth|milwaukee|cincinnati|pittsburg|philadelphia|baltimore|boston|elgin|peoria|st\.?\s*joseph|"
                 r"denver|cleveland|indianapolis|louisville|london|new\s+orleans|san\s+francisco|st\.?\s*paul|"
                 r"by\s+telegraph|telegraphic|board\s+of\s+trade|live\s*stock\s+market|union\s+stock\s+yards", re.I)
LOCALCUE = re.compile(r"\blocal\b|home\s+market|corrected\s+(by|weekly|every|each|to|for)|paid\s+(for|by|to\s+farmers)|"
                      r"prices\s+paid|paying|our\s+(market|merchants|dealers)|this\s+(market|week|city|place)|"
                      r"farmers?\s+(are|get|receive)|merchants?\s+(are|pay)|retail\s+prices|selling\s+price|"
                      r"buying|dealers\s+(are|pay)", re.I)


# ---------------------------------------------------------------- snapshot and fetch
def cmd_snapshot():
    subprocess.run(["git", "-C", QWT, "fetch", "-q", "origin", "queue-state"], check=True)
    os.makedirs(SNAP, exist_ok=True)
    a = subprocess.Popen(["git", "-C", QWT, "archive", "origin/queue-state", "results/market_local", "done",
                          "tasks/params"], stdout=subprocess.PIPE)
    subprocess.run(["tar", "-x", "-C", SNAP], stdin=a.stdout, check=True)
    a.wait()
    head = subprocess.run(["git", "-C", QWT, "rev-parse", "origin/queue-state"], capture_output=True, text=True).stdout.strip()
    open(os.path.join(WORK, "snapshot_commit.txt"), "w").write(head + "\n")
    print("snapshot of queue-state", head)


def cmd_fetch():
    import fetch_ocr
    fetch_ocr.RES, fetch_ocr.PAR = L.RES, L.PAR
    fetch_ocr.main()


# ---------------------------------------------------------------- features
NEAR_CACHE = {}


def place_names(P, places_by_state):
    """The paper's own town plus other towns of papers in the same state (a rough 'nearby place' list)."""
    p0 = P["pages"][0]
    own = re.sub(r"[^a-z ]", "", (p0.get("place") or "").lower()).strip()
    others = [t for t in places_by_state.get(p0.get("state"), ()) if t and t != own]
    return own, others


def rx(words):
    words = [w for w in words if len(w) >= 4]
    if not words:
        return None
    return re.compile(r"\b(" + "|".join(r"\s*".join(re.escape(x) for x in w.split()) for w in words) + r")\b", re.I)


NAMES2 = ["big_city", "big_city_lines_share", "local_cue", "own_town", "near_town", "region_no_local_cue_with_city",
          "all_regions_city_no_cue", "best_region_city_share", "best_region_local_cue", "n_pages_with_regions",
          "max_region_height", "hint_distant_all"]


def features2(rec, places_by_state):
    iid = rec["issue"]; P = L.params(iid)
    own, others = place_names(P, places_by_state)
    OWN = rx([own]); NEAR = rx(others)
    regs = []
    for rg in rec["regions"]:
        f = L.alto_path(iid, rg["page_seq"])
        if not f:
            continue
        ls = L.box_lines(f, rg["box"])
        txt = "\n".join(l["t"] for l in ls)
        bc = len(BIG.findall(txt)); bl = sum(1 for l in ls if BIG.search(l["t"]))
        lc = len(LOCALCUE.findall(txt)); ot = len(OWN.findall(txt)) if OWN else 0
        nt = len(NEAR.findall(txt)) if NEAR else 0
        cp = sum(1 for l in ls if C.STAPLE.search(l["t"]) and C.PRICE.search(l["t"]))
        regs.append(dict(bc=bc, bl=bl, n=len(ls), lc=lc, ot=ot, nt=nt, cp=cp, h=rg["box"][3] - rg["box"][1],
                         cue=(lc + ot + nt) > 0, dh=bool(rg.get("distant_hint"))))
    if not regs:
        return None
    best = max(regs, key=lambda r: r["cp"])
    nl = sum(r["n"] for r in regs)
    return [sum(r["bc"] for r in regs), (sum(r["bl"] for r in regs) / nl) if nl else 0, sum(r["lc"] for r in regs),
            sum(r["ot"] for r in regs), sum(r["nt"] for r in regs),
            sum(1 for r in regs if r["bc"] and not r["cue"]),
            int(all(r["bc"] and not r["cue"] for r in regs)),
            (best["bl"] / best["n"]) if best["n"] else 0, best["lc"] + best["ot"] + best["nt"],
            len({rg["page_seq"] for rg in rec["regions"]}), max(r["h"] for r in regs), int(all(r["dh"] for r in regs))]


# ---------------------------------------------------------------- CV and tables
def grouped_cv(X, y, groups, make, reps=20, k=5, seed=0):
    from sklearn.model_selection import StratifiedGroupKFold
    P = np.zeros((reps, len(y)))
    for r in range(reps):
        for tr, te in StratifiedGroupKFold(k, shuffle=True, random_state=seed + r).split(X, y, groups):
            m = make(); m.fit(X[tr], y[tr]); P[r, te] = m.predict_proba(X[te])[:, 1]
    return P


def table(score, y, tok, rows_, cuts, eligible=None):
    """Skip every (eligible) issue whose score is below the cut."""
    out = []
    n, npos = len(y), int(y.sum())
    elig = np.ones(n, bool) if eligible is None else eligible
    for c in cuts:
        skip = (score < c) & elig
        out.append(dict(cut=c, skipped=int(skip.sum()), skip_share=round(float(skip.mean()), 3),
                        neg_caught=round(float((skip & (y == 0)).sum() / (n - npos)), 3),
                        lost_local=int((skip & (y == 1)).sum()), lost_share=round(float((skip & (y == 1)).sum() / npos), 4),
                        rows_lost_share=round(float(rows_[skip].sum() / rows_.sum()), 4),
                        tokens_saved_share=round(float(tok[skip].sum() / tok.sum()), 3)))
    return out


def cmd_run():
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import roc_auc_score
    I = L.issues()
    places_by_state = collections.defaultdict(set)
    for f in os.listdir(L.PAR):
        if f.startswith("ML_"):
            p0 = json.load(open(os.path.join(L.PAR, f)))["pages"][0]
            places_by_state[p0.get("state")].add(re.sub(r"[^a-z ]", "", (p0.get("place") or "").lower()).strip())
    X, y, ids, tok_obs, nrows, nreg, left_out, distant_only = [], [], [], [], [], [], collections.Counter(), []
    n_auto = 0
    for iid, rec in I.items():
        if not rec["read"]:
            n_auto += 1; continue
        if not rec["regions"]:
            left_out["read only for pages without OCR"] += 1; continue
        v1, ok = C.features(rec)
        v2 = features2(rec, places_by_state) if ok else None
        if not ok or v2 is None:
            left_out["ALTO not available for the region pages"] += 1; continue
        lab = rec["local_rows"] > 0 or rec.get("replicate_local_rows", 0) > 0
        X.append(v1 + v2); y.append(int(lab)); ids.append(iid)
        tok_obs.append(L.tokens(iid) or np.nan)
        nrows.append(max(rec["local_rows"], rec.get("replicate_local_rows", 0)))
        nreg.append(len(rec["regions"]))
        distant_only.append(int(not lab and any(r.get("distant") for r in rec["result"]["reports"])))
    X = np.array(X, float); y = np.array(y); nrows = np.array(nrows, float); nreg = np.array(nreg)
    tok_obs = np.array(tok_obs, float); tok_obs[tok_obs <= 0] = np.nan
    distant_only = np.array(distant_only)
    groups = np.array([i.split("_")[1] for i in ids])
    # reader tokens: recorded for only some issues (feeder readers often report 0). Missing values are imputed with the
    # median of recorded issues with the same label and number of regions (capped at 4).
    rb = np.minimum(nreg, 4)
    tok = tok_obs.copy()
    for lab in (0, 1):
        for b in range(1, 5):
            m = (y == lab) & (rb == b)
            obs = tok_obs[m & ~np.isnan(tok_obs)]
            fill = np.median(obs) if len(obs) >= 3 else np.nanmedian(tok_obs[y == lab])
            tok[m & np.isnan(tok)] = fill
    names = C.NAMES + NAMES2
    print(f"{len(y)} read issues with OCR features ({y.sum()} local, {distant_only.sum()} distant-only, "
          f"{(1 - y).sum() - distant_only.sum()} nothing); auto-finished {n_auto}; left out {dict(left_out)}; "
          f"{len(set(groups))} papers; tokens recorded for {int((~np.isnan(tok_obs)).sum())}")
    res = dict(n=len(y), n_pos=int(y.sum()), n_distant_only=int(distant_only.sum()), n_auto_finished=n_auto,
               left_out=dict(left_out), n_papers=len(set(groups)), features=names,
               tokens_recorded=int((~np.isnan(tok_obs)).sum()),
               tokens_median_pos=float(np.nanmedian(tok_obs[y == 1])), tokens_median_neg=float(np.nanmedian(tok_obs[y == 0])))
    try:
        res["snapshot_commit"] = open(os.path.join(WORK, "snapshot_commit.txt")).read().strip()
    except OSError:
        pass
    gb = lambda: GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.8,  # noqa: E731
                                            random_state=0)
    lr = lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=3000, class_weight="balanced"))  # noqa: E731
    k1 = len(C.NAMES)
    arms = {"v1_features_boosting": (X[:, :k1], gb), "v2_features_boosting": (X, gb), "v2_features_logistic": (X, lr)}
    cuts = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4]
    scores = {}
    for name, (XX, make) in arms.items():
        P = grouped_cv(XX, y, groups, make)
        sc = P.mean(0); scores[name] = sc
        auc = roc_auc_score(y, sc)
        aucs = [roc_auc_score(y, P[r]) for r in range(len(P))]
        res[name] = dict(auc=round(float(auc), 3), auc_rep_range=[round(min(aucs), 3), round(max(aucs), 3)],
                         auc_distant_only_vs_local=round(float(roc_auc_score(y[(y == 1) | (distant_only == 1)],
                                                                             sc[(y == 1) | (distant_only == 1)])), 3),
                         table=table(sc, y, tok, nrows, cuts),
                         lost_share_rep_range={str(c): [round(float(min(((P[r] < c) & (y == 1)).sum() for r in range(len(P))) / y.sum()), 4),
                                                        round(float(max(((P[r] < c) & (y == 1)).sum() for r in range(len(P))) / y.sum()), 4)]
                                               for c in cuts},
                         distant_only_caught={str(c): round(float(((sc < c) & (distant_only == 1)).sum() / distant_only.sum()), 3)
                                              for c in cuts})
        print(f"\n{name}: AUC {auc:.3f} (reps {min(aucs):.3f}-{max(aucs):.3f}); distant-only vs local "
              f"{res[name]['auc_distant_only_vs_local']:.3f}")
        for r in res[name]["table"]:
            print(f"  p<{r['cut']:.2f}: skip {r['skip_share']:.0%} ({r['skipped']}), no-local caught {r['neg_caught']:.0%}, "
                  f"local lost {r['lost_share']:.1%} ({r['lost_local']}), rows lost {r['rows_lost_share']:.1%}, "
                  f"tokens saved {r['tokens_saved_share']:.0%}")
    best = "v2_features_boosting"
    sc = scores[best]
    m = gb(); m.fit(X, y)
    res["importance_v2_boosting"] = dict(sorted(((n, round(float(v), 3)) for n, v in zip(names, m.feature_importances_)),
                                                key=lambda t: -t[1]))
    # the local issues lost first, and the cheapest-to-skip no-local ones
    o = np.argsort(sc)
    res["lowest_scored"] = [dict(issue=ids[i], p=round(float(sc[i]), 3), local=int(y[i]), local_rows=int(nrows[i]),
                                 distant_only=int(distant_only[i])) for i in o[:40]]
    res["scores"] = {ids[i]: round(float(sc[i]), 4) for i in range(len(ids))}
    # production rule: skip only issues outside the paper-decade screen sample, or only in paper-decades known to
    # carry a local report (from other read issues)
    INDEX["rows"] = screen_sample_ids()
    if INDEX["rows"]:
        mr = collections.Counter((("screen" if INDEX["rows"].get(i, (0, ""))[0] else "non-screen"),
                                  "rank" + (INDEX["rows"].get(i, (0, "?"))[1] or "-"), "local" if y[k] else "no-local")
                                 for k, i in enumerate(ids))
        res["sample_and_month_rank"] = {" ".join(k): v for k, v in sorted(mr.items())}
        print("screen sample / month_rank / label:", res["sample_and_month_rank"])
        # month fall-back: a skipped rank-0 issue counts as "no local report", so rank 1 of that month is opened.
        # For each local issue lost at a cut, is there a later-rank issue of the same paper-month in the index?
        res["note_month_rank"] = ("a skip is finished as 'no local report', so the month's rank-1 issue opens exactly "
                                  "as it would after a read that found nothing; a wrongly skipped rank-0 issue can "
                                  "still yield that month's prices from rank 1 at the cost of one read")
    eligible = rule_eligibility(ids, y, I)
    for rname, el in eligible.items():
        res[f"rule_{rname}"] = dict(eligible=int(el.sum()), table=table(sc, y, tok, nrows, cuts, el))
        print(f"\nrule {rname}: {el.sum()} of {len(y)} reads eligible")
        for r in res[f"rule_{rname}"]["table"]:
            print(f"  p<{r['cut']:.2f}: skip {r['skip_share']:.0%}, local lost {r['lost_share']:.1%} ({r['lost_local']}), "
                  f"rows lost {r['rows_lost_share']:.1%}, tokens saved {r['tokens_saved_share']:.0%}")
    os.makedirs(L.OUT, exist_ok=True)
    json.dump(res, open(os.path.join(L.OUT, "ocr_screen_v2.json"), "w"), indent=1, default=float)
    print("\nwrote output/cost_tests/ocr_screen_v2.json")


def rule_eligibility(ids, y, I):
    """Which reads the classifier may skip under each owner rule.
    known_decade: another read issue of the same paper-decade (not this one) had a local report.
    non_sample: the issue is not a paper-decade screen sample issue (index column screen != 1), when the index is
    available in the queue worktree; month_rank 0 issues that are screen samples are therefore never skipped."""
    pd_local = collections.defaultdict(set)
    for iid, rec in I.items():
        if rec["local_rows"] > 0 or rec.get("replicate_local_rows", 0) > 0:
            pd_local[(iid.split("_")[1], iid.split("_")[2][:3])].add(iid)
    known = np.array([bool(pd_local[(i.split("_")[1], i.split("_")[2][:3])] - {i}) for i in ids])
    def done_at(i):
        try:
            return json.load(open(os.path.join(L.DONE, i + ".json"))).get("done_at") or ""
        except Exception:
            return ""
    t = {i: done_at(i) for i in I}
    known_before = np.array([any(t[j] and t[i] and t[j] < t[i] for j in pd_local[(i.split("_")[1], i.split("_")[2][:3])] - {i})
                             for i in ids])
    # known_decade_before: as production would see it, a local report in the paper-decade finished before this issue
    out = {"known_decade": known, "known_decade_before": known_before}
    samp = INDEX.get("rows")
    if samp is not None:
        ns = np.array([not samp.get(i, (False, ""))[0] for i in ids])
        out["non_sample"] = ns
        out["non_sample_and_known_decade"] = ns & known
    return out


INDEX = {}


def screen_sample_ids():
    import gzip
    try:
        src = json.loads(subprocess.run(["git", "-C", QWT, "show", "origin/queue-state:tasks/sources/markets_local.json"],
                                        capture_output=True, text=True, check=True).stdout)
        raw = subprocess.run(["git", "-C", QWT, "show", "origin/queue-state:" + src["index"]], capture_output=True,
                             check=True).stdout
    except Exception:
        return None
    lines = gzip.decompress(raw).decode().splitlines()
    hdr = lines[0].split("\t")
    out = {}
    for ln in lines[1:]:
        r = dict(zip(hdr, ln.split("\t")))
        out[f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['dateed'][8:] or 1)}"] = (r.get("screen") == "1", r.get("month_rank", ""))
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    {"snapshot": cmd_snapshot, "fetch": cmd_fetch, "run": cmd_run}[cmd]()
