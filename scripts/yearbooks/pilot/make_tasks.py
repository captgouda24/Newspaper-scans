#!/usr/bin/env python3
"""Cut the pilot's transcription units into reading-pipeline tasks (DRAFT task type `yearbook_seniors`).

One task = one book's senior pages in blocks of at most 10 pages (about 40-90 portraits), like dun_refbook_pages
blocks. The params file follows the queue's large-params convention (tasks/tasks.csv row params = {"file": ...};
queue.py claim copies it to work/queue-tasks/<task_id>/params.json). Nothing is registered in any queue here:
the files are written to data/yearbooks/pilot/tasks/<task_id>.json for review.

Worker steps (what the type file would say):
  1. python3 -I scripts/yearbooks/pilot/fetch_task_images.py <params.json> <workdir>/img   (HF tar -> unit, page images)
  2. read prompts/yearbooks/yearbook_senior_v1.md; for each unit read img/unit/<unit_id>.jpg (and the page image
     when needed); write <workdir>/out/records.json
  3. python3 -I scripts/yearbooks/pilot/validate_task.py <params.json> <workdir>/out/records.json
  4. python3 scripts/queue.py done --who ... --id <task_id> --results <workdir>/out --items <n records>
"""
import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA

PAGES_PER_TASK = 10


def main():
    books = {r["id"]: r for r in csv.DictReader(open(DATA / "pilot_books.csv"))}
    pn_all = {}
    od = DATA / "tasks"; od.mkdir(exist_ok=True)
    index = []
    for b, info in books.items():
        uj = CACHE / "units" / b / "units.json"
        if not uj.exists():
            continue
        U = json.loads(uj.read_text())
        pn = json.loads((CACHE / "pagenum" / f"{b}.json").read_text())
        leaves = [p["leaf"] for p in U["pages"] if p["n_faces"]]
        for k in range(0, len(leaves), PAGES_PER_TASK):
            blk = leaves[k:k + PAGES_PER_TASK]
            tid = f"YB_{b}_{k // PAGES_PER_TASK + 1:02d}"
            us = [u for u in U["units"] if u["leaf"] in blk]
            params = {
                "task_type": "yearbook_seniors", "instructions_version": "draft-v1", "task_id": tid,
                "book_id": b, "school": info["school"], "town": info["town"], "state": info["state"],
                "year": info["year"], "source_url": f"https://archive.org/details/{b}",
                "hf_repo": "captgouda24/newspaper-ads-data", "hf_tar": f"yearbooks/pilot/crops/{b}.tar",
                "prompt": "prompts/yearbooks/yearbook_senior_v1.md",
                "schema": "prompts/yearbooks/yearbook_senior_v1.schema.json",
                "pages": [{"leaf": p["leaf"], "printed_page": pn.get(str(p["leaf"]), {}).get("printed_page"),
                           "layout": p["layout"], "n_faces": p["n_faces"],
                           "page_image": p["page_image"].split("/", 2)[2]} for p in U["pages"] if p["leaf"] in blk],
                "units": [{"unit_id": u["unit_id"], "leaf": u["leaf"], "face_number": u["face_number"],
                           "printed_page": pn.get(str(u["leaf"]), {}).get("printed_page"), "layout": u["layout"],
                           "face_bbox": u["face_bbox"], "caption_box": u["caption_box"],
                           "pipeline_link": u["match_conf"], "unit_image": u["unit_image"].split("/", 2)[2],
                           "page_image": u["page_image"].split("/", 2)[2],
                           "ocr_hint": (u["ocr_hint"] or "")[:1200] or None} for u in us],
            }
            (od / f"{tid}.json").write_text(json.dumps(params, indent=1))
            index.append({"task_id": tid, "type": "yearbook_seniors", "status": "held", "priority": 5,
                          "est_minutes": max(5, round(len(us) * 0.5)), "n_units": len(us), "n_pages": len(blk),
                          "params": json.dumps({"file": f"tasks/yearbook_seniors/{tid}.json"})})
    with open(od / "tasks_index.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(index[0])); w.writeheader(); w.writerows(index)
    print(len(index), "tasks,", sum(r["n_units"] for r in index), "units")


if __name__ == "__main__":
    main()
