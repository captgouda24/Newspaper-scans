"""OCR-text-only vs vision runs of the same model, on the issues both have, broken down by OCR quality.

  python3 -I scripts/markets/local_llm/compare_text.py [MODEL_SLUG | TEXT_TAG=VISION_TAG ...] [--json OUT.json]

For each model slug (e.g. qwen_qwen4-35b-a3b) compares runs/text_<slug> with runs/<slug> on their common issues
(scored with score_transcribe.score_issue/agg), then splits the common positive issues by
  - q: ocr_text.py's dictionary-based OCR quality of the issue's zoom text (median split), and
  - ref_price_hit: share of reference prices found verbatim (normalised) in the OCR text (>= 0.5 vs < 0.5);
  - mean ALTO word confidence, on pages whose WC is informative (not 1.0 everywhere): >= 0.85 vs < 0.85.
"""
import argparse, json, os, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import EVAL, RUNS  # noqa: E402
from score_transcribe import score_issue, agg  # noqa: E402

MODELS = ["qwen_qwen3.5-9b", "qwen_qwen4-35b-a3b", "google_gemma-4-26b-a4b-it",
          "mistralai_mistral-small-3.2-24b-instruct",
          "text_qwen4-35b-a3b_noreason=qwen4-35b-a3b_noreason", "text_claude_cli_haiku=claude_cli_haiku"]


def load(tag, ids):
    return [score_issue(i, json.load(open(RUNS / tag / f"{i}.json"))) for i in ids]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="*"); ap.add_argument("--json")
    a = ap.parse_args()
    ocr = {f.stem: json.load(open(f))["issue"] for f in (EVAL / "ocr_text").glob("*.json")}
    qmed = statistics.median(v["q"] for v in ocr.values())
    for v in ocr.values():          # WC="1.0" on every word = no confidence information
        v["wc_inf"] = v["mean_wc"] if v.get("mean_wc") is not None and v["mean_wc"] < 0.999 else None
    f = lambda x: "–" if x is None else f"{100 * x:.1f}"
    out = {}
    print(f"median issue OCR q = {qmed:.3f}\n")
    print("| model | issues (pos) | input | row recall | row precision | F1 | commodity recall | price exact given commodity "
          "| issue recall | false local on neg | valid strict | $/issue | s/issue |")
    print("|" + "---|" * 13)
    split_lines = []
    for m in a.models or MODELS:
        tt, vt = m.split("=") if "=" in m else ("text_" + m, m)
        m = vt
        if not (RUNS / tt).exists() or not (RUNS / vt).exists():
            continue
        ids = sorted({p.stem for p in (RUNS / tt).glob("*.json")} & {p.stem for p in (RUNS / vt).glob("*.json")} & set(ocr))
        if not ids:
            continue
        T, V = load(tt, ids), load(vt, ids)
        out[m] = {"ids": ids}
        for name, S in (("vision", V), ("ocr text", T)):
            A = agg(S); out[m][name] = A
            print(f"| {m} | {len(S)} ({sum(s['ref_local'] for s in S)}) | {name} | {f(A['recall'])} | {f(A['precision'])} | "
                  f"{f(A['f1'])} | {f(A['commodity_recall'])} | {f(A['price_given_commodity'])} | {f(A['issue_recall'])} | "
                  f"{f(A['neg_false_issue'])} | {f(A['valid_strict'])} | {A['cost_per_issue']:.4f} | {A['sec_per_issue']:.0f} |")
        for split, key, thr in (("OCR q (dictionary)", "q", qmed), ("ref price hit", "ref_price_hit", 0.5),
                                ("ALTO mean WC (informative only)", "wc_inf", 0.85)):
            for lab, cond in ((f">= {thr:.2f}", lambda v: v >= thr), (f"< {thr:.2f}", lambda v: v < thr)):
                sel = [i for i, s in enumerate(T) if s["ref_local"] and ocr[s["id"]].get(key) is not None and cond(ocr[s["id"]][key])]
                if not sel:
                    continue
                At, Av = agg([T[i] for i in sel]), agg([V[i] for i in sel])
                out[m].setdefault("splits", []).append(dict(split=split, group=lab, n=len(sel), text=At, vision=Av))
                split_lines.append(f"| {m} | {split} {lab} | {len(sel)} | {sum(T[i]['ref_rows'] for i in sel)} | "
                                   f"{f(Av['recall'])} / {f(At['recall'])} | {f(Av['precision'])} / {f(At['precision'])} | "
                                   f"{f(Av['price_given_commodity'])} / {f(At['price_given_commodity'])} |")
    print("\nPositive issues split by OCR quality (vision / OCR text):\n")
    print("| model | group | issues | ref rows | row recall | row precision | price exact given commodity |")
    print("|" + "---|" * 7)
    print("\n".join(split_lines))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
