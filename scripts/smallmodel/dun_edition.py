#!/usr/bin/env python3
"""Bring a new Dun Reference Book edition into the small-model pipeline: sample tasks, have Claude label them, measure the
current readers against those labels, and prepare fine-tuning data. One folder W per edition holds everything.

  dun_edition.py plan   W --edition 1913-01 [--train 6] [--holdout 2] [--tasks-csv tasks.csv] [--seed 1]
      picks tasks spread evenly over the edition's volumes (front and back matter avoided), writes W/plan.json and cuts
      the crops: W/<task>/crops/<loc>_<img>_<side>_c<col>_s<seg>.jpg (same crops as scripts/dun/crops.py).
  dun_edition.py brief  W [--todo]
      prints one worker brief per scan image (the project's own brief from work/types/dun_refbook_pages.md): dispatch
      each to a Claude Opus worker at low effort (subagent_type scan-worker). --todo lists only images with files missing.
  dun_edition.py check  W
      runs the project's build_rows.py on each labelled task (-> W/<task>/rows.csv) and prints files, rows, hard errors.
  dun_edition.py score  W RUN [--label NAME]
      RUN is the --out folder of dun_run.py over the same images (RUN/<task>/rows.csv, any nesting). Prints the agreement
      of the pipeline's rows with the Claude rows per task (dun_agree.py) and writes W/score_<label>.json.
  dun_edition.py ftdata W [--out W/ft]
      writes W/ft/train.jsonl and W/ft/train.holdout.jsonl (dun_make_ft_data.py) with images relative to W/ft/crops.

Then: ft_train.py for each reader starting from the current fine-tuned weights, convert, serve, `score` again on the
held-out tasks, and load the edition into the coordinator. See nd/EDITIONS.md."""
import argparse, csv, json, random, re, shutil, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; S = Path(__file__).resolve().parent
BRIEF = ("Transcribe all 30 crops of one Dun Reference Book scan image (both printed page sides, left page L then right page R). "
         "Work in `{root}`. First read `scripts/dun/dun_prompt.md` and follow it exactly for every crop. Then view "
         "`{w}/crops/{loc}_{img:04d}_<side>_c<1..5>_s<1..3>.jpg` in order (side L column 1 segments 1–3, then column 2, and so on to "
         "column 5; then side R the same way), one column or more per turn with parallel Read calls. The crops are at full "
         "resolution. Each column continues from the bottom of the previous one, and below a full-width city heading all five "
         "columns belong to that city. Write the 30 transcriptions with as few tool calls as possible (ideally one script per "
         "side) to `{w}/<image name with .jpg replaced by .txt>`. If you can't see which town a column starts in, use "
         "`T|?|||||cont`. Margin marks that later editions add to the prompt's list, always written with these characters and "
         "never with a look-alike from the list: `%` slash between two dots; `P` bold letter P; `I` one vertical bar (two bars "
         "stay `‖`); `C` square bracket open to the right; `G` round C with a dot inside; `Λ` open inverted V. The cigar dealers' slash is `✓`, as in the list. "
         "Don't read any other files. Reply with one line only: `<files written>, <total lines>, <number of X notes>`.")

def plan_of(w): return json.loads((w / "plan.json").read_text())
def tname(t): return f"D{t['loc_id']}_{t['images'][0]:04d}"

def cmd_plan(a):
    w = Path(a.W); w.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in csv.DictReader(open(a.tasks_csv)):
        if r["type"] != "dun_refbook_pages": continue
        p = json.loads(r["params"])
        if p.get("edition_date") == a.edition and not p.get("replicate_of"): rows.append(p)
    if not rows: sys.exit(f"no tasks for edition {a.edition} in {a.tasks_csv}")
    rows.sort(key=lambda p: (p["loc_id"], p["images"][0])); n = a.train + a.holdout
    lo, hi = int(len(rows) * 0.04), int(len(rows) * 0.96)            # skip front matter and the bank lists at the back
    body = rows[lo:hi]; step = len(body) / n; rng = random.Random(a.seed)
    picks = [body[min(len(body) - 1, int(i * step + rng.random() * step))] for i in range(n)]
    hold = set(rng.sample(range(n), a.holdout))
    plan = [dict(task=tname(p), loc_id=p["loc_id"], images=p["images"], state_hint=p.get("state_hint") or "",
                 role="holdout" if i in hold else "train") for i, p in enumerate(picks)]
    sys.path.insert(0, str(S)); import dun_crops_local
    for t in plan:
        d = w / t["task"] / "crops"
        for img in t["images"]:
            if not list(d.glob(f"{t['loc_id']}_{img:04d}_*.jpg")): dun_crops_local.make_crops(t["loc_id"], img, d, quiet=True)
        t["crops"] = len(list(d.glob("*.jpg"))); print(t["task"], t["role"], t["state_hint"], t["crops"], "crops", flush=True)
    (w / "plan.json").write_text(json.dumps(dict(edition=a.edition, tasks=plan), indent=1))

def images_of(w):
    for t in plan_of(w)["tasks"]:
        for img in t["images"]:
            d = w / t["task"]; crops = sorted((d / "crops").glob(f"{t['loc_id']}_{img:04d}_*.jpg"))
            done = [c for c in crops if (d / (c.stem + ".txt")).exists()]
            yield t, img, d, crops, done

def cmd_brief(a):
    w = Path(a.W).resolve()
    for t, img, d, crops, done in images_of(w):
        if not crops or (a.todo and len(done) == len(crops)): continue
        print(json.dumps(dict(task=t["task"], image=img, crops=len(crops), done=len(done),
                              brief=BRIEF.format(root=R, w=d, loc=t["loc_id"], img=img).replace("all 30 crops", f"all {len(crops)} crops").replace("The 30 transcriptions", f"the {len(crops)} transcriptions")), ensure_ascii=False))

def cmd_check(a):
    w = Path(a.W); p = plan_of(w)
    for t in p["tasks"]:
        d = w / t["task"]; n = len(list(d.glob("*_c?_s?.txt")))
        if not n: print(t["task"], "no transcriptions yet"); continue
        r = subprocess.run([sys.executable, str(R / "scripts/dun/build_rows.py"), str(d), "--edition", p["edition"], "--loc-id", t["loc_id"],
                            "--state", t["state_hint"], "--towns-from-index"], capture_output=True, text=True)
        first = (r.stdout.strip().splitlines() or [r.stderr.strip()[-200:]])[0]
        print(t["task"], t["role"], f"{n}/{t.get('crops', '?')} files |", first[:200])

def cmd_score(a):
    w = Path(a.W); run = Path(a.RUN); out = {}
    for t in plan_of(w)["tasks"]:
        ref = w / t["task"] / "rows.csv"; cand = next(iter(sorted(run.rglob(f"{t['task']}/rows.csv"))), None)
        if not ref.exists() or cand is None: print(t["task"], "missing", "reference" if not ref.exists() else "pipeline rows"); continue
        r = subprocess.run([sys.executable, str(S / "dun_agree.py"), str(ref), str(cand)], capture_output=True, text=True)
        try: j = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception: print(t["task"], "dun_agree failed:", r.stderr[-200:]); continue
        out[t["task"]] = dict(role=t["role"], **j)
        print(t["task"], t["role"], json.dumps({k: v for k, v in j.items() if not isinstance(v, (list, dict))}))
    (w / f"score_{a.label}.json").write_text(json.dumps(out, indent=1))

def cmd_ftdata(a):
    w = Path(a.W); ft = Path(a.out or w / "ft"); res = ft / "results"; crops = ft / "crops"
    if ft.exists(): shutil.rmtree(ft)
    hold = []
    for t in plan_of(w)["tasks"]:
        d = w / t["task"]; txt = sorted(d.glob("*_c?_s?.txt"))
        if not txt: continue
        (res / t["task"]).mkdir(parents=True)
        for f in txt: shutil.copy(f, res / t["task"] / f.name)
        for c in sorted((d / "crops").glob("*.jpg")):
            m = re.match(r"(.+)_(\d{4})_[LR]_c\d_s\d$", c.stem); dst = crops / f"{m.group(1)}_{m.group(2)}"; dst.mkdir(parents=True, exist_ok=True)
            shutil.copy(c, dst / c.name)
        if t["role"] == "holdout": hold.append(t["task"])
    subprocess.run([sys.executable, str(S / "dun_make_ft_data.py"), str(res), str(crops), str(ft / "train.jsonl")] + (["--holdout"] + hold if hold else []), check=True)

ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
p = sub.add_parser("plan"); p.add_argument("W"); p.add_argument("--edition", required=True); p.add_argument("--train", type=int, default=6); p.add_argument("--holdout", type=int, default=2)
p.add_argument("--tasks-csv", default=str(R / "data/dun/tasks_snapshot.csv")); p.add_argument("--seed", type=int, default=1); p.set_defaults(f=cmd_plan)
p = sub.add_parser("brief"); p.add_argument("W"); p.add_argument("--todo", action="store_true"); p.set_defaults(f=cmd_brief)
p = sub.add_parser("check"); p.add_argument("W"); p.set_defaults(f=cmd_check)
p = sub.add_parser("score"); p.add_argument("W"); p.add_argument("RUN"); p.add_argument("--label", default="run"); p.set_defaults(f=cmd_score)
p = sub.add_parser("ftdata"); p.add_argument("W"); p.add_argument("--out"); p.set_defaults(f=cmd_ftdata)
a = ap.parse_args(); a.f(a)
