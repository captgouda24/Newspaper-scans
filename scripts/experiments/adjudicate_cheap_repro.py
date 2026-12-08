# Re-run of the two arms for adjudicate_cheap.py: run as
#   git worktree add --detach work/adj/repro fe8234a6ab   (the commit that wrote cheap_models.md)
#   cd work/adj/repro && python3 <this file> <abs path of work/adj/repro> single:sonnet lean:opus
# (needs stub work/cost_tests/ads/prefetch/{params.json,ref_tasks.json} in the worktree; writes repro_scores.json next to itself)
"""Run inside the repro worktree (commit fe8234a6ab): local setup only, then the Sonnet single and Opus lean arms."""
import json, sys, shutil, concurrent.futures as cf
from pathlib import Path
WT = Path(sys.argv[1]); sys.path.insert(0, str(WT / "scripts" / "experiments"))
import cheap_models as cm
arms = sys.argv[2:] or ["single:sonnet", "lean:opus"]
# local part of cm.setup
for tid in cm.LOCAL_IDS:
    S, T = cm.LOCAL_SRC / tid, cm.C / "inputs" / "local" / tid
    if (T / "zooms.json").exists(): continue
    (T / "pages").mkdir(parents=True)
    for f in ("params.json", "regions.json", "_issues.json"):
        if (S / f).exists(): shutil.copy(S / f, T / f)
    if (S / "pages" / "_issues.json").exists(): shutil.copy(S / "pages" / "_issues.json", T / "pages" / "_issues.json")
    zs = []
    for z in json.load(open(S / "zooms.json")):
        p = Path(z["path"]); (T / "pages" / p.parent.name).mkdir(exist_ok=True)
        shutil.copy(p, T / "pages" / p.parent.name / p.name)
        zs.append(dict(z, path=str(T / "pages" / p.parent.name / p.name)))
    json.dump(zs, open(T / "zooms.json", "w"), indent=1)
    c2 = cm.ROOT / "work/model_tests/market_local/compact2" / tid / "out"; c2.mkdir(parents=True, exist_ok=True)
    if not (c2 / "issue.json").exists(): json.dump({"screen": None}, open(c2 / "issue.json", "w"))
    shutil.copy(S / "params.json", c2.parent / "params.json")
def go(arm, model):
    with cf.ThreadPoolExecutor(4) as ex:
        for i, s in ex.map(lambda i: cm.run_item("local", arm, model, i), cm.LOCAL_IDS):
            print(arm, model, i, s, flush=True)
with cf.ThreadPoolExecutor(2) as ex:
    list(ex.map(lambda a: go(*a.split(":")), arms))
# score
out = {}
for a in arms:
    arm, model = a.split(":"); A = cm.arm_dir("local", arm, model); tot = {}
    for tid in cm.LOCAL_IDS:
        r = json.load(open(A / f"{tid}.json"))
        sc = cm.local_score(r["text"], tid, cm.C / "_score" / f"{arm}_{model}")
        d, f = cm.local_diffs(r["text"], tid)
        out.setdefault(a, {})[tid] = dict(score=sc, diffs=d, filled=f, cost=r["cost"], text=r["text"])
        for k, v in (sc["repaired"] or {}).items():
            if isinstance(v, (int, float)): tot[k] = tot.get(k, 0) + v
        tot["cost"] = tot.get("cost", 0) + r["cost"]
    print(a, tot)
json.dump(out, open(sys.argv[0].replace("repro_driver.py", "repro_scores.json"), "w"), indent=1)
