"""Pre-merge check of the production Codex single-shot reader (scripts/markets/single_reader.py --engine codex,
notes/codex_single.md) on prepared issue kits, without the queue. Each issue is read exactly as a lane would read it
(v2 prompt, crops attached with -i, tiles, MORE re-read, validator + one retry, page/bbox/TAB repairs), and the
result is written in the layout of scripts/experiments/openai_readers.py (branch codex/openai-reader-test), so its
`score` (13-issue adjudicated set) and openai_validation.py's `score` (25 held-out issues) can score it.

  python3 scripts/experiments/codex_single_check.py --kit work/model_tests/market_local/combined_prod \
      --arm work/cost_tests/openai/v2prod_gpt-6.1-terra_xhigh_single_r1 [--model gpt-6.1-terra] [--effort xhigh] [--ids ...]

A kit is a directory of <task_id>/ folders holding params.json, zooms.json and the crops (as prepared by
scripts/models/market_local_test.py prepare --compact --tsv, or openai_validation.py prepare). Kits are copied to a
scratch directory first (a MORE re-read writes enlarged crops). An issue already in --arm is skipped.
"""
import argparse, json, os, shutil, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import single_reader as sr  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kit", required=True)
    ap.add_argument("--arm", required=True, help="output directory, one <task_id>/result.json each")
    ap.add_argument("--model", default=sr.CODEX_MODEL)
    ap.add_argument("--effort", default=sr.CODEX_EFFORT)
    ap.add_argument("--cmd", default="codex")
    ap.add_argument("--ids", nargs="*")
    a = ap.parse_args()
    kit, arm = Path(a.kit), Path(a.arm)
    ids = a.ids or sorted(p.name for p in kit.iterdir() if (p / "zooms.json").exists())
    tot = dict(n=0, invalid=0, retried=0, enlarged=0, tokens=0, seconds=0.0)
    for tid in ids:
        out = arm / tid / "result.json"
        if out.exists():
            continue
        with tempfile.TemporaryDirectory(prefix="codex_check_") as d:
            W = Path(d) / tid
            shutil.copytree(kit / tid, W, ignore=shutil.ignore_patterns("issue.tsv"))
            zs = json.loads((W / "zooms.json").read_text())
            for z in zs:     # the kit's crop paths, moved to the copy
                rel = os.path.relpath(z["path"], kit / tid) if os.path.isabs(z["path"]) else z["path"]
                z["path"] = str(W / rel) if not rel.startswith("..") else z["path"]
            P = W / "params.json"
            t0 = time.monotonic()
            r = sr.read_single(tid, str(P), str(W), zs, a.model, a.effort, a.cmd, engine="codex")
            secs = time.monotonic() - t0
            text = (W / "issue.tsv").read_text() if r["ok"] else (r.get("text") or "")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(dict(
            id=tid, model=a.model, effort=a.effort, structure="single", rep=1, text=text, errors=r["errors"],
            invalid=not r["ok"], done=True, retried=r["retried"], enlarged=r["enlarged"],
            attempts=[dict(seconds=secs, tokens={"total": r["tokens"]}, before={}, after={}, returncode=0)]),
            indent=1, ensure_ascii=False) + "\n")
        tot.update(n=tot["n"] + 1, invalid=tot["invalid"] + (not r["ok"]), retried=tot["retried"] + r["retried"],
                   enlarged=tot["enlarged"] + bool(r["enlarged"]), tokens=tot["tokens"] + r["tokens"],
                   seconds=tot["seconds"] + secs)
        print(f"{tid}: {'ok' if r['ok'] else 'INVALID ' + '; '.join(r['errors'][:2])}"
              f"{' retried' if r['retried'] else ''}{' enlarged' if r['enlarged'] else ''} {r['tokens']} tokens "
              f"{secs:.0f} s", flush=True)
    if tot["n"]:
        print(f"read {tot['n']}: invalid {tot['invalid']}, retried {tot['retried']}, enlarged {tot['enlarged']}, "
              f"{tot['tokens'] / tot['n']:.0f} tokens and {tot['seconds'] / tot['n']:.0f} s an issue")


if __name__ == "__main__":
    main()
