"""Gate test of the crop + headnote change (notes/crop_headnote_fix.md, 2026-12-09): larger minimum zooms
(prefetch_zooms.MIN_W / MIN_BELOW), up to two MORE re-reads (single_reader.MORE_ROUNDS) and the headnote-columns rule,
on the 80-issue gold set of notes/cost_levers_test.md, with its harness (cost_levers.py: same readings, scorer, cells).

  COST_LEVERS_DIR=<scratch> python3 scripts/experiments/crop_headnote_test.py prep        zooms fetched with the NEW plan
  COST_LEVERS_DIR=<scratch> python3 scripts/experiments/crop_headnote_test.py run REP     arm s0.75_medium, this code
  COST_LEVERS_DIR=<scratch> python3 scripts/experiments/crop_headnote_test.py score       -> output/cost_tests/crop_headnote_results.json
  COST_LEVERS_DIR=<scratch> python3 scripts/experiments/crop_headnote_test.py table       new runs vs production's 5 runs
  COST_LEVERS_DIR=<scratch> python3 scripts/experiments/crop_headnote_test.py spot        the 5 headnote issues, new reader

Production's runs are taken from output/cost_tests/cost_levers_results.json (arm s0.75_medium, 5 runs, same gold).
"""
import argparse, collections, concurrent.futures as cf, json, os, random, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
import cost_levers as cl  # noqa: E402

# ablations (each in its own COST_LEVERS_DIR): CROP=old fetches the zooms with the old plan (no minimum size),
# RULE=old drops the headnote sentence from the reader rules, MORE_ROUNDS=1 keeps one enlargement
if os.environ.get("CROP") == "old":
    cl.pz.MIN_W = cl.pz.MIN_BELOW = 0
if os.environ.get("RULE") == "old":
    _i = cl.pz.RULES_BASE.index(" If a note under the heading says what the columns mean")
    _j = cl.pz.RULES_BASE.index("two rows, not a range.", _i) + len("two rows, not a range.")
    cl.pz.RULES_BASE = cl.pz.RULES_BASE[:_i] + cl.pz.RULES_BASE[_j:]
if os.environ.get("MORE_ROUNDS"):
    cl.sr.MORE_ROUNDS = int(os.environ["MORE_ROUNDS"])
OUT = Path(os.environ.get("CROP_OUT", str(ROOT / "output" / "cost_tests" / "crop_headnote_results.json")))
PROD = ROOT / "output" / "cost_tests" / "cost_levers_results.json"
ARM = "s0.75_medium"
SPOT = ["ML_sn87052143_18760527e1", "ML_sn87052143_18850418e1", "ML_sn87052143_18870122e1",
        "ML_sn93060412_18870618e1", "ML_sn82016419_18710505e1"]


def prep(a):
    cl.prep(argparse.Namespace(par=a.par, scales=[0.75]))


def run(a):
    cl.run(argparse.Namespace(arm=ARM, rep=a.rep, par=a.par, only=None))


def score(a):
    cl.score(argparse.Namespace(partial=a.partial, out=str(OUT)))


def table(a):
    new = json.load(open(OUT))["arms"]
    prod = {k: v for k, v in json.load(open(PROD))["arms"].items() if k.rsplit("_r", 1)[0] == ARM}
    I = json.load(open(PROD))["ids"]
    rnd = random.Random(1)

    def mean(reps, k):
        return sum(v["totals"][k] for v in reps) / len(reps)

    def per(reps):
        return {t: sum(v["per_issue"][t]["matched"] for v in reps) / len(reps) for t in I}
    P, N = list(prod.values()), list(new.values())
    pm, nm = per(P), per(N)
    tgt = {t: P[0]["per_issue"][t]["target"] for t in I}
    boots = []
    for _ in range(2000):
        s = [rnd.choice(I) for _ in I]
        boots.append(100 * sum(nm[t] - pm[t] for t in s) / sum(tgt[t] for t in s))
    boots.sort()
    lines = ["| arm | runs | accuracy per run (%) | mean | cells lost per run | mean cells lost | differ / missed "
             "(mean) | invalid | MORE re-reads / 2nd rounds | $/issue (mean) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, reps in (("production", P), ("crop + headnote", N)):
        rounds = ""
        if reps is N:
            rr = [sum(1 for t in I if (Path(os.environ.get("COST_LEVERS_DIR", "")) / "runs" / k / f"{t}.json").exists()
                      and json.load(open(Path(os.environ["COST_LEVERS_DIR"]) / "runs" / k / f"{t}.json")).get("more_rounds", 0) >= 2)
                  for k in new]
            rounds = f" / {sum(rr) / len(rr):.1f}"
        pcts = ", ".join("%.2f" % v["totals"]["pct"] for v in reps)
        lines.append(f"| {name} | {len(reps)} | {pcts} | "
                     f"{mean(reps, 'pct'):.2f} | {', '.join(str(v['totals']['cells_lost']) for v in reps)} | "
                     f"{mean(reps, 'cells_lost'):.1f} | {mean(reps, 'differ'):.1f} / {mean(reps, 'missed'):.1f} | "
                     f"{sum(v['totals']['invalid'] for v in reps)} | {mean(reps, 'enlarged'):.1f}{rounds} | "
                     f"{mean(reps, 'cost_per_issue'):.4f} |")
    d = 100 * (sum(nm.values()) - sum(pm.values())) / sum(tgt.values())
    lines.append(f"\npaired Δ accuracy (new − production means): {d:+.2f} points (95% CI {boots[50]:+.2f} to "
                 f"{boots[1949]:+.2f})")
    lines += ["", "| arm | input (uncached) | cache read | output | thinking |", "|---|---|---|---|---|"]
    for name, reps in (("production", P), ("crop + headnote", N)):
        u = {k: sum(v["totals"]["usage"][k] for v in reps) / len(reps) for k in ("in", "cache_read", "out", "think")}
        lines.append(f"| {name} | {u['in']:.0f} | {u['cache_read']:.0f} | {u['out']:.0f} | {u['think']:.0f} |")
    # per-issue: the biggest changes
    ch = sorted(I, key=lambda t: nm[t] - pm[t])
    lines += ["", "| issue | target | production mean matched | new mean matched | Δ |", "|---|---|---|---|---|"]
    for t in ch[:8] + ch[-8:]:
        lines.append(f"| {t} | {tgt[t]} | {pm[t]:.1f} | {nm[t]:.1f} | {nm[t] - pm[t]:+.1f} |")
    print("\n".join(lines))


def spot_one(tid):
    import single_reader as sr
    G = cl.G / "spot"
    W = G / tid
    out = G / f"{tid}.json"
    if out.exists():
        return tid, "cached"
    if W.exists():
        shutil.rmtree(W)
    (W / "out").mkdir(parents=True)
    json.dump(cl.sg.show(f"tasks/params/{tid}.json"), open(W / "params.json", "w"), indent=1)
    json.dump(cl.sg.show(f"results/market_local/{tid}/regions.json"), open(W / "regions.json", "w"), indent=1)
    json.dump(cl.sg.show(f"results/market_local/{tid}/issue.json"), open(G / f"{tid}.stored.json", "w"), indent=1)
    zs = cl.pz.prefetch(str(W / "params.json"), str(W))
    if zs is None:
        return tid, "FETCH FAILED"
    rec = sr.read_single(tid, str(W / "params.json"), str(W), zs)
    rec["zooms"] = [z["box"] for z in rec.get("zooms") or zs]
    if rec.get("ok"):
        rec["parsed"] = sr.check(rec["text"], tid, str(W / "params.json"), zs)[1]
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    return tid, f"${rec['cost']:.4f} ok={rec['ok']} enlarged={rec.get('enlarged')}"


def spot(a):
    cl.set_scale(0.75)
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, msg in ex.map(spot_one, a.only or SPOT):
            print("spot", tid, msg, flush=True)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prep"); p.add_argument("--par", type=int, default=3)
    r = sp.add_parser("run"); r.add_argument("rep", type=int); r.add_argument("--par", type=int, default=3)
    s = sp.add_parser("score"); s.add_argument("--partial", action="store_true")
    sp.add_parser("table")
    o = sp.add_parser("spot"); o.add_argument("--par", type=int, default=3); o.add_argument("--only", nargs="*")
    a = ap.parse_args()
    {"prep": prep, "run": run, "score": score, "table": table, "spot": spot}[a.cmd](a)


if __name__ == "__main__":
    main()
