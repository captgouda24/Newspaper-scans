"""Score the page-screen runs (run_screen.py) against the screen-test gold (data/markets/screen_test_scores.csv).

  python3 -I scripts/markets/local_llm/score_screen.py [--md OUT.md]

Per model (each folder in data/markets/local_llm_eval/screen_runs/): page-level recall and false alarms for LOCAL
(verdict local|both vs gold_local) and ANY market report (verdict != none vs gold_any), on all 334 pages and on the
pages the earlier low-res Haiku agent run was scored on (lowres_haiku_local present); Wilson 95% CIs; cost, seconds
and tokens per page; missed local pages and false-alarm pages. A page with no usable reply counts as "not flagged"
(as production would keep its OCR regions, but here it is a miss) and is listed under failures.
"""
import argparse, csv, json, math, os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, EVAL  # noqa: E402

RUNS = EVAL / "screen_runs"
GOLD = ROOT / "data" / "markets" / "screen_test_scores.csv"


def wilson(k, n, z=1.96):
    if not n:
        return (float("nan"),) * 2
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def fmt(k, n):
    if not n:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({k / n:.0%}; {lo:.0%}-{hi:.0%})"


def load_gold():
    g = {}
    for r in csv.DictReader(open(GOLD)):
        g[(r["issue"], int(r["page_seq"]))] = {
            "gold": r["gold"], "local": r["gold_local"] == "True", "any": r["gold_any"] == "True",
            "haiku_sub": r.get("lowres_haiku_local", "") != "", "loc_local": r.get("loc_local") == "True",
            "loc_any": r.get("loc_any") == "True", "has_loc": r.get("loc_local", "") != ""}
    return g


def load_run(d):
    out = {}
    for f in d.glob("*.json"):
        x = json.load(open(f))
        out[(x["issue"], int(x["page_seq"]))] = x
    return out


def confusion(G, pred, keys, gk):
    tp = sum(1 for k in keys if pred.get(k) and G[k][gk])
    pos = sum(1 for k in keys if G[k][gk])
    fp = sum(1 for k in keys if pred.get(k) and not G[k][gk])
    neg = len(keys) - pos
    return tp, pos, fp, neg


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--md")
    a = ap.parse_args()
    G = load_gold()
    keys_all = sorted(G)
    keys_h = [k for k in keys_all if G[k]["haiku_sub"]]
    lines = []
    P = lines.append
    P(f"Gold: {len(keys_all)} pages, {sum(G[k]['local'] for k in keys_all)} local, "
      f"{sum(G[k]['any'] for k in keys_all)} any market. Haiku-agent subset: {len(keys_h)} pages, "
      f"{sum(G[k]['local'] for k in keys_h)} local, {sum(G[k]['any'] for k in keys_h)} any.\n")
    models = sorted((d for d in RUNS.iterdir() if d.is_dir()), key=lambda d: (not d.name.startswith("claude_cli"),
                    d.name.startswith("openrouter_anthropic"), d.name)) if RUNS.exists() else []
    summ, detail = [], []
    # LoC OCR baseline from the CSV
    loc_l = {k: G[k]["loc_local"] for k in keys_all}
    loc_a = {k: G[k]["loc_any"] for k in keys_all}
    rowsets = [("LoC OCR, non-distant region (screen_test_scores.csv)", loc_l, loc_a, None),
               ("LoC OCR, any region", loc_a, loc_a, None)]
    for d in models:
        R = load_run(d)
        pl = {k: bool(R[k].get("verdict")) and R[k]["verdict"]["market_report"] in ("local", "both") for k in R}
        pa = {k: bool(R[k].get("verdict")) and R[k]["verdict"]["market_report"] != "none" for k in R}
        rowsets.append((d.name, pl, pa, R))
    P("| model | replies ok | LOCAL recall, 334 | LOCAL false alarms, 334 | LOCAL recall, Haiku subset | LOCAL FA, subset "
      "| ANY recall, 334 | ANY false alarms, 334 | $/page | s/page | in tok/page | out tok/page | reasoning tok/page |")
    P("|" + "---|" * 13)
    for name, pl, pa, R in rowsets:
        tp, pos, fp, neg = confusion(G, pl, keys_all, "local")
        tph, posh, fph, negh = confusion(G, pl, keys_h, "local")
        tpa, posa, fpa, nega = confusion(G, pa, keys_all, "any")
        if R is None:
            ok, cost, sec, it, ot, rt = "-", "-", "-", "-", "-", "-"
        else:
            good = [x for x in R.values() if x.get("verdict")]
            n = len(R) or 1
            ok = f"{len(good)}/{len(keys_all)}"
            cost = f"{sum(x.get('cost') or 0 for x in R.values()) / n:.5f}"
            sec = f"{sum(x.get('seconds') or 0 for x in R.values()) / n:.1f}"
            it = f"{sum((x.get('usage') or {}).get('prompt_tokens') or 0 for x in R.values()) / n:,.0f}"
            if it == "0":       # claude CLI runs record only total tokens
                it = f"{sum((x.get('usage') or {}).get('total_tokens') or 0 for x in R.values()) / n:,.0f} (total)"
            ot = f"{sum((x.get('usage') or {}).get('completion_tokens') or 0 for x in R.values()) / n:,.0f}"
            rt = f"{sum(x.get('reasoning_tokens') or 0 for x in R.values()) / n:,.0f}"
        P(f"| {name} | {ok} | {fmt(tp, pos)} | {fp}/{neg} | {fmt(tph, posh)} | {fph}/{negh} | {fmt(tpa, posa)} | "
          f"{fp_any(fpa, nega)} | {cost} | {sec} | {it} | {ot} | {rt} |")
        if R is None:
            continue
        miss = [k for k in keys_all if G[k]["local"] and not pl.get(k)]
        fal = [k for k in keys_all if pl.get(k) and not G[k]["local"]]
        fail = [k for k in keys_all if not (R.get(k) or {}).get("verdict")]
        detail.append(f"\n### {name}")
        detail.append("- missed LOCAL pages: " + (", ".join(
            f"{i} p{s} (gold {G[(i, s)]['gold']}, said {verdict_s(R.get((i, s)))})" for i, s in miss) or "none"))
        fl = [f"{i} p{s} (gold {G[(i, s)]['gold']}, said {verdict_s(R.get((i, s)))})" for i, s in fal]
        if len(fl) > 30:
            fl = fl[:10] + [f"... and {len(fl) - 10} more"]
        detail.append(f"- LOCAL false alarms ({len(fal)}): " + (", ".join(fl) or "none"))
        if fail:
            errs = {}
            for k in fail:
                e = (R.get(k) or {}).get("error") or "not run"
                errs.setdefault(e[:90], []).append(f"{k[0]} p{k[1]}")
            detail.append("- no usable reply: " + "; ".join(f"{len(v)}x {e!r}" for e, v in errs.items()))
    lines += detail
    txt = "\n".join(lines)
    print(txt)
    if a.md:
        open(a.md, "w").write(txt + "\n")


def fp_any(fp, neg):
    return f"{fp}/{neg}"


def verdict_s(x):
    if not x:
        return "not run"
    v = x.get("verdict")
    return f"{v['market_report']}/{v.get('confidence')}" if v else "FAIL"


if __name__ == "__main__":
    main()
