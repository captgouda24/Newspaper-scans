#!/usr/bin/env python3
"""Put the coop_cards task source on the queue branch (work/types/coop_cards.md; notes/coop_sources.md).

  python3 scripts/coops/coop_seed_queue.py --out <dir>                    # only write the files (a dry run)
  python3 scripts/coops/coop_seed_queue.py --push --who "<who>" [--status held|ready] [--tiers 1,2,3,4]

Writes, from data/coops/t947_tasks.csv (data/coops/tools/t947_tasks.py: 12 card groups a task, by tier):
  tasks/sources/coop_cards.json + tasks/sources/index_coop_cards.tsv.gz
a "pages" source (queue.py page_candidates: one task per index row, claimed tier by tier; materialize_page merges the
row's params_json, the card groups, into the task params). With --push the files go into the local queue folder and
are pushed with queue.py's own push_change, like scripts/maps/bluebook_seed_queue.py. Run it only once main has the
code that reads the source (scripts/coops/coop_tasks.py, queue.py PAGE_TASK_MODULES).
"""
import argparse, csv, gzip, importlib.util, io, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASKS = ROOT / "data" / "coops" / "t947_tasks.csv"
NAME = "coop_cards"
COLUMNS = ("task_id", "tier", "leaf", "est_minutes", "source_id", "family", "state", "years", "title", "archive_id",
           "image_url", "image_alt", "ocr_url", "hint", "params_json")
TIERS = {1: "grain, store and farm-supply co-ops in IA, KS, NE, OH, MI, MN, ND, SD (state and line from NARA's OCR)",
         2: "grain, store and farm-supply co-ops in WI, IL, IN, MO",
         3: "other co-ops (livestock shipping, creameries ...) in the 8 focus states",
         4: "other co-ops in WI, IL, IN, MO",
         5: "other states"}
HF_DIR = "coops/t947/images"


def rows(tiers=(1, 2, 3, 4)):
    out = []
    for r in csv.DictReader(open(TASKS, encoding="utf-8")):
        if int(r["tier"]) not in tiers:
            continue
        cards = json.loads(r["cards"])
        first = cards[0][0]
        P = {"cards": cards, "reel": int(r["reel"]), "fileunit_title": r["fileunit_title"], "hf_dir": HF_DIR,
             "ocr_states": r["states"], "ocr_lines": r["lines"]}
        out.append({"task_id": r["task_id"], "tier": r["tier"], "leaf": int(first[-5:]), "est_minutes": 10,
                    "source_id": f"T947-{int(r['reel']):04d}", "family": "t947", "state": r["states"], "years": "",
                    "title": f"NARA T947 reel {r['reel']}: {r['fileunit_title']}", "archive_id": "",
                    "image_url": f"https://huggingface.co/datasets/captgouda24/newspaper-ads-data/resolve/main/{HF_DIR}/"
                                 f"reel{int(r['reel']):02d}/{{frame}}.jpg",
                    "image_alt": "", "ocr_url": "https://catalog.archives.gov/id/688989625",
                    "hint": f"{r['n_cards']} card groups, {r['n_frames']} images; OCR lines: {r['lines'] or '?'}",
                    "params_json": json.dumps(P, separators=(",", ":"))})
    return out


def source_files(T, status):
    buf = io.StringIO()
    buf.write("\t".join(COLUMNS) + "\n")
    for t in T:
        buf.write("\t".join(str(t[c]).replace("\t", " ").replace("\n", " ") for c in COLUMNS) + "\n")
    idx = f"tasks/sources/index_{NAME}.tsv.gz"
    tiers = {}
    for t in T:
        tiers[str(t["tier"])] = tiers.get(str(t["tier"]), 0) + 1
    src = {"type": NAME, "kind": "pages", "index": idx, "id_prefix": "CC", "priority": 7,
           "status": status, "replicate_every": 10, "instructions_version": "v1", "n_tasks": len(T),
           "description": "NARA T947 farmers' co-operative record cards (RG 103), 12 cards a task: name, town, "
                          "county, state, line, year organized / incorporated / out of business and cause, members "
                          "and sales by year. Images on Hugging Face (never LoC): the feeder's fallback work. "
                          "work/types/coop_cards.md; notes/coop_sources.md.",
           "tiers": {k: {"what": TIERS.get(int(k), ""), "tasks": v} for k, v in sorted(tiers.items(), key=lambda x: int(x[0]))},
           "built_from": "data/coops/t947_tasks.csv (data/coops/tools/t947_tasks.py)"}
    return {idx: gzip.compress(buf.getvalue().encode("utf-8"), mtime=0),
            f"tasks/sources/{NAME}.json": (json.dumps(src, indent=1) + "\n").encode("utf-8")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--who", default="owner")
    ap.add_argument("--status", choices=("held", "ready"), default="held")
    ap.add_argument("--tiers", default="1,2,3,4")
    a = ap.parse_args(argv)
    if bool(a.out) == bool(a.push):
        sys.exit("give exactly one of --out DIR or --push")
    T = rows(tuple(int(x) for x in a.tiers.split(",")))
    files = source_files(T, a.status)
    if a.out:
        for rel, data in files.items():
            p = Path(a.out) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            print("wrote", p)
        return
    spec = importlib.util.spec_from_file_location("newspaper_queue_seed_cc", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    q.ensure_worktree()
    for rel, data in files.items():
        p = Path(str(q.WT / rel))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    if q.push_change(sorted(files), f"queue: {a.who} adds the coop_cards source ({len(T)} tasks; {a.status})"):
        print(f"PUSHED coop_cards source ({a.status}): {len(T)} tasks")
    else:
        sys.exit("push failed; run again in a minute")


if __name__ == "__main__":
    main()
