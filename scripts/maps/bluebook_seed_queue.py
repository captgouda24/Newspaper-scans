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

Append mode (the source is live; never rebuild it, or the hf_dir values set since are lost):

  python3 scripts/maps/bluebook_seed_queue.py --append --index <live index.tsv.gz> --json <live bluebook_routes.json> \
      [--state-ids <file of done/ and claims/ names>] --out <dir>                   # dry run against a copy
  python3 scripts/maps/bluebook_seed_queue.py --append --push --who "<who>"

reads the new shard rows (--shards, default data/maps/bluebook_shards_append.csv, scripts/maps/32_bluebook_shards.py
--append) and adds a task for each row whose task_id, volume and leaves are not yet in the live index, not done or
claimed on the queue branch, and whose year and volume data/maps/bluebook_coverage.csv does not already list as read
or queued. Every existing index line is kept byte for byte (hf_dir included); new lines go at the end, with hf_dir
from data/maps/bluebook_hf_pages.csv where the volume's pages are staged; n_tasks and the tier counts in
bluebook_routes.json are recounted, its other keys kept.
"""
import argparse, collections, csv, gzip, importlib.util, io, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHARDS = ROOT / "data" / "maps" / "bluebook_shards.csv"
APPEND_SHARDS = ROOT / "data" / "maps" / "bluebook_shards_append.csv"
COVERAGE = ROOT / "data" / "maps" / "bluebook_coverage.csv"
HF_PAGES = ROOT / "data" / "maps" / "bluebook_hf_pages.csv"
NAME = "bluebook_routes"
COLUMNS = ("task_id", "tier", "leaf", "est_minutes", "source_id", "family", "state", "years", "title", "archive_id",
           "image_url", "image_alt", "ocr_url", "hint", "params_json")
TIERS = {1: "focus states (IA, NE, KS, OH, MI): shards whose routes mostly start or end there, 1911-1921",
         2: "the other routes of the volumes that cover the focus states",
         3: "every other open Blue Book volume, 1910-1923 (East, South, West)",
         4: "Goodrich route books (New York 1916, California 1915) and volumes without a per-page OCR index"}
TIER4_APPENDED = ("Goodrich and other route books (Scarborough, Photo-Auto, White, Red Book, King's, regional guides) "
                  "and volumes without a per-page OCR index")
IMAGE_URL = "https://archive.org/download/{archive_id}/page/n{leaf}_w1600.jpg"


def title_of(r):
    v = f", vol. {r['volume']}" if r.get("volume") else ""
    return f"{'Official Automobile Blue Book' if r['series'] == 'Automobile Blue Book' else r['series']} {r['year']}{v}"


def rows(shards=None, hf_dirs=None):
    out = []
    hf_dirs = hf_dirs or {}
    for r in csv.DictReader(open(shards or SHARDS, encoding="utf-8")):
        leaves = [int(x) for x in r["leaves"].split(";") if x]
        extra = [int(x) for x in r["extra_leaves"].split(";") if x]
        P = {"leaves": leaves, "extra_leaves": extra, "year": int(r["year"]), "volume": r["volume"],
             "region": r["region"], "series": r["series"], "hf_dir": hf_dirs.get(r["archive_id"], ""),
             "route_states": r["states"]}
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
           "status": status, "replicate_every": 10, "instructions_version": "v2", "n_tasks": len(T),
           "description": "Automobile Blue Book / Goodrich route-book pages, 5-8 pages a task: every route's total "
                          "miles, surface and running miles. Images from archive.org (never LoC): the feeder's "
                          "fallback work when LoC fails. work/types/bluebook_routes.md; notes/bluebook_focus_plan.md.",
           "tiers": {k: {"what": TIERS.get(int(k), ""), "tasks": v} for k, v in sorted(tiers.items(), key=lambda x: int(x[0]))},
           "built_from": "data/maps/bluebook_shards.csv (scripts/maps/32_bluebook_shards.py)"}
    return {idx: gzip.compress(buf.getvalue().encode("utf-8"), mtime=0),
            f"tasks/sources/{NAME}.json": (json.dumps(src, indent=1) + "\n").encode("utf-8")}


def _vkey(year, volume):
    v = re.sub(r"\.0$", "", str(volume or "").strip())
    return int(year), ("1" if v in ("", "nan", "(single)", "None") else v.upper())


def already_covered(coverage=COVERAGE):
    """{(year, volume)} of Blue Book volumes bluebook_coverage.csv lists as read or queued"""
    out = set()
    try:
        for r in csv.DictReader(open(coverage, encoding="utf-8")):
            if r["status"] in ("read", "queued"):
                out.add(_vkey(r["year"], r["volume"]))
    except FileNotFoundError:
        pass
    return out


def staged_hf_dirs(path=HF_PAGES):
    try:
        return {r["archive_id"]: r["hf_dir"] for r in csv.DictReader(open(path, encoding="utf-8")) if r.get("hf_dir")}
    except FileNotFoundError:
        return {}


def state_ids(names):
    """task ids from done/ and claims/ file names (replicates' _R stripped)"""
    out = set()
    for n in names:
        n = n.strip().rsplit("/", 1)[-1]
        if n.endswith(".json"):
            n = n[:-5]
        if n.endswith("_R"):
            n = n[:-2]
        if n:
            out.add(n)
    return out


def append_files(old_index_gz, old_json, new_tasks, taken_ids=(), covered=()):
    """(files, added tasks, skipped [(task_id, why)]): the old index lines unchanged, the new tasks appended.
    A new task is skipped when its task_id is in the index or taken_ids (done or claimed), when its volume already
    has tasks in the index, when one of its leaves is already in a task of that volume, or when its (year, volume) is
    a Blue Book volume already read or queued (covered)."""
    text = gzip.decompress(old_index_gz).decode("utf-8")
    lines = text.split("\n")
    assert lines[-1] == "", "index does not end with a newline"
    head = lines[0].split("\t")
    assert tuple(head) == COLUMNS, f"unexpected index columns {head}"
    ix = {c: n for n, c in enumerate(head)}
    old_ids, old_vols = set(), set()
    old_leaves = collections.defaultdict(set)
    for ln in lines[1:-1]:
        f = ln.split("\t")
        old_ids.add(f[ix["task_id"]])
        old_vols.add(f[ix["archive_id"]])
        P = json.loads(f[ix["params_json"]])
        old_leaves[f[ix["archive_id"]]].update(P.get("leaves", []))
    taken, covered = set(taken_ids), set(covered)
    added, skipped, seen = [], [], set()
    for t in new_tasks:
        P = json.loads(t["params_json"])
        why = ""
        if t["task_id"] in old_ids or t["task_id"] in seen:
            why = "task_id already in the index"
        elif t["task_id"] in taken:
            why = "already done or claimed on the queue branch"
        elif t["archive_id"] in old_vols:
            why = "volume already in the index"
        elif set(P["leaves"]) & old_leaves[t["archive_id"]]:
            why = "leaves already in a task"
        elif P["series"] == "Automobile Blue Book" and _vkey(P["year"], P["volume"]) in covered:
            why = f"{P['year']} vol. {P['volume']} already read or queued (bluebook_coverage.csv)"
        if why:
            skipped.append((t["task_id"], why))
            continue
        seen.add(t["task_id"])
        added.append(t)
    buf = io.StringIO()
    buf.write(text)
    for t in added:
        buf.write("\t".join(str(t[c]).replace("\t", " ").replace("\n", " ") for c in COLUMNS) + "\n")
    src = json.loads(old_json)
    tiers = collections.Counter()
    for ln in buf.getvalue().split("\n")[1:-1]:
        tiers[ln.split("\t")[ix["tier"]]] += 1
    src["n_tasks"] = sum(tiers.values())
    old_t = src.get("tiers") or {}
    src["tiers"] = {k: {**old_t.get(k, {}), "what": (old_t.get(k) or {}).get("what") or TIERS.get(int(k), ""),
                        "tasks": v} for k, v in sorted(tiers.items(), key=lambda x: int(x[0]))}
    if added and "4" in src["tiers"] and any(str(t["tier"]) == "4" for t in added):
        src["tiers"]["4"]["what"] = TIER4_APPENDED
    if added:
        src["appended_from"] = "data/maps/bluebook_shards_append.csv (scripts/maps/32_bluebook_shards.py --append)"
    idx = src.get("index") or f"tasks/sources/index_{NAME}.tsv.gz"
    files = {idx: gzip.compress(buf.getvalue().encode("utf-8"), mtime=0),
             f"tasks/sources/{NAME}.json": (json.dumps(src, indent=1) + "\n").encode("utf-8")}
    return files, added, skipped


def report(added, skipped):
    by = collections.Counter((t["archive_id"], str(t["tier"])) for t in added)
    print(f"adds {len(added)} tasks:", dict(sorted(collections.Counter(str(t["tier"]) for t in added).items())))
    for (a, tier), n in sorted(by.items(), key=lambda x: (x[0][1], x[0][0])):
        print(f"  tier {tier}  {a}: {n}")
    why = collections.Counter(w for _, w in skipped)
    for w, n in why.most_common():
        print(f"  skipped {n}: {w}")


def append_main(a):
    new = rows(a.shards or APPEND_SHARDS, staged_hf_dirs())
    covered = already_covered()
    if a.out:
        if not (a.index and a.json):
            sys.exit("--append --out needs --index and --json (copies of the live queue files)")
        taken = state_ids(open(a.state_ids, encoding="utf-8")) if a.state_ids else set()
        files, added, skipped = append_files(Path(a.index).read_bytes(), Path(a.json).read_text(encoding="utf-8"),
                                             new, taken, covered)
        for rel, data in files.items():
            p = Path(a.out) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            print("wrote", p)
        report(added, skipped)
        return
    spec = importlib.util.spec_from_file_location("newspaper_queue_seed_bb", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    q.ensure_worktree()
    import time
    for attempt in range(5):
        q.sync()
        wt = Path(str(q.WT))
        jp = wt / "tasks" / "sources" / f"{NAME}.json"
        src = json.loads(jp.read_text(encoding="utf-8"))
        ip = wt / src["index"]
        taken = state_ids([p.name for d in ("done", "claims") for p in (wt / d).glob("BB_*.json")])
        files, added, skipped = append_files(ip.read_bytes(), jp.read_text(encoding="utf-8"), new, taken, covered)
        report(added, skipped)
        if not added:
            print("nothing to add")
            return
        for rel, data in files.items():
            (wt / rel).write_bytes(data)
        if q.push_change(sorted(files), f"queue: {a.who} appends {len(added)} bluebook_routes tasks "
                                        f"(existing {src['n_tasks']} unchanged)"):
            print(f"PUSHED {len(added)} new bluebook_routes tasks")
            return
        time.sleep(30)
    sys.exit("push failed; run again in a minute")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--who", default="owner")
    ap.add_argument("--status", choices=("held", "ready"), default="held")
    ap.add_argument("--append", action="store_true", help="add only new tasks to the live source (see above)")
    ap.add_argument("--shards", help="append mode: new shard rows (default data/maps/bluebook_shards_append.csv)")
    ap.add_argument("--index", help="append dry run: a copy of the live tasks/sources/index_bluebook_routes.tsv.gz")
    ap.add_argument("--json", help="append dry run: a copy of the live tasks/sources/bluebook_routes.json")
    ap.add_argument("--state-ids", help="append dry run: a file of the queue branch's done/ and claims/ names")
    a = ap.parse_args(argv)
    if bool(a.out) == bool(a.push):
        sys.exit("give exactly one of --out DIR or --push")
    if a.append:
        return append_main(a)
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
