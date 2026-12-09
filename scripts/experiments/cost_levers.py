"""Accuracy test of the cost levers that need one (owner, 2026-12-09; notes/cost_map.md, notes/cost_levers_test.md).

Sonnet single-shot reader (scripts/markets/single_reader.read_single, production rules and rules-block caching):
  A  pre-fetched zooms saved at SCALE 0.6 / 0.65 instead of 0.75 (prefetch_zooms.SCALE)
  B  effort low instead of medium
  C  A + B
Gold: the 40-issue Sonnet gate (output/cost_tests/sonnet_gate_ids.json; target = rows on which the stored first and
_R check readings agree) plus 40 more issues drawn the same way from the Opus-lane era (`select`), so ~2,000 target
rows. Scoring is sonnet_gate.py's (labels as word sets, prices as digits), plus local commodity CELLS: (issue,
product of data/ref commodity rules) of the target rows; a cell is lost when none of its target rows comes back.

  python3 scripts/experiments/cost_levers.py select              -> output/cost_tests/cost_levers_ids.json
  python3 scripts/experiments/cost_levers.py prep [--par 3]      readings + zooms fetched once at full size (kit_full),
                                                                  then shrunk per scale exactly as _shrink does
  python3 scripts/experiments/cost_levers.py run ARM REP [--par 3]   ARM = s<scale>_<effort>, e.g. s0.75_medium
  python3 scripts/experiments/cost_levers.py score               -> output/cost_tests/cost_levers_results.json

Work dir: $COST_LEVERS_DIR (default work/cost_tests/cost_levers; gitignored). LoC images (MARKET_STAGED_IMAGES=0:
the staged Hugging Face tars are 0.1-2.5 GB each).
"""
import argparse, collections, concurrent.futures as cf, json, os, random, re, shutil, subprocess, sys
from pathlib import Path

os.environ.setdefault("MARKET_STAGED_IMAGES", "0")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "experiments"), str(ROOT / "scripts" / "markets"), str(ROOT / "scripts" / "models")]
import compact_tsv  # noqa: E402
import commodities  # noqa: E402
import prefetch_zooms as pz  # noqa: E402
import single_reader as sr  # noqa: E402
import sonnet_gate as sg  # noqa: E402

G = Path(os.environ.get("COST_LEVERS_DIR", str(ROOT / "work" / "cost_tests" / "cost_levers")))
sg.G = G
GATE_IDS = json.load(open(ROOT / "output" / "cost_tests" / "sonnet_gate_ids.json"))
IDS_F = ROOT / "output" / "cost_tests" / "cost_levers_ids.json"
OUT = ROOT / "output" / "cost_tests" / "cost_levers_results.json"
QS = "origin/queue-state"
SONNET_ERA = "50d898f67d"      # Claude lanes switched to Sonnet single-shot here: targets must predate it


def ids():
    return json.load(open(IDS_F))["ids"] if IDS_F.exists() else GATE_IDS


def git(*a, inp=None):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, input=inp).stdout


def cat_many(paths):
    """{path: parsed json or None} for paths on queue-state, via one git cat-file --batch"""
    inp = "".join(f"{QS}:{p}\n" for p in paths)
    p = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input=inp.encode(), capture_output=True)
    out, buf, i = {}, p.stdout, 0
    for path in paths:
        nl = buf.index(b"\n", i)
        head = buf[i:nl].decode()
        i = nl + 1
        if head.endswith("missing"):
            out[path] = None
            continue
        n = int(head.split()[-1])
        try:
            out[path] = json.loads(buf[i:i + n])
        except ValueError:
            out[path] = None
        i += n + 1
    return out


# ---------------------------------------------------------------- select
def select(a):
    """40 more issues as the gate's first 25 were drawn: double-read (first + _R), both readings made before the
    Sonnet switch, 1880-1919, >= 90% of rows agreeing (and >= 5 agreed rows), one issue per paper and none of the
    gate's papers, at most 10 per decade; seeded draw"""
    era = set(git("rev-list", f"{SONNET_ERA}..{QS.replace('queue-state', 'main')}").split())
    rs = [l.rstrip("/").split("/")[-1][:-2] for l in git("ls-tree", "--name-only", QS, "results/market_local/").split()
          if l.endswith("_R")]
    rs = [t for t in rs if t.startswith("ML_") and 1880 <= int(re.search(r"_(\d{4})\d{4}e\d+$", t).group(1)) <= 1919]
    gate_papers = {t.split("_")[1] for t in GATE_IDS}
    rs = [t for t in rs if t.split("_")[1] not in gate_papers]
    done = cat_many([f"done/{t}.json" for t in rs] + [f"done/{t}_R.json" for t in rs])
    rs = [t for t in rs if done[f"done/{t}.json"] and done[f"done/{t}_R.json"]
          and done[f"done/{t}.json"].get("main_commit") not in era and done[f"done/{t}_R.json"].get("main_commit") not in era]
    print(len(rs), "double-read issues 1880-1919 before the Sonnet switch, other papers", flush=True)
    rd = cat_many([f"results/market_local/{t}/issue.json" for t in rs] + [f"results/market_local/{t}_R/issue.json" for t in rs])
    ok = []
    for t in rs:
        a1, b1 = sg.stored_rows(rd[f"results/market_local/{t}/issue.json"]), sg.stored_rows(rd[f"results/market_local/{t}_R/issue.json"])
        cb = collections.Counter((x, y) for x, y, _ in b1)
        agree = 0
        for x, y, _ in a1:
            if cb[(x, y)] > 0:
                cb[(x, y)] -= 1
                agree += 1
        if agree >= 5 and agree >= 0.9 * max(len(a1), len(b1)):
            ok.append(t)
    print(len(ok), "with >= 90% agreement and >= 5 agreed rows", flush=True)
    rnd = random.Random(a.seed)
    rnd.shuffle(ok)
    pick, papers, dec = [], set(), collections.Counter()
    for t in ok:
        p, d = t.split("_")[1], int(t.split("_")[2][:3])
        if p in papers or dec[d] >= 10:
            continue
        pick.append(t); papers.add(p); dec[d] += 1
        if len(pick) == a.n:
            break
    print(len(pick), "picked", dict(dec))
    json.dump({"about": "cost_levers.py select: the 40 Sonnet-gate issues + 40 more drawn the same way (seed "
               f"{a.seed})", "gate": GATE_IDS, "extra": pick, "ids": GATE_IDS + pick}, open(IDS_F, "w"), indent=1)


# ---------------------------------------------------------------- prep
def set_scale(s):
    pz.SCALE = s
    pz.SCALED = f"prefetch_zooms scale {s}".encode()


def prep_one(tid):
    P = sg.show(f"tasks/params/{tid}.json")
    reg = sg.show(f"results/market_local/{tid}/regions.json")
    r1, r2 = sg.show(f"results/market_local/{tid}/issue.json"), sg.show(f"results/market_local/{tid}_R/issue.json")
    (G / "readings").mkdir(parents=True, exist_ok=True)
    json.dump({"first": r1, "check": r2}, open(G / "readings" / f"{tid}.json", "w"), indent=1)
    W = G / "kit_full" / tid
    if not (W / "zooms.json").exists():
        (W / "out").mkdir(parents=True, exist_ok=True)
        json.dump(P, open(W / "params.json", "w"), indent=1)
        json.dump(reg, open(W / "regions.json", "w"), indent=1)
        z = pz.prefetch(str(W / "params.json"), str(W))       # SCALE 1 in this process: full size
        if z is None:
            return tid, "FETCH FAILED"
    return tid, len(json.load(open(W / "zooms.json")))


def derive(tid, s):
    """kit_s<scale>: kit_full's images shrunk to scale s by prefetch_zooms._shrink (as production saves them)"""
    src, dst = G / "kit_full" / tid, G / f"kit_s{s}" / tid
    if (dst / "zooms.json").exists():
        return
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    set_scale(s)
    zs = json.load(open(src / "zooms.json"))
    for z in zs:
        z["path"] = z["path"].replace(str(src), str(dst))
        pz._shrink(z["path"])
    json.dump(zs, open(dst / "zooms.json", "w"), indent=1)


def prep(a):
    set_scale(1.0)
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, s in ex.map(prep_one, ids()):
            print("prep", tid, s, flush=True)
    for tid in ids():
        if (G / "kit_full" / tid / "zooms.json").exists():
            for s in a.scales:
                derive(tid, s)


# ---------------------------------------------------------------- run
def parse_arm(arm):
    m = re.fullmatch(r"s([\d.]+)_(low|medium|high)", arm)
    return float(m.group(1)), m.group(2)


def run_one(arm, rep, tid):
    s, effort = parse_arm(arm)
    A = G / "runs" / f"{arm}_r{rep}"
    A.mkdir(parents=True, exist_ok=True)
    out = A / f"{tid}.json"
    if out.exists():
        return tid, "cached"
    kit = G / f"kit_s{s}" / tid
    if not (kit / "zooms.json").exists():
        return tid, "no kit"
    W = A / tid
    if W.exists():
        shutil.rmtree(W)
    shutil.copytree(kit, W)
    zs = [dict(z, path=z["path"].replace(str(kit), str(W))) for z in json.load(open(kit / "zooms.json"))]
    json.dump(zs, open(W / "zooms.json", "w"), indent=1)
    rec = sr.read_single(tid, str(W / "params.json"), str(W), zs, effort=effort)
    rec["images_final"] = len(rec.pop("zooms", None) or zs)     # after any MORE enlargement
    rec["zooms"] = len(zs)                                       # images first shown
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    shutil.rmtree(W / "pages", ignore_errors=True)       # images: kit + enlargements no longer needed
    return tid, f"${rec['cost']:.4f} ok={rec['ok']} retried={rec.get('retried')} enlarged={rec.get('enlarged')}"


def run(a):
    s, _ = parse_arm(a.arm)
    set_scale(s)                     # enlarged zooms (MORE re-reads) are saved at the arm's scale too
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, msg in ex.map(lambda t: run_one(a.arm, a.rep, t), a.only or ids()):
            print(a.arm, a.rep, tid, msg, flush=True)


# ---------------------------------------------------------------- score
def product(w):
    c = commodities.classify_name(w.get("commodity_text") or "", w.get("section"))
    return c["product"] or ("?" + sg.lab(w))


def target_rows(tid):
    """the agreed rows (label, price, report index, product) of the stored first and check readings"""
    R = json.load(open(G / "readings" / f"{tid}.json"))
    a = [(sg.lab(w), sg.canon(w.get("price_text")), i, product(w)) for i, r in enumerate((R["first"] or {}).get("reports") or [])
         if not r.get("distant") for w in r.get("rows") or []]
    cb = collections.Counter((x, y) for x, y, _ in sg.stored_rows(R["check"]))
    out = []
    for x, y, i, p in a:
        if cb[(x, y)] > 0:
            cb[(x, y)] -= 1
            out.append((x, y, i, p))
    return out


def score_one(text, tid, W):
    """sonnet_gate.score_one's matching, keeping which target rows matched (for cells)"""
    T = target_rows(tid)
    K = W if (W / "zooms.json").exists() else G / "kit_full" / tid
    P = str(G / "kit_full" / tid / "params.json")
    zs = json.load(open(K / "zooms.json"))
    errs, got = sr.check(text, tid, P, zs) if text else (["empty"], None)
    cells = collections.defaultdict(lambda: [0, 0])
    for _, _, _, p in T:
        cells[p][1] += 1
    if errs:
        return dict(target=len(T), matched=0, differ=0, missed=len(T), invalid=True, rows_read=0,
                    cells=len(cells), cells_lost=sorted(cells), errors=errs[:5])
    rows = [(sg.lab(w), sg.canon(w.get("price_text"))) for r in got["reports"] if not r["distant"] for w in r["rows"]]
    left = collections.Counter(rows)
    labs = collections.Counter(x for x, _ in rows)
    hit = [False] * len(T)
    for k, (x, y, i, p) in enumerate(T):            # 1. same words, same digits
        if left[(x, y)] > 0:
            left[(x, y)] -= 1; labs[x] -= 1; hit[k] = True
    for k, (x, y, i, p) in enumerate(T):            # 2. same digits, one label's words inside the other's
        if hit[k]:
            continue
        kk = next((kk for kk, n in left.items() if n > 0 and kk[1] == y and sg.lab_near(kk[0], x)), None)
        if kk:
            left[kk] -= 1; labs[kk[0]] -= 1; hit[k] = True
    differ = missed = 0
    for k, (x, y, i, p) in enumerate(T):            # 3. same label, other digits = differ; else missed
        if hit[k]:
            cells[p][0] += 1
        elif labs[x] > 0:
            labs[x] -= 1; differ += 1
        else:
            missed += 1
    return dict(target=len(T), matched=sum(hit), differ=differ, missed=missed, invalid=False, rows_read=len(rows),
                cells=len(cells), cells_lost=sorted(p for p, (m, n) in cells.items() if m == 0))


def score(a):
    I = ids()
    res = dict(ids=I, arms={})
    for A in sorted((G / "runs").glob("*_r*")):
        recs = {t: json.load(open(A / f"{t}.json")) for t in I if (A / f"{t}.json").exists()}
        if len(recs) < len(I) and not a.partial:
            print("incomplete", A.name, len(recs))
            continue
        per = {t: score_one(r["text"] if r.get("ok") else "", t, A / t) for t, r in recs.items()}
        tt = {k: sum(p[k] for p in per.values()) for k in ("target", "matched", "differ", "missed", "rows_read", "cells")}
        tt.update(invalid=sum(p["invalid"] for p in per.values()),
                  cells_lost=sum(len(p["cells_lost"]) for p in per.values()),
                  cost_per_issue=sum(r["cost"] for r in recs.values()) / len(recs),
                  retries=sum(bool(r.get("retried")) for r in recs.values()),
                  enlarged=sum(bool(r.get("enlarged")) for r in recs.values()),
                  usage={k: sum((r.get("usage") or {}).get(k) or 0 for r in recs.values()) / len(recs) for k in sr.USAGE_KEYS},
                  n=len(recs))
        tt["pct"] = round(100 * tt["matched"] / tt["target"], 2)
        res["arms"][A.name] = dict(totals=tt, per_issue={t: {k: v for k, v in p.items()} for t, p in per.items()},
                                   cost={t: r["cost"] for t, r in recs.items()})
        print(f"{A.name:18} n={len(recs)} {tt['matched']}/{tt['target']} ({tt['pct']}%) differ {tt['differ']} missed "
              f"{tt['missed']} invalid {tt['invalid']} cells lost {tt['cells_lost']}/{tt['cells']} retries {tt['retries']} "
              f"enlarged {tt['enlarged']} ${tt['cost_per_issue']:.4f} "
              f"(in {tt['usage']['in']:.0f} cr {tt['usage']['cache_read']:.0f} cw {tt['usage']['cache_write']:.0f} "
              f"out {tt['usage']['out']:.0f} think {tt['usage']['think']:.0f})")
    json.dump(res, open(a.out, "w"), indent=1, ensure_ascii=False)


def table(a):
    """per arm (all its reps): accuracy, cells lost, $/issue; run-to-run noise among reps of one arm; the paired
    difference to the production arm (s0.75_medium) with a bootstrap over issues (95% interval)"""
    R = json.load(open(a.res))
    arms = collections.defaultdict(list)
    for name, v in R["arms"].items():
        arms[name.rsplit("_r", 1)[0]].append(v)
    I = R["ids"]
    base = "s0.75_medium"

    def per_issue(reps, k):
        return {t: sum(v["per_issue"][t][k] if k != "cells_lost" else len(v["per_issue"][t][k]) for v in reps) / len(reps) for t in I}
    tgt = sum(arms[base][0]["per_issue"][t]["target"] for t in I)
    bm = per_issue(arms[base], "matched")
    rnd = random.Random(1)
    lines = ["| arm | runs | accuracy per run (%) | mean (%) | Δ vs production (points, 95% CI) | cells lost per run (of "
             f"{arms[base][0]['totals']['cells']}) | differ / missed (mean) | invalid | $/issue per run | mean $/issue | Δ $ |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    bc = sum(v["totals"]["cost_per_issue"] for v in arms[base]) / len(arms[base])
    for arm in sorted(arms, key=lambda x: (x != base, x)):
        reps = arms[arm]
        pcts = [v["totals"]["pct"] for v in reps]
        m = per_issue(reps, "matched")
        d = 100 * (sum(m.values()) - sum(bm.values())) / tgt
        boots = []
        for _ in range(2000):
            smp = [rnd.choice(I) for _ in I]
            boots.append(100 * sum(m[t] - bm[t] for t in smp) / sum(arms[base][0]["per_issue"][t]["target"] for t in smp))
        boots.sort()
        cost = [v["totals"]["cost_per_issue"] for v in reps]
        mc = sum(cost) / len(cost)
        lines.append(f"| {arm} | {len(reps)} | {', '.join(f'{p:.2f}' for p in pcts)} | {sum(pcts) / len(pcts):.2f} | "
                     + ("-" if arm == base else f"{d:+.2f} ({boots[50]:+.2f} to {boots[1949]:+.2f})") + " | "
                     f"{', '.join(str(v['totals']['cells_lost']) for v in reps)} | "
                     f"{sum(v['totals']['differ'] for v in reps) / len(reps):.1f} / {sum(v['totals']['missed'] for v in reps) / len(reps):.1f} | "
                     f"{sum(v['totals']['invalid'] for v in reps)} | {', '.join(f'{c:.4f}' for c in cost)} | {mc:.4f} | "
                     + ("-" if arm == base else f"{100 * (mc - bc) / bc:+.0f}%") + " |")
    lines += ["", "| arm | input (uncached) | cache read | cache write | output | thinking | retries | MORE re-reads |",
              "|---|---|---|---|---|---|---|---|"]
    for arm in sorted(arms, key=lambda x: (x != base, x)):
        reps = arms[arm]
        u = {k: sum(v["totals"]["usage"][k] for v in reps) / len(reps) for k in sr.USAGE_KEYS}
        lines.append(f"| {arm} | {u['in']:.0f} | {u['cache_read']:.0f} | {u['cache_write']:.0f} | {u['out']:.0f} | "
                     f"{u['think']:.0f} | {sum(v['totals']['retries'] for v in reps) / len(reps):.1f} | "
                     f"{sum(v['totals']['enlarged'] for v in reps) / len(reps):.1f} |")
    for arm, reps in arms.items():          # run-to-run noise: pairwise differences between reps of one arm
        ps = [v["totals"]["pct"] for v in reps]
        cl = [v["totals"]["cells_lost"] for v in reps]
        if len(ps) > 1:
            lines.append(f"\nnoise {arm}: accuracy range {max(ps) - min(ps):.2f} points over {len(ps)} runs; "
                         f"cells lost {min(cl)}-{max(cl)}")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("select"); s.add_argument("--n", type=int, default=40); s.add_argument("--seed", type=int, default=20261210)
    p = sp.add_parser("prep"); p.add_argument("--par", type=int, default=3)
    p.add_argument("--scales", type=float, nargs="*", default=[0.75, 0.65, 0.6])
    r = sp.add_parser("run"); r.add_argument("arm"); r.add_argument("rep", type=int)
    r.add_argument("--par", type=int, default=3); r.add_argument("--only", nargs="*")
    sc = sp.add_parser("score"); sc.add_argument("--partial", action="store_true"); sc.add_argument("--out", default=str(OUT))
    t = sp.add_parser("table"); t.add_argument("--res", default=str(OUT))
    a = ap.parse_args()
    {"select": select, "prep": prep, "run": run, "score": score, "table": table}[a.cmd](a)


if __name__ == "__main__":
    main()
