#!/usr/bin/env python3
"""Put the packages of whole editions on the Hugging Face dataset, laid out as the project's queue has them.
Usage: hf_upload.py <coordinator data dir> --editions 1913,1920 [--repo captgouda24/r-g-dun] [--who NAME]
                    [--readme nd/hf/DATASET_README.md] [--batch 100] [--assemble-only]
Needs the huggingface_hub package and a token with write access in HF_TOKEN (never put the token in a file here).

1. Assembles <data>/hf_upload/: results/dun_refbook_pages/<task id>/ (a copy of the package's out/ folder: rows.csv,
   towns.csv, check_report.txt and the strip .txt files), done/<task id>.json (rows, how it was made, flagged errors,
   --who) and README.md. Tasks of other editions already in the folder are left alone.
2. Uploads the task folders that are not on the hub yet, --batch of them per commit, then the README and the records.
   Hugging Face limits the commits per hour on a repository: 25 commits of 25 tasks each ran into it on 2026-12-12,
   and the wait it asked for was 55 minutes. The client waits and tries again by itself, so start this detached
   (setsid nohup ... &) and read its output later. Running it again sends only what is missing.

Uploading publishes: the dataset is public. Do it only when the owner has confirmed the quality report
(nd/tools/qa/) for these editions."""
import csv, datetime, json, os, shutil, sys, time
from pathlib import Path

a = sys.argv[1:]; opt = lambda n, d=None: a[a.index(n) + 1] if n in a else d
data = Path(a[0]).expanduser(); eds = [e.strip() for e in opt("--editions", "").split(",") if e.strip()]
repo = opt("--repo", "captgouda24/r-g-dun"); who = opt("--who", "ttmx"); batch = int(opt("--batch", 100))
readme = Path(opt("--readme", str(Path(__file__).resolve().parents[1] / "hf/DATASET_README.md"))); up = data / "hf_upload"
(up / "done").mkdir(parents=True, exist_ok=True); n = rows_all = 0
for e in sorted((data / "submissions").glob("D*/entry.json")):
    x = json.load(open(e)); task = x["id"]
    if not any(ed in task for ed in eds): continue
    dst = up / "results/dun_refbook_pages" / task
    shutil.rmtree(dst, ignore_errors=True); shutil.copytree(e.parent / "out", dst)
    f = dst / "rows.csv"; rows = max(0, sum(1 for _ in csv.reader(open(f, newline="", encoding="utf-8"))) - 1) if f.stat().st_size else 0
    rec = dict(task_id=task, type="dun_refbook_pages", who=who, items=rows, tokens=0, notes=x.get("notes", ""), hard_errors=x.get("hard_errors", 0), packager=x.get("packager"),
               done_at=datetime.datetime.fromtimestamp(e.stat().st_mtime, datetime.timezone.utc).isoformat(timespec="seconds"))
    json.dump(rec, open(up / "done" / f"{task}.json", "w"), indent=1, ensure_ascii=False); n += 1; rows_all += rows
shutil.copy(readme, up / "README.md")
print(f"assembled {n} tasks, {rows_all:,} rows, in {up}", flush=True)
if "--assemble-only" in a: sys.exit(0)

from huggingface_hub import HfApi  # noqa: E402
api = HfApi(token=os.environ["HF_TOKEN"])


def commit(msg, allow):
    for k in range(6):
        try: api.upload_folder(repo_id=repo, repo_type="dataset", folder_path=str(up), allow_patterns=allow, commit_message=msg); return True
        except Exception as ex: print("  again in a while:", type(ex).__name__, str(ex)[:160], flush=True); time.sleep(30 * (k + 1))
    return False


try: have = {x.path.split("/")[-1] for x in api.list_repo_tree(repo, "results/dun_refbook_pages", repo_type="dataset")}
except Exception: have = set()
todo = [t for t in sorted(os.listdir(up / "results/dun_refbook_pages")) if t not in have]; failed = []
print(len(have), "task folders on the hub,", len(todo), "to send", flush=True)
for i in range(0, len(todo), batch):
    b = todo[i:i + batch]
    if not commit(f"Firm listings, tasks {b[0]} to {b[-1]}", [f"results/dun_refbook_pages/{t}/*" for t in b]): failed.append(b[0])
    print(f"{min(i + batch, len(todo))} of {len(todo)}", flush=True)
print("README and records:", commit("Dataset card and per-task records", ["README.md", "done/*.json"]), flush=True)
print("failed batches:", failed, "| task folders on the hub now:", sum(1 for _ in api.list_repo_tree(repo, "results/dun_refbook_pages", repo_type="dataset")), "DONE", flush=True)
