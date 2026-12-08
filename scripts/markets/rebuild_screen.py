"""Rebuild the market_local paper-decade screen samples as runs (build_local_index.pick, 2026-12-08) in the queue's
index, for the eras where no sample issue has been claimed or read yet. Eras already being screened keep their sample
(their extension uses the new runs anyway: queue.py extension_ids).

Rewrites, on the queue-state worktree: the index (screen flags; papers outside the focus states re-sorted as
build_local_index.py orders them: samples first, then the rest by date), the screen index (the sample issues), and
n_screen / first_group.screen / screen_rule in tasks/sources/markets_local.json. Then run, as their docstrings say:
  python3 scripts/markets/month_sample.py --wt WT
  python3 scripts/markets/scope_order.py --states "<focus states>" --wt WT

  python3 scripts/markets/rebuild_screen.py [--wt ~/.newspaper-queue] [--dry-run]
"""
import argparse, collections, gzip, json, os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_local_index import pick  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wt", default=str(Path.home() / ".newspaper-queue"))
    ap.add_argument("--dry-run", action="store_true", help="report counts, write nothing")
    a = ap.parse_args()
    wt = Path(a.wt)
    src_f = wt / "tasks/sources/markets_local.json"
    src = json.loads(src_f.read_text())
    pfx = src.get("id_prefix", "ML")
    idx, sidx = wt / src["index"], wt / src["screen_index"]
    tid = lambda r: f"{pfx}_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"
    touched = lambda t: (wt / "done" / f"{t}.json").exists() or (wt / "claims" / f"{t}.json").exists()

    with gzip.open(idx, "rt") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, l.rstrip("\n").split("\t"))) for l in fh]
    eras = collections.defaultdict(list)
    for r in rows:
        eras[r["era"].removeprefix("m:")].append(r)
    keep = {e for e, rs in eras.items() if any(r["screen"] == "1" and touched(tid(r)) for r in rs)}
    before = sum(r["screen"] == "1" for r in rows)
    added = removed = changed = 0
    for e, rs in eras.items():
        if e in keep:
            continue
        sel = {id(x) for x in pick(rs)}
        old = {id(r) for r in rs if r["screen"] == "1"}
        if sel != old:
            changed += 1
            added += len(sel - old); removed += len(old - sel)
        for r in rs:
            r["screen"] = "1" if id(r) in sel else "0"
    after = sum(r["screen"] == "1" for r in rows)
    titles = json.loads((wt / src["titles"]).read_text())
    focus = set((src.get("focus") or {}).get("states") or (src.get("first_group") or {}).get("states") or [])
    first = set((src.get("first_group") or {}).get("states") or [])
    state = {k: (v or {}).get("state", "") for k, v in titles.items()}
    # outside the focus states, the order of build_local_index.py (scope_order.py re-sorts the focus states)
    pos = [i for i, r in enumerate(rows) if state.get(r["lccn"]) not in focus]
    key = lambda r: ((0, r["era"].removeprefix("m:").split(":")[1], r["date"], r["lccn"]) if r["screen"] == "1"
                     else (1, r["date"], r["lccn"], r["edition"]))
    moved = sorted((rows[i] for i in pos), key=key)
    for i, m in zip(pos, moved):
        rows[i] = m
    print(json.dumps({"eras": len(eras), "eras_kept_already_screening": len(keep), "eras_rebuilt": len(eras) - len(keep),
                      "eras_sample_changed": changed, "screen_issues_added": added, "screen_issues_removed": removed,
                      "screen_before": before, "screen_after": after}))
    if a.dry_run:
        return
    tmp = idx.with_suffix(".tmp.gz")
    with gzip.open(tmp, "wt") as fh:
        fh.write("\t".join(hdr) + "\n")
        for r in rows:
            fh.write("\t".join(r.get(c, "") for c in hdr) + "\n")
    os.replace(tmp, idx)
    with gzip.open(sidx, "rt") as fh:
        shdr = fh.readline().rstrip("\n").split("\t")
    scr = sorted((r for r in rows if r["screen"] == "1"),
                 key=lambda r: (state.get(r["lccn"]) not in first, r["era"].removeprefix("m:").split(":")[1], r["date"], r["lccn"]))
    with gzip.open(sidx, "wt") as fh:
        fh.write("\t".join(shdr) + "\n")
        for r in scr:
            fh.write("\t".join({**r, "era": r["era"].removeprefix("m:")}.get(c, "") for c in shdr) + "\n")
    src["n_screen"] = after
    if "first_group" in src:
        src["first_group"]["screen"] = sum(1 for r in scr if state.get(r["lccn"]) in first)
    src["screen_rule"] = ("per paper-decade: sample = one run (weekly: 4 consecutive issues; daily: every issue of 8 "
                          "consecutive days; scripts/markets/screen_runs.py) read first; rest read only if a read issue "
                          "has a local market report; an empty sample reads one more run in another season (two if it "
                          "printed distant markets) before the decade is skipped")
    src_f.write_text(json.dumps(src, indent=1) + "\n")


if __name__ == "__main__":
    main()
