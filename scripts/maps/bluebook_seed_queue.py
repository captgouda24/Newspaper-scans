#!/usr/bin/env python3
"""Put the bluebook_routes task source on the queue branch (work/types/bluebook_routes.md; notes/bluebook_focus_plan.md).

  python3 scripts/maps/bluebook_seed_queue.py --out <dir>                       # only write the files (a dry run)
  python3 scripts/maps/bluebook_seed_queue.py --push --who "<who>" [--status held|ready]

Writes, from data/maps/bluebook_shards.csv (scripts/maps/32_bluebook_shards.py):
  tasks/sources/bluebook_routes.json + tasks/sources/index_bluebook_routes.tsv.gz
a "pages" source (queue.py page_candidates: one task per index row, claimed tier by tier; materialize_page merges the
row's params_json into the task params). With --push the files go into the local queue folder and are pushed with
queue.py's own push_change, like scripts/stat_tables/seed_queue.py. Run it only once main has the code that reads the
source (scripts/maps/bluebook_tasks.py, queue.py PAGE_TASK_TYPES).
"""
import argparse, csv, gzip, importlib.util, io, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARDS = ROOT / "data" / "maps" / "bluebook_shards.csv"
NAME = "bluebook_routes"
COLUMNS = ("task_id", "tier", "leaf", "est_minutes", "source_id", "family", "state", "years", "title", "archive_id",
           "image_url", "image_alt", "ocr_url", "hint", "params_json")
TIERS = {1: "focus states (IA, NE, KS, OH, MI): shards whose routes mostly start or end there, 1911-1921",
         2: "the other routes of the volumes that cover the focus states",
         3: "every other open Blue Book volume, 1910-1923 (East, South, West)",
         4: "Goodrich route books (New York 1916, California 1915) and volumes without a per-page OCR index"}
IMAGE_URL = "https://archive.org/download/{archive_id}/page/n{leaf}_w1600.jpg"


def title_of(r):
    v = f", vol. {r['volume']}" if r.get("volume") else ""
    return f"{'Official Automobile Blue Book' if r['series'] == 'Automobile Blue Book' else r['series']} {r['year']}{v}"


def rows():
    out = []
    for r in csv.DictReader(open(SHARDS, encoding="utf-8")):
        leaves = [int(x) for x in r["leaves"].split(";") if x]
        extra = [int(x) for x in r["extra_leaves"].split(";") if x]
        P = {"leaves": leaves, "extra_leaves": extra, "year": int(r["year"]), "volume": r["volume"],
             "region": r["region"], "series": r["series"], "hf_dir": "", "route_states": r["states"]}
        out.append({"task_id": r["task_id"], "tier": r["tier"], "leaf": leaves[0],
                    "est_minutes": 15, "source_id": r["archive_id"], "family": "bluebook", "state": r["states"],
                    "years": r["year"], "title": title_of(r), "archive_id": r["archive_id"], "image_url": IMAGE_URL,
                    "image_alt": "", "ocr_url": f"https://archive.org/details/{r['archive_id']}/page/n{leaves[0]}",
                    "hint": f"{len(leaves)} core pages + {len(extra)} extra; route headers seen in the OCR: {r['n_headers']}",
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
    src = {"type": "bluebook_routes", "kind": "pages", "index": idx, "id_prefix": "BB", "priority": 7,
           "status": status, "replicate_every": 10, "instructions_version": "v1", "n_tasks": len(T),
           "description": "Automobile Blue Book / Goodrich route-book pages, 5-8 pages a task: every route's total "
                          "miles, surface and running miles. Images from archive.org (never LoC): the feeder's "
                          "fallback work when LoC fails. work/types/bluebook_routes.md; notes/bluebook_focus_plan.md.",
           "tiers": {k: {"what": TIERS.get(int(k), ""), "tasks": v} for k, v in sorted(tiers.items(), key=lambda x: int(x[0]))},
           "built_from": "data/maps/bluebook_shards.csv (scripts/maps/32_bluebook_shards.py)"}
    return {idx: gzip.compress(buf.getvalue().encode("utf-8"), mtime=0),
            f"tasks/sources/{NAME}.json": (json.dumps(src, indent=1) + "\n").encode("utf-8")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--who", default="owner")
    ap.add_argument("--status", choices=("held", "ready"), default="held")
    a = ap.parse_args(argv)
    if bool(a.out) == bool(a.push):
        sys.exit("give exactly one of --out DIR or --push")
    T = rows()
    files = source_files(T, a.status)
    if a.out:
        for rel, data in files.items():
            p = Path(a.out) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            print("wrote", p)
        return
    spec = importlib.util.spec_from_file_location("newspaper_queue_seed_bb", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    q.ensure_worktree()
    for rel, data in files.items():
        p = Path(str(q.WT / rel))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    if q.push_change(sorted(files), f"queue: {a.who} adds the bluebook_routes source ({len(T)} tasks; {a.status})"):
        print(f"PUSHED bluebook_routes source ({a.status}): {len(T)} tasks")
    else:
        sys.exit("push failed; run again in a minute")


if __name__ == "__main__":
    main()
