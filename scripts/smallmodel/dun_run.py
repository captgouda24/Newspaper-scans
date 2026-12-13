#!/usr/bin/env python3
"""Run a stretch of consecutive Dun spreads through the small-model pipeline, from download to rows, task after task.
Usage (from the repository root):
  python3 scripts/smallmodel/dun_run.py --loc-id jan1910v167p1 --edition 1910-01 --first 331 --last 350 --out work_dun_small
          --model dun --url http://127.0.0.1:8104/v1 --second-model dunb --second-url http://127.0.0.1:8105/v1
          --ocr-model glm-ocr --ocr-url http://127.0.0.1:8101/v1 [--state IOWA] [--pieces 2] [--jobs 4]
          [--carry-town NAME] [--carry-city NAME] [--per-task 2]

A task is --per-task consecutive images (2, as in the queue), named D<loc_id>_<first image 4 digits>. Steps:
1. crops for every image, several at a time (dun_crops_local.py: one archive download per spread, kept in <out>/jp2);
2. city headings for the whole stretch from the same archive files (dun_city_headings.py; needs the released GLM-OCR
   served as --ocr-model);
3. the tasks in page order through dun_pipeline.py. The town in effect at the end of a task is carried into the next
   one, which is why the tasks of a stretch run in order and not side by side.
Writes <out>/<task>/rows.csv, review.csv and the rest, <out>/city_headings.json and <out>/run_log.jsonl (one line per
task with timings and counts). A task whose rows.csv exists is skipped, so a stopped run can be started again."""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"): os.environ.setdefault(_v, "4")   # many-core hosts: see nd_worker.cpu_threads
import argparse, json, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; S = Path(__file__).resolve().parent; sys.path.insert(0, str(S))
import dun_crops_local, dun_heads
ap = argparse.ArgumentParser()
ap.add_argument("--loc-id", required=True); ap.add_argument("--edition", required=True); ap.add_argument("--first", type=int, required=True); ap.add_argument("--last", type=int, required=True)
ap.add_argument("--out", required=True); ap.add_argument("--state", default=""); ap.add_argument("--per-task", type=int, default=2); ap.add_argument("--jobs", type=int, default=4)
ap.add_argument("--model", required=True); ap.add_argument("--url", default="http://127.0.0.1:8104/v1"); ap.add_argument("--second-model"); ap.add_argument("--second-url")
ap.add_argument("--ocr-model"); ap.add_argument("--ocr-url", default="http://127.0.0.1:8101/v1"); ap.add_argument("--pieces", type=int, default=2); ap.add_argument("--workers", type=int, default=64)
ap.add_argument("--carry-town"); ap.add_argument("--carry-city"); ap.add_argument("--api-key")
a = ap.parse_args()
out = Path(a.out); out.mkdir(parents=True, exist_ok=True); jp2 = out / "jp2"; log = open(out / "run_log.jsonl", "a")
images = list(range(a.first, a.last + 1)); tasks = [images[i:i + a.per_task] for i in range(0, len(images), a.per_task)]
tdir = lambda t: out / f"D{a.loc_id}_{t[0]:04d}"

t0 = time.time()
def crops(job):
    t, img = job; d = tdir(t) / "crops"
    if (d / f"{a.loc_id}_{img:04d}_crops.json").exists(): return 0
    try: return dun_crops_local.make_crops(a.loc_id, img, d, keep=jp2, quiet=True)
    except Exception as e: print("crops FAILED", img, repr(e)[:160], flush=True); return 0
with ThreadPoolExecutor(a.jobs) as ex: n = sum(ex.map(crops, [(t, i) for t in tasks for i in t]))
t_crops = time.time() - t0; print(f"crops: {len(images)} spreads, {n} new crops, {t_crops:.0f} s", flush=True)

def pipeline_cmd(d):
    cmd = [sys.executable, str(S / "dun_pipeline.py"), "--crops", str(d / "crops"), "--out", str(d), "--model", a.model, "--url", a.url, "--pieces", str(a.pieces),
           "--workers", str(a.workers), "--edition", a.edition, "--loc-id", a.loc_id]
    if a.state: cmd += ["--state", a.state]
    if a.second_model: cmd += ["--second-model", a.second_model, "--second-url", a.second_url or a.url]
    if a.api_key: cmd += ["--api-key", a.api_key]
    return cmd
done = lambda d: (d / "rows.csv").exists() and (d / "carry.json").exists()

# City headings run while the readers already work on the first task: neither needs the other until the rows are built.
city = out / "city_headings.json"; t0 = time.time(); hp = None; early = None; pre = {}
if a.ocr_model and not city.exists():
    cmd = [sys.executable, str(S / "dun_city_headings.py"), a.loc_id, str(a.first), str(a.last), str(city), "--model", a.ocr_model, "--url", a.ocr_url, "--jp2-dir", str(jp2)]
    hp = subprocess.Popen(cmd + (["--api-key", a.api_key] if a.api_key else []), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    first = next((t for t in tasks if not done(tdir(t))), None)
    if first:
        early = tdir(first); te = time.time(); r = subprocess.run(pipeline_cmd(early) + ["--read-only"], capture_output=True, text=True)
        pre = dict(read_sec=round(time.time() - te, 1), read_out=r.stdout, read_rc=r.returncode, read_err=r.stderr[-300:])
    so, se = hp.communicate(); print("city headings:", (so.strip().splitlines() or [se[-300:]])[-1], flush=True)
t_city = time.time() - t0

# Running heads of every page of the stretch, from the crops (no download): how each page opens (dun_heads.py).
heads_file = out / "running_heads.json"; t0 = time.time()
if a.ocr_model and not heads_file.exists():
    heads = {}
    for t in tasks:
        try: heads.update(dun_heads.read_heads(tdir(t) / "crops", a.ocr_model, a.ocr_url, a.api_key))
        except Exception as e: print("running heads FAILED", t, repr(e)[:160], flush=True)
    json.dump(heads, open(heads_file, "w"), ensure_ascii=False)
    print(f"running heads: {len(heads)} page sides, {sum(1 for v in heads.values() if dun_heads.parse_head(v))} name a state or a city, {time.time() - t0:.0f} s", flush=True)

carry_town, carry_city = a.carry_town, a.carry_city
for t in tasks:
    d = tdir(t); t0 = time.time()
    if done(d):
        c = json.load(open(d / "carry.json")); carry_town, carry_city = c.get("carry_town"), c.get("carry_city"); continue
    cmd = pipeline_cmd(d); read_early = d == early and pre.get("read_rc") == 0
    if read_early: cmd += ["--skip-ocr"]
    if city.exists(): cmd += ["--city-headings", str(city)]
    if heads_file.exists(): cmd += ["--running-heads", str(heads_file)]
    if carry_town: cmd += ["--carry-town", carry_town]
    if carry_city: cmd += ["--carry-city", carry_city]
    r = subprocess.run(cmd, capture_output=True, text=True); info = dict(task=d.name, images=t, sec=round(time.time() - t0, 1))
    if read_early: info["sec"] = round(info["sec"] + pre["read_sec"], 1); info["read_with_headings"] = True
    for l in ((pre["read_out"] if read_early else "") + r.stdout).splitlines():
        if l.startswith("towns: "):
            tw = json.loads(l[7:]); carry_town, carry_city = tw.get("carry_town") or carry_town, tw.get("carry_city"); info["town_notes"] = len(tw.get("notes", []))
        elif l.startswith("build_rows: "): info["build_rows"] = l[12:200]
        elif l.startswith("{"):
            try: info.update(json.loads(l))
            except Exception: pass
    if r.returncode: info["error"] = r.stderr[-300:]
    json.dump(dict(carry_town=carry_town, carry_city=carry_city), open(d / "carry.json", "w"))
    log.write(json.dumps(info) + "\n"); log.flush(); print(json.dumps(info), flush=True)
print(json.dumps(dict(tasks=len(tasks), crops_sec=round(t_crops), city_sec=round(t_city))))
