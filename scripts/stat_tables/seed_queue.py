#!/usr/bin/env python3
"""Put the printed-table task sources on the queue branch (run by the owner after the merge; notes/table_queue.md).

  python3 scripts/stat_tables/seed_queue.py --out <dir>            # only write the files into <dir> (a dry run)
  python3 scripts/stat_tables/seed_queue.py --push --who "<who>" [--status held|ready]

Writes, from the task list (scripts/stat_tables/build_tasks.py build(), the same as data/stat_tables/tasks.csv):
  tasks/sources/stat_tables.json        + tasks/sources/index_stat_tables.tsv.gz   (type stat_table)
  tasks/sources/news_items_gdj.json     + tasks/sources/index_news_items_gdj.tsv.gz (type news_items)
Each is a "pages" source (queue.py page_candidates): one task per index row, claimed tier by tier. With --push the
files are written into the local queue folder and pushed with queue.py's own push_change (fetch, rebase, retry), like
`queue.py adv-publish`. --status held (the default) adds the sources without opening them; open them later with
--status ready (same command), which rewrites only the two JSON files' status.
"""
import argparse, csv, gzip, importlib.util, io, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_tasks as B  # noqa: E402

TIER_NAMES = {
    "stat_table": {1: "Missouri surplus products 1897 and 1903", 2: "Nebraska surplus 1903 and 1913",
                   3: "county crop tables, priority 1 (Ohio Secretary of State, Iowa Year Book)",
                   4: "Minnesota station shipments 1877-1884",
                   5: "county crop tables, priority 2 (Michigan farms, Illinois, Minnesota)",
                   6: "Chicago Board of Trade receipts by railroad",
                   7: "the rest: Missouri 1890/1894/1896/1915-16, Nebraska 1898-99, station tables (Iowa 1869, "
                      "Colorado, South Dakota, Montana, LS&MS, Michigan Central), Iowa dealers 1903, Polk 1900, "
                      "terminal prices",
                   8: "county crop tables, priorities 3-5"},
    "news_items": {1: "Grain Dealers' Journal news pages with Iowa, Kansas and Nebraska items"},
}
SOURCES = {"stat_table": ("stat_tables", "ST", 7, "Printed statistical tables, one page per task (county surplus "
                                                   "shipments, station shipments, Chicago receipts by railroad, county "
                                                   "crop tables, dealer directories, terminal prices). "
                                                   "work/types/stat_table.md; notes/table_queue.md."),
           "news_items": ("news_items_gdj", "NI", 8, "Grain Dealers' Journal news pages (elevator built, bought, sold, "
                                                     "burned ...), Iowa, Kansas and Nebraska items first. "
                                                     "work/types/news_items.md; notes/table_queue.md.")}


def source_files(tasks, status):
    """{relative path: bytes} of the source JSONs and their gzipped TSV indexes."""
    out = {}
    for ttype, (name, prefix, prio, desc) in SOURCES.items():
        T = [t for t in tasks if t["type"] == ttype]
        buf = io.StringIO()
        buf.write("\t".join(B.TASK_COLUMNS) + "\n")
        for t in T:
            buf.write("\t".join(str(t[c]).replace("\t", " ").replace("\n", " ") for c in B.TASK_COLUMNS) + "\n")
        idx = f"tasks/sources/index_{name}.tsv.gz"
        out[idx] = gzip.compress(buf.getvalue().encode("utf-8"), mtime=0)
        tiers = {}
        for t in T:
            tiers.setdefault(str(t["tier"]), 0)
            tiers[str(t["tier"])] += 1
        src = {"type": ttype, "kind": "pages", "description": desc, "index": idx, "id_prefix": prefix,
               "priority": prio, "status": status, "replicate_every": 10, "instructions_version": "v1",
               "n_tasks": len(T), "tiers": {k: {"what": TIER_NAMES[ttype].get(int(k), ""), "tasks": v}
                                            for k, v in sorted(tiers.items(), key=lambda x: int(x[0]))},
               "built_from": "data/stat_tables/tasks.csv (scripts/stat_tables/build_tasks.py)"}
        out[f"tasks/sources/{name}.json"] = (json.dumps(src, indent=1) + "\n").encode("utf-8")
    return out


def load_tasks():
    """The full task rows (build_tasks.build()); refuses if data/stat_tables/tasks.csv is stale."""
    T = B.build()
    with open(B.D / "tasks.csv", newline="", encoding="utf-8") as fh:
        listed = [r["task_id"] for r in csv.DictReader(fh)]
    if listed != [t["task_id"] for t in T]:
        sys.exit("data/stat_tables/tasks.csv differs from the sources: run scripts/stat_tables/build_tasks.py, "
                 "check and commit it first")
    return T


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", help="write the files under this folder only (no git)")
    ap.add_argument("--push", action="store_true", help="write into the queue folder and push to queue-state")
    ap.add_argument("--who", default="owner")
    ap.add_argument("--status", choices=("held", "ready"), default="held")
    a = ap.parse_args(argv)
    if bool(a.out) == bool(a.push):
        sys.exit("give exactly one of --out DIR or --push")
    files = source_files(load_tasks(), a.status)
    if a.out:
        for rel, data in files.items():
            p = Path(a.out) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            print("wrote", p)
        return
    spec = importlib.util.spec_from_file_location("newspaper_queue_seed", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    q.ensure_worktree()
    for rel, data in files.items():
        p = q.WT / rel
        Path(str(p)).parent.mkdir(parents=True, exist_ok=True)
        Path(str(p)).write_bytes(data)
    n = {t: json.loads(files[f"tasks/sources/{SOURCES[t][0]}.json"])["n_tasks"] for t in SOURCES}
    if q.push_change(sorted(files), f"queue: {a.who} adds table sources ({n['stat_table']} stat_table, "
                                    f"{n['news_items']} news_items; {a.status})"):
        print(f"PUSHED table sources ({a.status}): {n}")
    else:
        sys.exit("push failed; run again in a minute")


if __name__ == "__main__":
    main()
