"""Build the inputs of the transcription evaluation: per sampled issue, the production zooms (prefetch_zooms.prefetch
on the issue's own regions.json, exactly what the reader was given) plus, for every reference report whose bbox is not
inside one of those zooms (the reader fetched an extra zoom), one zoom of that report (padded like a region).

  python3 -I scripts/markets/local_llm/fetch_eval.py QUEUE_WORKTREE SAMPLE.csv [--jobs 4]

Small files (committed): data/markets/local_llm_eval/issues/<id>/{params.json,regions.json,ref.json,zooms.json}
Images (on Hugging Face as a tar, see data/MANIFEST.md): work/local_llm/eval/<id>/pages/<page_id>/zoom*.jpg
zooms.json paths are written relative to work/local_llm/eval.
"""
import argparse, concurrent.futures as cf, csv, json, os, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
os.environ.setdefault("MARKET_STAGED_IMAGES", "0")      # live LoC crops (the staged tars are 0.1-2.5 GB each)
import prefetch_zooms as pz  # noqa: E402

DATA = ROOT / "data" / "markets" / "local_llm_eval" / "issues"
IMG = ROOT / "work" / "local_llm" / "eval"


def inside(b, z, tol=0.01):
    return z[0] <= b[0] + tol and z[1] <= b[1] + tol and b[2] <= z[2] + tol and b[3] <= z[3] + tol


def one(qs, tid):
    d, W = DATA / tid, IMG / tid
    d.mkdir(parents=True, exist_ok=True); W.mkdir(parents=True, exist_ok=True)
    if (d / "zooms.json").exists():
        return tid, "cached"
    R = Path(qs) / "results" / "market_local" / tid
    shutil.copy(Path(qs) / "tasks" / "params" / f"{tid}.json", d / "params.json")
    shutil.copy(R / "regions.json", d / "regions.json")
    shutil.copy(R / "issue.json", d / "ref.json")
    shutil.copy(d / "params.json", W / "params.json")
    shutil.copy(d / "regions.json", W / "regions.json")
    z = pz.prefetch(str(W / "params.json"), str(W))
    if z is None:
        return tid, "FAILED prefetch"
    ref = json.load(open(d / "ref.json"))
    prm = json.load(open(d / "params.json"))
    by_seq = {p["page_seq"]: p["page_id"] for p in prm["pages"]}
    extra = 0
    for r in ref.get("reports") or []:
        b = r.get("bbox")
        if not (isinstance(b, list) and len(b) == 4) or r.get("page_seq") not in by_seq:
            continue
        if any(x["page_seq"] == r["page_seq"] and inside(b, x["box"]) for x in z):
            continue
        box = [round(max(0.0, b[0] - pz.PAD_X), 3), round(max(0.0, b[1] - 0.02), 3),
               round(min(1.0, b[2] + pz.PAD_X), 3), round(min(1.0, b[3] + 0.02), 3)]
        line = pz._run(["--zoom", by_seq[r["page_seq"]], *map(str, box), str(W / "params.json"), str(W / "pages")])
        m = re.match(r"(\S+\.jpg)\s+\(scale", line)
        if not m:
            return tid, "FAILED extra zoom"
        pz._shrink(m.group(1))
        z.append({"path": os.path.abspath(m.group(1)), "page_seq": r["page_seq"], "page_id": by_seq[r["page_seq"]],
                  "box": box, "kind": "extra"})
        extra += 1
    for x in z:
        x["path"] = os.path.relpath(x["path"], IMG)
    json.dump(z, open(d / "zooms.json", "w"), indent=1)
    return tid, f"ok {len(z)} zooms ({extra} extra)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("qs"); ap.add_argument("sample"); ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    ids = [r["task_id"] for r in csv.DictReader(open(a.sample))]
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for tid, msg in ex.map(lambda t: one(a.qs, t), ids):
            print(tid, msg, flush=True)


if __name__ == "__main__":
    main()
