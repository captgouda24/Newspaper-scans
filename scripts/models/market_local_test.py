"""Accuracy test of a new (non-Claude) model on local market prices (market_local), against Claude's reading of the
same 13 issues: 9 with local prices, 2 with only distant-city markets, 2 flagged by the OCR screen with nothing local.

  python3 scripts/models/market_local_test.py prepare [--dir work/model_tests/market_local/run]
      pre-locates every test issue from LoC's OCR (no model cost, about 10 s each) and prints one READ block per issue.
      Read each issue yourself, following work/types/market_local.md ("Worker rules", "Output").
      --compact: also pre-fetch every zoom (scripts/markets/prefetch_zooms.py, as the feeder does) and print the
      compact reader prompt instead (the one feeder.py hands to readers).
      --tsv (with --compact): the prompt asks for the compact WORKDIR/issue.tsv (as Claude lanes write it);
      `score` converts it to out/issue.json first (scripts/markets/compact_tsv.py, as `feeder.py finish` does).
  python3 scripts/models/market_local_test.py score [--dir work/model_tests/market_local/run]
      validates every issue.json and compares it with the reference (output/market_local_model_test_reference/).

Don't open the reference before scoring: that defeats the test.

Scores: local reports found and missed; local price rows matched (same commodity and same printed price, after
normalising case, spaces and punctuation); rows the model has that the reference lacks; prices that disagree on a
matched commodity; reports wrongly called local or distant. The reference is one careful reading, not ground truth:
the owner looks at disagreements before deciding.
"""
import argparse, collections, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "work" / "model_tests" / "market_local"
REF = ROOT / "output" / "market_local_model_test_reference"


def ids():
    return sorted(p.stem for p in (KIT / "params").glob("*.json"))


def norm(x):
    x = (x or "").lower().replace("½", " 1/2").replace("¼", " 1/4").replace("¾", " 3/4")
    return re.sub(r"[^a-z0-9/@?]+", "", x)


def rows_of(issue):
    out = []
    for r in issue.get("reports") or []:
        if r.get("distant"):
            continue
        for w in r.get("rows") or []:
            out.append((norm(w.get("commodity_text")) + "|" + norm(w.get("grade_text")), norm(w.get("price_text"))))
    return out


def prepare(a):
    d = Path(a.dir)
    for tid in ids():
        W = d / tid
        (W / "out").mkdir(parents=True, exist_ok=True)
        P = W / "params.json"
        P.write_text((KIT / "params" / f"{tid}.json").read_text())
        if not (W / "regions.json").exists():
            r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/prelocate.py"), str(P), str(W)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                print(f"prelocate failed for {tid}: {r.stderr.strip()[-300:]}  (run prepare again)")
                continue
        n = len(json.load(open(W / "regions.json"))["regions"])
        if a.compact:
            sys.path.insert(0, str(ROOT / "scripts" / "markets"))
            import prefetch_zooms
            z = prefetch_zooms.prefetch(str(P.resolve()), str(W.resolve()))
            if z is None:
                print(f"zoom pre-fetch failed for {tid} (run prepare again)")
                continue
            print(f"\nREAD {tid}  ({n} regions, {len(z)} images)\n" +
                  prefetch_zooms.reader_prompt(tid, str(P.resolve()), str(W.resolve()), z,
                                               out="tsv" if a.tsv else "json"))
            continue
        print(f"\nREAD {tid}  ({n} regions)\nRead this issue yourself. Follow {ROOT}/work/types/market_local.md, sections "
              f"\"Worker rules\" and \"Output\", exactly. Params: {P}. Regions: {W}/regions.json. Work dir: {W}. Write "
              f"{W}/out/issue.json (it already exists: replace `reports`, `pages_checked` and `notes`; keep `schema`, "
              f"`issue` and `screen`).")
    print(f"\nWhen every issue is written: python3 scripts/models/market_local_test.py score --dir {d}")


def score(a):
    d = Path(a.dir)
    tot = collections.Counter()
    print(f"{'issue':28} {'ref rows':>8} {'matched':>7} {'missed':>6} {'extra':>5} {'price differs':>13}  reports")
    sys.path.insert(0, str(ROOT / "scripts" / "markets"))
    import compact_tsv
    for tid in ids():
        W = d / tid
        ref = json.load(open(REF / f"{tid}.json"))
        if compact_tsv.pending(str(W)):
            try:
                compact_tsv.to_json(str(W))
            except Exception as e:
                print(f"{tid:28} INVALID: {e}")
                tot["invalid"] += 1
                continue
        v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), str(W / "params.json"),
                            str(W / "out")], capture_output=True, text=True)
        if v.returncode != 0:
            print(f"{tid:28} INVALID: {(v.stdout + v.stderr).strip()[-200:]}")
            tot["invalid"] += 1
            continue
        got = json.load(open(W / "out" / "issue.json"))
        R, G = collections.Counter(rows_of(ref)), collections.Counter(rows_of(got))
        matched = sum((R & G).values())
        # same commodity and grade, different price: a misreading rather than a miss
        rc = collections.Counter(k for k, _ in (R - G).elements())
        gc = collections.Counter(k for k, _ in (G - R).elements())
        differs = sum((rc & gc).values())
        missed = sum(R.values()) - matched - differs
        extra = sum(G.values()) - matched - differs
        rl = sum(1 for r in ref["reports"] if not r.get("distant") and r.get("rows"))
        gl = sum(1 for r in got["reports"] if not r.get("distant") and r.get("rows"))
        rd = sum(1 for r in ref["reports"] if r.get("distant"))
        gd = sum(1 for r in got["reports"] if r.get("distant"))
        for k, x in (("ref_rows", sum(R.values())), ("matched", matched), ("missed", missed), ("extra", extra),
                     ("differs", differs), ("ref_local", rl), ("got_local", gl), ("ref_distant", rd), ("got_distant", gd)):
            tot[k] += x
        print(f"{tid:28} {sum(R.values()):8} {matched:7} {missed:6} {extra:5} {differs:13}  local {gl}/{rl}, distant {gd}/{rd}")
    n = max(tot["ref_rows"], 1)
    print(f"\nTOTAL: {tot['ref_rows']} reference local price rows; matched exactly {tot['matched']} "
          f"({100 * tot['matched'] / n:.0f}%); same commodity, different price {tot['differs']} "
          f"({100 * tot['differs'] / n:.0f}%); missed {tot['missed']} ({100 * tot['missed'] / n:.0f}%); "
          f"extra rows not in the reference {tot['extra']}.")
    print(f"Local reports with prices: {tot['got_local']} (reference {tot['ref_local']}); distant reports: "
          f"{tot['got_distant']} (reference {tot['ref_distant']}); invalid files: {tot['invalid']}.")
    print("For comparison, two Claude readings of the same issues agreed on 166 of 167 rows "
          "(work/types/market_local.md, \"Test behind this design\").")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("prepare", "score"):
        p = sp.add_parser(n)
        p.add_argument("--dir", default=str(KIT / "run"))
        if n == "prepare":
            p.add_argument("--compact", action="store_true", help="pre-fetch zooms; print the compact reader prompt")
            p.add_argument("--tsv", action="store_true", help="with --compact: ask for the compact issue.tsv output")
    a = ap.parse_args()
    {"prepare": prepare, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()
