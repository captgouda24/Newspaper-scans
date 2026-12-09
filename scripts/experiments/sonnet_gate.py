"""Gate for switching the Claude reader lanes to Sonnet single-shot (owner, 2026-12-09; notes/all_markets.md).

40 issues with local market reports, 1880-1919, each read twice in production (first reading and its _R check
reading on queue-state results/market_local) with >= 90% of rows agreeing; one issue per paper, at most 7 per decade
(output/cost_tests/sonnet_gate_ids.json, first 25; picked with seed 20261209), plus the 15 other issues of the
effort-routing validation set (claude/effort-routing, output/cost_tests/effort_routing_val/: >= 95% agreement, 2 big
+ 2 small per decade). Target = the rows the two stored readings agree
on (label = letters of commodity + grade; price = digits, fractions and '?').

Arms:
  sonnet_new  scripts/markets/single_reader.read_single (the new production reader: v2 rules, zooms padded 0.10 above,
              bbox repair, one retry), Sonnet, effort medium
  opus_prod   the current production reader on main: scripts/lanes.py's Claude lane (Opus lean, effort medium) with
              main's v1 compact prompt (local reports only) and main's zoom padding (0.06)

  python3 scripts/experiments/sonnet_gate.py prep
  python3 scripts/experiments/sonnet_gate.py run sonnet_new REP [--par 3]
  python3 scripts/experiments/sonnet_gate.py run opus_prod REP [--par 3]
  python3 scripts/experiments/sonnet_gate.py score         -> output/cost_tests/sonnet_gate_results.json
Raw outputs: work/cost_tests/allmk/gate/ (gitignored).
"""
import argparse, collections, concurrent.futures as cf, json, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "experiments"), str(ROOT / "scripts" / "markets"), str(ROOT / "scripts" / "models")]
import compact_tsv  # noqa: E402
import market_place_lookup as mpl  # noqa: E402
import prefetch_zooms as pz  # noqa: E402
import single_reader as sr  # noqa: E402

G = ROOT / "work" / "cost_tests" / "allmk" / "gate"
V1 = ROOT / "work" / "cost_tests" / "allmk" / "v1mods"       # main's prefetch_zooms.py / compact_tsv.py (v1 prompt)
IDS = json.load(open(ROOT / "output" / "cost_tests" / "sonnet_gate_ids.json"))
OUT = ROOT / "output" / "cost_tests" / "sonnet_gate_results.json"
QS = "origin/queue-state"


def show(path):
    p = subprocess.run(["git", "show", f"{QS}:{path}"], cwd=ROOT, capture_output=True, text=True)
    return json.loads(p.stdout) if p.returncode == 0 else None


def prep(a):
    """per issue: params, regions (as the production reader got them) and the two stored readings; zooms fetched twice:
    kit_v2 with the new padding (0.10 above and below) and gap bridging, kit_v1 as main makes them (0.06, no bridging)"""
    for tid in IDS:
        P = show(f"tasks/params/{tid}.json")
        reg = show(f"results/market_local/{tid}/regions.json")
        r1, r2 = show(f"results/market_local/{tid}/issue.json"), show(f"results/market_local/{tid}_R/issue.json")
        (G / "readings").mkdir(parents=True, exist_ok=True)
        json.dump({"first": r1, "check": r2}, open(G / "readings" / f"{tid}.json", "w"), indent=1)
        for kit, up in (("kit_v2", pz.PAD_UP), ("kit_v1", 0.06)):
            W = G / kit / tid
            if (W / "zooms.json").exists():
                continue
            (W / "out").mkdir(parents=True, exist_ok=True)
            json.dump(P, open(W / "params.json", "w"), indent=1)
            json.dump(reg, open(W / "regions.json", "w"), indent=1)
            json.dump({"schema": compact_tsv.SCHEMA, "issue": tid, "pages_checked": [], "reports": [],
                       "screen": (r1 or {}).get("screen"), "notes": None}, open(W / "out" / "issue.json", "w"))
            old = pz.PAD_UP, pz.PAD_Y, pz.BRIDGE
            pz.PAD_UP, pz.PAD_Y, pz.BRIDGE = (up, up, True) if kit == "kit_v2" else (0.06, 0.06, False)   # main: 0.06
            try:
                z = pz.prefetch(str(W / "params.json"), str(W))
            finally:
                pz.PAD_UP, pz.PAD_Y, pz.BRIDGE = old
            print(kit, tid, None if z is None else len(z), flush=True)


def run_one(arm, rep, tid):
    A = G / "runs" / f"{arm}_r{rep}"
    A.mkdir(parents=True, exist_ok=True)
    out = A / f"{tid}.json"
    if out.exists():
        return tid, "cached"
    kit = G / ("kit_v2" if arm == "sonnet_new" else "kit_v1") / tid
    W = A / tid
    if W.exists():
        shutil.rmtree(W)
    shutil.copytree(kit, W)
    zs = [dict(z, path=z["path"].replace(str(kit), str(W))) for z in json.load(open(kit / "zooms.json"))]
    json.dump(zs, open(W / "zooms.json", "w"), indent=1)
    P = str(W / "params.json")
    if arm == "sonnet_new":
        rec = sr.read_single(tid, P, str(W), zs)     # (zs: the images shown, for the page check)
        rec["zooms"] = len(zs)
    else:
        p = subprocess.run([sys.executable, str(V1 / "v1prompt.py"), tid, P, str(W), str(W / "zooms.json"),
                            str(ROOT / "scripts" / "markets")], capture_output=True, text=True).stdout
        (A / f"{tid}.prompt.txt").write_text(p)
        argv = ["claude", "-p", p, "--system-prompt", sr.LEAN_SYS, "--tools", "Read,Write,Bash", "--setting-sources", "",
                "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--permission-mode",
                "dontAsk", "--settings", str(ROOT / ".claude" / "headless-settings.json"), "--model", "opus",
                "--effort", "medium", "--output-format", "stream-json", "--verbose"]
        r = sr._stream(subprocess.run(argv, cwd=ROOT, env=sr._env(), stdin=subprocess.DEVNULL, capture_output=True,
                                      text=True, timeout=1800).stdout)
        f = W / compact_tsv.TSV_NAME
        txt = f.read_text() if f.exists() else ""
        errs = sr.check(txt, tid, P)[0] if txt else ["no issue.tsv"]
        rec = dict(cost=r["cost"], tokens=r["tokens"], ok=not errs, errors=errs, text=txt, retried=False,
                   extra_zooms=len(list(W.glob("pages/*/zoom*.jpg"))) - sum(z["kind"] == "zoom" for z in zs))
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    return tid, f"${rec['cost']:.4f} ok={rec['ok']} retried={rec.get('retried')}"


def run(a):
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, s in ex.map(lambda t: run_one(a.arm, a.rep, t), a.only or IDS):
            print(a.arm, a.rep, tid, s, flush=True)


# ---------------------------------------------------------------- scoring
def canon(v):
    return re.sub(r"[^0-9/?]", "", (v or "").replace("½", "1/2").replace("¼", "1/4").replace("¾", "3/4"))


def lab(w):
    """commodity + grade as a sorted word list: 'Wheat | Old' = 'Old Wheat'; the field split does not matter"""
    t = re.sub(r"[^a-z ]", " ", ((w.get("commodity_text") or "") + " " + (w.get("grade_text") or "")).lower())
    return " ".join(sorted(re.sub(r"(?<=[a-z]{3})s$", "", x) for x in t.split()))   # 'lambs' = 'lamb'


def lab_near(a, b):
    """one label's words contain the other's ('hay no 1 timothy loose at owosso' / 'no 1 timothy loose at owosso')"""
    x, y = set(a.split()), set(b.split())
    return bool(x and y) and (x <= y or y <= x)


def stored_rows(d):
    """local rows of a stored (v1) reading with their report index"""
    return [(lab(w), canon(w.get("price_text")), i) for i, r in enumerate((d or {}).get("reports") or [])
            if not r.get("distant") for w in r.get("rows") or []]


def target(tid):
    R = json.load(open(G / "readings" / f"{tid}.json"))
    a, b = stored_rows(R["first"]), stored_rows(R["check"])
    cb = collections.Counter((x, y) for x, y, _ in b)
    out = []
    for x, y, i in a:
        if cb[(x, y)] > 0:
            cb[(x, y)] -= 1
            out.append((x, y, i))
    return out, R["first"]


def score_one(text, tid, L, A=None):
    T, first = target(tid)
    K = A / tid if A is not None and (A / tid / "zooms.json").exists() else G / "kit_v2" / tid   # the images shown
    P = str(K / "params.json")
    zs = json.load(open(K / "zooms.json"))
    errs, got = sr.check(text, tid, P, zs) if text else (["empty"], None)
    if errs:
        return dict(target=len(T), matched=0, target_sure=sum("?" not in y for _, y, _ in T), matched_sure=0, invalid=True, errors=errs)
    rows = [(lab(w), canon(w.get("price_text")), r) for r in got["reports"] if not r["distant"] for w in r["rows"]]
    left = collections.Counter((x, y) for x, y, _ in rows)
    labs = collections.Counter(x for x, _, _ in rows)
    matched, differ, missed = 0, [], []
    per_rep = collections.defaultdict(lambda: [0, 0])
    rest = []
    sure = sum("?" not in y for _, y, _ in T)       # target rows both readers could read
    matched_sure = 0
    for x, y, i in T:                       # 1. same words, same digits
        per_rep[i][1] += 1
        if left[(x, y)] > 0:
            left[(x, y)] -= 1
            labs[x] -= 1
            matched += 1
            matched_sure += "?" not in y
            per_rep[i][0] += 1
        else:
            rest.append((x, y, i))
    rest2 = []
    for x, y, i in rest:                    # 2. same digits, one label's words inside the other's
        k = next((k for k, n in left.items() if n > 0 and k[1] == y and lab_near(k[0], x)), None)
        if k:
            left[k] -= 1
            labs[k[0]] -= 1
            matched += 1
            matched_sure += "?" not in y
            per_rep[i][0] += 1
        else:
            rest2.append((x, y, i))
    for x, y, i in rest2:                   # 3. same label, other digits = differ; else missed
        if labs[x] > 0:
            labs[x] -= 1
            differ.append((x, y))
        else:
            missed.append((x, y))
    lccn = mpl.lccn_of(tid)
    other = collections.Counter()
    for r in got["reports"]:
        if not r["distant"] and r["rows"]:
            other[mpl.resolve(r.get("market_place"), lccn, r.get("heading"), L)["tier"]] += len(r["rows"])
    lost_reports = [(first["reports"][i].get("market_place") or first["reports"][i].get("heading"), m, n)
                    for i, (m, n) in per_rep.items() if n >= 3 and m / n < 0.5]
    return dict(target=len(T), matched=matched, target_sure=sure, matched_sure=matched_sure, differ=len(differ), missed=len(missed), differ_rows=differ,
                missed_rows=missed, rows_read=len(rows), rows_by_tier=dict(other), lost_reports=lost_reports,
                wire_noted=sum(1 for r in got["reports"] if r["distant"]), invalid=False)


def score(a):
    L = mpl.Lookup()
    res = dict(ids=IDS, arms={})
    for A in sorted((G / "runs").glob("*_r*")):
        recs = {t: json.load(open(A / f"{t}.json")) for t in IDS if (A / f"{t}.json").exists()}
        if len(recs) < len(IDS) and not a.partial:
            print("incomplete", A.name, len(recs))
            continue
        per = {t: score_one(r["text"] if r.get("ok") or "opus" in A.name else "", t, L, A) for t, r in recs.items()}
        tt = {k: sum(p.get(k, 0) for p in per.values()) for k in ("target", "matched", "target_sure", "matched_sure", "differ", "missed", "rows_read")}
        tiers = collections.Counter()
        for p in per.values():
            tiers.update(p.get("rows_by_tier") or {})
        tt.update(invalid=sum(p["invalid"] for p in per.values()), rows_by_tier=dict(tiers),
                  lost_reports=[(t, x) for t, p in per.items() for x in p.get("lost_reports") or []],
                  cost_per_issue=sum(r["cost"] for r in recs.values()) / len(recs),
                  retries=sum(bool(r.get("retried")) for r in recs.values()),
                  extra_zooms=sum(r.get("extra_zooms") or 0 for r in recs.values()))
        res["arms"][A.name] = dict(totals=tt, per_issue=per, texts={t: r["text"] for t, r in recs.items()})
        print(f"{A.name:16} {tt['matched']}/{tt['target']} ({tt['matched'] / tt['target']:.1%}; without '?' rows {tt['matched_sure']}/{tt['target_sure']} "
              f"{tt['matched_sure'] / max(1, tt['target_sure']):.1%}) differ {tt['differ']} "
              f"missed {tt['missed']} invalid {tt['invalid']} rows read {tt['rows_read']} {tt['rows_by_tier']} "
              f"lost reports {tt['lost_reports']} retries {tt['retries']} ${tt['cost_per_issue']:.4f}")
    json.dump(res, open(OUT, "w"), indent=1, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("prep")
    r = sp.add_parser("run"); r.add_argument("arm", choices=["sonnet_new", "opus_prod"]); r.add_argument("rep", type=int)
    r.add_argument("--par", type=int, default=3); r.add_argument("--only", nargs="*")
    sc = sp.add_parser("score"); sc.add_argument("--partial", action="store_true", help="score the issues read so far")
    a = ap.parse_args()
    {"prep": prep, "run": run, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()
